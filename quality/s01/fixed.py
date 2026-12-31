"""Local S01 answer overrides. Published clips and text change atomically."""
import asyncio
from contextlib import closing
from functools import lru_cache
import threading
import io
import json
import re
import sqlite3
import time
import uuid
import wave

from fastapi import HTTPException, Request, Response
from quality.s01 import fixed_review as review
from quality.s01 import mic_intent as intent
from quality.s01 import mic_voice as voice
from quality import store


def database():
    from quality.s01 import shops as quality_shops
    db=store.database()
    db.executescript(review.SCHEMA+quality_shops.SCHEMA+"""
      CREATE TABLE IF NOT EXISTS fixed_answers(
        sector TEXT, id TEXT, version TEXT, data TEXT, pcm BLOB,
        PRIMARY KEY(sector,id));
      CREATE TABLE IF NOT EXISTS s01_base_audio(
        sector TEXT, id TEXT, text TEXT, pcm BLOB, PRIMARY KEY(sector,id));
      CREATE TABLE IF NOT EXISTS fixed_counts(
        sector TEXT, id TEXT, hits INTEGER, elapsed INTEGER,
        PRIMARY KEY(sector,id));
    """)
    return db


def defaults(sector):
    items=dict(intent.catalog().get(sector,{}))
    items.update({key+'시간':v for (s,key),v in intent.durations().items() if s==sector})
    if sector=='미용실':
        items.update(intent.CLARIFY)
    rows={}
    for key,text in items.items():
        name=key
        if key in intent.SERVICES.get(sector,{}):
            name+=' 가격'
        elif key.endswith('시간') and key[:-2] in intent.SERVICES.get(sector,{}):
            name=key[:-2]+' 소요 시간'
        elif key in intent.CLARIFY:
            name+=' 종류 확인'
        rows[key]=dict(id=key,name=name,aliases=[],text=text,follow='',version='0',base=True)
    return rows


def entries(db,sector):
    rows=defaults(sector)
    for row in db.execute('SELECT id,version,data FROM fixed_answers WHERE sector=?',(sector,)):
        key=row['id']
        if row['data'] is None:
            rows.pop(key,None)
        else:
            rows[key]=dict(json.loads(row['data']),id=key,version=row['version'],base=key in rows)
    return rows


def normalize(text):
    return re.sub(r'[\s?？.!~,]','',text).replace('커트','컷').casefold()


def builtin(sector,question):
    q=normalize(question).replace('여자컷','여성컷').replace('남자컷','남성컷')
    for service in intent.SERVICES.get(sector,{}):
        if not q.startswith(service):
            continue
        suffix=re.sub(r'^(?:은|는)','',q[len(service):])
        duration=r'(?:(?:소요)?시간(?:이|은|을)?(?:알려주세요|얼마나걸려요|얼마나걸리나요|어떻게되나요|어떻게돼요)?|얼마나걸려요|얼마나걸리나요)'
        if re.fullmatch(duration,suffix):
            return [service+'시간']
        if re.fullmatch(r'(?:(?:가격|비용|요금)(?:과|이랑|하고|및|그리고)|(?:가격이)?얼마(?:고|이고|이며|예요그리고))'+duration,suffix):
            return [service,service+'시간']
        if re.fullmatch(r'(?:소요)?시간(?:과|이랑|하고|및|그리고)(?:가격|비용|요금)'+intent.TAIL,suffix):
            return [service+'시간',service]
    plan=intent.route(sector,question)
    if not plan:
        return []
    first,extra=plan
    key=next((k for k,v in defaults(sector).items() if v['text']==first),None)
    if not key:
        return []
    return [key]+([key+'시간' if key in intent.SERVICES.get(sector,{}) else '휴무일'] if extra else [])


def audio(db,sector,row):
    if row['version']=='0':
        override=db.execute('SELECT pcm FROM s01_base_audio WHERE sector=? AND id=? AND text=?',
                            (sector,row['id'],row['text'])).fetchone()
        if override:
            return override[0]
        try:
            return voice.clip_path(row['text']).read_bytes()
        except OSError:
            return None
    return db.execute('SELECT pcm FROM fixed_answers WHERE sector=? AND id=? AND version=?',
                      (sector,row['id'],row['version'])).fetchone()[0]


def match(sector,rows,question):
    q=normalize(question)
    keys=builtin(sector,question)
    if keys:
        return keys
    aliases={normalize(a):k for k,row in rows.items() for a in row['aliases']}
    if q in aliases:
        return [aliases[q]]
    # Only join two independently recognized, complete intents.
    for sep in re.finditer('그리고|이랑|하고|및|과|와|랑',q):
        left,right=q[:sep.start()],q[sep.end():]
        a=[aliases[left]] if left in aliases else builtin(sector,left)
        b=[aliases[right]] if right in aliases else builtin(sector,right)
        if len(a)==len(b)==1 and a!=b and not set(a+b).intersection(intent.CLARIFY):
            return a+b
    return []


def resolve(sector,question,collect=None,shop=None,context=None):
    # A read-only lookup (previews/tests) never changes coverage.
    with closing(database()) as db,db:
        db.execute('BEGIN IMMEDIATE' if collect is not None else 'BEGIN')
        rows=entries(db,sector)
        if shop:
            from quality.s01 import shops as quality_shops
            parts=quality_shops.parts(db,sector,shop,question,rows,context if context is not None else [])
            if collect is not None:
                hit=parts and parts[0][0]['id']!='확인'
                review.count(db,sector,'fixed' if hit else 'miss',question,normalize(question),collect)
            return parts
        keys=match(sector,rows,question)
        parts=[]
        kind='miss'
        if keys and all(k in rows for k in keys):
            parts=[(rows[k],audio(db,sector,rows[k])) for k in keys]
            if any(not pcm or len(pcm)%2 for _,pcm in parts):
                parts=[]
                kind='unavailable'
            else:
                kind='hybrid' if len(parts)==1 and parts[0][0]['follow'] else 'fixed'
        elif keys:
            # Removed defaults cannot be registered as new aliases.
            kind='unavailable'
        if collect is not None:
            review.count(db,sector,kind,question,normalize(question),collect)
        return parts


def record(sector,parts,ms):
    with closing(database()) as db,db:
        db.executemany("""INSERT INTO fixed_counts VALUES(?,?,1,?)
            ON CONFLICT(sector,id) DO UPDATE SET hits=hits+1,elapsed=elapsed+excluded.elapsed""",
            [(sector,r['id'],ms) for r,_ in parts])


async def reply(ws,sector,heard,timing,source,guide,collect=False,shop=None):
    context=[]
    start=time.monotonic()
    try:
        parts=await asyncio.to_thread(resolve,sector,heard,collect,shop,context)
    except sqlite3.Error:
        await ws.send_json(dict(diagnostic='질문 통계 저장 실패 · 로컬 DB를 확인하세요.'))
        parts=await asyncio.to_thread(resolve,sector,heard,None,shop,context)
    if not parts:
        timing['route']='fallback'
        return await voice.generated(ws,source(heard,context) if shop else source(heard),timing,True,True,guide)
    timing['items']=[row.get('name',row['id']) for row,_ in parts]
    if shop:
        timing['templates']=[row['template'] for row,_ in parts if row.get('template')]
    timing['lookup']=round((time.monotonic()-start)*1000)
    first,pcm=parts[0]
    class Output:
        elapsed=None
        async def send_json(self,msg):
            await ws.send_json(msg)
            if 'audio' in msg and self.elapsed is None:
                self.elapsed=round((time.monotonic()-start)*1000)
    output=Output()
    if len(parts)==1 and first['follow']:
        timing['route']='hybrid'
        detail=await voice.generated(output,source(first['follow']),timing,True,True,first['text'],pcm)
        answer=first['text']+' '+detail
    else:
        timing['route']='fixed'
        jobs=asyncio.Queue()
        for item,clip in parts:
            jobs.put_nowait((item['text'],start,clip))
        jobs.put_nowait(None)
        answer=' '.join(r['text'] for r,_ in parts)
        await ws.send_json(dict(turns=[dict(role='haru',text=answer)]))
        await voice.play(output,jobs,timing,pcm,len(parts))
    if shop:
        return answer
    try:
        await asyncio.to_thread(record,sector,parts,output.elapsed)
    except sqlite3.Error:
        pass
    return answer


def require(ok,message,code=422):
    if not ok:
        raise HTTPException(code,message)


def settings(data):
    fields={}
    for key,limit in [('name',48),('text',200),('follow',120)]:
        value=data.get(key,'')
        require(isinstance(value,str) and len(value.strip())<=limit,'글자 수를 확인하세요.')
        fields[key]=value.strip()
    require(fields['name'] and fields['text'],'의도와 답변을 입력하세요.')
    aliases=data.get('aliases',[])
    require(isinstance(aliases,list) and len(aliases)<=30,'표현은 최대 30개입니다.')
    require(all(isinstance(q,str) and 0<len(q)<=120 and normalize(q) for q in aliases),'질문 표현을 확인하세요.')
    fields['aliases']=list(dict.fromkeys(q.strip() for q in aliases))
    return fields


def validate(db,sector,key,version,fields):
    rows=entries(db,sector)
    row=rows.get(key)
    if version is not None:
        require(row and row['version']==version,'다른 창에서 변경했습니다. 다시 열어 주세요.',409)
    if fields is None:
        return
    if not row or not row['base']:
        require(fields['aliases'],'직접 등록할 때 질문 표현을 한 개 이상 입력하세요.')
    for other,r in rows.items():
        if key==other:
            continue
        require(normalize(r['name'])!=normalize(fields['name']),'같은 이름의 의도가 있습니다.',409)
        require(not set(map(normalize,r['aliases'])).intersection(map(normalize,fields['aliases'])),
                '다른 의도에 같은 질문 표현이 있습니다.',409)
    for q in fields['aliases']:
        match=builtin(sector,q)
        require(not match or match==[key],'기본 질문과 겹칩니다. 해당 기본 답변을 수정하세요.',409)


# Keep only recent draft audio in memory so saving publishes the same take.
render_lock=threading.Lock()


@lru_cache(maxsize=8)
def render(text):
    return render_fresh(text)


def render_fresh(text):
    import numpy as np
    import soxr
    from quality.s02 import stt
    prices=re.findall(r'\d+원',stt.normalize(text))
    try:
        for _ in range(5 if prices else 1):
            pcm=voice.quality_direct.synthesize('own',voice.spoken(text))
            if not prices:
                return pcm
            samples=np.frombuffer(pcm+bytes(-len(pcm)%320),'<i2')
            with stt.LOCK:
                heard=stt.transcribe('sensevoice',soxr.resample(samples,8000,16000))
            if re.findall(r'\d+원',stt.normalize(heard))==prices:
                return pcm
    except (RuntimeError,ValueError,OSError,voice.quality_direct.VoiceError) as exc:
        raise HTTPException(422,'로컬 음성 합성에 실패했습니다. 문장이나 모델을 확인하세요.') from exc
    raise HTTPException(422,'금액을 정확히 읽었는지 확인할 수 없어 저장하지 않았습니다. 문구를 바꿔 주세요.')


def wav_response(pcm):
    out=io.BytesIO()
    with wave.open(out,'wb') as f:
        f.setparams((1,2,8000,0,'NONE','not compressed'))
        f.writeframes(pcm)
    return Response(out.getvalue(),media_type='audio/wav')



def install(app):
    from quality.s01 import shops as quality_shops
    from quality.s01 import cache as quality_cache
    quality_cache.install(app)
    quality_shops.install(app)
    review.install(app,database)

    @app.get('/quality/fixed')
    def listing(sector:str):
        require(sector in store.SECTORS,'업종을 확인하세요.')
        with closing(database()) as db:
            db.execute('BEGIN')
            rows=entries(db,sector)
            for row in rows.values():
                row.update(hits=0,avg=None)
                row['ready']=bool(audio(db,sector,row))
            for stat in db.execute('SELECT * FROM fixed_counts WHERE sector=?',(sector,)):
                if stat['id'] in rows:
                    rows[stat['id']].update(hits=stat['hits'],avg=round(stat['elapsed']/stat['hits']))
            deleted=[dict(id=r['id'],version=r['version']) for r in db.execute(
                'SELECT id,version FROM fixed_answers WHERE sector=? AND data IS NULL',(sector,))]
            return dict(rows=list(rows.values()),sectors=store.SECTORS,deleted=deleted)

    @app.get('/quality/fixed/audio')
    def preview(sector:str,key:str):
        require(sector in store.SECTORS,'업종을 확인하세요.')
        with closing(database()) as db:
            db.execute('BEGIN')
            row=entries(db,sector).get(key)
            pcm=audio(db,sector,row) if row else None
        require(pcm,'저장된 음성이 없습니다.',404)
        return wav_response(pcm)

    @app.post('/quality/fixed/preview')
    def draft(data:dict):
        text=data.get('text')
        require(isinstance(text,str) and 0<len(text.strip())<=200,'답변을 200자 이내로 입력하세요.')
        with render_lock:
            return wav_response(render(text.strip()))

    @app.post('/quality/fixed')
    def change(request:Request,data:dict):
        sector,key,action=data.get('sector'),data.get('id'),data.get('action')
        require(sector in store.SECTORS and action in ('save','delete','restore'),'업종과 작업을 확인하세요.')
        version=data.get('version')
        new=key is None
        if new:
            require(action=='save' and version is None,'등록 정보를 확인하세요.')
            key=uuid.uuid4().hex
        else:
            require(isinstance(key,str) and isinstance(version,str),'수정할 항목을 선택하세요.')
        item=data.get('review')
        if item is not None:
            review.admin(request)
            require(action=='save','질문은 저장할 때만 승인할 수 있습니다.')
        fields=settings(data) if action=='save' else None
        pcm=None
        if fields:
            with closing(database()) as db:
                db.execute('BEGIN')
                validate(db,sector,key,version,fields)
                if item is not None:
                    review.checked(db,sector,item)
                current=entries(db,sector).get(key)
                if current and current['text']==fields['text']:
                    pcm=audio(db,sector,current)
            if not pcm:
                with render_lock:
                    pcm=render(fields['text'])
        with closing(database()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if action=='restore':
                result=db.execute('DELETE FROM fixed_answers WHERE sector=? AND id=? AND version=? AND data IS NULL',
                                  (sector,key,version))
                require(result.rowcount==1,'이미 변경된 항목입니다.',409)
            else:
                validate(db,sector,key,version,fields)
                if item is not None:
                    review.approve(db,sector,item,key,fields['aliases'],normalize)
                if action=='delete' and key not in defaults(sector):
                    db.execute('DELETE FROM fixed_answers WHERE sector=? AND id=?',(sector,key))
                    db.execute('DELETE FROM fixed_counts WHERE sector=? AND id=?',(sector,key))
                else:
                    db.execute('INSERT OR REPLACE INTO fixed_answers VALUES(?,?,?,?,?)',
                               (sector,key,uuid.uuid4().hex,json.dumps(fields,ensure_ascii=False) if fields else None,pcm))
        return dict(id=key)
