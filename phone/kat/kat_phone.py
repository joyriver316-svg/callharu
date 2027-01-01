"""KAT Cloud media stream: one WebSocket per phone call, G.711 8 kHz in both directions.

A prepared TALK call selects its project and language before the four-digit service gate.
Direct callers on the shared line may request a text link. The stream is then bridged onto inbound_phone.Call, so a call that arrives through KAT is answered,
recorded and listed like one that arrives through Asterisk. Settings come from the environment:

  CG_KAT_SECRET or CG_KAT_SECRET_FILE   webhook signing secret (whsec_...); unsigned calls are refused
  CG_KAT_PROJECT                        project that answered every call before service codes; it is
                                        given the code CG_KAT_DEFAULT_CODE (0000) while no code exists
  NAVER_CLOVA_CLIENT_ID / _SECRET       use Naver speech instead of the local models (optional)
  CG_KAT_SPEECH=local                   the server's own models are the default phone voice; the
                                        administrators' choice in the system settings overrides it
"""
import asyncio
import base64
import hashlib
import hmac
import io
import json
import logging
import os
import re
import struct
import time
import uuid
import warnings
import wave
from collections import deque
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from phone import call_timing as timing
from phone.inbound import inbound_phone as phone
from voice.tts import naver_voice
from phone.handoff import phone_handoff as handoff
from admin.policies import policy_center as c
from phone.inbound import service_codes as codes, talk_calls
from phone.kat.kat_gate import Gate, TEXT as GATE_TEXT
from phone.kat import interpretation, prompt_bank

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import audioop  # Python 3.11, the version this project runs on

log = logging.getLogger(__name__)
PATH = "/phone/stream"
NAVER = "https://naveropenapi.apigw.ntruss.com/"


def secret():
    file = os.getenv("CG_KAT_SECRET_FILE")
    if file:
        with suppress(OSError):
            return Path(file).read_text(encoding="utf-8").strip()
        return ""
    return os.getenv("CG_KAT_SECRET", "").strip()


def signed(key, headers, now=None):
    """KAT signs "<timestamp>.<call id>.<stream id>" with HMAC-SHA256 and sends it as v1=<hex>."""
    stamp = (headers.get("x-webhook-timestamp") or "").strip()
    if not key or not stamp.isdigit() or abs((now or time.time()) - int(stamp)) > 300:
        return False
    body = f"{stamp}.{headers.get('x-kat-call-id', '')}.{headers.get('x-kat-stream-id', '')}"
    expected = "v1=" + hmac.new(key.encode(), body.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), (headers.get("x-webhook-signature") or "").strip().encode())


def naver(path, body, kind):
    request = Request(NAVER + path, data=body, headers={
        "X-NCP-APIGW-API-KEY-ID": os.environ["NAVER_CLOVA_CLIENT_ID"],
        "X-NCP-APIGW-API-KEY": os.environ["NAVER_CLOVA_CLIENT_SECRET"],
        "Content-Type": kind,
    })
    with urlopen(request, timeout=15) as response:
        return response.read()


def speak(text):
    """Naver TTS as 8 kHz 16-bit mono PCM, the rate the phone line carries."""
    audio = naver("tts-premium/v1/tts", urlencode({
        "speaker": os.getenv("CG_KAT_SPEAKER", "nara"), "speed": "0", "sampling-rate": "8000",
        "format": "wav", "text": text}).encode(), "application/x-www-form-urlencoded; charset=UTF-8")
    with wave.open(io.BytesIO(audio)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (8000, 1, 2):
            raise ValueError("unexpected TTS format")
        return w.readframes(w.getnframes())


def transcribe(pcm, rate=24000):
    """Naver's words for this sound, as it writes them."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return json.loads(naver("recog/v1/stt?lang=Kor", buf.getvalue(), "application/octet-stream")).get("text", "")


def recognize(pcm, rate=24000):
    # Same shape as the local recognizer's output, which the policy rules are written against.
    return re.sub(r"[^가-힣0-9%]", "", transcribe(pcm, rate))


CHOICE = dict(at=0.0, naver=True)


def cloud():
    """True when Naver speech answers the call; False for the models installed on this server.

    Administrators choose in the system settings (speech). The answer is kept for a few seconds
    so a call does not ask the database before every sentence.
    """
    if not naver_voice.configured():
        return False
    if time.monotonic() - CHOICE["at"] > 5:
        from admin.operations import system_settings
        try:
            CHOICE["naver"] = system_settings.current()["speech"] == "naver"
        except Exception:  # settings unreadable: keep the last choice, at first the default
            if not CHOICE["at"]:
                CHOICE["naver"] = system_settings.DEFAULT["speech"] == "naver"
        CHOICE["at"] = time.monotonic()
    return CHOICE["naver"]


class Call(phone.Call):
    language = 'ko'
    prepared = True
    intent_audio = None

    def fixed(self, text):
        if self.intent_audio and self.intent_audio[0] == text:
            return True
        return self.prepared and prompt_bank.fixed(self.project.p, text)

    async def say(self, text):
        try:
            await super().say(text)
        except interpretation.SpeechUnavailable:
            # No unverified answer and no Korean fallback on an interpreted call.
            log.warning('TALK speech interrupted (%s)', self.language)
            await super().say(interpretation.UNAVAILABLE)
            raise ConnectionError('Interpretation unavailable') from None

    def voice(self, text, profile=None):
        if self.intent_audio and self.intent_audio[0] == text:
            _, pcm = self.intent_audio
            if pcm is not None:
                timing.mark("tts_engine_chosen", tts_engine="registered")
                return pcm
            timing.mark("tts_engine_chosen", tts_engine="intent")
            try:
                if self.language == 'ko':
                    return announce(text)
                from voice.providers import openai_voice
                return openai_voice.speak(text, language=self.language)
            except interpretation.PROVIDER_ERRORS as exc:
                raise interpretation.SpeechUnavailable('Intent speech unavailable') from exc
        if self.prepared and prompt_bank.enabled():
            pcm = prompt_bank.playback(text, self.language, self.project.p)
            if pcm is not None:
                timing.mark("tts_engine_chosen", tts_engine="registered")
                return pcm
        if self.language != 'ko':
            timing.mark("tts_engine_chosen", tts_engine="openai")
            return interpretation.audio(text, self.language, getattr(self.project, 'p', None))
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:
            timing.mark("tts_engine_chosen", tts_engine="portal")
            return speech.synthesize(text, profile or self.project.p['profile'])
        if not cloud():
            return super().voice(text)
        timing.mark("tts_engine_chosen", tts_engine="naver")
        return speak(text)

    def policy_answer(self, pcm, row, heard=None):
        from phone.inbound import demo_shops
        base = (super().answer(pcm, row) if heard is None
                else phone.respond(self.project, pcm, row, heard=heard))
        if self.prepared and prompt_bank.enabled() and demo_shops.development():
            from phone.kat import intent_engine
            try:
                return intent_engine.respond(self, row, base)
            except (OSError, ValueError, KeyError, TypeError):
                log.warning('Intent routing unavailable, retaining policy response')
        return base

    def answer(self, pcm, row):
        self.intent_audio = None
        speech = getattr(self.app.state, 'portal_speech', None)
        if self.language != 'ko':
            from voice.providers import openai_voice
            try:
                text = openai_voice.transcribe(pcm, language=self.language.split('-')[0])
                timing.mark("stt_first", stt_engine="openai")
                heard = openai_voice.interpret(text, talk_calls.LANGUAGES[self.language], 'Korean') if text.strip() else ''
            except interpretation.PROVIDER_ERRORS:
                log.warning('TALK recognition unavailable (%s)', self.language)
                heard = ''
            if speech:
                return speech.answer(self.project, heard, row)
            return self.policy_answer(pcm, row, heard)
        if speech:
            heard = speech.recognize(pcm, self.project.p['category'])
            timing.mark("stt_first", stt_engine="portal")
            return speech.answer(self.project, heard, row)
        if not cloud():
            return self.policy_answer(pcm, row)
        heard = recognize(pcm)
        timing.mark("stt_first", stt_engine="naver")
        return self.policy_answer(pcm, row, heard)


class Line:
    """Stands in for the AudioSocket writer: PCM frames written by Call leave as KAT media messages."""

    def __init__(self, ws, stream, encode):
        self.ws, self.stream, self.encode = ws, stream, encode
        self.frames = []

    def write(self, data):
        kind, n = struct.unpack("!BH", data[:3])
        if kind == 16:
            self.frames.append(data[3:3 + n])

    async def drain(self):
        frames, self.frames = self.frames, []
        for pcm in frames:
            await self.ws.send_text(json.dumps(dict(event="media", streamSid=self.stream, media=dict(
                payload=base64.b64encode(self.encode(pcm, 2)).decode()))))


async def pump(ws, reader, decode, arrivals=None):
    """Feed the caller's audio and keys to Call.listen in the AudioSocket framing it reads.

    arrivals, when given, receives the time each frame arrived, one entry per frame fed.
    """
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            at = timing.now()
            kind = msg.get("event")
            if kind == "media" and msg["media"].get("track", "inbound") != "agent":
                pcm = decode(base64.b64decode(msg["media"]["payload"]), 2)
                for i in range(0, len(pcm), 320):
                    part = pcm[i:i + 320]
                    reader.feed_data(struct.pack("!BH", 16, len(part)) + part)
                    if arrivals is not None:
                        arrivals.append(at)
            elif kind == "dtmf":
                digit = str(msg["dtmf"].get("digit", ""))[:1].encode()
                reader.feed_data(struct.pack("!BH", 3, len(digit)) + digit)
                if arrivals is not None:
                    arrivals.append(at)
            elif kind == "stop":
                return
    except (WebSocketDisconnect, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        pass
    finally:
        reader.feed_data(bytes(3))
        reader.feed_eof()


def project(pid):
    with c.connection() as db:
        p = c.project(db, pid)
        if not p["active"]:
            raise HTTPException(409, "inactive project")
        # KAT has no dialplan to hand the call back to, so a transfer request is recorded for staff.
        line = dict(handoff.options(db, p), target="")
    call = c.ProjectCall(dict(projectId=pid, revision=p["revision"], question="전화 문의", limit=5))
    from phone.inbound import demo_shops
    demo_shops.attach(call)
    call.line = line
    return call


def announce(text):
    """A gate announcement in the voice that answers the phone, as 8 kHz PCM."""
    return speak(text) if cloud() else phone.synth(text, c.DEFAULT_PROFILE)


def service(code):
    """The service a caller's code names, ready to answer, or None. Runs in a worker thread."""
    found = codes.find(code)
    if not found:
        return None
    if found["handler"] not in HANDLERS:
        return log.warning("KAT service code %s names an unknown handler: %s", code, found["handler"])
    if found["handler"] == "local":
        try:
            found["call"] = project(found["project"])
        except HTTPException as error:  # the project was removed or switched off
            return log.warning("KAT service code %s cannot answer: project %s %s", code, found["project"], error.detail)
        found["label"] = "%s %s" % (found["call"].p["code"], found["call"].p["label"])
    return found


async def answer_locally(ws, start, sid, service):
    """Service handler: this process answers with the service's project settings.

    A handler receives the accepted socket, KAT's start message, the stream id and the service
    row, and owns every later message until the call ends. Register others in HANDLERS (for
    example one that relays the socket to a service's own backend) and name them in
    service_codes.handler.
    """
    hub = ws.app.state.phone
    task = asyncio.current_task()
    call, pid = service["call"], service["project"]
    alaw = "alaw" in (start.get("mediaFormat") or {}).get("encoding", "")
    if len(hub.active) >= handoff.LIMIT or sum(p == pid for p, _ in hub.active.values()) >= call.line["capacity"]:
        if 'language' in service:
            gate = make_gate(ws, start, sid, alaw)
            if service['language'] == 'ko':
                busy = await gate.audio('talk_busy')
            else:
                source = prompt_bank.playback if prompt_bank.enabled() else interpretation.audio
                pcm = await asyncio.to_thread(source, GATE_TEXT['talk_busy'], service['language'])
                busy = audioop.lin2ulaw(pcm, 2)
            await gate.player.play(busy)
        return log.warning("KAT call refused: all lines busy")
    key = uuid.uuid4().hex
    hub.active[task] = (pid, key)
    reader = asyncio.StreamReader()
    arrivals = deque() if timing.enabled() else None
    feeder = asyncio.create_task(pump(ws, reader, audioop.alaw2lin if alaw else audioop.ulaw2lin, arrivals))
    try:
        answering = Call(ws.app, reader, Line(ws, sid, audioop.lin2alaw if alaw else audioop.lin2ulaw), call, key)
        answering.language = service.get('language', 'ko')
        answering.prepared = 'language' in service or prompt_bank.registered(pid)
        answering.arrivals = arrivals
        if answering.timing.on:
            answering.timing.call.update(line="kat", code=service.get("code"), gate=service.get("gate"), run_start=timing.now())
        await answering.run()
    finally:
        hub.active.pop(task, None)
        feeder.cancel()


HANDLERS = {"local": answer_locally}


async def claim_announcement(ws, start, sid, token):
    """Only a signed outbound leg gets the code. Never enter the conversation recorder."""
    from app import callharu_portal as portal
    from app.settings.shop_claims import voice_code
    from phone.kat.kat_gate import Player
    call_id = ws.headers.get('x-kat-call-id')
    code = await asyncio.to_thread(voice_code, portal, token, call_id)
    if not code:
        return
    digits = ', '.join('공일이삼사오육칠팔구'[int(d)] for d in code)
    text = ('콜하루 매장 관리 권한 연결입니다. 직접 요청하지 않았다면 전화를 끊어 주세요. '
            f'인증번호는 {digits} 입니다. 다시 안내합니다. {digits} 입니다. 다른 사람에게 알려주지 마세요.')
    speech = getattr(ws.app.state, 'portal_speech', None)
    try:
        pcm = await asyncio.to_thread(speech.synthesize if speech else announce, text)
    except Exception:
        log.warning('Shop verification announcement unavailable')
        return
    alaw = 'alaw' in (start.get('mediaFormat') or {}).get('encoding', '')
    await Player(ws, sid, alaw).play(audioop.lin2ulaw(pcm, 2))


def make_gate(ws, start, sid, alaw):
    voice = "naver:" + os.getenv("CG_KAT_SPEAKER", "nara") if cloud() else "local"
    speech = getattr(ws.app.state, 'portal_speech', None)
    tts = speech.synthesize if speech else announce
    return Gate(ws, start, sid, service, tts, 'portal' if speech else voice, alaw)


async def incoming_service(ws, start, sid, alaw):
    number = talk_calls.public_number()
    if not number or talk_calls.normalize(start.get('to')) != number:
        return await make_gate(ws, start, sid, alaw).run()
    call_id = ws.headers.get('x-kat-call-id')
    if (not call_id or start.get('callId') != call_id or not sid
            or sid != ws.headers.get('x-kat-stream-id')):
        return None
    from app import callharu_portal as portal
    try:
        route = await asyncio.to_thread(talk_calls.receive, portal, start.get('from'), number, call_id)
    except Exception:
        log.warning('TALK routing unavailable, requesting service code')
        route = dict(kind='code')
    if route['kind'] == 'duplicate':
        return None
    if route['kind'] == 'match':
        chosen = await asyncio.to_thread(service, route['code'])
        if chosen and chosen['handler'] == 'local' and chosen['project'] == route['project']:
            return dict(chosen, language=route['language'])
    gate = make_gate(ws, start, sid, alaw)
    if route['kind'] == 'direct' and talk_calls.sms_enabled():
        if not await gate.offer_sms(lambda: talk_calls.send_link(portal, route)):
            return None
    return await gate.run()


async def stream(ws: WebSocket):
    if not signed(secret(), ws.headers):
        return await ws.close(1008)
    await ws.accept()
    try:
        async with asyncio.timeout(10):
            while True:
                msg = json.loads(await ws.receive_text())
                if msg.get("event") == "start":
                    break
        start = msg.get("start") or {}
        sid = start.get("streamId") or start.get("streamSid") or msg.get("streamSid") or ""
        if (start.get("customParameters") or {}).get("isTest"):
            # The console's connection test fails if the server hangs up first, so wait for KAT to.
            # It presses no keys, so it never reaches the code gate.
            await ws.send_text(json.dumps(dict(event="mark", streamSid=sid, mark=dict(name="ready"))))
            async with asyncio.timeout(30):
                while json.loads(await ws.receive_text()).get("event") != "stop":
                    pass
            return
        trial = (start.get("customParameters") or {}).get("cb")
        if isinstance(trial, str) and trial.startswith('claim.'):
            return await claim_announcement(ws, start, sid, trial)
        if trial:
            # A call this server placed for the public page's trial (core/calls/callback.py): the
            # industry is known, so no service code is asked.
            from phone.callback import callback_call
            return await callback_call.answer(ws, start, sid, trial)
        alaw = "alaw" in (start.get("mediaFormat") or {}).get("encoding", "")
        chosen = await incoming_service(ws, start, sid, alaw)
        if chosen:
            await HANDLERS[chosen["handler"]](ws, start, sid, chosen)
    except (asyncio.IncompleteReadError, WebSocketDisconnect, ConnectionError, TimeoutError, RuntimeError):
        pass  # the caller hung up
    except Exception:
        log.exception("KAT call failed")
    finally:
        with suppress(Exception):
            await ws.close()


def install(app):
    if prompt_bank.enabled():
        prompt_bank.install(app)
        from phone.inbound import demo_shops
        if demo_shops.development():
            from phone.kat import intent_engine
            intent_engine.install(app)
    app.add_api_websocket_route(PATH, stream)
    # A plain request reached the service but it only speaks WebSocket here.
    app.get(PATH)(lambda: PlainTextResponse("WebSocket only", 426))
