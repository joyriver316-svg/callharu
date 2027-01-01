"""The phone service on this machine with the speech engines replaced by stand-ins.

For checking that a change leaves the answers alone on a machine without the speech models.
Everything between "the recognizer returned a sentence" and "the synthesizer was asked to read
one" is the real code; only the two engine calls (phone.kat_phone.naver) are replaced:

  recognition  returns the next sentence of the script the runner queued
  synthesis    returns a tone whose length follows the sentence's length

Times measured against this server say nothing about real latency: the engines are not there.
The database is an isolated development MariaDB schema, so nothing reaches the shared development database.
"""
import io
import json
import math
import os
import secrets
import socket
import struct
import tempfile
import threading
import time
import wave
from collections import deque
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs
from urllib.request import Request, urlopen

SECRET = "whsec_" + secrets.token_hex(8)
MS_PER_SYLLABLE = 70


def tone(ms):
    return b"".join(struct.pack("<h", int(10000 * math.sin(i * .31))) for i in range(int(ms * 8)))


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(pcm)
    return buf.getvalue()


class Server:
    def __init__(self):
        self.script = deque()     # sentences the stand-in recognizer returns, in order
        self.asked = []           # sentences the stand-in synthesizer was asked to read
        self.cookie = ""
        self.stack = []

    def naver(self, path, body, kind):
        if path.startswith("tts"):
            text = parse_qs(body.decode())["text"][0]
            self.asked.append(text)
            return wav(tone(max(200, MS_PER_SYLLABLE * len(text))))
        return json.dumps(dict(text=self.script.popleft() if self.script else "")).encode()

    def __enter__(self):
        import uvicorn
        from fastapi import FastAPI
        from phone.kat import kat_phone
        from admin.policies import policy_center as c
        folder = tempfile.TemporaryDirectory()
        patches = [patch.object(c, "DB", Path(folder.name) / "measure"),
                   patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_SECRET_FILE="", CG_KAT_PROJECT="1",
                              NAVER_CLOVA_CLIENT_ID="stub", NAVER_CLOVA_CLIENT_SECRET="stub"),
                   patch.object(kat_phone, "naver", self.naver)]
        for item in patches:
            item.start()
        app = FastAPI()
        c.install(app, True)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.url = "http://127.0.0.1:%d" % sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs=dict(sockets=[sock]), daemon=True)
        thread.start()
        self.stack = [folder.cleanup, *(item.stop for item in patches), sock.close,
                      lambda: thread.join(5), lambda: setattr(server, "should_exit", True)]
        for _ in range(200):
            if server.started:
                break
            time.sleep(.03)
        self.cookie = self.req("/policy-auth/setup", dict(login="measure", name="측정", password=secrets.token_urlsafe(16)))
        return self

    def __exit__(self, *error):
        while self.stack:
            try:
                self.stack.pop()()
            except Exception:
                pass

    def req(self, path, data=None):
        request = Request(self.url + path, None if data is None else json.dumps(data).encode(),
                          {"Cookie": self.cookie, "Content-Type": "application/json", "X-CG-Policy": "1", "Origin": self.url})
        try:
            with urlopen(request, timeout=30) as r:
                body = r.read()
                if r.headers.get("set-cookie"):
                    return r.headers["set-cookie"].split(";")[0]
                return json.loads(body)
        except HTTPError as error:
            raise RuntimeError("%s -> %s %s" % (path, error.code, error.read()[:200].decode("utf-8", "replace"))) from None

    def project(self, spec):
        """A document-style project (the kind made in the management pages). Returns its id."""
        self.req("/project-options", dict(company=spec["company"], active=True, greeting=spec["greeting"],
                                          category=spec["category"]))
        pid = max(p["id"] for p in self.req("/project-customer-options"))
        for note in spec["notes"]:
            self.req("/project-options/%d/notes" % pid, note)
        return pid

    def timing(self, cid):
        """The service's own timing record of a saved call; None when timing is off."""
        from phone import call_timing
        for _ in range(50):      # it is written just after the call record
            found = call_timing.load({cid}) if cid and call_timing.enabled() else {}
            if found or not cid or not call_timing.enabled():
                return found.get(cid)
            time.sleep(.05)

    def calls(self, pid):
        return self.req("/project-options/%d/customer-calls" % pid)["items"]

    def call(self, pid, cid):
        return self.req("/project-options/%d/customer-calls/%d" % (pid, cid))
