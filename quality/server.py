"""Loopback quality center, or a separately authenticated development deployment."""
import asyncio
import base64
import json
import re
from http.client import HTTPConnection, HTTPSConnection, HTTPException as TransportError
from pathlib import Path

import uvicorn
import pymysql
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from websockets.asyncio.client import connect

ROOT = Path(__file__).resolve().parents[1]

from quality import auth, store
from quality.environment import HOST, HOSTED
from quality.s02 import stt as quality_stt
from quality.s03 import answers as quality_answers
from quality.s01 import live as quality_live
from quality.s04 import speed as quality_speed
from quality.s05 import tts as quality_tts
from quality.s06 import intents as quality_intents
from quality.s06 import intent_batch as quality_intent_batch
from quality.s01 import mic_asr as enhanced
from quality.s01 import terms as quality_terms
from quality.s01 import fixed as quality_fixed
from quality.s01 import term_excel as quality_term_excel
UPSTREAM = "127.0.0.1:8030"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
from app.assets import FILES as portal_files
FILES = {name: portal_files[name] for name in ("voice_frames.js", "haru_playback.js", "api_test.css")}
FILES.update({name: ROOT / "quality" / "web" / name for name in ("mic.js", "workspace.js", "workspace.css", "shops.js", "fixed.js", "fixed.css", "terms.js", "mic.css", "center.js", "center.css", "stt.js", "stt.css", "speech_capture.js", "answers.js", "speed.js", "voices.js", "intents.js", "intents.css", "intent_batch.js")})
FILES["font.woff2"] = ROOT / "shared/assets/fonts/PretendardVariable.woff2"
FILES["haru-logo.png"] = ROOT / "shared/assets/logos/haru-logo.png"
if HOSTED:
    FILES.update({name: ROOT / "quality/web" / name for name in ("login.js", "login.css", "hosted.js")})
    from quality import recordings
    recordings.install(app)
store.install(app)
quality_fixed.install(app)
quality_terms.install(app,enhanced.DEFAULTS)
quality_term_excel.install(app,enhanced.DEFAULTS)
quality_stt.install(app)
quality_answers.install(app)
quality_live.install(app)
from quality import releases
FILES.update({name: ROOT / "quality/web" / name for name in ("releases.js", "releases.css", "prompts.js", "prompts.css",
                                                          "intent-reviews.js", "intent-reviews.css")})
releases.install(app)
quality_speed.install(app)
quality_intents.install(app)
quality_intent_batch.install(app)
active = False


@app.exception_handler(pymysql.MySQLError)
async def database_error(request, exc):
    return JSONResponse({"detail":"품질관리 MariaDB 연결 또는 처리에 실패했습니다."},503,
                        headers={"Cache-Control":"no-store"})


def expected_origin():
    return ("https://" if HOSTED else "http://") + HOST


def signed_in(request):
    try:
        return auth.current(request)[1].host == auth.DEV
    except HTTPException:
        return False


@app.middleware("http")
async def guard(request, call_next):
    if request.headers.get("host") != HOST:
        return JSONResponse({}, 403)
    path=request.url.path
    if request.method=="POST":
        limit={"/quality/runs":64000,"/quality/terms/excel":1420000,"/quality/voices":1300000,
               "/stt/compare":520000}.get(path,16384)
        length=request.headers.get("content-length","")
        if (request.headers.get("origin")!=expected_origin() or request.headers.get("content-type")!="application/json"
                or not re.fullmatch(r"[0-9]{1,9}",length) or int(length)>limit):
            return JSONResponse({},403)
    public = path in ("/portal/login.css","/portal/login.js","/portal/haru-logo.png","/portal/font.woff2",
                      "/quality/login","/quality/logout","/quality/enter")
    if HOSTED and not public and not signed_in(request):
        if path=="/" and request.method=="GET":
            response=FileResponse(ROOT/"quality/web/login.html")
        else:
            response=JSONResponse({"detail":"품질관리 로그인이 필요합니다."},401)
    else:
        response=await call_next(request)
    socket = ("wss://" if HOSTED else "ws://") + HOST
    response.headers.update({
        "Cache-Control": "no-store",
        "Content-Security-Policy": f"default-src 'self'; media-src 'self' blob:; connect-src 'self' {socket}; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        "Permissions-Policy": "microphone=(self), camera=()",
        "Referrer-Policy": "no-referrer",
    })
    return response


@app.get("/")
def index():
    if HOSTED:
        html=(ROOT/"quality/web/index.html").read_text("utf-8")
        return HTMLResponse(html.replace('<head>', '<head><script defer src="/portal/hosted.js"></script><link rel="stylesheet" href="/portal/login.css">',1))
    return FileResponse(ROOT / "quality/web/index.html")


@app.get("/portal/{name}")
def asset(name: str):
    if name not in FILES:
        raise HTTPException(404)
    return FileResponse(FILES[name], media_type="text/javascript" if name.endswith(".js") else None)


@app.get("/sample")
def sample():
    return FileResponse(ROOT/"home/audio/haru-00.mp3",media_type="audio/mpeg")


DEV_HOST = "dev.callharu.kr"


def callback(token="", *, start=False, model="sllm", engine="api", sector="미용실", development=False):
    # Only fixed destinations, never a host or headers supplied by a browser.
    if HOSTED and not development:
        raise HTTPException(422,"개발 서버를 선택하세요.")
    if development:
        conn = HTTPSConnection(DEV_HOST, timeout=10)
        origin = "https://" + DEV_HOST
    else:
        conn = HTTPConnection(UPSTREAM, timeout=6)
        origin = "http://" + UPSTREAM
    try:
        data = None
        if start:
            data = json.dumps(dict(via="mic", sector=sector, engine=engine, model=model, consent=True))
        conn.request("POST" if start else "GET", "/api/callback" + ("/"+token if token else ""), data,
                     {"Origin":origin, "X-Callharu":"1", "Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError(response.status)
        return json.loads(response.read())
    finally:
        conn.close()


@app.get("/quality/mic-models")
def local_models():
    options=['echo']
    if enhanced.llm.available(True):
        options.extend(enhanced.llm.BIG_OPTIONS)
    if enhanced.llm.available():
        options.extend(enhanced.llm.SMALL_OPTIONS)
    return options


@app.get("/status")
def status(target:str="dev" if HOSTED else "local"):
    if target not in ("dev","local") or (HOSTED and target!="dev"):
        raise HTTPException(422,"상담 서버를 선택하세요.")
    try:
        data=development_callback() if target=="dev" else callback()
        models=[m for m in store.MODELS if data["models"].get(m)]
        engines=[e for e in store.ENGINES if data["engines"].get(e)]
        return dict(ready=bool(data["mic"] and models and engines),models=models,engines=engines)
    except (OSError, TransportError, ValueError, KeyError, TypeError, AttributeError):
        return dict(ready=False,models=[],engines=[])


def development_callback(*args, **kwargs):
    return callback(*args, development=True, **kwargs)


quality_tts.install(app,callback,status,UPSTREAM,development_callback,DEV_HOST)


async def relay(ws, upstream, token, request):
    async def microphone():
        while True:
            data = await ws.receive_bytes()
            if not 0 < len(data) <= 8192 or len(data)%2:
                return
            payload = base64.b64encode(data).decode("ascii")
            await upstream.send(json.dumps({"event":"media","media":{"payload":payload}}))

    async def audio():
        async for line in upstream:
            item = json.loads(line)
            if item.get("event") == "media":
                await ws.send_json({"audio":item["media"]["payload"]})

    async def transcript():
        count = 0
        while True:
            await asyncio.sleep(1)
            try:
                result = await asyncio.to_thread(request, token)
            except (OSError, TransportError, ValueError):
                continue
            if result.get("state") == "calling":
                continue
            turns = result.get("turns", [])
            if len(turns)>count:
                await ws.send_json({"turns":[{"role":t.get("role"),"text":t.get("text","")} for t in turns[count:]]})
                count = len(turns)

    tasks = [asyncio.create_task(fn()) for fn in (microphone, audio, transcript)]
    try:
        done, _ = await asyncio.wait(tasks, timeout=180, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


@app.websocket("/quality/mic")
@app.websocket("/mic")
async def talk(ws: WebSocket):
    global active
    if (ws.headers.get("host") != HOST or ws.headers.get("origin") != expected_origin()
            or (HOSTED and not signed_in(ws))):
        return await ws.close(1008)
    await ws.accept()
    if active:
        return await ws.close(1013, "다른 상담이 진행 중입니다.")
    active = True
    try:
        choice=await asyncio.wait_for(ws.receive_json(),8)
        model,engine=choice.get("model"),choice.get("engine")
        sector=choice.get("sector","미용실")
        if choice.get("consent") is not True or sector not in store.SECTORS:
            return await ws.close(1008)
        target=choice.get("target","dev" if HOSTED else "local")
        if HOSTED and target not in ("dev","practice"):
            return await ws.close(1008)
        if ws.url.path=="/quality/mic":
            if model not in store.MODELS and not (target=="practice" and model in ("echo",*enhanced.llm.OPTIONS)):
                return await ws.close(1008)
            return await enhanced.run(ws,choice)
        if target not in ("dev","local"):
            return await ws.close(1008)
        if target=="dev":
            request=development_callback
            origin="https://"+DEV_HOST
            address="wss://"+DEV_HOST
        else:
            request=callback
            origin="http://"+UPSTREAM
            address="ws://"+UPSTREAM
        enabled=await asyncio.to_thread(status,target)
        if not enabled["ready"] or model not in enabled["models"] or engine not in enabled["engines"]:
            return await ws.close(1011, "개발 앱의 음성 연결을 확인하세요.")
        token = (await asyncio.to_thread(request,start=True,model=model,engine=engine,sector=sector))["id"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{32}", token):
            raise ValueError()
        async with connect(address+"/phone/talk/"+token, origin=origin,
                           proxy=None,open_timeout=8,close_timeout=2) as upstream:
            await ws.send_json({"ready":True})
            await relay(ws,upstream,token,request)
        await ws.close()
    except WebSocketDisconnect:
        pass
    except Exception:
        # Never log the remote conversation token, transcript, or media.
        try:
            await ws.close(1011,"상담 연결이 끊겼습니다. 선택한 상담 서버 연결을 확인하세요.")
        except (RuntimeError, WebSocketDisconnect):
            pass
    finally:
        active = False


if __name__=="__main__":
    uvicorn.run(app,host="127.0.0.1",port=8033,access_log=False,ws_max_size=8192)
