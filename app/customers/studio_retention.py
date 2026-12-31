"""Churn early warnings using owner activity and aggregate service data only."""
import json
from collections import Counter, defaultdict
from fastapi import Request
from app.reports import studio_billing as billing, studio_performance as perf

DAY = 86400
ACTIVITY = ('visit', 'join', 'test', 'policy', 'open')


def note_return(db, uid, now):
    last = db.execute("""SELECT max(last_at) FROM trial_events WHERE uid=?
                         AND kind IN ('visit','join','test','policy','open')""", (uid,)).fetchone()[0]
    if last and now-last >= 30*DAY:
        db.execute("""INSERT INTO trial_events VALUES(?,'return',?,?,1)
                      ON CONFLICT(uid,kind) DO UPDATE SET last_at=excluded.last_at,hits=hits+1""",
                   (uid,now,now))


def analyze(db, now, owner=None):
    end = perf.day_start(now)
    mid = end-14*DAY
    start = mid-14*DAY
    period = billing.months(now)[0]

    def query(sql, args=(), column='uid', tail=''):
        if owner is not None:
            sql += ' AND '+column+'=?'
            args += (owner,)
        return db.execute(sql+' '+tail,args)

    activity = defaultdict(dict)
    for uid,kind,t in query('SELECT uid,kind,last_at FROM trial_events WHERE 1=1'):
        activity[uid][kind] = t
    calls = defaultdict(lambda: [0,0])
    for uid,recent,n in query("""SELECT uid,started>=?,count(*) FROM studio_calls
                                 WHERE started>=? AND started<?""",(mid,start,end),tail='GROUP BY 1,2'):
        calls[uid][recent] = n
    answers = defaultdict(lambda: [Counter(),Counter()])
    for uid,recent,category,topic,n in query("""SELECT uid,day>=?,category,topic,sum(amount)
            FROM studio_daily WHERE day>=? AND day<? AND category IN ('AI 안내','정책 근거 부족')""",
            (mid,start,end),tail='GROUP BY 1,2,3,4'):
        answers[uid][recent][topic if category=='정책 근거 부족' else None] += n

    rows = []
    for uid,profile,tier,running,opened,docs in query("""SELECT b.id,b.profile,
            (SELECT tier FROM billing_account WHERE uid=b.id AND period<=? ORDER BY period DESC LIMIT 1),
            s.running,s.access IS NOT NULL,EXISTS(SELECT 1 FROM studio_sources WHERE uid=b.id)
            FROM businesses b LEFT JOIN studio_services s ON s.uid=b.id WHERE 1=1""",(period,),'b.id'):
        p = json.loads(profile)
        events = activity[uid]
        last = max((events.get(k,0) for k in ACTIVITY),default=0)
        idle = (now-last)//DAY if last else None
        before,after = calls[uid]
        gaps = answers[uid]
        totals = [sum(c.values()) for c in gaps]
        misses = [n-c[None] for n,c in zip(totals,gaps)]
        rates = [n/m if m else None for n,m in zip(misses,totals)]
        signals = []
        tips = []
        score = 0

        def add(points, reason, advice, page):
            nonlocal score
            score += points
            signals.append(reason)
            tips.append(dict(text=advice,page=page))

        if totals[1]>=10:
            rising = totals[0]>=10 and rates[1]-rates[0]>=.15-1e-9
            severe = rates[1]>=.4
            if rising or severe:
                topic = max((t for t in gaps[1] if t), key=gaps[1].get, default='기타')
                advice = perf.ADVICE.get(topic, f'{topic} 관련 조건과 예외를 상담 규정에 추가하세요.')
                reason = (f'근거 부족 +{(rates[1]-rates[0])*100:.0f}%p' if rising
                          else f'근거 부족 {rates[1]:.0%}')
                add(50 if severe else 30,reason,f'{topic} 관련 근거 부족 {gaps[1][topic]}건 · '+advice,'상담 규정')
        if before>=10 and after*2<=before:
            add(50 if after==0 else 30,f'상담량 {(1-after/before):.0%} 감소',
                '서비스 일시정지 여부와 운영시간을 확인하세요.' if not running else
                '고객 상담 링크를 직접 열어 보고 홈페이지와 예약 안내에 최신 주소가 있는지 확인하세요.','개통 관리')
        back = owner is not None and events.get('return',0)>now-DAY
        if (idle is not None and idle>=14) or back:
            if running:
                tip,page = '운영 대시보드에서 미처리 고객 문의와 담당자 연결 요청을 확인하세요.','운영 대시보드'
            elif opened:
                tip,page = '운영시간과 서비스 재개 조건을 점검하세요.','개통 관리'
            elif not docs and not p.get('rules'):
                tip,page = '자주 받는 질문 하나와 답변을 상담 규정에 등록해 보세요.','상담 규정'
            else:
                tip,page = '등록된 규정으로 고객 질문을 테스트하고 개통 전 리허설을 확인하세요.','홈'
            add(50 if back or idle>=30 else 20,'오랜만에 방문' if back else f'{idle}일 미접속',tip,page)
        known = last or before>=10 or totals[1]>=10
        level = 'high' if score>=50 else 'watch' if score else 'normal' if known else 'unknown'
        rows.append(dict(uid=uid,shop=p['shop'],sector=p['sector'],tier=billing.NAMES[tier or 0],
                         paid=bool(tier),level=level,score=min(score,100),idle=idle,
                         calls=calls[uid],totals=totals,misses=misses,signals=signals,tips=tips))
    return sorted(rows,key=lambda row:(-row['score'],row['shop']))


def suggestion(db,uid,now):
    rows=analyze(db,now,uid)
    if rows and rows[0]['level']=='high':
        return dict(reason=rows[0]['signals'][0],**rows[0]['tips'][0])


def install(portal):
    @portal.app.get('/api/retention')
    def report(request:Request):
        portal.admin(request)
        with portal.database() as db:
            db.execute('BEGIN')
            now=portal.now()
            return dict(rows=analyze(db,now),end=perf.day_start(now))
