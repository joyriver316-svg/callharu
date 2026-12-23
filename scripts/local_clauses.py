"""Local document clauses, corrections and evidence-bounded transcript repair."""
import re
if __package__:
    from . import local_knowledge as kb
    from .local_intents import PRICE
else:
    import local_knowledge as kb
    from local_intents import PRICE

# A comma alone must not separate a decimal amount, a pause, or a correction.
BOUNDARY=re.compile(r'[?？!;。\n]+|(?<!\d)[.](?=\s|$)|\s*(?:그\s*리\s*고요?|그\s*다\s*음(?:\s*에)?|(?<=[요죠까다네데])\s*또(?!한|는)|(?<=[요죠까])\s*그\s*담에|(?<=[요죠까])\s*그리구|또한|아울러|추가로|마지막으로|한\s*가지\s*더(?:요)?|(?:^|(?<=[?？!,]))\s*하나\s*더(?:요)?|또\s*하나)\s*[,，]?\s*')
FILL=re.compile(r'^(?:(?:아참|아|참|저기요|저기|어+|또|음+|그럼|혹시|실례지만|죄송한데|있잖아요)[ ,，]+)+')
RETRACT=re.compile(r'(?:은|는|이|가)?\s*(?:말고(?:요)?|아니라|아니고|빼고|제외하고|묻는\s*게\s*아니고|(?:은|는)\s*됐고|[,，]\s*아니(?:요)?|아니\s*잠깐|정정(?:할게요|합니다)|다시\s*말하면)\s*[,，]?\s*')
NEGATIVE=re.compile('안궁금|필요없|빼주세요|빼줘|말하지마|알려주지마|묻지않|아닙니다|아닌데요|아니에요|아니예요|아니고요|(?:은|는)됐어요|(?:은|는)됐습니다')
LIST=re.compile(r'(?:이랑|랑|하고|와|과|및|,|，|그리고)\s*')
PRICE_EXTRA=re.compile('할인|총액|합계|합치|모두합|전부합|차이|더싸|비싼|싼거|저렴|[0-9]+인|곱하기|묶음')
CLAUSE_JOIN=re.compile(r'[,，]\s*|(?:이랑|랑|하고|이며|와|과|및)\s+|(?<=고)\s+|(?<=며)\s+|(?<=요)\s+|(?<=죠)\s+')
REPAIR_RISK=re.compile('취소|예약|환불|거부|어제|내일|오늘|요일|불가|않|아니|말고|못|없|[0-9]|할인|몇|비용|요금|얼마|가격|시간|신청|불만|나이|인원|아이디|비번|비밀번호')

def clean(text):
    return FILL.sub('',text.strip(' ,，.?？!')).strip(' ,，')

def correction(lib,text):
    matches=list(RETRACT.finditer(text))
    if not matches:
        return text
    cut=matches[-1]
    new=clean(text[cut.end():])
    if not new:
        return ''
    # An explicit retraction is binding even if the replacement is unknown.
    if not re.search(r'안내|신청|주문|취소|환불|변경',new) and any(name in kb.key(text[:cut.start()]) for name in lib.products):
        if kb.key(new) in lib.products and PRICE.search(text):
            return new+' 가격'
        return new
    if lib.find(new) or lib.labels(kb.key(new)):
        return new
    if kb.key(new) in lib.products and PRICE.search(text[:cut.start()]):
        return new+' 가격'
    return text

def price_list(lib,text):
    if not PRICE.search(kb.key(text)) or PRICE_EXTRA.search(kb.key(text)):
        return None
    names=LIST.split(text)
    if len(names)<2:
        return None
    result=[]
    for item in names:
        k=kb.key(clean(item))
        pair=lib.products.get(k) or lib.find(clean(item))
        if not pair or not pair[1].get('product'):
            return None
        result.append(pair[1]['question'])
    return result

def divide(lib,text):
    # Split only if the left clause has evidence and the right starts a new subject.
    for mark in CLAUSE_JOIN.finditer(text):
        left,right=clean(text[:mark.start()]),clean(text[mark.end():])
        if not right or not left or left.endswith(('안','못','아니','말')):
            continue
        if not (lib.find(left) or NEGATIVE.search(kb.key(left))):
            continue
        if lib.find(right) or lib.labels(kb.key(right)) or any(k in kb.key(right) for k in lib.products):
            return [left,*divide(lib,right)]
    return [text]

def parts(lib,text):
    if not lib.answers or len(text)>160:
        return None
    whole=clean(text)
    direct=None if RETRACT.search(whole) else price_list(lib,whole)
    if direct:
        return direct
    fragments=[]
    changed=False
    for raw in BOUNDARY.split(text):
        raw=clean(raw)
        if not raw:
            continue
        if re.match(r'^아니(?:요)?[ ,，]|^정정(?:할게요|합니다)',raw) and fragments:
            raw=re.sub(r'^아니(?:요)?[ ,，]+|^정정(?:할게요|합니다)[ ,，]*','',raw)
            fragments.pop()
            changed=True
        revised=correction(lib,raw)
        changed |= revised!=raw
        if not revised:
            continue
        # Keep comma pauses within a single topical clause.
        lookup=lib.find(revised) if ',' in revised or '，' in revised else None
        pieces=[revised] if lookup and not RETRACT.search(revised) and len(lib.labels(kb.key(revised)))==1 and not any(name in kb.key(revised) for name in lib.products) else None
        for piece in pieces or price_list(lib,revised) or divide(lib,revised):
            if NEGATIVE.search(kb.key(piece)):
                changed=True
                continue
            fragments.append(piece)
    if not fragments and changed:
        return []
    if changed or (len(fragments)>1 and (any(lib.find(f) for f in fragments) or
            (len(BOUNDARY.split(text.strip('?.! ')))>1 and any(lib.labels(kb.key(f)) for f in fragments)))):
        return list(dict.fromkeys(fragments))
    return None

def transcript(shop,text,uncertain):
    """Only align long, unambiguous transcripts differing in one Hangul character."""
    if uncertain or not shop.library.answers or shop.library.find(text):
        return text
    raw=kb.key(text)
    if not 9<=len(raw)<=55 or REPAIR_RISK.search(raw) or not re.fullmatch('[가-힣]+',raw):
        return text
    if re.search('[?？!].+|그리고|하고요',text):
        return text
    matches={}
    for key,row in shop.matches.items():
        if not row.get('material') or row.get('product'):
            continue
        q=kb.key(row['question'])
        if len(q)!=len(raw) or REPAIR_RISK.search(q) or q[:1]!=raw[:1] or q[-3:]!=raw[-3:]:
            continue
        diff=[(a,b) for a,b in zip(q,raw) if a!=b]
        if len(diff)==1:
            a,b=map(ord,diff[0])
            if (a-44032)//28==(b-44032)//28 or abs(a-b)==588:
                matches[row['answer']]=row['question']
    return next(iter(matches.values())) if len(matches)==1 else text
