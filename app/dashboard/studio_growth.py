"""Per-business KST aggregates for paired voice practice. No audio or transcript."""
from datetime import datetime, timedelta, timezone
from fastapi import Request, Query
from app.stores import studio_questions as sq
from app.stores import studio_knowledge as knowledge

KST=timezone(timedelta(hours=9))
SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_growth (
 uid INTEGER NOT NULL, day TEXT NOT NULL, ref TEXT NOT NULL, reason TEXT NOT NULL,
 `trials` INTEGER NOT NULL, initial INTEGER NOT NULL, correct INTEGER NOT NULL,
 learned INTEGER NOT NULL, PRIMARY KEY(uid,day,ref,reason)
);
"""


def migrate(db):
    from shared.db import sqlstore
    # A table made before the column was quoted carries another table's prefix in the column's name.
    for row in sqlstore.columns(db,'studio_growth').fetchall():
        if row[1]!='trials' and row[1].endswith('_trials'):
            db.execute(f'ALTER TABLE studio_growth RENAME COLUMN `{row[1]}` TO `trials`')


def local_day(timestamp):
    return datetime.fromtimestamp(timestamp,KST).date()


def record(db,uid,ref,turns,timestamp):
    day=local_day(timestamp).isoformat()
    db.executemany("""INSERT INTO studio_growth VALUES(?,?,?,?,?,?,?,?)
        ON CONFLICT(uid,day,ref,reason) DO UPDATE SET
        `trials`=`trials`+excluded.trials,initial=initial+excluded.initial,
        correct=correct+excluded.correct,learned=learned+excluded.learned""",
        [(uid,day,ref,t['before']['reason'] if not t['before']['correct'] else t['reason'],
          1,int(t['before']['correct']),int(t['correct']),int(bool(t['changes']))) for t in turns])


def summarize(db,uid,timestamp,days,items):
    today=local_day(timestamp)
    daily={(today-timedelta(days=i)).isoformat():dict(trials=0,initial=0,correct=0,learned=0)
           for i in range(days)}
    by_ref={item['ref']:item for item in items}
    errors={}
    for row in db.execute('SELECT * FROM studio_growth WHERE uid=? AND day BETWEEN ? AND ?',
                          (uid,min(daily),max(daily))):
        d=daily[row['day']]
        for name in d:d[name]+=row[name]
        if row['reason']=='일치':continue
        ref,reason=row['ref'],row['reason']
        item=by_ref.get(ref)
        err=errors.setdefault((ref,reason),dict(ref=ref,reason=reason,count=0,remaining=0,
            question=item['question'] if item else '삭제된 자료',active=bool(item)))
        err['count']+=row['trials']
        err['remaining']+=row['trials']-row['correct']
    recurring=sorted((e for e in errors.values() if e['count']>=2),
                     key=lambda x:(-x['remaining'],-x['count'],x['ref']))
    return dict(daily=[dict(day=k,**v) for k,v in daily.items()],errors=recurring)


def install(portal):
    @portal.app.get('/api/growth')
    def growth(request:Request,days:int=Query(7,ge=1,le=30)):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,profile=portal.current(db,request)
            return snapshot(db,uid,profile,portal.now(),days)


def snapshot(db,uid,profile,timestamp,days=7):
    items=sq.load(db,uid)
    docs=knowledge.sources(db,uid)
    result=summarize(db,uid,timestamp,days,items)
    gaps=[]
    seen=set()
    for item in items:
        name=sq.key(item['question'])
        if name in seen:continue
        seen.add(name)
        if sq.resolve(item,docs,profile)['review']:
            gaps.append({k:item[k] for k in ('ref','question','name','aspect')})
    pending=sum(d['kind']=='문서' and 'expectedQuestions' not in d['facts'][0] for d in docs)
    return dict(**result,gaps=gaps,pending=pending,total=len(seen))
