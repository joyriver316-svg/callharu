"""Observe completed HQ actions at fixed KST checkpoints, without sending anything."""
from datetime import date, timedelta
import json
from fastapi import HTTPException

STRATEGIES = ('ads','convert','retain')
DAYS = (7,14,30)
SCHEMA = """
CREATE TABLE IF NOT EXISTS goal_cohorts(day TEXT PRIMARY KEY, state TEXT);
CREATE TABLE IF NOT EXISTS goal_actions(
 goal INTEGER, day TEXT, strategy TEXT, baseline TEXT, PRIMARY KEY(goal,day,strategy));
CREATE TABLE IF NOT EXISTS goal_reviews(
 goal INTEGER, day TEXT, strategy TEXT, horizon INTEGER, result TEXT,
 PRIMARY KEY(goal,day,strategy,horizon));
"""


def shift(day, days):
    return (date.fromisoformat(day)+timedelta(days=days)).isoformat()


def rates(first,last,key):
    # Ads target new signups. Other actions target the existing trial population.
    paid, trial = set(first['paid']), set(first['trial'])
    if key=='ads':
        trial=set(last.get('joined',[]))-set(first.get('joined',[]))
    end = set(last['paid'])
    return dict(trials=len(trial), customers=len(paid),
                conversion=round(len(trial & end)*100/len(trial),2) if trial else None,
                churn=round(len(paid-end)*100/len(paid),2) if paid else None)


def observe(db,day,state,row,spent):
    db.execute('INSERT OR REPLACE INTO goal_cohorts VALUES(?,?)',(day,json.dumps(state)))
    db.execute('DELETE FROM goal_cohorts WHERE day<?',(shift(day,-31),))
    # Keep the final observation on each checkpoint day. Never attribute a later observation to a missed day.
    for n in DAYS:
        start=shift(day,-n)
        for goal,key,raw in db.execute('SELECT goal,strategy,baseline FROM goal_actions WHERE day=?',(start,)):
            base=json.loads(raw)
            before=base['before'][str(n)]
            after=rates(base['state'],state,key)
            current=row['profit']-base['fixed']-(spent if spent is not None else base['budget'])
            diff=current-base['profit']
            result=dict(before=before,after=after,profit=current,delta=diff,
                        estimated=bool(row['estimates'] or (spent is None and base['budget']) or base['estimated']))
            db.execute('INSERT OR REPLACE INTO goal_reviews VALUES(?,?,?,?,?)',
                       (goal,start,key,n,json.dumps(result)))
    # Only aggregate metrics are needed after day 30.
    for goal,start,key,raw in db.execute('SELECT goal,day,strategy,baseline FROM goal_actions WHERE day<? AND baseline LIKE ?',
                                         (shift(day,-30),'%"state"%')).fetchall():
        base=json.loads(raw)
        base.pop('state',None)
        db.execute('UPDATE goal_actions SET baseline=? WHERE goal=? AND day=? AND strategy=?',
                   (json.dumps(base),goal,start,key))


def action(db,goal,g,r,state,data,advice):
    key=data['task']
    if key not in STRATEGIES:
        return
    ident=(goal,r['day'],key)
    if not data['done']:
        db.execute('DELETE FROM goal_actions WHERE goal=? AND day=? AND strategy=?',ident)
        return
    if db.execute('SELECT 1 FROM goal_actions WHERE goal=? AND day=? AND strategy=?',ident).fetchone():
        return
    if key!=advice['best']:
        raise HTTPException(409,'추천 전략이 바뀌었습니다. 새로고침 후 확인하세요.')
    before={}
    for n in DAYS:
        prev=db.execute('SELECT state FROM goal_cohorts WHERE day=?',(shift(r['day'],-n),)).fetchone()
        before[n]=rates(json.loads(prev[0]),state,key) if prev else None
    base=dict(monthly=dict(conversion=r.get('conversion'),churn=r.get('churn')),state=state,before=before,profit=r['profit'],fixed=g['fixed'],budget=g['budget'],
              estimated=bool(r['estimates'] or (r['spent'] is None and g['budget'])))
    db.execute('INSERT INTO goal_actions VALUES(?,?,?,?)',(*ident,json.dumps(base)))


def summary(db,day):
    entries=[]
    scores={k:[] for k in STRATEGIES}
    records=db.execute('SELECT goal,day,strategy,baseline FROM goal_actions WHERE day>=? ORDER BY day DESC,goal DESC',
                       (shift(day,-120),)).fetchall()
    reviews={(goal,start,k,n):json.loads(raw) for goal,start,k,n,raw in db.execute(
        'SELECT goal,day,strategy,horizon,result FROM goal_reviews WHERE day>=?',(shift(day,-120),))}
    # Avoid counting the same observation multiple times for repeated daily tasks.
    boundary={k:day for k in STRATEGIES}
    for goal,start,key,raw in records:
        base=json.loads(raw)
        checks=[]
        vote=None
        for n in DAYS:
            due=shift(start,n)
            row=reviews.get((goal,start,key,n))
            checks.append(dict(days=n,due=due,metrics=row,missed=not row and due<day))
            if not row or not row['before'] or due>boundary[key] or due>=day:
                continue
            a,b=row['before'],row['after']
            if min(a['trials'],b['trials'],a['customers'],b['customers'])<5:
                continue
            if any(shift(start,-n)<=other<=due and strategy!=key for _,other,strategy,_ in records):
                continue
            if row['estimated']:
                continue
            conv=b['conversion']-a['conversion']
            retention=a['churn']-b['churn']
            primary=retention if key=='retain' else conv
            vote=(n,1 if primary>0 and min(conv,retention)>=0 and row['delta']>0 else
                  -1 if primary<0 and row['delta']<0 else 0)
        if vote:
            boundary[key]=start
            scores[key].append(vote[1])
        entries.append(dict(goal=goal,day=start,key=key,monthly=base['monthly'],profit=base['profit'],checks=checks,vote=vote))
    weights={k:round(1+sum(v)/(len(v)+2)*.15,4) for k,v in scores.items()}
    return dict(entries=entries,weights=weights,samples={k:len(v) for k,v in scores.items()})
