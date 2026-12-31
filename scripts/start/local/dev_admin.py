"""Isolated development admin. Run only in the dedicated DB container network."""
import asyncio
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading

import pymysql
import uvicorn
from fastapi.responses import FileResponse, JSONResponse
from starlette.requests import HTTPConnection

ROOT = Path(__file__).resolve().parents[3]
HOST = '127.0.0.1:8030'
ORIGIN = 'http://' + HOST
DATA = ROOT / 'data/development'


def private_only(event, args):
    if event == 'socket.connect':
        address = args[1]
        if isinstance(address, tuple) and address[0] not in ('127.0.0.1', '::1'):
            raise PermissionError('External connections disabled in development')


def configure():
    if not Path('/run/manager').is_dir() or not Path('/.dockerenv').exists():
        raise RuntimeError('Dedicated development container required')
    for name in list(os.environ):
        if name.startswith(('CG_', 'OPENAI_', 'SOLAPI_', 'SMTP_', 'AWS_', 'LLAMA_', 'NAVER_')):
            os.environ.pop(name)
    sys.addaudithook(private_only)
    cfg = dict(host='127.0.0.1', port=3306, database='callharu_dev', user='callharu_dev',
               password=(ROOT/'.home/remote-dev.key').read_text().strip())
    with pymysql.connect(**cfg, connect_timeout=4) as db:
        cur = db.cursor()
        cur.execute('SELECT DATABASE(),SUBSTRING_INDEX(CURRENT_USER(),"@",1),@@hostname')
        if cur.fetchone() != ('callharu_dev', 'callharu_dev', 'deaf0ef3b947'):
            raise RuntimeError('Development DB mismatch')
    DATA.mkdir(parents=True, exist_ok=True)
    from shared.db import sqlstore
    sqlstore.local_binding = (DATA.resolve(), cfg)
    import dev_maria

    def dump(path):
        with path.open('xb') as out:
            subprocess.run(['/usr/bin/mariadb-dump','--no-defaults','-h127.0.0.1','-ucallharu_dev',
                            '--single-transaction','--quick','--hex-blob','--no-tablespaces',
                            '--ignore-table-data=callharu_dev.portal_sessions',
                            '--ignore-table-data=callharu_dev.admin_sessions','callharu_dev'],
                           env=dict(os.environ, MYSQL_PWD=cfg['password']), stdout=out,
                           check=True, timeout=120)
        if b'Dump completed' not in path.read_bytes()[-256:]:
            raise ValueError('Incomplete development dump')
    dev_maria.dump = dump


def create():
    configure()
    from admin.policies import policy_center as center
    from shared.auth import policy_access as access
    from admin.monitoring import case_lab
    from app import callharu_portal as portal
    import local_admin
    portal.DB = DATA/'callharu-beta.sqlite'
    portal.ADMIN = center.DB = DATA/'policy_center.sqlite'
    case_lab.DB = DATA/'case_lab.sqlite'
    portal.lead_desk.AUTH_PORT = 8030
    portal.COOKIE = 'callharu_lab_customer'
    if access.COOKIE != 'callharu_lab_staff':
        raise RuntimeError('Isolated session required')
    from admin.monitoring import compare_calls as lab, parking_live as parking
    app = lab.app
    routes = app.router.routes
    policy = next(r.endpoint for r in routes if r.path == '/admin')
    routes[:] = [r for r in routes if r.path not in ('/admin','/sidebar.js','/phone/stream')]
    app.get('/admin/policies')(policy)
    app.get('/admin/local')(parking.page)
    routes.extend(r for r in parking.app.routes if r.path in
                  ('/call','/local-policy','/project-greeting/{pid}'))
    local_admin.install(app, portal, ROOT)

    @app.get('/sidebar.js')
    def sidebar():
        return FileResponse(ROOT/'admin/console_tools.js', media_type='text/javascript')

    @app.get('/admin/ready')
    def ready():
        def status(f):
            return 'loading' if not f.done() else 'error' if f.exception() else 'ready'
        return dict(voice=status(app.state.voice_ready), model=status(app.state.reasoner))

    app.mount('', portal.app)
    public = {'/admin','/admin/console.js','/admin/console.css','/PretendardVariable.woff2',
              '/admin/policies','/sidebar.js','/feature-help.js','/policy-mic.js','/leads'}
    async def guarded(scope, receive, send):
        conn = HTTPConnection(scope)
        path = scope['path']
        ws = scope['type'] == 'websocket'
        origin = conn.headers.get('origin')
        invalid = conn.headers.get('host') != HOST or origin not in (None, ORIGIN)
        if ws or scope.get('method') not in ('GET','HEAD'):
            invalid |= origin != ORIGIN
        if invalid or path.startswith(('/phone/', '/phone-dev/', '/policy-auth/setup')):
            if ws:
                return await send(dict(type='websocket.close',code=1008))
            return await JSONResponse({'detail':'개발 전용 접근 제한'},403)(scope,receive,send)
        token = access.session.set(access.digest(conn.cookies.get(access.COOKIE,'')))
        try:
            if ws or (path not in public and not path.startswith(('/policy-auth/', '/project-', '/api/','/assets/'))):
                with center.connection() as db:
                    actor = access.identity(db,optional=True)
                if not actor or not actor['admin']:
                    if ws:
                        return await send(dict(type='websocket.close',code=1008))
                    return await JSONResponse({'detail':'통합 관리자 로그인이 필요합니다.'},403)(scope,receive,send)
            await app(scope,receive,send)
        finally:
            access.session.reset(token)
    return app, guarded, parking, lab


async def run():
    app, guarded, parking, lab = create()
    # Explicit model startup only. Never launch phone or notification workers.
    from shared.setup_policy import LocalModel
    def voice():
        lab.stream_calls.recognizer()
        lab.synthesizer()
    app.state.voice_ready = asyncio.create_task(asyncio.to_thread(voice))
    app.state.reasoner = asyncio.create_task(asyncio.to_thread(LocalModel, startup_timeout=240))

    async def engine():
        await app.state.voice_ready
        e = object.__new__(parking.Engine)
        e.recognizer = lab.stream_calls.recognizer()
        e.tts, styles = lab.synthesizer()
        e.styles = styles[:2]
        e.voices = dict(zip(('F1','M1','F2'),styles))
        e.lock = threading.Lock()
        e.llm = await app.state.reasoner
        app.state.engine = parking.app.state.engine = e
        print('Development models ready',flush=True)

    async def warmup():
        try:
            await engine()
        except Exception as error:
            print('Offline model unavailable:', type(error).__name__, flush=True)

    def server(handler, port):
        return uvicorn.Server(uvicorn.Config(handler,host='127.0.0.1',port=port,
                              lifespan='off',proxy_headers=False,access_log=False))
    ipc = Path('/run/manager/admin.sock')
    ipc.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as sock:
        sock.bind(str(ipc))
        ipc.chmod(0o600)
        await asyncio.gather(server(guarded,8030).serve(sockets=[sock]),
                             server(parking.app,8016).serve(),warmup())


if __name__ == '__main__':
    sys.path[:0] = [str(ROOT), str(ROOT / 'scripts/start/local')]
    asyncio.run(run())
