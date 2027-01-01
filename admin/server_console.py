"""Bind the shared console to the server portal, policy sessions and model workers."""
import asyncio
import os
import subprocess
import sys
import threading
from pathlib import Path

from fastapi import Depends, HTTPException, WebSocketException
from starlette.requests import HTTPConnection
from starlette.routing import WebSocketRoute

from admin.monitoring import compare_calls as lab
from shared.auth import policy_access as access
from scripts.start.local import local_admin
from shared.db import sqlstore

ROOT = Path(__file__).resolve().parents[1]


def dump(path):
    cfg = sqlstore.settings()
    name = cfg['database']
    if name not in ('callharu', 'callharu_dev', 'callharu_prod'):
        raise HTTPException(503, '공유 DB 설정을 확인하세요.')
    with path.open('xb') as out:
        subprocess.run([
            'mariadb-dump', '--no-defaults', '-h', cfg['host'], '-P', str(cfg['port']),
            '-u', cfg['user'], '--single-transaction', '--quick', '--hex-blob',
            '--no-tablespaces', '--skip-triggers', f'--ignore-table-data={name}.admin_sessions',
            f'--ignore-table-data={name}.portal_sessions', name,
        ], stdout=out, env={'PATH': os.environ['PATH'], 'MYSQL_PWD': cfg['password']},
            timeout=180, check=True)
    with path.open('rb') as stream:
        stream.seek(max(0, path.stat().st_size - 512))
        if b'Dump completed' not in stream.read():
            raise HTTPException(500, '백업이 완료되지 않았습니다.')


async def staff(conn: HTTPConnection):
    ws = conn.scope['type'] == 'websocket'
    host = conn.headers.get('host', '')
    online = access.public(conn)
    origin = ('https://' if online else 'http://') + host
    supplied = conn.headers.get('origin')
    if (not online and host not in ('127.0.0.1:8017', 'localhost:8017', 'testserver')
            or supplied not in (None, origin)
            or (ws or conn.scope.get('method') != 'GET') and supplied != origin):
        if ws:
            raise WebSocketException(1008)
        raise HTTPException(403)
    session = conn.cookies.get(access.COOKIE, '')
    token = access.session.set(access.digest(session))
    try:
        try:
            await asyncio.to_thread(local_admin.authorized)
        except HTTPException:
            if ws:
                raise WebSocketException(1008)
            raise
        conn.scope['callharu_admin'] = True
        current = lab.server_session.set(session)
        try:
            yield
        finally:
            lab.server_session.reset(current)
    finally:
        access.session.reset(token)


def install(app, portal, get_shop):
    def state(key):
        task = getattr(app.state, key, None)
        if not task or task.cancelled():
            return 'unavailable'
        if not task.done():
            return 'loading'
        return 'error' if task.exception() else 'ready'

    def ready():
        return dict(voice=state('voice_ready'), model=state('reasoner'))

    def models():
        status = ready()
        return all(v == 'ready' for v in status.values()), '음성 {voice} · 답변 {model}'.format(**status)

    local_admin.install(app, portal, ROOT, get_shop=get_shop, dump=dump, model_status=models)
    protected = [Depends(staff)]
    app.get('/admin/ready', dependencies=protected)(ready)

    @app.post('/admin/quality-ticket', dependencies=protected)
    def quality_ticket():
        from admin import quality_link
        from app import api_test
        return quality_link.issue(portal, api_test)

    # Share selected tools, never the lab application lifespan or its phone handlers.
    pages = {'/quality', '/quality.js', '/cases.js', '/cases/state', '/cases/log/{number}',
             '/cases/policy', '/cases/preview', '/cases/examples', '/status', '/sample',
             '/stream', '/mic.js', '/recordings', '/recordings/learning', '/analysis.js',
             '/cost.js', '/replay.js', '/training', '/training/state', '/training/disable',
             '/project-options/{pid}/voice-trials', '/project-options/{pid}/voice-trials/{tid}/{seq}/{phase}'}
    sockets = {'/compare', '/stream-call', '/recordings/analyze', '/training/run', '/operator/{pid}/{key}'}

    def register(source):
        for route in source.routes:
            if route.path in pages:
                app.add_api_route(route.path, route.endpoint, methods=list(route.methods), dependencies=protected)
            elif route.path in sockets and isinstance(route, WebSocketRoute):
                app.add_api_websocket_route('/phone/admin' + route.path, route.endpoint, dependencies=protected)

    register(lab.app)
    app.get('/admin/engines', dependencies=protected)(lab.home)
    if sys.platform == 'win32':
        return  # Server-only speech libraries are unavailable on Windows.
    from admin.monitoring import parking_live as parking

    async def engine():
        if hasattr(parking.app.state, 'engine'):
            return
        if not models()[0]:
            raise HTTPException(503, '음성 모델 준비 중입니다.')
        # Use the phone service's already loaded models instead of loading another copy.
        e = object.__new__(parking.Engine)
        e.recognizer = lab.stream_calls.recognizer()
        e.tts, styles = lab.synthesizer()
        e.styles = styles[:2]
        e.voices = dict(zip(('F1', 'M1', 'F2'), styles))
        e.lock = threading.Lock()
        e.llm = app.state.reasoner.result()
        parking.app.state.engine = e

    app.get('/admin/local', dependencies=protected)(parking.page)
    app.post('/local-policy', dependencies=protected)(parking.preview_local_policy)
    dependencies = [*protected, Depends(engine)]
    app.get('/project-greeting/{pid}', dependencies=dependencies)(parking.greeting_audio)
    app.add_api_websocket_route('/phone/admin/call', parking.simulate, dependencies=dependencies)
