"""Local-only, owner-approved equivalences and bounded memory for speech."""
from collections import OrderedDict
import re
import threading
import time

# Strip only discourse fillers and polite endings. Retain conditions, nouns,
# quantities, dates and negatives; do not use edit distance for short questions.
START=re.compile(r'^(?:저기요|실례지만|혹시나|혹시|여보세요|저기|죄송한데|저\s+)\s*')
ENDINGS=(
    ('가능',('가능한가요','가능할까요','가능합니까','가능해요','되나요','돼요','될까요','되겠어요','괜찮나요')),
    ('있다',('있나요','있어요','있을까요','있습니까','있겠어요')),
    ('하다',('하죠','하나요','해요','합니까','해야해요','해야하죠')),
    ('이다',('인가요','이에요','예요','입니까')),
    ('걸리다',('걸릴까요','걸리나요','걸려요','걸리죠')),
)
ENDINGS_BY_SIZE=sorted(((s,k) for k,forms in ENDINGS for s in forms),key=lambda row:-len(row[0]))


def meaning(text):
    q=re.sub(r'[\s?!？.。,]+','',START.sub('',text.strip()))
    for suffix,group in ENDINGS_BY_SIZE:
        if q.endswith(suffix) and len(q)-len(suffix)>=4:
            return (q[:-len(suffix)],group)
    return (q,'')


def variants(text):
    base,group=meaning(text)
    if not group:
        return []
    return [base+s for k,forms in ENDINGS if group==k for s in forms if base+s!=re.sub(r'[\s?？.!]','',text)][:6]


def voice_text(text):
    # Applied only to speech transcripts. Bound replacements to known contexts.
    for pattern,word in (
        (r'브레[이익]크?\s*타임','브레이크타임'),
        (r'테이[크으]\s*아웃','테이크아웃'),
        (r'주\s*차\s*(?=가능|요금|할|되|비|장|는|무료)','주차 '),
        (r'영[업없]\s*시[간깐]','영업시간'),
        (r'몇\s*씨(?=에|부터|까지|죠|예요)','몇 시'),
        (r'문\s*여세[여요]','문 여세요'),
        (r'(?<=차)\s*갖[구고]',' 갖고'),
    ):
        text=re.sub(pattern,word,text)
    return text.strip()



# Only apply these homophones to a speech transcript in the corresponding trade.
_HEARD = {
    '음식점': (('(?:아예|아이) 안 칠 의자','아이 앉힐 의자'),('혼 배터리(?=.{0,10}충전)','폰 배터리'),('와이파이|와이 파이|와이파의|와이파히','와이파이'),('유아용? 의자|유아 의사(?=가? 있)','유아 의자'),('김치찌게','김치찌개')),
    '미용실': (('컷트|커뜨|커트트','커트'),('염쌕|염 색','염색'),('디자이너분','디자이너')),
    '학원': (('셔틀 뻐스|셔틀뻐스|셔틀 버스','셔틀버스'),('교제(?=.{0,6}(구입|구매|사|살|파))','교재'),('보강수업|보강 수업','보강')),
    '여행사': (('수화물|수 하물','수하물'),('집껼|집결찌|집결 지','집결지'),('일정 표','일정표')),
    '숙박업': (('여분에 이불','여분의 이불'),('체크 인|채크인','체크인'),('체크 아웃|채크아웃','체크아웃'),('조씩|조 식','조식')),
    '주차장': (('정산 기|정상기(?=.{0,5}(어디|위치|정산))','정산기'),('차단 기','차단기'),('정기 권','정기권')),
    'CS 콜센터': (('운송 장|운송짱|운송창(?= 번호)','운송장'),('반 품','반품'),('오 배송','오배송')),
    '병원': (('초 진|초찐','초진'),('진단 서|진단써','진단서'),('영수 증','영수증')),
}


def transcript(text, sector):
    """Keep negation, quantities and dates intact. Do not repair uncertain numbers."""
    text=voice_text(text)
    # Restrict homophone repairs to unambiguous local contexts.
    if sector=='여행사':
        text=re.sub('집결진(?=은|을|이|에서)','집결지',text)
    elif sector=='주차장' and re.search('차량|정산|주차',text):
        text=re.sub('출처(?=해야|하나요|할 때|하는)','출차',text)
    elif sector=='CS 콜센터':
        text=re.sub(r'문이\s*답변','문의 답변',text)
        text=re.sub(r'택배\s*운송\s*번호','택배 운송장 번호',text)
    for pattern,word in _HEARD.get(sector,()):
        text=re.sub(pattern,word,text)
    text=re.sub(r'^(?:(?:아니 그게|어+|음+|저기요|거시기|저기|혹시요)[,， ]+)+','',text)
    text=re.sub(r'(\b[가-힣]{2,8})[ ,]+\1(?=\s)',r'\1',text)
    # Collapse fillers and repeated fragments, never remove a quantity.
    text=re.sub(r'(^|[?？!]\s*|그리고\s+)(?:아\s*참|저기요|어+|음+|거시기)[,， ]+',r'\1',text)
    text=re.sub(r'(?<![가-힣])([가-힣]{2,7})[,， ]+\1(?=\s|[이가은는을를])',
                lambda m:m[0] if re.search('아니|안돼|취소|변경|시간|분|명|개|박|대|원',m[1]) else m[1],text)
    for ending,standard in [('될까예|될라나요|되겠심니꺼','될까요'),('할까예|할까유','할까요'),
                            ('하나유|합니꺼|하나예','하나요'),('있나유|있능가요','있나요'),
                            ('해주이소|해주세유|해주셔유','해주세요'),('인가유|인가예','인가요'),
('있나예|있능교|있남유|있슈|있어유|있나유|있을까유','있나요'),
                            ('됩니꺼|되나예|되는교|돼유|될까유|되남유|되나요잉|되는가요','되나요'),
                            ('가능한교|가능합니꺼|가능혀유','가능한가요'),
                            ('얼마고|얼마유|얼만교|얼마여|얼마래요|얼맙니꺼|얼마입니꺼','얼마예요'),
                            ('어딘교|어딘가유|어딘디요|어디여','어디예요'),
                            ('알려주이소|알려주세유|알려주쇼|알려줘유','알려주세요')]:
        text=re.sub('(?:'+ending+r')(?=[?.!？,]|$)',standard,text)
    return text.strip()


def clarification(text):
    if re.search(r'교차\s*(?:비용|요금|무료)',text):
        return '어떤 서비스의 요금을 문의하시는지 다시 말씀해 주시겠어요?'
    q=re.sub(r'\s','',text)
    if re.search(r'(오전|오후|저녁|아침)(오늘|내일|모레)|[월화수목금토일]요일.*[월화수목금토일]요일같은날',q):
        return '방문하실 요일과 시간을 다시 말씀해 주시겠어요?'
    if re.search(r'\d+시간무료',q) and not re.search('주차|차량|파킹|차를|주차장|할인|이용',q):
        return '어떤 서비스의 무료 시간을 문의하시는지 다시 말씀해 주시겠어요?'
    return ''


class AudioCache:
    """Per-account, per-revision audio. No recordings or generated audio on disk."""
    def __init__(self,limit=12*1024*1024,ttl=600):
        self.entries=OrderedDict()
        self.size=0
        self.lock=threading.Lock()
        self.limit=limit
        self.ttl=ttl

    def get(self,key):
        with self.lock:
            self.prune(time.monotonic())
            item=self.entries.get(key)
            return item[1] if item else None

    def prune(self,now):
        while self.entries and (self.size>self.limit or next(iter(self.entries.values()))[0]<=now):
            self.size-=len(self.entries.popitem(last=False)[1][1])

    def put(self,key,audio):
        if len(audio)>self.limit:
            return
        with self.lock:
            now=time.monotonic()
            if key in self.entries:
                self.size-=len(self.entries.pop(key)[1])
            self.entries[key]=(now+self.ttl,audio)
            self.size+=len(audio)
            self.prune(now)
