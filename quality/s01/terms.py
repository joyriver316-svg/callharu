"""Local S01 review queue. No recordings, utterance text or upstream writes."""
from contextlib import closing
import json
import re

from fastapi import HTTPException, Request

from quality import auth as quality_auth
from quality import store

THRESHOLD=2
WORD=re.compile('[가-힣]{1,12}')
IGNORE={'네','예','아니요','아니','아니에요','맞아요','아니오','그','어','아','음','응','뭐','저','그만','감사합니다','괜찮아요'}


ACTIVE="""SELECT sector,term FROM quality_mic_candidates WHERE state='approved'
          UNION ALL SELECT sector,term FROM quality_mic_manual"""


def entries(db,sector):
    return [r[0] for r in db.execute(f"SELECT term FROM ({ACTIVE}) AS active_terms WHERE sector=%s",(sector,))]


def approved(sector):
    with closing(store.database()) as db:
        return entries(db,sector)


def base_rows(db,defaults):
    changes={(r['sector'],r['original']):r for r in db.execute('SELECT * FROM quality_mic_defaults')}
    for sector,words in defaults.items():
        for original in words:
            change=changes.get((sector,original))
            term=change['term'] if change else original
            yield dict(id=original,sector=sector,word=original,term=term,source='default',
                       state='base' if term else 'removed',version=change['version'] if change else 0)


def base_words(db,defaults):
    result={sector:[] for sector in defaults}
    for row in base_rows(db,defaults):
        if row['term']:
            result[row['sector']].append(row['term'])
    return result


def recognition_words(defaults,sector,custom):
    with closing(store.database()) as db:
        base=base_words(db,defaults)[sector] if custom is None else custom
        return list(dict.fromkeys([*base,*entries(db,sector)]))


def validate(db,defaults,sector,term):
    if sector not in store.SECTORS:
        raise HTTPException(422,'업종을 선택하세요.')
    if not isinstance(term,str) or not WORD.fullmatch(term) or term in IGNORE:
        raise HTTPException(422,'일반 응답을 제외한 한글 1~12자를 공백 없이 입력하세요.')
    exists=db.execute(f"SELECT 1 FROM ({ACTIVE}) AS active_terms WHERE sector=%s AND term=%s LIMIT 1",(sector,term)).fetchone()
    if exists or term in base_words(db,defaults)[sector]:
        raise HTTPException(409,'이미 이 업종에 등록된 단어입니다.')


def record(sector,evidence,words):
    """Count once per distinct hypothesis per failed utterance, across both decoders."""
    hits={}
    for model,raw in evidence.items():
        word=raw.strip().strip('.,?!。！？')
        # Never extract substrings from sentences, amounts, phone numbers or mixed text.
        if not WORD.fullmatch(word) or word in IGNORE or word in words:
            continue
        hits.setdefault(word,set()).add(model)
    if not hits:
        return False
    added=False
    with closing(store.database()) as db, db:
        db.execute("DELETE FROM quality_mic_candidates WHERE state='pending' AND hits<2 AND last_seen<CURRENT_TIMESTAMP - INTERVAL 30 DAY")
        for word,models in hits.items():
            db.execute("""INSERT INTO quality_mic_candidates(sector,word,zip_hits,sense_hits)
                VALUES(%s,%s,%s,%s) ON DUPLICATE KEY UPDATE
                hits=IF(state='pending',hits+1,hits),
                zip_hits=IF(state='pending',zip_hits+VALUES(zip_hits),zip_hits),
                sense_hits=IF(state='pending',sense_hits+VALUES(sense_hits),sense_hits),
                last_seen=IF(state='pending',CURRENT_TIMESTAMP,last_seen)""",
                (sector,word,int('zipformer' in models),int('sensevoice' in models)))
            row=db.execute("SELECT hits,state FROM quality_mic_candidates WHERE sector=%s AND word=%s",(sector,word)).fetchone()
            if row['state']=='pending' and row['hits']==THRESHOLD:
                added=True
    return added


def reviewer(request):
    name,_=quality_auth.current(request)
    if name!='admin':
        raise HTTPException(403,'전문용어 검토는 품질센터 admin 계정으로 로그인하세요.')
    return name


def install(app,defaults):
    @app.get('/quality/mic-terms')
    def current_defaults():
        with closing(store.database()) as db:
            return base_words(db,defaults)

    @app.get('/quality/mic-approved')
    def dictionary():
        result={}
        with closing(store.database()) as db:
            for sector,word in db.execute(ACTIVE):
                summary=result.setdefault(sector,dict(count=0,examples=[]))
                summary['count']+=1
                if summary['count']<=12:
                    summary['examples'].append(word)
        return result

    @app.get('/quality/terms')
    def listing(request:Request,view:str='dictionary',sector:str|None=None,origin:str='',q:str='',
                page:int=1,size:int=20):
        reviewer(request)
        if sector is None:
            sector=store.SECTORS[0]
        if (sector and sector not in store.SECTORS) or size not in (10,20,50,100) or page<1:
            raise HTTPException(422,'업종과 페이지 설정을 확인하세요.')
        with closing(store.database()) as db:
            params=dict(sector=sector,threshold=THRESHOLD,view=view,origin=origin,q=q)
            where="(%(sector)s='' OR sector=%(sector)s)"
            if view in ('dictionary','removed'):
                state='base' if view=='dictionary' else 'removed'
                params['base']=json.dumps([r for r in base_rows(db,defaults) if r['state']==state],ensure_ascii=False)
                sql="""SELECT id,sector,word,term,version,'default' AS source,2 AS sort_rank,seq
                    FROM JSON_TABLE(%(base)s, '$[*]' COLUMNS (
                      seq FOR ORDINALITY, id VARCHAR(128) PATH '$.id', sector VARCHAR(64) PATH '$.sector',
                      word VARCHAR(128) PATH '$.word', term VARCHAR(128) PATH '$.term',
                      version INT PATH '$.version')) AS base_terms"""
                if view=='dictionary':
                    sql+="""
                    UNION ALL SELECT id,sector,NULL,term,version,'manual',0,-id FROM quality_mic_manual
                    UNION ALL SELECT id,sector,word,term,version,'candidate',1,-id FROM quality_mic_candidates WHERE state='approved'"""
                order='sector,sort_rank,seq'
            elif view in ('pending','rejected'):
                sql="SELECT *, 'candidate' AS source FROM quality_mic_candidates WHERE hits>=%(threshold)s AND state=%(view)s"
                order='hits DESC,last_seen DESC,id DESC'
            elif view=='history':
                sql="""SELECT c.sector,c.word,a.action,a.term,a.reviewer,a.created,a.id,0 AS seq
                       FROM quality_mic_reviews a JOIN quality_mic_candidates c ON c.id=a.candidate
                       UNION ALL SELECT sector,word,action,term,reviewer,created,id,1 FROM quality_mic_edits"""
                order='created DESC,id DESC,seq'
            else:
                raise HTTPException(422,'조회 종류를 확인하세요.')
            source=f'FROM ({sql}) AS terms WHERE {where}'
            def count():
                return db.execute('SELECT COUNT(*) '+source,params).fetchone()[0]
            total=count()
            matched=total
            if view=='dictionary' and (origin or q):
                source+=" AND (%(origin)s='' OR source=%(origin)s) AND instr(term,%(q)s)>0"
                matched=count()
            pages=max(1,(matched+size-1)//size)
            page=min(page,pages)
            params.update(size=size,offset=(page-1)*size)
            rows=db.execute(f'SELECT * {source} ORDER BY {order} LIMIT %(size)s OFFSET %(offset)s',params)
            items=[dict(r) for r in rows]
            for item in items:
                if item.get('source') in ('candidate','manual'):
                    item['id']=int(item['id'])
            return dict(rows=items,sectors=list(store.SECTORS),sector=sector,
                        page=page,pages=pages,total=total,matched=matched)

    @app.post('/quality/terms')
    def decide(request:Request,data:dict):
        name=reviewer(request)
        ident,action=data.get('id'),data.get('action')
        if data.get('source')=='default':
            sector=data.get('sector')
            if sector not in store.SECTORS or ident not in defaults[sector] or action not in ('edit','delete','restore'):
                raise HTTPException(422,'기본 용어와 작업을 확인하세요.')
            with closing(store.database()) as db,db:
                db.lock_write()
                row=next(r for r in base_rows(db,defaults) if r['sector']==sector and r['id']==ident)
                old=row['term']
                if row['version']!=data.get('version') or (old is None)!=(action=='restore'):
                    raise HTTPException(409,'기본 사전이 변경됐습니다. 새로고침하세요.')
                term=None
                if action!='delete':
                    term=ident if action=='restore' else data.get('term')
                    validate(db,defaults,sector,term)
                db.execute('''INSERT INTO quality_mic_defaults(sector,original,term,version) VALUES(%s,%s,%s,1)
                    ON DUPLICATE KEY UPDATE term=VALUES(term),version=version+1''',
                    (sector,ident,term))
                db.execute('INSERT INTO quality_mic_edits(sector,word,action,term,reviewer) VALUES(%s,%s,%s,%s,%s)',
                           (sector,old or ident,action,term,name))
            return dict(ok=True)
        if action in ('add','edit','delete'):
            sector=data.get('sector')
            term=data.get('term') if action!='delete' else None
            with closing(store.database()) as db,db:
                db.lock_write()
                if action=='add':
                    validate(db,defaults,sector,term)
                    db.execute('INSERT INTO quality_mic_manual(sector,term) VALUES(%s,%s)',(sector,term))
                    old=term
                else:
                    source=data.get('source')
                    if source not in ('manual','candidate') or type(ident) is not int:
                        raise HTTPException(422,'사전 항목을 선택하세요.')
                    manual=source=='manual'
                    query=('SELECT * FROM quality_mic_manual WHERE id=%s' if manual else
                           "SELECT * FROM quality_mic_candidates WHERE id=%s AND state='approved'")
                    row=db.execute(query,(ident,)).fetchone()
                    if not row or row['sector']!=sector or row['version']!=data.get('version'):
                        raise HTTPException(409,'사전이 변경됐습니다. 새로고침하세요.')
                    old=row['term']
                    if action=='edit':
                        validate(db,defaults,sector,term)
                        table='quality_mic_manual' if manual else 'quality_mic_candidates'
                        db.execute(f'UPDATE {table} SET term=%s,version=version+1 WHERE id=%s',(term,ident))
                    elif manual:
                        db.execute('DELETE FROM quality_mic_manual WHERE id=%s',(ident,))
                    else:
                        db.execute("UPDATE quality_mic_candidates SET term=NULL,state='rejected',version=version+1 WHERE id=%s",(ident,))
                db.execute('INSERT INTO quality_mic_edits(sector,word,action,term,reviewer) VALUES(%s,%s,%s,%s,%s)',
                           (sector,old,action,term,name))
            return dict(ok=True)
        if type(ident) is not int or action not in ('approve','reject','reopen'):
            raise HTTPException(422,'검토 항목과 작업을 확인하세요.')
        with closing(store.database()) as db, db:
            db.lock_write()
            row=db.execute('SELECT * FROM quality_mic_candidates WHERE id=%s AND hits>=%s',(ident,THRESHOLD)).fetchone()
            if not row:
                raise HTTPException(404,'검토 대상을 찾을 수 없습니다.')
            sector=row['sector']
            if (sector!=data.get('sector') or data.get('version')!=row['version']
                    or (row['state']=='pending')==(action=='reopen')):
                raise HTTPException(409,'검토 상태가 변경됐습니다. 새로고침하세요.')
            term=None
            if action=='approve':
                term=data.get('term')
                validate(db,defaults,sector,term)
            state={'approve':'approved','reject':'rejected','reopen':'pending'}[action]
            db.execute("UPDATE quality_mic_candidates SET state=%s,term=%s,version=version+1 WHERE id=%s",(state,term,ident))
            db.execute("INSERT INTO quality_mic_reviews(candidate,action,term,reviewer) VALUES(%s,%s,%s,%s)",
                       (ident,action,term or row['term'],name))
        return dict(ok=True)

