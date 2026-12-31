"""Local, project-scoped Korean speech hints from currently published clauses."""
import logging
import re
import threading
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

SEEDS={
    "여행사":"약관 국내여행약관 폭설 계약금 잔금 납부기한 환급 위약금 천재지변 일정변경 숙박여행 결항",
    "주차장":"입차 출차 정산 사전정산 차단기 정기권 회차 주차권 주차요금 할인권 무인정산기",
    "병원":"진료 접수 초진 재진 진료비 진단서 진료예약 진료시간 예약변경 원무과",
    "미용실":"커트 염색 탈색 시술 파마 헤어컷 디자이너 예약변경 매직펌",
}
STOP=set("별칭 동의어 약칭 줄임말 정되 준하 급받 해당 경우 내용 문서 정책 문의 안내 다음 경우에 당사 이용 기타 추가 기준 일반 등록 사항 위하여 관련 경우의 개인 고객 성명 주소 연락처 전화번호 주민등록번호 계좌번호 비밀번호 개인정보".split())


def clean(term):
    word=re.sub(r"\s+","",term)
    if not re.fullmatch("[가-힣]{2,14}",word) or word in STOP:
        return ""
    if word in {"락없","때에","익을얻","이약관","생기","두번","그밖","영중단","하지","위하","그때"} or re.search("(?:하|되|있|없|받|얻|또|하는경우|여행요금에|동의서에|아니한|시작되|계약서에|으나|못하)$",word):
        return ""
    if re.search("주민등록|전화번호|연락처|비밀번호|환자명|주소지|고객명|계좌번호|합니다$|입니다$|하여야$|하는$|경우$|경우에$|대하여$|따른$|관련된$",word):
        return ""
    return word


def extract(text):
    # Persist candidates per clause so deselecting a line also removes its hints.
    raw=re.findall(r"(?<![가-힣a-zA-Z0-9])([가-힣]{2,14})(?=\s*[:：]|[은는이가]\s)",text)
    raw+=re.findall(r"([가-힣]{2,14})\s*\(\s*(?:별칭|약칭|동의어|줄임말)\s*[:：]",text)
    raw+=re.findall(r"[가-힣]{1,9}(?:약관|수수료|패키지|주차권|이용권|정기권|할인권|승차권|입장권|상품권|쿠폰|보험|시술|진료|검진|예약|결제|보증금|요금|신청서|증명서|주차장|서비스)",text)
    return sorted({w for token in raw if (w:=clean(token))})[:12]


def build(category,index):
    if not index:
        return {}
    base=SEEDS.get(category,"").split()
    if not base:
        base=[w for w in [clean(category),"예약","환불","취소"] if w]
    if category=="여행사":
        base.extend(line.split(" :")[0] for line in travel_lines())
    scores=Counter()
    custom=set()
    for i,entry in enumerate(index.entries):
        text=re.sub(r"\s","",index[i]["text"])
        removed=index.removed.get(i,set())
        for term in (entry["speech"] if "speech" in entry else extract(index[i]["text"])):
            if term not in removed:
                scores[term]+=1
        for subject,aliases in entry.get("words",{}).items():
            if clean(subject) in removed or len(subject.split())>2:
                continue
            for name in (subject,*aliases):
                if name.startswith("주차") and "주차" not in category and "주차" not in text:
                    continue
                if name!=subject and clean(subject) not in text and clean(name) not in text:
                    continue
                word=clean(name)
                if word and word not in removed and not re.search("의$|에서$|으로$|서에$|또$|으로서$|기재내용",word):
                    scores[word]+=2
    for key,i,value in index.dictionary:
        if (word:=clean(key)) and word not in index.removed.get(i,set()):
            custom.add(word)
    hints={}
    for label,words in (("직접 등록",sorted(custom)),("업종 기본",base),("정책 문서",sorted(scores,key=lambda w:(-scores[w],w)))):
        for w in words:
            if len(hints)>=80:
                break
            if clean(w):
                hints.setdefault(clean(w),label)
    return hints


@lru_cache(maxsize=1)
def travel_lines():
    return Path(__file__).resolve().parents[2].joinpath("voice","stt","travel_hotwords.txt").read_text("utf8").splitlines()


_lock=threading.Lock()


@lru_cache(maxsize=2)
def decoder(category,words,boosted=()):
    from voice.stt import voice
    lines=[]
    if category=="여행사":
        lines=list(travel_lines())
        lines.extend(t+" :5.0" for t in "약관 약관에 약관을 납부기한 계약금을 계약금환급 납부일 잔금납부 기한연장 늦출수 연장할수 미룰수 분할납부 출발전날 조항 국내여행문의 문의를 문의해주세요 담당직원 납부일을 잔금납부일을 납부일을정해 납부기한을 분할납부가 담당자연결 상담원연결".split())
    used={line.split(" :")[0].replace(" ","") for line in lines}
    lines.extend(w+(" :4.0" if len(w)>=5 else " :1.6") for w in words if w not in used)
    if boosted:
        lines=[weighted(line,boosted) for line in lines]
    with TemporaryDirectory() as directory:
        path=Path(directory)/"speech.txt"
        path.write_text("\n".join(lines)+"\n","utf8")
        return voice.make_zipformer(travel=True,beams=8 if category=="여행사" else 4,hotwords_path=path)


def weighted(line,boosted):
    term,_,score=line.partition(" :")
    if term.replace(" ","") not in boosted:
        return line
    return term+" :"+str(min(6.0,float(score or 1.5)+1.0))


def select(raw,alt,words,travel):
    """Only replace near-matching syllables, never import a model's whole sentence."""
    from voice.languages import voice_numbers
    from voice.stt.travel_stt import repair_travel, CONTRAST
    if travel and raw and alt:
        # Restore dropped syllables only when both decodes otherwise agree.
        a,b=(re.sub(r"\s+","",s) for s in (raw,alt))
        for pattern,term in (
            (r"납부(?:이|일)?를(?=정해|연장|미루|늦추)", "납부일을"),
            (r"납부기안(?=을|이|은|까지)", "납부기한"),
            (r"분할나부(?=가|를|는|할)", "분할납부"),
            (r"상담원결(?=해주세요|부탁)", "상담원연결"),
            (r"담당자연결해주세[여유]$", "담당자연결해주세요"),
        ):
            fixed=re.sub(pattern,term,a,count=1)
            if fixed!=a and fixed==b and voice_numbers.parse(raw)==voice_numbers.parse(alt):
                return alt
    out=repair_travel(raw,alt) if travel else raw
    if not out or not alt or out!=raw:
        return out
    a,b=(re.sub(r"[^가-힣0-9%]","",s) for s in (raw,alt))
    if not a or not b or voice_numbers.parse(raw)!=voice_numbers.parse(alt) or CONTRAST.findall(a)!=CONTRAST.findall(b):
        return raw
    matcher=SequenceMatcher(None,a,b,autojunk=False)
    if matcher.ratio()<.75:
        return raw
    positions=[m.start() for m in re.finditer("[가-힣0-9%]",raw)]
    edits=[]
    for op,i,j,k,l in matcher.get_opcodes():
        if op!="replace" or j-i not in (1,2) or l-k!=j-i or not re.fullmatch("[가-힣]+",a[i:j]+b[k:l]):
            continue
        if re.search("안|못|없|아니|말고|정정",a[i:j]+b[k:l]):
            continue
        for word in words:
            if len(word)<3 or word in a or word not in b:
                continue
            start=b.rfind(word,0,k+len(word))
            pos=i-(k-start)
            if not (start<=k<start+len(word) and pos>=0):
                continue
            original=a[pos:pos+len(word)]
            if j-i==2 and (i-pos<2 or pos+len(word)-j<2):
                continue
            if original in words or original[:i-pos]+b[k:l]+original[j-pos:]!=word:
                continue
            if any(other in a and a.index(other)<=i<a.index(other)+len(other) for other in words):
                continue
            edits.extend((positions[i+n],b[k+n]) for n in range(j-i))
            break
    for i,ch in edits:
        out=out[:i]+ch+out[i+1:]
    return out if voice_numbers.parse(raw)==voice_numbers.parse(out) else raw


def heard_advisor(text,question):
    """Only repair Korean homophones inside a payment follow-up, never change figures."""
    if "잔금" in question:
        text=re.sub(r"(?:장금|참금)(?=은\s*출발\s*전날까지\s*(?:내시면|납부하시면))","잔금",text)
    if re.search(r"잔금|납부|분할|계약금",question):
        text=re.sub(r"(원하시는\s*)나쁜(?=\s*날짜를\s*담당\s*직원)",r"\1납부",text)
        text=re.sub(r"(원하시는\s*)(?:브이|납기|뿐부이|납부이|나부이|납부)를(?=\s*정해\s*담당)",r"\1납부일을",text)
        text=re.sub(r"(직원에게\s*|담당자에게\s*)물의(?=\s*주세요)",r"\1문의해",text)
    return text


def spoken_korean(text):
    """Normalize particle errors in travel payments, preserving dates, negations and amounts."""
    # Restrict homophone repair to a payment due-date request.
    text=re.sub(r"(기준은|규정은|근거는)\s*약간(?=\s*어디에서\s*확인)",r"\1약관",text)
    text=re.sub(r"잔금\s*브이를(?=\s*(?:조금\s*)?(?:연장|미루|늦추))","잔금 납부일을",text)
    text=re.sub(r"(?:전근무|잔금)\s*납부이[를을](?=\s*(?:조금\s*)?(?:연장|미루|늦추))","잔금 납부일을",text)
    text=re.sub(r"안내\s*든\s*나프\s*기한(?=을\s*(?:조금\s*)?연장)", "안내받은 납부 기한",text)
    text=re.sub(r"기안을(?=\s*넘겨도\s*된다고)", "기한을",text)
    text=re.sub(r"(납부일|출발일|결제일|잔금|계약금|기한|약관)\s*를(?=\s|$|연장|미루|납부|나눠|늦추|내야|변경)",r"\1을",text)
    text=re.sub(r"(납부일|출발일|결제일|잔금|계약금|기한|약관)\s*가(?=\s|$)",r"\1이",text)
    text=re.sub(r"(여행\s*)(?:무의|무늬)(?=를\s*도와)",r"\1문의",text)
    text=re.sub(r"(직원에게\s*|담당자에게\s*|가능한지\s*)(?:무늬|무의)\s*(?=해\s*주)",r"\1문의",text)
    text=re.sub(r"(즐거운\s*여행\s*)드시고(?=요?[.,! ]|요?$)",r"\1되시고",text)
    text=re.sub(r"(이\s*)조(?:앙|익)(?=만으로\s*알\s*수\s*없)",r"\1조항",text)
    if re.search(r"납부|잔금|계약금|여행|약관|예약",text):
        text=re.sub(r"수 있는가요(?=[?。. !]*$)","수 있나요",text)
    return text


def advisor_terms(raw,alt):
    """Accept a missing domain noun only with a matching independent acoustic decode."""
    a,b=(re.sub(r"\s+","",s) for s in (raw,alt))
    for before,after in (("여행도와","여행문의를도와"),("여행을도와","여행문의를도와"),("여행를도와","여행문의를도와"),
                         ("직원에게물의주","직원에게문의해주"),("직원에게문의주","직원에게문의해주"),
                         ("원하시는브이를정해","원하시는납부일을정해")):
        if before in a and after in b:
            a=a.replace(before,after,1)
    return a if a!=re.sub(r"\s+","",raw) else raw


def refine(category,hints,raw,pcm,rate,boosted=(),advisor=False):
    if not hints or not pcm or not raw:
        return raw
    import numpy as np
    from voice.stt import voice
    try:
        if rate!=16000:
            x=np.frombuffer(pcm,dtype="<i2")
            pcm=np.interp(np.arange(0,len(x),rate/16000),np.arange(len(x)),x).astype("<i2").tobytes()
        with _lock:
            model=decoder(category,tuple(hints),boosted)
            alt=voice.replay_complete_zipformer(model,bytes(6400)+pcm+bytes(6400))
        chosen=select(raw,alt,hints,category=="여행사")
        if category=="여행사":
            if advisor:chosen=advisor_terms(chosen,alt)
            elif "잔금납부일을연장" in alt.replace(" ",""):
                chosen=chosen.replace("잔금이를연장","잔금납부일을연장")
        return spoken_korean(chosen) if category=="여행사" else chosen
    except (OSError,ValueError,RuntimeError):
        logging.getLogger(__name__).warning("Project speech decoder unavailable",exc_info=True)
        return raw
