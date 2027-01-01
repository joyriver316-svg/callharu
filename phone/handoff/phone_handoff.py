"""Asterisk 22 AudioSocket -> FastAGI continuation, keyed by a per-call UUID."""
import asyncio
import re
import time
import uuid
from shared.db import sqlstore
from fastapi import HTTPException

SCHEMA="""
CREATE TABLE IF NOT EXISTS line_options(project INTEGER PRIMARY KEY, company TEXT NOT NULL,
 extension TEXT UNIQUE, target TEXT NOT NULL, trunk TEXT NOT NULL, capacity INTEGER NOT NULL,
 revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS phone_handoffs(call_id INTEGER PRIMARY KEY,reason TEXT NOT NULL,
 status TEXT NOT NULL,created INTEGER NOT NULL,revision INTEGER NOT NULL);
"""
LIMIT=4
OUTCOMES={"ANSWER":"담당자 응답","BUSY":"통화 중","NOANSWER":"무응답","CANCEL":"연결 전 종료",
          "CHANUNAVAIL":"담당자 회선 사용 불가","CONGESTION":"회선 혼잡","INVALIDARGS":"연결 설정 오류",
          "FAILED":"연결 실패","DONTCALL":"연결 거절","TORTURE":"연결 거절"}
def options(db,p):
    row=db.execute("SELECT * FROM line_options WHERE project=? AND company=?",(p["id"],p["company"])).fetchone()
    if not row:return dict(extension=str(7000+p["id"]),target="",trunk="",capacity=3,revision=0)
    return {k:row[k] for k in ("extension","target","trunk","capacity","revision")}

def update(db,p,body):
    old=options(db,p)
    data=body.get("line",old)
    if not isinstance(data,dict) or data.get("revision")!=old["revision"]:
        raise HTTPException(409,"전화 설정이 바뀌었습니다. 다시 열어 주세요.")
    ext,target,trunk,cap=(data.get(k) for k in ("extension","target","trunk","capacity"))
    if not all(isinstance(x,str) for x in (ext,target,trunk)) or not re.fullmatch("[0-9]{3,15}",ext):
        raise HTTPException(422,"수신 내선 또는 착신 번호는 숫자 3~15자리로 입력하세요.")
    if (target and not re.fullmatch("[0-9]{2,15}",target)) or target==ext or (trunk and
            (not target or not re.fullmatch("[a-zA-Z0-9_-]{1,48}",trunk))):
        raise HTTPException(422,"담당자 번호와 PJSIP 트렁크를 확인하세요. 수신 번호로 다시 연결할 수 없습니다.")
    if type(cap)!=int or not 1<=cap<=LIMIT:raise HTTPException(422,"동시 상담 한도를 확인하세요.")
    try:
        db.execute("""INSERT INTO line_options VALUES(?,?,?,?,?,?,1) ON CONFLICT(project) DO UPDATE SET
            company=excluded.company,extension=excluded.extension,target=excluded.target,trunk=excluded.trunk,
            capacity=excluded.capacity,revision=line_options.revision+1""",(p["id"],p["company"],ext,target,trunk,cap))
    except sqlstore.IntegrityError:
        raise HTTPException(409,"다른 프로젝트가 사용 중인 수신 번호입니다.")

def decision(question,reply,call,misses):
    q=re.sub(r"\s+","",question)
    if re.search("연결.{0,4}(말|않|싫|필요없|괜찮|하지마)|연결말고|직원말고|상담원말고",q):return ""
    if re.search("(상담원|상담사|담당자|직원|사람|매니저|책임자).{0,8}(연결|바꿔|통화|상담하고|부탁|말할|말씀)|^(상담원|직원|담당자)(요|이요)?$",q):
        return "고객 요청"
    if question=="[미인식]":return "반복 미인식" if misses>=2 else ""
    if call.result or call.plan in ("안내 권한 외","협상 한도 · 직원 확인","숫자 확인 불가"):
        return "직원 확인 필요"
    if call.confirming or call.numbers.pending:return ""
    if re.search("(직원|담당자).{0,8}(확인|안내할|문의|연결)|확인.{0,3}필요",reply) and not call.evidence:
        return "정책으로 해결 불가"
    return ""

def record(db,cid,reason,line):
    state="연결 요청" if line["target"] else "담당자 번호 미설정"
    db.execute("INSERT INTO phone_handoffs VALUES(?,?,?,?,?)",(cid,reason,state,int(time.time()),line["revision"]))
    log(db,cid,reason+" · "+state)

def log(db,cid,note):
    db.execute("""INSERT INTO customer_actions(call_id,actor,assignee,state,note)
        SELECT k.id,'전화 교환기',coalesce(a.name,'미배정'),k.state,? FROM customer_calls k
        LEFT JOIN accounts a ON a.id=k.assignee WHERE k.id=?""",(note,cid))

def expire(db):
    for row in db.execute("""SELECT call_id FROM phone_handoffs WHERE status IN ('연결 요청','연결 시도')
          AND created<?""",(time.time()-100,)).fetchall():
        db.execute("UPDATE phone_handoffs SET status='연결 결과 미확인' WHERE call_id=?",tuple(row))
        log(db,row[0],"연결 결과 미확인")

def event(pid,port,key,command):
    from admin.policies import policy_center as c
    with c.connection(True) as db:
        row=db.execute("""SELECT h.*,p.company FROM phone_handoffs h JOIN customer_calls k ON k.id=h.call_id
            JOIN projects p ON p.id=k.project JOIN phone_routes r ON r.project=p.id AND r.company=p.company
            WHERE k.project=? AND k.digest=? AND r.port=? AND h.created>?""",
            (pid,"pbx-"+key,port,time.time()-100)).fetchone()
        if not row:return ""
        cid=row["call_id"]
        dial=""
        if command=="route" and row["status"]=="연결 요청":
            p=c.project(db,pid)
            line=options(db,p)
            if not p["active"] or line["revision"]!=row["revision"] or not line["target"]:return ""
            dial="PJSIP/"+line["target"]+("@"+line["trunk"] if line["trunk"] else "")
            state="연결 시도"
        elif command in OUTCOMES and row["status"]=="연결 시도":
            state=OUTCOMES[command]
        else:return ""
        db.execute("UPDATE phone_handoffs SET status=? WHERE call_id=?",(state,cid))
        log(db,cid,state)
        return dial

async def agi(reader,writer,pid,port):
    # Only a short-lived random call ID may claim a route, once.
    fields={}
    for _ in range(64):
        line=await reader.readline()
        if not line or len(line)>2048:return
        if not line.strip():break
        k,_,v=line.partition(b":")
        if k in (b"agi_arg_1",b"agi_arg_2"):fields[k]=v.strip().decode("ascii","ignore")
    else:return
    key=fields.get(b"agi_arg_1","")
    command=fields.get(b"agi_arg_2","")
    if not re.fullmatch("[0-9a-fA-F-]{36}",key):return
    dial=await asyncio.to_thread(event,pid,port,uuid.UUID(key).hex,command)
    if dial:
        writer.write(("SET VARIABLE CG_STAFF "+dial+"\n").encode())
        await writer.drain()
        await reader.readline()
