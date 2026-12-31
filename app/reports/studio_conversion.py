"""Admin-only trial milestones. No transcripts, credentials or contact details."""
import json
from collections import defaultdict
from fastapi import Request,HTTPException
from app.dashboard import studio_impact
from app.customers import studio_retention, studio_followup
from app.reports import studio_billing as billing
from app.calls import studio_service as service

SCHEMA=studio_followup.SCHEMA+studio_impact.SCHEMA+"""
CREATE TABLE IF NOT EXISTS trial_events(
 uid INTEGER,kind TEXT,first_at INTEGER,last_at INTEGER,hits INTEGER,PRIMARY KEY(uid,kind));
CREATE TABLE IF NOT EXISTS trial_feedback(
 uid INTEGER PRIMARY KEY,reason TEXT,changed INTEGER,actor TEXT);
"""
REASONS=['','비용 부담','설정 어려움','상담 품질','필요 기능 부족','도입 일정 보류','다른 서비스 선택','도입 의사 없음']
DAY=86400


def mark(db,uid,kind,ts):
    if kind=='visit':studio_retention.note_return(db,uid,ts)
    if kind in studio_retention.ACTIVITY:studio_followup.activity(db,uid,ts)
    studio_impact.track(db,uid,kind,ts)
    db.execute("""INSERT INTO trial_events VALUES(?,?,?,?,1) ON CONFLICT(uid,kind)
                  DO UPDATE SET last_at=excluded.last_at,hits=hits+1""",(uid,kind,ts,ts))


def priority(active,calls,limit,tests,recent):
    signals=[]
    if active:signals.append(('개통 중',30))
    if calls:signals.append((f'이번 달 상담 {calls}건',20 if calls>=5 else 10))
    if tests:signals.append(('상담 테스트 완료',10))
    if recent:signals.append(('최근 7일 이용',10))
    if limit>=.8:signals.append(('무료 한도 80% 이상',30))
    return sum(n for _,n in signals),[label for label,_ in signals]


def report(portal,db,now):
    events=defaultdict(dict)
    for uid,k,a,b,n in db.execute('SELECT * FROM trial_events'):
        events[uid][k]=(a,b,n)
    docs={u:(a,b) for u,a,b in db.execute('SELECT uid,min(created),max(created) FROM studio_sources GROUP BY uid')}
    tests={u:(a,b,n) for u,a,b,n in db.execute('SELECT uid,min(created),max(created),count(*) FROM trials GROUP BY uid')}
    last={u:t for u,t in db.execute('SELECT uid,max(updated) FROM studio_calls GROUP BY uid')}
    services={r['uid']:r for r in db.execute('SELECT * FROM studio_services')}
    paid={r[0] for r in db.execute('SELECT DISTINCT uid FROM billing_account WHERE tier>0')}
    reasons={u:(r,t) for u,r,t in db.execute('SELECT uid,reason,changed FROM trial_feedback')}
    profiles={u:json.loads(p) for u,p in db.execute('SELECT id,profile FROM businesses')}
    accounts=billing.report(db,None,now,admin=True)
    limits=accounts['plans'][0][1:4]
    rows=[]
    for account in accounts['rows']:
        uid=account['uid']
        p=profiles[uid]
        e=events[uid]
        svc=services.get(uid)
        registered=e.get('join',(0,))[0]
        policy=bool(p['rules'] or uid in docs or 'policy' in e)
        trial=tests.get(uid,(0,0,0))
        checked=svc['checked'] if svc else 0
        tested=bool(trial[2] or checked or 'test' in e)
        opened=bool((svc and svc['access']) or 'open' in e)
        converted=uid in paid or 'paid' in e
        active=False
        valid=False
        if svc and svc['verified']:
            valid=svc['verified']==service.state(portal,db,uid,p)[2]
            active=bool(valid and svc['running'])
        used=account['usage']
        fraction=max((n/v if v else int(n>0)) for n,v in zip(used,limits))
        recent=max([checked,trial[1],docs.get(uid,(0,0))[1],last.get(uid,0)]+
                   [v[1] for k,v in e.items() if k!='paid'])
        idle=(now-recent)//DAY if recent else None
        stalled=not converted and idle is not None and idle>=7
        score,signals=priority(active,used[0],fraction,tested,idle is not None and idle<7)
        reason,changed=reasons.get(uid,('',0))
        recommend=bool(not converted and not reason and active and not stalled and score>=60)
        if converted:
            issue,action='유료 전환 완료','현재 계약 상태 확인'
        elif not p['rules'] and uid not in docs:
            issue,action='등록된 정책 없음','첫 규정 입력 안내'
        elif not tested:
            issue,action='상담 테스트 기록 없음','예상 질문으로 음성 테스트 안내'
        elif checked and not valid:
            issue,action=('리허설 보완 필요' if not svc['verified'] else '정책 변경 후 재검증 필요'),'최종 리허설 지원'
        elif not checked:
            issue,action='음성 리허설 미완료','리허설 진행 안내'
        elif not active:
            issue,action=('운영 일시정지' if opened else '서비스 시작 대기'),'운영 설정 확인'
        elif not used[0]:
            issue,action='이번 달 상담 기록 없음','상담 링크 공유 방법 안내'
        elif fraction>=.8:
            issue,action='무료 한도 근접·초과','유료 요금제 비교 안내'
        else:
            issue,action='무료 범위 내 이용','이용 실적과 도입 계획 확인'
        if reason and not converted:
            action={'비용 부담':'예상 비용 비교 안내','설정 어려움':'설정 지원','상담 품질':'미해결 문의 검토',
                    '필요 기능 부족':'필요 기능 확인','도입 일정 보류':'재검토 시기 확인'}.get(reason,'추가 권유 보류')
        rows.append(dict(uid=uid,shop=p['shop'],sector=p['sector'],joined=registered,last=recent,idle=idle,
                         stages=[True,policy,tested,opened,converted],tier=billing.NAMES[account['tier']],
                         stalled=stalled,issue=issue,action=action,reason=reason,changed=changed,
                         recommend=recommend,score=score if not converted else None,signals=signals,usage=used))
    rows.sort(key=lambda r:(not r['recommend'],not r['stalled'],-(r['score'] or 0),-r['last'],r['uid']))
    return dict(rows=rows,reasons=REASONS,now=now)


def install(portal):
    @portal.app.get('/api/trial-impact')
    def impact(request:Request,days:int=30):
        portal.admin(request)
        if days not in (30,60,90):raise HTTPException(422,'조회 기간을 확인하세요.')
        with portal.database() as db:
            return studio_impact.report(db,portal.now(),days)

    @portal.app.get('/api/conversions')
    def overview(request:Request):
        portal.admin(request)
        with portal.database() as db:
            db.execute('BEGIN')
            return report(portal,db,portal.now())

    @portal.app.post('/api/conversions')
    def feedback(request:Request,data:dict):
        actor=portal.admin(request)
        uid,reason=data.get('uid'),data.get('reason')
        if type(uid)!=int or not 0<uid<2**63 or reason not in REASONS:
            raise HTTPException(422,'사업자와 사유를 확인하세요.')
        with portal.database(True) as db:
            if not db.execute('SELECT 1 FROM businesses WHERE id=?',(uid,)).fetchone():raise HTTPException(404)
            row=db.execute('SELECT changed FROM trial_feedback WHERE uid=?',(uid,)).fetchone()
            ts=row[0] if row else 0
            if data.get('changed')!=ts:raise HTTPException(409,'사유가 변경되었습니다. 새로고침하세요.')
            db.execute('REPLACE INTO trial_feedback VALUES(?,?,?,?)',(uid,reason,max(ts+1,portal.now()),actor))
        return dict(ok=True)
