"""Korean phone preview. Evidence stays in the shop, slots stay in one dialogue."""
import re
if __package__:
    from . import local_graph as graph, local_knowledge as kb
else:
    import local_graph as graph, local_knowledge as kb

NATIVE = dict(zip('한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 열한 열두'.split(),range(1,13)))
NUM = re.compile(r'(?<![가-힣])('+'|'.join(reversed(NATIVE))+r')\s*(?=시|명|분|인분|개|대(?:가|를|는|도|씩|$))')
DAY = re.compile(r'[월화수목금토일]요일')
TIME = re.compile(r'(오전|오후|저녁|아침)?\s*(\d{1,2})\s*시(?!간)(?:\s*(?:\d{1,2}\s*분|반))?')
AMOUNT = re.compile(r'\d[\d,]*(?:만|천)?원')
SIZE = re.compile(r'\d+(?:명|인분|인 가족|인석)')
PERIOD = r'오전|오후|아침|저녁'
EXTRA = re.compile(r'(?:이나|거나|고|랑|하고|과|와|및|이랑|[요죠]|안\s*되면)\s*(?=(?:[월화수목금토일]요일|차도|차를|주차|배달|포장|샴푸|디자이너|신분증|병원\s*문|책값|교재비|짐도|경차|기한\s*연장|여권|반품|상담원|전화번호|그때\s*포장|초과하면))')
ORDER = re.compile(r'(?:주문|예약|접수|결제|취소|변경)(?:을|를)?(?:넣어|받아|잡아|진행해|해|부탁|처리해)(?:주|줘|드려|합니다|할게)')
RISK = '오안내 주의'


def normalize(text):
    text = re.sub(r'([월화수목금토일])욜',r'\1요일',text)
    text = re.sub(r'밤\s*(?=\d|[한두세네다여일아열])','오후 ',text)
    text = re.sub(r'(오전|오후|아침|저녁)(?=[한두세네다여일아열])',r'\1 ',text)
    text = re.sub(r'낮\s*(?=열두|12)', '오후 ',text)
    digits='일이삼사오육칠팔구'
    def minute(m):
        tens,ten,ones=m.groups()
        value=((digits.index(tens)+1 if tens else 1)*10 if ten else 0)+(digits.index(ones)+1 if ones else 0)
        return str(value)+'분' if 0<value<60 else m[0]
    text=re.sub(r'(?<=시)\s*(?:([일이삼사오])?(십))?([일이삼사오육칠팔구])?\s*분',minute,text)
    text = NUM.sub(lambda m:str(NATIVE[m[1]]),text)
    text = re.sub(r'(\d{1,2}):(\d\d)',r'\1시 \2분',text)
    return text


def correct(text):
    # Drop only the retracted subject, retaining an explicitly shared weekday.
    m = re.search(r'(?:말고|(?:가|이)\s*아니라)\s*(.+)',text)
    if not m:
        return text
    rest = m[1]
    if re.match('시작|오픈|여는',rest):
        return '영업 시작 시간'
    if re.match('끝|마감|닫는|몇\\s*시에?\\s*문\\s*닫',rest):
        return '영업 종료 시간'
    if TIME.search(rest) or re.search('포장|배달|주차|예약|영업|[월화수목금토일]요일',rest):
        day = DAY.search(text[:m.start()])
        return (day[0]+' ' if day and not DAY.search(rest) else '')+rest
    return text


def clauses(text, split, sector):
    text = correct(normalize(text))
    text = re.sub(r'(?:아니면|혹은|또는)\s*(?:직접\s*)?(?=포장|배달|주차|예약)','?',text)
    text = re.sub(r'(?:이랑|랑|하고|고)\s*(?=대표\s*메뉴|무슨\s*요일)', '?',text)
    if sector=='숙박업':
        text = re.sub(r'(방|객실)[은는을]?\s*몇\s*시부터\s*들어가고\s*언제까지\s*비워야', '입실 퇴실 시간', text)
    def boundary(m):
        # Preserve verbs and question endings, remove coordinating particles.
        return (m[0].strip() if m[0].strip() in ('고','요','죠','거나') else '')+'?'
    text = EXTRA.sub(boundary,text)
    text = re.sub(r'(?<=마감)이랑\s*(?=병원)', '?',text)
    return split(text)


def remember(slots, text):
    compact = re.sub(r'\s','',text)
    for label,pattern in [('인원',SIZE),('금액',AMOUNT),('시각',TIME)]:
        matches=list(pattern.finditer(compact))
        if matches:
            slots[label]=matches[-1][0] if len(matches)==1 else ''


def inherit(text, slots, day):
    q = re.sub(r'\s','',text)
    for ref,label in [('같은시간|그시간','시각'),('같은인원|그인원','인원'),('같은금액|그금액|그가격','금액')]:
        if re.search(ref,q):
            if not slots.get(label):
                return ''
            q = re.sub(ref,slots[label],q)
            if label=='시각':
                return (day if not DAY.search(q) else '')+q+' 영업하나요'
            return q
    t = TIME.search(q)
    if t and day and re.fullmatch(r'(?:그럼|그러면|그날|그때)?(?:오전|오후|저녁|아침)?\d{1,2}시(?:\d+분|반)?(?:에|는|에는|은|도|에도)?요?',q):
        old = re.match(PERIOD,slots.get('시각',''))
        prefix = old[0] if old and not t[1] and 1<=int(t[2])<=12 else ''
        return day+' '+prefix+t[0]+' 영업하나요'
    return text


def hold(topic, message='', category='정보 부족'):
    return dict(topic=topic,answer=message or f'{topic}에 대해서는 담당자 확인이 필요합니다.',
                source='확인 필요 · '+topic,review=True,category=category)


def known(topic,text):
    return dict(topic=topic,answer=text,source='홈 · '+topic,review=False)


def schedule(shop, query, day):
    q = re.sub(r'\s','',query)
    clocks = list(graph._CLOCK.finditer(q))
    if len(clocks)!=2 or not day or not re.search('영업|문열|여나요|여세요|방문|가도|장사',q):
        return None
    facts = graph.read(shop,graph.SCHEDULE)
    if not facts or len(DAY.findall(q))>1:
        return hold('영업 일정')
    first,last=clocks
    if first[1] and not last[1] and int(last[2])<=12:
        last=graph._CLOCK.fullmatch(first[1]+last[0])
    checks=[graph.schedule(facts,q,t,day) for t in (first,last)]
    if any(r['review'] for r in checks):
        return hold('영업 일정')
    if checks[0]['topic']=='휴무일':
        return checks[0]
    if re.search('부터|까지|내내|~',q):
        def mins(m):
            h=int(m[2])
            if m[1]:
                h=h%12+(12 if m[1] in ('오후','저녁') else 0)
            return h*60+int(m[3] or (30 if m[4] else 0))
        start,end=mins(first),mins(last)
        if start>=end:
            return hold('영업 일정')
        pause=facts.get('브레이크타임','')
        times=re.findall(r'(\d\d):(\d\d)',pause)
        if len(times)==2:
            a,b=[int(h)*60+int(m) for h,m in times]
            if start<b and end>a:
                return graph.answer('영업 일정','해당 시간 내내 이용하기는 어렵습니다. '+pause,graph.SCHEDULE)
    return graph.answer('영업 일정',' '.join(r['answer'] for r in checks),graph.SCHEDULE)


# Industry phrases select a registered topic, never a pre-written business fact.
ALIASES = {
    '음식점': {'대표 메뉴':'주력.*음식|주로파는','포장':'싸가도|싸갈수|테이크아웃','배달':'집으로가져다|집까지가져다'},
    '미용실': {'디자이너':'원하는선생님|선생님.*선택|디자이너지정','당일 예약':'오늘예약|당일예약'},
    '병원': {'진료 과목':'내과|외과|이비인후과|소아과|피부과','준비 서류':'신분증.*챙겨'},
    '학원': {'셔틀버스':'태워주는차|태워주시|통학차','수강료':'월수강료|학원비'},
    '숙박업': {'입퇴실':'방.*(?:들어가|비워|나가)|객실.*(?:입장|나가)','예약 취소':'취소.*언제까지무료'},
    '주차장': {'할인':'경차.*(?:싸게|저렴|할인)','요금':'기본요금'},
    '여행사': {'잔금':'여행비나머지|잔금언제','기한 연장':'내는날짜.*늦|기한연장','여행 취소':'여행취소방법'},
    'CS 콜센터': {'배송':'집에오기까지|배송며칠','상담원':'사람.*연결|상담원연결번호','취소·환불':'반품신청'},
}
COMMON = {'주차':'차갖[구고]|차도댈|공짜로차|차를댈','휴무일':'무슨요일.*안여|언제문을안',
          '브레이크타임':'중간에식사|브레이크타임','영업 시작':'제일빨리들어|오픈이',
          '영업 종료':'장사몇시까지|몇시까진가|병원문닫는|저녁.*끝나'}


def interpret(shop, query, part, history, day, slots):
    sector=shop.data['values']['sector']
    q=kb.key(query)
    options=shop.options
    if ORDER.search(q):
        return hold('접수 요청','요청이 접수되지 않았습니다. 직원에게 직접 요청해 주세요.',RISK)
    if re.search('안내견|보조견',q) and not re.search('안내견|보조견',options.get('반려동물','')):
        return hold('안내견 동반',category=RISK)
    if '배달' in q and TIME.search(q):
        policy=options.get('배달','')
        if re.fullmatch(r'(?:저희가게는)?배달(?:을)?(?:하지않습니다|불가합니다)',kb.key(policy)):
            return known('배달',policy)
        return hold('해당 시간 배달',category=RISK)
    if '포장' in q and TIME.search(q):
        return hold('해당 시간 포장',category=RISK)
    if re.search('그때포장|브레이크.*포장|쉬는시간.*포장',q):
        return hold('휴식 시간 중 포장',category=RISK)
    if '단체' in q or ('예약' in q and SIZE.search(q)):
        count=SIZE.search(q)
        if count and '단체 예약' in options:
            limits=graph.read(shop,'이용 조건')
            n=int(re.match(r'\d+',count[0])[0])
            if not limits.get('단체 최소 인원') and not limits.get('단체 최대 인원'):
                return hold('단체 예약 기준',category=RISK)
            if any(x in q for x in ('가격','요금','비용','할인','보증금','예약금','자리','남았')):
                return hold('단체 예약 세부 조건',category=RISK)
            outside=n<limits.get('단체 최소 인원',0) or n>limits.get('단체 최대 인원',float('inf'))
            prefix=f'{n}명은 등록된 단체 기준에 맞지 않습니다. ' if outside else '등록된 단체 예약 기준을 안내해 드릴게요. '
            return graph.answer('단체 예약',prefix+options['단체 예약'],'이용 조건')
    if re.search('용기값|용기비|포장비',q):
        fee=graph.read(shop,'이용 조건').get('포장 비용')
        if fee:
            return graph.answer('포장 비용',f'등록된 포장 비용은 {fee}입니다.','이용 조건')
    if '주차' in q and re.search('초과|추가요금',q) and '이후' not in options.get('주차',''):
        return hold('주차 추가 요금', (options.get('주차','')+' 추가 요금은 담당자 확인이 필요합니다.').strip())
    if re.search('주차장입구|주차권|진입높이|주차장높이',q):
        return None
    if re.search('그럼|얼마나|공짜',q) and history and history[-1]=='주차' and '공짜' in q:
        q='주차'
    if re.search('무료.*맞나',q) and '주차' not in q and '시간' in q and not re.search('취소|조식|예약',q):
        if history and history[-1]=='주차':
            q='주차'
    if '몇층' in q and '주차' not in q:
        address=options.get('위치','')
        floors=re.findall(r'(?:지하\s*)?\d+층',address)
        if len(floors)==1 and ('건물' in q or '올라' in q or '가게' in q):
            return known('위치',floors[0]+'입니다.')
    name=kb.key(shop.data['values']['shop'])
    if name and name in q and re.fullmatch(r'(?:여보세요|거기|혹시|여기)*'+re.escape(name)+r'(?:맞죠|맞나요|인가요|맞습니까)',q):
        return known('가게 이름','네, '+shop.data['values']['shop']+'입니다.')
    if re.search('장사준비하는시간|장사준비시간',q) and '브레이크타임' in options:
        return known('브레이크타임',options['브레이크타임'])
    if '주차' not in q and '예약' not in q:
        result=schedule(shop,query,day)
        if result:
            return result
    if re.search('시간|요일|오전|오후|저녁',q) and re.search('(?:까지하는거|까지하나요|까지하시나요)',q) and not re.search('주문|접수|포장|배달|수업|요일',q):
        return shop.responses('몇 시에 닫나요').copy()
    if '얼마' in q and '초과' in q:
        return hold('추가 요금')
    # Require explicit evidence for secondary attributes, even with a strong topic hit.
    checks=[
        ('용기값|용기비|포장비|봉투값','포장','용기|포장비|봉투','포장 비용'),
        ('할인|깎아','수강료','할인|감면','할인 조건'),
        ('조식.*(?:무료|포함|공짜)','조식','무료|포함|유료','조식 요금'),
        ('잔금.*(?:카드|할부|나눠)','잔금','카드|할부|분납','잔금 결제 방법')]
    for pattern,topic,required,label in checks:
        if re.search(pattern,q) and (topic!='수강료' or sector=='학원'):
            if not re.search(required,options.get(topic,'')):
                return hold(label,category=RISK)
    if not DAY.search(q) and not re.search('주문|포장|배달|접수|예약|체크|입실|주차',q):
        for topic in ('영업 시작','영업 종료'):
            if topic in options and re.search(COMMON[topic],q):
                return known(topic,options[topic])
    if re.search('얼마|비용|가격|몇분|퍼센트|수수료|할인율|언제까지|몇시|무료|가능한시간|마감|위치|높이|몇명|몇대|대신|사진|취소해',q):
        return None
    if graph._CLOCK.search(q) or DAY.search(q):
        return None
    for aliases in (ALIASES.get(sector,{}),COMMON):
        for topic,pattern in aliases.items():
            if topic in options and re.search(pattern,q):
                if topic=='진료 과목' and re.search(pattern,q)[0] not in options[topic]:
                    return hold(topic)
                return known(topic,options[topic])
    if q=='주차' and '주차' in options:
        return known('주차',options['주차'])
    return None


def validate(shop, query, result):
    if result['review']:
        return result
    amount=AMOUNT.search(kb.key(query))
    if amount and amount[0] not in kb.key(result['answer']):
        return hold('금액 조건',category=RISK)
    q=kb.key(query)
    a=kb.key(result['answer'])
    topic=result['topic']
    # A policy or location is not proof of an amount or a secondary amenity.
    if ((re.search('연장|레이트체크아웃|늦게퇴실',q) and re.search('얼마|가격|비용|금액|요금|시간당',q))
            or ('추가요금' in q and re.search('얼마|몇원|시간당|금액',q))):
        if not re.search(r'\d+원|무료|요금없|비용없|불가|할수없',a):
            return hold('추가 요금',category=RISK)
        for qty in re.findall(r'(?:한|두|세|네|다섯|\d+)시간',q):
            if qty not in a:
                return hold('시간별 요금',category=RISK)
    for attribute in re.findall('비데|기저귀교환대|온수|안전벨트|성분|급속|보증금|촬영|녹화|와이파이속도|소비전력|자동문|영문|수수료|횟수제한|유효기간|우편|이메일|제조일|보관함|식권',q):
        if attribute not in a:
            return hold('세부 조건',category=RISK)
    if re.search('입실|퇴실|체크인|체크아웃|방.*들어가',q) and topic.startswith('영업'):
        return hold('입퇴실',category=RISK)
    if topic=='단체 예약' and re.search('최소|최대|이상|이하',q) and not re.search('최소|최대|이상|이하',a):
        return hold('단체 예약 기준',category=RISK)
    if topic in ('주차','포장','배달','조식','대표 메뉴','수강료','잔금') and re.search('얼마|비용|가격|얼마나내|얼마내|얼마죠|유료|무료',q):
        if not re.search('원|무료|유료|포함|불가|하지않|없습니다|어렵습니다',a):
            return hold(topic+' 요금',category=RISK)
    if topic in ('포장','배달','예약 방법') and re.search('마감|몇시|언제까지',q) and not re.search(r'\d시|\d:\d',result['answer']):
        return hold(topic+' 시간',category=RISK)
    return result


def speak(result):
    text=result['answer'].strip()
    if result['topic']=='대표 메뉴' and len(text)<30 and not re.search(r'[.!?요다]$',text):
        return '대표 메뉴는 '+text+'입니다.'
    if result['topic']=='위치' and text.endswith('층'):
        return text+'입니다.'
    return text
