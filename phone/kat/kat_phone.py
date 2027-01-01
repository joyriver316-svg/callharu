"""KAT Cloud media stream: one WebSocket per phone call, G.711 8 kHz in both directions.

The caller first keys in a four-digit service code (kat_gate, service_codes), which chooses the
project. The stream is then bridged onto inbound_phone.Call, so a call that arrives through KAT is answered,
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
from phone.inbound import service_codes as codes
from phone.kat.kat_gate import Gate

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
    def voice(self, text, profile=None):
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:
            timing.mark("tts_engine_chosen", tts_engine="portal")
            return speech.synthesize(text, profile or self.project.p['profile'])
        if not cloud():
            return super().voice(text)
        timing.mark("tts_engine_chosen", tts_engine="naver")
        return speak(text)

    def answer(self, pcm, row):
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:
            heard = speech.recognize(pcm, self.project.p['category'])
            timing.mark("stt_first", stt_engine="portal")
            return speech.answer(self.project, heard, row)
        if not cloud():
            return super().answer(pcm, row)
        heard = recognize(pcm)
        timing.mark("stt_first", stt_engine="naver")
        return phone.respond(self.project, pcm, row, heard=heard)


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
        return log.warning("KAT call refused: all lines busy")
    key = uuid.uuid4().hex
    hub.active[task] = (pid, key)
    reader = asyncio.StreamReader()
    arrivals = deque() if timing.enabled() else None
    feeder = asyncio.create_task(pump(ws, reader, audioop.alaw2lin if alaw else audioop.ulaw2lin, arrivals))
    try:
        answering = Call(ws.app, reader, Line(ws, sid, audioop.lin2alaw if alaw else audioop.lin2ulaw), call, key)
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
        voice = "naver:" + os.getenv("CG_KAT_SPEAKER", "nara") if cloud() else "local"
        speech = getattr(ws.app.state, 'portal_speech', None)
        tts = speech.synthesize if speech else announce
        chosen = await Gate(ws, start, sid, service, tts, 'portal' if speech else voice, alaw).run()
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
    app.add_api_websocket_route(PATH, stream)
    # A plain request reached the service but it only speaks WebSocket here.
    app.get(PATH)(lambda: PlainTextResponse("WebSocket only", 426))
