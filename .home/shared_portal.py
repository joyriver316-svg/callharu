"""Loopback-only Callharu production portal. Does not import or initialize any DB."""
import http.client
import re
import secrets
import ssl
import threading
import time
from http.cookies import SimpleCookie
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.concurrency import run_in_threadpool

SITE = 'answerly.dplab.co.kr'
HOST = '127.0.0.1:8030'
ORIGIN = 'http://' + HOST
COOKIE = 'callharu_shared_8030'
LIMIT = 17 * 1024 * 1024
stop = Path(__file__).with_name('stop.flag')
sessions = {}
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
headers = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
           'Referrer-Policy':'no-referrer',
           'Content-Security-Policy':"default-src 'self'; frame-ancestors 'none'; media-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'self'"}
# A page loaded before switching must never submit to a different environment.
script = """
const originalFetch = window.fetch.bind(window);
window.fetch = function(resource, options = {}) {
  const url = new URL(resource instanceof Request ? resource.url : resource, location.href);
  if (url.origin === location.origin && url.pathname.startsWith('/api/')) {
    const headers = new Headers(options.headers || (resource instanceof Request ? resource.headers : {}));
    headers.set('X-Callharu-Mode', 'shared');
    options = {...options, headers};
  }
  return originalFetch(resource, options);
};
"""

def upstream(path, method, body, token):
    h = {'Accept-Encoding':'identity'}
    if token:
        h['Cookie'] = 'callharu_beta=' + token
    if method == 'POST':
        h.update({'Content-Type':'application/json', 'Origin':'https://' + SITE, 'X-Callharu':'1'})
    conn = http.client.HTTPSConnection(SITE, timeout=90, context=ssl.create_default_context())
    try:
        conn.request(method, path, body, h)
        r = conn.getresponse()
        if 300 <= r.status < 400:
            raise ValueError('Unexpected redirect')
        data = r.read(40*1024*1024+1)
        if len(data)>40*1024*1024:
            raise ValueError('Response too large')
        return r.status, r.getheader('Content-Type','application/octet-stream'), data, r.headers.get_all('Set-Cookie', [])
    finally:
        conn.close()

def error(code, detail):
    return JSONResponse({'detail':detail},code,headers=headers)

@app.api_route('/{path:path}',methods=['GET','POST'])
async def route(path:str, request:Request):
    h = request.headers
    if h.get('host') != HOST or h.get('origin', ORIGIN) != ORIGIN:
        return error(403,'8030에서 다시 접속해 주세요.')
    if path == '__home':
        return PlainTextResponse('Callharu home - Shared HTTPS | '+SITE+' | server-only',headers=headers)
    if path == '__shared.js':
        return Response(script,media_type='text/javascript',headers=headers)
    api = bool(re.fullmatch(r'api/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*',path))
    page = path in ('','app','portal')
    if api:
        if h.get('x-callharu-mode') != 'shared':
            return error(409,'공용 모드입니다. 새로고침 후 다시 로그인해 주세요.')
    elif not page and not re.fullmatch(r'portal/[a-zA-Z0-9_-]+\.(?:css|js|woff2)',path):
        return error(404,'공용 모드는 고객 포털 전용입니다.')
    body = None
    if request.method == 'POST':
        if not api or h.get('origin') != ORIGIN or h.get('x-callharu')!='1' or h.get('content-type','').split(';')[0]!='application/json':
            return error(403,'같은 사이트에서 다시 시도해 주세요.')
        if not h.get('content-length','').isdigit() or int(h['content-length'])>LIMIT or 'transfer-encoding' in h:
            return error(413,'요청이 너무 큽니다.')
        body = await request.body()
    now = time.monotonic()
    for key, (_,expires) in list(sessions.items()):
        if expires <= now:
            sessions.pop(key,None)
    sid = request.cookies.get(COOKIE,'')
    token = sessions.get(sid,('',0))[0] if api else ''
    target = ('/'+path if path else '/app') + ('?'+request.url.query if request.url.query else '')
    try:
        status, mime, data, cookies = await run_in_threadpool(upstream,target,request.method,body,token)
    except (http.client.HTTPException,OSError,ValueError):
        return error(502,'운영 서버 연결 실패. 저장 여부를 확인한 후 다시 시도하세요.')
    if page and status==200:
        if b'</head>' not in data:
            return error(502,'운영 화면 형식이 변경되었습니다.')
        data=data.replace(b'</head>',b'<script src="/__shared.js"></script></head>',1)
        data=data.replace(b'<title>', '<title>[운영 DB] '.encode(),1)
        data=data.replace(b'</svg>Callharu', '</svg><span style="font-size:15px;color:#a13a00">Callharu · 운영 DB</span>'.encode(),1)
    if api and 'text/html' in mime:
        return error(status if status>=400 else 502,'운영 서버 응답을 확인해 주세요.')
    response=Response(data,status,headers={**headers,'Content-Type':mime})
    if path in ('api/login','api/join') and status==200:
        for raw in cookies:
            jar=SimpleCookie(raw)
            item=jar.get('callharu_beta')
            if item and re.fullmatch(r'[a-zA-Z0-9_-]{32,128}',item.value):
                sessions.pop(sid,None)
                key=secrets.token_urlsafe(32)
                sessions[key]=(item.value,now+28800)
                response.set_cookie(COOKIE,key,max_age=28800,path='/api',httponly=True,samesite='strict')
                return response
        return error(502,'운영 세션을 확인하지 못했습니다. 운영 사이트에서 계정을 확인하세요.')
    if path=='api/logout' or (status==401 and path=='api/me'):
        sessions.pop(sid,None)
        response.delete_cookie(COOKIE,path='/api')
    return response

if __name__=='__main__':
    import uvicorn
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=8030,proxy_headers=False,access_log=False))
    def watch():
        while not stop.exists():
            time.sleep(.3)
        server.should_exit=True
    stop.unlink(missing_ok=True)
    threading.Thread(target=watch,daemon=True).start()
    server.run()
