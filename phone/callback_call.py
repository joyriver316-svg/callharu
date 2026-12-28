"""The trial call by industry, on the phone: docs/callback/design.md.

KAT connects a call this server asked for (app/callback.py) with the conversation's token in the
start message. No service code is asked: the industry is known. Hearing and speaking are the
phone's own (kat_phone.Call); only the answer differs. It comes from the language model with the
industry's prompt, and no shop's project, policy or booking is touched.
"""
import asyncio
import logging
import time
import uuid
from collections import deque
from types import SimpleNamespace

from fastapi import HTTPException

from admin import policy_center as c
from app import callback as cb
from phone import call_timing as timing
from phone import inbound_phone as phone
from phone import kat_phone as kat
from phone import phone_handoff as handoff
from shared import naver_voice, openai_voice

log = logging.getLogger(__name__)
RECORDED = '이 체험 통화는 녹음됩니다.'
AGAIN = '죄송하지만 잘 듣지 못했습니다. 한 번만 다시 말씀해 주시겠어요?'
RETRY = '죄송합니다. 다시 한 번 말씀해 주시겠어요?'
SORRY = '죄송합니다. 지금은 답변을 드리기 어렵습니다. 잠시 뒤 다시 체험해 주세요. 감사합니다.'
QUIET = '필요하시면 언제든 다시 체험해 주세요. 감사합니다.'
WAIT = 12      # seconds of silence before Haru speaks into it
UNCLEAR = 24000   # bytes of 8 kHz sound (1.5 s): something shorter that is not understood is let pass
BARGE = 15     # frames of speech (20 ms each) that stop Haru while she speaks; 0: she is never interrupted
MIC_LINES = 3  # conversations through a page's microphone at once
live = set()
CLOSING = ('좋은 하루 보내세요', '다시 체험해 주세요')   # how the prompt has Haru end a call


class Shop:
    """What the phone's Call asks of a project, for a call that has none."""
    evidence = ()

    def __init__(self, sector):
        self.p = dict(id=0, revision=0, category=sector, profile=c.DEFAULT_PROFILE)


class Interrupted(Exception):
    """The caller spoke while Haru was speaking."""


class Stoppable:
    """The line's writer, which stops carrying Haru's voice once the caller speaks over it."""

    def __init__(self, writer, call):
        self.writer, self.call = writer, call

    def write(self, data):
        self.writer.write(data)

    async def drain(self):
        await self.writer.drain()
        if self.call.interrupted:
            raise Interrupted


class Call(kat.Call):
    def __init__(self, app, reader, writer, chat, key):
        super().__init__(SimpleNamespace(), reader, writer, Shop(chat.sector), key)   # no booking desk for it
        self.app, self.chat = app, chat
        self.writer = Stoppable(writer, self)
        # One speaks at a time. While Haru works on an answer (thinking) what the caller says is
        # not kept: answered later, it would be answered out of turn. While she speaks, the caller
        # speaking over her stops her (interrupted) and is what she answers next.
        self.thinking = self.interrupted = False
        self.limit = cb.CALL_SECONDS + 30   # KAT ends a call itself; a page's microphone is ended here
        self.room = SimpleNamespace(peer=None, buffers={1: b''})   # nobody listens in

    def hear(self, pcm):
        """The caller's words as text, by whichever recognizer this server answers the phone with."""
        if self.naver():
            return kat.transcribe(pcm)   # with its spaces: the language model reads it, not the policy rules
        if self.openai():
            return openai_voice.transcribe(pcm)
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:      # a developer's PC: the server's own models, asked over the link
            return speech.recognize(pcm, self.chat.sector)
        from admin.adaptive_stream import decode
        return decode(bytes(4800) + pcm + bytes(4800))

    def naver(self):
        """The conversation chose Naver's API (app/callback.py, engine), and this server has its keys."""
        return self.chat.engine == 'api' and naver_voice.configured()

    def openai(self):
        return self.chat.engine == 'llm' and openai_voice.configured()

    def voice(self, text, profile=None):
        if self.naver():
            return kat.speak(text)
        if self.openai():
            return openai_voice.speak(text)
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:
            return speech.synthesize(text, profile or self.project.p['profile'])
        return phone.Call.voice(self, text, profile)

    async def say(self, text):
        self.interrupted = False
        try:
            await super().say(text)
        except Interrupted:
            pass
        finally:
            self.thinking = False

    async def listen(self):
        """inbound_phone.Call.listen with turns: see __init__."""
        import webrtcvad
        vad, loud = webrtcvad.Vad(2), webrtcvad.Vad(3)   # the stricter one decides an interruption
        buf, lead = bytearray(), bytearray()
        quiet = voiced = 0
        while True:
            kind, data = await asyncio.wait_for(phone.frame(self.reader), 60)
            at = self.timing.arrived(self.arrivals)
            if kind in (0, 255):
                return
            if kind == 3:      # a key: nothing here uses the keypad
                continue
            if kind != 16 or len(data) % 2:
                raise ValueError('expected slin8')
            self.timing.bytes += len(data)
            buf.extend(data)
            while len(buf) >= 320:
                chunk = bytes(buf[:320])
                del buf[:320]
                if self.speaking and not self.pending:
                    lead.extend(chunk)
                    del lead[:-9600]      # the start of what interrupts her is kept
                    voiced = voiced + 1 if loud.is_speech(chunk, 8000) else max(0, voiced - 2)
                    if BARGE and voiced >= BARGE:
                        self.interrupted = True
                        self.pending, quiet, voiced = bytes(lead), 0, 0
                        lead.clear()
                    continue
                voiced = 0
                if self.thinking and not self.speaking:
                    self.pending = b''
                    lead.clear()
                    quiet = 0
                    continue
                speech = vad.is_speech(chunk, 8000)
                self.timing.chunk(at, speech, len(buf))
                if speech or self.pending:
                    self.pending += bytes(lead) + chunk
                    lead.clear()
                    quiet = 0 if speech else quiet + 1
                    if quiet >= 28 or len(self.pending) >= 224000:
                        note = self.timing.ended(at, quiet, len(buf))
                        if len(self.pending) > 12000:
                            self.put(self.pending, note)
                        else:
                            self.timing.drop(note)
                        self.pending = b''
                        quiet = 0
                else:
                    lead.extend(chunk)
                    del lead[:-2560]

    async def tell(self, text):
        """Words that are not the language model's."""
        self.chat.note('haru', text)
        await self.say(text)

    async def talk(self):
        chat = self.chat
        await self.say(RECORDED + ' ' + chat.greeting)
        quiet = fails = 0
        for _ in range(cb.TURNS):
            try:
                raw = await asyncio.wait_for(self.queue.get(), WAIT)
            except asyncio.TimeoutError:
                quiet += 1
                if quiet >= 2:
                    return await self.tell(QUIET)
                await self.tell(chat.silence)
                continue
            self.timing.take()
            if raw is None or isinstance(raw, str):   # a key press: nothing here uses the keypad
                continue
            quiet = 0
            self.thinking = True      # until the answer has been spoken (say)
            pcm = phone.upsample(raw)
            row = self.append(1, '[미인식]', pcm)
            self.pcm.extend(bytes(9600))
            heard = (await asyncio.to_thread(self.hear, pcm) or '').strip()[:300]
            if not heard:
                if len(raw) < UNCLEAR:      # a cough, a noise: nothing to ask about
                    self.thinking = False
                    continue
                await self.tell(AGAIN)
                continue
            row['text'] = heard
            try:
                answer = await asyncio.to_thread(chat.heard, heard)
                fails = 0
            except (cb.Unavailable, HTTPException) as error:
                log.warning('Trial call: no answer from the language model (%s)', getattr(error, 'detail', error))
                fails += 1
                if fails >= 2 or isinstance(error, HTTPException):
                    return await self.tell(SORRY)
                await self.tell(RETRY)
                continue
            await self.say(answer)
            if any(words in answer for words in CLOSING):
                return

    async def run(self):
        started = time.time()
        jobs = [asyncio.create_task(self.listen()), asyncio.create_task(self.talk())]
        try:
            done, _ = await asyncio.wait(jobs, timeout=self.limit, return_when=asyncio.FIRST_COMPLETED)
            for job in done:
                job.result()
        finally:
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            self.chat.state = 'ended'
            try:
                from app import callharu_portal as portal
                await asyncio.to_thread(cb.store, portal, self.chat, started, bytes(self.pcm))
            except Exception:
                log.exception('Trial call: the recording could not be kept')


async def answer(ws, start, sid, token):
    """Takes the socket of a call whose start message carries a trial conversation's token."""
    chat = cb.claim(token)
    if not chat:
        return log.warning('KAT call names a trial conversation that is not waiting')
    hub = ws.app.state.phone
    if len(hub.active) >= handoff.LIMIT:
        chat.state = 'failed'
        return log.warning('Trial call refused: all lines busy')
    task = asyncio.current_task()
    key = uuid.uuid4().hex
    hub.active[task] = (0, key)
    alaw = 'alaw' in (start.get('mediaFormat') or {}).get('encoding', '')
    reader = asyncio.StreamReader()
    arrivals = deque() if timing.enabled() else None
    feeder = asyncio.create_task(kat.pump(ws, reader, kat.audioop.alaw2lin if alaw else kat.audioop.ulaw2lin, arrivals))
    try:
        call = Call(ws.app, reader, kat.Line(ws, sid, kat.audioop.lin2alaw if alaw else kat.audioop.lin2ulaw), chat, key)
        call.arrivals = arrivals
        if call.timing.on:
            call.timing.call.update(line='kat', code='callback', run_start=timing.now())
        await call.run()
    finally:
        chat.state = 'ended'
        hub.active.pop(task, None)
        feeder.cancel()


def same(data, width):
    """The page sends and takes the line's own sound (8 kHz, 16-bit): nothing to convert."""
    return data[:len(data) // 2 * 2]


async def mic(ws):
    """A trial conversation through the page's microphone and speaker, in KAT's own messages.

    The page that asked (POST /api/callback, via mic) holds the token; only a page of this same
    address may open the socket. From there on it is a call like any other: same turns, same record.
    """
    token = ws.path_params.get('token')
    host, origin = ws.headers.get('host'), ws.headers.get('origin') or ''
    chat = cb.find(token)
    if not host or origin.partition('://')[2] != host or not chat or chat.phone != cb.MIC:
        return await ws.close(1008)
    if len(live) >= MIC_LINES or not cb.claim(token):
        chat.state = 'failed' if chat.state == 'calling' else chat.state
        return await ws.close(1013)
    await ws.accept()
    live.add(token)
    reader = asyncio.StreamReader()
    feeder = asyncio.create_task(kat.pump(ws, reader, same))
    try:
        call = Call(ws.app, reader, kat.Line(ws, 'mic', same), chat, uuid.uuid4().hex)
        call.limit = cb.CALL_SECONDS
        if call.timing.on:
            call.timing.call.update(line='mic', code='callback', run_start=timing.now())
        await call.run()
        await asyncio.sleep(.4)      # the last words are still on their way to the speaker
    except Exception as error:       # the page was closed mid-sentence
        log.info('Trial conversation by microphone ended early (%s)', type(error).__name__)
    finally:
        chat.state = 'ended'
        live.discard(token)
        feeder.cancel()
        try:
            await ws.close()
        except Exception:
            pass
