"""Global administrator defaults. Tests never update configuration or place calls."""
import asyncio
import json
import os
import shutil
import time
from fastapi import HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
from core.calls import call_privacy as privacy
from admin.models import ai_gateway as gateway
from shared import gpu_stats

DEFAULT = dict(refresh=30, disk=10, mode="auto", repeat=2, interval=100, target=1000,
               backchannel=True, barge=True, noise=True, days=30,
               fx=1400, calls=10000, minutes=3, carrier=0, budget=0, warn=80,
               # Who speaks and listens on the phone line: Naver CLOVA or the models installed on
               # this server. CG_KAT_SPEECH=local makes the server models the default.
               speech="local" if os.getenv("CG_KAT_SPEECH","").strip().lower()=="local" else "naver")
RANGES = dict(disk=(1,90), target=(300,5000), days=(0,3650), fx=(1,100000),
              calls=(0,1000000000), minutes=(1,1440), carrier=(0,1000000),
              budget=(0,10**12), warn=(1,100))
OPTIONS = dict(refresh=[0,15,30,60,300], mode=["auto","hybrid","direct"],
               repeat=[2,3,4,5], interval=[50,100,150,200], speech=["naver","local"])


def validate(cfg):
    if not isinstance(cfg,dict) or cfg.keys()!=DEFAULT.keys():
        raise HTTPException(422,"설정 항목을 확인하세요.")
    for key,v in cfg.items():
        if (type(v)!=type(DEFAULT[key]) or key in OPTIONS and v not in OPTIONS[key]
                or key in RANGES and not RANGES[key][0]<=v<=RANGES[key][1]):
            raise HTTPException(422,"선택값 또는 숫자 범위를 확인하세요.")
    return cfg


def read(db):
    row=db.execute("SELECT revision,settings,actor,updated FROM system_preferences WHERE id=1").fetchone()
    return dict(revision=row[0],values={**DEFAULT,**json.loads(row[1])},actor=row[2],updated=row[3]) if row else dict(revision=0,values=DEFAULT.copy())


def current():
    from admin.policies import policy_center as c
    with c.connection() as db:
        return read(db)["values"]


def hardware():
    """Sample host load only for the explicit health check, outside the event loop."""
    if os.name!="nt":return ""
    import ctypes
    import subprocess
    kernel=ctypes.windll.kernel32
    def times():
        counters=[ctypes.c_ulonglong() for _ in range(3)]
        if not kernel.GetSystemTimes(*(ctypes.byref(v) for v in counters)):return None
        idle,system,user=[v.value for v in counters]
        return idle,system+user
    first=times()
    time.sleep(.15)
    second=times()
    result=[]
    if first and second and second[1]>first[1]:
        busy=1-(second[0]-first[0])/(second[1]-first[1])
        result.append(f"CPU {busy:.0%}")
    memory=(ctypes.c_uint32*16)()
    memory[0]=ctypes.sizeof(memory)
    if kernel.GlobalMemoryStatusEx(ctypes.byref(memory)):
        result.append(f"메모리 {memory[1]}%")
    smi=Path(os.environ["SystemRoot"])/"System32"/"nvidia-smi.exe"
    value=gpu_stats.usage()
    gpu="조회 불가" if value is None else f"{value}%"
    if value is None and smi.is_file():
        try:
            raw=subprocess.check_output([str(smi),"--query-gpu=utilization.gpu","--format=csv,noheader,nounits"],
                                        timeout=2,creationflags=subprocess.CREATE_NO_WINDOW)
            gpu=", ".join(f"{int(x)}%" for x in raw.splitlines())
        except (OSError,ValueError,subprocess.SubprocessError):pass
    return " · "+" · ".join(result+["GPU "+gpu])


def status(app,cfg,db):
    from admin.policies import policy_center as c
    def ready(name):
        task=getattr(app.state,name,None)
        if not task:return "미실행"
        if not task.done():return "준비 중"
        return "오류" if task.cancelled() or task.exception() else "준비 완료"
    usage=shutil.disk_usage(c.DB.parent)
    free=usage.free/usage.total*100
    providers={k:gateway.profile(db,k) for k in gateway.ENV}
    task=getattr(app.state,"reasoner",None)
    model=getattr(task.result(),"name","") if ready("reasoner")=="준비 완료" else ""
    from voice.tts import naver_voice
    return dict(local=ready("reasoner"),model=model,voice=ready("voice_ready"),naver=naver_voice.configured(),
                key=providers["openai"]["configured"],
                providers=providers,gpu=gpu_stats.usage(),spend=gateway.usage_summary(db,cfg),
                free=round(free,1),gb=round(usage.free/2**30,1),low=free<cfg["disk"])


def impact(db,days):
    return db.execute("""SELECT count(*) FROM recording_info i JOIN customer_audio a ON a.call_id=i.call_id
        LEFT JOIN recording_rules r ON i.company=r.company WHERE r.company IS NULL
        AND i.received+?*86400<=?""",(days,int(time.time()))).fetchone()[0]


def voice_test(cfg):
    import numpy as np
    from admin.monitoring.stream_calls import voice, recognizer
    from core.consultation.floor_intent import detect_audio
    lines=[]
    for phrase in ("아, 네.", "아니요, 잔금이 아니라 계약금이에요."):
        pcm=voice(phrase,1,5)
        result=detect_audio(recognizer(),np.frombuffer(pcm,dtype="<i2"),24000,cfg["interval"])
        kind=result["kind"]
        if not cfg["backchannel"]:
            action="즉시 중단"
        else:
            from core.consultation.floor_intent import STOP
            action="중단" if kind in STOP else "설명 유지"
        lines.append(f'{phrase} → {kind} · {action} (음성 {result["ms"]}ms)')
    return " / ".join(lines)


async def test(app,section,cfg,body):
    from admin.policies import policy_center as c
    if section=="status":
        with c.connection() as db:s=status(app,cfg,db)
        with c.connection() as db:db.execute("SELECT count(*) FROM projects").fetchone()
        return f'데이터베이스 조회 정상 · 여유 {s["gb"]}GB · '+("저장 공간 경고" if s["low"] else "저장 공간 정상")+f' · 판단 모델 {s["local"]} · 음성 {s["voice"]}'+await asyncio.to_thread(hardware)
    if section=="privacy":
        sample="연락처 010-0000-0000"
        masked=privacy.mask(sample)
        with c.connection() as db:
            n=impact(db,cfg["days"])
            overrides=db.execute("SELECT count(*) FROM recording_rules").fetchone()[0]
        return f'{sample} → {masked} · 별도 설정 기업 {overrides}곳 제외 · 만료 대상 {n}건'
    if section=="cost":
        usd=body.get("usd")
        if type(usd) not in (float,int) or not 0<=usd<=1000:raise HTTPException(422,"분당 API 비용을 확인하세요.")
        mins=cfg["calls"]*cfg["minutes"]
        total=mins*(usd*cfg["fx"]+cfg["carrier"])
        budget=cfg["budget"]
        label="예산 미설정" if not budget else ("예산 도달" if total>=budget else "주의" if total>=budget*cfg["warn"]/100 else "예산 이내")
        return f'월 {mins:,}분 · API {mins*usd*cfg["fx"]:,.0f}원 + 통신 {mins*cfg["carrier"]:,}원 = {total:,.0f}원 · {label}'
    if section=="cloud":
        if not gateway.key():raise HTTPException(422,"서버에 API 키가 등록되지 않았습니다.")
        from admin.monitoring.stream_calls import open_peer
        peer=await asyncio.wait_for(open_peer(),25)
        await peer.close()
        return "OpenAI Realtime 세션 연결 성공 · 음성 전송 없음"
    with c.connection() as db:s=status(app,cfg,db)
    if section=="voice":
        if s["voice"]!="준비 완료":raise HTTPException(503,"음성 모델 준비 상태를 확인하세요.")
        return await asyncio.to_thread(voice_test,cfg)
    if section=="engine":
        from core.consultation.live_reason import classify
        from core.consultation.routing import route
        if s["local"]!="준비 완료":raise HTTPException(503,"로컬 모델 준비 상태를 확인하세요.")
        code,ms=await asyncio.to_thread(classify,app.state.reasoner.result(),"운영 시간이 어떻게 되나요?")
        if code not in list("ABCDEFG"):raise HTTPException(503,"판단 결과를 확인하세요.")
        selected=cfg["mode"]
        engine=route("환불을 재검토해 주세요",2,threshold=cfg["repeat"])[0] if selected=="auto" else selected
        label="OpenAI" if engine in ("openai","hybrid") else "로컬"
        return f'로컬 판단 {ms}ms · 환불 재문의 2회차 경로 {label} · 외부 연결은 별도 테스트'
    raise HTTPException(422,"테스트 항목을 확인하세요.")


def install(app):
    from admin.policies import policy_center as c
    gateway.install(app)
    @app.get("/system-panel.js")
    def script():
        return FileResponse(Path(__file__).with_name("system_panel.js"),media_type="text/javascript",headers={"Cache-Control":"no-store"})

    @app.get("/policy-auth/runtime")
    def runtime():
        with c.connection() as db:
            c.access.identity(db)
            data=read(db)
            return dict(revision=data["revision"],**{k:v for k,v in data["values"].items() if k not in ("disk","refresh","days")})

    @app.get("/policy-auth/system")
    def get():
        with c.connection() as db:
            c.access.require(db,0)
            data=read(db)
            return dict(**data,defaults=DEFAULT,status=status(app,data["values"],db))

    @app.post("/policy-auth/system/test")
    async def probe(body:dict):
        with c.connection() as db:c.access.require(db,0)
        cfg=validate(body.get("values"))
        try:
            return dict(message=await test(app,body.get("section"),cfg,body))
        except HTTPException:raise
        except Exception:
            raise HTTPException(503,"테스트 실패 · 모델과 연결 상태를 확인하세요.") from None

    @app.post("/policy-auth/system")
    def save(body:dict):
        with c.connection(True) as db:
            c.access.require(db,0)
            user=c.access.identity(db)
            old=read(db)
            if old["revision"]!=body.get("revision"):raise HTTPException(409,"다른 관리자가 변경했습니다. 새로고침하세요.")
            cfg=validate(body.get("values"))
            if cfg["mode"]=="hybrid" and old["values"]["mode"]!="hybrid" and not gateway.profile(db,"openai")["configured"]:
                raise HTTPException(422,"하이브리드 기본 사용에는 서버 API 키가 필요합니다.")
            if cfg["speech"]!=old["values"]["speech"]:
                state=status(app,cfg,db)
                if cfg["speech"]=="naver" and not state["naver"]:
                    raise HTTPException(422,"네이버 음성 키가 서버에 등록되지 않았습니다.")
                if cfg["speech"]=="local" and state["voice"]!="준비 완료":
                    raise HTTPException(422,"서버 음성 모델이 준비되지 않았습니다.")
            shorter=cfg["days"]<old["values"]["days"]
            if shorter:
                count=impact(db,cfg["days"])
                if body.get("confirm")!=str(count):
                    return dict(confirm=str(count))
            db.execute("""INSERT OR REPLACE INTO system_preferences VALUES(1,?,?,?,datetime('now','localtime'))""",
                       (old["revision"]+1,json.dumps(cfg),user["name"]))
            if shorter:privacy.purge(db,defaults_only=True)
            c.access.log(db,0,"시스템 설정 변경",changes={k:[old["values"][k],v] for k,v in cfg.items() if v!=old["values"][k]})
            return dict(**read(db),defaults=DEFAULT,status=status(app,cfg,db))
