"""Question-level local S01 coverage and admin review. No audio or full transcript."""
from contextlib import closing
import re
import secrets
import threading

from fastapi import HTTPException, Request
from quality import auth as quality_auth
from quality import store


SCHEMA="""
CREATE TABLE IF NOT EXISTS fixed_daily(
    day TEXT,sector TEXT,kind TEXT,n INTEGER NOT NULL,
    PRIMARY KEY(day,sector,kind));
CREATE TABLE IF NOT EXISTS fixed_questions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,sector TEXT NOT NULL,
    norm TEXT NOT NULL,question TEXT NOT NULL,hits INTEGER NOT NULL DEFAULT 1,
    first_seen TEXT DEFAULT CURRENT_TIMESTAMP,last_seen TEXT DEFAULT CURRENT_TIMESTAMP,
    state TEXT DEFAULT 'pending',answer_id TEXT,reviewed TEXT,revision INTEGER DEFAULT 0,
    UNIQUE(sector,norm));
CREATE INDEX IF NOT EXISTS fixed_review_order ON fixed_questions(sector,state,hits DESC,last_seen DESC);
"""
_lock=threading.Lock()


def key_file():
    return store.DATABASE.parent/'s01-review-key.txt'


def admin(request):
    # Reading the existing session never contacts the login server.
    try:
        if quality_auth.current(request)[0]=='admin':
            return
    except HTTPException as exc:
        if exc.status_code!=401:
            raise
    path=key_file()
    with _lock:
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            with path.open('x',encoding='ascii') as f:
                f.write(secrets.token_urlsafe(24))
        key=path.read_text('ascii').strip()
    supplied=request.headers.get('x-s01-review','')
    if not key or not supplied.isascii() or not secrets.compare_digest(key,supplied):
        raise HTTPException(403,'관리자 확인이 필요합니다.')


def candidate(text,norm):
    # Exclude identifiers instead of retaining masked copies of them.
    if not 2<=len(norm)<=100 or len(text)>120 or not re.search('[가-힣]',norm):
        return False
    if re.search(r'[^\w\s?!.,~？]|_|[0-9]{4}|(?:[공영일이삼사오육칠팔구빵]{6,})',norm):
        return False
    if re.search('전화번호|연락처|주민|계좌|카드번호|비밀번호|이메일|성함|제이름|이름은|예약자|예약번호|생년월일|집주소|동[0-9]+호|병력|진단서|우편번호',norm):
        return False
    if re.search(r'(?:저는|제이름은)?[가-힣]{2,4}(?:입니다|라고합니다|으로예약했|인데요)$',norm):
        return False
    return norm not in ('안녕','안녕하세요','감사합니다','고맙습니다','아니요','여보세요','그래요','좋아요','알겠습니다')


def count(db,sector,kind,text,norm,collect):
    db.execute("""INSERT INTO fixed_daily VALUES(date('now','localtime'),?,?,1)
                  ON CONFLICT(day,sector,kind) DO UPDATE SET n=n+1""",(sector,kind))
    if kind!='miss' or not collect or not candidate(text,norm):
        return
    db.execute("""INSERT INTO fixed_questions(sector,norm,question) VALUES(?,?,?)
        ON CONFLICT(sector,norm) DO UPDATE SET hits=hits+1,last_seen=CURRENT_TIMESTAMP,
        state='pending',answer_id=NULL,reviewed=NULL
        WHERE state!='excluded'""",(sector,norm,text.strip()))


def checked(db,sector,item):
    if not isinstance(item,dict) or type(item.get('id')) is not int or type(item.get('revision')) is not int:
        raise HTTPException(422,'검토할 질문을 선택하세요.')
    row=db.execute('SELECT * FROM fixed_questions WHERE sector=? AND id=? AND revision=?',
                   (sector,item['id'],item['revision'])).fetchone()
    if not row:
        raise HTTPException(409,'이미 처리된 질문입니다. 목록을 새로 열어 주세요.')
    return row


def approve(db,sector,item,answer,aliases,normalize):
    row=checked(db,sector,item)
    if row['state']!='pending':
        raise HTTPException(409,'검토 대기 중인 질문만 등록할 수 있습니다.')
    if row['norm'] not in map(normalize,aliases):
        raise HTTPException(422,'검토한 질문을 질문 표현에 포함하세요.')
    db.execute("""UPDATE fixed_questions SET state='approved',answer_id=?,reviewed=CURRENT_TIMESTAMP,
                  revision=revision+1 WHERE id=?""",(answer,row['id']))


def install(app,database):
    @app.get('/quality/fixed/stats')
    def stats(days:int=30):
        if days not in (0,1,7,30):
            raise HTTPException(422,'조회 기간을 선택하세요.')
        result={s:dict(sector=s,fixed=0,hybrid=0,miss=0,unavailable=0,pending=0) for s in store.SECTORS}
        with closing(database()) as db:
            db.execute('BEGIN')
            for sector,kind,n in db.execute("""SELECT sector,kind,sum(n) FROM fixed_daily
                    WHERE ?=0 OR day>=date('now','localtime',?) GROUP BY sector,kind""",(days,f'{1-days} days')):
                if sector in result:
                    result[sector][kind]=n
            for sector,n in db.execute("SELECT sector,count(*) FROM fixed_questions WHERE state='pending' GROUP BY sector"):
                if sector in result:
                    result[sector]['pending']=n
        for item in result.values():
            hits=item['fixed']+item['hybrid']
            item['total']=hits+item['miss']+item['unavailable']
            item['rate']=round(hits*100/item['total'],1) if item['total'] else None
        return list(result.values())

    @app.get('/quality/fixed/questions')
    def questions(request:Request,sector:str,state:str='pending',q:str='',page:int=1):
        admin(request)
        if sector not in store.SECTORS or state not in ('pending','excluded','approved') or not 1<=page<=100000 or len(q)>120:
            raise HTTPException(422,'조회 조건을 확인하세요.')
        with closing(database()) as db:
            db.execute('BEGIN')
            where=" FROM fixed_questions WHERE sector=? AND state=? AND instr(replace(question,' ',''),?)>0"
            args=(sector,state,q.replace(' ',''))
            n=db.execute('SELECT count(*)'+where,args).fetchone()[0]
            page=min(page,max(1,(n+9)//10))
            rows=db.execute("""SELECT id,revision,question,hits,answer_id,
                         datetime(last_seen,'localtime') AS last,datetime(reviewed,'localtime') AS reviewed"""+where+
                         ' ORDER BY hits DESC,last_seen DESC,id DESC LIMIT 10 OFFSET ?',(*args,10*(page-1)))
            return dict(total=n,page=page,rows=[dict(r) for r in rows])

    @app.post('/quality/fixed/questions')
    def review(request:Request,data:dict):
        admin(request)
        sector,action=data.get('sector'),data.get('action')
        if sector not in store.SECTORS or action not in ('exclude','reopen','remove'):
            raise HTTPException(422,'업종과 작업을 확인하세요.')
        with closing(database()) as db,db:
            db.execute('BEGIN IMMEDIATE')
            row=checked(db,sector,data)
            if action=='remove':
                db.execute('DELETE FROM fixed_questions WHERE id=?',(row['id'],))
            else:
                if row['state']!=('pending' if action=='exclude' else 'excluded'):
                    raise HTTPException(409,'질문 상태가 변경되었습니다.')
                db.execute("""UPDATE fixed_questions SET state=?,revision=revision+1,
                              reviewed=CURRENT_TIMESTAMP WHERE id=?""",
                           ('excluded' if action=='exclude' else 'pending',row['id']))
        return dict(ok=True)
