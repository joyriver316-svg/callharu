"""Aggregate-only HQ risk checks. No billing or campaign mutations."""
import json
from datetime import datetime,timedelta
from fastapi import HTTPException,Request
from app.dashboard import studio_executive
from app.reports import studio_risk_jobs as jobs
from app.reports.studio_performance import KST

SCHEMA=jobs.SCHEMA+"""
CREATE TABLE IF NOT EXISTS hq_watch(
 id INTEGER PRIMARY KEY, checked INTEGER, payload TEXT);
CREATE TABLE IF NOT EXISTS hq_observations(
 day TEXT PRIMARY KEY, sales INTEGER, estimates INTEGER);
CREATE TABLE IF NOT EXISTS hq_alert_status(
 actor TEXT, notice TEXT, acknowledged INTEGER, heard INTEGER, PRIMARY KEY(actor,notice));
"""


def detect(rows,day,spent,cpa,previous_day=None):
    prior,last,now=rows[-3:]
    items=[]
    gaps=[]
    def add(kind,month,title,reason,action,urgent=False):
        level=2 if urgent else 1
        items.append(dict(id=f'{month}-{kind}-{level}',kind=kind,month=month,
                          title=title,reason=reason,action=action,level=level))
    # Current month accrual is comparable only to another in-month snapshot.
    if previous_day and previous_day[0]>0 and now['sales']<=previous_day[0]*.8:
        before,estimates=previous_day
        pct=100*(before-now['sales'])/before
        add('sales',now['month'],'매출 급감',
            f'어제 집계보다 이번 달 누적 매출이 {pct:.1f}% 줄었습니다.'+
            (' 추정치 포함.' if estimates or now['estimates'] else ''),
            '청구 누락과 환불·해지 내역부터 확인하세요.',pct>=35)
    elif prior['sales']>0 and last['sales']<=prior['sales']*.8:
        pct=100*(prior['sales']-last['sales'])/prior['sales']
        add('sales',last['month'],'매출 급감',
            f"{last['month']} 매출이 전월보다 {pct:.1f}% 줄었습니다."+
            (' 추정치 포함.' if last['estimates'] or prior['estimates'] else ''),
            ('이탈한 고객의 미해결 문의와 해지 사유를 확인하세요.'
             if last['lost']>last['converted'] else '기존 고객의 결제액과 요금제 변경을 확인하세요.'),pct>=35)
    elif not prior['sales'] and not previous_day:
        gaps.append('매출 비교 기록')
    comparable=False
    for base,r in ((last,now),(prior,last)):
        if min(base['prior'],r['prior'])<10 or None in (base['churn'],r['churn']):continue
        comparable=True
        change=round(r['churn']-base['churn'],2)
        if r['lost']>=2 and change>=3:
            add('churn',r['month'],'고객 이탈 증가',
                f"{r['month']} 이탈률이 전월 {base['churn']}%에서 {r['churn']}%로 올랐습니다. 이탈은 {r['lost']}곳입니다.",
                '이용량이 급감한 유료 고객부터 상담 오류와 미처리 문의를 점검하세요.',change>=6)
            break
    if not comparable:gaps.append('이탈 비교 표본')
    # Total conversions include organic customers. Cost per ad conversion may be higher.
    measured=False
    for r in (now,last):
        if r is now and day.day<7:continue
        money=spent.get(r['month'])
        if money is None or not cpa:continue
        measured=True
        count=r['converted']
        if money<3*cpa or money<1.3*cpa*count:continue
        reason=(f"{r['month']} 집행액 {money:,}원에 신규 유료 전환이 없습니다." if not count else
                f"{r['month']} 전체 신규 유료 한 곳당 집행액이 {round(money/count):,}원으로 목표 {cpa:,}원을 넘었습니다.")
        add('ads',r['month'],'광고 효율 저하 의심',reason,
            '채널별 전환과 지연 결제를 확인한 뒤 저효율 광고의 증액을 보류하세요.',
            not count or money>=2*cpa*count)
        break
    if not measured:gaps.append('광고 집행액·목표 단가')
    return dict(items=sorted(items,key=lambda x:-x['level']),gaps=gaps)


def refresh(db,ts,completion=None):
    dt=datetime.fromtimestamp(ts,KST)
    day=dt.date()
    cohort={}
    rows=studio_executive.report(db,ts,cohort=cohort)['rows']
    g=db.execute('SELECT params FROM business_goals ORDER BY id DESC LIMIT 1').fetchone()
    yesterday=(day-timedelta(days=1)).isoformat()
    previous=None if day.day==1 else db.execute(
        'SELECT sales,estimates FROM hq_observations WHERE day=?',(yesterday,)).fetchone()
    result=detect(rows,day,dict(db.execute('SELECT period,amount FROM goal_spend').fetchall()),
                  json.loads(g[0]).get('cpa') if g else None,previous)
    jobs.track(db,day,result['items'],rows,cohort['paid'],completion)
    result['checked']=dt.strftime('%m/%d %H:%M')
    db.execute('INSERT OR REPLACE INTO hq_observations VALUES(?,?,?)',
               (day.isoformat(),rows[-1]['sales'],rows[-1]['estimates']))
    db.execute('DELETE FROM hq_observations WHERE day<?',(yesterday,))
    db.execute('INSERT OR REPLACE INTO hq_watch VALUES(1,?,?)',(ts,json.dumps(result)))
    return result


def sync(portal):
    with portal.database() as db:
        db.execute('BEGIN IMMEDIATE')
        refresh(db,portal.now())


def view(db,actor,ts,data=None):
    row=db.execute('SELECT checked,payload FROM hq_watch WHERE id=1').fetchone()
    day=datetime.fromtimestamp(ts,KST).date()
    if data and data.get('action') in ('done','plan'):
        key,method=data.get('id'),data.get('method')
        planning=data['action']=='plan'
        tasks=jobs.listing(db,day)
        if method is None and not planning:
            method=next((t.get('plan',{}).get('method',t['action']) for t in tasks if t['id']==key),None)
        jobs.forecast.freeze(db,tasks,day,key,method,data.get('preview'),planning)
        result=refresh(db,ts,None if planning else (key,actor,method))
        data=None
    elif not row or datetime.fromtimestamp(row[0],KST).date()!=day or ts-row[0]>=900 or (data and data.get('action')=='refresh'):
        result=refresh(db,ts)
    else:
        result=json.loads(row[1])
    if data and data.get('action')!='refresh':
        key=data.get('id')
        action=data.get('action')
        if action not in ('ack','heard') or key not in [x['id'] for x in result['items']]:
            raise HTTPException(409,'알림이 바뀌었습니다. 다시 확인하세요.')
        db.execute('INSERT OR IGNORE INTO hq_alert_status VALUES(?,?,0,0)',(actor,key))
        column='acknowledged' if action=='ack' else 'heard'
        db.execute(f'UPDATE hq_alert_status SET {column}=? WHERE actor=? AND notice=?',(ts,actor,key))
    status={k:(a,h) for k,a,h in db.execute('SELECT notice,acknowledged,heard FROM hq_alert_status WHERE actor=?',(actor,))}
    for item in result['items']:
        a,h=status.get(item['id'],(0,0))
        if item['level']==1:
            critical_ack,critical_heard=status.get(item['id'][:-1]+'2',(0,0))
            h=h or critical_ack or critical_heard
        item.update(ack=bool(a),heard=bool(h))
    result["jobs"]=jobs.listing(db,day)
    result["recommendations"]=jobs.learning.learn(result["jobs"])
    for item in result['items']:
        pick=result['recommendations'].get(item['kind'])
        if pick:
            item.update(action=pick['method'],evidence=pick)
    return result


def install(portal):
    def process(request,data=None):
        actor=portal.admin(request)
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            return view(db,actor,portal.now(),data)

    @portal.app.get('/api/management-watch')
    def get_watch(request:Request):
        return process(request)

    @portal.app.post('/api/management-watch')
    def update_watch(request:Request,data:dict):
        return process(request,data)
