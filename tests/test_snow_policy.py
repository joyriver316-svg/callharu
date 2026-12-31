import unittest
from admin.policies import policy_center as c
from admin.policies import policy_travel as t
from admin.policies.policy_terms import Index, features


class Snow(unittest.TestCase):
    def setUp(self):
        self.p=dict(category="여행사")
        lines=["국내여행약관",
            "1. 여행조건은 다음 각 호의 1의 경우에 한하여 변경될 수 있습니다.",
            "천재지변, 전란, 정부의 명령, 운송 숙박기관 등의 파업 휴업 등으로 여행의 목적을 달성할 수 없는 경","우",
            "2. 계약서 등에 명시된 여행일정을 변경하는 경우에는 해당 날짜의 일정이 시작되기 전에 여행자의 서면 동의를 받아야 합니다.",
            "3. 천재지변, 사고, 납치 등 긴급한 사유가 발생하여 여행자로부터 여행일정 변경 동의를 받기 어렵다고 인",
            "정되는 경우에는 제2항에 따른 일정변경 동의서를 받지 아니할 수 있습니다. 다만, ‘당사’는 사후에 서면",
            "으로 그 변경 사유 및 비용 등을 설명하여야 합니다.",
            "천재지변, 전란, 정부의 명령, 운송·숙박기관 등의 파업·휴업 등",
            "으로 여행의 목적을 달성할 수 없는 사유로 취소하는 경우","계약금환급"]
        self.refs=Index([dict(document=1,kind="요금",name="약관.pdf",text=s,place=str(i)+"줄") for i,s in enumerate(lines)],[features(s) for s in lines])
        self.positions={(1,i):i for i in range(len(lines))}
        self.refs.travel=t.compile_terms(self.refs,self.positions)
        self.q="폭설로 눈이 와서 여행이 어렵게 됐다고 연락 받았어요"

    def test_refund_follow_up(self):
        from admin.operations.advisor import Advisor
        from core.policies.answer_design import DEFAULT
        self.p["design"]=dict(DEFAULT,required=["취소 사유","취소 시점","여행 유형"])
        a=Advisor()
        d={}
        for q in ("폭설로 여행이 취소되었어요","약관 근거가 있나요?","그럼 환불은요?"):
            d=a.reply(c.answer,self.p,self.refs,q,d.get("policyText",""),0,d.get("context"))
            self.assertNotIn("이유가 무엇",d["text"])
        self.assertIn("계약금",d["text"])
        self.assertTrue(d["evidence"])
        d=a.reply(c.answer,self.p,self.refs,"다른 예약인데 취소하려고요","",0,d.get("context"))
        self.assertNotIn("폭설",d["text"])
        self.assertFalse(a.state)

    def test_snow(self):
        a=c.answer(self.p,self.refs,self.q)
        self.assertIn("취소됐나요",a["text"])
        self.assertNotIn("3.",a["text"])
        self.assertNotIn("환급",a["text"])
        self.assertEqual(a["evidence"][0]["place"],"1줄 ~ 3줄")
        b=c.answer(self.p,self.refs,"여행사에서 취소라고 했어요",context=a["context"])
        self.assertIn("계약금을 돌려",b["text"])
        self.assertEqual(b["evidence"][0]["place"],"8줄 ~ 10줄")
        b=c.answer(self.p,self.refs,"취소가 아니라 일정 변경이래요",context=a["context"])
        self.assertIn("서면 동의",b["text"])
        self.assertNotIn("계약금",b["text"])

    def test_consent(self):
        a=c.answer(self.p,self.refs,"폭설로 동의 없이 일정을 변경해도 되나요?")
        self.assertIn("서면으로 설명",a["text"])
        self.assertEqual(a["evidence"][1]["place"],"5줄 ~ 7줄")
        del self.positions[1,6]
        self.refs.travel=t.compile_terms(self.refs,self.positions)
        self.assertFalse(c.answer(self.p,self.refs,"폭설로 일정 변경 동의가 필요한가요?")["evidence"])

    def test_conditions(self):
        self.p["profile"]=dict(c.DEFAULT_PROFILE,permissions=["요금"])
        self.assertFalse(c.answer(self.p,self.refs,self.q)["evidence"])
        self.assertFalse(c.answer(self.p,self.refs,"폭설로 여행 취소")["evidence"])
        self.assertFalse(c.lookup(self.p,[self.refs[5]],"긴급한 사유가 발생하여")["evidence"])

    def test_list_number(self):
        ref=dict(self.refs[5],text="3. 보관료는 3.5만원입니다.")
        self.assertEqual(c.lookup(self.p,[ref],"보관료는 얼마인가요?")["text"],"보관료는 3.5만원입니다.")
