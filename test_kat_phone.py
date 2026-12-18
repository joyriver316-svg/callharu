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
import kat_phone
import test_customer_calls as base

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
    setUp = base.Operations.setUp
    req = base.Operations.req

    def dial(self, key=SECRET, stamp=None):
        stamp = str(stamp or int(time.time()))
        sign = "v1=" + hmac.new(key.encode(), f"{stamp}.call-1.stream-1".encode(), hashlib.sha256).hexdigest()
        return connect(self.url.replace("http", "ws") + kat_phone.PATH, additional_headers={
            "x-webhook-timestamp": stamp, "x-webhook-signature": sign,
            "x-kat-call-id": "call-1", "x-kat-stream-id": "stream-1"})

    def call(self, ws, speech, keys=""):
        """Greeting, one caller turn, the reply, then hang up. Returns the saved call."""
        def send(**msg):
            ws.send(json.dumps(msg))

        def hear():  # one burst of the agent's audio, as 8 kHz PCM
            pcm = b""
            while True:
                try:
                    msg = json.loads(ws.recv(timeout=1.5 if pcm else 30))
                except (TimeoutError, ConnectionClosed):  # quiet, or the agent ended the call
                    return pcm
                self.assertEqual(msg["event"], "media")
                self.assertEqual(msg["streamSid"], "stream-1")
                pcm += audioop.ulaw2lin(base64.b64decode(msg["media"]["payload"]), 2)

        send(event="connected", protocol="Call", version="1.0.0")
        send(event="start", start=dict(streamId="stream-1", callId="call-1", **{"from": "01000000000"},
                                       mediaFormat=dict(encoding="audio/x-mulaw", sampleRate=8000)))
        self.assertTrue(hear())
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
        root = "/project-options/1/customer-calls"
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
                patch("inbound_phone.synth", return_value=TONE[:960]), patch("inbound_phone.respond", answer), \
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
                patch("kat_phone.naver", naver), self.dial() as ws:
            said, saved = self.call(ws, TONE)
        self.assertEqual(len(said), 1600 + (-1600) % 320)
        self.assertEqual([p.split("/")[0] for p in sent], ["tts-premium", "recog", "tts-premium"])
        turns = [t["text"] for t in saved["turns"]]
        self.assertEqual(turns[1], "기본요금이얼마인가요")
        self.assertIn("1000", turns[2].replace(",", ""))

    def test_transfer_key(self):
        with patch.dict(os.environ, CG_KAT_SECRET=SECRET, CG_KAT_PROJECT="1", NAVER_CLOVA_CLIENT_ID=""), \
                patch("inbound_phone.synth", return_value=TONE[:960]), self.dial() as ws:
            _, saved = self.call(ws, b"", keys="0")
        self.assertEqual(saved["transfer"]["reason"], "고객 요청")
        self.assertIn("바로 연결할 수 없습니다", saved["turns"][-1]["text"])


if __name__ == "__main__":
    unittest.main()
