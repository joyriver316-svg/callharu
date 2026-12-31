"""Local management and signed KAT routes, in front of the customer portal."""
import os
import audioop
from shared.db import sqlstore
import base64
import io
import re
import json
import wave
import secrets

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse
from starlette.datastructures import Headers

from admin.policies import policy_center
from phone.kat import kat_phone

HOST = '127.0.0.1:8030'
DEV_PHONE = '/phone-dev/stream'


def configure_phone(root):
    # Keep the development signing key separate from production credentials.
    key = root / '.home' / 'local-kat.key'
    if not key.exists():
        with key.open('x', encoding='ascii') as f:
            f.write(secrets.token_urlsafe(32))
    os.environ['CG_KAT_SECRET_FILE'] = str(key)


class PortalSpeech:
    """Convert the KAT voice format to and from the existing developer speech client."""
    def __init__(self, portal):
        self.portal = portal

    def synthesize(self, text, profile=None):
        settings = profile or policy_center.DEFAULT_PROFILE
        encoded = self.portal.speech.audio(text, settings['voice'], settings['speed'])
        with wave.open(io.BytesIO(base64.b64decode(encoded)), 'rb') as wav:
            if wav.getsampwidth()!=2 or wav.getnchannels()!=1:
                raise ValueError('Expected 16-bit mono speech')
            pcm = wav.readframes(wav.getnframes())
            return audioop.ratecv(pcm, 2, 1, wav.getframerate(), 8000, None)[0]

    def answer(self, call, heard, row):
        from phone.inbound import inbound_phone
        import local_learning
        if heard:
            booking=inbound_phone.booking_turn(call,row,heard)
            if booking is not None:
                return booking
        if not hasattr(call, 'approved_shop'):
            with policy_center.connection() as db:
                record = None
                if sqlstore.has(db,'phone_snapshots'):
                    record = db.execute("SELECT data FROM phone_snapshots WHERE project=? AND revision=?",
                                        (call.p['id'],call.p['revision'])).fetchone()
            call.approved_shop = local_learning.Shop.from_snapshot(json.loads(record[0])) if record else None
        if not call.approved_shop or not heard:
            return inbound_phone.respond(call,b'',row,heard=heard)
        row['text'] = heard
        result = call.approved_shop.resolve(heard)
        call.heard = heard
        call.plan = '가게 정보'
        call.result = ''
        call.evidence = [] if result['review'] else [dict(name='매장 상담 자료',place=result['topic'],
                         version=call.p['revision'],text=result['answer'])]
        return result['answer']

    def recognize(self, pcm, sector):
        audio = audioop.ratecv(pcm, 2, 1, 24000, 16000, None)[0]
        try:
            return self.portal.speech.listen(audio, sector)
        except HTTPException as exc:
            if exc.status_code==422:
                return ''
            raise


def local_service(portal, root):
    service = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    from local_admin import install
    policy_center.install(service, True, page_path="/admin/policies")  # includes /phone/stream
    service.state.portal_speech = PortalSpeech(portal)
    portal.app.state.portal_speech = service.state.portal_speech   # the trial conversation by microphone runs on the portal
    service.add_api_websocket_route(DEV_PHONE, kat_phone.stream)

    @service.get(DEV_PHONE)
    def websocket_only():
        return PlainTextResponse('WebSocket only', 426)

    # '/' is the public page, as on the servers (home/pages.py, mounted below with the portal).

    @service.get('/sidebar.js')
    def sidebar():
        return FileResponse(root / 'admin/sidebar.js', media_type='text/javascript')

    @service.get('/feature-help.js')
    def help_script():
        return FileResponse(root / 'admin/feature-help.js', media_type='text/javascript')

    @service.get('/PretendardVariable.woff2')
    def font():
        return FileResponse(root / 'shared/assets/fonts/PretendardVariable.woff2', media_type='font/woff2')

    portal.lead_desk.AUTH_PORT = 8030
    install(service, portal, root)
    service.mount('', portal.app)

    async def loopback(scope, receive, send):
        if scope['type'] in ('http', 'websocket'):
            headers = Headers(scope=scope)
            invalid = headers.get('host') != HOST or headers.get('origin', 'http://' + HOST) != 'http://' + HOST
            path = scope['path']
            if scope['type'] == 'websocket':
                if invalid or (path not in (kat_phone.PATH, DEV_PHONE) and not path.startswith('/phone/talk/')):
                    return await send({'type': 'websocket.close', 'code': 1008})
            elif invalid:
                return await PlainTextResponse('Invalid origin', 403)(scope, receive, send)
            elif (path.startswith(('/policy-auth', '/project-')) and scope['method'] not in ('GET','HEAD')
                  and not path.startswith('/policy-auth/console/')
                  and not re.fullmatch(r'/project-options/[0-9]+/members',path)
                  and path not in ('/policy-auth/login', '/policy-auth/logout', '/policy-auth/setup',
                                   '/policy-auth/accounts', '/policy-auth/password')):
                return await JSONResponse({'detail':'개발 환경에서 이 설정은 조회 전용입니다.'}, 403)(scope, receive, send)
        await service(scope, receive, send)

    return loopback
