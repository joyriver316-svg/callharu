"""Caller home at / and owner introduction at /business on the same Callharu host.

The customer portal's application serves it (app/callharu_portal.py calls install), so its
request checks and response headers apply here too."""
import re
from pathlib import Path

from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.settings import social
from shared.config import hosts

SITE = Path(__file__).parent
TALK = SITE.parent / 'talk'
TALK_HTML = (TALK / 'index.html').read_text(encoding='utf8').replace(
    '<script src="pwa/entry.js"></script>',
    '<link rel="manifest" href="/pwa/callharu.json">'
    '<link rel="apple-touch-icon" href="/pwa/haru-180.png">'
    '<script defer src="/pwa/install.js"></script>')
TALK_FILES = set(re.findall(r'(?:href|src)="([a-zA-Z0-9_/.-]+\.(?:js|css))"', TALK_HTML))
TALK_FILES.update(('assets/roles.js', 'assets/roles.css'))


def install(portal):
    app = portal.app

    def page(html):
        test=' data-test="1"' if portal.members.testing() else ''
        # Signing in and joining happen on the shop's address when the server names another one
        # for it: a sign-in on this address would not be known there. Usually both are one address.
        shop=hosts.address(hosts.APP)
        if shop==hosts.address(hosts.HOME):shop=''
        login=f'https://{shop}/login' if shop else '/login'
        join=f' data-join="{login}#join"' if shop else ''
        # With a key for Kakao, Naver or Google, joining is by their button on the login page.
        if social.ready():test+=' data-social="1"'
        return HTMLResponse(html.replace('<html lang="ko">',f'<html lang="ko" data-login="{login}"{join}{test}>'))

    @app.get('/')
    def caller_home():
        html = TALK_HTML.replace('<title>Callharu TALK</title>', '<title>콜하루 | Callharu TALK</title>')
        html = html.replace('href="../shared/assets/logos/haru-logo.png"', 'href="/haru-logo.png"')
        html = html.replace('href="assets/', 'href="/talk/assets/')
        html = re.sub(r'src="(?!/)', 'src="/talk/', html)
        html = html.replace('<script defer src="/talk/main.js">',
                            '<link rel="stylesheet" href="/talk/assets/roles.css">'
                            '<script defer src="/talk/assets/roles.js"></script>'
                            '<script defer src="/talk/main.js">')
        return page(html)

    @app.get('/sw.js')
    def worker():
        return FileResponse(TALK / 'sw.js', media_type='text/javascript')

    @app.get('/pwa/{file}')
    def pwa_asset(file: str, request: Request):
        # Browsers can read the manifest or touch icon before deferred scripts run.
        if request.url.hostname in ('dev.callharu.kr', 'localhost', '127.0.0.1', '::1'):
            file = {'callharu.json':'callharu-dev.json', 'haru-180.png':'haru-dev-180.png'}.get(file, file)
        types = {'js': 'text/javascript', 'png': 'image/png', 'json': 'application/manifest+json',
                 'css': 'text/css', 'html': 'text/html'}
        path = TALK / 'pwa' / file
        if not re.fullmatch(r'[a-z0-9-]+\.(js|css|html|json|png)', file) or not path.is_file():
            raise HTTPException(404)
        return FileResponse(path, media_type=types[path.suffix[1:]])

    @app.get('/talk/{file:path}')
    def talk_file(file: str):
        if file in ('assets/store_intake.js', 'assets/store_industry.js'):
            return FileResponse(SITE.parent / 'app/stores' / Path(file).name, media_type='text/javascript')
        if file.startswith('/') or file not in TALK_FILES:
            raise HTTPException(404)
        return FileResponse(TALK / file)

    @app.get('/shared/assets/fonts/PretendardVariable.woff2')
    def talk_font():
        return FileResponse(SITE.parent / 'shared/assets/fonts/PretendardVariable.woff2')

    @app.get('/business')
    def introduction(request: Request):
        if 'apply' not in request.query_params and portal.members.access_role(portal, request) == 'owner':
            return RedirectResponse('/app', 307)
        return landing()

    @app.get('/features')
    @app.get('/demo')
    @app.get('/faq')
    def landing():
        return page((SITE/'index.html').read_text(encoding='utf8'))

    @app.get('/portal')
    @app.get('/registration')
    def old_landing(req:Request):
        # The page's earlier addresses. Links and bookmarks with them still arrive.
        return RedirectResponse('/business'+('?'+req.url.query if req.url.query else ''))

    @app.get('/site.js')
    def landing_script():
        # Here the example answers come with their recordings.
        return Response((SITE/'site.js').read_bytes().replace(b"api('options')",b"api('haru-options')"),media_type='text/javascript')

    @app.get('/haru.css')
    @app.get('/shared/assets/logos/haru-logo.png')
    @app.get('/haru.png')
    @app.get('/haru-logo.png')
    def landing_asset(req:Request):
        name = req.url.path.rsplit('/', 1)[-1]
        return FileResponse(SITE / name if name == 'haru.css' else SITE.parent / 'shared/assets/logos' / name)

    @app.get('/haru-audio/{file}')
    def landing_audio(file:str):
        if not re.fullmatch(r'haru-\d\d\.mp3',file) or not (SITE/'audio'/file).is_file():raise HTTPException(404)
        return FileResponse(SITE/'audio'/file,media_type='audio/mpeg')

    @app.get('/api/haru-options')
    def haru_options():
        from labs.haru_preview import with_voice
        return dict(portal.options(),examples=with_voice(portal.EXAMPLES))
