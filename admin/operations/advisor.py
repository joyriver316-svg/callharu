"""Per-call agent state. Never use the caller's private goal or strategy labels."""
import re
from core.policies import answer_design as design

def intent(q):
    for name,pattern in (
        ("증빙","증빙|서류|자료|준비물|증명"),
        ("근거","기준은어디에서확인|근거|약관|규정|적용조건|다음조건|그조건|어떤조건|해당조건|위조건|몇쪽|몇조"),
        ("절차","신청|환급방법|환불방법|절차|접수|과정|어디에|어떻게해야"),
        ("담당자","담당자|책임자|연결|직원"),
        ("연장","연장|미룰|늦게|미루|늦춰|늦출|늦추"),
        ("예외","예외|특별|면제|줄이|감면|깎|줄일"),
        ("대안","대안|변경|나눠|분할|나누어|다른방법|대신|조정|방법"),
        ("재안내","다시말|다시들|다시안내|못들")):
        if re.search(pattern,q):
            return name
    return "문의"


class Advisor:
    def __init__(self):
        self.history=[]
        self.guides=set()
        self.core=""
        self.refs=[]
        self.topic=""
        self.state=None

    def reply(self,answer,p,refs,heard,previous,attempts,context):
        q=design.compact(heard)
        kind=intent(q)
        fresh=re.search("다른질문|새예약|다른여행|다른예약|다른건|별개|해외|국외|주차|입원|질병|출발후|인원미달|다른사람",q)
        topic=next((key for key,pat in (("재해","폭설|태풍|천재지변|자연재해|기상악화|악천후|눈이많이|많은눈|눈때문|눈이와서"),("잔금","잔금|남은금액"),("계약금","계약금|예약금"),("취소","취소|위약금|배상|환급|환불"),("결제","카드|계좌이체")) if re.search(pat,q)),"")
        if self.topic=="재해" and re.search("개인사정|변심|여행사사정|정정|아니라|아니고|아닙|아닌|말고|제사정",q) and "취소가아니" not in q:
            fresh=True
        if re.search("(?:폭설|태풍|천재지변)(?:이|가|때문이|때문은)?(?:아니|아닌|아닙|말고)",q):
            topic="취소"
            fresh=True
        if not fresh and self.topic=="재해" and topic in ("계약금","취소") and not re.search("개인|사정|변심",q):
            topic="재해"
        if fresh or (topic and self.topic and topic!=self.topic and not (context or {}).get("_collect")):
            self.core,self.refs,self.state,self.topic="",[],None,""
            self.history.clear()
            previous,context="",None
        if topic:
            self.topic=topic
        prior=context
        if self.state and not (context or {}).get("_collect") and not topic:
            prior=None
            if self.state and re.search("그럼|그러면|대신|바꾸면|다시",q) and re.search("전날|이틀전|하루전|사흘전|[0-9]일전|당일여행|숙박",q):
                prior=self.state
                heard="취소 "+heard
        if not prior and self.state and topic=="취소":
            prior=self.state
        if self.topic=="재해" and (self.state or {}).get("weather") and not prior:
            prior=self.state
        result=answer(p,refs,heard,previous,attempts,prior)
        protected=result["stop"] or result["reason"] in ("안내 권한 외","행정 안내 범위 외")
        if not protected and not result.get("pending") and re.search(r"(납부일|기한)을(측|즉)나요",q):
            result.update(text="납부 기한을 다시 안내해 드릴까요, 아니면 기한 연장을 원하시나요?",policyText="",reason="인식 재확인",pending=True,evidence=[])
            return result
        core=result["policyText"]
        # A payment-method clause is not evidence for a requested discount.
        if (not protected and not result.get("pending") and self.topic=="잔금"
                and re.search("추가할인|할인받|할인해|할인적용",q)
                and not re.search("할인|감면|면제",core)):
            result.update(text="이 안내만으로는 잔금 할인 여부를 확인할 수 없습니다. 담당 직원에게 적용 조건을 문의해 주세요.",
                          reason="할인 근거 부족",policyText="",evidence=[])
            result=design.protect(p.get("design"),result)
            self.history.append((heard,kind,result["text"]))
            return result
        # Bare follow-ups must not switch to a loosely matched document fragment.
        if self.core and not protected and not topic and kind in ("근거","절차","증빙","대안","담당자","예외") and not result.get("pending") and not re.search(r"\d|하루|이틀|사흘|당일|입금|할인|예약|결제|수수료|변경수수료|결항|영업|영수증|진단서",q):
            if re.search("다음각호|다음조건|각호의",core) or re.fullmatch(r"(?:그|다음|이|해당|어떤|관련|앞서말씀하신)?(?:조건|약관|근거|규정).*",q):
                core=""
        new=bool(core and self.core!=core)
        follow=bool(self.core and not new and q and (kind!="문의" or core) and
                    not re.search(r"\d|퍼센트|하루|이틀|사흘|당일|새로|정정|아니라|언제|얼마|며칠|취소시점",q))
        if not protected and self.topic=="잔금" and self.core and re.search("나눠|나누어|분할|조정",q) and "약정에 따라 카드" in core:
            core=""
            kind="대안"
            new=False
            follow=True
        if result.get("pending") and not (kind!="문의" and self.topic=="재해" and not re.search("개인|사정|숙박|당일",q)):
            follow=False
        if not protected and new:
            self.core,self.refs=core,result["evidence"]
            state=result.get("context") or {}
            self.state={k:state[k] for k in ("party","stay","days","weather") if k in state} or None
            if not result.get("fromDesigner") and self.topic=="잔금" and kind=="연장" and "출발 전날" in core and "계약금은 계약할 때" not in core:
                result["text"]="잔금은 출발 전날까지 내시면 됩니다. 기한을 늦출 수 있는지는 담당 직원이 확인해야 합니다."
        elif not protected and (follow or (core and not new)) and kind!="재안내" and not (context or {}).get("_collect"):
            self.continue_reply(result,kind, q)
        if not protected and self.history and not result.get("pending") and result["text"] in [t[2] for t in self.history] and kind!="재안내":
            result.update(text="추가로 확인된 기준이 없어 여기서 확답드리기 어렵습니다. 담당 직원에게 문의해 주세요.",stop=True,reason="반복 문의 · 직원 확인",policyText="",evidence=[])
        if self.guides:
            from admin.operations import supervisor
            supervisor.apply(self.guides,heard,result,p)
        result=design.protect(p.get("design"),result)
        self.history.append((heard,kind,result["text"]))
        return result

    def continue_reply(self,result,kind,q):
        ref=self.refs[0] if self.refs else {}
        page=re.match(r"\d+쪽",ref.get("place",""))
        source="국내여행약관" if "국내여행약관" in ref.get("name","") else "등록된 정책 문서"
        location=source+(" "+page[0] if page else "")
        lines={
            "근거":f"말씀드린 내용은 {location}에서 확인하실 수 있습니다.",
            "증빙":"해당 조항만으로는 필수 서류를 확인하기 어렵습니다. 제출 전에 담당 직원에게 필요한 서류를 확인해 주세요.",
            "절차":"이 조항만으로는 신청 방법을 알기 어렵습니다. 담당 직원에게 접수처를 확인해 주세요.",
            "연장":"기한을 넘겨도 된다고 말씀드리기는 어렵습니다. 원하시는 납부일을 정해 담당 직원에게 문의해 주세요.",
            "예외":"예외로 처리할 수 있는지는 담당 직원이 사유를 검토해야 합니다. 제가 바로 승인해 드리기는 어렵습니다.",
            "대안":"다른 조건으로 변경할 수 있는지는 담당 직원이 예약 내용을 확인해야 합니다.",
            "담당자":"이 통화에서는 직원 연결이 어렵습니다. 상담하실 때 앞서 말씀하신 요청 사항을 전달해 주세요."
        }
        if self.topic=="잔금":
            lines["절차"]="납부 기한을 연장하고 싶으시면 담당 직원에게 희망 납부일과 연장 사유를 말씀해 주세요."
            if re.search("신청할곳|신청할것|어디|접수처",q):
                lines["절차"]="이 조항에서는 연장 신청처를 확인하기 어렵습니다. 담당 직원에게 희망 납부일을 말씀하시고 접수 방법을 확인해 주세요."
            lines["대안"]="결제 방법을 바꾸고 싶으시면 약관에 나온 납부 방법을 안내해 드릴까요?"
            if "조정" in q:
                lines["대안"]="납부 날짜를 바꾸고 싶으신가요, 아니면 잔금을 나눠 내고 싶으신가요?"
            if re.search("나눠|나누어|분할",q):
                lines["대안"]="잔금을 나눠 낼 수 있는지는 이 조항만으로 알 수 없습니다. 담당 직원에게 분할 납부가 가능한지 문의해 주세요."
        if self.topic=="취소" and "여행" in self.core:
            lines["대안"]="취소 대신 일정을 바꾸는 방법도 문의하실 수 있습니다. 변경이 가능한지는 예약 내용을 확인해야 합니다."
        if self.topic=="재해" and "폭설" in "".join(t[0] for t in self.history):
            if "계약금을 돌려받" in self.core and "계약금을 돌려받" in result["policyText"]:
                lines["문의"]="말씀하신 폭설로 여행을 진행할 수 없어 취소된 경우라면 환급 대상은 계약금입니다. 실제 환급 처리는 담당 직원에게 확인해 주세요."
            lines["증빙"]="폭설로 여행이 취소됐다는 안내를 받으셨다면 그 내용을 보관해 주세요. 필수 서류는 담당 직원에게 확인해 주세요."
        text=lines.get(kind,lines["근거"])
        if kind=="근거" and self.topic=="잔금" and "연장" in q:
            text=f"{location}은 납부 기한에 대한 근거입니다. 이 조항만으로 연장 가능 여부를 판단할 수는 없습니다."
        if text in [t[2] for t in self.history]:
            text="같은 기준에서 추가로 안내드릴 내용은 없습니다. 다른 조건으로 문의하시려면 달라진 점을 알려 주세요."
        result.update(text=text,reason="이전 답변 후속 안내 · "+kind,context=None,pending=False,evidence=self.refs if location in text or kind=="문의" and kind in lines else [],policyText="")
