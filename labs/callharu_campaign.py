"""Dedicated campaign origin. Never mount the internal portal or the lab."""
from collections import defaultdict, deque
import time
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool
from app import callharu_portal as portal
from app.customers import lead_alerts
from app.assets import FILES as portal_files
from labs.haru_preview import with_voice, CLIPS

app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None,redirect_slashes=False)
portal.lead_appointments.public(portal,app)
ROOT=Path(__file__).resolve().parents[1]
AUDIO=ROOT/'data'/'callharu-public'
ASSETS={'/haru-symbol.svg':('haru-symbol.svg','image/svg+xml'),'/haru.png':('haru.png','image/png'),'/haru-logo.png':('haru-logo.png','image/png'),'/haru.css':('haru.css','text/css'),'/portal/appointment.js':('appointment.js','text/javascript'),'/':('index.html','text/html'),'/site.js':('site.js','text/javascript'),
        '/site.css':('site.css','text/css'),'/portal/font.woff2':('font.woff2','font/woff2')}
buckets=defaultdict(deque)


def config():
    with portal.database() as db:
        return lead_alerts.public_info(db)


@app.middleware("http")
async def guard(request:Request,call_next):
    site=await run_in_threadpool(config)
    host=request.headers.get("host","").lower()
    preview=host in ('localhost:8021','127.0.0.1:8021')
    if not preview and (not site['domain'] or host!=site['domain'] or request.url.scheme!='https'):
        return JSONResponse({'detail':'사이트가 연결되지 않았습니다.'},404)
    request.state.site=dict(company=site['company'],contact=site['contact'],live=bool(site['live'] and not preview))
    if request.method=='POST':
        if not request.state.site['live']:
            return JSONResponse({'detail':'신청 접수 전입니다.'},403)
        if (request.headers.get('origin')!='https://'+host or request.headers.get('x-callharu')!='1'
             or request.headers.get('content-type','').split(';')[0]!='application/json'):
            return JSONResponse({'detail':'신청 페이지를 다시 열어 주세요.'},403)
        size=request.headers.get('content-length','')
        if not size.isdigit() or len(size)>4 or int(size)>4096:
            return JSONResponse({'detail':'입력 내용을 확인하세요.'},413)
        clock=time.monotonic()
        booking=request.url.path=='/api/appointment'
        for source,limit in [('total',180 if booking else 60),(request.client.host,30 if booking else 6)]:
            key=(booking,source)
            history=buckets[key]
            while history and history[0]<clock-60:history.popleft()
            if len(history)>=limit:return JSONResponse({'detail':'잠시 후 다시 시도하세요.'},429)
            history.append(clock)
        if len(buckets)>2048:
            for key in list(buckets):
                if buckets[key][-1]<clock-60:del buckets[key]
    res=await call_next(request)
    res.headers.update({'Content-Security-Policy':"default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                        'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
                        'Permissions-Policy':'microphone=(), camera=(), geolocation=()','Cache-Control':'no-store'})
    return res


@app.get('/api/options')
def options(request:Request):
    with portal.database() as db:
        channels=lead_alerts.lead_receipts.channels(db)
    return dict(site=request.state.site,receipts=channels,examples=with_voice(portal.EXAMPLES),volumes=portal.VOLUME,needs=portal.NEEDS)


@app.post('/api/apply')
def apply(data:dict):
    if data.get('website'):return {'ok':True}
    return portal.apply(data)


@app.get('/haru-audio/{filename}')
def haru_audio(filename:str):
    if filename not in CLIPS:
        raise HTTPException(404)
    return FileResponse(ROOT/'home'/'audio'/filename,media_type='audio/mpeg')


@app.get('/audio/{group}/{position}')
def audio(group:int,position:int):
    if not (0<=group<len(portal.EXAMPLES) and 0<=position<3):raise HTTPException(404)
    f=AUDIO/f'{group}-{position}.wav'
    if not f.is_file():raise HTTPException(404)
    return FileResponse(f,media_type='audio/wav')


@app.get('/{asset:path}')
def static(request:Request,asset:str):
    if request.url.path not in ASSETS:raise HTTPException(404)
    name,mime=ASSETS[request.url.path]
    f=ROOT/'home'/name
    if name in ('haru.png', 'haru-logo.png'):f=ROOT/'shared/assets/logos'/name
    if name=='haru-symbol.svg':f=ROOT/'shared/assets/icons'/name
    if name=='font.woff2':f=ROOT/'shared/assets/fonts/PretendardVariable.woff2'
    if name in ('site.css','appointment.js'):f=portal_files[name]
    return FileResponse(f,media_type=mime)
