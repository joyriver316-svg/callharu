"""Follow-up of an in-app recommendation. Store aggregate snapshots only."""
import json
import logging
from fastapi import Request
from app.reports import studio_billing as billing, studio_performance as perf

DAY = 86400
STEPS = (7, 14, 30)
SCHEMA = """
CREATE TABLE IF NOT EXISTS retention_cases(
 uid INTEGER, shown INTEGER, reason TEXT, advice TEXT, tier INTEGER, fee INTEGER,
 baseline TEXT, PRIMARY KEY(uid,shown));
CREATE TABLE IF NOT EXISTS retention_checks(
 uid INTEGER, shown INTEGER, step INTEGER, due INTEGER, visited INTEGER DEFAULT 0,
 result VARCHAR(512), PRIMARY KEY(uid,shown,step));
CREATE INDEX IF NOT EXISTS retention_due ON retention_checks(result,due);
"""


def migrate(db):
    """Widen the indexed snapshot while retaining the existing due-date index."""
    from shared.db import sqlstore
    types = {row[1]: row[2] for row in sqlstore.columns(db, 'retention_checks')}
    if types.get('result') == 'varchar(190)':
        db.execute('ALTER TABLE retention_checks MODIFY COLUMN result VARCHAR(512)')


def window(db, uid, end):
    start = end-7*DAY
    live = db.execute("""SELECT count(*) FROM studio_calls
        WHERE uid=? AND started>=? AND started<?""",(uid,start,end)).fetchone()[0]
    counts = dict(db.execute("""SELECT category,sum(amount) FROM studio_daily
        WHERE uid=? AND day>=? AND day<? AND category IN ('calls','AI 안내','정책 근거 부족')
        GROUP BY category""",(uid,start,end)))
    misses = counts.get('정책 근거 부족',0)
    return dict(calls=live+counts.get('calls',0),questions=misses+counts.get('AI 안내',0),misses=misses)


def price(db,uid,ts):
    period=billing.months(ts)[0]
    tier=billing.tier(db,uid,period)
    return tier,billing.tariff(db,period)[0]['plans'][tier][0] if tier else 0


def start(db,uid,now,tip):
    if not tip:
        return False
    # Repeated views must never restart an open follow-up.
    if db.execute('SELECT 1 FROM retention_checks WHERE uid=? AND due>? LIMIT 1',(uid,now)).fetchone():
        return False
    today=perf.day_start(now)
    tier,fee=price(db,uid,now)
    db.execute('INSERT INTO retention_cases VALUES(?,?,?,?,?,?,?)',
               (uid,now,tip['reason'],tip['text'],tier,fee,json.dumps(window(db,uid,today))))
    db.executemany('INSERT INTO retention_checks(uid,shown,step,due) VALUES(?,?,?,?)',
                   [(uid,now,n,today+(n+1)*DAY) for n in STEPS])
    return True


def activity(db,uid,ts):
    db.execute("""UPDATE retention_checks SET visited=1 WHERE uid=? AND result IS NULL
        AND visited=0 AND due>? AND due<=?""",(uid,ts,ts+7*DAY))


def measure(db,row):
    uid,due=row['uid'],row['due']
    base=json.loads(row['baseline'])
    current=window(db,uid,due)
    tier,fee=price(db,uid,due-1)
    active=bool(row['visited'] or current['calls'])
    kept=active and (not row['tier'] or bool(tier))
    gain=current['calls']-base['calls']
    quality=None
    if min(base['questions'],current['questions'])>=10:
        quality=round(100*(base['misses']/base['questions']-current['misses']/current['questions']),1)
    volume_up=gain>=max(2,base['calls']*.2)
    quality_up=quality is not None and quality>=5
    recovered=kept and (volume_up or quality_up)
    return dict(**current,kept=kept,active=active,paid=bool(tier),gain=gain,quality=quality,
                volumeUp=volume_up,qualityUp=quality_up,recovered=recovered,
                protected=min(row['fee'],fee) if recovered and row['tier'] else 0)


def capture(db,now):
    due=db.execute("""SELECT c.uid,c.shown,c.step,c.due,c.visited,r.baseline,r.tier,r.fee
        FROM retention_checks c JOIN retention_cases r ON r.uid=c.uid AND r.shown=c.shown
        WHERE c.result IS NULL AND c.due<=? AND c.shown>=?""",(now,now-120*DAY)).fetchall()
    for row in due:
        result=measure(db,row)
        db.execute("""UPDATE retention_checks SET result=? WHERE uid=? AND shown=? AND step=?
                   AND result IS NULL""",(json.dumps(result),row['uid'],row['shown'],row['step']))
    for table in ('retention_checks','retention_cases'):
        db.execute(f'DELETE FROM {table} WHERE shown<?',(now-120*DAY,))
    return len(due)


def sync(portal):
    now=portal.now()
    with portal.database() as db:
        pending=db.execute("""SELECT 1 FROM retention_checks WHERE result IS NULL AND due<=?
                              LIMIT 1""",(now,)).fetchone()
        expired=db.execute('SELECT 1 FROM retention_cases WHERE shown<? LIMIT 1',(now-120*DAY,)).fetchone()
    if pending or expired:
        with portal.database(True) as db:
            capture(db,now)


def worker(portal,stop):
    while not stop.is_set():
        try:
            sync(portal)
        except Exception:
            logging.exception('Retention follow-up failed')
        try:
            portal.studio_targets.sync(portal)
        except Exception:
            logging.exception('Business goal tracking failed')
        try:
            portal.studio_watch.sync(portal)
        except Exception:
            logging.exception('HQ risk checks failed')
        stop.wait(900)


def history(db,now):
    records={}
    for row in db.execute("""SELECT r.*,c.step,c.due,c.result,b.profile
            FROM retention_cases r JOIN retention_checks c ON c.uid=r.uid AND c.shown=r.shown
            JOIN businesses b ON b.id=r.uid WHERE r.shown>=?
            ORDER BY r.shown DESC,r.uid,c.step""",(now-90*DAY,)):
        key=(row['uid'],row['shown'])
        if key not in records:
            records[key]=dict(shop=json.loads(row['profile'])['shop'],uid=row['uid'],
                shown=row['shown'],reason=row['reason'],advice=row['advice'],
                tier=billing.NAMES[row['tier']],paid=bool(row['tier']),
                baseline=json.loads(row['baseline']),checks={})
        records[key]['checks'][row['step']]=dict(due=row['due'],
            result=json.loads(row['result']) if row['result'] else None)
    return list(records.values())


def install(portal):
    @portal.app.post('/api/retention/shown')
    def shown(request:Request):
        with portal.database(True) as db:
            uid,_=portal.current(db,request)
            now=portal.now()
            tip=portal.studio_retention.suggestion(db,uid,now)
            return dict(started=start(db,uid,now,tip))

    @portal.app.get('/api/retention/checks')
    def checks(request:Request):
        portal.admin(request)
        sync(portal)
        with portal.database() as db:
            return dict(rows=history(db,portal.now()))
