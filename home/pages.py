"""The public Callharu page (dev.callharu.kr, callharu.kr): /, /features, /demo, /faq and its files.

The customer portal's application serves it (app/callharu_portal.py calls install), so its
request checks and response headers apply here too."""
import re
from pathlib import Path

from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from app.settings import social
from shared.config import hosts

SITE = Path(__file__).parent


def install(portal):
    app = portal.app

    @app.get('/')
    @app.get('/features')
    @app.get('/demo')
    @app.get('/faq')
    def landing():
        # The public CallHaru page. Its login button shows because a login page is served.
        html=(SITE/'index.html').read_text(encoding='utf8')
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

    @app.get('/portal')
    @app.get('/registration')
    def old_landing(req:Request):
        # The page's earlier addresses. Links and bookmarks with them still arrive.
        return RedirectResponse('/'+('?'+req.url.query if req.url.query else ''))

    @app.get('/site.js')
    def landing_script():
        # Here the example answers come with their recordings.
        return Response((SITE/'site.js').read_bytes().replace(b"api('options')",b"api('haru-options')"),media_type='text/javascript')

    @app.get('/haru.css')
    @app.get('/haru.png')
    @app.get('/haru-logo.png')
    def landing_asset(req:Request):
        name = req.url.path[1:]
        return FileResponse(SITE / name if name == 'haru.css' else SITE.parent / 'shared/assets/logos' / name)

    @app.get('/haru-audio/{file}')
    def landing_audio(file:str):
        if not re.fullmatch(r'haru-\d\d\.mp3',file) or not (SITE/'audio'/file).is_file():raise HTTPException(404)
        return FileResponse(SITE/'audio'/file,media_type='audio/mpeg')

    @app.get('/api/haru-options')
    def haru_options():
        from labs.haru_preview import with_voice
        return dict(portal.options(),examples=with_voice(portal.EXAMPLES))
