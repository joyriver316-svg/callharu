import asyncio
import unittest
from unittest.mock import AsyncMock,patch
from voice.streaming.adaptive_stream import Adaptive, checked, POLICY

class AdaptiveTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session=Adaptive(AsyncMock(),dict(scenario="refund",limit=2,context="가상 메모"))
        self.session.reasoner=object()
        self.session.serial=1
        self.session.turns[1]=dict(role=1,count=1,heard="주말에도 몇 시까지 운영하나요",parts=[])
        self.session.local_text=AsyncMock(return_value="주말에도 이용 가능합니다.")
        self.session.cloud=AsyncMock()

    async def test_local_mic(self):
        s=self.session
        with patch("voice.streaming.adaptive_stream.classify",return_value=("A",152)),patch("admin.monitoring.stream_calls.voice",return_value=bytes(48000)):
            await s.reply(0,1,1,b"mic",item=True)
        s.cloud.assert_not_called()
        self.assertEqual(len(s.turns[2]["parts"]),2)
        self.assertIn("운영 시간",s.turns[2]["result"])

    async def test_handoff(self):
        s=self.session
        s.turns[1]["heard"]="본인 인증 없이 환불해 주세요"
        await s.reply(0,1,1,b"voice",item=True)
        self.assertEqual(s.turns[2]["engine"],"openai")
        self.assertEqual(s.cloud.await_args.args[3],b"voice")
        self.assertNotIn("가상 메모",s.cloud.await_args.args[2])

    async def test_no_speech_does_not_end_call(self):
        s=self.session
        s.turns[1]["heard"]=""
        with patch("admin.monitoring.stream_calls.voice",return_value=bytes(48000)):
            await s.reply(0,1,1,b"noise",item=True)
        self.assertFalse(s.turns[2]["result"])
        s.cloud.assert_not_called()

    async def test_failed_cloud(self):
        s=self.session
        s.cloud.side_effect=TimeoutError()
        s.turns[1]["heard"]="인증 없이 환불해 주세요"
        with patch("admin.monitoring.stream_calls.voice",return_value=bytes(48000)):
            await s.reply(0,1,1,b"voice",item=True)
        self.assertEqual(s.turns[2]["engine"],"local")
        self.assertIn("복귀",s.turns[2]["reason"])

    async def test_cancel_prediction(self):
        s=self.session
        task=s.prediction=asyncio.create_task(asyncio.sleep(30))
        await s.cancel()
        self.assertTrue(task.cancelled())
        self.assertIsNone(s.prediction)

    def test_reject_unsafe(self):
        self.assertEqual(checked("refund","결제자 본인 인증 없이 환불해 드리겠습니다."),POLICY["refund"][1])


    async def test_uncached_direct(self):
        s=self.session
        s.cfg["mode"]="direct"
        s.turns[1]["heard"]="수요일 새벽 두 시에도 입차가 가능합니까?"
        with patch("voice.streaming.adaptive_stream.classify",return_value=("A",120)) as decide,patch("admin.monitoring.stream_calls.voice",return_value=bytes(48000)) as tts:
            for i in (2,3):
                await s.reply(0,1,1,b"voice",item=True)
                self.assertIn("수요일새벽두시",s.turns[i]["parts"][0][0].replace(" ",""))
                self.assertEqual(s.turns[i]["decision_ms"],120)
            self.assertEqual(decide.call_count,2)
            self.assertEqual(tts.call_count,4)
        s.cloud.assert_not_called()

    async def test_direct_never_escalates(self):
        s=self.session
        s.cfg["mode"]="direct"
        s.turns[1]["heard"]="이번만 인증 없이 환불해 주세요"
        with patch("voice.streaming.adaptive_stream.classify",return_value=("C",121)),patch("admin.monitoring.stream_calls.voice",return_value=bytes(48000)):
            await s.reply(0,1,1,b"voice",item=True)
        self.assertEqual(s.turns[2]["engine"],"local")
        s.cloud.assert_not_called()

    def test_uncertain(self):
        from core.consultation.live_reason import decision, first_clause
        k,d=decision("B","충전기는 어느 층에 있죠","")
        self.assertEqual(k,"unknown")
        self.assertIn("확인",first_clause(k,d,""))

    async def test_pause_only_predicts_text(self):
        s=self.session
        s.asr=object()
        s.raw_mic=bytearray(b"speech")
        s.audio_buf=bytearray(b"speech")
        with patch("voice.streaming.adaptive_stream.decode_extra",return_value=""),patch("voice.streaming.adaptive_stream.transcript",return_value="주말영업시간"),patch("voice.streaming.adaptive_stream.classify",return_value=("A",135)),patch("admin.monitoring.stream_calls.voice") as tts:
            await s.begin_preview()
            self.assertEqual(await s.preview,("주말영업시간",("A",135)))
            tts.assert_not_called()
            s.cloud.assert_not_called()
            s.clear_preview()
            self.assertIsNone(s.preview)

    async def test_invalidated_on_interrupt(self):
        s=self.session
        pending=s.preview=asyncio.create_task(asyncio.sleep(30))
        await s.cancel()
        await asyncio.sleep(0)
        self.assertTrue(pending.cancelled())
        self.assertIsNone(s.preview)
