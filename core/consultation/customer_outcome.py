"""Customer-side decisions from the caller's own goal and recognized speech."""
import re

ACCEPT="해결 수용"
MORE="추가 협상"
STAFF="담당자 연결 요청"


def judge(question, heard, remaining, repeated=False):
    q,a=(re.sub(r"[^가-힣0-9%]","",x) for x in (question,heard))
    # A referral, qualified exception or an unrelated number cannot settle the request.
    blocked=re.search("어렵|모르|미인식|없습|안됩|불가|미확인|직원|상담원|담당자|확인해야|별도확인|확인이필요|해드릴까요|되지않|할까요|시겠어요|시겠습니까|인가요|맞나요",a)
    def done(pattern):
        return not blocked and re.search(pattern,a)
    if re.search("담당자|직원연결|상담원",q):
        return STAFF,"직접 상담을 원함"
    if re.search("연장|미룰|늦|분할|나눠|나누|감면|예외|변경|취소해|환불해|신청해",q):
        reason="예외 적용이나 실제 처리는 확인되지 않음"
    elif re.search("약관|몇쪽|근거",q):
        if done(r"(약관|규정|문서).{0,10}([0-9일이삼사오육칠팔구십]+쪽|제.+조)"):
            return ACCEPT,"요청한 근거 위치를 확인함"
        reason="요청한 근거가 불분명함"
    elif re.search("언제|기한|며칠|납부일|날짜",q):
        subject=next((s for s in ("잔금","계약금","환불","예약","납부") if s in q),"")
        dated=subject and done(subject+r".{0,19}(전날|계약체결시|계약할때|당일|[0-9]+일(까지|전|이내))")
        # In Korean the direct reply may omit the noun already supplied by the caller.
        implicit=(subject=="잔금" and done(r"^(?:문의해주셔서감사합니다|네)?출발전날까지(?:내시면|납부하시면)됩니다"))
        if (dated or implicit) and not re.search("얼마|금액|환불|취소",q):
            return ACCEPT,"질문한 납부 시점을 확인함"
        reason="요청한 날짜나 조건을 확인하지 못함"
    elif re.search("어디|위치|주소",q):
        if done(r"(주차장|매장|접수처|창구|사무실).{0,18}(층|출구|맞은편|번지|옆에)") and not re.search("연락|신청|환불",q):
            return ACCEPT,"문의한 위치를 확인함"
        reason="방문 위치가 분명하지 않음"
    elif re.search("영업시간|운영시간|몇시",q):
        if done(r"(오전|오후|[0-9]+시).{0,12}(까지|부터|운영|마감)") and not re.search("휴일|주말",q):
            return ACCEPT,"운영 시간을 확인함"
        reason="해당 조건의 운영 시간을 확인하지 못함"
    elif re.search("얼마|금액|몇퍼센트",q):
        topic=next((s for s in ("계약금","잔금","위약금","요금","환불") if s in q),"")
        if topic and done(topic+r".{0,14}([0-9]+|[한일이삼사오육칠팔구십백천만]+)(원|퍼센트|%)") and not re.search("언제|추가로|그리고",q):
            return ACCEPT,"문의한 금액이나 비율을 들음"
        reason="금액이나 비율을 확인하지 못함"
    else:
        reason="요청과 답변의 일치 여부가 불확실함"
    if repeated or remaining<=0:
        return STAFF,"같은 안내가 반복됨" if repeated else reason+" · 추가 질문 한도 도달"
    return MORE,reason


def transfer_unavailable(heard):
    return bool(re.search("연결.{0,8}(어렵|불가|할수없|안됩|되지않)",heard.replace(" ","")))


def acknowledge_transfer(heard,reply):
    q=re.sub(r"\s","",heard)
    if (re.search(r"(?:담당자|상담원|직원)(?:와|과|에게|로|분과)?(?:직접)?(?:통화하고싶|연결해주세요|연결해줘|연결부탁)",q)
            and not re.search(r"싶지|말아|말고|아니|필요없|취소",q)
            and not re.search(r"연결|이관",reply)):
        return "담당자와 통화를 원하시는군요. "+reply
    return reply


def evaluate(call):
    from difflib import SequenceMatcher
    previous=call.memory.replies
    heard=call.heard.replace(" ","")
    repeated=bool(heard and previous and call.count>1 and
                  SequenceMatcher(None,heard,previous[-1].replace(" ","")).ratio()>.88)
    question=call.question if call.count==1 or not call.asked else call.asked[-1]
    action,reason=judge(question,heard,call.limit+1-call.count,repeated)
    # An answer to a secondary question does not settle an outstanding exception.
    if action==ACCEPT and call.count>1 and re.search("연장|미룰|늦|분할|감면|예외|환불해",call.question):
        action=MORE if call.count<=call.limit else STAFF
        reason="처음 요청한 예외 처리가 확인되지 않음"
    from core.consultation.customer_personas import assess
    action,reason=assess(call,action,reason,repeated)
    call.verdict=dict(action=action,reason=reason)
    if action==MORE:return
    call.plan="고객 판단 · "+action
    call.evidence=[]
    call.ending=True
    call.memory.current=action
    if action==ACCEPT:
        return "네, 궁금한 점이 해결됐어요. 감사합니다."
    if getattr(call,"persona","")=="human":
        if transfer_unavailable(heard):
            call.transfer_explained=True
            return "그럼 제가 직접 담당자에게 문의할게요."
        return "네, 그럼 직접 연결이 가능할까요?"
    return "그럼 담당자와 직접 통화할 수 있을까요?"


def finish(call):
    from core.policies import answer_design as design
    action=call.verdict["action"]
    call.plan="모의 상담 종료"
    call.evidence=[]
    call.result="모의 상담 · "+action
    closing=call.p["profile"].get("closing") or "문의해 주셔서 감사합니다."
    if action==STAFF and not getattr(call,"transfer_explained",False):
        closing="이 모의 통화에서는 담당자에게 직접 연결할 수 없습니다. "+closing
    return design.fallback(call.p["design"]) if design.blocked(call.p.get("design"),closing) else closing
