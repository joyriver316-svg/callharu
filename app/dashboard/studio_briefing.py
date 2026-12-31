"""HQ briefing, KST. A delivery claim is never retried automatically."""
import json
import logging
import re
from datetime import datetime,timedelta
from fastapi import HTTPException,Request
from app.dashboard import studio_targets as targets
from app.reports.studio_performance import KST

SCHEMA="""
CREATE TABLE IF NOT EXISTS ceo_prefs(id INTEGER PRIMARY KEY, config TEXT);
CREATE TABLE IF NOT EXISTS ceo_mornings(day TEXT PRIMARY KEY, snapshot TEXT);
CREATE TABLE IF NOT EXISTS ceo_dispatch(day TEXT,channel TEXT,state TEXT,PRIMARY KEY(day,channel));
"""
DEFAULT=dict(clock='08:00',email=False,kakao=False,template='',actor='',changed=0)
CHANNELS=('email','kakao')
LABELS=dict(ads='광고비 증액',convert='전환율 개선',retain='이탈 방지',spend='집행액 기록',
            budget='예산 점검',review='비용 검토',check='실적 확인',reset='목표 재설정',
            funnel='가입 단계 개선',watch='전환·이탈 점검')


def prefs(db):
    row=db.execute('SELECT config FROM ceo_prefs WHERE id=1').fetchone()
    return json.loads(row[0]) if row else dict(DEFAULT)


def priority(g,r,c):
    option=next((s for s in c['options'] if s['key']==c['best']),{})
    n=option.get('daily',0)
    todo=dict(reset='기간이 지난 목표를 이번 달 실적으로 다시 설정하세요.',
              ads=f'유료 {n:,}곳 확보에 필요한 광고비 {n*g["cpa"]:,}원을 검토하세요.',
              convert=f'체험 고객 {n:,}곳에 첫 상담 테스트를 안내하세요.',
              retain=f'사용량이 감소한 유료 고객 {n:,}곳의 상담 오류를 확인하세요.',
              spend='이번 달 실제 광고비를 입력해 추가 예산을 확인하세요.',
              budget=f'남은 광고비로 유료 {c["funded"]:,}곳을 확보할 수 있는지 점검하세요.',
              review='전략별 관리비와 유료 고객 획득 비용을 재검토하세요.',
              funnel='가입 이탈이 가장 많은 단계의 안내를 개선하세요.',
              watch='전환율과 이탈률을 목표와 비교하세요.',
              check='오늘 신규 가입과 유료 전환을 마감 전에 확인하세요.',
              costs='매출·원가 추정치와 실제 청구액을 대조하세요.',
              pace=f'오늘 가입 목표 {r["daily"]:,}곳의 유입 경로를 점검하세요.',
              policy='미해결 상담을 검토해 정책 보완 한 가지를 정하세요.')
    order=['reset',c['best'],'spend','budget','review','funnel','watch']
    keys=[k for k in order if k in c['tasks']]
    if r['daily']:keys.append('pace')
    if r['estimates']:keys.append('costs')
    todo.update(retrospect='어제 실행한 전략의 후속 점검 일정을 확인하세요.',quality='최근 상담 품질 평가에서 반복 오류를 확인하세요.')
    keys.extend(['check','policy','costs','retrospect','quality'])
    return [todo[k] for k in dict.fromkeys(keys) if k not in c['done']][:3]


def build(db,now):
    dt=datetime.fromtimestamp(now,KST)
    day=dt.date().isoformat()
    yesterday=(dt.date()-timedelta(days=1)).isoformat()
    state=targets.record(db,now)
    goals=state['goals']
    if goals:
        g,r,c=goals[0],state['history'][0],state['coach']
        phase=('목표 달성' if r['profit']>=g['target'] else '기한 경과' if day>g['deadline']
               else '추세 부족' if r['eta']=='추세 부족' else '지연 예상'
               if r['eta']=='5년 초과' or r['eta']>g['deadline'] else '기한 내 예상')
        hint=f"달성률 {r['percent']:,}% · 목표일 {g['deadline']} · 예상 {r['eta']}"
        tasks=priority(g,r,c)
        basis='고정비와 '+('계획 광고비' if r['spent'] is None else '입력 광고비')+' 반영'
    else:
        r=targets.report(db,now)['rows'][-1]
        phase,hint='목표 미설정','월 영업이익 목표를 먼저 저장하세요.'
        basis='서비스 원가만 차감'
        tasks=['월 영업이익 목표를 역산하고 저장하세요.',f"체험 고객 {r['trial']:,}곳의 전환 단계를 확인하세요.",
               f"유료 고객 {r['paid']:,}곳의 이탈 위험을 점검하세요."]
    done=[LABELS[k] for k, in db.execute('SELECT DISTINCT task FROM goal_tasks WHERE day=? ORDER BY task',(yesterday,)) if k in LABELS]
    effects=[]
    for k,raw in db.execute('SELECT strategy,baseline FROM goal_actions WHERE day=?',(yesterday,)):
        b=json.loads(raw)
        if not goals or 'state' not in b:continue
        current=json.loads(db.execute('SELECT state FROM goal_cohorts WHERE day=?',(day,)).fetchone()[0])
        a=targets.impact.rates(b['state'],current,k)
        def pct(v):
            return '대상 없음' if v is None else f'{v}%'
        spend=b['budget'] if r['spent'] is None else r['spent']
        delta=r['sales']-r['cost']-b['fixed']-spend-b['profit']
        profit=f'월 이익 {delta:+,}원' if yesterday[:7]==day[:7] else '월 전환으로 손익 비교 보류'
        effects.append(f"{LABELS[k]} · 전환 {pct(a['conversion'])} · 이탈 {pct(a['churn'])} · {profit}")
    if not effects:
        effects=['실행 전략 없음 · 효과 측정 대기' if done else '완료로 기록한 업무가 없습니다.']
    return dict(day=day,time=dt.strftime('%H:%M'),sales=r['sales'],profit=r['profit'],
                basis=basis+f" · 추정 포함 {r['estimates']}곳",phase=phase,hint=hint,
                done=done,effects=effects,tasks=tasks)


def body(b):
    return '\n'.join([f"Callharu 대표이사 브리핑 · {b['day']} {b['time']}",
        f"월 매출 {b['sales']:,}원 · 영업이익 {b['profit']:,}원",b['basis'],
        b['phase']+' · '+b['hint'],'전날 업무 '+str(len(b['done']))+'건 · 잠정 관찰',*b['effects'],
        '오늘의 우선 업무',*[f'{n}. {s}' for n,s in enumerate(b['tasks'],1)]])


def configure(db,portal,actor,data,now):
    clock=data.get('clock')
    template=data.get('template','')
    if not isinstance(clock,str) or not re.fullmatch(r'(?:0[5-9]|1[01]):[0-5][0-9]',clock):
        raise HTTPException(422,'오전 5시부터 11시 59분 사이를 선택하세요.')
    if not isinstance(template,str) or not re.fullmatch('[A-Za-z0-9_-]{0,100}',template):
        raise HTTPException(422,'알림톡 템플릿 ID를 확인하세요.')
    contact=portal.lead_alerts.settings(db)
    cfg=dict(clock=clock,template=template,actor=actor,changed=now)
    for ch,field in [('email','recipient'),('kakao','phone')]:
        cfg[ch]=data.get(ch) is True
        if cfg[ch] and (not contact[field] or (ch=='kakao' and not template)):
            raise HTTPException(422,'사이트 수신처와 브리핑 전용 알림톡 템플릿을 확인하세요.')
        cfg[field]=contact[field] if cfg[ch] else ''
    db.execute('INSERT OR REPLACE INTO ceo_prefs VALUES(1,?)',(json.dumps(cfg),))


def tick(portal):
    ts=portal.now()
    dt=datetime.fromtimestamp(ts,KST)
    day=dt.date().isoformat()
    with portal.database() as db:
        cfg=prefs(db)
        if dt.strftime('%H:%M')<cfg['clock'] or dt.hour>=12:return
        row=db.execute('SELECT snapshot FROM ceo_mornings WHERE day=?',(day,)).fetchone()
        if not row:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT OR IGNORE INTO ceo_mornings VALUES(?,?)',(day,json.dumps(build(db,ts))))
            db.execute('DELETE FROM ceo_mornings WHERE day<?',((dt.date()-timedelta(days=90)).isoformat(),))
            row=db.execute('SELECT snapshot FROM ceo_mornings WHERE day=?',(day,)).fetchone()
        snapshot=json.loads(row[0])
    if getattr(portal,'MONTHLY_OFFLINE',False):return
    due=dt.replace(hour=int(cfg['clock'][:2]),minute=int(cfg['clock'][3:]),second=0,microsecond=0)
    if cfg['changed']>due.timestamp() or snapshot['time']<cfg['clock']:return
    for ch in CHANNELS:
        if not cfg[ch]:continue
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            if prefs(db)!=cfg:return
            if not db.execute('INSERT OR IGNORE INTO ceo_dispatch VALUES(?,?,?)',(day,ch,'발송 중')).rowcount:continue
        state='발송 설정 확인'
        try:
            with portal.database() as db:
                p=portal.lead_alerts.settings(db)
                p.update(actor=cfg['actor'],template=cfg['template'])
                field='recipient' if ch=='email' else 'phone'
                if p[field]!=cfg[field] or prefs(db)!=cfg:
                    state='설정 변경 · 다시 저장하세요'
                    address=None
                else:
                    state,address,provider=portal.lead_alerts.target(portal.ADMIN,p,ch,db,True)
            if address:
                sender=portal.lead_alerts.delivery
                code='CEO'+day.replace('-','')
                if ch=='email':
                    sender.mail(address,code,'대표이사 브리핑',provider,
                                receipt=('[Callharu] '+day+' 대표이사 브리핑',body(snapshot)))
                else:
                    sender.kakao(address,code,body(snapshot),provider,receipt=True)
                state='발송 접수'
        except Exception:
            state='발송 확인 필요 · 수신함과 서버 설정을 확인하세요'
        with portal.database() as db:
            db.execute('UPDATE ceo_dispatch SET state=? WHERE day=? AND channel=?',(state,day,ch))


def worker(portal,stop):
    while not stop.is_set():
        try:
            tick(portal)
        except Exception:
            logging.exception('CEO briefing failed')
        stop.wait(60)


def install(portal):
    def view(actor,data=None):
        with portal.database() as db:
            db.execute('BEGIN IMMEDIATE')
            now=portal.now()
            if data is not None:configure(db,portal,actor,data,now)
            cfg=prefs(db)
            info=portal.lead_alerts.settings(db)
            history=[dict(snapshot=json.loads(b),channels=dict(db.execute(
                'SELECT channel,state FROM ceo_dispatch WHERE day=?',(d,)).fetchall()))
                for d,b in db.execute('SELECT day,snapshot FROM ceo_mornings ORDER BY day DESC LIMIT 14')]
            return dict(live=build(db,now),history=history,offline=getattr(portal,'MONTHLY_OFFLINE',False),
                        config={k:cfg[k] for k in ('clock','template','email','kakao')},
                        email=info['recipient'],phone=info['phone'])

    @portal.app.get('/api/briefing')
    def briefing(request:Request):
        return view(portal.admin(request))

    @portal.app.post('/api/briefing')
    def save(request:Request,data:dict):
        return view(portal.admin(request),data)
