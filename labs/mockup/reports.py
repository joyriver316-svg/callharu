"""리포트 화면의 예시 숫자. 업종과 날짜로 정해지므로 새로고침해도 같고, 실제 고객 기록이 아니다."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import random

KST = timezone(timedelta(hours=9))
HISTORY = 110  # days with calls; anything older stays at zero
OUTCOMES = [('resolved', 70), ('ai', 8), ('review', 9), ('transfer', 9), ('away', 4)]
TRANSFER = [('고객의 직접 요청', 5), ('승인·권한 제한', 3), ('불만·항의', 2)]
# Calls per day, busy hours, topics callers ask about, topics of the two unanswered questions in SHOPS.
SECTORS = {
    '미용실': (13, [10, 11, 14, 17, 18], [('서비스 예약', '이번 주 토요일에 예약할 수 있나요?'), ('커트 가격', '커트 가격이 얼마인가요?'), ('영업시간', '몇 시까지 하나요?'), ('주차', '주차할 수 있나요?'), ('예약 변경', '예약 시간을 바꿀 수 있나요?')], ['민감성 두피', '단체 메이크업']),
    '네일아트': (11, [11, 13, 16, 18, 19], [('서비스 예약', '오늘 저녁에 예약할 수 있나요?'), ('네일 가격', '젤 네일은 얼마인가요?'), ('영업시간', '몇 시까지 하나요?'), ('예약 변경', '예약을 내일로 옮길 수 있나요?'), ('주차', '주차할 수 있나요?')], ['사진 디자인', '동시 서비스']),
    '음식점': (19, [11, 12, 16, 17, 18], [('단체 예약', '저녁에 8명 자리가 있나요?'), ('영업시간', '몇 시까지 하나요?'), ('포장', '포장되나요?'), ('마지막 주문', '마지막 주문은 몇 시인가요?'), ('주차', '주차할 수 있나요?')], ['돌잔치', '알레르기 재료']),
    '병원': (24, [9, 10, 11, 14, 15], [('진료 예약', '내일 오전에 진료받을 수 있나요?'), ('영업시간', '점심시간은 언제인가요?'), ('진료 서류', '진단서를 받으려면 무엇이 필요한가요?'), ('휴무일', '토요일에도 진료하나요?'), ('주차', '주차할 수 있나요?')], ['보험 서류', '검사 결과']),
    '학원': (12, [14, 15, 16, 19, 20], [('수강료', '수강료가 얼마인가요?'), ('체험 수업', '체험 수업을 들을 수 있나요?'), ('수업 시간', '중학생 수업은 몇 시인가요?'), ('환불', '중간에 그만두면 환불되나요?'), ('주차', '차로 데려다줘도 되나요?')], ['형제 할인', '방학 특강']),
    '여행사': (14, [10, 11, 14, 15, 16], [('여행 취소', '취소하면 위약금이 있나요?'), ('계약금', '계약금은 얼마인가요?'), ('잔금', '잔금은 언제까지 내나요?'), ('영업시간', '상담은 몇 시까지 하나요?'), ('환불', '환불은 얼마나 걸리나요?')], ['일정 변경', '여권 유효기간']),
    '숙박업': (15, [10, 14, 15, 20, 21], [('체크인', '몇 시부터 입실할 수 있나요?'), ('예약 취소', '취소하면 환불되나요?'), ('조식', '조식이 포함되나요?'), ('주차', '주차할 수 있나요?'), ('체크아웃', '퇴실은 몇 시까지인가요?')], ['파티 장식', '숙박 연장']),
    '주차장': (16, [8, 9, 12, 18, 22], [('기본 요금', '기본 요금이 얼마인가요?'), ('추가 요금', '10분 넘으면 얼마인가요?'), ('주차 할인', '할인받을 수 있나요?'), ('영업시간', '밤에도 나갈 수 있나요?'), ('출차 장애', '정산했는데 문이 안 열려요.')], ['차단기 고장', '중복 결제']),
    'CS 콜센터': (38, [9, 10, 11, 14, 16], [('배송', '언제 도착하나요?'), ('교환', '사이즈를 바꿀 수 있나요?'), ('환불', '환불은 며칠 걸리나요?'), ('상담원 연결', '상담원과 통화할 수 있나요?'), ('영업시간', '상담은 몇 시까지 하나요?')], ['환불 금액', '오배송'])}
ADVICE = {'운영시간 외': '부재중 안내와 다음 상담 가능 시간을 확인하세요.', '고객의 직접 요청': '담당자 응대 가능 시간과 부재중 접수 절차를 확인하세요.',
          '승인·권한 제한': '직원이 승인할 수 있는 범위와 접수 절차를 명시하세요.', '불만·항의': '불만 접수 후 답변 기한과 책임자 연결 기준을 확인하세요.'}


def pick(rng, pairs):
    return rng.choices([p[0] for p in pairs], [p[1] for p in pairs])[0]


@lru_cache(4000)
def day_calls(sector, day):
    """[(hour, outcome, topic, cause)] of one day."""
    volume, busy, topics, missing = SECTORS[sector]
    rng = random.Random(f'{sector}{day}')
    rows = []
    for _ in range(round(volume * rng.uniform(.7, 1.3) * (1.25 if day.weekday() in (4, 5) else 1))):
        outcome = pick(rng, OUTCOMES)
        cause = {'review': '정책 근거 부족', 'away': '운영시간 외', 'transfer': pick(rng, TRANSFER)}.get(outcome)
        topic = pick(rng, [(missing[0], 3), (missing[1], 2)]) if outcome == 'review' else pick(rng, [(t[0], w) for t, w in zip(topics, (9, 7, 5, 4, 2))])
        hour = rng.choice(busy) if rng.random() < .65 else rng.randint(9, 20)
        rows.append((22 if outcome == 'away' else hour, outcome, topic, cause))
    return rows


def calls(sector, start, end):
    now = datetime.now(KST)
    first = max(start, now.date() - timedelta(days=HISTORY))
    for n in range((min(end, now.date()) - first).days + 1):
        day = first + timedelta(days=n)
        for row in day_calls(sector, day):
            if day < now.date() or row[0] <= now.hour:
                yield (day, *row)


def money(solved, labor):
    return round(solved * labor['minutes'] * labor['wage'] / 60)


def month_start(day, back=0):
    for _ in range(back):
        day = day.replace(day=1) - timedelta(days=1)
    return day.replace(day=1)


def month_calls(sector, period):
    first = date.fromisoformat(period + '-01')
    return sum(1 for _ in calls(sector, first, month_start(first + timedelta(days=32)) - timedelta(days=1)))


def insight(sector, rows, answered, questions):
    """Ranked topics, causes and advice in the shape of studio_performance.report."""
    asked = dict(SECTORS[sector][2]) | dict(zip(SECTORS[sector][3], questions))
    ranked = lambda c: sorted(c.items(), key=lambda x: (-x[1], x[0]))
    topics, causes, issues = (Counter(x) for x in ((r[3] for r in rows), (r[4] for r in rows if r[4]), ((r[3], r[4]) for r in rows if r[4])))
    faq = [dict(topic=t, question=asked[t], count=n) for t, n in ranked(topics)][:5]
    actions, seen = [], set()
    for (topic, cause), n in ranked(issues):
        advice = ADVICE.get(cause) or f'“{asked[topic]}”에 답할 내용을 등록하세요.'
        if advice in seen or cause == '정책 근거 부족' and (answered(asked[topic]) or answered(topic + ' 안내해 주세요.')):
            continue
        seen.add(advice)
        actions.append(dict(topic=topic, cause=cause, count=n, advice=advice,
                            tab='상담 규정' if cause in ('정책 근거 부족', '불만·항의') else '개통 관리'))
    return dict(faq=faq, causes=ranked(causes), actions=actions[:5], other=0)


def performance(sector, period, labor, answered, questions):
    now = datetime.now(KST)
    today = now.date()
    if period == 'month':
        starts = [month_start(today, n) for n in reversed(range(12))]
    elif period == 'week':
        starts = [today - timedelta(days=today.weekday() + 7 * n) for n in reversed(range(12))]
    else:
        starts = [today - timedelta(days=n) for n in reversed(range(14))]
    rows = list(calls(sector, starts[0], today))
    trend = []
    for start, end in zip(starts, starts[1:] + [today + timedelta(days=1)]):
        part = Counter(r[2] for r in rows if start <= r[0] < end)
        trend.append(dict(start=int(datetime.combine(start, datetime.min.time(), KST).timestamp()), label=start.strftime('%Y.%m' if period == 'month' else '%m.%d'),
                          total=part.total(), solved=part['resolved'], unknown=part['ai'], saved=money(part['resolved'], labor)))
    month = Counter(r[2] for r in calls(sector, today.replace(day=1), today))
    return dict(insight(sector, rows, answered, questions), trend=trend, now=int(now.timestamp()),
                month=dict(total=month.total(), solved=month['resolved'], saved=money(month['resolved'], labor), **labor))


def operations(sector, labor, pending):
    now = datetime.now(KST)
    rows = list(calls(sector, now.date(), now.date()))
    counts = Counter(r[2] for r in rows)
    solved = counts['resolved']
    return dict(now=int(now.timestamp()), total=len(rows), counts={k: counts[k] for k, _ in OUTCOMES}, voice=len(rows) * 2 // 3,
                turns=len(rows) * 2, hours=[sum(r[1] == h for r in rows) for h in range(24)], rate=round(100 * solved / len(rows), 1) if rows else None,
                transfers=counts['transfer'], replied=counts['transfer'] // 2, pending=len(pending),
                queue=pending[:5], saved=money(solved, labor), **labor)


def monthly(sector, period, labor, answered, questions):
    today = datetime.now(KST).date()
    months = [month_start(today, n).isoformat()[:7] for n in range(12)]
    period = period if period in months else months[1]
    first = date.fromisoformat(period + '-01')

    def stats(start):
        rows = list(calls(sector, start, month_start(start + timedelta(days=32)) - timedelta(days=1)))
        solved = sum(r[2] == 'resolved' for r in rows)
        return rows, dict(total=len(rows), solved=solved, saved=money(solved, labor), rate=round(100 * solved / len(rows), 1) if rows else None,
                          complaints=sum(r[4] == '불만·항의' for r in rows), **labor)
    rows, current = stats(first)
    _, previous = stats(month_start(first, 1))
    change = None if None in (current['rate'], previous['rate']) else round(current['rate'] - previous['rate'], 1)
    complaints = Counter(r[3] for r in rows if r[4] == '불만·항의').most_common(5)
    return dict(insight(sector, rows, answered, questions), period=period, months=months, current=current, previous=previous, change=change,
                complaints=[dict(topic=t, count=n) for t, n in complaints])


def booking(sector, days, bookings):
    """Past days are invented; today comes from the bookings on the booking screen."""
    today = datetime.now(KST).date()
    channels = {}
    for key, share in (('owner', 2), ('web', 2.4), ('phone', 1.6)):
        rng = random.Random(sector + key)
        past = [rng.randint(0, round(share * 1.7)) for _ in range(30)][-(days - 1):]
        live = [b for b in bookings if b['source'] == key]
        old, status = sum(past), Counter(b['status'] for b in live)
        lost, gone, missed = round(old * .06), round(old * .08), round(old * .05)
        channels[key] = dict(daily=past + [len(live)], requests=old + len(live), confirmed=old - lost + status['confirmed'] + status['completed'] + status['no_show'],
                             declined=lost + status['declined'], cancelled=gone + status['cancelled'], pending=status['requested'], manual=0,
                             completed=old - lost - gone - missed + status['completed'], noShow=missed + status['no_show'],
                             processed=old + len(live) - status['requested'], median=dict(owner=0, web=420, phone=300)[key], p90=dict(owner=60, web=2400, phone=1800)[key],
                             messages=dict.fromkeys(('accepted', 'simulated', 'failed', 'unknown', 'waiting', 'skipped'), 0))
    total = {k: sum(c[k] for c in channels.values()) for k in channels['web'] if isinstance(channels['web'][k], int)}
    channels['all'] = dict(total, median=240, p90=2100, daily=[sum(x) for x in zip(*(c['daily'] for c in channels.values()))], messages=dict(channels['web']['messages']))
    return dict(start=(today - timedelta(days=days - 1)).isoformat(), end=today.isoformat(), channels=channels)
