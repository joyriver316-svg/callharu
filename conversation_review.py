"""Per-call observations. Keep labels and turn numbers, never copy the transcript."""
import re

def compact(s):
    return re.sub(r"[\s.,!?…·]+","",s or "")


def signal(text,cue):
    if not text or "미인식" in text:return "인식 불확실"
    if re.search(r"해결(이)?(안|못|되지않|안됐|되지못)|해결.{0,5}(않았|아닙|아니에요)|아직도?안돼|여전히안|소용없|그대로예요|납득이?안|안풀렸",text):
        return "미해결 표현"
    if re.search(r"해결(이)?(됐|되었|됐어|했습니다|했어요)|문제(가)?풀렸|이제(는)?잘돼",text) and not re.search(r"해결.{0,5}(나요|까요|지만|아니)|아직|않았|안됐|안되|안돼|못했|불만|다시문제|는데",text):
        return "해결 확인"
    if re.search(r"안심(이)?(돼|됐|되네)|마음이놓|걱정이?풀|화가풀|이제괜찮|이해됐",text) and not re.search(r"안되|안돼|않|지만",text):
        return "완화 표현"
    if not re.search(r"답답하지않|화가?안나|불만(이)?없|불편하지않",text) and re.search(r"답답|짜증|화가나|화나요|왜자꾸|도대체|몇번이나|불만|불편해|말했잖",text):
        return "불만 표현"
    if re.search(r"걱정안|걱정(이)?없|걱정하지않|불안하지않|급하지않",text):return "중립"
    if re.search("걱정|불안|속상|당황|곤란|막막",text):return "걱정 표현"
    if re.search("급해|긴급|빨리|당장",text):return "긴급 표현"
    return cue if cue in ("망설임 가능","강한 강조","조심스러운 표현","불만 표현","걱정 표현","긴급 표현") else "중립"


def empathy(cue,a):
    if cue not in ("걱정 표현","불만 표현","미해결 표현"):return "대상 아님"
    if not a:return "응답 미완료"
    if re.search("어쩔수없|고객님탓|그건고객님|이미말씀드렸|진정하세요",a):return "표현 주의"
    if cue=="걱정 표현":
        match=r"걱정.{0,5}(시겠|셨겠|크셨|되셨|크실|이해)|불안.{0,5}(셨|시겠)|당황.{0,4}(셨|시겠)|마음.{0,4}이해"
    else:
        match=r"(답답|불편|속상|번거).{0,7}(셨|시겠|드려|드렸|끼쳐|이해|실텐)|여러번.{0,9}(죄송|불편)"
    if re.search(match,a):return "상황 공감"
    if re.search("죄송|유감|이해합니다|잘들었습니다|공감합니다",a):return "일반 공감"
    return "공감 보완"


class Tracker:
    def __init__(self):
        self.steps=[]
        self.distress=False
        self.complaint=False
        self.declined=False
        self.outcome="불만 신호 없음"
        self.first=None
        self.active=False
        self.misses=self.repeats=0
        self.action=""
        self.announced=False

    def add(self,question,answer,cue=None,plan="",turn=None,at=None):
        q,a=compact(question),compact(answer)
        state=signal(q,cue)
        if state=="해결 확인" and ("?" in (question or "") or "？" in (question or "")):state="중립"
        previous=self.steps[-1]["cue"] if self.steps else None
        n=len(self.steps)+1
        move="시작" if not previous else "유지" if previous==state else previous+" → "+state
        negative=state in ("불만 표현","걱정 표현","미해결 표현")
        self.misses=self.misses+1 if state=="인식 불확실" else 0
        self.repeats=self.repeats+1 if state in ("불만 표현","미해결 표현") else 0
        if negative:
            self.distress=True
            if state!="걱정 표현":self.complaint=True
            self.outcome="미해결 명시" if state=="미해결 표현" else "해소 미확인"
        elif state=="해결 확인":
            self.complaint=False
            self.announced=False
            self.outcome="고객이 해결 확인"
            self.active=False
        elif state=="완화 표현" and self.distress:
            self.outcome="완화 표현 · 해결 미확인"
        elif self.distress and self.outcome=="고객이 해결 확인" and state!="완화 표현":
            if re.search("다른문의|그런데|추가로",q):self.outcome="새 문의 · 확인 필요"
        decline=bool(re.search(r"연결.{0,5}(말|않|싫|필요없|하지마|안해|안하)|(?:직원|상담원|담당자)말고|연결은?됐",q))
        request=bool(re.search(r"(상담원|담당자|직원|책임자|사람|상담사).{0,9}(연결|통화|바꿔|부탁)|^상담원(이?요)?$|0번상담원",q))
        referral=bool(re.search(r"(담당자|직원|상담원).{0,24}(확인|문의|연결|이관|안내받)",a))
        reason=""
        if decline:
            self.active=False
            self.declined=True
            self.announced=False
        elif request:
            self.declined=False
            reason="고객이 연결 요청"
        elif state!="해결 확인" and not self.declined:
            if self.misses>=2:reason="연속 미인식"
            elif self.repeats>=2:reason="불만·미해결 반복"
            elif re.search("권한 외|협상 한도|숫자 확인 불가",plan or ""):reason="상담 권한·확인 한계"
            elif referral and re.search("어렵|알수없|확인.{0,3}필요|불가|약속드릴수없|판단할수없",a):reason="정책만으로 확답 곤란"
        if reason:
            if self.first is None:
                self.first=dict(index=n,turn=turn,at=at,reason=reason)
            self.active=True
        attempt=bool(re.search("(연결|이관)(을)?(시도|하겠|해드리겠|진행)",a))
        if self.active and attempt:self.announced=True
        if self.active and (attempt or referral) and not self.action:
            self.action=f"{n}번째 응답 · "+("연결 의사 안내" if attempt else "직원 문의 안내")
        grade=empathy(state,a)
        advice=[]
        if grade in ("공감 보완","표현 주의","일반 공감"):advice.append("고객이 겪은 불편이나 걱정을 먼저 짚어 주세요.")
        if decline:advice.append("연결 거절을 존중하고 다른 방법을 안내하세요.")
        elif self.active and not self.announced:advice.append("담당자 연결 의사를 확인하세요." if not request else "연결 가능 여부와 다음 절차를 안내하세요.")
        step=dict(index=n,turn=turn,at=at,cue=state,change=move,empathy=grade,reason=reason,
                  outcome=self.outcome,advice=" ".join(advice),active=self.active)
        step["label"]=f"고객 {n} · "+(move if previous and previous!=state else state)+" · "+self.outcome
        if grade!="대상 아님":step["label"]+=" · "+grade
        if reason:step["label"]+=" · 연결 검토 · "+reason
        elif self.active:step["label"]+=" · 연결 검토 유지"
        elif decline:step["label"]+=" · 연결 거절"
        self.steps.append(step)
        return step

    def report(self):
        eligible=[s for s in self.steps if s["empathy"]!="대상 아님"]
        good=sum(s["empathy"]=="상황 공감" for s in eligible)
        match=f"상황 공감 {good}/{len(eligible)}건" if eligible else "공감 평가 대상 없음"
        hand="연결 권고 없음"
        if self.first:
            f=self.first
            ts=f" ({f['at']:.1f}초)" if isinstance(f["at"],(float,int)) else ""
            hand=f"첫 연결 검토 · 고객 {f['index']}번째 발화{ts} · {f['reason']} / "+(self.action or "연결 안내 미확인")
            if not self.active:hand+=" · 현재 권고 종료"
        return dict(steps=self.steps,first=self.first,open_complaint=self.complaint,active=self.active,outcome=self.outcome,
                    matched=good,eligible=len(eligible),action=self.action,
                    summary=" · ".join((match,self.outcome))+" / "+hand)


def live(call,pace,question,answer,plan):
    if not pace:return
    if not hasattr(call,"_journey"):call._journey=Tracker()
    pace["journey"]=call._journey.add(question,answer,pace.get("cue"),plan)


def audit(call):
    t=Tracker()
    cues=getattr(call,"audit_cues",{})
    for n,q,heard,line,plan in call.audit:
        t.add(heard or q,line,cues.get(n),plan,n)
    return t.report()


def from_turns(turns):
    t=Tracker()
    for i,row in enumerate(turns):
        if not row["role"]:continue
        response=turns[i+1] if i+1<len(turns) and not turns[i+1]["role"] else {}
        a=response.get("text","") if not response.get("cut") else ""
        if row.get("operator") or response.get("operator"):
            if t.active:
                t.action="담당자 참여 확인"
                t.active=False
            continue
        t.add(row["text"],a,row.get("cue"),turn=i+1,at=row.get("at"))
    return t.report()
