import unittest
from unittest.mock import patch,AsyncMock
from core.consultation.customer_memory import polish
from admin.policies.policy_speech import spoken_korean
from core.consultation.project_calls import speech_parts, Dialogue, incremental_decode

class FastTurn(unittest.IsolatedAsyncioTestCase):
    def test_compact(self):
        self.assertEqual(spoken_korean("잔금납부일를연장할수있나요"),"잔금납부일을연장할수있나요")
        self.assertEqual(spoken_korean("3월5일20%를연장하지않아요"),"3월5일20%를연장하지않아요")
        self.assertEqual(polish("다른 방법으로 잔금을 나눠 낼 수 있을까요?"),"그럼 잔금을 나눠 낼 수 있을까요?")
        self.assertIn("내면 되는지",polish("잔금을 언제까지 내야 할 수 있는지 확인해 주실 수 있나요?"))

    def test_heard_advisor(self):
        from admin.policies.policy_speech import heard_advisor
        s="원하시는브이를정해담당직원에게물의주세요"
        self.assertEqual(heard_advisor(s,"잔금 납부"),"원하시는납부일을정해담당직원에게문의해주세요")
        self.assertEqual(heard_advisor(s,"관광 문의"),s)

    def test_revision(self):
        seen=[]
        with patch("admin.monitoring.stream_calls.recognizer"),patch("admin.monitoring.stream_calls.transcript",side_effect=["","잔금","잔금말고","계약금"]):
            self.assertEqual(incremental_decode(bytes(19200),seen.append),"계약금")
        self.assertEqual(seen,["잔금","잔금말고"])

    async def test_chunks(self):
        d=Dialogue.__new__(Dialogue)
        from types import SimpleNamespace
        d.call=SimpleNamespace(ending=False)
        d.send_chunk=AsyncMock()
        line="문의해 주셔서 감사합니다. 잔금은 전날까지입니다. 감사합니다."
        self.assertEqual(len(speech_parts(line)),2)
        with patch("core.consultation.project_calls.voice",return_value=b"ab"):
            pcm,_=await d.stream_answer(line,"F1",1,0)
        self.assertEqual(pcm,b"ab"+bytes(4800)+b"ab")
        self.assertEqual(d.send_chunk.await_count,2)
