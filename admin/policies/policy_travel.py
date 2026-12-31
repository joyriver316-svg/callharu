"""Interpret selected domestic travel clauses and the annex of the uploaded terms."""
from collections import defaultdict
import re

def compact(text):
    return re.sub(r"\s+", "", text)

def compile_terms(refs,positions):
    # Preserve source lines, including boundaries where the user deselected a row.
    groups=defaultdict(list)
    for (doc,line),index in positions.items():
        groups[doc].append((line,refs[index]))
    terms=SelectedTerms()
    for rows in groups.values():
        rows.sort(key=lambda r:r[0])
        if not any("국내여행약관" in compact(r["text"]) for _,r in rows):
            continue
        parts=[]
        spans=[]
        last=-1
        pos=0
        for n,r in rows:
            if n!=last+1:
                parts.append("\0")
                pos+=1
            t=compact(r["text"])
            parts.append(t)
            spans.append((pos,pos+len(t),r))
            last=n
            pos+=len(t)
        terms.append(("".join(parts),spans))
    terms.bind()
    return terms

def evidence(spans,start,end):
    rows=[r for a,b,r in spans if a<end and b>start]
    ref=rows[0]
    place=ref["place"]
    if len(rows)>1:
        place+=" ~ "+rows[-1]["place"]
    return dict(ref,place=place,text=" ".join(r["text"] for r in rows))

def lookup_rule(terms,pattern):
    hits=[]
    for text,spans in terms:
        for m in re.finditer(pattern,text):
            hits.append((m,evidence(spans,*m.span())))
    if len(hits)==1:
        return hits[0]
    return None,None

def cite(text,refs,permission="요금"):
    if not refs or not all(refs):
        return unknown()
    return dict(reason="적용 정책 인용",text=text,evidence=refs,permission=permission)

def unknown():
    return dict(reason="여행약관 근거 확인 필요",evidence=[])

def ask(text,context):
    return dict(reason="여행 조건 확인",text=text,evidence=[],context=context,permission="환불")

def days_before(q):
    from voice.languages.voice_numbers import gap, parse
    if "월" in q and parse(q).get("날짜"):
        return gap(q)
    values=parse(q).get("일수",())
    if len(set(values))>1:
        return None
    if values:
        return values[0]
    if re.search("당일취소|여행당일|출발당일|출발일에|당일에취소|오늘출발|당일날|노쇼|연락없이불참",q):
        return 0
    m=re.search(r"(\d+|일|이|삼|사|오|육|칠|팔|구|십)일전|(하루|이틀|사흘|나흘|닷새|엿새|일주일)전|전날|전일",q)
    if not m:
        return None
    word=m[1] or m[2] or "하루"
    if word.isdigit():
        return int(word)
    if word in "일이삼사오육칠팔구십":
        return "일이삼사오육칠팔구십".index(word)+1
    return ("하루","이틀","사흘","나흘","닷새","엿새","일주일").index(word)+1

HEADERS={
    "traveller":"여행자의귀책사유로여행자가계약해제하는경우",
    "operator":"여행사의귀책사유로여행사가계약해제하는경우",
    "breach":r"여행사의계약조건위반으로여행자가계약해제하는경우\(여행전\)"
}

def schedule(terms,party,stay,days):
    # Parse each dated notice window only within its own responsibility and trip type.
    head=HEADERS[party]
    if stay:
        # A separate day-trip date row may be deselected. Only read the intact
        # overnight block, never infer a missing rate or threshold across a gap.
        head+=r"\(당일여행인경우\)[^분()]{1,350}?\(숙박여행인경우\)"
    else:
        head+=r"\(당일여행인경우\)"
    pattern=head+r"(?P<table>-여행개시[^(*\0]{1,360}?)(?=분쟁유형|여행참가자수의미달|\*|\(숙박여행인경우\)|$)"
    m,source=lookup_rule(terms,pattern)
    if not m:
        return unknown()
    if stay and "\0" in m.group(0):
        source=dict(source,text=HEADERS[party].replace("\\","")+" · 숙박여행 기준 "+m["table"])
    rows=re.split(r"(?=-여행)",m["table"])[1:]
    limits=[]
    for row in rows:
        threshold=re.match(r"-여행개시(\d+)일전까지(?:취소)?통보시⇒",row)
        if threshold:
            limit=int(threshold[1])
        elif re.match(r"-여행(?:개시)?당일|^-여행개시계약조건변경통보",row):
            limit=0
        else:
            return unknown()
        limits.append(limit)
    if len(limits)!=4 or limits!=sorted(set(limits),reverse=True) or limits[-1]!=0:
        return unknown()
    row=next(r for r,n in zip(rows,limits) if days>=n)
    outcome=row.partition("⇒")[2]
    label="숙박여행" if stay else "당일여행"
    when="출발 하루 전" if days==1 else f"출발 {days}일 전" if days else "출발 당일"
    rate=re.fullmatch(r"(계약금환급및)?(?:여행)?요금의(\d+)%배상",outcome)
    if party=="traveller":
        if outcome=="전액환급":
            line="여행요금 전액을 환급받을 수 있습니다."
        elif rate and not rate[1]:
            line=f"여행요금의 {rate[2]}퍼센트를 배상하셔야 합니다."
        else:
            return unknown()
        line=f"{label}을 개인 사정으로 {when}에 취소하면 "+line
    else:
        if outcome=="계약금환급":
            line="계약금을 돌려받는 기준입니다."
        elif rate and rate[1]:
            line=f"계약금을 돌려받습니다. 여행사가 여행요금의 {rate[2]}퍼센트를 배상합니다."
        else:
            return unknown()
        if party=="breach":
            line=f"여행사의 계약조건 위반으로 {label}을 {when}에 취소한 경우, "+line
        else:
            line=f"여행사가 자체 사정으로 {label}을 {when}에 취소하면, "+line
    return cite(line,[source],"환불")

def respond(terms,raw,context=None):
    if not terms:
        return None
    q=re.sub(r"[^가-힣0-9]","",raw)
    if "주차" in q or "국외여행" in q or "해외여행" in q:
        return unknown()
    if "여행" in q or "취소" in q:
        q=q.replace("판불","환불")
    weather=weather_reply(terms,q,context)
    if weather is not None:
        return weather
    cancel=bool(re.search("취소|환불|환급|해약|위약금|해제|해지|돌려받|노쇼|불참|취소료|배상|인원미달",q))
    # Speech commonly substitutes 장금 for 잔금. Restrict the correction to payment questions.
    balance=bool(re.search("잔금|나머지금액|남은여행비|남은금액|나머지여행",q) or
                 re.search("장금|잔근|잔긍",q) and re.search("여행|언제|납부|나쁘기|지급",q))
    deposit=bool(re.search("계약금|예약금|계약끔",q))
    method=bool(re.search("결제.{0,8}수단|어떤.{0,5}(?:결제|지불)|카드.{0,4}결제|결제.{0,6}방법",q))
    if not cancel and (method or balance or deposit or re.search("결제방법|결제수단|지급방법|결제는어떻게|결제할수|납부방법|지불방법",q)):
        if re.search("증빙|서류|증명서|준비물",q):
            return unknown()
        if (method or re.search("방법|카드|이체|무통장|결제수단|결제는어떻게|결제할수",q)) and not re.search("언제|날짜|기한",q):
            _,src=lookup_rule(terms,"당사자가약정한바에따라카드,계좌이체또는무통장입금등의방법으로지급하여야합니다")
            return cite("약정에 따라 카드, 계좌이체 또는 무통장입금 등으로 납부합니다.",[src])
        parts=[]
        refs=[]
        if deposit:
            src=terms.facts.get("deposit",{}).get("source")
            parts.append("계약금은 계약할 때 냅니다. 금액은 여행사가 별도로 안내합니다.")
            refs.append(src)
        if balance:
            src=terms.facts.get("balance",{}).get("source")
            parts.append("잔금은 출발 전날까지 내시면 됩니다. 여행요금에서 계약금을 뺀 금액입니다.")
            refs.append(src)
        if deposit and re.search(r"(?:만원|[0-9]원|퍼센트|몇프로|정해져|고정)",q):
            parts.insert(0,"약관에는 계약금이 특정 금액이나 비율로 정해져 있지 않습니다.")
        return cite(" ".join(parts),refs)
    if not cancel and context is None:
        if re.search("요금|결제|납부|금액|언제내|비용|입금",q):
            return unknown()
        return None
    if re.search("출발후|여행중|여행도중|출발한후",q):
        _,src=lookup_rule(terms,"여행출발후부득이한사유가있는경우각당사자는여행계약을해지할수있습니다.다만,그사유가당사자한쪽의과실로인하여생긴경우에는상대방에게손해를배상하여야합니다")
        return cite("여행 출발 후에는 부득이한 사유가 있으면 계약을 해지할 수 있습니다. 한쪽의 과실 때문이라면 상대방에게 손해를 배상해야 합니다.",[src],"환불")
    if re.search("인원미달|인원부족|최저행사인원|인원이부족|인원이모자",q):
        _,src=lookup_rule(terms,"최저행사인원이충족되지[^\\x00]{1,260}?계약금100%상당액을여행자에게배상하여야합니다")
        return cite("인원 미달로 취소할 때는 당일여행은 출발 24시간 전, 숙박여행은 48시간 전까지 알려야 합니다. 기한을 지키지 않으면 계약금 환급과 함께 계약금의 100퍼센트를 배상합니다.",[src],"환불")
    if re.search("환불처리|환급시기|환불일|입금일|질병|아파|진단서|사망|감염병|입원|코로나|재난|특약|환불시기|환불기간|언제환불|언제입금|언제돌려|환불은언제",q):
        return unknown()
    info=dict(context or {})
    if re.search("개인사정|제사정|제변심|제가여행사에서",q):
        info["party"]="traveller"
    elif re.search("여행사.*위반|계약조건위반",q):
        info["party"]="breach"
    elif re.search("여행사에서|여행사가|여행사측|여행사사정|여행사의귀책|업체가",q):
        info["party"]="operator"
    elif re.search("개인|제가|내가|저희가|여행자|고객|변심|본인|내사정|제사정|불참|노쇼",q):
        info["party"]="traveller"
    if re.search("숙박|[일이삼사오0-9]박",q):
        info["stay"]=True
    elif re.search("당일여행|당일치기|무박",q):
        info["stay"]=False
    days=days_before(q)
    if days is not None:
        info["days"]=days
    missing=[]
    if "party" not in info:missing.append("취소 사유")
    if "stay" not in info:missing.append("당일여행인지 숙박여행인지")
    if "days" not in info:missing.append("출발 며칠 전에 통보하는지")
    if len(missing)==1:
        prompt={"취소 사유":"개인 사정으로 취소하시나요, 아니면 여행사 사정인가요?",
                "당일여행인지 숙박여행인지":"당일치기 여행인가요, 숙박 여행인가요?",
                "출발 며칠 전에 통보하는지":"출발 며칠 전에 취소하시는지 다시 말씀해 주세요."}
        return ask(prompt[missing[0]],info)
    if missing:
        return ask("환불 기준을 확인하려면 "+", ".join(missing)+" 알려 주세요.",info)
    result=schedule(terms,info["party"],info["stay"],info["days"])
    if result.get("reason")=="적용 정책 인용":
        result["context"]=info
    return result

class SelectedTerms(list):
    """Facts require a unique, continuous span of active source lines."""
    def __init__(self):
        super().__init__()
        self.facts={}

    def bind(self):
        for name,(subject,predicate,obj,condition,pattern) in FACTS.items():
            _,source=lookup_rule(self,pattern)
            if source:
                self.facts[name]=dict(subject=subject,predicate=predicate,object=obj,
                                      condition=condition,source=source)


FACTS={
    "change":("여행조건","변경할 수 있는 사유","천재지변 등으로 여행 목적 달성 불가","약관에 명시된 변경 사유에 해당할 때",
              r"여행조건은다음각호의1의경우에한하여변경될수있습니다\.[^\x00]{0,130}?천재지변,전란,정부의명령,운송숙박기관등의파업휴업등으로여행의목적을달성할수없는경우"),
    "refund":("여행계약 취소","환급 대상","계약금","천재지변 등으로 여행 목적을 달성할 수 없어 취소할 때",
              r"천재지변,전란,정부의명령,운송·?숙박기관등의파업·?휴업등으로여행의목적을달성할수없는사유로취소하는경우계약금환급"),
    "consent":("여행사","사전에 받아야 하는 것","여행자의 서면 동의","계약에 명시된 일정을 변경할 때 해당 일정 시작 전",
               r"계약서등에명시된여행일정을변경하는경우에는해당날짜의일정이시작되기전에여행자의서면동의를받아야합니다\."),
    "urgent":("여행사","변경 동의서 생략 시 사후 의무","변경 사유와 비용 등을 서면으로 설명","천재지변 등 긴급한 사유로 동의를 받기 어렵다고 인정될 때",
              r"천재지변,사고,납치등긴급한사유가발생하여여행자로부터여행일정변경동의를받기어렵다고인정되는경우에는제2항에따른일정변경동의서를받지아니할수있습니다\.다만,[‘']당사[’']는사후에서면으로그변경사유및비용등을설명하여야합니다\."),
    "balance":("잔금","납부 기한","여행 출발 전날까지","여행요금에서 계약금을 제외한 금액",
               r"계약금을제외한잔금을여행출발전일까지[‘']당사[’']에게지급하여야합니다"),
    "deposit":("계약금","납부 시점","계약 체결 시","별도로 안내된 계약금",
               r"계약체결시계약금\(여행요금중계약금으로별도고지된금액\)을[‘']당사[’']에게지급하여야하며")
}


def weather_reply(terms,q,context):
    weather=re.search("폭설|폭쏠|폭썰|많은눈|눈이많이|눈이와서|눈때문|태풍|천재지변|자연재해|전란|기상악화|악천후",q)
    if weather and re.match("(?:이|가|때문이|때문은|로인한게)?(?:아니|아닌|아닙|말고)",q[weather.end():]):
        return None
    continuing=(context or {}).get("weather") and re.search("위약금|취소료|배상|계약금|돌려받|취소|환급|환불|일정|변경|연기|동의|서면|출발",q)
    consent=re.search("일정.*(?:동의|서면)|동의.*일정|변경동의서",q)
    if not (weather or continuing or consent):
        return
    if re.search("개인사정|출발후|여행중|여행도중|출발한후",q):
        return None if re.search("취소|해지|환불|개인사정",q) else unknown()
    if re.search("위약금|취소료|배상|처리기간|환급시기|입금일|언제환불|환불은언제|보험|항공권|숙박비|결제방법",q):
        return unknown()
    facts=getattr(terms,"facts",{})
    def grounded(names,text,permission="운영 안내",follow=False):
        if not all(k in facts for k in names):
            return unknown()
        result=cite(text,[dict(facts[k]["source"],dictionaryMatch=[facts[k][x] for x in ("subject","predicate","object")]) for k in names],permission)
        result["designed"]=True
        if follow or weather or continuing:
            result["context"]={"weather":True}
        return result
    if consent or re.search("동의|서면",q):
        return grounded(["consent","urgent"],"원칙적으로 일정 시작 전에 서면 동의가 필요합니다. 긴급한 사유로 동의를 받기 어렵다고 인정되면 동의서를 생략할 수 있지만, 여행사가 나중에 변경 사유와 비용 등을 서면으로 설명해야 합니다.")
    if re.search("취소[가는]?(?:아니|아닙|말고|안|하지않)|취소된게아니",q):
        q="일정변경"
    if re.search("취소|환불|환급|해제|계약금|돌려받",q):
        return grounded(["refund"],"천재지변으로 여행 목적을 이룰 수 없어 여행이 취소됐다면 계약금을 돌려받을 수 있습니다.","환불")
    if re.search("일정변경|일정을변경|일정이변경|연기|날짜변경|일정조정|일정이바뀌|일정이바뀐|일정이바꼈",q):
        return grounded(["change","consent"],"천재지변 등으로 여행 목적을 달성할 수 없으면 여행조건을 변경할 수 있습니다. 일정 변경에는 원칙적으로 해당 일정 시작 전에 서면 동의가 필요합니다.",follow=True)
    return grounded(["change"],"천재지변으로 여행 목적을 달성할 수 없다면 일정을 변경할 수 있습니다. 여행이 취소됐나요? 아니면 일정이 바뀌었나요?",follow=True)
