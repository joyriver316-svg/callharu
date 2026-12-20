"""Seven-day follow-up for accepted trial reminders. No contacts or transcripts."""
import hashlib
from datetime import datetime, timedelta, timezone

DAY = 86400
WINDOW = 7 * DAY
KST = timezone(timedelta(hours=9))
SCHEMA = """
CREATE TABLE IF NOT EXISTS trial_impact(
 uid INTEGER, period TEXT, sent INTEGER, action TEXT, headline TEXT,
 visit INTEGER DEFAULT 0, policy INTEGER DEFAULT 0, opened INTEGER DEFAULT 0,
 paid INTEGER DEFAULT 0, PRIMARY KEY(uid, period));
CREATE INDEX IF NOT EXISTS trial_impact_sent ON trial_impact(sent);
"""
ACTIONS = dict(policy='정책 등록',test='첫 상담',rehearse='리허설',launch='개통',
               share='링크 공유',usage='요금제 비교')
ALTERNATES = dict(policy='자주 받는 질문 하나로 상담을 시작해 보세요',
                  test='고객처럼 질문하면 AI가 어떻게 답할까요?',
                  rehearse='고객에게 공개하기 전에 음성으로 점검해 보세요',
                  launch='준비를 마친 AI 상담을 열어 보세요',
                  share='첫 고객에게 상담 링크를 보내 보세요',
                  usage='이번 달 사용량에 맞는 요금제를 확인해 보세요')
SLOTS = ('10–14시','14–18시')
METRICS = ('visit','policy','opened','paid')


def assignment(uid):
    # Independent, stable splits keep the preview and both channels consistent.
    digest = hashlib.sha256(f'trial:{uid}'.encode()).digest()
    return digest[0] >= 128, int(digest[1] >= 128)


def headline(uid, guide):
    return ALTERNATES[guide['action']] if assignment(uid)[0] else guide['title']


def record(db, uid, period, ts, guide, title):
    # -1 means the milestone was already reached before the reminder.
    prior = {k for k,t in db.execute('SELECT kind,first_at FROM trial_events WHERE uid=?',(uid,)) if t<=ts}
    opened = db.execute('SELECT access FROM studio_services WHERE uid=?',(uid,)).fetchone()
    db.execute("""INSERT OR IGNORE INTO trial_impact(uid,period,sent,action,headline,policy,opened)
                  VALUES(?,?,?,?,?,?,?)""",
               (uid,period,ts,guide['action'],title,
                -1 if guide['action']!='policy' or 'policy' in prior else 0,
                -1 if 'open' in prior or (opened and opened[0]) else 0))


def track(db, uid, kind, ts):
    column = {'visit':'visit','policy':'policy','open':'opened','paid':'paid'}.get(kind)
    if column:
        db.execute(f"""UPDATE trial_impact SET {column}=? WHERE uid=? AND {column}=0
                    AND sent<? AND sent>=?""",(ts,uid,ts,ts-WINDOW))


def counts(rows):
    return [[sum(r[k]>0 for r in rows),sum(r[k]>=0 for r in rows)] for k in METRICS]


def interval(pair):
    hits,n = pair
    z = 1.96
    p = hits/n
    center = p + z*z/(2*n)
    delta = z*(p*(1-p)/n+z*z/(4*n*n))**.5
    return ((center-delta)/(1+z*z/n),(center+delta)/(1+z*z/n))


def compare(rows, key):
    groups = {}
    for row in rows:
        groups.setdefault(key(row),[]).append(row)
    options = [dict(label=label,metrics=counts(group)) for label,group in groups.items()]
    winners = []
    for i in range(len(METRICS)):
        winner = None
        if len(options)>=2 and all(opt['metrics'][i][1]>=10 for opt in options):
            bounds = [interval(opt['metrics'][i]) for opt in options]
            winner = next((j for j,(low,_) in enumerate(bounds)
                           if all(j==k or low>high for k,(_,high) in enumerate(bounds))),None)
        winners.append(winner)
    return dict(options=options,winners=winners)



# Recovery hints are deliberately separate from the standard comparison.
RECOVERY = {
    'policy': ('문서 없이 한 문장으로 시작해 보세요', '홈에서 직접 입력을 선택하고 가장 자주 받는 질문과 답 하나만 저장해 보세요.'),
    'test': ('첫 질문을 직접 작성하지 않아도 됩니다', '홈의 질문해 보기를 누르고 예시 질문을 전송해 답변을 확인하세요.'),
    'rehearse': ('보완할 항목 하나부터 확인하세요', '홈에서 리허설 결과를 열어 빠진 답 하나를 추가한 뒤 다시 검증해 보세요.'),
    'launch': ('공개 전 운영시간부터 확인해 보세요', '개통 관리에서 운영시간과 부재중 안내를 확인하고 준비되면 시작하세요.'),
    'share': ('고객에게 보낼 링크를 먼저 열어 보세요', '개통 관리에서 고객 상담 창의 첫 인사를 확인하고 링크를 공유하세요.'),
    'usage': ('무료 한도와 예상 비용을 함께 살펴보세요', '요금제·사용량에서 이번 달 상담 건수와 예상 요금을 비교하세요. 자동 청구는 없습니다.'),
}
RECOVERY_TITLES = {v[0] for v in RECOVERY.values()}


def allocation(rows, key):
    comparison = compare(rows, key)
    best = comparison['winners'][3]
    options = comparison['options']
    return dict(best=None if best is None else options[best]['label'],
                samples={o['label']:o['metrics'][3] for o in options})


def strategy(db, now):
    # Same 90-day learning window for the scheduler and the admin panel.
    latest = {}
    for row in db.execute("""SELECT * FROM trial_impact WHERE sent BETWEEN ? AND ?
                              ORDER BY sent DESC,uid""",(now-90*DAY,now-WINDOW)):
        latest.setdefault(row['uid'],row)
    result = {}
    for action,label in ACTIONS.items():
        group = [r for r in latest.values() if r['action']==action]
        normal = [r for r in group if r['headline'] not in RECOVERY_TITLES]
        if not group:
            continue
        result[action] = dict(label=label, recovery=len(group)-len(normal),
            copy=allocation(normal,lambda r:'대안형' if r['headline']==ALTERNATES[action] else '기본형'),
            time=allocation(normal,lambda r:SLOTS[int(datetime.fromtimestamp(r['sent'],KST).hour>=14)]))
    return result


def recovery(db, uid, guide, now):
    last = db.execute("""SELECT * FROM trial_impact WHERE uid=?
                         ORDER BY sent DESC LIMIT 1""",(uid,)).fetchone()
    if not last or last['action']!=guide['action'] or not WINDOW<=now-last['sent']<=90*DAY:
        return False
    if last['headline'] in RECOVERY_TITLES or last['paid'] or last['opened']>0 or last['policy']>0:
        return False
    return not db.execute("""SELECT 1 FROM trial_events WHERE uid=? AND kind IN
        ('policy','test','open','paid') AND last_at>?""",(uid,last['sent'])).fetchone()


def choose(uid, guide, plans, recover=False):
    action = guide['action']
    plan = plans.get(action)
    alt,slot = assignment(uid)
    if plan:
        # Shift 30 percentage points toward the winner, preserving exploration.
        digest = hashlib.sha256(f'trial:{uid}'.encode()).digest()
        for i,(axis,second) in enumerate((('copy','대안형'),('time',SLOTS[1]))):
            winner = plan[axis]['best']
            if winner is None:
                continue
            pick = digest[i]/256 >= (0.2 if winner==second else 0.8)
            if axis=='copy':
                alt=pick
            else:
                slot=int(pick)
    if recover:
        return RECOVERY[action][0],slot
    return ALTERNATES[action] if alt else guide['title'],slot


def report(db, now, days):
    # Only one completed observation per business. A new, pending one
    # should not erase the previous completed observation.
    complete = {}
    pending = total = 0
    for row in db.execute("""SELECT * FROM trial_impact WHERE sent BETWEEN ? AND ?
                             ORDER BY sent DESC,uid""",(now-days*DAY,now)):
        total += 1
        if row['sent']+WINDOW>now:
            pending += 1
        else:
            complete.setdefault(row['uid'],row)
    rows = list(complete.values())
    groups = []
    for action,label in ACTIONS.items():
        subset = [r for r in rows if r['action']==action]
        if subset:
            groups.append(dict(label=label,size=len(subset),metrics=counts(subset),
                copy=compare(subset,lambda r:r['headline']),
                time=compare(subset,lambda r:SLOTS[int(datetime.fromtimestamp(r['sent'],KST).hour>=14)])))
    groups.sort(key=lambda g:-g['size'])
    return dict(optimization=strategy(db,now),total=total,pending=pending,size=len(rows),metrics=counts(rows),groups=groups)
