"""Free trial next steps and owner-requested inactivity reminders (KST)."""
from datetime import datetime
import logging
from fastapi import HTTPException,Request
from shared.config import hosts
from app.dashboard import studio_impact as impact
from app.customers import studio_retention
from app.dashboard import studio_automation as auto
from app.reports import studio_billing as billing
from app.calls import studio_service as service

SCHEMA="""
CREATE TABLE IF NOT EXISTS trial_reminders(
 uid INTEGER PRIMARY KEY,email TEXT,kakao TEXT,days INTEGER,changed INTEGER);
"""
DAY=86400


def settings(db,uid):
    row=db.execute('SELECT * FROM trial_reminders WHERE uid=?',(uid,)).fetchone()
    return dict(row) if row else dict(uid=uid,email='',kakao='',days=7,changed=0)


def guidance(portal,db,uid,p,now):
    sector=p['sector']
    events={k:t for k,t in db.execute('SELECT kind,last_at FROM trial_events WHERE uid=?',(uid,))}
    usage=billing.report(db,uid,now)
    if usage['tier'] or 'paid' in events or db.execute('SELECT 1 FROM billing_account WHERE uid=? AND tier>0',(uid,)).fetchone():
        return None
    feedback=db.execute('SELECT reason FROM trial_feedback WHERE uid=?',(uid,)).fetchone()
    if feedback and feedback[0]:return None
    row=service.load(db,uid)
    has_docs=db.execute('SELECT 1 FROM studio_sources WHERE uid=?',(uid,)).fetchone()
    example=portal.EXAMPLES[sector][1][0]
    def step(stage,action,title,body):
        return dict(stage=stage,action=action,title=title,body=body,sector=sector)
    if not p['rules'] and not has_docs:
        return step(1,'policy','첫 상담 정책을 등록하세요',f'{sector}의 {example[0]} 기준부터 입력해 보세요. 문서와 음성도 사용할 수 있습니다.')
    tested='test' in events or db.execute('SELECT 1 FROM trials WHERE uid=?',(uid,)).fetchone()
    if not tested and not (row and row['checked']):
        question=next((x[1] for x in portal.EXAMPLES[sector][1] if any(x[0]==r[0] for r in p['rules'])),None)
        hint=question or ((p['rules'][0][0]+'에 대해 알려 주세요.') if p['rules'] else '등록한 정책에 대해 질문해 보세요.')
        return dict(**step(2,'test','첫 답변을 확인하세요','예시 질문 · '+hint),question=hint)
    if not row or not row['verified'] or row['verified']!=service.state(portal,db,uid,p)[2]:
        return step(3,'rehearse','개통 전 음성 리허설을 진행하세요',
                    '보완 항목을 확인하고 현재 정책으로 다시 검증하세요.' if row and row['checked'] else '일반 문의와 예외 요청, 반복 문의에 잘 답하는지 확인합니다.')
    if not row['running']:
        return step(3,'launch','상담을 재개하세요' if row['access'] else '상담 서비스를 시작하세요',
                    '리허설을 통과했습니다. 운영시간과 담당자 연결 조건을 확인한 뒤 시작하세요.')
    if not usage['usage'][0]:
        return step(3,'share','고객 상담 링크를 공유하세요','개통 관리에서 고객 상담 창을 열고 주소를 복사해 고객에게 알려 주세요.')
    near=any(n>0 and n*5>=limit*4 for n,limit in zip(usage['usage'],usage['plans'][0][1:4]))
    if near:
        best=usage['best']
        label='무료 한도를 넘었습니다' if best else '무료 한도의 80% 이상을 사용했습니다'
        return step(4,'usage',label,'현재 사용량으로 요금제를 비교하고 유료 전환이 필요하면 관리자에게 변경을 요청하세요.')
    return step(4,'usage','현재는 무료 체험이 가장 경제적입니다',
                f"이번 달 상담 {usage['usage'][0]}건 · 사용량과 유료 요금제의 차이를 확인하세요. 자동 청구는 없습니다.")


def message(g,site,title):
    body=g['body'] if g['action']!='test' else '등록한 정책에 대해 채팅이나 목소리로 질문하고 답변을 확인하세요.'
    if title in impact.RECOVERY_TITLES:
        body=impact.RECOVERY[g['action']][1]
    lines=[f"[Callharu] {g['sector']} 무료 체험 진행 안내",title,body,
           '사업자 홈에서 이어서 진행할 수 있습니다. 수신 해제는 홈의 체험 알림에서 가능합니다.']
    if site['live'] and site['domain']:lines.append('https://'+hosts.address(hosts.APP,site['domain'])+'/app#trial')
    return '\n'.join(lines)


def eligible(portal,db,uid,ts):
    cfg=settings(db,uid)
    if not (cfg['email'] or cfg['kakao']):return
    # Customer calls must not reset the business owner's inactivity clock.
    last=db.execute("""SELECT max(last_at) FROM trial_events WHERE uid=?
                     AND kind IN ('visit','join','policy','test','open')""",(uid,)).fetchone()[0]
    since=max(last or 0,cfg['changed'])
    if not since or ts-since<cfg['days']*DAY:return
    row=db.execute('SELECT profile FROM businesses WHERE id=?',(uid,)).fetchone()
    if not row:return
    g=guidance(portal,db,uid,auto.owner(db,uid),ts)
    if g:return cfg,str(since),g


def tick(portal,stop):
    ts=portal.now()
    if getattr(portal,'MONTHLY_OFFLINE',False) or not 10<=datetime.fromtimestamp(ts,service.KST).hour<18:return
    with portal.database() as db:
        ids=[r[0] for r in db.execute("""WITH inactivity AS (
              SELECT r.uid,r.email,r.kakao,r.days,CASE WHEN coalesce(max(t.last_at),0)>r.changed THEN coalesce(max(t.last_at),0) ELSE r.changed END AS since
              FROM trial_reminders r LEFT JOIN trial_events t ON t.uid=r.uid
              AND t.kind IN ('visit','join','policy','test','open') GROUP BY r.uid)
             SELECT r.uid FROM inactivity r WHERE r.since+r.days*86400<=? AND (
              (r.email!='' AND NOT EXISTS(SELECT 1 FROM owner_runs WHERE uid=r.uid AND kind='trial_email' AND period=cast(r.since AS TEXT)))
              OR (r.kakao!='' AND NOT EXISTS(SELECT 1 FROM owner_runs WHERE uid=r.uid AND kind='trial_kakao' AND period=cast(r.since AS TEXT)))
             )""",(ts,))]
        plans=impact.strategy(db,ts) if ids else {}
    for uid in ids:
        if stop.is_set():return
        try:
            with portal.database() as db:
                intent=eligible(portal,db,uid,portal.now())
                if not intent:continue
                cfg,period,g=intent
                title,slot=impact.choose(uid,g,plans,impact.recovery(db,uid,g,portal.now()))
                previous=db.execute('SELECT headline,sent,action FROM trial_impact WHERE uid=? AND period=?',(uid,period)).fetchone()
                if previous:
                    if previous['action']!=g['action']:continue
                    title=previous['headline']
                    slot=int(datetime.fromtimestamp(previous['sent'],service.KST).hour>=14)
            for ch in auto.CHANNELS:
                if not cfg[ch] or stop.is_set():continue
                ts=portal.now()
                if not 10+4*slot<=datetime.fromtimestamp(ts,service.KST).hour<14+4*slot:break
                kind='trial_'+ch
                with portal.database(True) as db:
                    if eligible(portal,db,uid,portal.now())!=intent:break
                    if not auto.claim(db,uid,kind,period,ts):continue
                try:
                    with portal.database() as db:
                        provider=auto.sender(portal,db,ch,cfg[ch],activation=True)
                        body=message(g,portal.lead_alerts.public_info(db),title)
                        if stop.is_set() or eligible(portal,db,uid,portal.now())!=intent:raise InterruptedError()
                    delivery=portal.lead_alerts.delivery
                    code='T'+period
                    if ch=='email':
                        delivery.mail(cfg[ch],code,'체험 진행',provider,receipt=('[Callharu] 무료 체험 진행 안내',body))
                    else:
                        delivery.kakao(cfg[ch],code,body,provider,receipt=True)
                    state,detail='발송 접수',title
                except HTTPException as exc:state,detail='실패',str(exc.detail)[:100]
                except InterruptedError:state,detail='중단','설정 또는 이용 상태 변경'
                except Exception:state,detail='확인 필요','발송 설정과 수신함을 확인하세요.'
                with portal.database(True) as db:
                    if state=='발송 접수':impact.record(db,uid,period,ts,g,detail)
                    db.execute('UPDATE owner_runs SET state=?,detail=? WHERE uid=? AND kind=? AND period=?',
                               (state,detail,uid,kind,period))
        except Exception:logging.exception('Trial reminder failed')


def install(portal):
    @portal.app.post('/api/activation')
    def visit(request:Request):
        with portal.database(True) as db:
            uid,p=portal.current(db,request)
            now=portal.now()
            portal.studio_conversion.mark(db,uid,'visit',now)
            g=guidance(portal,db,uid,p,now)
            history=[dict(r) for r in db.execute("""SELECT kind,state,detail,started FROM owner_runs
                WHERE uid=? AND kind IN ('trial_email','trial_kakao') ORDER BY started DESC LIMIT 6""",(uid,))]
            title,slot='',0
            if g:
                recover=impact.recovery(db,uid,g,now)
                title,slot=impact.choose(uid,g,impact.strategy(db,now),recover)
                if recover:g.update(title=title,body=impact.RECOVERY[g['action']][1])
            return dict(guide=g,retention=studio_retention.suggestion(db,uid,now),settings=dict(settings(db,uid),slot=slot),runs=history,offline=getattr(portal,'MONTHLY_OFFLINE',False),
                        preview=message(g,portal.lead_alerts.public_info(db),title) if g else '')
