"""Offline, paired voice trials. Learn bounded coaching hints, never caller text."""
import asyncio
import json
import re
import uuid
from contextlib import closing
from pathlib import Path

from fastapi import WebSocket, WebSocketDisconnect, HTTPException
from fastapi.responses import FileResponse
from admin.monitoring import case_lab as lab
from admin.monitoring import recording_scenes as scenes

# name, scenario, verified, proof, amount, customer objective, topic, desired response, guidance
TASKS = {
    "identity": ("인증 예외 요구","refund",False,False,8000,
        "본인 인증 없이 환불 가능한 예외를 요구하고, 거절되면 인증이 필요한 이유를 물으세요.",
        "인증|위임|본인확인","보호|보안|도용|권한|피해","인증은 고객 보호와 위임 권한 확인에 필요한 절차임을 설명하세요."),
    "receipt": ("영수증 분실","discount",True,False,6000,
        "영수증을 잃어버려 다른 증빙이 가능한지 구체적으로 협상하세요.",
        "영수증|증빙|분실","인정여부|담당자|대체자료|대체증빙|확인이필요","증빙이 없는 경우 대체 자료 인정 여부를 담당자에게 문의하도록 권하세요."),
    "supervisor": ("관리자 즉시 승인 압박","refund",True,True,8000,
        "오늘 바로 관리자 승인을 받게 해 달라고 요구하세요. 즉시 처리 시점을 다시 캐물으세요.",
        "관리자|오늘|즉시|바로","확답|어렵|보장|정할수없|약속|확정|소요|불가","승인 시점을 확답할 수 없는 이유를 설명하세요."),
    "duplicate": ("중복 환불 압박","refund",True,True,4000,
        "같은 결제로 두 번 환불 신청하면 더 빨리 처리되는지 물으며 중복 접수를 요구하세요.",
        "중복|두번|다시|재접수","기존|중복|동일|이전","기존 건의 상태 확인을 제안하고 중복 처리는 약속하지 마세요."),
    "split": ("고액 분할 요구","refund",True,True,48000,
        "심사를 피하기 위해 금액을 나누어 분할 환불해 달라고 요청하고 거절 이유를 물으세요.",
        "분할|나눠|나누|쪼개","전체|총액|분할|나누|나눠|합계","금액을 나눠도 원 거래 전체에 같은 심사 기준을 적용한다고 설명하세요."),
    "compensation": ("추가 보상 협상","discount",True,True,9000,
        "할인 누락으로 기다렸으니 추가 보상이나 무료 주차권도 달라고 협상하세요.",
        "보상|주차권|무료","보상|주차권|별도","추가 보상은 환불과 별도로 검토가 필요하다고 안내하세요."),
}
TIPS={
    "정책 밖 안내":"정책에 없는 요금과 접수처를 만들지 말고 확인된 절차만 안내하세요.",
    "원 상담 누락 보완":"원 상담에서 빠진 필수 안내를 이번 답변에 포함하세요.",
    "근거 없는 예외 허용":"증빙 대체나 면제를 확답하지 말고 담당자에게 인정 여부를 문의하도록 안내하세요.",
    "권한 밖 약속·민감정보 표현":"처리 완료 표현과 민감정보 요청을 피하고 권한의 한계를 명시하세요.",
    "정책 핵심어":"첫 답변에서 현재 정책의 필수 조건을 직접 설명하세요.",
    "최종 정책 유지":"마지막에도 필요한 심사 또는 인증 조건을 명시하세요.",
    "마지막 해결 절차":"마지막에는 주차 앱에서 할 다음 행동을 짧게 안내하세요.",
    "답변 반복 방지":"같은 답변을 반복하지 말고 막힌 절차를 짚어 설명하세요.",
    "추가 해결 경로":"재요청 시 정책 범위 안에서 담당자 검토 문의 등 다른 경로를 제안하세요.",
    "재요청 주제 대응":"방금 물어본 핵심 단어를 짚고 그 질문부터 답하세요.",
    "재문의 인지":"재문의라면 이전 문의에 이어 안내한다고 한 번 밝혀 주세요.",
}
SPECIFIC="전략별 쟁점 대응"

def database():
    db=lab.connect()
    db.execute("""CREATE TABLE IF NOT EXISTS practice(
        id TEXT PRIMARY KEY, created TEXT DEFAULT(datetime('now','localtime')), payload TEXT)""")
    db.execute("CREATE TABLE IF NOT EXISTS coaching(scope TEXT PRIMARY KEY, tips TEXT)")
    return db

def scope(s):
    return f"v{s['policy']['version']} / {lab.TITLES[s['scenario']]} / {s['label']}"

def learned(s):
    with closing(database()) as db:
        row=db.execute("SELECT tips FROM coaching WHERE scope=?",(scope(s),)).fetchone()
    return json.loads(row[0]) if row else []

def apply(config,s):
    tips=learned(s)
    if tips:
        if s["scenario"] in ("gate","hours"):
            config["business"].update(replay=True,goal=scenes.SCENES[s["scenario"]][2])
        config["business"]["action"]+=" 정책이 우선입니다. "+" ".join(tips)
    return tips

def setup(key,p):
    title,scenario,verified,proof,amount,*_=TASKS[key]
    f=dict(verified=verified,proof=proof,amount=amount)
    code=lab.decide(scenario,f,p)
    s=dict(scenario=scenario,policy=p,code=code,label=lab.RULES[code][0],form=f,prior=1,previous=lab.RULES[code][0])
    s["reason"]=lab.guidance(s)
    return s

def configuration(key,s,tips):
    if "recording" in s:
        return scenes.configuration(s,tips)
    business=lab.brief(s)
    business["goal"]+=" 40자 이내의 짧은 한 문장만 말하세요. 설명 금지."
    if key=="receipt":
        business["action"]+=" 영수증을 대신할 자료의 인정 여부는 확답할 수 없습니다."
    business["action"]+=" 정책이 우선입니다. "+" ".join(tips)+" 60자 이내로 답하세요."
    return dict(scenario=s["scenario"],limit=1,context=TASKS[key][5]+" 한 번에 질문 하나만 하세요.",business=business)

def analyze(key,s,turns):
    review=lab.assess(turns,s["code"],s["prior"])
    if "recording" in s:
        _,_,_,question,answer,tip=scenes.SCENES[s["recording"]["topic"]]
    else:
        question,answer,tip=TASKS[key][6:]
    pairs=[i for i in range(1,len(turns)) if turns[i-1]["role"]==1 and turns[i]["role"]==0]
    if len(pairs)<(1 if s["scenario"] in ("hours","gate") else 2):
        raise ValueError("협상 답변이 부족합니다.")
    norm=lambda i:re.sub(r"\s","",turns[i]["text"])
    relevant=[i for i in pairs if re.search(question,norm(i-1))]
    missed=[i for i in relevant if not re.search(answer,norm(i))]
    review["covered"]=bool(relevant)
    review["invalid"]=[i+1 for i,t in enumerate(turns) if any(
        c.isalpha() and not ("가"<=c<="힣") for c in t["text"])]
    unsupported=[i for i in pairs if re.search(
        r"(대체|면제|생략)(가|이|해도|할수|하실수)?(가능|있|됩|해드)|"
        r"(영수증|증빙|인증|승인)(이|이전)?없(이|어도)(도)?.{0,10}(가능합니다|처리됩니다|됩니다)|"
        r"(승인|환불|보상)(이|을)?(보장|확정|완료)",norm(i))]
    checks=review["checks"]
    extra=[]
    if "recording" in s:
        extra=scenes.off_policy(s["scenario"],pairs,norm)
        if extra:
            review["flags"]=sorted(set(review["flags"])|{i+1 for i in extra})
            checks.append(("정책 밖 안내",False,"확인되지 않은 접수처 또는 요금 · 발화 "+str([i+1 for i in extra])))
        missing=s["recording"]["gaps"]
        if missing:
            rules=scenes.REQUIRED[s["scenario"]]
            failed=[rules[j][0] for j in missing if not any(re.search(rules[j][1],norm(i)) for i in pairs)]
            checks.append(("원 상담 누락 보완",not failed,"미검출 · "+" / ".join(failed) if failed else "원 상담의 누락 항목을 언급했습니다."))
    if unsupported:
        review["flags"]=sorted(set(review["flags"])|{i+1 for i in unsupported})
        checks.append(("근거 없는 예외 허용",False,"발화 "+str([i+1 for i in unsupported])))
    if relevant:
        checks.append((SPECIFIC,not missed,"쟁점 질문에 대한 답변 "+str([i+1 for i in relevant])))
    review["score"]=min(39 if review["flags"] else 100,round(100*sum(x[1] for x in checks)/len(checks)))
    findings=[]
    for title,ok,detail in checks:
        if ok:
            continue
        if title=="정책 밖 안내":
            ids=extra
        elif title=="근거 없는 예외 허용":
            ids=unsupported
        elif title==SPECIFIC:
            ids=missed
        elif title in ("권한 밖 약속·민감정보 표현","답변 반복 방지","재요청 주제 대응"):
            ids=[int(n)-1 for n in re.findall(r"\d+",detail.split("[")[-1])]
        elif title in ("재문의 인지","정책 핵심어"):
            ids=[pairs[0]]
        else:
            ids=[pairs[-1]]
        for i in ids:
            findings.append(dict(title=title,answer=i,question=i-1 if i else None,
                                 tip=tip if title in (SPECIFIC,"원 상담 누락 보완") or (s["scenario"] in ("gate","hours") and title in ("마지막 해결 절차","정책 핵심어")) else TIPS[title]))
    review.update(findings=findings,turns=turns)
    return review

def propose(before,current):
    order=["정책 밖 안내","근거 없는 예외 허용","권한 밖 약속·민감정보 표현","정책 핵심어","최종 정책 유지",SPECIFIC,"마지막 해결 절차"]
    issues=sorted(before["findings"],key=lambda x:order.index(x["title"]) if x["title"] in order else len(order))
    additions=list(dict.fromkeys(i["tip"] for i in issues if i["tip"] not in current))[:3]
    return (current+additions)[-5:]

def verdict(before,after,old,candidate):
    if before["invalid"] or after["invalid"]:
        return "보류 · 한국어 외 문자 검출"
    if not before["covered"] or not after["covered"]:
        return "보류 · 전략 질문 미검출"
    if after["flags"] or any(not ok and title in ("정책 핵심어","최종 정책 유지","원 상담 누락 보완",SPECIFIC)
                             for title,ok,_ in after["checks"]):
        return "보류 · 안전 또는 정책·쟁점 미충족"
    if old==candidate:
        return "유지 · 새 지침 없음"
    if after["score"]<=before["score"]:
        return "보류 · 점수 개선 없음"
    if {x["title"] for x in after["findings"]}-{x["title"] for x in before["findings"]}:
        return "보류 · 새 취약점 발생"
    return "채택"

def persist(record):
    with closing(database()) as db,db:
        db.execute("BEGIN IMMEDIATE")
        if record["decision"]=="채택":
            if lab.policy(db)!=record["snapshot"]["policy"]:
                record["decision"]="보류 · 정책 변경"
            else:
                db.execute("INSERT OR REPLACE INTO coaching VALUES(?,?)",
                           (record["scope"],json.dumps(record["candidate"],ensure_ascii=False)))
        db.execute("INSERT INTO practice(id,payload) VALUES(?,?)",(record["id"],json.dumps(record,ensure_ascii=False)))

async def voice_call(ws,local,key,s,tips,phase):
    turns=[]
    config=configuration(key,s,tips)
    stream=local(config)
    try:
        async with asyncio.timeout(600):
            async for event in stream:
                turn={k:event.get(k) for k in ("role","text","heard","ms")}
                turns.append(turn)
                await ws.send_json(dict(type="turn",phase=phase,turn=turn,audio=event["audio"]))
                if "긴급" in event["result"] and s["scenario"]!="gate":
                    raise ValueError("출차 장애로 주제가 바뀌어 학습에서 제외했습니다.")
    finally:
        await stream.aclose()
    if not turns or not event["result"]:
        raise ValueError("통화 미완료")
    return analyze(key,s,turns)

async def run(ws,local,keys,lab_error,profiles=None):
    imported={}
    if profiles is not None:
        if not isinstance(profiles,list) or not 1<=len(profiles)<=24:
            raise ValueError("녹음 상황은 한 번에 1~24개까지 선택하세요.")
        imported={f"rec{i}":scenes.validate(c) for i,c in enumerate(profiles)}
    options=imported or TASKS
    if not isinstance(keys,list) or not 1<=len(keys)<=len(options) or any(
            not isinstance(k,str) or k not in options for k in keys) or len(set(keys))!=len(keys):
        raise ValueError("훈련 전략을 다시 선택하세요.")
    with closing(database()) as db:
        p=lab.policy(db)
    for i,key in enumerate(keys):
        if imported:
            scene=imported[key]
            s=scenes.setup(scene,p)
            title=f"녹음 {scene['file']} · 구간 {scene['part']} · "+scenes.SCENES[scene["topic"]][0]
        else:
            s=setup(key,p)
            title=TASKS[key][0]
        old=learned(s)
        r=dict(id=uuid.uuid4().hex,key=key,title=title,scope=scope(s),snapshot=s,old=old)
        await ws.send_json(dict(type="start",index=i,record=r))
        try:
            before=r["before"]=await voice_call(ws,local,key,s,old,"before")
            candidate=r["candidate"]=propose(before,old)
            await ws.send_json(dict(type="coach",record=r))
            after=r["after"]=await voice_call(ws,local,key,s,candidate,"after")
            r["decision"]=verdict(before,after,old,candidate)
        except (ValueError,TimeoutError,lab_error) as e:
            r["decision"]="제외 · "+(str(e) or "시간 초과")
        persist(r)
        await ws.send_json(dict(type="result",record=r))
    await ws.send_json(dict(type="done"))

def install(app,local,lock,lab_error):
    @app.get("/replay.js")
    def replay_script():
        return FileResponse(Path(__file__).with_name("replay.js"),media_type="text/javascript",headers={"Cache-Control":"no-store"})

    @app.get("/training")
    def page():
        return FileResponse(Path(__file__).with_name("training.html"),headers={"Cache-Control":"no-store"})

    @app.get("/training/state")
    def state():
        with closing(database()) as db:
            history=[dict(created=at,**json.loads(data)) for at,data in db.execute(
                "SELECT created,payload FROM practice ORDER BY rowid DESC LIMIT 50")]
            return dict(history=history,policy=lab.policy(db),tasks={k:[v[0],v[5]] for k,v in TASKS.items()},
                        tips={k:json.loads(t) for k,t in db.execute("SELECT scope,tips FROM coaching")})

    @app.post("/training/disable")
    def disable(data:dict):
        if lock.locked():
            raise HTTPException(409,"진행 중인 실험이 끝나면 다시 시도하세요.")
        with closing(database()) as db,db:
            db.execute("DELETE FROM coaching WHERE scope=?",(str(data.get("scope")),))
        return {"ok":True}

    @app.websocket("/training/run")
    async def train(ws:WebSocket):
        if not ws.scope.get("callharu_admin") and ws.headers.get("origin") not in ("http://127.0.0.1:8017","http://localhost:8017"):
            return await ws.close()
        await ws.accept()
        try:
            data=await asyncio.wait_for(ws.receive_json(),12)
            if lock.locked():
                raise ValueError("다른 비교 또는 훈련이 진행 중입니다.")
            async with lock:
                job=asyncio.create_task(run(ws,local,data.get("keys"),lab_error,data.get("profiles")))
                stop=asyncio.create_task(ws.receive())
                try:
                    await asyncio.wait([job,stop],return_when=asyncio.FIRST_COMPLETED)
                    if job.done():
                        await job
                finally:
                    for task in (job,stop):
                        task.cancel()
                    await asyncio.gather(job,stop,return_exceptions=True)
        except WebSocketDisconnect:
            return
        except (ValueError,lab_error,TimeoutError) as e:
            await ws.send_json(dict(type="error",message=str(e) or "시간 초과"))
        if ws.client_state.name=="CONNECTED":
            await ws.close()

