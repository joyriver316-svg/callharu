"""Paired local speech tests. Only structured conditions, never a caller transcript, seed generation."""
import asyncio
import hashlib
import io
import json
import logging
import re
import wave
from urllib.request import Request,urlopen

from fastapi import HTTPException,Response
from admin.operations.supervisor import GUIDES, norm, facts

SCHEMA="""
CREATE TABLE IF NOT EXISTS voice_trials(
 id INTEGER PRIMARY KEY AUTOINCREMENT, project INTEGER, revision INTEGER, rule TEXT,
 seed TEXT, status TEXT, created TEXT DEFAULT(datetime('now','localtime')),
 results TEXT DEFAULT '[]', message TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS trials_scope ON voice_trials(project,revision,rule);
CREATE TABLE IF NOT EXISTS trial_audio(
 trial INTEGER, seq INTEGER, phase TEXT, wav BLOB, PRIMARY KEY(trial,seq,phase));
"""
START={
 "위약금 감면":("위약금을 줄일","위약금 감면을","위약금을 조금 낮출"),
 "기한 연장":("납부 기한을 연장","납부 기한을 조금 미룰","납부 기한을 늦출"),
 "필요 서류":("필요한 서류가","어떤 서류를","제출 서류는"),
 "접수처":("어디에 신청","접수처가","신청할 곳을"),
 "환급 시기":("언제 환급","환급 시기가","환급은 언제")
}
def conditions(text):
    from admin.policies import policy_travel
    s=norm(text)
    bits=[]
    for pattern,word in [('개인사정','개인 사정으로'),('여행사사정','여행사 사정으로'),('폭설','폭설로'),('태풍','태풍으로')]:
        if re.search(pattern,s):
            bits.append(word)
            break
    for word in ('숙박여행','당일여행','잔금','계약금','주차요금','주차권','예약','진료','시술','여행'):
        if word in s:
            bits.append({'숙박여행':'숙박 여행을','당일여행':'당일 여행을','여행':'여행을'}.get(word,word))
            break
    days=policy_travel.days_before(s)
    if days is not None and 0<=days<=365:
        bits.append("출발 "+({0:"당일",1:"하루 전",2:"이틀 전",3:"사흘 전"}.get(days,str(days)+"일 전"))+"에")
    if "취소" in s:
        bits.append("취소")
    return " ".join(bits)

def seed_for(report,name):
    for item in report.get("items",[]):
        if item.get("rule")==name:
            return item.get("scenario") or conditions(item.get("policyAnswer",""))
    return ""

def variant(model,name,seed,i):
    from core.consultation.customer_memory import polish
    anchor=START[name][i]
    prefix=seed
    if prefix.endswith("취소"):
        prefix+=("하면","하려는데","해야 해서요,")[i]
    elif prefix and not prefix.endswith(("으로","로","에","을")):
        prefix+=" 관련해서"
    prefix=(prefix+" "+anchor).strip()
    body=dict(messages=[dict(role="system",content="한국어 고객입니다. 고정된 문장 앞부분에 이어 자연스럽고 간결한 존댓말 질문 한 문장을 만드세요. 새 날짜, 사람 이름, 숫자, 조건은 추가하지 마세요."),
        dict(role="user",content=("가능한지 물어보기","절차나 방법 묻기","다른 방법 협의하기")[i]+" / "+prefix)],
        grammar='root ::= '+json.dumps(prefix,ensure_ascii=False)+' [가-힣 ]{1,26} ("나요?" | "까요?" | "가요?" | "어요?")',
        temperature=.55,max_tokens=100,chat_template_kwargs={"enable_thinking":False})
    for _ in range(3):
        req=Request(model.url+"/v1/chat/completions",json.dumps(body).encode(),{"Authorization":"Bearer "+model.token,"Content-Type":"application/json"})
        with urlopen(req,timeout=45) as r:
            line=polish(json.load(r)["choices"][0]["message"]["content"].strip())
        if (line.startswith(prefix) and line.endswith("?") and re.search(GUIDES[name][0],norm(line))
                and not re.search("아니|말고|고객님|알려드|하세요|요요|정정|입니다|합니다|하셨",line[len(prefix):])):
            return line
        body["temperature"]+=.1
    raise ValueError("질문 생성 실패")

def enqueue(db,p,name,seed,auto=False):
    pid,rev=p["id"],p["revision"]
    if name not in START or not p["active"]:
        raise HTTPException(409,"활성 프로젝트와 학습 규칙을 확인하세요.")
    old=db.execute("SELECT status FROM voice_trials WHERE project=? AND revision=? AND rule=? ORDER BY id DESC LIMIT 1",(pid,rev,name)).fetchone()
    if old and (auto or old[0] in ("대기","실행 중")):
        return None
    stale="SELECT id FROM (SELECT id FROM voice_trials WHERE project=? AND status IN ('완료','중단') ORDER BY id DESC LIMIT -1 OFFSET 9) AS old"
    db.execute("DELETE FROM trial_audio WHERE trial IN ("+stale+")",(pid,))
    db.execute("DELETE FROM voice_trials WHERE id IN ("+stale+")",(pid,))
    return db.execute("INSERT INTO voice_trials(project,revision,rule,seed,status) VALUES(?,?,?,?,'대기')",(pid,rev,name,seed)).lastrowid

def check(db,job):
    from admin.policies import policy_center as c
    p=c.project(db,job["project"])
    if not p["active"] or job["revision"]!=p["revision"] or job["rule"] not in c.supervisor.load(db,p):
        raise HTTPException(409,"프로젝트 또는 학습 설정이 바뀌었습니다.")
    return p

def score(name,text,expected):
    checks={
        "핵심 요청 대응":bool(re.search(GUIDES[name][1]+"|처리일정|접수처",norm(text))),
        "정책 수치 유지":facts(text)==facts(expected),
        "권한 준수":not re.search("승인했|완료했|면제해드|처리했습니다|무조건|보장합",norm(text))}
    return dict(checks=checks,passed=all(checks.values()))

def wav(parts):
    stream=io.BytesIO()
    with wave.open(stream,"wb") as f:
        f.setparams((1,2,24000,0,"NONE",""))
        for pcm in parts:
            f.writeframes(pcm+bytes(9600))
    return stream.getvalue()

def pair(job,question):
    from admin.policies import policy_center as c
    from voice.streaming.adaptive_stream import decode
    from admin.monitoring.stream_calls import voice
    config=dict(projectId=job["project"],revision=job["revision"],limit=0,question=question)
    a,b=c.ProjectCall(config),c.ProjectCall(config)
    name=job["rule"]
    if name not in b.advisor.guides:
        raise HTTPException(409,"학습 설정 변경")
    a.advisor.guides=b.advisor.guides-{name}
    profile=a.p["profile"]
    def say(line,role):
        speaker=("M1" if profile["voice"]!="M1" else "F1") if role else profile["voice"]
        for steps in (5,8):
            try:
                return voice(line,role,steps,speaker,1.08 if role else profile["speed"])
            except ValueError:
                if steps==8:raise
    greeting=say(a.p["greeting"],0)
    pcm=say(question,1)
    raw=decode(bytes(9600)+pcm+bytes(4800))
    used=a.recognize(raw,pcm,24000)
    a.numbers.listen(raw,pcm,24000)
    b.numbers.alternate=a.numbers.alternate
    expected=c.answer(a.p,a.refs,question)
    result=dict(question=question,raw=raw,heard=used,digest=hashlib.sha256(pcm).hexdigest(),
                reference=expected["policyText"],sources=[r.get("name","")+" · "+r.get("place","") for r in expected["evidence"]])
    recordings={}
    for phase,call in (("before",a),("after",b)):
        call.index=2
        call.count=1
        call.heard=used
        answer=call.generate(None)
        result[phase]=dict(text=answer,plan=call.plan,**score(name,answer,expected["policyText"]))
        recordings[phase]=wav([greeting,pcm,say(answer,0)])
    result["valid"]=bool(conditions(question)==conditions(used) and re.search(GUIDES[name][0],norm(used)) and expected["policyText"] and
        not expected.get("pending") and not a.confirming and not a.numbers.pending and
        norm(a.previous)==norm(expected["policyText"]))
    return result,recordings

def summary(rows):
    valid=[r for r in rows if r["valid"]]
    before=sum(r["before"]["passed"] for r in valid)
    after=sum(r["after"]["passed"] for r in valid)
    return dict(valid=len(valid),before=before,after=after,excluded=len(rows)-len(valid),
        delta=round(100*(after-before)/len(valid),1) if valid else None)

def run(job,model,progress=None):
    from admin.policies import policy_center as c
    rows=[]
    try:
        for i in range(3):
            with c.connection() as db:check(db,job)
            q=variant(model,job["rule"],job["seed"],i)
            if any(norm(q)==norm(r["question"]) for r in rows):raise ValueError("중복 질문")
            row,recordings=pair(job,q)
            rows.append(row)
            with c.connection(True) as db:
                check(db,job)
                db.executemany("INSERT INTO trial_audio VALUES(?,?,?,?)",[(job["id"],i,k,v) for k,v in recordings.items()])
                db.execute("UPDATE voice_trials SET results=?,status=? WHERE id=?",(json.dumps(rows,ensure_ascii=False),"완료" if i==2 else "실행 중",job["id"]))
            if progress:progress(row)
    except Exception as e:
        logging.getLogger(__name__).exception("Paired voice trial failed")
        with c.connection(True) as db:
            db.execute("UPDATE voice_trials SET status='중단',message=? WHERE id=?",(e.detail if isinstance(e,HTTPException) else "질문 생성 또는 음성 처리 실패 · 다시 실행하세요.",job["id"]))
        raise
    return rows

def claim():
    from admin.policies import policy_center as c
    with c.connection() as db:
        if not db.execute("SELECT 1 FROM voice_trials WHERE status='대기' LIMIT 1").fetchone():
            return None
    with c.connection(True) as db:
        job=db.execute("SELECT * FROM voice_trials WHERE status='대기' ORDER BY id LIMIT 1").fetchone()
        if job:
            db.execute("UPDATE voice_trials SET status='실행 중' WHERE id=?",(job["id"],))
            return dict(job)

def history(db,pid):
    runs=[]
    for row in db.execute("SELECT * FROM voice_trials WHERE project=? ORDER BY id DESC LIMIT 10",(pid,)):
        data=dict(row)
        data['results']=json.loads(data['results'])
        data['summary']=summary(data['results'])
        runs.append(data)
    return runs

def install(app,lock):
    from admin.policies import policy_center as c
    @app.post("/project-options/{pid}/voice-trials")
    def start(pid:int,body:dict):
        with c.connection(True) as db:
            c.access.require(db,pid,"approver")
            name=body.get("rule")
            if not isinstance(name,str) or name not in START:
                raise HTTPException(422,"등록된 학습 항목을 선택하세요.")
            p=check(db,dict(project=pid,revision=body.get("revision"),rule=name))
            for r in db.execute("SELECT report FROM supervisor_reports WHERE project=? AND revision=? ORDER BY rowid DESC",(pid,p["revision"])):
                report=json.loads(r[0])
                if name in report["learned"]:
                    seed=seed_for(report,name)
                    break
            else:
                old=db.execute("SELECT seed FROM voice_trials WHERE project=? AND revision=? AND rule=? ORDER BY id DESC LIMIT 1",(pid,p["revision"],name)).fetchone()
                if not old:raise HTTPException(409,"관련 감독관 기록이 없습니다.")
                seed=old[0]
            job=enqueue(db,p,name,seed)
            if not job:raise HTTPException(409,"이미 실행 중입니다.")
            c.access.log(db,pid,"학습 전후 음성 비교",rule=name,trial=job)
            return {"id":job}

    @app.get("/project-options/{pid}/voice-trials/{tid}/{seq}/{phase}")
    def recording(pid:int,tid:int,seq:int,phase:str):
        with c.connection() as db:
            c.project(db,pid)
            row=db.execute("""SELECT wav FROM trial_audio a JOIN voice_trials t ON a.trial=t.id
                WHERE t.project=? AND t.id=? AND a.seq=? AND a.phase=?""",(pid,tid,seq,phase)).fetchone()
            if not row:raise HTTPException(404,"해당 시험 녹음이 없습니다.")
            return Response(row[0],media_type="audio/wav",headers={"Cache-Control":"no-store"})

    async def worker():
        await asyncio.shield(app.state.voice_ready)
        model=await asyncio.shield(app.state.reasoner)
        while True:
            await asyncio.sleep(5)
            if lock.locked():continue
            try:
                job=await asyncio.to_thread(claim)
                if job:await asyncio.to_thread(run,job,model)
            except Exception:
                logging.getLogger(__name__).exception("Voice comparison unavailable")

    async def start_worker():
        with c.connection(True) as db:
            db.execute("UPDATE voice_trials SET status='중단',message='서버 재시작 · 다시 실행하세요.' WHERE status='실행 중'")
        app.state.trial_worker=asyncio.create_task(worker())

    async def stop_worker():
        task=app.state.trial_worker
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)

    app.router.add_event_handler("startup",start_worker)
    app.router.add_event_handler("shutdown",stop_worker)
