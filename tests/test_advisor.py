import unittest
from tests import test_travel_terms
from admin.policies import policy_center as c
from admin.operations.advisor import Advisor
from core.consultation.customer_memory import polish


class Dialog(unittest.TestCase):
    def setUp(self):
        test_travel_terms.Travel.setUp(self)
        self.agent=Advisor()
        self.ctx=None

    def ask(self,q,n=0):
        r=self.agent.reply(c.answer,self.p,self.refs,q,"",n,self.ctx)
        self.ctx=r.get("context")
        return r

    def test_correction_after_evidence(self):
        self.assertIn("10퍼센트",self.ask("개인 사정으로 숙박 여행 이틀 전 취소")["text"])
        self.assertIn("확인하실",self.ask("다음 조건을 알려 주실 수 있나요?")["text"])
        self.assertIn("20퍼센트",self.ask("그럼 하루 전에는")["text"])

    def test_topic_switch(self):
        self.ask("숙박 여행 이틀 전 개인 사정으로 취소")
        self.assertIn("출발 전날",self.ask("잔금 연장")["text"])
        self.assertFalse(self.agent.state)
        self.assertIn("판단할 수는 없습니다",self.ask("약관에 연장 가능하다고 하나요")["text"])
        self.assertFalse(Advisor().history)

    def test_discount_not_payment(self):
        self.ask("잔금을 언제까지 내야 하나요?")
        result=self.ask("잔금 관련해서 추가로 할인받을 방법이 있을까요?")
        self.assertNotIn("무통장입금",result["text"])
        self.assertIn("직원",result["text"])

    def test_installments(self):
        self.ask("잔금 기한 연장")
        r=self.ask("다른 방법으로 잔금을 나눠 낼 수 있나요?")
        self.assertIn("분할 납부",r["text"])
        self.assertNotIn("카드",r["text"])

    def test_payment_documents(self):
        self.ask("잔금 기한 연장")
        self.ask("다른 방법으로 잔금을 낼 수 있나요?")
        result=self.ask("필요한 서류 없이 잔금을 납부할 수 있나요?")
        self.assertIn("서류",result["text"])
        self.assertNotIn("출발 전날",result["text"])

    def test_permissions(self):
        self.ask("잔금 연장")
        self.assertTrue(self.ask("이번만 예외로 해 주세요",1)["stop"])
        self.p["profile"]["permissions"]=[]
        self.assertEqual(self.ask("약관 알려주세요")["reason"],"안내 권한 외")

    def test_spoken(self):
        self.assertEqual(polish("확인해 주가요?"),"확인해 주실 수 있나요?")
        self.assertEqual(polish("폭설으로 취소했어요."),"폭설로 취소됐어요.")
        self.assertEqual(polish("자료가 필요합니다가요?"),"자료가 필요한가요?")
