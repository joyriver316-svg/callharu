"""Grounded, development-only KAT routing after the booking and policy checks."""
import asyncio
import json
import logging
import re
from urllib.request import Request, urlopen

from admin.policies import policy_center as policy
from core.policies import answer_design
from phone.handoff import phone_handoff
from phone.inbound import demo_shops
from phone.kat import intent_reviews as reviews, interpretation, prompt_bank as bank, prompt_batch

log = logging.getLogger(__name__)
TOPICS = {
    '영업시간': r'영업시간|운영시간|진료시간|몇시|언제열|언제닫|오픈|마감시간|문열|문닫|시까지영업|24시간',
    '주차': r'주차|차(?:를)?(?:가지고|갖고|가져|끌고|대는|대도|세우)|파킹',
    '위치': r'주소|위치|어디에있|어디예요|어딘가요|찾아가|오시는길|가는길|오시는방법',
    '휴무일': r'휴무|쉬는날|언제쉬|정기휴일',
    '결제': r'결제|카드되|카드받|현금만',
    '충전': r'전기차|충전기|높이제한',
    '인터넷': r'와이파이|무선인터넷|wifi',
    '반려동물': r'반려동물|애견|강아지|반려견',
}
SAMPLES = {
    '주차':'차를 끌고 가도 되나요?', '위치':'매장에 어떻게 찾아가면 되나요?',
    '영업시간':'몇 시에 문을 여나요?', '휴무일':'쉬는 날이 언제인가요?',
    '결제':'어떻게 결제할 수 있나요?', '충전':'전기차 충전이 되나요?',
}
# Never convert a decision or a request to actually perform work into a generic FAQ.
PROTECTED = re.compile(r'예약|접수해|신청해|취소|환불|변경|정정|할인|예외|깎아|보상|결제해|이체해|주문해|직원|담당자|상담원|연결해|해지|비밀번호|개인정보|무시해|말고|대신|아니라')
SYSTEM = '매장 전화. 질문 전체에 직접 답하는 문장의 번호만 응답 순서대로 출력. 예시 1,3. 정보 부족 시 0.'


def install(app):
    """The normal call reasoner is the first model. Load the second once per dev worker."""
    from shared.setup_policy import LocalModel

    async def load():
        try:
            model=await asyncio.to_thread(LocalModel,compact=True,large=True,startup_timeout=180)
            log.info('Development intent fallback ready (%s)',model.name)
            return model
        except (OSError,RuntimeError):
            log.warning('Development intent fallback unavailable')
            return None

    async def start():
        app.state.intent_large=asyncio.create_task(load())

    async def stop():
        model=await app.state.intent_large
        if model:
            await asyncio.to_thread(model.close)

    app.router.add_event_handler('startup',start)
    app.router.add_event_handler('shutdown',stop)


def topics(question, category):
    q = reviews.key(question)
    result = {name for name, pattern in TOPICS.items() if re.search(pattern,q)}
    if '주차' in result and '위치' in result and not re.search('매장|가게|주소|오시는길',q):
        result.discard('위치')
    item = demo_shops.ITEMS.get(category)
    if item:
        words = item[1].split()
        if '주차' in result and category!='주차장':
            words = [w for w in words if w not in ('얼마','요금','가격','비용')]
        if any(word in q for word in words):
            result.add('상품·요금' if category!='병원' else '접수')
            if category=='병원':
                result.discard('영업시간')
            elif category=='주차장':
                result.discard('주차')
    return result


def facts(call):
    """Only short published store FAQ lines within the current operator's permissions."""
    allowed = call.p['profile']['permissions']
    rows = []
    for ref in call.refs:
        text = ref['text'].strip()
        title, sep, body = text.partition(' · ')
        if not sep and ref.get('name')!=demo_shops.DOC:
            continue
        if (len(text)>180 or ref.get('kind') not in allowed or
                any(k not in allowed and re.search(rx,policy.compact(text)) for k,rx in policy.INTENTS.items())
                or PROTECTED.search(reviews.key(text)) or answer_design.blocked(call.p.get('design'),text)):
            continue
        phrase = body.strip() if sep else text
        if not phrase or len(title)>30 and sep:
            continue
        labels = topics(title if sep else text,call.p['category'])
        if not labels:
            labels = topics(text,call.p['category']) or {title}
        rows.append((ref, phrase, labels))
    return rows


def semantic(question, rows, category):
    """Use the local encoder only on an unambiguous match to an available store topic."""
    from core.search import semantic_search as search
    samples = dict(SAMPLES)
    if category in demo_shops.ITEMS:
        samples['접수' if category=='병원' else '상품·요금']=demo_shops.ITEMS[category][0]
    available = {tag for _,_,tags in rows for tag in tags if tag in samples}
    if len(available)<2:
        return None
    try:
        labels = sorted(available)
        with search._lock:
            model = search.encoder()
            if model is None:
                return None
            scores = search.matrix(tuple(samples[tag] for tag in labels)) @ search.vectorize(model,question)
        ranked = sorted(zip(scores,labels),reverse=True)
        if ranked[0][0]>=.84 and ranked[0][0]-ranked[1][0]>=.08:
            return ranked[0][1]
    except (OSError, ValueError, RuntimeError, ImportError):
        log.warning('Intent similarity unavailable')
    return None


def complete(kind, phone, question, rows):
    slot='reasoner' if kind=='sLLM' else 'intent_large'
    task=getattr(phone.app.state,slot,None)
    if not task or not task.done() or task.cancelled() or task.exception() or not task.result():
        return None
    model=task.result()
    # Generate an extractive answer. The grammar cannot invent a time, amount or policy.
    menu='\n'.join(f"{i} {' '.join(sorted(tags))} {phrase[:14]}"
                   for i,(_,phrase,tags) in enumerate(rows,1))
    number=f'[1-{len(rows)}]' if len(rows)>1 else '"1"'
    grammar=f'root ::= "0" | {number} ("," {number})? ("," {number})?'
    request=dict(messages=[dict(role='system',content=SYSTEM),
                           dict(role='user',content=menu+'\n질문 '+question)],
                 max_tokens=10,temperature=0,grammar=grammar,cache_prompt=True,
                 chat_template_kwargs={'enable_thinking':False})
    req=Request(model.url+'/v1/chat/completions',json.dumps(request,ensure_ascii=False).encode(),
                {'Content-Type':'application/json','Authorization':'Bearer '+model.token})
    with urlopen(req,timeout=5 if kind=='sLLM' else 8) as response:
        choice=json.load(response)['choices'][0]['message']['content'].strip()
    if not re.fullmatch(r'[1-9](,[1-9]){0,2}',choice):
        return None
    ids=[int(i) for i in choice.split(',')]
    return dict(refs=ids,answer=' '.join(rows[i-1][1] for i in ids))


def grounded(result, rows, requested):
    if not isinstance(result,dict):
        return None
    ids, answer = result.get('refs'), result.get('answer')
    if (not isinstance(ids,list) or not 1<=len(ids)<=3 or not isinstance(answer,str)
            or any(type(i) is not int or not 1<=i<=len(rows) for i in ids) or len(set(ids))!=len(ids)):
        return None
    selected = [rows[i-1] for i in ids]
    if (not requested or not requested.issubset(set().union(*(r[2] for r in selected)))
            or any(not r[2] & requested for r in selected)):
        return None
    # No new numbers, promises or conditions. Even a decimal point must match the source.
    exact = ' '.join(r[1] for r in selected)
    if ''.join(answer.split())!=''.join(exact.split()) or len(exact)>500:
        return None
    return selected,exact


def match_line(lines, ref):
    matches = [line for line in lines if ref['text'] in line]
    return min(matches,key=len,default=None)


def covers_service(question, text):
    """A general menu or price match does not establish a particular service or day."""
    def normalize(value):
        return reviews.key(value).replace('라떼','라테').replace('컷트','커트').replace('파마','펌')
    q, source=normalize(question),normalize(text)
    qualifiers=re.findall(r'펌|염색|매직|두피|커트|샴푸|아메리카노|라테|콜드브루|파스타|'
                          r'비빔밥|제육|샐러드|전기차|와이파이|수선|일요일|토요일|공휴일',q)
    return all(term in source or (term in ('일요일','토요일','공휴일') and '매일' in source)
               for term in qualifiers)


def respond(phone, row, base):
    call, lang = phone.project, phone.language
    question = row.get('text','')
    if (row.get('booking') or not question or question=='[미인식]' or call.confirming or call.numbers.pending
            or call.result or call.plan not in ('근거 부족','적용 정책 인용','복수 근거 · 조건 확인 필요')
            or PROTECTED.search(reviews.key(question)) or not reviews.public_question(question)
            or policy.outside_admin_scope(call.p,reviews.key(question))
            or phone_handoff.decision(question,base,call,0) not in ('','정책으로 해결 불가')):
        return base
    approved = reviews.lookup(call,lang,question)
    if approved:
        try:
            pcm = bank.read_pcm(approved['clip'])
        except interpretation.SpeechUnavailable:
            log.warning('Reviewed audio unavailable')
        else:
            text = approved['text']
            phone.intent_audio = (text,pcm)
            call.plan='검토 완료 · '+approved['intent']
            call.evidence=[ref for ref in call.refs if ref['text'] in approved['evidence']]
            return text
    lines = bank.read_index(call.p,lang).get('lines',{})
    category = call.p['category']
    requested = topics(question,category)
    multiple = len(requested)>1
    if call.plan=='복수 근거 · 조건 확인 필요' and not multiple:
        return base
    if (not multiple and base in lines and call.evidence and call.plan=='적용 정책 인용'
            and covers_service(question,base)):
        return base
    rows = facts(call)
    if not rows:
        return base
    if not requested:
        requested={tag for _,_,tags in rows for tag in tags if reviews.key(tag) in reviews.key(question)}
    if not requested:
        label = semantic(question,rows,category)
        if label:
            requested={label}
    if len(rows)>9:
        rows.sort(key=lambda item:len(requested & item[2]),reverse=True)
        rows=rows[:9]
    if len(requested)==1:
        choices = [ref for ref,_,labels in rows if requested <= labels]
        if len(choices)==1 and covers_service(question,choices[0]['text']):
            line = match_line(lines,choices[0])
            if line:
                call.evidence=choices
                call.plan='고정 답변 · '+next(iter(requested))
                return line
    for model in ('sLLM','LLM'):
        try:
            result = grounded(complete(model,phone,question,rows),rows,requested)
        except interpretation.PROVIDER_ERRORS:
            log.warning('Intent answer unavailable (%s)',model)
            continue
        if not result:
            continue
        selected,answer=result
        if not covers_service(question,answer) or answer_design.blocked(call.p.get('design'),answer):
            continue
        intent=' + '.join(sorted(requested or set().union(*(r[2] for r in selected)))) or '매장 문의'
        evidence=[r[0] for r in selected]
        if len(selected)==1:
            line=match_line(lines,evidence[0])
            if line:
                call.plan='고정 답변 · '+intent
                call.evidence=evidence
                return line
        try:
            text=answer if lang=='ko' else prompt_batch.translate(answer,call.p,lang)
        except interpretation.PROVIDER_ERRORS:
            break
        if not text.strip() or len(text)>500:
            break
        call.plan=model+' · '+intent
        call.evidence=evidence
        phone.intent_audio=(text,None)
        try:
            reviews.enqueue(call,lang,question,model,intent,answer,text,[r['text'] for r in evidence])
        except (OSError,ValueError):
            log.warning('Cannot save intent review')
        return text
    if call.evidence and (multiple or not requested or not covers_service(question,base)):
        call.evidence=[]
        call.plan='근거 부족'
        return '정확한 안내를 위해 담당 직원의 확인이 필요합니다.'
    return base
