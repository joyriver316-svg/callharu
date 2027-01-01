"""Private CallGuard tools under the same origin as the 8030 portal."""
import asyncio
import http.client
import socket
from pathlib import Path

from starlette.requests import HTTPConnection, Request
from starlette.responses import JSONResponse
from websockets.asyncio.client import connect, unix_connect
from websockets.exceptions import WebSocketException
import dev_maria

SOCKET = Path('/run/manager/admin.sock')
HOST = '127.0.0.1:8030'
ORIGIN = 'http://' + HOST
LAB = 'callharu_lab_staff'
LIMIT = 32 * 1024 * 1024


def native(path):
    return (path in ('/', '/features', '/demo', '/faq', '/app', '/portal', '/registration', '/login', '/connect', '/leads', '/phone/stream', '/phone-dev/stream',
                     '/admin', '/admin/console.css', '/admin/console.js', '/PretendardVariable.woff2',
                     '/__home','/__models','/favicon.ico','/api-test','/callback-test',
                     '/site.js','/haru.css','/haru.png','/haru-logo.png')
            or path in ('/business', '/shared/assets/fonts/PretendardVariable.woff2', '/shared/assets/logos/haru-logo.png')
            or path == '/sw.js'
            or path.startswith(('/api/', '/talk/', '/pwa/', '/phone/talk/', '/haru-audio/', '/portal/', '/policy-auth/console/')))


def target(scope):
    path = scope['raw_path'].decode('ascii')
    if scope['path'] == '/admin/engines':
        path = '/'
    if scope['query_string']:
        path += '?' + scope['query_string'].decode('ascii')
    return path


class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(SOCKET))


def forward(scope, body, headers):
    conn = (UnixHTTP('localhost',timeout=180) if dev_maria.PRIVATE else
            http.client.HTTPConnection('127.0.0.1', dev_maria.LAB_PORT, timeout=180))
    try:
        conn.request(scope['method'], target(scope), body, headers)
        res = conn.getresponse()
        keep = {'content-type','content-disposition','cache-control','x-content-type-options',
                'content-security-policy','location','last-modified','etag','content-range','accept-ranges'}
        raw = [(k.lower(),v) for k,v in res.getheaders() if k.lower() in keep or k.lower()=='set-cookie']
        return res.status,raw,res.read()
    finally:
        conn.close()


async def bridge(scope, receive, send, cookie):
    if (await receive())['type'] != 'websocket.connect':
        return
    opts = dict(origin=ORIGIN, additional_headers={'Cookie':cookie}, max_size=LIMIT,
                open_timeout=10, close_timeout=2, proxy=None)
    uri = 'ws://' + HOST + target(scope)
    upstream = (unix_connect(str(SOCKET), uri=uri, **opts) if dev_maria.PRIVATE else
                connect(uri,host='127.0.0.1',port=dev_maria.LAB_PORT,**opts))
    try:
        async with upstream as ws:
            await send({'type':'websocket.accept'})
            async def incoming():
                while True:
                    msg = await receive()
                    if msg['type'] == 'websocket.disconnect':
                        return
                    await ws.send(msg['text'] if msg.get('text') is not None else msg['bytes'])

            async def outgoing():
                async for value in ws:
                    key = 'text' if isinstance(value,str) else 'bytes'
                    await send({'type':'websocket.send',key:value})
            tasks = [asyncio.create_task(f()) for f in (incoming,outgoing)]
            try:
                done,_ = await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                if tasks[0] not in done:
                    await send({'type':'websocket.close','code':ws.close_code or 1000})
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks,return_exceptions=True)
    except (WebSocketException,OSError,TimeoutError):
        await send({'type':'websocket.close','code':1011})


def unified(portal):
    async def service(scope, receive, send):
        if scope['type'] not in ('http','websocket'):
            return await portal(scope,receive,send)
        req = HTTPConnection(scope)
        ws = scope['type']=='websocket'
        origin = req.headers.get('origin')
        if req.headers.get('host')!=HOST or origin not in (None,ORIGIN) or (ws and origin!=ORIGIN):
            if ws:
                return await send({'type':'websocket.close','code':1008})
            return await JSONResponse({'detail':'Invalid origin'},403)(scope,receive,send)
        path = scope['path']
        desk = path in ('/api/desk/login','/api/desk/logout')
        if desk:
            if scope['method']!='POST' or origin!=ORIGIN or req.headers.get('x-callharu')!='1':
                return await JSONResponse({'detail':'Invalid request'},403)(scope,receive,send)
            scope = dict(scope,raw_path=path.replace('/api/desk/','/policy-auth/').encode())
        if native(path) and not desk:
            # The lead desk and console use the original policy cookie name internally.
            cookies = {k:v for k,v in req.cookies.items() if k in ('callharu_dev_8030',LAB)}
            if LAB in cookies:
                cookies['cg_policy_session'] = cookies.pop(LAB)
            mapped = [(k,v) for k,v in scope['headers'] if k!=b'cookie']
            mapped.append((b'cookie','; '.join(k+'='+v for k,v in cookies.items()).encode('latin1')))
            async def session(message):
                if message['type']=='http.response.start':
                    message['headers']=[(k,v.replace(b'cg_policy_session=',b'callharu_lab_staff=',1)
                                         if k==b'set-cookie' else v) for k,v in message['headers']]
                await send(message)
            return await portal(dict(scope,headers=mapped),receive,session)
        cookie = LAB+'='+req.cookies.get(LAB,'')
        if ws:
            return await bridge(scope,receive,send,cookie)
        headers = {k:v for k,v in req.headers.items() if k in
                   ('origin','content-type','x-cg-policy','x-callharu','range','accept','x-requested-with')}
        headers.update({'Host':HOST, 'Cookie':cookie})
        if desk:
            headers['X-CG-Policy']='1'
        data = bytearray()
        async for chunk in Request(scope,receive).stream():
            if len(data)+len(chunk)>LIMIT:
                return await JSONResponse({'detail':'파일 크기 제한 초과'},413)(scope,receive,send)
            data.extend(chunk)
        try:
            status,raw,body = await asyncio.to_thread(forward,scope,bytes(data),headers)
        except (OSError,http.client.HTTPException):
            return await JSONResponse({'detail':'개발 관리자 연결을 확인하세요.'},503)(scope,receive,send)
        await send({'type':'http.response.start','status':status,
                    'headers':[(k.encode(),v.encode('latin1')) for k,v in raw]})
        await send({'type':'http.response.body','body':body})
    return service
