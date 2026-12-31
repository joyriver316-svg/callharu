import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from core.consultation.floor_intent import classify, corrected_request
from admin.monitoring.stream_calls import Session


class TestFloor(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.ws = AsyncMock()
        self.s = Session(self.ws, {})
        self.s.probing = True
        self.s.mic_token = 1
        self.s.raw_mic = bytearray(b"voice")
        self.s.mic_bytes = 4800
        self.s.cancel = AsyncMock()

    async def test_ack(self):
        self.assertIsNone(await self.s.check_floor("네"))
        self.ws.send_json.assert_not_awaited()
        self.assertFalse(await self.s.check_floor("아 네, 네.", True))
        self.s.cancel.assert_not_awaited()
        self.assertFalse(self.s.raw_mic)

    async def test_mixed(self):
        await self.s.check_floor("네")
        self.assertTrue(await self.s.check_floor("네 그런데"))
        await self.s.check_floor("네 그런데 언제요?", True)
        self.s.cancel.assert_awaited_once()
        self.ws.send_json.assert_awaited_once()
        self.assertTrue(self.ws.send_json.call_args.args[0]["partial"])
        self.assertTrue(self.s.raw_mic)

    async def test_confirmation(self):
        self.s.dialogue = SimpleNamespace(call=SimpleNamespace(confirming=False,numbers=SimpleNamespace(pending=True)))
        self.assertTrue(await self.s.check_floor("네", True))
        self.assertEqual(self.ws.send_json.call_args.args[0]["kind"], "확인 답변")

    def test_correction(self):
        self.assertEqual(classify("아니요"), "정정")
        self.assertEqual(classify("잠깐만요"), "중단 요청")
        self.assertEqual(classify("다른 방법"), "새 질문")
        self.assertEqual(classify("", True), "미인식")
        self.assertEqual(corrected_request("아니요, 잔금이 아니라 계약금은요?"), "계약금은요?")
        self.assertEqual(corrected_request("3일이 아니라 5일"), "3일이 아니라 5일")
