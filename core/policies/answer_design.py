"""Per-project, evidence-preserving response design for simulated and live calls."""
import json
import re
import unicodedata
from fastapi import HTTPException

OPTIONS={"style":["결론 우선","공감 우선","근거 우선"],"length":["짧게","보통","상세하게"],
         "follow":["한 번에 하나씩","한 번에 모아서"]}
DEFAULT=dict(style="결론 우선",length="보통",follow="한 번에 하나씩",empathy=False,required=[],banned=[])
# Each check is meaningful only for its listed topics. No identity data is collected.
CHECKS={
    "취소 사유":("여행 취소","취소|환불|환급|위약금","개인|변심|여행사|본인|제가|천재지변|폭설|태풍|인원미달|질병|사망","여행을 취소하시는 이유가 무엇인가요?"),
    "여행 유형":("여행 취소","취소|환불|환급|위약금","숙박|당일치기|당일여행|무박|[0-9일이삼사오]박","당일 여행인가요, 숙박 여행인가요?"),
    "취소 시점":("여행 취소","취소|환불|환급|위약금","출발당일|여행당일|전날|출발후","출발 며칠 전에 취소하시나요?"),
    "이용 요일":("요금·할인","요금|주차비|가격|할인|감면|이용료","평일|주말|공휴일|[월화수목금토일]요일","평일과 주말 중 언제 이용하시나요?"),
    "차량 종류":("주차 요금·할인","주차비|주차요금|주차할인|요금|할인","경차|전기차|일반차|승용차|화물차|대형차|소형차|중형차|하이브리드","어떤 종류의 차량인가요?"),
    "예약 업무":("예약","예약","변경|취소|신규|새로|처음|조회|확인","새 예약, 변경, 취소 중 무엇을 원하시나요?"),
    "결제 수단":("결제·환불","결제|환불|환급","카드|현금|이체|무통장|간편결제","어떤 수단으로 결제하셨나요?")
}


def compact(s):
    return re.sub(r"[\W_]+","",unicodedata.normalize("NFKC",s).casefold())


def validate(data):
    if not isinstance(data,dict) or set(data)!=set(DEFAULT) or type(data["empathy"]) is not bool:
        raise HTTPException(422,"답변 설계 항목을 확인하세요.")
    for k,values in OPTIONS.items():
        if data[k] not in values:
            raise HTTPException(422,"답변 설계 선택값을 확인하세요.")
    req=data["required"]
    if not isinstance(req,list) or not all(isinstance(x,str) and x in CHECKS for x in req) or len(set(req))!=len(req):
        raise HTTPException(422,"필수 확인 항목을 확인하세요.")
    bans=data["banned"]
    if not isinstance(bans,list) or len(bans)>30 or any(not isinstance(b,str) or not compact(b) or len(b)>50 for b in bans):
        raise HTTPException(422,"금지 표현은 한 줄에 1개씩, 각 50자 이내로 최대 30개까지 입력하세요.")
    if data["style"]=="공감 우선" and not data["empathy"]:
        raise HTTPException(422,"공감 우선 방식에는 공감 표현을 켜 주세요.")
    return dict(data,banned=list(dict.fromkeys(b.strip() for b in bans)))


def read(db,pid):
    r=db.execute("SELECT settings FROM answer_designs WHERE project=?",(pid,)).fetchone()
    return json.loads(r[0]) if r else None


def blocked(design,text):
    if not design or not design["banned"]:
        return False
    normalized=compact(text)
    return any(compact(b) in normalized for b in design["banned"])


def fallback(design):
    for line in ("담당 직원의 확인이 필요합니다.","상담사에게 문의해 주세요.","직접 안내가 어렵습니다."):
        if not blocked(design,line):
            return line
    raise HTTPException(422,"직원 확인 안내까지 차단됩니다. 금지 표현을 조정해 주세요.")


def install(app,prefix):
    from admin.policies import policy_center as c
    @app.get(prefix+"/design")
    def get_design(pid:int):
        with c.connection() as db:
            p=c.project(db,pid)
            data=read(db,pid)
            return dict(design=data or DEFAULT,configured=data is not None,options=OPTIONS,
                        checks={k:v[0] for k,v in CHECKS.items()},revision=p["revision"])

    @app.post(prefix+"/design")
    def save_design(pid:int,body:dict):
        with c.connection(True) as db:
            c.access.require(db,pid,"approver")
            p=c.project(db,pid)
            if p["revision"]!=body.get("revision"):
                raise HTTPException(409,"프로젝트가 변경되었습니다. 답변 설계 탭을 다시 열어 주세요.")
            previous=read(db,pid)
            if body.get("reset") is True:
                db.execute("DELETE FROM answer_designs WHERE project=?",(pid,))
                data=None
            else:
                data=validate(body.get("design"))
                fallback(data)
                if blocked(data,p["greeting"]):
                    raise HTTPException(422,"첫 안내 발화에 금지 표현이 포함되어 있습니다. 먼저 인사말을 수정하세요.")
                db.execute("INSERT OR REPLACE INTO answer_designs VALUES(?,?)",(pid,json.dumps(data,ensure_ascii=False)))
            db.execute("UPDATE projects SET revision=revision+1 WHERE id=?",(pid,))
            c.access.log(db,pid,"답변 설계 저장" if data else "답변 설계 초기화",oldDesign=previous,design=data)
            return dict(revision=p["revision"]+1)


def missing(p,design,question,state):
    from voice.languages import voice_numbers
    raw=compact(question)
    checks=[]
    for field in design["required"]:
        scope,topic,present,_=CHECKS[field]
        if scope=="여행 취소" and (p["category"]!="여행사" or re.search("폭설|천재지변|태풍|인원미달|출발후|여행중",raw) or state.get("weather")):
            continue
        if field=="차량 종류" and p["category"]!="주차장" and "주차" not in raw:
            continue
        if not re.search(topic,raw) or re.search(present,raw):
            continue
        key={"취소 시점":"days","취소 사유":"party","여행 유형":"stay"}.get(field)
        if key in state:
            continue
        if field=="취소 시점" and ("일수" in voice_numbers.parse(question) or voice_numbers.gap(question) is not None):
            continue
        checks.append(field)
    return checks


def design_answer(base,p,refs,question,previous,attempts,context):
    design=p.get("design")
    if not design:
        return base(p,refs,question,previous,attempts,context)
    prior=dict(context or {})
    collecting=prior.pop("_collect",None)
    if collecting and re.search("다른질문|그만|됐어요",compact(question)):
        collecting=None
        prior={}
    full=(collecting["question"]+" "+question) if collecting else question
    result=base(p,refs,full,previous,attempts,prior or None)
    if result["stop"] or result["reason"] in ("안내 권한 외","행정 안내 범위 외"):
        return protect(design,result)
    state=result.get("context") or {}
    needed=missing(p,design,full,{**prior,**state})
    travel=result["reason"]=="여행 조건 확인"
    if travel and not state.get("weather"):
        for k,label in (("party","취소 사유"),("stay","여행 유형"),("days","취소 시점")):
            if k not in state and label not in needed:
                needed.append(label)
    if not needed and state.get("weather") and result["text"].endswith("?"):
        if prior.get("weather"):
            return handoff(design,result)
        result["pending"]=True
    if needed:
        count=collecting["count"]+1 if collecting else 1
        if count>len(CHECKS)+1 or (collecting and collecting["missing"]==needed and collecting["repeat"]>=1):
            return handoff(design,result)
        ask=needed[:1] if design["follow"]=="한 번에 하나씩" else needed
        if len(ask)==1:
            prompt=CHECKS[ask[0]][3]
        elif set(ask)=={"취소 사유","여행 유형","취소 시점"}:
            prompt="여행을 취소하시는 이유와 출발까지 남은 일수를 알려 주세요. 당일 여행인지 숙박 여행인지도 말씀해 주세요."
        else:
            prompt=" ".join(CHECKS[name][3] for name in ask)
        record=dict(question=full,count=count,missing=needed,
                    repeat=1 if collecting and collecting["missing"]==needed else 0)
        result.update(text=prompt,reason="필수 항목 확인",evidence=[],policyText="",context={**prior,"_collect":record},pending=True)
    text=result["text"]
    if result["policyText"]:
        core=result["policyText"]
        suffix=text.split(core,1)[1] if core in text else ""
        comment="등록된 정책에 따른 안내입니다."
        if result["evidence"] and "국내여행약관" in result["evidence"][0].get("name",""):
            comment="국내 여행 약관에 따라 안내해 드리겠습니다."
        if design["style"]!="근거 우선" and "국내 여행 약관" in comment:
            comment="국내 여행 약관에 따른 기준입니다."
        if design["style"]=="근거 우선":
            text=comment+" "+core
        else:
            text=core
        if design["length"]=="상세하게":
            if design["style"]!="근거 우선" and not core.endswith("?"):
                text+=" "+comment
            if not text.endswith("?"):
                text+=" 다른 조건도 확인해 드릴까요?"
        elif design["length"]=="보통" and design["style"]!="근거 우선" and not core.endswith("?"):
            text+=" "+comment
        text+=suffix
    if design["empathy"] and not collecting and not prior.get("weather") and result["reason"] in ("필수 항목 확인","적용 정책 인용"):
        empathy="많이 걱정되셨겠어요." if re.search("폭설|태풍|취소|피해|불편|고장|오류|환불",question) else "문의해 주셔서 감사합니다."
        if design["style"]=="공감 우선" or result.get("pending"):
            text=empathy+" "+text
        elif text.endswith("?"):
            first,sep,rest=text.partition(". ")
            text=first+sep+empathy+" "+rest if sep else empathy+" "+text
        else:
            text+=" "+empathy
    result["text"]=text
    return protect(design,result)


def handoff(design,result):
    result.update(text=fallback(design),reason="답변 설계 · 직원 확인",evidence=[],policyText="",context=None,stop=True,pending=False)
    return result


def protect(design,result):
    return handoff(design,result) if blocked(design,result["text"]) else result
