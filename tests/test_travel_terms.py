import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from admin.policies import policy_center as c

class Travel(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(c,"DB",Path(tmp.name)/"trial.sqlite")
        db.start()
        self.addCleanup(db.stop)
        p=c.save_project(dict(company="예시",projectName="문의",category="주차장",active=True,greeting="안녕하세요"))
        self.pid=p["id"]
        lines=["국내여행약관","계약체결시 계약금(여행요금 중 계약금으로 별도 고지된 금액)을 ‘당사’에게 지급하여야 하며,",
           "계약금을 제외한 잔금을 여행출발 전일까지 ‘당사’에게 지급하여야 합니","다.",
           "여행자의 귀책사유로 여행자가 계약해제하는 경우 (당일여행인 경우)",
           "-여행개시 3일 전까지 통보시 ⇒ 전액환급",
           "-여행개시 2일 전까지 통보시 ⇒ 요금의 10% 배상",
           "-여행개시 1일 전까지 통보시 ⇒ 요금의 20% 배상",
           "-여행개시 당일 취소하거나 연락없이 불참한 경우 ⇒ 요금의 30% 배상",
           "(숙박여행인 경우)",
           "-여행개시 5일 전까지 취소 통보시 ⇒ 전액환급",
           "-여행개시 2일 전까지 취소 통보시 ⇒ 여행요금의 10% 배상",
           "-여행개시 1일 전까지 취소 통보시 ⇒ 여행요금의 20% 배상",
           "-여행개시 당일 취소하거나 연락없이 불참한 경우 ⇒ 여행요금의 30% 배상"]
        self.did=c.note(self.pid,dict(title="약관",kind="요금",text="\n".join(lines)))["id"]
        self.selection=list(range(len(lines)))
        c.publish(self.pid,self.did,dict(active=True,selected=self.selection))
        self.old,self.rows=c.snapshot(self.pid)
        c.add_category(dict(name="여행사"))
        c.save_project(dict(self.old,category="여행사",active=True))
        self.p,self.refs=c.snapshot(self.pid)

    def ask(self,q,context=None):
        return c.answer(self.p,self.refs,q,context=context)

    def test_change(self):
        self.assertEqual(self.p["category"],"여행사")
        self.assertEqual(self.rows,self.refs)
        self.assertEqual(self.p["profile"],self.old["profile"])
        with self.assertRaises(c.HTTPException):
            c.save_project(dict(self.old,category="병원",active=True))
        self.assertIn("계약할 때",self.ask("계약금 언제 내나요")["text"])
        for word in ("잔금","여행장금"):
            self.assertIn("출발 전날",self.ask(word+" 언제 납부해요")["text"])
        self.assertFalse(self.ask("주차 요금")["evidence"])

    def test_clarify_and_restrict(self):
        a=self.ask("취소하고 싶어요")
        self.assertEqual(a["reason"],"여행 조건 확인")
        b=self.ask("숙박여행인데 제가 취소할래요",a["context"])
        self.assertIn("며칠",b["text"])
        self.assertIn("10퍼센트",self.ask("이틀 전입니다",b["context"])["text"])
        self.p["profile"]["permissions"]=["요금"]
        self.assertEqual(self.ask("제가 숙박 여행 5일 전에 취소")["reason"],"안내 권한 외")

    def test_window(self):
        for kind,days,expect in [("당일",3,"전액"),("당일",2,"10퍼센트"),("숙박",4,"10퍼센트"),
                 ("숙박",5,"전액"),("숙박",1,"20퍼센트"),("당일",0,"30퍼센트")]:
            when=f"{days}일 전" if days else "출발 당일"
            a=self.ask(kind+"여행을 개인 사정으로 "+when+" 취소")
            self.assertIn(expect,a["text"])
            self.assertEqual(a["evidence"][0]["document"],self.did)

    def test_missing_evidence(self):
        c.publish(self.pid,self.did,dict(active=True,selected=[i for i in self.selection if i not in (3,6)]))
        self.p,self.refs=c.snapshot(self.pid)
        self.assertFalse(self.ask("잔금 납부")["evidence"])
        self.assertFalse(self.ask("개인 사정으로 당일여행 이틀 전 취소")["evidence"])
        self.assertFalse(self.ask("여행사가 숙박여행 이틀 전 취소")["evidence"])
