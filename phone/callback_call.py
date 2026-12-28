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

log = logging.getLogger(__name__)
RECORDED = '이 체험 통화는 녹음됩니다.'
AGAIN = '죄송하지만 잘 듣지 못했습니다. 한 번만 다시 말씀해 주시겠어요?'
RETRY = '죄송합니다. 다시 한 번 말씀해 주시겠어요?'
SORRY = '죄송합니다. 지금은 답변을 드리기 어렵습니다. 잠시 뒤 다시 체험해 주세요. 감사합니다.'
QUIET = '필요하시면 언제든 다시 체험해 주세요. 감사합니다.'
WAIT = 12      # seconds of silence before Haru speaks into it
CLOSING = ('좋은 하루 보내세요', '다시 체험해 주세요')   # how the prompt has Haru end a call


class Shop:
    """What the phone's Call asks of a project, for a call that has none."""
    evidence = ()

    def __init__(self, sector):
        self.p = dict(id=0, revision=0, category=sector, profile=c.DEFAULT_PROFILE)


class Call(kat.Call):
    def __init__(self, app, reader, writer, chat, key):
        super().__init__(SimpleNamespace(), reader, writer, Shop(chat.sector), key)   # no booking desk for it
        self.app, self.chat = app, chat
        self.room = SimpleNamespace(peer=None, buffers={1: b''})   # nobody listens in

    def hear(self, pcm):
        """The caller's words as text, by whichever recognizer this server answers the phone with."""
        speech = getattr(self.app.state, 'portal_speech', None)
        if speech:
            return speech.recognize(pcm, self.chat.sector)
        if kat.cloud():
            return kat.recognize(pcm)
        from admin.adaptive_stream import decode
        return decode(bytes(4800) + pcm + bytes(4800))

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
            pcm = phone.upsample(raw)
            row = self.append(1, '[미인식]', pcm)
            self.pcm.extend(bytes(9600))
            heard = (await asyncio.to_thread(self.hear, pcm) or '').strip()[:300]
            if not heard:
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
            done, _ = await asyncio.wait(jobs, timeout=cb.CALL_SECONDS + 30, return_when=asyncio.FIRST_COMPLETED)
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
