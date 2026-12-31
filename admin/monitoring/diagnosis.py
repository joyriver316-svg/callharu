"""Project-scoped consultation diagnostics. No transcript or model call leaves the server."""
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re

from fastapi import HTTPException
from fastapi.responses import FileResponse

from core.consultation.customer_personas import LABELS
from admin.operations.practice_train import MOVES

SCHEMA = """
CREATE TABLE IF NOT EXISTS diagnosis_measurements(
 call_id INTEGER PRIMARY KEY REFERENCES comparison_calls(id) ON DELETE CASCADE,
 series TEXT NOT NULL, cycle INTEGER NOT NULL, metrics TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS diagnosis_history ON comparison_calls(project,created,id);
"""
# Match a topic in the request and check it against individual published clauses,
# never a whole document's bag of words. Advice is a checklist, not a policy decision.
TOPICS = {
    "납부 기한 연장": (r"(?:잔금|납부|결제|기한|입금|납기).{0,16}(?:연장|미루|미뤄|미룰|늦춰|늦게|늦출|유예|연기)|(?:연기|연장).{0,7}납부",
                  "연장 가능 사유, 신청 기한, 희망 납부일, 승인 담당자와 결과 안내 방법"),
    "분할 납부": (r"분할(?:납|결제|입금)|나눠(?:서)?(?:내|낼|납|결제|입금)|나누어(?:내|납)|할부|잔금.{0,10}분할",
               "대상 상품, 허용 횟수, 회차별 기한, 결제 수단과 신청 절차"),
    "추가 할인·감면": (r"할인|감면|깎아|깎을|면제|할인권", "적용 대상, 중복 가능 여부, 한도, 증빙과 예외 승인 절차"),
    "기상 악화 취소": (r"(?:폭설|태풍|결항|천재지변|기상악화|악천후).{0,35}(?:취소|해제|환불|반환|배상)|(?:취소|환불).{0,20}(?:폭설|태풍|기상악화|결항)",
                "취소 주체, 운항·운행 중단 증빙, 대체 일정, 환불 기준과 접수 경로"),
    "취소·환불": (r"위약금|환불|환급|취소수수료|중복결제|이중결제", "신청 주체, 취소 시점, 수수료 계산 근거, 환급 기한과 증빙"),
    "예약 변경": (r"(?:예약|진료|시술|일정).{0,12}(?:변경|연기|취소|바꾸|미룰)", "변경 가능 시점, 예약금 처리, 본인 확인과 직원 인계 조건"),
    "주차장 출차 장애": (r"차단기|출차.{0,8}(?:불가|안돼|안되|오류)|차량번호.{0,8}인식", "현장 확인 방법, 출차 장애 접수처, 정산 확인과 긴급 인계 기준"),
    "운영 시간·휴무": (r"(?:영업|운영|진료|접수|마감)시간|휴무|휴진|몇시(?:에|까지)?(?:열|닫|시작|끝|하나요)", "요일별 운영 시간, 공휴일 예외, 접수 마감과 시간 외 안내"),
    "예약금·계약금": (r"(?:예약금|계약금).{0,12}(?:언제|얼마|납부|반환|입금|결제|취소)", "금액 산정, 납부 시점, 취소 시 반환 조건과 확인 절차"),
    "결제·정산 오류": (r"(?:정산|결제).{0,8}(?:오류|실패|안돼|안되)|과다청구|이중결제|중복결제", "오류 확인에 필요한 정보, 정산 취소 권한과 재결제 절차"),
    "증빙·서류 발급": (r"(?:진단서|영수증|증명서|확인서|증빙).{0,12}(?:발급|필요|수령|제출)|필요한?서류", "발급 대상, 준비 서류, 본인·대리인 확인 범위와 수령 경로"),
    "담당자 연결": (r"(?:담당자|직원|상담원|사람|책임자).{0,12}(?:통화|연결|바꿔|콜백)|콜백|다시전화",
               "연결 가능 시간, 연결 불가 시 대안, 회신 접수 절차와 개인정보 최소 수집 범위"),
}
ACTION = re.compile("가능|불가|허용|금지|제한|접수|신청|승인|경우|요청|기한|이내|이전|까지|대상|채널|거절|않|해야|한다|없다|센터|시간|%|퍼센트")
NAMES = set(MOVES)


def norm(text):
    return re.sub(r"\s+", "", str(text or ""))


def topics(text):
    q=norm(text)
    keys=[key for key,(pattern,_) in TOPICS.items() if re.search(pattern,q)]
    if "기상 악화 취소" in keys and "취소·환불" in keys:
        keys.remove("취소·환불")
    return keys


def coverage(db,pid):
    found={}
    rows=db.execute("SELECT id,clauses,selected FROM documents WHERE project=? AND state='적용 중' ORDER BY id DESC",(pid,))
    for r in rows:
        clauses=json.loads(r["clauses"])
        for i in json.loads(r["selected"]):
            line=norm(clauses[i]["text"])
            if not ACTION.search(line):continue
            for key in topics(line):found.setdefault(key,r["id"])
            if len(found)==len(TOPICS):return found
    return found


def signature(db,p):
    # Isolated local voice trials are usable only with the project and version tested.
    h=hashlib.sha256(json.dumps([p[k] for k in ("id","company","projectName","category","revision")]).encode())
    for r in db.execute("SELECT id,version,clauses,selected FROM documents WHERE project=? AND state='적용 중' ORDER BY id",(p["id"],)):
        h.update(json.dumps(list(r)).encode())
    return h.hexdigest()


def signals(turns, review=None):
    """Derive possible causes using only customer requests before the terminal decision."""
    review=review or {}
    caller=" ".join(t.get("text","") for t in turns if t.get("role") and not t.get("terminal"))
    agent=" ".join(t.get("text","") for t in turns if not t.get("role") and not t.get("terminal"))
    tags=[v.get("tag","") for item in review.get("items",[]) for v in item.get("findings",[])]
    issues=[]
    if "미인식" in caller or any("인식" in x for x in tags):issues.append("음성 인식 확인")
    for a,b in zip(turns,turns[1:]):
        rec=norm(b.get("input_used") or b.get("heard"))
        if not rec:continue
        spoken=norm(a.get("text"))
        if ("국내여행약관" in spoken and "쪽" in spoken and "약관" not in rec
                or a.get("role") and any(w in spoken and w not in rec for w in ("폭설","환불","위약금","계약금","할인","분할"))):
            issues.append("음성 인식 확인")
            break
    if review.get("unanswered"):issues.append("답변 없이 종료")
    if any(re.search("불일치|처리 완료 단정|모순",x) for x in tags):issues.append("정책 답변 점검")
    if any(re.search("질문 누락|재질문",x) for x in tags):issues.append("요청 누락·재질문")
    if "권한 외" in " ".join(t.get("plan","") for t in turns):issues.append("상담 권한 제한")
    if "담당자 연결" in topics(caller) and not re.search("연결.{0,4}(?:말고|원하지|필요없)",norm(caller)):issues.append("직접 상담 요청")
    if re.search("담당|직원|확인이필요|별도확인",norm(agent)):issues.append("직원 확인 필요")
    if (review.get("journey") or {}).get("open_complaint"):issues.append("불만 지속")
    matched=topics(caller)
    if "담당자 연결" in matched and "직접 상담 요청" not in issues:matched.remove("담당자 연결")
    return dict(topics=matched,signals=list(dict.fromkeys(issues)))


def request_style(turns):
    """Classify expressed needs, never infer personality from the speaker's voice."""
    text=norm(" ".join(t.get("text","") for t in turns if t.get("role")))
    if "담당자 연결" in topics(text) and not re.search("연결.{0,4}(?:말고|원하지|필요없)",text):return "human"
    if re.search("화가|불만|답답|짜증|불편|속상|항의|너무걱정",text):return "upset"
    if re.search("근거|약관|어떤규정|몇쪽|몇조|증명",text):return "proof"
    if "추가 할인·감면" in topics(text):return "benefit"
    if re.search("언제|얼마|어떻게|어디|몇시|기한|방법|문의|알려|요금",text):return "rational"
    return "other"


def clean_metrics(data):
    def fail():raise HTTPException(422,"측정 항목을 확인하세요.")
    if not isinstance(data,dict):fail()
    result={}
    score=data.get("quality")
    if score is not None and (type(score)!=int or not 0<=score<=100):fail()
    result["quality"]=score
    gaps=data.get("gaps",[])
    if not isinstance(gaps,list) or len(gaps)>64 or any(type(n)!=int or not -60000<=n<=720000 for n in gaps):fail()
    result["gaps"]=gaps
    for key in ("policy","transfer"):
        v=data.get(key)
        if v is not None and type(v)!=bool:fail()
        result[key]=v
    needs=data.get("needs",[])
    if not isinstance(needs,list) or len(needs)>12 or any(not isinstance(x,str) or x not in NAMES for x in needs):fail()
    result["needs"]=sorted(set(needs))
    return result


def practice(turns,metrics):
    verdict=(turns[-1].get("outcome") or {}).get("action")
    persona=turns[0].get("persona")
    phase=turns[0].get("phase")
    if (persona not in LABELS or phase not in ("before","after") or not turns[-1].get("terminal")
            or verdict not in ("해결 수용","담당자 연결 요청")):return None
    accepted=verdict=="해결 수용"
    used=sorted({key for t in turns for key in t.get("applied",[]) if key in NAMES})
    return dict(phase=phase,persona=persona,**metrics,**signals(turns),used=used,
                satisfied=accepted,solved=accepted and metrics["policy"] is True and metrics["transfer"] is None)


def record(db,pid,uid,body):
    key=body.get("series")
    n=body.get("cycle")
    rid=body.get("id")
    number=body.get("number")
    if (not isinstance(key,str) or not re.fullmatch("[a-f0-9]{32}",key) or type(n)!=int or not 1<=n<=10
            or not isinstance(rid,str) or type(number)!=int or number not in (1,2)):
        raise HTTPException(422,"유형별 시험 정보를 확인하세요.")
    row=db.execute("""SELECT id,dialogue FROM comparison_calls
        WHERE project=? AND operator=? AND ticket=? AND round=? AND engine='auto'""",(pid,uid,rid,number)).fetchone()
    if not row:raise HTTPException(404,"완료된 시험을 찾을 수 없습니다.")
    turns=json.loads(row["dialogue"])
    data=clean_metrics(body)
    if not practice(turns,data):raise HTTPException(422,"유형별 시험만 저장할 수 있습니다.")
    if body.get("targeted") is not True:raise HTTPException(422,"재훈련 시험만 진단할 수 있습니다.")
    data["targeted"]=True
    db.execute("INSERT INTO diagnosis_measurements(call_id,series,cycle,metrics) VALUES(?,?,?,?) ON CONFLICT(call_id) DO NOTHING",
               (row["id"],key,n,json.dumps(data)))
    saved=db.execute("SELECT series,cycle FROM diagnosis_measurements WHERE call_id=?",(row["id"],)).fetchone()
    if saved["series"]!=key or saved["cycle"]!=n:
        raise HTTPException(409,"다른 비교 회차에 등록된 통화입니다.")
    return {"saved":True}

def key_for(*parts):
    return hashlib.sha256(json.dumps(parts,separators=(",",":")).encode()).hexdigest()[:24]


def archive_path(db,p,root):
    return Path(root).parent/"diagnostic_runs"/(signature(db,p)+".json")


def archive_rows(samples):
    """Convert an isolated paired experiment to non-identifying per-call measurements."""
    out=[]
    for raw in samples:
        first,*rest=raw["turns"]
        head={"persona":raw["persona"],"phase":raw["phase"],**first}
        item=practice([head,*rest],clean_metrics(dict(raw["audit"],quality=raw["quality"],gaps=raw["gaps"])))
        if not item or item["phase"]!=raw["phase"] or item["persona"]!=raw["persona"]:
            raise ValueError("고객 유형과 비교 단계를 확인하세요.")
        out.append(dict(item,created=raw["created"],cycle=raw["cycle"],prior=raw["prior"],
                        question=key_for(raw["question"]),series=key_for("offline",raw["series"]),source="isolated"))
    return out


def pair_samples(items):
    # Pair exact first questions within a run, project, policy version, persona and round.
    pairs=defaultdict(list)
    for a in items:
        key=(a["series"],a["cycle"],a["revision"],a["persona"],a["prior"],a["question"])
        pairs[key].append(a)
    valid=[]
    for group in pairs.values():
        if len(group)==2 and {a["phase"] for a in group}=={"before","after"}:
            for a in group:
                a.pop("question",None)
                valid.append(a)
    return valid


def summarize(db,p,since,root):
    pid=p["id"]
    found=coverage(db,pid)
    operational=[]
    for r in db.execute("""SELECT id,revision,started,state,transcript,review FROM customer_calls
              WHERE project=? AND started>=? ORDER BY started DESC LIMIT 2001""",(pid,since)):
        closed=r["state"] in ("처리 완료","AI 안내 완료")
        turns=json.loads(r["transcript"])
        operational.append(dict(persona=request_style(turns),id=r["id"],revision=r["revision"],created=r["started"],state=r["state"],
                                 closed=closed,**signals(turns,json.loads(r["review"] or "null"))))
    trials=[]
    for r in db.execute("""SELECT k.id,k.operator,k.revision,k.dialogue,k.created,k.round,
        m.series,m.cycle,m.metrics FROM comparison_calls k JOIN diagnosis_measurements m ON m.call_id=k.id
        WHERE k.project=? AND k.created>=? ORDER BY k.id DESC LIMIT 2001""",(pid,since)):
        turns=json.loads(r["dialogue"])
        metrics=json.loads(r["metrics"])
        if not metrics.pop("targeted",False):continue
        item=practice(turns,metrics)
        if item:
            opening=next((t["text"] for t in turns if t["role"]),"")
            trials.append(dict(item,series=key_for(pid,r["operator"],r["series"]),created=r["created"],
                          prior=r["round"]-1,cycle=r["cycle"],question=key_for(opening),source="lab",revision=r["revision"]))
    limited=len(operational)>2000 or len(trials)>2000
    trials=trials[:2000]
    path=archive_path(db,p,root)
    problem=False
    if path.is_file():
        try:
            archive=json.loads(path.read_text("utf8"))
            if archive.get("signature")!=signature(db,p):raise ValueError()
            imported=[]
            for a in archive["rows"]:
                if a["created"]>=since:
                    imported.append(dict(a,revision=p["revision"],source="isolated"))
            pair_samples([dict(a) for a in imported])  # validate grouping before combining with live data
            trials.extend(imported)
        except (ValueError,TypeError,KeyError,OSError,AttributeError):
            problem=True
    paired=pair_samples(trials)
    return dict(id=pid,label=p["label"],revision=p["revision"],company=p["company"],name=p["projectName"],
                found=found,calls=operational[:2000],tests=paired,skipped=len(trials)-len(paired),
                limited=limited,archiveError=problem)


def install(app):
    from admin.policies import policy_center as c

    @app.get("/diagnosis")
    def page():
        return FileResponse(Path(__file__).with_name("diagnosis.html"),headers={"Cache-Control":"no-store"})

    @app.get("/diagnosis.js")
    def script():
        return FileResponse(Path(__file__).with_name("diagnosis.js"),headers={"Cache-Control":"no-store"},media_type="text/javascript")

    @app.get("/project-options/{pid}/diagnosis")
    def view(pid:int,days:int=30,company:bool=False):
        if days not in (7,30,90,365):raise HTTPException(422,"조회 기간을 확인하세요.")
        since=(datetime.now()-timedelta(days=days-1)).strftime("%Y-%m-%d")
        with c.connection() as db:
            c.access.require(db,pid,"editor","approver")
            p=c.project(db,pid)
            projects=[p]
            if company:
                for r in db.execute("SELECT id FROM projects WHERE company=? AND id!=? AND id NOT IN (SELECT project FROM trash) ORDER BY id",(p["company"],pid)):
                    if c.access.role(db,r[0]) in ("owner","editor","approver"):projects.append(c.project(db,r[0]))
            return dict(projects=[summarize(db,x,since,c.DB) for x in projects],
                        advice={k:v[1] for k,v in TOPICS.items()},since=since)

    @app.post("/project-options/{pid}/diagnosis")
    def measure(pid:int,body:dict):
        with c.connection(True) as db:
            c.project(db,pid)
            return record(db,pid,c.access.identity(db)["id"],body)
