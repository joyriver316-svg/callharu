"""Simulation-only caller preferences. Never read the advisor's script or policies."""
import re

LABELS={"rational":"합리형","benefit":"혜택 추구형","proof":"근거 확인형","upset":"불만 표출형","human":"담당자 요청형"}


def opening(kind,line):
    if kind=="human":
        return line.rstrip("?.")+"? 담당자와 직접 통화하고 싶어요."
    lead={"upset":"너무 걱정되고 답답해요. ","benefit":"비용이 부담돼요. ","proof":"정확한 기준이 궁금해요. "}.get(kind,"")
    return lead+line if len(lead+line)<=120 else line


def assess(call,action,reason,repeated):
    from core.consultation.customer_outcome import MORE, STAFF, ACCEPT, judge
    kind=getattr(call,"persona","rational")
    if kind=="rational":return action,reason
    if kind=="human":return STAFF,"직접 상담이 목표 · 실제 연결은 별도 확인"
    initial=call.question
    replies=call.persona_replies
    replies.append(call.heard)
    heard=" ".join(replies)
    a=re.sub(r"\s","",heard)
    answered=any(judge(initial,r,0)[0]==ACCEPT for r in replies)
    if kind=="proof":
        if answered and re.search(r"(약관|문서|규정).{0,12}([0-9일이삼사오육칠팔구십]+쪽|제.+조)",a):
            return ACCEPT,"문의 답변과 근거 위치를 모두 확인함"
        reason="원래 질문의 답변과 약관 위치가 모두 필요함"
    elif kind=="upset":
        if answered and re.search("걱정되셨|걱정이크시|불편하셨|불편을드|답답하셨|죄송|속상하셨",a):
            return ACCEPT,"공감 표현과 구체적인 답변을 모두 들음"
        reason="불편에 대한 공감과 구체적인 안내가 필요함"
    else:
        # Only count an explicit, applicable benefit. A potential concession is not a settlement.
        if (answered and re.search(r"(할인|감면|면제).{0,10}(적용됩니다|받으실수있습니다)",a)
                and not re.search("어렵|불가|직원|별도확인|않|제외|조건|경우|없습",a)):
            return ACCEPT,"원래 문의와 적용 가능한 혜택을 확인함"
        reason="확정된 비용 절감 조건을 듣지 못함"
    if repeated or call.count>call.limit or re.search("담당자|상담원",initial):
        return STAFF,reason+" · "+("반복 안내" if repeated else "직접 검토 필요")
    return MORE,reason


def strategy(call,default):
    kind=getattr(call,"persona","rational")
    if not getattr(call,"verdict",None) or call.verdict["action"]!="추가 협상":return default
    order={"proof":["근거 요청","절차 확인"],"benefit":["혜택 협상","대안 협상"],"upset":["불만 재설명","절차 확인"]}.get(kind,[])
    return next((s for s in order if s not in call.memory.moves),default)


def probe(call,move):
    topic=next((s for s in ("잔금","계약금","위약금","환불","예약","요금","할인") if s in call.question),"")
    if move=="혜택 협상":
        return (topic+" 관련해서 " if topic else "")+"추가로 할인받을 방법이 있을까요?"
    if move=="불만 재설명":
        return "계속 걱정되는데, "+(topic+" 관련해서 " if topic else "")+"제가 어떻게 하면 될까요?"
    if move=="근거 요청" and getattr(call,"persona","")=="proof":
        return (topic+" " if topic else "")+"기준은 약관 어디에서 확인할 수 있을까요?"
