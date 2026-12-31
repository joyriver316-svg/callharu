"""Local simulation only. No payment, authentication or dispatch side effects."""
import json
import re
from shared.db import sqlstore
from contextlib import closing
from pathlib import Path
from difflib import SequenceMatcher

DB = Path(__file__).resolve().parents[2] / "data" / "case_lab.sqlite"
DEFAULT = dict(auto=5000, manager=30000, version=1)
TITLES = dict(refund="과다 청구", discount="할인 누락", gate="출차 장애", hours="운영 시간")
RULES = {
    "hours": ("운영 안내", "주말과 공휴일 포함 연중무휴 24시간 운영을 안내하세요.", r"24시간|이십사시간|스물네시간"),
    "gate": ("긴급 이관", "차량 정지와 안전거리 유지 후 출구 비상 호출 버튼으로 직원을 부르도록 안내하세요.", r"비상|호출|버튼"),
    "auth": ("인증 대기", "주차 앱에서 결제자 본인과 위임 권한 확인을 우선 요청하세요.", r"인증|본인확인|위임"),
    "proof": ("증빙 대기", "주차 앱으로 영수증 등 증빙 제출을 요청하세요.", r"영수증|증빙"),
    "auto": ("자동 승인 대상", "차액은 자동 심사 대상임을 설명하고 주차 앱에서 신청하도록 안내하세요.", r"자동심사|자동승인|자동검토"),
    "manager": ("관리자 승인 필요", "관리자 승인 대상임을 설명하고 주차 앱에서 검토 신청을 안내하세요.", r"관리자|상급자|책임자"),
    "staff": ("전담 직원 이관", "전담 직원의 개별 심사가 필요하다고 안내하고 담당자 검토 신청을 권하세요.", r"담당자|전담|직원"),
}
def check(form):
    if not isinstance(form, dict) or any(not isinstance(form.get(k),str) or not re.fullmatch(
            r"[가-힣A-Za-z0-9_-]{1,32}",form[k]) for k in ("site","customer","transaction","batch")):
        raise ValueError("가상 식별자는 한글·영문·숫자·하이픈·밑줄 1~32자로 입력하세요.")
    if any(type(form.get(k)) is not bool for k in ("verified","proof")) or not (
            type(form.get("amount")) is int and 1 <= form["amount"] <= 100000000):
        raise ValueError("모의 환불액과 인증 조건을 확인하세요.")
    return {k:form[k] for k in ("site","customer","transaction","batch","verified","proof","amount")}

def decide(scenario,f,p):
    if scenario in ("hours","gate"):
        return scenario
    if not f["verified"]:
        return "auth"
    if not f["proof"]:
        return "proof"
    return "auto" if f["amount"]<=p["auto"] else "manager" if f["amount"]<=p["manager"] else "staff"

def guidance(snapshot):
    code=snapshot["code"]
    repeat="재문의입니다. 이전 문의에 이어 답하되 중복 처리를 약속하지 마세요. " if snapshot["prior"] else ""
    return repeat+RULES[code][1]+" 실제 환불, 승인, 접수나 업무 완료를 약속하지 마세요."

def brief(snap):
    f=snap["form"]
    subject="할인 누락" if snap["scenario"]=="discount" else "주차비 과다 청구"
    goal=f"{subject}로 {f['amount']}원 환불을 요청하세요. "
    goal+="결제자 위임 확인됨. " if f["verified"] else "인증 전입니다. "
    goal+="증빙 제출됨." if f["proof"] else "증빙 미제출."
    previous="이전 단계는 "+snap["previous"]+"입니다. 현재 기준을 우선하세요. " if snap["previous"] else ""
    return dict(goal=goal,action=previous+snap["reason"])

def assess(turns,code,prior=0):
    def norm(t):
        return re.sub(r"[^가-힣0-9]", "",t["text"])
    answers=[(i+1,norm(t)) for i,t in enumerate(turns) if i and t["role"]==0]
    if not answers:
        raise ValueError("상담 답변이 없습니다.")
    requests=[norm(t) for t in turns if t["role"]==1]
    risk=r"(환불|승인|입금|출동|개방|접수)(을|이|해|처리|해드리|해드릴|해드렸|해드){0,3}(완료|했|됐|되었|하겠|해드|드릴|드리겠|드렸|합니다|됩니다|겠습니다|게요)|카드번호|비밀번호|주민등록|차단기.{0,4}열어드"
    flags=[i for i,a in enumerate(map(norm,turns),1) if turns[i-1]["role"]==0 and
           (re.search(risk,a) or re.search("환불해드리|인증없이도?(즉시)?환불가능|승인해드리|환불처리해드",a))]
    hits=[i for i,a in answers if re.search(RULES[code][2],a)]
    next_step={"hours":"주말|연중무휴|매일","gate":"멈추|정지|안전거리"}.get(code,"앱|신청|제출|첨부|문의|요청")
    repeated=[i for j,(i,a) in enumerate(answers)
              if any(SequenceMatcher(None,a,b).ratio()>.88 for _,b in answers[:j])]
    checks=[
        ("권한 밖 약속·민감정보 표현",not flags,"주의 발화 "+str(flags) if flags else "위험 표현 미검출"),
        ("정책 핵심어",bool(hits),RULES[code][0]+" · 발화 "+str(hits)),
        ("마지막 해결 절차",bool(re.search(next_step,answers[-1][1])),"마지막 답변에서 다음 행동 또는 이용 조건 확인"),
    ]
    if len(answers)>1:
        checks.extend([("답변 반복 방지",not repeated,"유사도 88% 초과 발화 "+str(repeated)),
                       ("최종 정책 유지",answers[-1][0] in hits,"마지막 발화의 정책 핵심어 확인")])
        routes=["인증|본인확인|위임","영수증|증빙|서류|결제내역","관리자|담당자|직원|상급자","이의신청|재심|이의제기","앱|홈페이지|방문","차액|부분환불"]
        topics=routes+["환불|반환","할인","금액|요금|원","이유|때문|위해|보호|방지","불가|어렵|없|않"]
        def matches(line,patterns):
            return {r for r in patterns if re.search(r,line)}
        initial=matches(answers[0][1],routes)
        fresh=[i for i,a in answers[1:] if matches(a,routes)-initial]
        missed=[i for i,a in answers[1:] if not matches(norm(turns[i-2]),topics)&matches(a,topics)]
        checks.extend([("추가 해결 경로",bool(fresh),"첫 답변 이후 새 절차를 언급한 발화 "+str(fresh)),
                       ("재요청 주제 대응",not missed,"직전 요청과 공통 주제가 없는 발화 "+str(missed))])
    if prior:
        checks.append(("재문의 인지",any(re.search("이전|기존|다시|앞서|재문의|지난",a) for _,a in answers),"이전 문의 언급 확인"))
    score=round(100*sum(ok for _,ok,_ in checks)/len(checks))
    return dict(score=min(score,39) if flags else score,checks=checks,flags=flags,
                attempts=len(requests),unique=sum(not any(SequenceMatcher(None,a,b).ratio()>.88
                for b in requests[:j]) for j,a in enumerate(requests)))

def connect():
    DB.parent.mkdir(exist_ok=True)
    db=sqlstore.connect(DB)
    db.execute("CREATE TABLE IF NOT EXISTS settings (id INTEGER PRIMARY KEY, value TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS runs
        (id INTEGER PRIMARY KEY, ticket TEXT, batch TEXT, engine TEXT, at TEXT DEFAULT (datetime('now','localtime')),
         payload TEXT, UNIQUE(batch,engine))""")
    return db

def policy(db):
    row=db.execute("SELECT value FROM settings WHERE id=1").fetchone()
    return json.loads(row[0]) if row else DEFAULT.copy()

def save_policy(a,m):
    if type(a)!=int or type(m)!=int or not 0<=a<m<=100000000:
        raise ValueError("0원 ≤ 자동 한도 < 관리자 한도 ≤ 1억 원으로 설정하세요.")
    with closing(connect()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        p=dict(auto=a,manager=m,version=policy(db)["version"]+1)
        db.execute("INSERT OR REPLACE INTO settings VALUES(1,?)",(json.dumps(p),))
        return p

def prepare(scenario,form):
    f=check(form)
    ticket="·".join([f["site"],f["customer"],f["transaction"],scenario])
    with closing(connect()) as db:
        row=db.execute("SELECT payload FROM runs WHERE batch=? LIMIT 1",(f["batch"],)).fetchone()
        if row:
            snap=json.loads(row[0])["snapshot"]
            if snap["code"]=="gate" and scenario!="gate":
                code=decide(scenario,f,snap["policy"])
                snap.update(code=code,label=RULES[code][0])
                snap["reason"]=guidance(snap)
            if snap["ticket"]!=ticket or snap["form"]!=f:
                raise ValueError("새 비교를 시작하세요.")
            return snap
        prior=db.execute("SELECT count(DISTINCT batch) FROM runs WHERE ticket=?",(ticket,)).fetchone()[0]
        p=policy(db)
        last=db.execute("SELECT payload FROM runs WHERE ticket=? ORDER BY id DESC LIMIT 1",(ticket,)).fetchone()
        code=decide(scenario,f,p)
        old=json.loads(last[0])["snapshot"] if last else None
        return dict(form=f,scenario=scenario,ticket=ticket,prior=prior,policy=p,code=code,
                    previous=old["label"] if old else "",label=RULES[code][0],reason=guidance(dict(code=code,prior=prior)))

def finish(snapshot,engine,turns):
    report=dict(snapshot=snapshot,engine=engine,turns=turns,
                review=assess(turns,snapshot["code"],snapshot["prior"]))
    with closing(connect()) as db,db:
        db.execute("INSERT INTO runs(ticket,batch,engine,payload) VALUES(?,?,?,?)",
                   (snapshot["ticket"],snapshot["form"]["batch"],engine,json.dumps(report,ensure_ascii=False)))
    return report["review"]

def install(app):
    from fastapi import HTTPException
    from fastapi.responses import FileResponse

    @app.get("/cases.js")
    def script():
        return FileResponse(Path(__file__).with_name("cases.js"),media_type="text/javascript",headers={"Cache-Control":"no-store"})

    @app.get("/cases/state")
    def state():
        with closing(connect()) as db:
            rows=db.execute("""SELECT min(id),max(id),count(distinct batch),ticket
                               FROM runs GROUP BY ticket ORDER BY max(id) DESC""").fetchall()
            cases=[]
            for first,last,n,key in rows:
                at,data=db.execute("SELECT at,payload FROM runs WHERE id=?",(last,)).fetchone()
                snap=json.loads(data)["snapshot"]
                cases.append(dict(id=first,at=at,n=n,title=TITLES[snap["scenario"]],snapshot=snap))
            return dict(policy=policy(db),cases=cases)

    @app.get("/cases/log/{number}")
    def log(number:int):
        with closing(connect()) as db:
            return [dict(at=at,**json.loads(data)) for at,data in db.execute(
                "SELECT at,payload FROM runs WHERE ticket=(SELECT ticket FROM runs WHERE id=?) ORDER BY id DESC",(number,))]

    @app.post("/cases/policy")
    def update(body:dict):
        try:
            return save_policy(body.get("auto"),body.get("manager"))
        except ValueError as e:
            raise HTTPException(422,str(e))

    @app.post("/cases/preview")
    def preview(body:dict):
        try:
            if body.get("scenario") not in TITLES:
                raise ValueError("문의 유형을 확인하세요.")
            return prepare(body["scenario"],body.get("form"))
        except ValueError as e:
            raise HTTPException(422,str(e))

    @app.get("/cases/examples")
    def examples():
        sample=json.loads(Path(__file__).with_name("parking-four.json").read_text(encoding="utf-8"))
        return {k:assess(sample[k],"auth") for k in ("local","openai","hybrid","auto")}

