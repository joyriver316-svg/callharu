"""A caller on the KAT media stream, for replaying reference calls.

It behaves like a phone line: one 20 ms frame leaves every 20 ms for as long as the call is
open, silence unless speech is queued. Receiving runs separately from sending, so the first
frame of the agent's answer is stamped when it arrives, not when the sender next looks.

All times are clock() of this process. They include the time for a frame to reach
the server and for the answer to come back, so they check the server's own records but are not
a substitute for them.
"""
import asyncio
import audioop
import base64
import hashlib
import hmac
import json
import time
import uuid
from collections import deque

from websockets.exceptions import ConnectionClosed
try:
    from websockets.asyncio.client import connect
    HEADERS = "additional_headers"
except ImportError:   # websockets before 13, should the server's image hold one
    from websockets.client import connect
    HEADERS = "extra_headers"

PATH = "/phone/stream"
clock = time.perf_counter_ns
FRAME = 320                 # bytes of 8 kHz 16-bit PCM in 20 ms
STEP = 20_000_000           # ns


def headers(secret, call_id, stream_id):
    stamp = str(int(time.time()))
    sign = "v1=" + hmac.new(secret.encode(), f"{stamp}.{call_id}.{stream_id}".encode(), hashlib.sha256).hexdigest()
    return {"x-webhook-timestamp": stamp, "x-webhook-signature": sign,
            "x-kat-call-id": call_id, "x-kat-stream-id": stream_id}


class Caller:
    def __init__(self, url, secret, alaw=False, run=""):
        self.url = url.replace("http", "ws", 1) + PATH
        self.secret = secret
        self.call_id = "m-" + uuid.uuid4().hex[:12]      # unique: answers of two calls never mix
        self.stream_id = "s-" + uuid.uuid4().hex[:12]
        self.run = run
        self.alaw = alaw
        self.encode = audioop.lin2alaw if alaw else audioop.lin2ulaw
        self.decode = audioop.alaw2lin if alaw else audioop.ulaw2lin
        self.silence = self.encode(bytes(FRAME), 2)
        self.outgoing = deque()     # (pcm frame, mark or None)
        self.sent = {}              # mark -> ns the frame carrying it left
        self.heard = []             # (ns, pcm) for every agent frame
        self.events = []            # (ns, event name) for everything else
        self.late = 0               # worst lateness of a sent frame, ns
        self.frames_sent = 0
        self.closed = None          # ns the server closed the stream
        self.ws = None
        self.jobs = []

    async def __aenter__(self):
        self.ws = await connect(self.url, **{HEADERS: headers(self.secret, self.call_id, self.stream_id)})
        await self.send(event="connected", protocol="Call", version="1.0.0")
        await self.send(event="start", start=dict(
            streamId=self.stream_id, callId=self.call_id, **{"from": "01000000000"},
            mediaFormat=dict(encoding="audio/x-alaw" if self.alaw else "audio/x-mulaw", sampleRate=8000)))
        self.jobs = [asyncio.create_task(self.receive()), asyncio.create_task(self.line())]
        return self

    async def __aexit__(self, *error):
        for job in self.jobs:
            job.cancel()
        await asyncio.gather(*self.jobs, return_exceptions=True)
        try:
            await self.send(event="stop", stop=dict(callId=self.call_id))
        except ConnectionClosed:
            pass
        await self.ws.close()

    async def send(self, **message):
        await self.ws.send(json.dumps(message))

    async def receive(self):
        try:
            async for raw in self.ws:
                now = clock()
                message = json.loads(raw)
                if message.get("event") == "media":
                    self.heard.append((now, self.decode(base64.b64decode(message["media"]["payload"]), 2)))
                else:
                    self.events.append((now, message.get("event")))
        except ConnectionClosed:
            pass
        finally:
            self.closed = clock()

    async def line(self):
        """The line itself: a frame every 20 ms against an absolute schedule."""
        due = clock()
        try:
            while True:
                pcm, mark = self.outgoing.popleft() if self.outgoing else (None, None)
                payload = self.encode(pcm, 2) if pcm is not None else self.silence
                await self.send(event="media", media=dict(track="inbound", payload=base64.b64encode(payload).decode()))
                now = clock()
                self.frames_sent += 1
                self.late = max(self.late, now - due)
                if mark is not None:
                    self.sent[mark] = now
                due += STEP
                await asyncio.sleep(max(0, (due - clock()) / 1e9))
        except ConnectionClosed:
            pass

    async def press(self, keys):
        for digit in keys:
            await self.send(event="dtmf", dtmf=dict(digit=digit))
        return clock()

    def say(self, pcm, mark):
        """Queue speech. sent[mark] becomes the time its last frame left."""
        pcm = pcm[:len(pcm) // FRAME * FRAME]
        frames = [pcm[i:i + FRAME] for i in range(0, len(pcm), FRAME)]
        for i, frame in enumerate(frames):
            self.outgoing.append((frame, mark if i == len(frames) - 1 else None))

    async def spoken(self, mark, timeout=60):
        end = time.monotonic() + timeout
        while mark not in self.sent:
            if time.monotonic() > end or self.closed:
                raise TimeoutError("speech was not sent")
            await asyncio.sleep(.005)
        return self.sent[mark]

    async def burst(self, after=0, wait=30, gap=.6):
        """The agent's next stretch of speech that starts after `after` (ns).

        Returns (first ns, last ns, pcm), or None when nothing came within `wait` seconds or the
        call ended. The stretch ends when no frame has arrived for `gap` seconds.
        """
        end = time.monotonic() + wait
        start = next((i for i, (at, _) in enumerate(self.heard) if at > after), None)
        while start is None:
            if time.monotonic() > end or self.closed:
                return None
            await asyncio.sleep(.005)
            start = next((i for i in range(len(self.heard)) if self.heard[i][0] > after), None)
        while True:
            last = self.heard[-1][0]
            if self.closed or clock() - last > gap * 1e9:
                break
            await asyncio.sleep(.01)
        part = self.heard[start:]
        return part[0][0], part[-1][0], b"".join(pcm for _, pcm in part)
