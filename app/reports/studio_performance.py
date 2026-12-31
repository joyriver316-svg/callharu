"""Owner performance: only daily counts and controlled topic labels outlive calls."""
import re
from collections import Counter
from datetime import datetime, timedelta
from fastapi import Request, HTTPException
from admin.policies.policy_ontology import key
from app.stores import studio_gaps as gaps
from app.calls.studio_service import KST

SCHEMA="""
CREATE TABLE IF NOT EXISTS studio_daily(
 uid INTEGER,day INTEGER,category TEXT,topic TEXT,amount INTEGER,
 PRIMARY KEY(uid,day,category,topic));
"""
DAY=86400
EXTRA={
 '담당자 연결':'담당자와 통화할 수 있나요?',
 '기상 악화':'폭설이나 태풍으로 일정이 취소되면 어떻게 되나요?',
 '여행 준비물':'여행 전에 어떤 서류와 준비물이 필요한가요?',
 '수하물':'짐은 얼마나 가져갈 수 있나요?',
 '일정 변경':'여행 날짜를 바꿀 수 있나요?',
 '결제 방법':'어떤 결제 수단을 사용할 수 있나요?',
 '위치':'어디로 찾아가면 되나요?',
 '예약 문의':'어떻게 예약할 수 있나요?',
 '취소 문의':'취소 조건은 어떻게 되나요?',
 '할인 조건':'어떤 할인 혜택이 있나요?',
 '이용 요금':'이용 요금은 얼마인가요?'}
ADVICE={
 '담당자 연결':'담당자 응대 가능 시간과 부재중 접수 절차를 확인하세요.',
 '기상 악화':'기상 악화로 인한 취소 주체별 환불·일정 변경 조건을 명시하세요.',
 '여행 준비물':'필수 서류와 여행 전 준비 사항을 안내하세요.',
 '수하물':'허용 무게와 초과 수하물 요금을 안내하세요.',
 '일정 변경':'날짜 변경 기한과 추가 비용을 명시하세요.',
 '잔금':'납부 기한과 기한 경과 시 처리 기준을 확인하세요.',
 '환불':'환불 대상과 제외 조건, 처리 기간을 명시하세요.',
 '여행 취소':'취소 시점별 위약금과 면제 기준을 확인하세요.',
 '계약금':'계약금 비율과 납부 시점을 명시하세요.',
 '기타':'미답변 문의에서 반복되는 표현과 정책 근거를 확인하세요.'}


def classify(sector,text):
    q=key(text)
    if re.search('담당자|직원연결|상담원|상담사연결|사람과통화',q):return '담당자 연결'
    if sector=='여행사':
        for pattern,label in [('폭설|태풍|기상악화|천재지변|폭우','기상 악화'),('짐을|수하물|수화물|캐리어','수하물'),
                              ('준비물|여권|비자발급','여행 준비물'),('일정변경|날짜를?바꾸|여행날짜변경','일정 변경')]:
            if re.search(pattern,q):return label
    matches=[(len(term),topic) for topic in gaps.SECTORS[sector] for term in gaps.phrases(topic) if term in q]
    if matches:return max(matches)[1]
    for pattern,label in [('환불|환급','환불'),('취소|해약','취소 문의'),('할인','할인 조건'),
                          ('카드|결제방법|계좌이체','결제 방법'),('위치|주소|오시는길','위치'),
                          ('얼마|요금|비용','이용 요금'),('예약','예약 문의')]:
        if re.search(pattern,q):return label
    return '기타'


def day_start(t):
    return (t+32400)//DAY*DAY-32400


def bump(db,uid,day,category,topic,n=1):
    db.execute("""INSERT INTO studio_daily(uid,day,category,topic,amount) VALUES(?,?,?,?,?)
                ON CONFLICT(uid,day,category,topic) DO UPDATE SET amount=amount+excluded.amount""",
               (uid,day,category,topic,n))


def record(db,uid,now,sector,text,reason,outcome):
    topic=classify(sector,text)
    # No customer text or arbitrary caller-provided labels in the aggregate.
    cause={'답변 확인 필요':'정책 근거 부족','직접 연결 요청':'고객의 직접 요청',
           '불만 접수':'불만·항의','권한 외 요청':'승인·권한 제한','운영시간 외 문의':'운영시간 외'}.get(reason)
    cause=cause or {'away':'운영시간 외','review':'정책 근거 부족'}.get(outcome,'AI 안내')
    bump(db,uid,day_start(now),cause,topic)


def archive(db,now):
    # Called in the same write transaction as the original 30-day deletion.
    cutoff=now-30*DAY
    counts=Counter((uid,day_start(start),outcome) for uid,start,outcome in
                   db.execute('SELECT uid,started,outcome FROM studio_calls WHERE started<=?',(cutoff,)))
    for (uid,day,outcome),count in counts.items():
        bump(db,uid,day,'calls',outcome,count)
    db.execute('DELETE FROM studio_calls WHERE started<=?',(cutoff,))
    db.execute('DELETE FROM studio_daily WHERE day<?',(day_start(now)-400*DAY,))


def buckets(now,period):
    today=datetime.fromtimestamp(now,KST).replace(hour=0,minute=0,second=0,microsecond=0)
    if period=='month':
        first=today.replace(day=1)
        starts=[first]
        for _ in range(11):starts.insert(0,(starts[0]-timedelta(days=1)).replace(day=1))
    elif period=='week':
        first=today-timedelta(days=today.weekday())
        starts=[first-timedelta(weeks=i) for i in reversed(range(12))]
    else:
        starts=[today-timedelta(days=i) for i in reversed(range(14))]
    return [dict(start=int(s.timestamp()),label=s.strftime('%Y.%m' if period=='month' else '%m.%d'),
                 total=0,solved=0,unknown=0) for s in starts]


def report(db,uid,now,period,single=False):
    if period not in ('day','week','month'):raise HTTPException(422,'조회 기간을 확인하세요.')
    trend=buckets(now,period)
    if single:trend=trend[-1:]
    start=trend[0]['start']
    month=int(datetime.fromtimestamp(now,KST).replace(day=1,hour=0,minute=0,second=0,microsecond=0).timestamp())
    monthly=Counter()
    topics,causes,issues=Counter(),Counter(),Counter()
    def count(day,outcome,n):
        if day>=month:monthly[outcome]+=n
        if day<start:return
        b=next(b for b in reversed(trend) if b['start']<=day)
        b['total']+=n
        if outcome=='resolved':b['solved']+=n
        if outcome=='ai':b['unknown']+=n
    lo=min(start,month)
    for day,category,topic,n in db.execute("""SELECT day,category,topic,amount FROM studio_daily
            WHERE uid=? AND day BETWEEN ? AND ?""",(uid,lo,now)):
        if category=='calls':count(day,topic,n)
        elif day>=start:
            topics[topic]+=n
            if category!='AI 안내':
                causes[category]+=n
                issues[topic,category]+=n
    for created,outcome in db.execute('SELECT started,outcome FROM studio_calls WHERE uid=? AND started BETWEEN ? AND ?',
                                      (uid,lo,now)):
        count(created,outcome,1)
    config=db.execute('SELECT wage,minutes FROM studio_labor WHERE uid=?',(uid,)).fetchone()
    wage,minutes=config if config else (15000,5)
    def savings(solved):return (solved*minutes*wage+30)//60
    for b in trend:b['saved']=savings(b['solved'])
    def ranked(c):return sorted(c.items(),key=lambda x:(-x[1],x[0]))
    faq=[dict(topic=t,question=EXTRA[t] if t in EXTRA else gaps.TOPICS[t][1],count=n)
         for t,n in ranked(topics) if t!='기타'][:5]
    actions=[]
    for (topic,cause),n in ranked(issues):
        ops=cause in ('운영시간 외','고객의 직접 요청','승인·권한 제한')
        advice={'운영시간 외':'부재중 안내와 다음 상담 가능 시간을 확인하세요.',
                '고객의 직접 요청':ADVICE['담당자 연결'],
                '승인·권한 제한':'직원이 승인할 수 있는 범위와 접수 절차를 명시하세요.',
                '불만·항의':'불만 접수 후 답변 기한과 책임자 연결 기준을 확인하세요.'}.get(cause)
        if not advice:advice=ADVICE.get(topic) or EXTRA.get(topic) or gaps.TOPICS[topic][1]
        if not any(a['advice']==advice for a in actions):
            actions.append(dict(topic=topic,cause=cause,count=n,advice=advice,tab='개통 관리' if ops else '상담 규정'))
        if len(actions)>=5:break
    return dict(trend=trend,faq=faq,causes=ranked(causes),actions=actions,other=topics['기타'],
                month=dict(total=sum(monthly.values()),solved=monthly['resolved'],saved=savings(monthly['resolved']),
                           wage=wage,minutes=minutes),now=now)


def install(portal):
    @portal.app.get('/api/performance')
    def performance(request:Request,period:str='day'):
        with portal.database() as db:
            db.execute('BEGIN')
            uid,_=portal.current(db,request)
            return report(db,uid,portal.now(),period)
