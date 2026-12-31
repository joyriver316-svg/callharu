"""Owner-reviewed what-if projections and measurements on served policy versions."""
from datetime import datetime
import hashlib
import json
import re
from fastapi import HTTPException
from app.calls import studio_service as service
from app.reports import studio_performance as perf
from app.stores import studio_learning as learn

SCHEMA="""
CREATE TABLE IF NOT EXISTS coach_sessions(
 call_id INTEGER PRIMARY KEY,uid INTEGER,experiment INTEGER,gap TEXT,version TEXT);
CREATE TABLE IF NOT EXISTS coach_gaps(
 uid INTEGER,period TEXT,topic TEXT,n INTEGER,PRIMARY KEY(uid,period,topic));
CREATE TABLE IF NOT EXISTS coach_previews(
 uid INTEGER PRIMARY KEY,signature TEXT,created INTEGER,forecast TEXT);
CREATE TABLE IF NOT EXISTS coach_changes(
 id INTEGER PRIMARY KEY,uid INTEGER,topic TEXT,applied INTEGER,version TEXT,forecast TEXT,
 started INTEGER DEFAULT 0,total INTEGER DEFAULT 0,solved INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS coach_owner ON coach_changes(uid,id);
"""
WINDOW=30*perf.DAY


def track(portal,db,uid,token,version,topic,now):
    # A conversation token rotates on follow-ups. Only the final outcome counts.
    cid,start=db.execute('SELECT id,started FROM studio_calls WHERE uid=? AND token=?',
                         (uid,portal.digest(token))).fetchone()
    old=db.execute('SELECT experiment,gap FROM coach_sessions WHERE call_id=? AND uid=?',(cid,uid)).fetchone()
    experiment,previous=old if old else (None,'')
    if not old:
        change=db.execute('SELECT id,version,started FROM coach_changes WHERE uid=? ORDER BY id DESC LIMIT 1',(uid,)).fetchone()
        if change and change[1]==version and (not change[2] or now<change[2]+WINDOW):
            experiment=change[0]
            db.execute("""UPDATE coach_changes SET total=total+1,started=CASE WHEN started=0 THEN ? ELSE started END
                        WHERE id=? AND uid=?""",(now,experiment,uid))
    if previous!=topic:
        period=datetime.fromtimestamp(start,service.KST).strftime('%Y-%m')
        if previous:
            db.execute('UPDATE coach_gaps SET n=n-1 WHERE uid=? AND period=? AND topic=?',(uid,period,previous))
        if topic:
            db.execute("""INSERT INTO coach_gaps VALUES(?,?,?,1)
                        ON CONFLICT(uid,period,topic) DO UPDATE SET n=n+1""",(uid,period,topic))
    db.execute('REPLACE INTO coach_sessions VALUES(?,?,?,?,?)',(cid,uid,experiment,topic,version))


def confirm(db,digest):
    db.execute("""UPDATE coach_changes SET solved=solved+1 WHERE id IN
       (SELECT s.experiment FROM coach_sessions s JOIN studio_calls c ON s.call_id=c.id AND s.uid=c.uid
        WHERE c.token=? AND c.outcome='resolved')""",(digest,))


def clean(db,now):
    db.execute('DELETE FROM coach_sessions WHERE call_id IN (SELECT id FROM studio_calls WHERE started<=?)',(now-WINDOW,))
    db.execute('DELETE FROM coach_previews WHERE created<?',(now-1800,))
    db.execute('DELETE FROM coach_changes WHERE applied<?',(now-400*perf.DAY,))
    db.execute('DELETE FROM coach_gaps WHERE period<?',(datetime.fromtimestamp(now-400*perf.DAY,service.KST).strftime('%Y-%m'),))


def baseline(db,uid,r,topic):
    m=r['current']
    row=db.execute('SELECT n FROM coach_gaps WHERE uid=? AND period=? AND topic=?',(uid,r['period'],topic)).fetchone()
    return dict(period=r['period'],total=m['total'],solved=m['solved'],rate=m['rate'],
                wage=m['wage'],minutes=m['minutes'],eligible=min(row[0] if row else 0,m['total']-m['solved']))


def estimate(base,share,matched):
    n=base['total']
    extra=base['eligible']*share/100 if matched else 0
    return dict(**base,matched=matched,share=share,extra=round(extra,2),
                expected=round((base['solved']+extra)*100/n,1) if n else None,
                added=round(extra*base['minutes']*base['wage']/60))


def signature(revision,topic,text,share,base):
    return hashlib.sha256(json.dumps([revision,topic,text,share,base],sort_keys=True).encode()).hexdigest()


def simulate(portal,request,uid,p,docs,items,learned,topic,text,share,base,rev):
    question={'수하물':'수하물은 몇 킬로까지 가능한가요?'}.get(topic) or perf.EXTRA.get(topic) or perf.gaps.TOPICS[topic][1]
    expected=learn.route(question,items,learned)
    hit=portal.consult(p,docs,expected,question)
    matched=(not hit['review'] and hit['topic']==topic and hit['answer']==text
             and not re.search(r'담당자|직원에게|확인.{0,4}필요|문의해|미정|모르겠|알 수 없',text))
    forecast=estimate(base,share,matched)
    with portal.database(True) as db:
        owner,profile=portal.current(db,request)
        if owner!=uid or service.state(portal,db,uid,profile)[2]!=rev:
            raise HTTPException(409,'정책이 변경되었습니다. 다시 열어 주세요.')
        db.execute('REPLACE INTO coach_previews VALUES(?,?,?,?)',
                   (uid,signature(rev,topic,text,share,base),portal.now(),json.dumps(forecast)))
    return dict(**forecast,question=question,answer=hit['answer'])


def commit(portal,db,uid,p,topic,text,share,base,rev):
    preview=db.execute('SELECT signature,created,forecast FROM coach_previews WHERE uid=?',(uid,)).fetchone()
    if not preview or preview[1]<portal.now()-1800 or preview[0]!=signature(rev,topic,text,share,base):
        raise HTTPException(409,'문구나 집계가 변경되었거나 예상치가 만료되었습니다. 다시 계산해 주세요.')
    version=service.state(portal,db,uid,p)[2]
    db.execute('INSERT INTO coach_changes(uid,topic,applied,version,forecast) VALUES(?,?,?,?,?)',
               (uid,topic,portal.now(),version,preview[2]))
    db.execute('DELETE FROM coach_previews WHERE uid=?',(uid,))


def results(db,uid,revision,now):
    rows=db.execute('SELECT * FROM coach_changes WHERE uid=? ORDER BY id DESC LIMIT 8',(uid,))
    out=[]
    for row in rows:
        base=json.loads(row['forecast'])
        n,solved=row['total'],row['solved']
        gain=(solved-n*base['solved']/base['total']) if n and base['total'] else None
        closed=bool(out or row['version']!=revision or (row['started'] and now>=row['started']+WINDOW))
        out.append(dict(topic=row['topic'],applied=row['applied'],started=row['started'],closed=closed,
                        total=n,solved=solved,forecast=base,rate=round(100*solved/n,1) if n else None,
                        saved=round(solved*base['minutes']*base['wage']/60),
                        added=round(gain*base['minutes']*base['wage']/60) if gain is not None else None,
                        comparable=round(gain*base['total']/n*base['minutes']*base['wage']/60) if gain is not None else None))
    return out
