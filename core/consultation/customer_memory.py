"""Customer-side memory. Only the customer's own words and decoded sound enter it."""
import re
from difflib import SequenceMatcher

STRATEGIES={
    "근거 요청":"방금 안내의 근거가 되는 약관이나 적용 조건을 물어보세요.",
    "대안 협상":"원래 목적을 달성할 다른 방법이나 일정 변경 가능성을 물어보세요.",
    "예외 검토":"지금 상황에서 예외 조건이 있는지 정중히 물으세요.",
    "절차 확인":"목표를 이루려면 내가 어디에 어떻게 신청해야 하는지 물어보세요.",
    "증빙 확인":"내가 준비할 증빙이나 확인 자료가 필요한지 물어보세요.",
    "담당자 연결":"담당 직원에게 이 사안을 검토받을 방법을 요청하세요.",
    "최종 확인":"남은 쟁점 하나를 짚어 가능 여부를 최종 확인하세요."
}


def norm(text):
    return re.sub(r"\W","",text)


class Memory:
    def __init__(self,goal=""):
        self.goal=goal
        self.replies=[]
        self.moves=[]
        self.current=""

    def receive(self,call):
        if not self.goal:
            self.goal=call.question
        if call.heard:
            self.replies.append(call.heard[:200])
        if call.confirming or call.numbers.pending:
            self.current="조건 확인"
            return
        last=norm(call.heard)
        repeated=bool(last) and any(SequenceMatcher(None,norm(x),last).ratio()>.76 for x in self.replies[:-1])
        if re.search("어렵|불가|없습|안됩|직원",last):
            order=["대안 협상","증빙 확인","담당자 연결"]
        elif repeated:
            order=["예외 검토","담당자 연결"]
        elif re.search("배상|위약|수수료|퍼센트|공제",last):
            order=["근거 요청","예외 검토","대안 협상"]
        elif re.search("환급|돌려받|납부|내시면|가능",last):
            order=["절차 확인","증빙 확인"]
        else:
            order=["근거 요청","대안 협상"]
        self.current=next((s for s in [*order,*STRATEGIES] if s not in self.moves),"최종 확인")
        from core.consultation.customer_personas import strategy
        self.current=strategy(call,self.current)
        self.moves.append(self.current)

    def negotiate(self,call):
        """Resolve a clear next move locally. Leave ambiguous requests to the model."""
        from core.consultation.customer_personas import probe
        follow=probe(call,self.current)
        if follow and not self.duplicate(call,follow):return follow
        topics=goal_terms(self.goal+" "+call.question)
        if not topics or not call.heard:
            return
        subject=topics[-1]
        if "잔금" in topics and re.search("납부|기한|잔금",call.question+call.heard):
            subject="잔금"
        if subject not in ("잔금","계약금","위약금","결제","취소","환불","환급"):
            return
        past=norm(" ".join([call.question,*call.asked,call.heard]))
        options={
            "근거 요청":("약관|근거",f"{subject} 기준은 약관 어디에서 확인할 수 있을까요?"),
            "증빙 확인":("서류|증빙",f"{subject} 관련해서 어떤 서류를 준비하면 될까요?"),
            "담당자 연결":("연결",f"{subject} 담당자와 직접 통화할 수 있을까요?"),
        }
        if subject=="잔금":
            options["대안 협상"]=("나눠|분할|나누어","그럼 잔금을 나눠 낼 수 있을까요?")
        elif subject=="취소":
            options["대안 협상"]=("일정변경|일정을바꾸","그럼 취소 대신 일정을 바꿀 수 있을까요?")
        if self.current in options:
            mentioned,line=options[self.current]
            if not re.search(mentioned,past) and self.aligned(line) and not self.duplicate(call,line):
                return line

    def prompt(self,call):
        # Bound context for the small local model while retaining the original goal.
        heard=" / ".join(r[:72] for r in self.replies[-3:])
        questions=" / ".join(q[:50] for q in [call.question,*call.asked[-3:]])
        advice=STRATEGIES.get(self.current,'물어본 조건에 직접 답하세요.')
        if self.current=="대안 협상" and "잔금" in self.goal:
            advice="여행 일정은 유지하고 잔금을 나눠 낼 수 있는지 물으세요."
        return (f"내 목표: {self.goal[:100]}\n기존 발화: {questions}\n내가 들은 상담 답변: {heard}\n"
                f"다음 전략: {advice} "
                "앞서 나온 말을 되풀이하거나 새 금액과 날짜를 지어내지 마세요. 조건이나 서류에는 높임말을 붙이지 마세요. 전화로 말하듯 자연스러운 해요체로 20자 내외의 질문만 쓰세요. 목표라는 단어는 쓰지 마세요.")

    def aligned(self,line):
        pattern={"근거 요청":"약관|근거|규정|기준|조건","대안 협상":"대안|변경|조정|다른|대신|방법|연기|나눠|분할|바꾸",
                 "예외 검토":"예외|면제|감면|특별","절차 확인":"신청|접수|절차|어디에|과정",
                 "증빙 확인":"증빙|서류|자료|증명","담당자 연결":"담당|직원|연결"}.get(self.current)
        if self.current=="대안 협상" and re.search("환급 방법|환불 방법",line) and "다른" not in line:
            return False
        return not re.search("제가 원하는 목적지|단어를|포함해|작성해|주어진|제시어",line) and (not pattern or re.search(pattern,line))

    def duplicate(self,call,line):
        return any(SequenceMatcher(None,norm(line),norm(q)).ratio()>.82 for q in [call.question,*call.asked])

    def trace(self):
        return dict(goal=self.goal,strategy=self.current,strategies=list(self.moves),answers=list(self.replies))


def goal_terms(goal):
    return re.findall("폭설|잔금|계약금|위약금|숙박|환급|기한|환불|결제|취소",goal)


def detail(goal,missing):
    # Preserve customer facts when the agent asks for one specific detail.
    patterns={"취소 사유":r"개인 사정|여행사 사정|폭설|태풍",
              "여행 유형":r"숙박 여행|당일 여행",
              "취소 시점":r"(?:하루|이틀|사흘|나흘|닷새|[0-9]+일) *전|전날|출발 당일"}
    for key in missing:
        if key in patterns:
            match=re.search(patterns[key],goal)
            if match:
                return match.group()
    return ""


def polish(line):
    line=re.sub(r" +"," ",line.strip())
    line=re.sub(r"언제까지 (내|납부해)야 할 수 있는지 확인해 주실 수 있나요\??",lambda m:"언제까지 "+("내면" if m[1]=="내" else "납부하면")+" 되는지 알려 주시겠어요?",line)
    line=re.sub(r"^다른 방법으로 (?=잔금을 나눠)", "그럼 ",line)
    line=re.sub(r"요(?:[ ,]*요)+(?:[ ,]*가요)?\?$","요?",line)
    line=re.sub(r"(방법|조건|절차) 궁금한 점이 있어요\?$",lambda m:m[1]+("를" if m[1]=="절차" else "을")+" 알려 주실 수 있나요?",line)
    line=line.replace("위약금을 줄이는 방법 하고 싶습니다만, 어떻게 해야 할까요?", "위약금을 줄일 방법이 있을까요?")
    line=line.replace("계약금 환급 가능합니다 라고 했어요?", "계약금을 환급받을 수 있다는 말씀이신가요?")
    line=line.replace("해 주가요?", "해 주실 수 있나요?").replace("있는가요?", "있나요?")
    line=re.sub(r"^제가 들은 상담 답변에서 약관을 물어보세요[, ]+", "약관상 ",line)
    line=line.replace("적용되는가요?", "적용되나요?")
    line=line.replace("가능할 수 있어요?", "가능한가요?")
    line=line.replace("폭설이 생기면서","폭설로").replace("받는 방법은 어떻게 되나요?", "받으려면 어떻게 해야 하나요?")
    # Use honorifics for people, not for documents, terms or dates.
    line=re.sub(r"(조건|방법|규정|예외|서류|기한|절차|조항|기준|혜택|대안)(이|가|은|는)? *있으시(나요|겠어요)",r"\1\2 있\3",line)
    line=re.sub(r"(조건|방법|규정|예외|서류|기한|절차|조항|기준|혜택|대안)(이|가|은|는)? *있으신가요",r"\1\2 있나요",line)
    line=re.sub(r"(조건|방법|규정|예외|서류|기한|절차|조항|기준|혜택|대안)(이|가|은|는)? *있으시면",r"\1\2 있으면",line)
    line=re.sub(r"(변경|연장|환급|감면|환불)(이|은)? *가능하신가요",r"\1\2 가능한가요",line)
    line=line.replace("폭설이 있었으니","폭설로").replace("폭설이 발생해서","폭설로").replace("취소되다 보니","취소됐는데")
    line=line.replace("약관에 적용되는 조건","약관에서 정한 조건").replace("연장은 어떻게 되나요?", "연장할 수 있나요?")
    line=line.replace("납부 기한 연장할 수", "납부 기한을 연장할 수")
    line=re.sub(r"다른 방법이나 일정 변경이 가능(?:할까요|한가요)[?]","일정을 바꾸는 방법도 있을까요?",line)
    line=re.sub(r"어떤 조건이 필요한지 물까[?]","어떤 조건이 필요한가요?",line)
    line=re.sub(r"주실 *수요[?]","주실 수 있나요?",line)
    line=re.sub(r"^제가 원하는 숙박을","숙박 여행을",line)
    line=line.replace("국내여행간 제외하고 ","").replace("다른 방법으로 목적 달성","다른 방법으로 해결")
    line=line.replace("에 대해 궁금한 점이 있어요?", "에 대해 알려 주실 수 있나요?")
    line=line.replace("제가 원하는 숙박을 위해","숙박 여행을 출발").replace("연장에 대해 어떻게 됩니까?","연장이 가능한가요?")
    line=line.replace("다음 조건을 알려","앞서 말씀하신 기준의 근거를 알려")
    line=line.replace("취소할 때 위약금을 줄이기 위해 어떤 조건이 필요한가요?", "취소하면 위약금을 줄일 수 있나요?")
    line=line.replace("폭설에 취소했어요","폭설로 취소됐어요").replace("폭설으로 취소했어요","폭설로 취소됐어요")
    line=line.replace("숙박 여행에 취소했어요","숙박 여행입니다").replace("당일 여행에 취소했어요","당일 여행입니다")
    line=line.replace("일정 변경 가능한가요","일정 변경이 가능한가요").replace("위약금 줄이기 위해","위약금을 줄이기 위해")
    line=line.replace("주실수 있","주실 수 있").replace("해줄 수","해 주실 수")
    line=line.replace("환급 받기","환급").replace("환급에 대한","환급에 관한")
    for a,b in (("폭설으로","폭설로"),("태풍로","태풍으로"),("필요합니다가요","필요한가요"),
                ("필요합니다요","필요한가요"),("필요하나요","필요한가요"),("요요?","요?"),
                ("내가 ","제가 "),("나는 ","저는 "),("위약금 줄이기","위약금을 줄이는 방법"),
                ("계약금 환급 받기","계약금 환급"),("연장 협의","연장"),("가능한가요요","가능한가요"),
                ("알려주세요?","알려 주실 수 있나요?"),("확인해 주세요?","확인해 주실 수 있나요?")):
        line=line.replace(a,b)
    line=re.sub(r"줄이는 방법 *(?:했는데|하는데|하고 싶은데)", "줄이고 싶은데",line)
    line=line.replace("일정 변경 가능할까요", "일정 변경이 가능할까요").replace("연장에 대해 어떻게 됩니까?", "연장이 가능한가요?")
    line=re.sub(r"(환급|방법|연장|협의) 어떻게 되나요",r"\1은 어떻게 되나요",line)
    line=re.sub(r"(환급|신청|연장) 관련하여",r"\1과 관련해",line)
    line=re.sub(r"어떤 위약금이 줄어들 수 있|위약금이 줄어들 수 있","위약금을 줄일 수 있",line)
    line=line.replace("약관 조건을 알려줄 수","약관에서 정한 조건을 알려 주실 수")
    line=line.replace("알려줄 수","알려 주실 수").replace("폭설이 있어서","폭설로")
    line=line.replace("취소되었다고 들었어요,","취소됐다고 들었는데,")
    if re.search(r"요[ ,]*요|요가요|요나요|요까요|(?:알려주세요|해주세요|주실래요)[ ,]+[가-힣]|([가-힣]{2,})[ ,]*\1[ ,]*\1",line):
        return ""
    return line
