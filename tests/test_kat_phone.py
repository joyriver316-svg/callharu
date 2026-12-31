import audioop
import base64
import hashlib
import hmac
import io
import json
import math
import os
import struct
import time
import unittest
import wave
from unittest.mock import patch
from websockets.exceptions import ConnectionClosed, InvalidStatus
from websockets.sync.client import connect
from phone.kat import kat_gate
from phone.kat import kat_phone
from phone.inbound import service_codes
from tests import test_customer_calls as base

SECRET = "whsec_test"
TONE = b"".join(struct.pack("<h", int(10000 * math.sin(i * .31))) for i in range(9600))


def wav(pcm):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(pcm)
    return buf.getvalue()


class Kat(unittest.TestCase):
    req = base.Operations.req

    def setUp(self):
        base.Operations.setUp(self)
        kat_gate.MEMORY.clear()

    def dial(self, key=SECRET, stamp=None):
        stamp = str(stamp or int(time.time()))
        sign = "v1=" + hmac.new(key.encode(), f"{stamp}.call-1.stream-1".encode(), hashlib.sha256).hexdigest()
        return connect(self.url.replace("http", "ws") + kat_phone.PATH, additional_headers={
            "x-webhook-timestamp": stamp, "x-webhook-signature": sign,
            "x-kat-call-id": "call-1", "x-kat-stream-id": "stream-1"})

    def hear(self, ws, wait=30):
        """One burst of the agent's audio, as 8 kHz PCM."""
        pcm = b""
        while True:
            try:
                msg = json.loads(ws.recv(timeout=1.5 if pcm else wait))
            except (TimeoutError, ConnectionClosed):  # quiet, or the agent ended the call
                return pcm
            self.assertEqual(msg["event"], "media")
            self.assertEqual(msg["streamSid"], "stream-1")
            self.assertEqual(len(base64.b64decode(msg["media"]["payload"])), 160)
            pcm += audioop.ulaw2lin(base64.b64decode(msg["media"]["payload"]), 2)

    def begin(self, ws):
        ws.send(json.dumps(dict(event="connected", protocol="Call", version="1.0.0")))
        ws.send(json.dumps(dict(event="start", start=dict(
            streamId="stream-1", callId="call-1", **{"from": "01000000000"},
            mediaFormat=dict(encoding="audio/x-mulaw", sampleRate=8000)))))

    def press(self, ws, keys):
        for digit in keys:
            ws.send(json.dumps(dict(event="dtmf", dtmf=dict(digit=digit))))

    def call(self, ws, speech, keys="", code="0000", project=1):
        """Service code, greeting, one caller turn, the reply, then hang up. Returns the saved call."""
        def send(**msg):
            ws.send(json.dumps(msg))

        def hear():
            return self.hear(ws)

        self.begin(ws)
        self.assertTrue(hear())  # "enter the service code"
        self.press(ws, code)
        self.assertTrue(hear())  # the service's greeting
        for i in range(0, len(speech), 320):
            send(event="media", media=dict(track="inbound", payload=base64.b64encode(
                audioop.lin2ulaw(speech[i:i + 320], 2)).decode()))
        for _ in range(48):
            send(event="media", media=dict(payload=base64.b64encode(b"\xff" * 160).decode()))
        for digit in keys:
            send(event="dtmf", dtmf=dict(digit=digit))
        said = hear()
        try:
            send(event="stop", stop=dict(callId="call-1"))
        except ConnectionClosed:
            pass
        root = "/project-options/%d/customer-calls" % project
        for _ in range(80):
            if self.req(root, cookie=self.owner)["items"]:
                return said, self.req(root + "/1", cookie=self.owner)
            time.sleep(.1)
        self.fail("call not saved")

    def test_signature(self):
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1"):
            for bad in (dict(key="whsec_other"), dict(stamp=int(time.time()) - 900)):
                with self.assertRaises(InvalidStatus):
                    self.dial(**bad)
        with patch.dict(os.environ, CG_KAT_SECRET="", CG_KAT_PROJECT="1"), self.assertRaises(InvalidStatus):
            self.dial(key="")

    def test_console_check(self):
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1"), self.dial() as ws:
            ws.send(json.dumps(dict(event="start", start=dict(streamId="stream-1", customParameters=dict(isTest=True)))))
            self.assertEqual(json.loads(ws.recv(timeout=10))["event"], "mark")
            with self.assertRaises(TimeoutError):  # the console hangs up, not the server
                ws.recv(timeout=2.5)
        self.assertFalse(self.req("/project-options/1/customer-calls", cookie=self.owner)["items"])

    def test_local_engines(self):
        def answer(call, pcm, row):
            row["text"] = "요금이 궁금합니다"
            return "확인하겠습니다."
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1", NAVER_CLOVA_CLIENT_ID=""), \
                patch("phone.inbound.inbound_phone.synth", return_value=TONE[:960]), patch("phone.inbound.inbound_phone.respond", answer), \
                self.dial() as ws:
            said, saved = self.call(ws, TONE)
        self.assertTrue(said)
        self.assertEqual(saved["origin"], "수신 전화")
        self.assertEqual([t["text"] for t in saved["turns"]][1:], ["요금이 궁금합니다", "확인하겠습니다."])

    def test_naver_engines(self):
        sent = []

        def naver(path, body, kind):
            sent.append(path)
            return wav(TONE[:1600]) if path.startswith("tts") else json.dumps(dict(text="기본 요금이 얼마인가요?")).encode()
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1",
                        NAVER_CLOVA_CLIENT_ID="id", NAVER_CLOVA_CLIENT_SECRET="key"), \
                patch("phone.kat.kat_phone.naver", naver), self.dial() as ws:
            said, saved = self.call(ws, TONE)
        self.assertEqual(len(said), 1600 + (-1600) % 320)
        self.assertEqual([p.split("/")[0] for p in sent], ["tts-premium", "tts-premium", "recog", "tts-premium"])
        turns = [t["text"] for t in saved["turns"]]
        self.assertEqual(turns[1], "기본요금이얼마인가요")
        self.assertIn("1000", turns[2].replace(",", ""))

    def test_transfer_key(self):
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1", NAVER_CLOVA_CLIENT_ID=""), \
                patch("phone.inbound.inbound_phone.synth", return_value=TONE[:960]), self.dial() as ws:
            _, saved = self.call(ws, b"", keys="0")
        self.assertEqual(saved["transfer"]["reason"], "고객 요청")
        self.assertIn("바로 연결할 수 없습니다", saved["turns"][-1]["text"])

    def gate(self):
        return patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1", NAVER_CLOVA_CLIENT_ID="")

    def test_default_code(self):
        with self.gate():
            self.assertEqual([(r["code"], r["project"]) for r in service_codes.listing()], [("0000", 1)])
        with patch.dict(os.environ, CG_KAT_PROJECT="2", CG_KAT_DEFAULT_CODE="4321"):
            self.assertEqual(len(service_codes.listing()), 1)  # moved once, not again

    def test_second_service(self):
        service_codes.add("1234", 2, "둘째")
        self.req("/project-options/2/notes", dict(title="요금", kind="요금", text="기본 요금은 2000원입니다."), self.owner)
        with self.gate(), patch("phone.inbound.inbound_phone.synth", return_value=TONE[:960]), self.dial() as ws:
            _, saved = self.call(ws, b"", keys="0", code="1234", project=2)
        self.assertEqual(saved["transfer"]["reason"], "고객 요청")
        self.assertFalse(self.req("/project-options/1/customer-calls", cookie=self.owner)["items"])

    def test_wrong_code_then_right(self):
        with self.gate(), patch("phone.inbound.inbound_phone.synth", return_value=TONE[:960]), \
                self.assertLogs("uvicorn.error", "INFO") as logs, self.dial() as ws:
            self.begin(ws)
            self.assertTrue(self.hear(ws))
            for _ in range(20):  # audio before the code is not recognized
                ws.send(json.dumps(dict(event="media", media=dict(payload=base64.b64encode(
                    audioop.lin2ulaw(TONE[:320], 2)).decode()))))
            self.press(ws, "9999")
            self.assertTrue(self.hear(ws))  # "try again"
            self.press(ws, "12#")           # '#' ends a short entry
            self.assertTrue(self.hear(ws))
            self.press(ws, "0000")
            self.assertTrue(self.hear(ws))  # greeting
        text = "\n".join(logs.output)
        self.assertIn("call=call-1 code=9999 failed (unknown code) attempt=1/3", text)
        self.assertIn("call=call-1 code=12 failed (unknown code) attempt=2/3", text)
        self.assertIn("call=call-1 code=0000 ok service=PRJ-000001 테스트 retries=2", text)

    def test_three_failures(self):
        with self.gate(), patch("phone.inbound.inbound_phone.synth", return_value=TONE[:960]), \
                patch("phone.kat.kat_gate.WAIT", 3), self.dial() as ws:
            self.begin(ws)
            self.assertTrue(self.hear(ws))
            self.press(ws, "1111")
            self.assertTrue(self.hear(ws))
            self.press(ws, "22")            # then silence: the entry times out
            self.assertTrue(self.hear(ws))
            self.press(ws, "3333")
            self.assertTrue(self.hear(ws))  # goodbye
            with self.assertRaises(ConnectionClosed):
                ws.recv(timeout=5)
        self.assertFalse(self.req("/project-options/1/customer-calls", cookie=self.owner)["items"])

    def test_key_stops_announcement(self):
        with self.gate(), patch("phone.inbound.inbound_phone.synth", return_value=TONE * 5), self.dial() as ws:  # 6 s
            self.begin(ws)
            json.loads(ws.recv(timeout=30))
            began = time.time()
            self.press(ws, "9")
            heard = self.hear(ws, wait=2)
            self.assertLess(len(heard), 16000)  # cut short, well under a second more
            self.assertLess(time.time() - began, 4)

    def test_announcement_file(self):
        with self.gate(), patch.object(kat_gate, "ROOT", kat_phone.Path(self.enterContext(
                __import__("tempfile").TemporaryDirectory()))) as root:
            (root / "prompts").mkdir()
            (root / "prompts" / "enter_code.ulaw").write_bytes(audioop.lin2ulaw(TONE[:3200], 2))
            self.assertEqual(len(kat_gate.prompt("enter_code", None, "local")), 1600)


if __name__ == "__main__":
    unittest.main()
