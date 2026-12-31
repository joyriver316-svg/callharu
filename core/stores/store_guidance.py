"""Build current shop guidance from public booking fields, never saved profile data."""
import re

from core.bookings import store_booking

DAYS = '월화수목금토일'
# The same booking names as the desk list in store_industry.js.
METHODS = {'미용실':'서비스 예약','네일아트':'서비스 예약','음식점':'테이블 예약','병원':'진료 예약','학원':'상담 예약',
           '여행사':'상담 예약','숙박업':'입실 예약','주차장':'방문 접수','CS 콜센터':'콜백 예약'}


def compact(text):
    return re.sub(r'[\s?!.,·]', '', text)


def category(topic):
    label = compact(topic)
    for group, aliases in {
        '영업시간': ('운영시간', '진료시간', '영업시간'),
        '휴무일': ('휴무일', '휴무', '정기휴무', '쉬는날'),
        '예약방법': ('예약방법', '예약방식', '예약안내', '예약', *map(compact, METHODS.values())),
        '예약인원': ('방문인원', '예약인원'),
    }.items():
        if label in aliases:
            return group
    return label


def guidance(cfg, profile):
    policy = cfg['policy']
    if not cfg['revision'] or cfg['mode']=='off':
        return []
    manual = {category(t): (t, a) for t, a in profile.get('rules', [])}
    rows = []

    def add(topic, answer, service=''):
        override = manual.get(category(topic))
        rows.append(dict(topic=topic, answer=answer, service=service, override=override))

    hours = policy.get('hours', {})
    if any(hours.values()):
        grouped = {}
        closed = []
        for index, day in enumerate(DAYS):
            periods = hours.get(str(index), [])
            if periods:
                times = ', '.join(start+'~'+end for start,end in periods)
                grouped.setdefault(times, []).append(day)
            else:
                closed.append(day+'요일')
        add('영업시간', '영업시간은 '+' / '.join('·'.join(days)+' '+times for times,days in grouped.items())+'입니다.')
        rest = '정기 휴무일은 '+('·'.join(closed)+'입니다.' if closed else '없습니다.')
        dates = sorted(policy.get('closedDates', []))
        if dates:
            rest += ' 임시 휴무일은 '+', '.join(dates[:5])+(' 외 '+str(len(dates)-5)+'일' if len(dates)>5 else '')+'입니다.'
        add('휴무일', rest)
    method = METHODS.get(profile.get('sector'), '예약 방법')
    if cfg.get('intakePaused'):
        rows.append(dict(topic=method, answer='현재 신규 예약 접수가 일시 중지되었습니다.', service='', override=None))
    else:
        add(method, {
            'auto':'원하는 날짜와 시간을 알려 주세요. 접수 가능한 예약은 자동으로 확정됩니다.',
            'owner':'원하는 날짜와 시간을 알려 주세요. 예약 요청 후 매장 승인을 받아야 확정됩니다.',
            'naver_manual':'예약 요청은 매장에서 네이버 예약 내역을 직접 확인한 뒤 확정합니다.',
        }[cfg['mode']])
    if policy.get('template')=='음식점':
        add('예약 인원', f"예약은 {policy['minParty']}명부터 {policy['maxParty']}명까지 신청할 수 있습니다.")
    for item in policy.get('services', []):
        name = item['name']
        duration = f"{name} 기본 소요 시간은 {item['durationMin']}분입니다."
        if policy.get('template')=='네일아트' and policy.get('extraMin'):
            duration += f" 젤 제거 시 {policy['extraMin']}분이 추가됩니다."
        add(name+' 소요 시간',duration,name)
    return rows


def bind(db, uid, profile):
    from app import callharu_portal
    if getattr(callharu_portal,'STORE_BOOKING_DISABLED',False):
        return profile
    rows = guidance(store_booking.config(db,uid),profile)
    return dict(profile, bookingGuidance=rows) if rows else profile


def lookup(profile, question):
    rows = profile.get('bookingGuidance')
    if not rows:
        return
    q = compact(question)
    if re.search('주차|응대|상담원|직원연결|불편|환자|다치|통증|예약해|예약잡|예약부탁|접수해|처리해|예약변경|예약조회|예약확인|포장|환불|브레이크|점심시간|주문|취소|변경|환불|결제|예약금|불만|긴급|응급|부작용|다쳤|화상|부상|확정해|예외|할인|얼마예요|비용|요금|가격', q):
        return
    q = re.sub('에대해알려주세요$','',q)
    if re.search('소요시간|얼마나걸|몇분걸|시간이얼마나',q):
        matches = [r for r in rows if r['service'] and compact(r['service']) in q]
        if not matches and q in ('소요시간','얼마나걸리나요','얼마나걸려요'):
            matches = [r for r in rows if r['service']]
        if len(matches)!=1:
            return
        row = matches[0]
    else:
        if re.search('휴무|쉬는날|쉬나요|쉬어요|정기휴일',q):
            topic = '휴무일'
        elif re.search('영업시간|운영시간|진료시간|몇시.*(열|닫|까지|부터|오픈)|오픈시간|문열|문닫',q):
            topic = '영업시간'
        elif re.search('예약인원|몇명.*예약|예약.*몇명|방문인원',q):
            topic = '예약인원'
        elif category(q)=='예약방법' or re.search('예약방법|예약방식|예약.*어떻게|어떻게.*예약',q):
            topic = '예약방법'
        else:
            return
        row = next((r for r in rows if category(r['topic'])==topic),None)
        if not row:
            return
    topic, answer = row['override'] or (row['topic'],row['answer'])
    return dict(topic=topic,answer=answer,source=('상담 규정 · ' if row['override'] else '예약 설정 · ')+topic,review=False)


def shop_reply(portal, profile, question):
    # The shop preview has its own dialogue engine. Keep protected intents there.
    if (portal.studio_questions.blocked(profile['sector'],question) or
            re.search('긴급|응급|불만|예외|직원연결|상담원|주문해|예약해|예약잡|취소해|변경해|처리해|결제해|확정해|담당자연결|승인해|환불해',compact(question))):
        return None
    if re.search('그리고|하고싶|이랑|도되나요.*되나요',compact(question)):
        return None
    hit = lookup(profile,question)
    if hit:
        return hit
    match = portal.matched_rule(profile['sector'],profile.get('rules',[]),question)
    if match:
        return dict(topic=match[0],answer=match[1],source='상담 규정 · '+match[0],review=False)
