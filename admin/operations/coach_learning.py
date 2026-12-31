"""Learn approved conversational patterns, never free-form operator instructions."""
from collections import defaultdict
from difflib import SequenceMatcher
import json
import re
from fastapi import HTTPException, BackgroundTasks
from admin.operations.conversation_review import compact, signal
from core.calls import call_privacy

SCHEMA="""
CREATE TABLE IF NOT EXISTS coach_feedback(
 project INTEGER NOT NULL, revision INTEGER NOT NULL, cid INTEGER NOT NULL, pos INTEGER NOT NULL,
 outcome TEXT NOT NULL, patterns TEXT NOT NULL, similarity INTEGER NOT NULL, review TEXT NOT NULL,
 decision TEXT, reviewer INTEGER, decided TEXT, document INTEGER, PRIMARY KEY(project,cid,pos));
CREATE INDEX IF NOT EXISTS coach_scope ON coach_feedback(project,revision,cid);
"""
UNKNOWN="확인 전"
YES="해결 확인"
NO="미해결"
SAFE={
    "걱정 공감":"많이 걱정되셨겠어요.",
    "불편 공감":"많이 불편하셨겠습니다.",
    "희망일 확인":"희망하시는 납부일을 정해 담당 직원에게 연장 가능 여부를 문의해 주세요.",
    "분할 조건 확인":"희망하시는 납부 횟수를 정해 담당 직원에게 분할 납부가 가능한지 문의해 주세요."
}


def inspect_pair(suggestion,actual,question):
    a,b=compact(suggestion),compact(actual)
    score=round(100*SequenceMatcher(None,a,b,autojunk=False).ratio())
    tags=[]
    if re.search("걱정.{0,4}(되셨|크시|크셨|이해)",b):tags.append("걱정 공감")
    if re.search("(답답|불편|번거).{0,5}(하셨|드려|끼쳐|이해|하실)",b):tags.append("불편 공감")
    if re.search("납부|잔금",compact(question)+b):
        if re.search("희망.{0,8}(날짜|납부일|기한)|언제까지.{0,6}납부",b):tags.append("희망일 확인")
        if re.search("몇(회|번)|납부횟수|분할횟수",b):tags.append("분할 조건 확인")
    risk=""
    if a!=b:
        if re.search(r"\d|퍼센트|만원|원까지|일전|전날|기한은|영업일|백원|천원|당일|무료",b):
            risk="금액·기한 확인"
        elif re.search("승인|허용|예외|가능합니다|가능해요|면제|처리했|확정|해드릴게|환급|무료|환불|취소해|됩니다|규정|약관|보장|불가",b):
            risk="정책·권한 확인"
    if re.search("고객님탓|진정하세요|어쩔수없|이미말씀|[가-힣]하지마세요",b):
        tags=[]
    return score,tags,risk


def response_outcome(text):
    state=signal(compact(text),None)
    if state==YES and not re.search(r"[?？]|됐을|됐는|됐다고|아직|하지만|안됐|안돼|다시|아닌|아니|안풀|않았",text):
        return YES
    if state=="미해결 표현":return NO
    return UNKNOWN


def collect(db,p,cid,turns):
    # Credit only the final operator answer immediately preceding explicit feedback.
    results=[]
    for i,row in enumerate(turns):
        ctx=row.get("coaching")
        if row["role"] or not row.get("operator") or not ctx or row.get("cut"):continue
        if not ctx.get("reply") or not row.get("text") or "미인식" in row["text"]:continue
        score,tags,risk=inspect_pair(ctx["reply"],row["text"],ctx["request"])
        feedback=turns[i+1] if i+1<len(turns) else {}
        outcome=response_outcome(feedback["text"]) if feedback.get("role") else UNKNOWN
        if outcome==YES and any(t["role"] and signal(compact(t["text"]),None) in ("미해결 표현","불만 표현") for t in turns[i+2:]):
            outcome=NO
        if outcome==YES and any(t.get("operator") and not t["role"] for t in turns[i+1:]):
            outcome=UNKNOWN
        results.append((p["id"],p["revision"],cid,i,outcome,json.dumps(tags),score,risk))
    db.executemany("""INSERT OR IGNORE INTO coach_feedback
        (project,revision,cid,pos,outcome,patterns,similarity,review) VALUES(?,?,?,?,?,?,?,?)""",results)


def stats(db,p):
    rows=db.execute("""SELECT f.* FROM coach_feedback f JOIN customer_calls c
        ON f.cid=c.id AND f.project=c.project WHERE f.project=? AND f.revision=?
        ORDER BY f.cid,f.pos""",(p["id"],p["revision"]))
    samples=defaultdict(dict)
    calls={}
    for row in rows:
        cid=row["cid"]
        calls[cid]=row["outcome"]
        if row["review"] or row["outcome"]==UNKNOWN:continue
        for tag in json.loads(row["patterns"]):
            if tag in SAFE:samples[tag][cid]=row["outcome"]
    rules=[]
    for tag,items in samples.items():
        won=sum(x==YES for x in items.values())
        rules.append(dict(tag=tag,phrase=SAFE[tag],won=won,total=len(items),
                          active=won>=2 and won*3>=len(items)*2))
    return dict(total=len(calls),resolved=sum(x==YES for x in calls.values()),
                unknown=sum(x==UNKNOWN for x in calls.values()),rules=rules)


def load(db,p):
    return {r["tag"] for r in stats(db,p)["rules"] if r["active"]}


def adapt(tags,question,line,plan,design):
    """Change only the referral sentence, preserving the policy and caveats."""
    from core.policies import answer_design
    if not tags or "후속 안내" not in plan or "잔금" not in question:return line
    if re.search(r"\d|[한두세네]번|[가-힣]요일|내일|모레|말고|아니|싫어|거절|정정",question):return line
    if "연장" in plan and "희망일 확인" in tags:
        key="희망일 확인"
    elif "대안" in plan and "분할 조건 확인" in tags and re.search("나눠|분할|나누어",question):
        key="분할 조건 확인"
    else:return line
    if "?" in line or "문의해 주세요" not in line:return line
    phrase=SAFE[key]
    if design and design.get("length")=="짧게":
        phrase="원하시는 납부 날짜를 담당 직원에게 말씀해 주세요." if key=="희망일 확인" else "희망 횟수를 정해 직원에게 분할 납부가 가능한지 문의해 주세요."
    old="원하시는 납부일을 정해 담당 직원에게 문의해 주세요." if key=="희망일 확인" else "담당 직원에게 분할 납부가 가능한지 문의해 주세요."
    if old not in line:return line
    candidate=line.replace(old,phrase,1)
    return line if answer_design.blocked(design,candidate) else candidate


def install(app,scan):
    from admin.policies import policy_center as c
    path="/project-options/{pid}/coach-feedback"

    @app.get(path)
    def listing(pid:int):
        with c.connection() as db:
            c.access.require(db,pid,"approver")
            p=c.project(db,pid)
            summary=stats(db,p)
            entries=[]
            for r in db.execute("""SELECT f.*,c.transcript,c.started FROM coach_feedback f JOIN customer_calls c
                    ON f.cid=c.id AND f.project=c.project WHERE f.project=?
                    ORDER BY (f.review!='' AND f.decision IS NULL) DESC,f.cid DESC,f.pos DESC LIMIT 50""",
                    (pid,)):
                t=json.loads(r["transcript"])[r["pos"]]
                entries.append(dict(cid=r["cid"],pos=r["pos"],revision=r["revision"],date=r["started"],
                    suggested=t["coaching"]["reply"],question=t["coaching"]["request"],actual=t["text"],
                    score=r["similarity"],tags=json.loads(r["patterns"]),outcome=r["outcome"],
                    review=r["review"],decision=r["decision"],document=r["document"]))
            pending=db.execute("SELECT count(*) FROM coach_feedback WHERE project=? AND review!='' AND decision IS NULL",(pid,)).fetchone()[0]
            return dict(summary,pending=pending,entries=entries,kinds=c.kinds(db,pid),revision=p["revision"])

    @app.post(path+"/review")
    def decide(pid:int,body:dict,tasks:BackgroundTasks):
        cid,pos=body.get("cid"),body.get("pos")
        choice=body.get("decision")
        if type(cid)!=int or type(pos)!=int or choice not in ("승인","반려"):
            raise HTTPException(422,"검토 항목을 확인하세요.")
        with c.connection(True) as db:
            c.access.require(db,pid,"approver")
            p=c.project(db,pid)
            uid=c.access.identity(db)["id"]
            r=db.execute("""SELECT * FROM coach_feedback WHERE project=? AND cid=? AND pos=?
                AND review!='' AND decision IS NULL""",(pid,cid,pos)).fetchone()
            if not r or body.get("revision")!=p["revision"]:
                raise HTTPException(409,"검토 상태 또는 정책이 바뀌었습니다. 새로고침하세요.")
            did=None
            if choice=="승인":
                import uuid
                kind=body.get("kind")
                text=c.field(body.get("text"),180)
                if kind not in c.kinds(db,pid) or call_privacy.mask(text)!=text or "\n" in text:
                    raise HTTPException(422,"분류와 개인정보 없는 한 줄 정책을 확인하세요.")
                name="상담 개선 "+uuid.uuid4().hex[:12]+".txt"
                clauses=[dict(place="관리자 검토 문구",text=text)]
                did=db.execute("""INSERT INTO documents(project,name,kind,version,original,clauses)
                    VALUES(?,?,?,1,?,?)""",(pid,name,kind,text.encode(),json.dumps(clauses,ensure_ascii=False))).lastrowid
                c.policy_terms.build(db,did,clauses)
                c.access.authored(db,pid,did,"정책 등록",count=1)
                c.apply_document(db,pid,did,dict(active=True,selected=[0]))
                tasks.add_task(scan,pid)
            db.execute("""UPDATE coach_feedback SET decision=?,reviewer=?,document=?,decided=datetime('now','localtime')
                         WHERE project=? AND cid=? AND pos=?""",(choice,uid,did,pid,cid,pos))
            c.access.log(db,pid,"상담 개선 정책 "+choice,did,call=cid,turn=pos)
            return {"ok":True}
