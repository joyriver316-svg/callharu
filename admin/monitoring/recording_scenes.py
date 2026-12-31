"""Construct bounded practice scenarios without ingesting transcripts or filenames."""
from admin.monitoring import case_lab as lab
import re

# label, policy family, caller objective, prompt coverage, response coverage, coaching
SCENES={
 "gate":("출차 장애","gate","차단기가 열리지 않는다고 알리고 현장 도움을 요청하세요.","차단기|출차|출구","호출|비상벨|버튼","먼저 정지와 안전거리 확보를 안내한 뒤 비상 호출 버튼을 안내하세요."),
 "hours":("운영 시간","hours","주차장 이용 가능 시간을 물어보세요.","시간|몇시|주말|새벽|야간|이용|일요일","24시간|이십사시간|스물네시간","주말을 포함한 연중무휴 24시간 운영을 명확히 말하세요."),
 "double":("중복 결제","refund","주차비가 두 번 결제되어 중복분 환불을 요청하세요.","두번|중복|이중","두번|중복|이중|결제내역","중복 결제 여부를 확인할 절차를 설명하고 반환은 확답하지 마세요."),
 "over":("과다 청구·환불","refund","주차비가 과다 청구되어 환불 절차를 물어보세요.","과다|환불|돌려|더나왔","인증|위임|결제자|검토","과다 청구 건의 결제자 확인과 검토 절차를 순서대로 안내하세요."),
 "missing":("할인 누락","discount","매장 할인 누락에 대한 차액 처리 절차를 물으세요.","할인|차액|무료주차","증빙|영수증","할인 검토에 필요한 영수증과 앱 제출 방법을 안내하세요."),
 "lost":("영수증 분실","discount","영수증을 분실해 대신 제출할 자료를 문의하세요.","분실|잃|영수증.{0,5}없","인정여부|담당자|검토|확인이필요","대체 증빙 인정 여부는 담당자 검토가 필요하다고 설명하세요."),
 "upload":("영수증 제출 방법","discount","할인을 위해 영수증을 어디에 제출하는지 물으세요.","영수증|증빙|사진","앱.{0,20}(첨부|제출|등록|올리|보내|업로드)","할인 문의를 위해 주차 앱에 영수증을 첨부하는 방법을 안내하세요.")
}
CONTEXT={"paid":"정산 완료","weekend":"주말","night":"새벽","photo":"영수증 사진 보유","manager":"담당자 요청",
         "urgent":"신속 처리 요구","extra":"추가 보상 요구","app":"앱 이용 곤란","again":"재문의"}

def validate(c):
    def number(x,low,high):
        return type(x) is int and low<=x<=high
    if (not isinstance(c,dict) or set(c)!={"file","part","topic","tags","amount","count","gaps"}
        or not isinstance(c["topic"],str) or c["topic"] not in SCENES
        or not number(c["file"],1,10000) or not number(c["part"],1,400) or not number(c["count"],1,400)
        or not number(c["amount"],0,1000000)
        or not isinstance(c["tags"],list) or len(c["tags"])>len(CONTEXT)
        or any(not isinstance(t,str) or t not in CONTEXT for t in c["tags"])
        or len(set(c["tags"]))!=len(c["tags"])
        or c["gaps"] is not None and (not isinstance(c["gaps"],list) or len(c["gaps"])>2 or
            any(not number(x,0,0 if c["topic"]=="hours" else 1) for x in c["gaps"]))):
        raise ValueError("녹음에서 추출한 조건을 다시 확인하세요.")
    return c

def setup(scene,p):
    c=validate(scene)
    label,family,*_=SCENES[c["topic"]]
    # No identity or proof is inferred from a spoken claim.
    f=dict(verified=family=="discount",proof=False,amount=c["amount"])
    code=lab.decide(family,f,p)
    s=dict(scenario=family,policy=p,code=code,label=lab.RULES[code][0],form=f,
           prior=int("again" in c["tags"]),previous="",recording=c)
    s["reason"]=lab.guidance(s)
    return s

def configuration(s,tips):
    c=s["recording"]
    goal=SCENES[c["topic"]][2]
    facts=[CONTEXT[k] for k in c["tags"]]
    if c["amount"]:
        facts.insert(0,str(c["amount"])+"원")
    goal+=" 상황은 "+", ".join(facts)+"." if facts else ""
    if c["count"]>1:
        goal+=" 재질문 시 첫 답변에서 부족한 점을 물으세요."
    action=s["reason"]+" 정책 외 예외나 보상은 확답하지 마세요. "+" ".join(tips)
    if s["scenario"]=="hours":
        action+=" 운영 시간만 답하고 요금은 언급하지 마세요."
    if s["scenario"]=="discount":
        action+=" 주차 앱 할인 문의에 영수증을 첨부하도록 안내하고 다른 접수처를 만들지 마세요."
    return dict(scenario=s["scenario"],limit=1,context="",
                business=dict(goal=goal+" 짧은 질문 한 문장만.",action=action+" 60자 이내로 답하세요.",replay=True))


REQUIRED={
    "hours":[("운영 시간","시간|매일|연중무휴|종일")],
    "gate":[("차량 정지","정지|멈|안전거리|간격"),("현장 지원","호출|비상벨|현장|직원|출동")],
    "discount":[("구매 증빙","영수증|증빙|구매내역"),("제출 방법","첨부|제출|앱|등록|보내")],
    "refund":[("결제자 확인","인증|본인확인|결제자확인"),("검토 절차","검토|신청|담당자|이의|접수")]
}

def off_policy(family,pairs,norm):
    patterns={"hours":"요금|비용|무료|유료|할인","discount":"주민센터|동사무소|구청|시청|할인신청메뉴|팩스|이메일"}
    return [i for i in pairs if family in patterns and re.search(patterns[family],norm(i))]
