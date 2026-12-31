"""Short-lived context for one local preview. Called under local_shop.lock."""
from collections import OrderedDict
import re
import secrets
from time import monotonic

if __package__:
    from . import local_relevance as relevance, local_evidence as evidence, local_attributes as attributes, local_clauses, local_understanding as phone, local_graph, local_knowledge as kb
    from .local_learning import question_key
else:
    import local_relevance as relevance, local_evidence as evidence, local_attributes as attributes, local_clauses, local_understanding as phone, local_graph, local_knowledge as kb
    from local_learning import question_key

_turns = OrderedDict()
_HOURS = {'영업 시작','영업 종료','영업시간','영업 일정','휴무일'}
_DAY = r'(?:[월화수목금토일]요일|주말|평일|공휴일|오늘|내일|모레)'
_PERIOD = re.compile(r'(?:(?:그럼|그러면|그리고|혹시|근데|그런데|아참|그건|거긴|그거|그것|그쪽|그때|그곳|그건요|그거는)\s*)+')
# Split connectors only before another request. Keep times, addresses and amounts intact.
_NEXT = (r'가게|매장|영업|운영|문\s*닫|문\s*열|오픈|마감|몇\s*시|언제|주차|파킹|차를|차량|예약|위치|주소|'
         r'휴무|쉬는|브레이크|점심|포장|배달|메뉴|가격|요금|비용|반려|강아지|단체|라스트|마지막\s*주문|'
         r'와이파이|화장실|아기|유아|할인|조식|체크|셔틀|수강료|진료|접수|배송|환불|취소|어디|어떻게')
_BOUNDARY = re.compile(
    r'[?？!;\n]+|(?<!\d)[.,，]+|\s*(?:그리고|또한|아울러|그다음)\s*|'
    r'(?<=고)\s+(?:혹시\s*)?(?='+_NEXT+r')|'
    r'(?<=며)\s+(?='+_NEXT+r')|'
    r'(?:이랑|랑|하고|이?며|(?<![\s내외안치])과|(?<!\s)와|및|도요)\s*(?='+_NEXT+r')|'
    r'(?<=요)\s+(?='+_NEXT+r')')
_FOLLOW = re.compile(r'(?:가격|요금|돈|비용|금액|무료|얼마|유료|몇분|몇시간|몇명|두시간|한시간|'
                     r'\d+시간|추가|초과|언제|위치|어디|몇층|방법|어떻게|시간|가능|그이후|몇시|끝|'
                     r'시작|마감|취소|변경|할인|따로|더|몇대|주말|평일|공휴일|[월화수목금토일]요일|오늘|내일|모레)')


def split(text):
    parts = []
    for fragment in _BOUNDARY.split(text):
        s = fragment.strip(' ,.?？!')
        if not s or (s!=text and re.fullmatch(r'(?:아|어|음|저기|참|혹시|그리고요|한가지더요|하나더요|또하나|하나만더|하나더|추가로|또요|아참)',kb.key(s))):
            continue
        # Speech recognition often omits both punctuation and spaces.
        s = re.sub(r'(열고|닫고|가능하고|가능한지|되나요|돼요|있나요|예요|인가요|하나요|이고|있고)(?='+_NEXT+r')',r'\1|',s)
        s = re.sub(r'(영업시간|휴무일|주차|포장|배달|브레이크타임)(?:도|은|는)?\s+(?=주차|포장|배달|예약|휴무일|영업시간)',r'\1|',s)
        parts.extend(x.strip() for x in s.split('|') if kb.key(x))
    if len(parts) < 2:
        return [text]
    # "몇 시부터 몇 시까지" denotes one interval.
    return list(dict.fromkeys(parts))


def _clarify(message):
    return dict(topic='질문 확인', answer=message, review=False, source='추가 질문')


def _period(q):
    return re.fullmatch(_DAY+r'(?:은|는|엔|에도|도|에)?(?:요|어때요|어떻게되나요|가능해요|가능한가요|되나요)?', q)


def _expand(text, history, sector):
    stem = _PERIOD.sub('', text.strip(), count=1)
    q = kb.key(stem)
    last = history[-1] if history else ''
    if re.fullmatch('(?:다시|한번더|다시한번)(?:말해줘|말해주세요|알려줘|알려주세요|요)?',q):
        return last or None
    if re.search(r'열어|닫|문여|여세요|여나요|오픈|개점|폐점|영업|매장|가게',q):
        return text
    if _period(q):
        if last in _HOURS:
            return stem + ' 영업시간'
        return (last+' '+stem) if last and last!='직접 작성' else None
    if last=='주차' and re.search(r'그이후|그다음|그뒤|넘으면|더있|초과|추가|이후|지나면',q) and not re.search('포장|배달|예약|메뉴',q):
        return '주차 추가 요금은 얼마인가요?'
    if re.search('(?:몇시|언제)까지',q) and last=='주차' and '주차' not in q:
        return '영업 종료 시간' if any(t in _HOURS for t in history) else None
    if last in _HOURS and re.match('그날|그때',q):
        return stem+' 영업시간'
    if not _FOLLOW.match(q):
        return text
    intent = kb.intent(q,sector)
    if intent and intent not in ('가격','위치','영업 시작','영업 종료','할인'):
        return text
    if re.search('예약|주차|포장|배달|영업|문닫|문을닫|오픈|주소|가게|매장|택배|조식|셔틀|접수|마감시간',q):
        return text
    if re.search('무료|초과|몇시간|몇분|두시간|한시간|추가요금',q) and '주차' in history and last in _HOURS:
        last = '주차'
    if last in _HOURS:
        if re.match('시작',q):
            return '영업 시작 시간'
        if re.match('끝|마감',q):
            return '영업 종료 시간'
        if re.fullmatch('(?:시간|언제|몇시)(?:은|는|에|요|예요|인가요)*',q):
            return last
        return text
    if last and last not in ('첫인사','마지막 인사','담당자 확인'):
        return last+' '+stem
    if re.fullmatch(r'(?:가격|요금|비용|얼마|시간|위치|몇시간|몇분|무료|어디|언제|방법)(?:은|는|가|이|요|죠|예요|인가요|에요|나요|죠|얼마예요|어떻게되나요)*',q):
        return None
    return text


def _day_reply(shop, text, topic):
    q = kb.key(text)
    day = re.search(_DAY,q)
    if not day or topic not in _HOURS|{'일정'}:
        return None
    closed = shop.options.get('휴무일','')
    weekly = re.fullmatch(r'매주 [월화수목금토일]요일(?:, [월화수목금토일]요일)*은 휴무입니다[.]?',closed)
    if weekly and day[0] in closed:
        return dict(topic='휴무일',answer=closed,source='홈 · 휴무일',review=False)
    if day[0].endswith('요일') and weekly and shop.options.get('영업시간'):
        hours = shop.options['영업시간']
        if not re.search(r'요일|평일|주말|공휴일|격주|휴일|변경',hours):
            specific = kb.intent(q.replace(day[0],''),shop.data['values']['sector'])
            if specific in ('영업 시작','영업 종료') and specific in shop.options:
                return dict(topic=specific,answer=day[0]+'에는 정규 일정에 따라 '+shop.options[specific],
                            source='홈 · 영업시간 · 휴무일',review=False)
            regular = shop.responses('영업시간')
            if not regular['review']:
                return dict(topic='영업 일정',answer='정규 영업시간은 '+regular['answer'].replace('까지 영업합니다.', '까지입니다.')+' '+closed,source='홈 · 영업시간 · 휴무일',review=False)
    return None


def ask(shop, question, scope, token='', *, router=None, wait=None, linked_reply=None):
    now = monotonic()
    scope = (scope,shop.generation)
    previous = _turns.get(token) if isinstance(token,str) and len(token)<=64 else None
    valid = previous and previous[0]==scope and previous[1]>now
    history = list(previous[2]) if valid else []
    day = previous[3] if valid else ''
    slots = dict(previous[4]) if valid else {}
    sector = shop.data['values']['sector']
    if phone.ORDER.search(kb.key(question)) and not re.search('(?:가|이)\\s*아니라',question):
        return shop.record(question,phone.hold('접수 요청','요청이 접수되지 않았습니다. 직원에게 직접 요청해 주세요.',phone.RISK))
    if kb.restricted(sector,question):
        return shop.ask(question)
    previous_products=slots.get('상품목록',[])
    original=question
    if valid and question_key(question) not in shop.matches:
        question=shop.library.follow(question,slots)
        if not question:
            return dict(_clarify('어느 항목의 가격을 말씀하시나요?'),context=token)
    products=[]
    parts = [question] if question_key(question) in shop.matches else local_clauses.parts(shop.library,question)
    if parts is None:
        parts=shop.library.split(question) or phone.clauses(question,split,sector)
    if not parts:
        return dict(_clarify('어떤 항목을 안내해 드릴까요?'),context=token if valid else '')
    if len(parts)>5:
        return dict(_clarify('한 번에 다섯 가지까지 나눠서 질문해 주세요.'), context=token if valid else '')
    if linked_reply and len(parts)==1 and question_key(question) not in shop.matches:
        linked = linked_reply(question)
        if linked:
            return dict(linked,context='')
    if router and sector=='숙박업' and len(parts)==1 and question_key(question) not in shop.matches:
        parts=re.split(r'(?:이랑|하고|과|와|및)\s*(?=아침\s*식사)',parts[0])
    results = []
    for part in parts:
        exact = question_key(part) in shop.matches
        inherited = part if exact else phone.inherit(part,slots,day)
        if not exact and re.search(r'^\d+\s*시간\s*무료',part) and '주차' in question and '주차' not in part:
            inherited = '주차 '+part
        # A self-contained material question must not inherit a preceding item or date.
        standalone = shop.library.find(part) if not exact and history else None
        if not standalone and len(parts)>1 and not re.search('같은|그때|그날|그인원|그금액|그가격',kb.key(part)):
            standalone=shop.library.labels(kb.key(part))
        query = part if exact or standalone else (_expand(inherited, history, sector) if inherited else '')
        if query and not exact and history and history[-1] not in _HOURS and re.search('같은인원|그인원|같은금액|그금액|그가격',kb.key(part)):
            query = history[-1]+' '+inherited
        if query and not exact and history and history[-1]=='주차' and '초과' in part:
            query = '주차 '+part
        if not query or len(query)>160:
            results.append(_clarify('어떤 항목을 말씀하시는지 조금 더 알려주시겠어요?'))
            continue
        if query!=part and question_key(query) in shop.matches:
            exact=True
        phone.remember(slots,query)
        intent = kb.intent(kb.key(query),sector)
        if phone.DAY.search(query) and phone.TIME.search(query) and re.search('문열|문여|문을|방문|가도|장사|영업|운영',kb.key(query)):
            intent='일정'
        if (not exact and getattr(shop,'graph',None) and day and history and history[-1] in _HOURS and inherited==part
                and re.fullmatch(r'(?:그날|그럼|그러면|그때)?(?:오전|오후|저녁|아침)?\d{1,2}시(?:\d{1,2}분|반)?(?:에는|에도|는|은|에|도)?요?',kb.key(part))):
            query = day+' '+part+' 영업하나요'
            intent = '일정'
        if (not exact and getattr(shop,'graph',None) and
                re.search(r'\d{1,2}(?:시(?!간)|:\d\d)',query) and
                re.search('영업|방문|가도|장사|운영|그날|그때|브레이크',query) and '주차' not in query):
            intent = '일정'
        if not exact and (intent in _HOURS or intent=='일정'):
            named = re.search(_DAY,kb.key(query))
            if named:
                day = named[0]
            elif day and (len(parts)>1 or re.search('그날|그때|그럼|그러면|그날도',kb.key(part))):
                query = day+' '+query
                intent = '일정'
            else:
                day = ''
        else:
            day = ''
        result = None
        if not exact and not kb.restricted(sector,query):
            row = attributes.lookup(shop,part) or shop.library.verified(shop.library.find(query))
            if row:
                result=dict(topic='직접 작성',source='상담 자료 · '+row['material'],answer=row['answer'],review=False)
        if not result and not exact:
            result=phone.interpret(shop,query,part,history,day,slots)
        if not result and not exact and getattr(shop,'graph',None):
            result = local_graph.evaluate(shop,query,part,history,day)
        if result:
            intent = result['topic']
        if not result and intent=='주차' and not exact:
            duration = re.search(r'(\d+|한|두|세|네|다섯)(시간|분)',kb.key(query))
            free = re.fullmatch(r'(\d+)시간 무료 주차가 가능합니다[.]?',shop.options.get('주차',''))
            if duration and free:
                n,unit = duration.groups()
                amount = int(n) if n.isdigit() else ('한','두','세','네','다섯').index(n)+1
                if amount*(60 if unit=='시간' else 1)>int(free[1])*60:
                    query = '주차 추가 요금은 얼마인가요?'
        if not result and not exact:
            result = _day_reply(shop,query,intent)
        if not result:
            result = local_graph.corroborate(shop, dict(shop.responses(query)))
        if not exact and result['review'] and '원산지' in query:
            result=phone.hold('원산지')
        if result['review'] and query=='주차 추가 요금은 얼마인가요?':
            note = shop.options.get('주차','')
            result = dict(result,answer=(note+' ' if note else '')+'추가 요금은 담당자 확인이 필요합니다.',topic='주차 추가 요금')
        if not exact:
            result = phone.validate(shop,query,result)
        if not exact and result['review'] and len(parts)>1 and result.get('category')!=phone.RISK and not kb.restricted(sector,part):
            # Recheck the missing item independently, without inherited slots.
            row=shop.library.recover(part)
            if row and not re.search('같은|그날|그때|그인원|그가격|그금액',kb.key(part)):
                retry=phone.validate(shop,part,dict(topic='직접 작성',source='상담 자료 · '+row['material'],answer=row['answer'],review=False))
                if not retry['review']:
                    result=retry
                    query=part
        if router and not exact and not result['review']:
            result = router.validate(query,result)
        if not exact and not result['review']:
            mismatch=evidence.conflict(part,result)
            if (mismatch or not attributes.supported(part,result['answer'])
                    or relevance.mismatch(shop,part,result['answer'],source=result['source'])):
                result=phone.hold('세부 정보',mismatch,category='오안내 주의')
        if router and not exact and result['review'] and not kb.restricted(sector,query):
            resolved = router.route(shop,query,result,wait)
            if resolved:
                result = router.validate(query,phone.validate(shop,query,resolved))
                if not result['review'] and (not attributes.supported(part,result['answer']) or
                        relevance.mismatch(shop,part,result['answer'],source=result['source']) or
                        not evidence.grounded(shop,part,result)):
                    result=phone.hold('세부 정보',evidence.conflict(part,result),category='오안내 주의')
                if not result['review']:
                    shop.propose(query,result)
        if result['review']:
            if 'category' not in result:
                result['category']='정보 부족' if intent and intent not in shop.options else '미답변'
            if len(parts)>1:
                result['partial']=True
            result = shop.record(query,result)
        else:
            result = dict(result, answer=phone.speak(result) if not exact else result['answer'])
        topic = result['topic']
        if topic in ('첫인사','마지막 인사'):
            history.clear()
            slots.clear()
            day = ''
        elif not result['review']:
            # Retain a learned question's subject rather than the generic "direct" label.
            history.append(query if topic=='직접 작성' else topic)
            product=shop.matches.get(question_key(query))
            if not product and shop.library.products:
                pair=shop.library.find(query)
                product=pair[1] if pair else None
            if product and product.get('product') and product['answer']==result['answer']:
                products.append(kb.key(product['product']))
        elif intent:
            history.append('영업시간' if intent=='일정' else intent)
        else:
            history.clear()
        if topic not in _HOURS and intent not in _HOURS|{'일정'}:
            slots.pop('시각',None)
        if topic not in ('단체 예약','예약 방법','주차','가격','대표 메뉴','서비스 가격','시술 가격','수강료','포장','포장 비용','요금'):
            slots.pop('금액',None)
            slots.pop('인원',None)
        results.append(result)
    if len(products)==len(results):
        # Keep the enumeration across successive ordinal follow-ups.
        slots['상품목록']=previous_products if question!=original and set(products)<=set(previous_products) else products
    else:
        slots.pop('상품목록',None)
    next_token = ''
    if history:
        while _turns and (len(_turns)>=1024 or next(iter(_turns.values()))[1]<=now):
            _turns.popitem(last=False)
        next_token = secrets.token_urlsafe(24)
        _turns[next_token] = (scope,now+600,history[-6:],day,slots)
    if len(results)==1:
        return dict(results[0],context=next_token)
    known = list(dict.fromkeys(r['answer'].rstrip() for r in results if not r['review']))
    known = [x if x.endswith(('.','!','?')) else x+'.' for x in known]
    missing = [r for r in results if r['review']]
    sources = list(dict.fromkeys(r['topic'] for r in results if not r['review']))
    if missing:
        names = [r['topic'] for r in missing if r['topic']!='담당자 확인']
        if len(missing)==1 and missing[0].get('category')==phone.RISK:
            known.append(missing[0]['answer'])
        elif len(names)==len(missing):
            known.append(' · '.join(dict.fromkeys(names))+' 관련 내용은 담당자 확인이 필요합니다.')
        else:
            known.append('나머지 질문은 담당자 확인이 필요합니다.' if known else '문의하신 내용은 담당자 확인이 필요합니다.')
    pending = [r['pending'] for r in missing if r.get('pending')]
    return dict(topic='복합 질문',answer=' '.join(known),
                unresolved=[q for q,r in zip(parts,results) if r['review']],
                source=' · '.join(sources) or '담당자 확인',
                review=bool(missing),pending=pending[0] if pending else None,context=next_token)

