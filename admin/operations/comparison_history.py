"""Completed comparison calls. Identity comes from the authenticated session only."""
import json
from datetime import date
import re
from fastapi import HTTPException
from core.calls import call_privacy
from admin.monitoring import diagnosis

SCHEMA="""
CREATE TABLE IF NOT EXISTS comparison_calls(
 id INTEGER PRIMARY KEY, project INTEGER NOT NULL, operator INTEGER NOT NULL,
 ticket TEXT NOT NULL, round INTEGER NOT NULL, batch TEXT NOT NULL, engine TEXT NOT NULL,
 category TEXT NOT NULL, revision INTEGER NOT NULL, question TEXT NOT NULL, conditions TEXT NOT NULL,
 dialogue TEXT NOT NULL, created TEXT DEFAULT(datetime('now','localtime')),
 UNIQUE(project,operator,ticket,round,engine));
CREATE INDEX IF NOT EXISTS comparison_history ON comparison_calls(project,operator,category,id);
"""

SCHEMA+=diagnosis.SCHEMA

def scope(db,pid):
    from admin.policies import policy_center as c
    return c.project(db,pid),c.access.identity(db)["id"]

def check(db,p,uid,test,engine):
    if not isinstance(test,dict) or test.get("kind") not in ("new","repeat"):
        raise HTTPException(422,"테스트 방식을 확인하세요.")
    ticket,n,batch=(test.get(k) for k in ("id","prior","batch"))
    fields=test.get("fields")
    if (not isinstance(ticket,str) or not re.fullmatch(r"TX-[A-F0-9]{8,32}",ticket)
        or type(n)!=int or n<0 or n>1000000 or bool(n)!=(test["kind"]=="repeat")
        or not isinstance(batch,str) or not re.fullmatch("[0-9a-f]{32}",batch)
        or not isinstance(fields,dict) or len(fields)>12 or any(not re.fullmatch("[a-zA-Z]{1,32}",k)
        or not isinstance(v,str) or len(v)>80 for k,v in fields.items())):
        raise HTTPException(422,"상담 번호와 테스트 조건을 확인하세요.")
    rows=db.execute("""SELECT round,batch,engine,category FROM comparison_calls
        WHERE project=? AND operator=? AND ticket=? ORDER BY round DESC LIMIT 4""",
        (p["id"],uid,ticket)).fetchall()
    latest=rows[0]["round"] if rows else 0
    sibling=latest==n+1 and rows[0]["batch"]==batch and not any(r["round"]==latest and r["engine"]==engine for r in rows)
    if (rows and rows[0]["category"]!=p["category"]) or (latest!=n and not sibling):
        raise HTTPException(409,"다른 상담이 먼저 저장되었습니다. 재문의 목록을 다시 열어 주세요.")

def prepare(pid,test,engine):
    from admin.policies import policy_center as c
    with c.connection() as db:
        p,uid=scope(db,pid)
        check(db,p,uid,test,engine)
    return dict(ticket=test["id"],prior=test["prior"],engine=engine)

def safe_fields(fields):
    result=call_privacy.scrub(fields)
    for key,value in fields.items():
        if key in ("departure","visit") and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",value):
            try:result[key]=date.fromisoformat(value).isoformat()
            except ValueError:pass
        if key in ("amount","deposit") and re.fullmatch("[0-9]{1,9}",value) and int(value)<=100000000:
            result[key]=value
    return result

def save(cfg,test,engine,turns):
    from admin.policies import policy_center as c
    pid=cfg["projectId"]
    with c.connection(True) as db:
        p,uid=scope(db,pid)
        check(db,p,uid,test,engine)
        def dump(value):
            return json.dumps(call_privacy.scrub(value),ensure_ascii=False)
        db.execute("""INSERT INTO comparison_calls(project,operator,ticket,round,batch,engine,
            category,revision,question,conditions,dialogue) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (pid,uid,test["id"],test["prior"]+1,test["batch"],engine,p["category"],cfg["revision"],
             call_privacy.mask(cfg["question"]),json.dumps(safe_fields(test["fields"]),ensure_ascii=False),dump(turns)))
    return dict(id=test["id"],n=test["prior"]+1)

def capture(t):
    return dict(applied=t.get("applied",[]),persona=t.get("persona"),phase=t.get("phase"),patterns=t.get("patterns"),outcome=t.get("outcome"),terminal=t.get("terminal",False),comparison=t.get("comparison"),role=t["role"],text=t["text"],heard=t.get("input_used",""),plan=t.get("plan",""),
                pace=t.get("pace"),raw_asr=t.get("raw_asr",t.get("input_asr")),feedback=t.get("feedback"),floor=t.get("floor"),
                opening_ms=t.get("opening_ms"),synthesis_ready_ms=t.get("synthesis_ready_ms"),
                first_ms=t.get("first_ms"),ms=t.get("ms"),generation_ms=t.get("generation_ms"),asr=t.get("heard"),
                moves=t.get("negotiation",{}).get("strategies",[]))

def restore(call,ref):
    from admin.policies import policy_center as c
    if not isinstance(ref,dict) or type(ref.get("prior"))!=int or not 1<=ref["prior"]<=1000000 or not isinstance(ref.get("ticket"),str) or ref.get("engine") not in ("local","hybrid","auto","openai"):
        raise HTTPException(422,"재문의 정보를 확인하세요.")
    pid=call.p["id"]
    with c.connection() as db:
        p,uid=scope(db,pid)
        args=(pid,uid,p["category"],ref["ticket"])
        rows=db.execute("""SELECT round,revision,engine,question,dialogue FROM comparison_calls
            WHERE project=? AND operator=? AND category=? AND ticket=? AND round BETWEEN ? AND ?
            ORDER BY round,(engine=?) DESC,id""",(*args,max(1,ref["prior"]-4),ref["prior"],ref["engine"])).fetchall()
        first=db.execute("""SELECT question FROM comparison_calls WHERE project=? AND operator=? AND category=?
            AND ticket=? ORDER BY id LIMIT 1""",args).fetchone()
    if not rows or rows[-1]["round"]!=ref["prior"] or not first:
        raise HTTPException(404,"이전 상담을 찾을 수 없습니다.")
    call.memory.goal=first[0]
    # Replay one dialogue per round, using current policy and only the customer's public speech.
    last=0
    for row in rows:
        if row["round"]==last:continue
        last=row["round"]
        question=""
        for t in json.loads(row["dialogue"]):
            if t.get("terminal"):continue
            if t["role"]:
                question=t["text"]
                call.asked.append(question)
                for move in t["moves"]:
                    if move not in call.memory.moves:call.memory.moves.append(move)
            elif question:
                call.coach_previous=(question,t["text"],row["revision"])
                call.memory.replies.append(t["text"][:200])
                result=call.advisor.reply(c.answer,call.p,call.refs,t["heard"] or question,
                                          call.previous,call.attempts,call.travel_context)
                if row["revision"]==call.p["revision"] and call.advisor.history:
                    old=call.advisor.history[-1]
                    call.advisor.history[-1]=(old[0],old[1],t["text"])
                call.travel_context=result.get("context")
                call.previous=result["policyText"]
                call.attempts+=int(result["pressure"])
                question=""
    call.asked=call.asked[-12:]
    call.memory.replies=call.memory.replies[-8:]
    call.memory.current="재문의"

def next_question(rows):
    rows=[t for t in rows if not t.get("terminal")]
    from admin.operations.advisor import intent
    spoken=[t["text"] for t in rows if t["role"]]
    prior=" ".join(spoken)
    used={intent(re.sub(r"\s+","",q)) for q in spoken}
    answer=rows[-1]["text"]
    if not spoken:return "지난 상담에 이어서 다시 문의드려요."
    if answer.endswith(("?","？")):return "지난번에 문의드린 건으로 다시 연락드렸어요. "+spoken[0][:85]
    if "잔금" in prior and "연장" not in used:return "지난번에 안내받은 납부 기한을 조금 연장할 수 있을까요?"
    if "폭설" in prior and "증빙" not in used:return "지난번에 말씀드린 폭설 피해를 확인하려면 어떤 증빙이 필요한가요?"
    choices=[("근거","지난번 안내의 근거가 되는 약관을 알려 주실 수 있을까요?"),
             ("대안","지난번에 말씀하신 방법 외에 다른 대안은 없을까요?"),
             ("절차","그럼 지난번에 문의한 건은 어디에 신청하면 되나요?"),
             ("증빙","그 건을 다시 검토받으려면 어떤 서류가 필요한가요?")]
    if re.search("직원|어렵|불가",answer):choices=choices[1:]+choices[:1]
    return next((q for k,q in choices if k not in used),"지난 상담 내용에 대해 담당자와 통화할 수 있을까요?")

def listing(pid:int):
    from admin.policies import policy_center as c
    with c.connection() as db:
        p,uid=scope(db,pid)
        rows=db.execute("""WITH latest AS (
           SELECT ticket,max(round) AS n FROM comparison_calls WHERE project=? AND operator=? AND category=? GROUP BY ticket)
           SELECT t.* FROM comparison_calls t JOIN latest l ON t.ticket=l.ticket AND t.round=l.n
           WHERE t.project=? AND t.operator=? AND t.category=? ORDER BY t.id DESC""",(pid,uid,p["category"])*2)
        out={}
        for r in rows:
            turns=json.loads(r["dialogue"])
            if r["ticket"] not in out:
                out[r["ticket"]]=dict(id=r["ticket"],n=r["round"],question=r["question"],original=r["question"],
                    fields=json.loads(r["conditions"]),answers=[],created=r["created"],revision=r["revision"],
                    persona=turns[0].get("persona"),phase=turns[0].get("phase"),followup=next_question(turns))
            final=turns[-1].get("outcome")
            last=next(t for t in reversed(turns) if not t.get("terminal"))
            out[r["ticket"]]["answers"].append(r["engine"]+" · "+(final["action"]+" · " if final else "")+last["text"])
        return list(out.values())

def transcript(pid:int,ticket:str):
    from admin.policies import policy_center as c
    with c.connection() as db:
        p,uid=scope(db,pid)
        rows=db.execute("""SELECT round,engine,revision,created,dialogue FROM comparison_calls
            WHERE project=? AND operator=? AND category=? AND ticket=? ORDER BY round DESC,id""",
            (pid,uid,p["category"],ticket))
        return [dict(dict(r),dialogue=json.loads(r["dialogue"])) for r in rows]

def install(app):
    diagnosis.install(app)
    app.get("/project-options/{pid}/test-history")(listing)
    app.get("/project-options/{pid}/test-history/{ticket}")(transcript)
