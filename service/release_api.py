"""Read/stage via a private development socket. Review and imports require staff."""
import json
import logging
import socketserver
import threading
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Depends, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from core.consultation import quality_release as engine
from service.quality_release import Registry, check

ADMIN = Path(__file__).resolve().parents[1] / 'admin'
URL = '/admin/quality-releases'
logger = logging.getLogger(__name__)


def bridge(registry, folder):
    check(registry.dev, '개발 서버 전용입니다.', 403)
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / 'dev.sock'
    if path.is_socket():
        path.unlink()

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(10)
            try:
                data = json.loads(self.rfile.readline(65537))
                if data['action'] == 'state':
                    value = registry.state()
                elif data['action'] == 'stage':
                    value = registry.stage(data['body'], '품질센터 · ' + data['actor'])
                elif data['action'] == 'prompts':
                    from phone.kat import prompt_editor
                    value = prompt_editor.execute(data['body'], data['actor'])
                elif data['action'] == 'intent-reviews':
                    from phone.kat import intent_reviews
                    value = intent_reviews.execute(data['body'], data['actor'])
                else:
                    raise HTTPException(403, '승인은 관리자 화면에서 진행하세요.')
                result = dict(value=value)
            except HTTPException as exc:
                result = dict(error=exc.detail, status=exc.status_code)
            except Exception:
                logger.exception('Quality validation failed')
                result = dict(error='개발 엔진 검증에 실패했습니다.', status=503)
            self.wfile.write(engine.canonical(result) + b'\n')

    server = socketserver.UnixStreamServer(str(path), Handler)
    path.chmod(0o600)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def configure():
    dev = engine.mode() == 'dev'
    signer = trust = None
    try:
        if dev:
            key = serialization.load_pem_private_key((engine.KEYS / 'quality-sign.pem').read_bytes(), password=None)
            if isinstance(key, Ed25519PrivateKey):
                signer = key
        else:
            trust = engine.public_key()
    except (OSError, ValueError, TypeError):
        logger.warning('No usable release key. Approval or import is disabled.')
    return Registry(engine.ROOT, dev, signer, trust)


def execute(registry, data):
    from scripts.start.local import local_admin
    actor = local_admin.authorized()
    action, uid = data.get('action'), data.get('id')
    if action == 'state':
        return registry.state()
    if action == 'export':
        return registry.export(uid)
    if action == 'preview' and not registry.dev:
        return registry.verify(data.get('bundle'))
    if action == 'activate':
        registry.activate(uid, actor)
    elif action in ('approve', 'reject'):
        registry.review(uid, actor, action == 'approve')
    elif action == 'import':
        registry.import_version(data.get('bundle'), actor)
    elif action == 'rollback':
        check(type(data.get('project')) is int, '매장을 확인하세요.', 422)
        registry.rollback(data['project'], uid, actor)
    else:
        raise HTTPException(422, '지원하지 않는 작업입니다.')
    return registry.state()


def install(app, staff):
    if not engine.mode():
        return
    registry = configure()
    if registry.dev:
        def start():
            app.state.release_bridge = bridge(registry, engine.ROOT.parent / 'quality-bridge')

        def stop():
            server = app.state.release_bridge
            server.shutdown()
            server.server_close()

        app.router.add_event_handler('startup', start)
        app.router.add_event_handler('shutdown', stop)

    # Static shell contains no private data. staff checks the session, host and origin
    # on every request for data, including the initial state.
    @app.get(URL)
    def page():
        return FileResponse(ADMIN / 'releases.html', headers={'Cache-Control': 'no-store'})

    @app.get(URL + '.js')
    def script():
        return FileResponse(ADMIN / 'releases.js', media_type='text/javascript')

    @app.get(URL + '.css')
    def styles():
        return FileResponse(ADMIN / 'releases.css')

    @app.post(URL, dependencies=[Depends(staff)])
    async def command(request: Request):
        size = request.headers.get('content-length', '')
        check(request.headers.get('content-type') == 'application/json' and size.isdigit()
              and int(size) <= 65536, '올바른 승인 파일을 선택하세요.', 422)
        try:
            data = await request.json()
        except ValueError:
            raise HTTPException(422, '올바른 JSON 파일을 선택하세요.') from None
        check(isinstance(data, dict), '요청 형식을 확인하세요.', 422)
        return await run_in_threadpool(execute, registry, data)
