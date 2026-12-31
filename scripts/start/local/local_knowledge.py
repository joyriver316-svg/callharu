"""Account-scoped facts and Korean question routing for local shop previews."""
import re

from app.stores.studio_questions import blocked


def key(text):
    return re.sub(r'[^가-힣a-z0-9]', '', text.lower())


COMMON = {
    '가게 이름': r'상호|가게이름|매장이름|여기어디죠',
    '영업시간': r'영업시간|운영시간|이용시간|장사시간|몇시부터몇시|언제부터언제까지|몇시.*영업',
    '휴무일': r'휴무|쉬는날|언제쉬|쉬나요|쉬세요|휴일|쉬는요일|쉬는일|며칠쉬|쉬시|정기휴점|쉬는지',
    '브레이크타임': r'브레이크|breaktime|쉬는시간|휴게시간|중간에쉬|점심시간|준비시간',
    '위치': r'위치|주소|어디로가|찾아가|찾아오|가는길|어디에?있|어딘가|어디인가|어디예|어디에요|어떻게가',
    '주차': r'주차|파킹|차량?(?:을|를)?(?:댈|대도|대는|세울|세워|가져|가지고|끌고)|차끌고|차가지고',
    '예약 방법': r'예약|자리(?:를)?(?:잡|맡|예약)|미리신청|방문접수',
    '예약 변경': r'예약.*(?:변경|바꾸|옮기|미루)',
    '예약 취소': r'예약.*(?:취소|환불)',
    '가격': r'가격|비용|요금|금액|얼마',
    '추가 안내': r'추가안내|알아둘|주의사항|유의사항',
}
INDUSTRY = {
    '음식점': {'대표 메뉴':r'메뉴|뭐가맛|잘나가는|추천음식|대표음식|뭐팔|무슨음식|맛있는거',
            '단체 예약':r'단체|회식|대관|여럿이|모임예약',
            '포장':r'포장|테이크아웃|takeout|싸갈|싸주|가져갈',
            '배달':r'배달|딜리버리|배송', '반려동물':r'반려|강아지|애견|고양이|펫동반'},
    '미용실': {'서비스 가격':r'가격|비용|요금|얼마|시술비', '시술 가격':r'가격|비용|요금|얼마|시술비', '디자이너':r'디자이너|담당선생|담당자지정|원장님',
            '당일 예약':r'당일예약|오늘.*예약'},
    '병원': {'진료 과목':r'진료과|무슨과|어떤과','접수 마감':r'접수.*(?:마감|까지|종료|언제)',
           '준비 서류':r'준비물|서류|챙겨|가져갈','영업시간':r'진료시간|진료하'},
    '학원': {'수업 시간':r'수업시간|강의시간|시간표|수업.*몇시', '수강료':r'수강료|학원비|수업료|비용|얼마',
           '대상 학년':r'학년|몇살|나이', '체험 수업':r'체험|시범수업|맛보기', '셔틀버스':r'셔틀|통학|학원버스|차량운행'},
    '숙박업': {'입퇴실':r'입실|퇴실|체크인|체크아웃','조식':r'조식|아침식사'},
    '주차장': {'요금':r'요금|비용|주차비|금액|얼마', '할인':r'할인|감면','출차 장애':r'차단기|출차장애|출구가안'},
    '여행사': {'잔금':r'잔금|남은금액|남은여행비','기한 연장':r'기한연장|납부연장','여행 취소':r'여행취소|여행환불|위약금'},
    'CS 콜센터': {'배송':r'배송|택배|도착', '취소·환불':r'취소|환불|반품','상담원':r'상담원|직원연결|담당자연결'},
}
OPEN = r'오픈|open|개점|문여|여는|열(?:어|고|리|죠|나요|까|니|때|길|지)|엽니|여시|여세요|여나요|여니|여실|여나|열죠|시작시간|영업시작|장사시작|몇시부터|언제부터|영업개시|(?:영업|장사).*시작'
CLOSE = r'마감|폐점|클로즈|close|닫|끝나|끝내|끝나는|영업종료|영업끝|종료시간|문닫|장사.*끝|장사끝|몇시까지|언제까지|늦게까지'
CLOCK = re.compile(r'(?<!\d)(오전|오후)?\s*(\d{1,2})(?::(\d\d)|시(?!간)(?:\s*(\d{1,2})분)?|(?=에|부터|까지))')


def hours(values, text):
    """Use the time controls first. Extract only an unambiguous single interval."""
    start, end = values.get('open'), values.get('close')
    if start and end and start != end and all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', t) for t in (start, end)):
        return start, end
    if re.search(r'요일|평일|주말|공휴일|휴일|브레이크|점심|주문|라스트|접수|제외|변경|격주', text):
        return None
    matches = list(CLOCK.finditer(text))
    if len(matches) != 2 or not re.fullmatch(r'\s*(?:에?\s*열고|오픈[, ]*|부터|[~～–-])\s*', text[matches[0].end():matches[1].start()]):
        return None
    if not re.fullmatch(r'(?:매일|영업시간|운영시간|오픈|개점|[:：\s])*', text[:matches[0].start()]):
        return None
    if not re.fullmatch(r'\s*(?:에|까지)?\s*(?:닫아요|닫습니다|마감|문을 닫습니다|영업합니다|입니다|영업)?[.!\s]*', text[matches[1].end():]):
        return None
    times = []
    for m in matches:
        period, hour, colon, minute = m.groups()
        h, mm = int(hour), int(colon or minute or 0)
        if h > 23 or mm > 59 or (period and not 1 <= h <= 12):
            return None
        if period:
            h = h % 12 + (12 if period == '오후' else 0)
        elif not colon and 1 <= h <= 12 and not (len(hour) == 2 and hour.startswith('0')):
            return None
        times.append(f'{h:02}:{mm:02}')
    return times if times[0] != times[1] else None


def triples(values, rules):
    shop = values['shop'].strip()
    facts = {topic: answer for topic, answer, _ in rules}
    facts.update({'상호':shop, '업종':values['sector'], '첫인사':values['first'], '마지막 인사':values['last']})
    parking = facts.get('주차', '')
    free = re.fullmatch(r'(\d+)시간 무료 주차가 가능합니다\.', parking)
    if free:
        facts['무료 주차 시간(분)'] = int(free[1])*60
        facts['주차 가능'] = True
    elif parking == '주차가 어렵습니다.':
        facts['주차 가능'] = False
    interval = hours(values, facts.get('영업시간', ''))
    if interval:
        facts['영업 시작'], facts['영업 종료'] = interval
    return [[shop, predicate, value] for predicate, value in facts.items()]


def intent(q, sector):
    opening, closing = re.search(OPEN, q), re.search(CLOSE, q)
    if re.search(r'라스트오더|마지막주문|주문마감|주문.*몇시까지', q):
        return '주문 마감'
    if re.search(r'주차|파킹', q) and sector != '주차장':
        return '주차'
    if re.search(r'예약.*(?:취소|환불|변경|바꾸|미루)', q):
        return '예약 취소' if re.search('취소|환불', q) else '예약 변경'
    if re.search(r'지금|현재|오늘|내일|모레|주말|평일|요일|공휴일|이번주', q) and (
            opening or closing or re.search(r'영업|운영|쉬나|장사|쉬어|문열|문을열|하나요$', q)):
        return '일정'
    for topic, pattern in INDUSTRY.get(sector, {}).items():
        if re.search(pattern, q):
            return topic
    for topic in ('예약 취소','예약 변경','브레이크타임','주차','예약 방법','휴무일','위치','가게 이름','추가 안내'):
        if re.search(COMMON[topic], q):
            return topic
    if re.search(r'택배|배송|출발|기차|버스|지하철|비행기|배차|행사|공연|이벤트|수업|상담원|고객센터', q):
        return None
    if (opening and closing) or '몇시부터몇시' in q:
        return '영업시간'
    if closing:
        return '영업 종료'
    if opening:
        return '영업 시작'
    for topic in ('영업시간', '가격'):
        if re.search(COMMON[topic], q):
            return topic
    return None


def restricted(sector, question):
    return bool(blocked(sector, question) or re.search(
        r'주문(?:을)?(?:넣어|해줘|해주세요|부탁)|예약(?:을)?(?:해주세요|해줘|잡아)|취소해|변경해|결제해', key(question)))


def answer(saved, question):
    values, rules = saved['values'], saved['rules']
    shop, sector = values['shop'].strip(), values['sector']
    facts = {t:v for s,t,v in saved.get('facts', []) if s == shop}
    if not facts:  # Existing PC files predate structured facts.
        facts = {t:v for _,t,v in triples(values, rules)}
    q = key(question)
    if len(key(shop)) >= 2:
        q = q.replace(key(shop), '', 1)

    def reply(topic, text):
        return dict(topic=topic, answer=text, source='홈 · '+topic, review=False)

    def missing(topic='담당자 확인'):
        return dict(topic=topic, answer='등록된 정보만으로는 확인하기 어렵습니다. 담당자 확인이 필요합니다.',
                    source='홈 · '+topic, review=True)

    if restricted(sector, question):
        return missing()
    if re.fullmatch(r'(?:네|예)?(?:감사합니다|고마워요|끊을게요|수고하세요|안녕히계세요)', q):
        return reply('마지막 인사', values['last'])
    if q in ('안녕하세요','여보세요','안녕하십니까'):
        return reply('첫인사', values['first'])
    topic = intent(q, sector)
    exact = next((t for t, _, sample in rules if key(question) in (key(t), key(sample), key(t)+'에대해알려주세요')), None)
    if exact and (exact != '영업시간' or not topic):
        topic = exact
    if topic == '주차' and '무료 주차 시간(분)' in facts and re.search('몇시간|얼마나|몇분', q):
        mins = facts['무료 주차 시간(분)']
        return reply('주차', f'{mins // 60}시간 무료 주차가 가능합니다.')
    if topic == '주차' and '무료 주차 시간(분)' in facts and re.search('추가|초과|어디|위치|몇층|몇대',q):
        return reply('주차', facts['주차']+' 그 밖의 주차 정보는 확인이 필요합니다.')
    if topic == '일정':
        parts = [facts[t] for t in ('영업시간','휴무일','브레이크타임') if t in facts]
        return reply('영업 일정', ' '.join(parts)) if parts else missing('영업 일정')
    if topic in ('영업 시작','영업 종료'):
        if topic not in facts:
            topic = '영업시간'
        else:
            h, m = map(int, facts[topic].split(':'))
            time = ('오전 ' if h < 12 else '오후 ') + str(h % 12 or 12) + '시'
            if m:
                time += f' {m}분'
            return reply(topic, time + ('에 문을 엽니다.' if topic == '영업 시작' else '에 문을 닫습니다.'))
    if not topic:
        hits = [t for t, _, _ in rules if len(key(t)) >= 2 and key(t) in q]
        topic = hits[0] if len(hits) == 1 else None
    if topic == '영업시간' and '영업 시작' in facts and '영업 종료' in facts:
        start, end = facts['영업 시작'], facts['영업 종료']
        return reply(topic, f'{start}부터 ' + ('다음 날 ' if start > end else '') + f'{end}까지 영업합니다.')
    if topic == '서비스 가격' and topic not in facts and '시술 가격' in facts:
        topic = '시술 가격'  # saved before the rename
    if topic and topic in facts:
        return reply(topic, facts[topic])
    return missing(topic or '담당자 확인')

