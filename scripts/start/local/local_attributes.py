"""Validate requested attributes against the actual answer, including fallback results."""
import re

# Explicit attributes only. A generic topic or a nearby facility is insufficient.
CHECKS = [
    (r'색상(?!사진)|무슨색|어떤색|색깔|컬러가', r'색|컬러|화이트|블랙|베이지|브라운'),
    (r'콘센트|전원소켓', r'콘센트|전원소켓'),
    (r'욕조|배스타브', r'욕조|배스타브'),
    (r'재질|소재가', r'재질|소재|원목|나무|금속|플라스틱|면소재|가죽'),
    (r'몇개|몇대|수량', r'(?:\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)(?:개|대)|수량|여러개'),
    (r'소비전력|몇와트', r'전력|와트|\d+w'),
    (r'몇층', r'(?:\d+|[일이삼사오육칠팔구십]+)층'),
]
CHECKS = [(re.compile(q),re.compile(a)) for q,a in CHECKS]

def supported(question,answer):
    q,a=[re.sub(r'\s+','',x.lower()) for x in (question,answer)]
    return all(not ask.search(q) or evidence.search(a) for ask,evidence in CHECKS)

def fragment_prompt(text):
    # An incomplete qualifier between the subject and predicate can change the fact.
    q=re.sub(r'\s+','',text)
    if re.search(r'(?:의자|테이블|객실|좌석|가방|침대)(?:의|는|은)?(?:책|샥|섹|색이?)(?:뭐|뭔|어떤)',q):
        return '어떤 특징이 궁금하신지 다시 말씀해 주세요.'
    if re.search(r'(?:에|에는|에도|의)(?:콘|콘센|욕교|욕쪼)(?:가|이|도|있|없)',q):
        return '찾으시는 시설의 이름을 다시 말씀해 주세요.'
    return ''

# Only resolve a paraphrase when subject and attribute both agree with a
# published question. Preserve qualifiers by requiring the whole subject.
def subject(text):
    q=re.sub(r'\s+|[?？!.]','',text)
    q=re.sub(r'^(?:혹시|저기요)','',q)
    q=re.sub(r'유아용의자|아기의자|아기용의자','유아의자',q)
    match=re.fullmatch(r'([가-힣]{2,25}?)(?:에는|에|의|은|는|가|이)?'
                       r'(색상|색깔|무슨색|어떤색|수량|몇개|몇대|콘센트|욕조|재질|위치|어디)'
                       r'(?:이|가|은|는|에|나|인지|을|를)?'
                       r'(?:있나요|있어요|있습니까|인가요|이에요|예요|뭔가요|뭐예요|알려주세요|궁금해요|되나요|죠|요)?',q)
    if not match:
        return None
    name,attribute=match.groups()
    kind={'색깔':'색상','무슨색':'색상','어떤색':'색상','몇개':'수량','몇대':'수량','어디':'위치'}
    return name,kind.get(attribute,attribute)

def lookup(shop,text):
    key=subject(text)
    if not key:
        return None
    matches={}
    for ident,row in shop.matches.items():
        if not row.get('material') or row.get('product') or subject(row['question'])!=key:
            continue
        if shop.library.verified((ident,row)):
            matches[row['answer']]=row
    if len(matches)==1:
        return next(iter(matches.values()))
