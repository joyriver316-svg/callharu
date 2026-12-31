"""Source-bound policy retrieval. Cache only immutable text analysis, never customer answers."""
import re
from functools import lru_cache
from admin.policies.policy_ontology import key

META = re.compile(r'^(?:s\d{2}(?!\d)|demo(?:가상|용|$)|callharu(?:salon\d*|$)|[a-z]+policy\d+|시술항목기본가격|매장정보영업시간시술|예약할인고객편의|추가요금및가격안내$)|표준상담정책$')
DAY = re.compile('[월화수목금토일]요일')
TIME = re.compile(r'\d{1,2}(?::\d\d|시(?!간))')
MONEY = re.compile(r'(?:\d[\d,.]*|[일이삼사오육칠팔구십백천만]+)\s*[만천백]?\s*원')
DURATION = re.compile(r'\d+\s*(?:분|시간)')
SERVICE = re.compile('(?:남성|여성|어린이|앞머리)?커트|(?:남성|여성)?일반펌|다운펌|열펌|뿌리염색|전체염색|탈색|헤어클리닉|샴푸드라이')
# Priority matters: specific exceptions must win over their parent topic.
RULES = [(name,re.compile(pattern)) for name,pattern in [
 ('공휴일','공휴일|빨간날|국경일'), ('임시휴무','임시휴무|휴가|특별휴무'),
 ('예약금 환불','예약금.*(?:환|돌려)|취소수수료|위약금'),
 ('접수 마감','마지막(?:접수|예약)|접수마감|마감몇분전|전까지접수|라스트오더'),
 ('지각','시간.*못맞추|지각|늦으|늦어|늦을|늦게도착'),
 ('예약 변경','예약.*(?:취소|변경|바꾸|미루|미뤄|옮기|옮길)|변경취소|취소기한'),
 ('당일 방문','예약없이|예약안하|당일방문|워크인|그냥가도|바로방문'),
 ('지정 예약','지정예약|디자이너지정'),
 ('예약 방법','방법으로예약|예약방법|예약어떻게|어디서예약|(?:전화|네이버|방문).*예약'),
 ('반려동물','반려|강아지|애견|고양이'),
 ('초과 주차','초과.*주차|주차.*초과'),
 ('주차','주차|차는어디|차가지고|차를대'),
 ('결제 수단','결제수단|결제방법|이체로|현금|계좌이체|카드'),
 ('부가세','부가세|부가가치세|vat|세금'),
 ('할인 제외','중복.*할인|할인.*(?:중복|같이)|(?:커트|기장|제품).*할인'),
 ('첫 방문 할인','첫방문|신규고객|처음.*할인'),
 ('기장 추가','(?:기장|길이|긴머리|어깨|가슴).*추가'),
 ('주소','위치|주소|어디에있|매장어디|찾아가는길'),
 ('휴무일','휴무|휴일|쉬는|쉬어|쉬시|쉬세|쉬나|쉽니다|문닫는날|휴점|안여는날'),
 ('영업시간','영업시간|운영시간|언제열|여는시간|닫는시간|몇시에|몇시까지|오픈|마감|언제까지해')
]]

def metadata(text):
    return bool(META.search(key(text)))

def normalize(text):
    s=key(text)
    for src,dst in [('헤어컷','커트'),('뿌리만염색','뿌리염색'),('댕댕이','강아지'),('반려견','반려동물'),('남자','남성'),('여자','여성'),('아동','어린이'),('아이머리','어린이머리'),
                    ('머리자르기','커트'),('앞머리다듬기','앞머리커트'),('컷트','커트'),('컷','커트'),
                    ('파마','펌'),('퍼머','펌'),('뿌염','뿌리염색'),('뿌리부분','뿌리'),('전체컬러','전체염색'),
                    ('모발클리닉','헤어클리닉'),('샴푸및','샴푸'),('샴푸랑','샴푸')]:
        s=s.replace(src,dst)
    return s

def topic(s):
    return next((label for label,pattern in RULES if pattern.search(s)),None)

@lru_cache(maxsize=8192)
def classify(text):
    if metadata(text):return ()
    s=normalize(text)
    labels=[]
    # An explicit exception can share a sentence with a regular schedule.
    if re.search('공휴일|빨간날|국경일',s):labels.append('공휴일')
    if '임시휴무' in s or '특별휴무' in s:labels.append('임시휴무')
    regular=re.split('공휴일|빨간날|임시휴무|특별휴무',s)[0]
    if re.search('휴무|휴일|쉬는|쉬어|쉽니다|휴점',regular) and (DAY.search(regular) or '연중무휴' in regular):
        labels.append('휴무일')
    if TIME.search(text) and not re.search('조식|체크인|체크아웃|입실|퇴실',s) and not re.search('접수|예약|소요|마감전',s) and not re.search('공휴일|임시휴무',s):
        labels.append('영업시간')
    if '초과' in s and '주차' in s:labels.append('초과 주차')
    service=SERVICE.search(s)
    if service and (MONEY.search(text) or DURATION.search(text)) and not re.search('추가|할인|접수|취소',s):
        labels.append(service.group())
    if not labels or '반려' in s:
        name=topic(s)
        if name and name not in ('휴무일','영업시간'):labels.append(name)
    return tuple(dict.fromkeys(labels))

@lru_cache(maxsize=128)
def index(texts):
    result={}
    for i,text in enumerate(texts):
        for label in classify(text):
            result.setdefault(label,[]).append(i)
    return result

def covers(text,day):
    week='월화수목금토일'
    d=week.index(day[0])
    for start,end in re.findall(r'([월화수목금토일])(?:요일)?\s*[~–-]\s*([월화수목금토일])',text):
        if (d-week.index(start))%7 <= (week.index(end)-week.index(start))%7:return True
    if '주말' in text and d>=5 or '평일' in text and d<5:return True
    return not re.search('요일|평일|주말|[월화수목금토일][~-]',text)

# Explicit restrictions must be supported in the evidence, even for a strong topic match.
QUALIFIERS=re.compile('수험생|대학생|중고생|청소년|경로우대|장애인|학생|군인|생일|회원권|임산부|어린이|마사지|영어|일본어|중국어|발레파킹|공휴일|임시휴무|반려동물|반려견|두피케어|야간|명절|설날|추석')
def unsupported(q,text):
    t=normalize(text)
    # Whitespace-stripped '촬영 어디' and '수영 어디' span a false language token.
    qualifiers = QUALIFIERS.findall(q.replace('어디', ' '))
    for term in qualifiers:
        if term == '야간' and '야경' in t and re.search('관광|투어|야경', q):
            continue
        if term not in t:
            return True
    return False

def weak_match(q,text):
    """Do not infer a priced service from a shared audience word alone."""
    if unsupported(q,text):return True
    if not MONEY.search(text):return False
    item=SERVICE.search(normalize(text))
    if not item or item.group() in q:return False
    if '커트' in item.group() and re.search('머리|커트|이발|자르',q):return False
    return not re.search('가격|요금|비용|얼마|금액|소요시간',q)

def search(docs,question):
    s=normalize(question)
    day=DAY.search(s)
    label=topic(s)
    service=SERVICE.search(s)
    if day and (service or re.search('머리|펌|염색',s)):return None  # preserve the multi-intent path
    if service and len(set(SERVICE.findall(s)))>1:return None
    if service and label in (None,'영업시간'):
        label=service.group()
    if day and label in (None,'영업시간','휴무일') and re.search('영업|쉬|열|문여|닫|가도|방문|오픈|마감|몇시|언제까지|운영',s):
        label='영업시간'
    if not label:return None
    if label=='영업시간' and not day and re.search('조식|입실|퇴실|체크인|체크아웃|예약|배송',s):return None
    if label=='휴무일' and day:label='영업시간'
    hits={}
    def review():
        return dict(answer='정확한 조건을 확인해야 합니다. 담당자에게 문의해 주세요.',topic=label,review=True,source='')
    for doc in docs:
        facts=doc['facts']
        if doc.get('salon') or not facts:continue
        if any(f.get('guide') or f.get('expected') or f.get('variant') for f in facts):
            if any(key(f.get('question',''))==key(question) or key(f['subject']) in s for f in facts):return None
            continue
        idx=index(tuple(f['text'] for f in facts))
        labels=[label]
        if day and label=='영업시간':labels.append('휴무일')
        for name in labels:
            for i in idx.get(name,()):
                f=facts[i]
                text=f['text']
                if len(text)>300 or unsupported(s,text):continue
                score=1
                if name=='휴무일':
                    clause=re.split('공휴일|임시휴무',text)[0]
                    days=DAY.findall(clause)
                    if day and day.group() not in days:continue
                    if day:score=3
                    identity=key(clause)
                    if len(days)==1 and re.fullmatch(r'(?:정기휴무일?|휴무일|매주|은|는|이|가|[월화수목금토일]요일|휴무|쉬어요|쉽니다|입니다|쉬는날)+',identity):
                        identity=days[0]
                else:
                    identity=key(text)
                if name=='영업시간' and '평일' in s:
                    if '평일' in text:score=3
                    elif not any(covers(text,d+'요일') for d in '월화수목금'):continue
                if name=='영업시간' and day:
                    if day.group() in text:score=3
                    elif not covers(text,day.group()):continue
                if SERVICE.fullmatch(name):
                    if re.search('얼마|가격|비용|요금',s) and not MONEY.search(text):continue
                    if re.search('소요|걸리|걸려|몇분',s) and not DURATION.search(text):continue
                    if not MONEY.search(text) and not DURATION.search(text):continue
                if name=='기장 추가' and MONEY.search(text):score+=1
                if name=='예약 변경' and '취소' in s and '취소' not in text:continue
                if name=='예약 변경' and re.search('변경|바꾸|미루|미뤄|옮기|옮길',s) and '변경' not in text:continue
                if name=='주차' and '무료' in s and '무료' not in text:continue
                if name=='결제 수단' and any(w in s and w not in key(text) for w in ('카드','현금','계좌이체','영수증')):continue
                hits.setdefault(score,{})[identity]=(name,text,doc['name']+' · '+f['place'])
    if not hits:
        if any(label in index(tuple(f['text'] for f in d['facts'])) for d in docs):
            return review()
        if label in ('공휴일','임시휴무') and any('휴무일' in index(tuple(f['text'] for f in d['facts'])) for d in docs):return review()
        return None
    best=hits[max(hits)]
    if len(best)>1:return review()
    name,text,src=next(iter(best.values()))
    return dict(answer=text.rstrip('. ')+'.',topic=name,source=src,review=False)
