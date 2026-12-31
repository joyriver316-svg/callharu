import unittest
from voice.streaming.turn_pacing import pacing
from admin.policies.policy_speech import advisor_terms

class Pacing(unittest.TestCase):
    def test_emotion(self):
        p=lambda q:pacing(q,None)["target_ms"]
        self.assertLess(p("급해요 잔금 연장"),p("잔금 연장"))
        self.assertGreater(p("걱정돼요 잔금 연장"),p("잔금 연장"))
        self.assertLess(p("잔금 언제"),p("잔금 분할"))
        self.assertLess(p("답답해요 잔금 분할"),p("잔금 분할"))
        self.assertIsNone(pacing("",None))
    def test_rate(self):
        p=lambda n:pacing("잔금을언제내야할까요",bytes([0,4])*n)["target_ms"]
        self.assertLess(p(24000),p(72000))
    def test_articulate(self):
        from core.consultation.project_calls import articulate
        self.assertEqual(articulate("국내여행 문의를 도와드리겠습니다."),"국내여행, 문의를 도와드리겠습니다.")
        self.assertEqual(articulate("잔금 30%는 변경되지 않습니다."),"잔금 30%는 변경되지 않습니다.")

    def test_recognition(self):
        raw="국내여행을도와드리겠습니다"
        alt="국내여행문의를도와드리겠습니다"
        self.assertEqual(advisor_terms(raw,alt),alt)
        self.assertEqual(advisor_terms(raw,raw),raw)
        self.assertEqual(advisor_terms("3일전취소불가","4일전취소가능"),"3일전취소불가")
