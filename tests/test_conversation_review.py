import unittest
from admin.operations.conversation_review import Tracker, from_turns

class Review(unittest.TestCase):
    def test_progress(self):
        t=Tracker()
        t.add("잔금 언제 내죠?","내일까지요.")
        t.add("걱정돼요","걱정이 크시겠습니다.")
        t.add("너무 답답해요","이해합니다.")
        t.add("아직 해결이 안 됐어요","진정하세요.")
        t.add("감사합니다","네")
        r=t.report()
        self.assertEqual((r["eligible"],r["matched"]),(3,1))
        self.assertEqual(r["first"]["index"],4)
        self.assertTrue(r["active"])
        self.assertEqual(r["outcome"],"미해결 명시")
        self.assertIn("→",r["steps"][1]["change"])
        t.add("이제 안심돼요","네")
        self.assertTrue(t.active)
        t.add("이제 해결됐어요","감사합니다")
        self.assertFalse(t.active)
        self.assertEqual(t.outcome,"고객이 해결 확인")

    def test_contact(self):
        t=Tracker()
        t.add("제 번호 010-1234-5678 담당자 연결해주세요","직원에게 문의해 주세요")
        self.assertNotIn("1234",str(t.report()))
        self.assertIn("문의 안내",t.action)
        t.add("직원 연결은 필요 없어요","네")
        self.assertFalse(t.active)
        self.assertEqual(t.first["index"],1)
        t.add("더 설명해주세요","확인이 어렵습니다. 직원에게 문의하세요.")
        self.assertFalse(t.active)
        t.add("담당자 연결해주세요","네")
        self.assertTrue(t.active)

    def test_policy(self):
        t=Tracker()
        t.add("분할 납부요","이 조항만으로 알 수 없습니다. 담당 직원에게 분할 납부가 가능한지 문의해 주세요.")
        self.assertTrue(t.active)

    def test_cut(self):
        r=from_turns([dict(role=1,text="걱정돼요"),dict(role=0,text="걱정되셨겠어요",cut=True),
                      dict(role=1,text="[미인식]"),dict(role=1,text="[미인식]",at=8.1)])
        self.assertEqual(r["first"]["at"],8.1)
        self.assertEqual(r["matched"],0)

    def test_no_assumptions(self):
        t=Tracker()
        t.add("걱정이 없어요","네","강한 강조")
        t.add("해결됐나요?","네")
        self.assertEqual(t.outcome,"불만 신호 없음")
        self.assertEqual(t.report()["eligible"],0)
