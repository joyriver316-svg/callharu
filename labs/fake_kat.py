"""A stand-in for KAT Cloud, for trying /phone/stream on a local server.

It signs the connection the way KAT does, then sends: start, the service code as dtmf events,
caller audio as media (20 ms frames in real time), and stop. Everything received is summarized
on the console, and the agent's audio can be saved to listen to.

  set CG_KAT_SECRET=whsec_test
  python fake_kat.py --code 0000
  python fake_kat.py --code 9999 --code 0000        a wrong code, then the right one
  python fake_kat.py --code 0000 --wav question.wav --out reply.wav
  python fake_kat.py --no-code                      press nothing: three timeouts, then hang-up
  python fake_kat.py --test                         the console's connection test (isTest)

--wav takes 8 kHz, 16-bit, mono speech. Without it the caller stays silent.

A server started the usual way reads .env and so uses the shared database. To try the gate
without touching it, start the sandbox in another terminal and call that instead:

  python fake_kat.py --sandbox                      port 8019, secret whsec_test, codes 0000 and 1234
  set CG_KAT_SECRET=whsec_test
  python fake_kat.py --url ws://127.0.0.1:8019/phone/stream --code 1234

The sandbox keeps its data in a temporary folder. It speaks with Naver when the Naver keys are
set, and otherwise answers with a tone in place of speech.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
import warnings
import wave
from urllib.request import Request, urlopen
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    import audioop

FRAME = 160  # 20 ms of G.711 mu-law


def sandbox(port=8019):
    """A phone server on a throwaway SQLite database with two services."""
    import math
    import struct
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    import uvicorn
    from fastapi import FastAPI
    from admin.policies import policy_center as c
    from phone.inbound import service_codes
    from phone.kat import kat_phone
    url = "http://127.0.0.1:%d" % port

    def post(path, body, cookie=""):
        request = Request(url + path, json.dumps(body).encode(), {
            "Cookie": cookie, "Content-Type": "application/json", "X-CG-Policy": "1", "Origin": url})
        with urlopen(request, timeout=30) as response:
            return (response.headers.get("set-cookie") or "").split(";")[0]

    def prepare():  # the same requests an administrator's browser makes
        for _ in range(100):
            try:
                owner = post("/policy-auth/setup", dict(login="sandbox", name="시험", password=secrets.token_urlsafe(16)))
                break
            except OSError:
                time.sleep(.1)
        for pid, (name, fee) in enumerate((("첫째 서비스", 1000), ("둘째 서비스", 2000)), 1):
            post("/project-options", dict(company=name, active=True, greeting="안녕하세요, %s입니다." % name,
                                          category="주차장"), owner)
            post("/project-options/%d/notes" % pid, dict(title="요금", kind="요금", text="기본 요금은 %d원입니다." % fee), owner)
        service_codes.add("1234", 2, "둘째 서비스")  # 0000 is given to project 1 by the migration
        print("Sandbox ready. Codes:", [(r["code"], r["project"]) for r in service_codes.listing()], flush=True)

    with tempfile.TemporaryDirectory() as folder, patch.object(c, "DB", Path(folder) / "sandbox.sqlite"), \
            patch.dict(os.environ, CG_KAT_SECRET="whsec_test", CG_KAT_PROJECT="1"):
        app = FastAPI()
        c.install(app, True)
        tone = b"".join(struct.pack("<h", int(8000 * math.sin(i * .35))) for i in range(12000))
        with patch("phone.inbound.inbound_phone.synth", return_value=tone) if not kat_phone.cloud() else patch.dict(os.environ):
            threading.Thread(target=prepare, daemon=True).start()
            uvicorn.run(app, host="127.0.0.1", port=port)


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--url", default="ws://127.0.0.1:8017/phone/stream")
    cli.add_argument("--code", action="append", help="service code to key in; repeat to try several in turn")
    cli.add_argument("--no-code", action="store_true", help="press no keys")
    cli.add_argument("--key-delay", type=float, default=.3, help="seconds between keys")
    cli.add_argument("--wav", help="caller speech, 8 kHz 16-bit mono")
    cli.add_argument("--listen", type=float, default=15, help="seconds to stay on the line after speaking")
    cli.add_argument("--out", help="save the agent's audio to this wav file")
    cli.add_argument("--test", action="store_true", help="send customParameters.isTest, as the console does")
    cli.add_argument("--caller", default="01000000000")
    cli.add_argument("--sandbox", action="store_true", help="run a throwaway server on port 8019 instead of calling")
    args = cli.parse_args()
    if args.sandbox:
        return sandbox()
    key = os.getenv("CG_KAT_SECRET", "")
    if not key:
        raise SystemExit("Set CG_KAT_SECRET to the value the server was started with.")
    codes = [] if args.no_code else args.code or ["0000"]
    speech = b""
    if args.wav:
        with wave.open(args.wav) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (8000, 1, 2):
                raise SystemExit("--wav must be 8 kHz, 16-bit, mono")
            speech = audioop.lin2ulaw(w.readframes(w.getnframes()), 2)

    call, sid, stamp = "call-" + os.urandom(4).hex(), "stream-" + os.urandom(4).hex(), str(int(time.time()))
    sign = "v1=" + hmac.new(key.encode(), f"{stamp}.{call}.{sid}".encode(), hashlib.sha256).hexdigest()
    began = time.time()
    heard = bytearray()
    state = dict(last=0.0, open=True)

    def note(text):
        print("%6.2fs  %s" % (time.time() - began, text), flush=True)

    with connect(args.url, additional_headers={
            "x-webhook-timestamp": stamp, "x-webhook-signature": sign,
            "x-kat-call-id": call, "x-kat-stream-id": sid}) as ws:
        def receive():
            burst = 0
            try:
                while True:
                    try:
                        msg = json.loads(ws.recv(timeout=.3))
                    except TimeoutError:
                        if burst:
                            note("<- agent audio, %.1f s" % (burst * .02))
                            burst = 0
                        continue
                    if msg.get("event") == "media":
                        heard.extend(base64.b64decode(msg["media"]["payload"]))
                        burst += 1
                        state["last"] = time.time()
                    else:
                        note("<- " + json.dumps(msg, ensure_ascii=False))
            except ConnectionClosed:
                if burst:
                    note("<- agent audio, %.1f s" % (burst * .02))
                note("<- the server closed the connection")
                state["open"] = False

        def send(**msg):
            if state["open"]:
                try:
                    ws.send(json.dumps(msg))
                except ConnectionClosed:
                    state["open"] = False

        def quiet(seconds=1.0, limit=40):
            """Wait until the agent has been silent for a moment."""
            end = time.time() + limit
            time.sleep(.5)
            while state["open"] and time.time() < end and (not state["last"] or time.time() - state["last"] < seconds):
                time.sleep(.1)

        def media(audio):
            tick = time.time()
            for i in range(0, len(audio), FRAME):
                send(event="media", media=dict(track="inbound", payload=base64.b64encode(
                    audio[i:i + FRAME].ljust(FRAME, b"\xff")).decode()))
                tick += .02
                time.sleep(max(0, tick - time.time()))

        threading.Thread(target=receive, daemon=True).start()
        send(event="connected", protocol="Call", version="1.0.0")
        start = dict(streamId=sid, callId=call, to="07000000000", mediaFormat=dict(encoding="audio/x-mulaw", sampleRate=8000),
                     customParameters=dict(isTest=True) if args.test else {}, **{"from": args.caller})
        send(event="start", start=start)
        note("-> start (call %s)%s" % (call, " as a connection test" if args.test else ""))
        if args.test:
            time.sleep(2)
        else:
            for code in codes:
                quiet()  # let the announcement finish; press earlier to try barge-in (--key-delay)
                state["last"] = 0.0
                for digit in code:
                    send(event="dtmf", dtmf=dict(digit=digit))
                    time.sleep(args.key_delay)
                note("-> dtmf " + code)
            if not codes:
                note("-> no keys; waiting for the gate to give up")
                end = time.time() + 90
                while state["open"] and time.time() < end:
                    media(b"\xff" * FRAME * 10)
            quiet()  # the greeting
            if state["open"]:
                media(speech or b"\xff" * FRAME * 50)
                media(b"\xff" * FRAME * 60)  # the pause that ends the caller's turn
                note("-> media, %.1f s%s" % (len(speech or b"x" * 8000) / 8000 + 1.2, "" if speech else " of silence"))
                state["last"] = 0.0
                end = time.time() + args.listen
                while state["open"] and time.time() < end:
                    media(b"\xff" * FRAME * 10)
        send(event="stop", streamSid=sid, stop=dict(callId=call))
        note("-> stop")
        time.sleep(1)
    if args.out and heard:
        with wave.open(args.out, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(audioop.ulaw2lin(bytes(heard), 2))
        print("agent audio saved to", args.out)


if __name__ == "__main__":
    main()
