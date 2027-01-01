"""Code gate for the KAT media stream: the caller keys in a service code before a service answers.

Per call:  AWAIT_CODE --(a known code)--> ACTIVE      the service's handler takes the socket over
           AWAIT_CODE --(three failures, or the caller hangs up)--> CLOSED

While waiting, the caller's audio is dropped, not recognized. Announcements are G.711 mu-law
8 kHz mono, sent 160 bytes every 20 ms; a key press stops the one being played.

An announcement is read from prompts/<name>.ulaw (enter_code, retry, bye) when that file exists.
Otherwise it is spoken once by the service's own speech synthesis and kept in data/prompts/.

TODO(KAT): the console example documents no event that empties audio KAT has already buffered
(Twilio calls it "clear"). None is sent. Frames go out in real time, so a key press cuts the
announcement within the frames already in flight. Use the event here once KAT confirms one.
TODO(KAT): a handset that sends keys in-band, as tones in the audio, produces no dtmf event.
Nothing detects those tones; the closing log line of a call shows dtmf=0 when it happens.
"""
import asyncio
import base64
import hashlib
import json
import logging
import warnings
from contextlib import suppress
from pathlib import Path
from phone import call_timing as timing

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import audioop

log = logging.getLogger("uvicorn.error")  # the server's own log, shown at INFO
ROOT = Path(__file__).resolve().parents[2]
AWAIT_CODE, ACTIVE, CLOSED = "AWAIT_CODE", "ACTIVE", "CLOSED"
DIGITS = 4
TRIES = 3
WAIT = 10       # seconds for the next key
FRAME = 160     # 20 ms of G.711
TEXT = dict(
    talk_menu="안녕하세요. 콜하루 AI입니다. 매장 선택 링크를 문자로 받으시려면 1번, 서비스 코드를 입력하시려면 2번을 눌러 주세요.",
    talk_sent="문자 발송을 요청했습니다. 문자 속 링크에서 매장을 선택해 주세요. 감사합니다.",
    talk_limited="이미 요청하신 문자를 확인해 주세요. 지금은 추가 발송이 어렵습니다.",
    talk_failed="문자 발송에 실패했습니다. 서비스 코드로 연결할 수 있습니다.",
    talk_unknown="문자 발송 결과를 확인하지 못했습니다. 수신한 문자를 확인해 주세요.",
    talk_unavailable="지금은 문자 발송이 어렵습니다. 서비스 코드로 연결할 수 있습니다.",
    talk_busy="지금은 상담 전화가 모두 통화 중입니다. 잠시 뒤에 다시 이용해 주세요.",
    enter_code="안녕하세요. 이용하실 서비스 코드 네 자리를 눌러 주세요.",
    retry="서비스 코드를 확인하지 못했습니다. 서비스 코드 네 자리를 다시 눌러 주세요.",
    bye="서비스 코드를 확인하지 못해 통화를 종료합니다. 이용해 주셔서 감사합니다.",
)
MEMORY = {}


def cache():
    from admin.policies import policy_center as c
    return c.DB.parent / "prompts"


def prompt(name, tts, voice):
    """Mu-law audio for an announcement. tts(text) returns 8 kHz 16-bit mono PCM."""
    from phone.kat import prompt_bank
    if voice != 'portal' and prompt_bank.enabled():
        return audioop.lin2ulaw(prompt_bank.playback(TEXT[name], 'ko'), 2)
    file = ROOT / "prompts" / (name + ".ulaw")
    if file.exists():
        return file.read_bytes()
    mark = hashlib.sha256((voice + "\n" + TEXT[name]).encode()).hexdigest()[:12]
    kept = cache() / f"{name}-{mark}.ulaw"
    if (name, mark) not in MEMORY:
        if kept.exists():
            MEMORY[name, mark] = kept.read_bytes()
        else:
            MEMORY[name, mark] = audio = audioop.lin2ulaw(tts(TEXT[name]), 2)
            with suppress(OSError):  # a read-only disk still answers, from memory
                kept.parent.mkdir(parents=True, exist_ok=True)
                kept.write_bytes(audio)
    return MEMORY[name, mark]


class Player:
    """Plays one announcement at a time over the call's socket."""

    def __init__(self, ws, sid, alaw=False):
        self.ws, self.sid, self.alaw = ws, sid, alaw
        self.task = None

    async def play(self, ulaw):
        audio = audioop.lin2alaw(audioop.ulaw2lin(ulaw, 2), 2) if self.alaw else ulaw
        quiet = b"\xd5" if self.alaw else b"\xff"
        clock = asyncio.get_running_loop().time
        began = clock()
        for n, i in enumerate(range(0, len(audio), FRAME), 1):
            await self.ws.send_text(json.dumps(dict(event="media", streamSid=self.sid, media=dict(
                payload=base64.b64encode(audio[i:i + FRAME].ljust(FRAME, quiet)).decode()))))
            await asyncio.sleep(max(0, began + n * .02 - clock()))

    def start(self, ulaw):
        self.stop()
        self.task = asyncio.create_task(self.play(ulaw))

    def stop(self):
        """Stop the announcement now. True when one was still playing."""
        task, self.task = self.task, None
        if task and not task.done():
            task.cancel()
            return True
        return False

    async def close(self):
        task = self.task
        self.stop()
        if task:
            await asyncio.gather(task, return_exceptions=True)


class Gate:
    """One call's wait for a service code.

    lookup(code) runs in a worker thread and returns the service for a code, or None.
    tts(text) and voice (a label for the cache) come from whoever answers the phone.
    """

    def __init__(self, ws, start, sid, lookup, tts, voice, alaw=False):
        self.ws, self.start, self.lookup, self.tts, self.voice = ws, start, lookup, tts, voice
        self.call = str(start.get("callId") or start.get("callSid") or sid or "-")
        self.player = Player(ws, sid, alaw)
        self.state = AWAIT_CODE
        self.digits = ""
        self.failures = 0
        self.keys = self.frames = 0

    async def audio(self, name):
        try:
            return await asyncio.to_thread(prompt, name, self.tts, self.voice)
        except Exception:
            # The gate still works without the announcement; keys are read either way.
            log.exception("KAT gate call=%s announcement %s unavailable", self.call, name)
            return b""

    async def collect(self, grace, size=DIGITS):
        """Keys until four digits or '#'. Raises TimeoutError 10 s after the announcement or the last key."""
        self.digits = ""
        loop = asyncio.get_running_loop()
        async with asyncio.timeout(grace + WAIT) as clock:
            while len(self.digits) < size:
                msg = json.loads(await self.ws.receive_text())
                kind = msg.get("event")
                if kind == "stop":
                    return False
                if kind == "media":
                    self.frames += 1  # not recognized while the code is awaited
                elif kind == "dtmf":
                    self.keys += 1
                    self.player.stop()  # barge-in
                    clock.reschedule(loop.time() + WAIT)
                    digit = str((msg.get("dtmf") or {}).get("digit", ""))[:1]
                    if digit == "#" and self.digits:
                        break  # end of input
                    if digit.isascii() and digit.isdigit():
                        self.digits += digit
                        self.keyed = timing.now()
        return True

    async def offer_sms(self, send_link):
        """Return True to continue into the standard four-digit service gate."""
        audio = await self.audio('talk_menu')
        if not audio:
            return True
        self.player.start(audio)
        try:
            if not await self.collect(len(audio) / 8000, 1):
                return False
        except TimeoutError:
            return True
        finally:
            await self.player.close()
        if self.digits != '1':
            return True
        try:
            outcome = await asyncio.to_thread(send_link)
        except Exception:
            log.warning("TALK link delivery status unavailable")
            outcome = 'unknown'
        await self.player.play(await self.audio('talk_' + outcome))
        return outcome in ('failed', 'unavailable')

    async def run(self):
        """The chosen service, or None when the call ended at the gate."""
        caller = str(self.start.get("from") or "")
        log.info("KAT gate call=%s from=***%s waiting for a service code", self.call, caller[-4:])
        try:
            name = "enter_code"
            while True:
                audio = await self.audio(name)
                self.player.start(audio)
                try:
                    if not await self.collect(len(audio) / 8000):
                        log.info("KAT gate call=%s caller hung up, failures=%d dtmf=%d media=%d",
                                 self.call, self.failures, self.keys, self.frames)
                        return None
                    reason = "unknown code"
                except TimeoutError:
                    reason = "timeout"
                self.player.stop()
                code = self.digits
                service = await asyncio.to_thread(self.lookup, code) if len(code) == DIGITS else None
                if service:
                    self.state = ACTIVE
                    if timing.enabled():  # for the call's timing record; the handler does not read it
                        service["gate"] = dict(keyed=getattr(self, "keyed", None), found=timing.now(),
                                               failures=self.failures, frames=self.frames)
                    log.info("KAT gate call=%s code=%s ok service=%s retries=%d",
                             self.call, code, service.get("label") or service.get("project"), self.failures)
                    return service
                self.failures += 1
                self.digits = ""
                log.info("KAT gate call=%s code=%s failed (%s) attempt=%d/%d dtmf=%d media=%d",
                         self.call, code or "-", reason, self.failures, TRIES, self.keys, self.frames)
                if self.failures >= TRIES:
                    await self.player.play(await self.audio("bye"))
                    log.info("KAT gate call=%s closed after %d failures", self.call, self.failures)
                    return None
                name = "retry"
        finally:
            if self.state != ACTIVE:
                self.state = CLOSED
            await self.player.close()
