import unittest
from admin.monitoring.stream_calls import Session, split_phrase, topic


class StreamTests(unittest.TestCase):
    def test_skip_unplayed(self):
        s=Session(None,{})
        s.turns[1]=dict(role=0,parts=[("먼저",bytes(8000)),("나중",bytes(6000))])
        s.heard_until(1,4200)
        self.assertIn("먼저",s.history(2))
        self.assertNotIn("나중",s.history(2))

    def test_end_of_clause(self):
        self.assertEqual(split_phrase("한빛 주차장입니다, 말씀하세요"),("한빛 주차장입니다,","말씀하세요"))
        self.assertFalse(split_phrase("주차요금이 총 8,000원")[0])

    def test_no_release_on_weak_or_changed_intent(self):
        self.assertEqual(topic("팔천원"),"refund")
        self.assertFalse(topic("팔천원",True))
        self.assertFalse(topic("환불말고다른문의",True))
        self.assertNotEqual(topic("영수증"),topic("차단기고장",True))
        self.assertEqual(topic("팔천원전액환불요청드립니다",True),"refund")

if __name__=="__main__":
    unittest.main()
