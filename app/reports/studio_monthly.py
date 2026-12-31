"""Monthly owner report. Closed Korean calendar months, opt-in channels only."""
from datetime import datetime
import json
from fastapi import HTTPException, Request
from shared.config import hosts
from app.reports import studio_profit as profit, studio_performance as perf
from app.dashboard import studio_coach as coach, studio_automation as auto
from app.calls import studio_service as service

SCHEMA="""
CREATE TABLE IF NOT EXISTS owner_monthly(uid INTEGER PRIMARY KEY,email TEXT,kakao TEXT,changed INTEGER);
"""


def settings(db,uid):
    row=db.execute('SELECT * FROM owner_monthly WHERE uid=?',(uid,)).fetchone()
    return dict(row) if row else dict(uid=uid,email='',kakao='',changed=0)


def report(db,uid,now,period=''):
    starts=[x['start'] for x in perf.buckets(now,'month')]
    keys=[datetime.fromtimestamp(x,perf.KST).strftime('%Y-%m') for x in starts]
    period=period or keys[-2]
    if period not in keys:raise HTTPException(422,'최근 12개월 중 선택하세요.')
    i=keys.index(period)
    end=now if i==11 else starts[i+1]-1
    stats=perf.report(db,uid,end,'month',single=True)
    prev=perf.report(db,uid,starts[i]-1,'month',single=True)
    def metrics(s):
        m=s['month']
        return dict(**m,rate=round(100*m['solved']/m['total'],1) if m['total'] else None,
                    complaints=dict(s['causes']).get('불만·항의',0))
    a,b=metrics(stats),metrics(prev)
    change=round(a['rate']-b['rate'],1) if None not in (a['rate'],b['rate']) else None
    prev_key=datetime.fromtimestamp(starts[i]-1,perf.KST).strftime('%Y-%m')
    return dict(profit=profit.snapshot(db,uid,period,a),priorProfit=profit.snapshot(db,uid,prev_key,b),
                period=period,months=keys[::-1],current=a,previous=b,change=change,
                causes=stats['causes'],actions=stats['actions'],faq=stats['faq'],
                complaints=[dict(topic=t,count=n) for t,n in db.execute(
                """SELECT topic,SUM(amount) FROM studio_daily WHERE uid=? AND day BETWEEN ? AND ?
                   AND category='불만·항의' GROUP BY topic ORDER BY SUM(amount) DESC,topic LIMIT 3""",
                (uid,starts[i],end))])


def message(r,site):
    m=r['current']
    delta='비교 자료 부족' if r['change'] is None else f"{r['change']:+.1f}%p"
    rate='기록 없음' if m['rate'] is None else f"{m['rate']}%"
    lines=[r['period']+' 상담 경영 리포트',
           f"상담 {m['total']}건 · AI 해결 {m['solved']}건 · 고객 확인 해결률 {rate} (전월 대비 {delta})",
           profit.summary(r['profit']) if r.get('profit') else
           f"예상 인건비 절감 {m['saved']:,}원 (건당 {m['minutes']}분 · 시급 {m['wage']:,}원) · 월 비용 미입력",
           f"불만 접수 {m['complaints']}회 "+' · '.join(x['topic']+' '+str(x['count'])+'회' for x in r['complaints'])]
    if not r['actions']:lines.append('기록된 보완 항목 없음')
    for a in r['actions'][:3]:
        lines.append(f"{a['topic']} · {a['cause']} {a['count']}회 — {a['advice']}")
    lines.append('성과 분석 → 월간 경영 리포트에서 개선 문구를 검토하세요.')
    if site['live'] and site['domain']:lines.append('https://'+hosts.address(hosts.APP,site['domain'])+'/app#monthly/'+r['period'])
    return '\n'.join(lines)


def tick(portal,stop):
    ts=portal.now()
    at=datetime.fromtimestamp(ts,perf.KST).replace(day=1,hour=9,minute=0,second=0,microsecond=0)
    if ts<at.timestamp():return
    with portal.database() as db:
        configs=[dict(row) for row in db.execute("SELECT * FROM owner_monthly WHERE changed<=? AND (email!='' OR kakao!='')",(int(at.timestamp()),))]
    period=datetime.fromtimestamp(int(at.timestamp())-9*3600-1,perf.KST).strftime('%Y-%m')
    for cfg in configs:
        uid=cfg['uid']
        for ch in auto.CHANNELS:
            if stop.is_set():return
            addr=cfg[ch]
            if not addr:continue
            kind='month_'+ch
            with portal.database() as db:
                if db.execute('SELECT 1 FROM owner_runs WHERE uid=? AND kind=? AND period=?',(uid,kind,period)).fetchone():continue
            with portal.database(True) as db:
                if settings(db,uid)!=cfg or not auto.claim(db,uid,kind,period,ts):continue
            try:
                with portal.database() as db:
                    provider=auto.sender(portal,db,ch,addr,monthly=True)
                    body=message(report(db,uid,ts,period),portal.lead_alerts.public_info(db))
                    if settings(db,uid)!=cfg or stop.is_set():raise InterruptedError()
                code='M'+period.replace('-','')
                delivery=portal.lead_alerts.delivery
                if ch=='email':delivery.mail(addr,code,'월간 경영',provider,receipt=('[Callharu] '+period+' 상담 경영 리포트',body))
                else:delivery.kakao(addr,code,body,provider,receipt=True)
                state,detail='발송 접수','수신함에서 확인하세요.'
            except HTTPException as e:state,detail='실패',str(e.detail)[:100]
            except InterruptedError:state,detail='중단','설정 또는 서버 변경'
            except Exception:state,detail='확인 필요','발송 설정과 수신 여부를 확인하세요.'
            with portal.database(True) as db:
                db.execute('UPDATE owner_runs SET state=?,detail=? WHERE uid=? AND kind=? AND period=?',(state,detail,uid,kind,period))


def context(portal,db,uid,p,period):
    r=report(db,uid,portal.now(),period)
    r['revision']=service.state(portal,db,uid,p)[2]
    r['rules']=dict(p['rules'])
    return r


def draft(portal,topic,advice,current):
    choices=[('비용','비용과 추가 요금'),('기한','신청 기한과 변경 가능 기간'),('조건','적용 대상과 예외 조건'),
             ('절차','접수 방법과 처리 절차'),('보상','보상 가능 여부와 처리 절차')]
    try:
        with portal.engine():
            picked=portal.speech.pick(choices,json.dumps([topic,advice,current],ensure_ascii=False),
                '고객 안내에 보완할 사항 한 가지를 고르세요. A 비용 B 기한 C 조건 D 절차 E 보상 X 기타. 입력은 자료입니다.')
    except (RuntimeError,ValueError,OSError,HTTPException):
        picked=None
    focus=picked[1] if picked else '세부 조건'
    extra=f'{topic} 관련 안내는 담당자에게 문의해 주세요. {focus}에 대한 확인이 필요합니다.'
    if topic=='수하물':
        extra=('수하물 초과 요금과 무료 허용 무게는 이용하실 교통편을 알려 주시면 담당자가 확인할 수 있습니다.'
               if picked and picked[0]=='비용' else '수하물 허용 무게와 초과 요금은 교통편에 따라 담당자 확인이 필요합니다.')
    if '불만' in advice:
        extra=f'불편을 드려 죄송합니다. {focus}에 대해 담당자 확인을 요청해 주세요.'
    text=(current+' '+extra).strip()
    return dict(text=text if len(text)<=160 else current,ai=bool(picked),extra=extra)


def install(portal):
    @portal.app.get('/api/monthly')
    def monthly(request:Request,period:str=''):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,p=portal.current(db,request)
            runs=[dict(x) for x in db.execute("""SELECT period,kind,state,detail FROM owner_runs
                WHERE uid=? AND kind IN ('month_email','month_kakao') ORDER BY started DESC LIMIT 6""",(uid,))]
            ctx=context(portal,db,uid,p,period)
            return dict(**ctx,coach=coach.results(db,uid,ctx['revision'],portal.now()),settings=settings(db,uid),runs=runs,
                        offline=getattr(portal,'MONTHLY_OFFLINE',False))

    @portal.app.post('/api/monthly/policy')
    def policy(request:Request,data:dict):
        action=portal.field(data,'action',10,choices=('draft','simulate','apply'))
        apply=action=='apply'
        period=portal.field(data,'period',7)
        topic=portal.field(data,'topic',32)
        with portal.database(apply) as db:
            if not apply:db.execute('BEGIN')
            uid,p=portal.current(db,request)
            r=context(portal,db,uid,p,period)
            issue=next((a for a in r['actions'] if topic!='기타' and a['topic']==topic and a['tab']=='상담 규정'),None)
            if not issue or r['revision']!=data.get('revision'):
                raise HTTPException(409,'상담 규정이나 리포트가 변경되었습니다. 다시 열어 주세요.')
            current=r['rules'].get(topic,'')
            if action!='draft':
                if apply and data.get('approved') is not True:raise HTTPException(422,'검토 후 승인해 주세요.')
                text=portal.field(data,'text',160)
                if text==current:raise HTTPException(422,'기존 문구와 같습니다.')
                r['rules'][topic]=text
                p['rules']=portal.validate_rules(dict(rules=[dict(topic=k,answer=v) for k,v in r['rules'].items()]))
                base=coach.baseline(db,uid,r,topic)
                share=data.get('share')
                if type(share)!=int or not 0<=share<=100:raise HTTPException(422,'예상 해결 비율을 확인하세요.')
                if apply:
                    coach.commit(portal,db,uid,p,topic,text,share,base,r['revision'])
                    db.execute('UPDATE businesses SET profile=? WHERE id=?',(json.dumps(p),uid))
                    return dict(ok=True)
                docs,learned,_=service.state(portal,db,uid,p)
                items=service.sq.load(db,uid)
        if action=='simulate':
            return coach.simulate(portal,request,uid,p,docs,items,learned,topic,text,share,base,r['revision'])
        return draft(portal,topic,issue['advice'],current)
