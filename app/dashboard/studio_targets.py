"""Monthly business plans and daily KST observations, shared by HQ admins."""
import calendar
import json
import math
from datetime import datetime

from fastapi import HTTPException, Request
from app.dashboard import studio_goal_coach as coach, studio_goal_impact as impact
from app.reports.studio_performance import KST
from app.dashboard.studio_executive import report

SCHEMA = impact.SCHEMA + coach.SCHEMA + """
CREATE TABLE IF NOT EXISTS business_goals(
 id INTEGER PRIMARY KEY, created INTEGER, actor TEXT, params TEXT);
CREATE TABLE IF NOT EXISTS goal_progress(
 goal INTEGER, day TEXT, updated INTEGER, data TEXT, PRIMARY KEY(goal,day));
CREATE TABLE IF NOT EXISTS goal_spend(period TEXT PRIMARY KEY,amount INTEGER);
"""


def month_end(period, offset):
    year, month = map(int, period.split('-'))
    extra, m = divmod(month-1+offset, 12)
    return f'{year+extra}-{m+1:02d}-{calendar.monthrange(year+extra,m+1)[1]}'


def plan(v, added, row):
    limits = dict(target=999999999999, price=999999999, cost=999999999,
                  fixed=99999999999, freeCost=99999999999, organic=1000000,
                  cpa=999999999, days=31, months=12, paid=10**9)
    invalid = HTTPException(422, '목표와 계산 조건을 확인해 주세요.')
    if not isinstance(v,dict) or set(v)!=set(limits)|{'conversion','churn'}:
        raise invalid
    if any(type(v[k]) is not int or not 0<=v[k]<=cap for k,cap in limits.items()):
        raise invalid
    for k in ('conversion','churn'):
        if type(v[k]) not in (int,float) or not 0<=v[k]<=100 or round(v[k],2)!=v[k]:
            raise invalid
    if (type(added) is not int or not 0<=added<=10**9 or v['months'] not in (1,3,6,12)
            or not v['days'] or not v['target'] or v['price']<=v['cost']
            or (added and not v['conversion'])):
        raise invalid
    if v['paid']!=row['paid']:
        raise HTTPException(409,'유료 고객 수가 변경되었습니다. 새로고침해 주세요.')

    def ads(n):
        return max(0,n-v['organic'])*v['cpa']

    def meets(n):
        paid = v['paid']
        for _ in range(v['months']):
            paid = paid*(1-v['churn']/100)+n
        return paid*(v['price']-v['cost'])-v['fixed']-v['freeCost']-ads(n)>=v['target']-1e-6

    if not meets(added) or (added and meets(added-1)) or ads(added)*v['months']>2**53-1:
        raise invalid
    trials = math.ceil(added*10000/round(v['conversion']*100)) if added else 0
    return dict(v, added=added, trials=trials, budget=ads(added), month=row['month'],
                deadline=month_end(row['month'],v['months']))


def measure(g, rows, date, spent):
    r = rows[-1]
    period = r['month']
    days = calendar.monthrange(date.year,date.month)[1]
    remaining = max(0,g['trials']-r['joined'])
    behind = max(0,math.ceil(g['trials']*date.day/days)-r['joined'])
    expected = r['converted']+math.floor(r['joined']*(days-date.day)/date.day*g['conversion']/100)
    short = max(0,g['added']-expected)
    available = max(0,g['budget']-spent) if spent is not None else 0
    extra = max(0,short*g['cpa']-available)
    profit = r['profit']-g['fixed']-(g['budget'] if spent is None else spent)
    recent = [m for m in rows[-4:-1] if m['total']]
    growth = sum(m['paid']-m['prior'] for m in recent)/len(recent) if recent else 0
    eta = '추세 부족'
    if profit>=g['target']:
        eta = date.isoformat()
    elif growth>0:
        months = math.ceil((g['target']-profit)/(growth*(g['price']-g['cost'])))
        eta = month_end(period,months) if months<=60 else '5년 초과'
    return dict(day=date.isoformat(), profit=profit, percent=round(100*profit/g['target'],1),
                joined=r['joined'], paid=r['paid'], converted=r['converted'], remaining=remaining,
                daily=math.ceil(remaining/(days-date.day+1)), behind=behind, short=short,
                extra=extra, spent=spent, eta=eta, growth=round(growth,2), estimates=r['estimates'],
                sales=r['sales'], cost=r['cost'])


def record(db,now,data=None,actor=None,scheduled=False):
    date = datetime.fromtimestamp(now,KST).date()
    period = date.isoformat()[:7]
    latest = db.execute('SELECT id,params FROM business_goals ORDER BY id DESC LIMIT 1').fetchone()
    if scheduled:
        if not latest or db.execute('SELECT 1 FROM goal_progress WHERE goal=? AND day=? AND updated>?',
                                    (latest[0],date.isoformat(),now-890)).fetchone():
            return
    cohort=dict(paid=[],trial=[])
    if data is not None:
        if data.get('month')!=period:
            raise HTTPException(409,'기준 월이 변경되었습니다. 새로고침해 주세요.')
        if data.get('action')=='save':
            rows = report(db,now,cohort)['rows']
            goal = plan(data.get('params'),data.get('added'),rows[-1])
            raw = json.dumps(goal)
            key = db.execute('INSERT INTO business_goals(created,actor,params) VALUES(?,?,?)',
                             (now,actor,raw)).lastrowid
            latest = (key,raw)
        elif data.get('action') in ('task','assumptions') and latest:
            coach.update(db,latest[0],date.isoformat(),data)
        elif data.get('action')=='spend' and latest and data.get('id')==latest[0]:
            amount = data.get('amount')
            if amount is None:
                db.execute('DELETE FROM goal_spend WHERE period=?',(period,))
            elif type(amount) is int and 0<=amount<=999999999999:
                db.execute('INSERT OR REPLACE INTO goal_spend VALUES(?,?)',(period,amount))
            else:
                raise HTTPException(422,'광고비는 0원 이상 정수로 입력하세요.')
        else:
            raise HTTPException(409,'현재 목표를 다시 확인해 주세요.')
    if not latest:
        return dict(goals=[],history=[])
    key,raw = latest
    if not data or data.get('action')!='save':
        rows = report(db,now,cohort)['rows']
    spend = db.execute('SELECT amount FROM goal_spend WHERE period=?',(period,)).fetchone()
    g = json.loads(raw)
    result = measure(g,rows,date,spend[0] if spend else None)
    result.update(conversion=rows[-1].get('conversion'),churn=rows[-1].get('churn'))
    impact.observe(db,result['day'],cohort,rows[-1],result['spent'])
    feedback=impact.summary(db,result['day'])
    advice = coach.advise(db,key,g,result,rows[-1],date,feedback['weights'])
    if data and data.get('action')=='task':
        impact.action(db,key,g,result,cohort,data,advice)
        feedback=impact.summary(db,result['day'])
    advice['impact']=feedback
    result['strategy'] = advice['best']
    db.execute('INSERT OR REPLACE INTO goal_progress VALUES(?,?,?,?)',
               (key,date.isoformat(),now,json.dumps(result)))
    if scheduled:
        return
    goals = [dict(json.loads(p),id=i) for i,p in db.execute(
        'SELECT id,params FROM business_goals ORDER BY id DESC LIMIT 30')]
    history = [json.loads(d) for d, in db.execute(
        'SELECT data FROM goal_progress WHERE goal=? ORDER BY day DESC LIMIT 31',(key,))]
    return dict(goals=goals,history=history,coach=advice)


def sync(portal):
    with portal.database() as db:
        db.execute("BEGIN IMMEDIATE")
        record(db,portal.now(),scheduled=True)


def install(portal):
    @portal.app.get('/api/goals')
    def progress(request: Request):
        portal.admin(request)
        with portal.database() as db:
            db.execute("BEGIN IMMEDIATE")
            return record(db,portal.now())

    @portal.app.post('/api/goals')
    def save(request: Request, data: dict):
        actor = portal.admin(request)
        with portal.database(True) as db:
            return record(db,portal.now(),data,actor)
