"""Per-business live operations. No transcripts, raw audio or customer identifiers here."""
import secrets
from datetime import datetime
from fastapi import HTTPException, Request
from app.calls.studio_service import KST

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_calls(
 id INTEGER PRIMARY KEY,uid INTEGER,started INTEGER,updated INTEGER,token TEXT UNIQUE,
 outcome TEXT,turns INTEGER,spoken INTEGER);
CREATE INDEX IF NOT EXISTS studio_calls_today ON studio_calls(uid,started);
CREATE TABLE IF NOT EXISTS studio_labor(uid INTEGER PRIMARY KEY,wage INTEGER,minutes INTEGER);
"""


def midnight(now):
    return int(datetime.fromtimestamp(now,KST).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())


def track(portal,db,uid,data,now,outcome,*,with_status=False):
    previous=data.get('conversation')
    # A new secret invalidates stale feedback buttons after each follow-up.
    token=secrets.token_urlsafe(32)
    digest=portal.digest(token)
    spoken=int('pcm' in data)
    if isinstance(previous,str) and 0<len(previous)<=64:
        changed=db.execute("""UPDATE studio_calls SET updated=?,token=?,outcome=?,turns=turns+1,
                 spoken=spoken+? WHERE uid=? AND token=? AND started>=? AND updated>?
                 AND outcome IN ('ai','review','away')""",
                 (now,digest,outcome,spoken,uid,portal.digest(previous),midnight(now),now-1800))
        if changed.rowcount:return (token,False) if with_status else token
    db.execute("""INSERT INTO studio_calls(uid,started,updated,token,outcome,turns,spoken)
                  VALUES(?,?,?,?,?,1,?)""",(uid,now,now,digest,outcome,spoken))
    return (token,True) if with_status else token


def confirm(portal,db,token,now):
    if not db.execute("""UPDATE studio_calls SET outcome='resolved' WHERE token=? AND outcome='ai'
                          AND updated>? AND started>=?""",(portal.digest(token),now-1800,midnight(now))).rowcount:
        raise HTTPException(409,'이미 종료되었거나 만료된 상담입니다.')
    portal.studio_coach.confirm(db,portal.digest(token))


def report(db,uid,now):
    start=midnight(now)
    counts=dict(ai=0,review=0,away=0,transfer=0,resolved=0)
    hours=[0]*24
    voice=turns=0
    for t,outcome,n,audio in db.execute("""SELECT started,outcome,turns,spoken FROM studio_calls
            WHERE uid=? AND started>=? AND started<=?""",(uid,start,now)):
        counts[outcome]+=1
        hours[(t-start)//3600]+=1
        turns+=n
        voice+=int(audio>0)
    total=sum(counts.values())
    solved=counts['resolved']
    config=db.execute('SELECT wage,minutes FROM studio_labor WHERE uid=?',(uid,)).fetchone()
    wage,minutes=config if config else (15000,5)
    requests=db.execute("""SELECT COUNT(*),SUM(CASE WHEN reply='' THEN 1 ELSE 0 END)
              FROM studio_requests WHERE uid=? AND created>=? AND created<=?""",(uid,start,now)).fetchone()
    pending=db.execute("""SELECT COUNT(*) FROM studio_requests WHERE uid=? AND reply=''
                          AND created>?""",(uid,now-2592000)).fetchone()[0]
    queue=[dict(r) for r in db.execute("""SELECT id,created,reason,question FROM studio_requests
             WHERE uid=? AND reply='' AND created>? ORDER BY created,id LIMIT 5""",(uid,now-2592000))]
    return dict(now=now,total=total,counts=counts,voice=voice,turns=turns,hours=hours,
                rate=round(100*solved/total,1) if total else None,
                transfers=requests[0],replied=requests[0]-(requests[1] or 0),pending=pending,queue=queue,
                wage=wage,minutes=minutes,saved=(solved*wage*minutes+30)//60)


def install(portal):
    @portal.app.get('/api/operations')
    def dashboard(request:Request):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,_=portal.current(db,request)
            return report(db,uid,portal.now())

    @portal.app.post('/api/operations')
    def labor(request:Request,data:dict):
        wage,minutes=data.get('wage'),data.get('minutes')
        if not (type(wage)==type(minutes)==int and 0<=wage<=1000000 and 1<=minutes<=180):
            raise HTTPException(422,'시급은 0~100만원, 상담 시간은 1~180분으로 입력하세요.')
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            db.execute("""INSERT INTO studio_labor(uid,wage,minutes) VALUES(?,?,?)
                 ON CONFLICT(uid) DO UPDATE SET wage=excluded.wage,minutes=excluded.minutes""",(uid,wage,minutes))
            return report(db,uid,portal.now())

    @portal.app.post('/api/service/resolved')
    def resolved(data:dict):
        token=portal.field(data,'conversation',64)
        with portal.database(True) as db:
            confirm(portal,db,token,portal.now())
        return dict(ok=True)
