import unittest
from types import SimpleNamespace
from unittest.mock import patch
from admin.operations import practice_train as training


class Retraining(unittest.TestCase):
    def setUp(self):
        self.call=SimpleNamespace(drills=set(training.MOVES),tried=set(),p={})
        self.reply=dict(reason="적용 정책 인용",policyText="원문",text="잔금은 출발 전날까지입니다.",
                        stop=False,evidence=[dict(place="12쪽 · 28줄",name="여행사_국내여행약관.pdf")])

    def test_untrusted_commands(self):
        self.assertEqual(training.select("proof",["연결 한계","승인",{},None,"근거 위치"]),{"근거 위치"})
        self.assertFalse(training.select("benefit","비용 공감"))
        self.assertEqual(training.select("human",["연결 한계","비용 공감"]),{"연결 한계"})

    def test_reference(self):
        training.adapt(self.call,"정확한 기준이 궁금해요",self.reply)
        self.assertIn("국내여행약관 12쪽",self.reply["text"])
        self.assertEqual(self.reply["policyText"],"원문")
        training.adapt(self.call,"약관을 알려주세요",self.reply)
        self.assertEqual(self.call.applied,[])

    def test_cues(self):
        for word,key in [("비용이 부담돼요","비용 공감"),("너무 답답해요","불편 공감")]:
            training.adapt(self.call,word,self.reply)
            self.assertEqual(self.call.applied,[key])
        self.assertNotIn("승인",self.reply["text"])

    def test_no_invention(self):
        self.reply["evidence"]=[]
        training.adapt(self.call,"약관의 정확한 기준",self.reply)
        self.assertFalse(self.call.applied)
        for constraint in [dict(stop=True),dict(pending=True),dict(reason="안내 권한 외")]:
            training.adapt(self.call,"너무 부담돼요",dict(self.reply,**constraint))
            self.assertFalse(self.call.applied)
        with patch.object(training.answer_design,"blocked",return_value=True):
            training.adapt(self.call,"답답합니다",self.reply)
            self.assertFalse(self.call.applied)

    def test_advice_preserves_limit(self):
        for q,key in [("잔금 연장","연장 절차"),("잔금 분할","분할 절차")]:
            r=dict(self.reply,text="담당 직원의 확인이 필요합니다.")
            training.adapt(self.call,q,r)
            self.assertEqual(self.call.applied,[key])
            self.assertIn("직원의 확인이 필요",r["text"])
            self.assertNotIn("승인",r["text"])

    def test_staff(self):
        r=dict(self.reply,text="담당자와 통화를 원하시는군요.")
        training.adapt(self.call,"담당자와 직접 통화하고 싶어요",r)
        self.assertTrue(self.call.transfer_explained)
        self.assertIn("연결이 어렵습니다",r["text"])
