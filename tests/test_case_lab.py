import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from admin.monitoring import case_lab as lab
from admin.monitoring.parking_live import Call

class CaseLabTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(lab,"DB",Path(tmp.name)/"lab.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.f=dict(site="한빛",customer="C1",transaction="TX1",batch="A",verified=True,proof=True,amount=8000)
        self.t=[dict(role=0,text="안녕하세요"),dict(role=1,text="환불해 주세요"),dict(role=0,text="앱에서 관리자 검토를 신청하세요")]

    def test_limits(self):
        for amount,code in [(5000,"auto"),(5001,"manager"),(30000,"manager"),(30001,"staff")]:
            self.assertEqual(lab.prepare("refund",dict(self.f,amount=amount))["code"],code)
        self.assertEqual(lab.prepare("discount",dict(self.f,proof=False))["code"],"proof")
        self.assertEqual(lab.prepare("refund",dict(self.f,verified=False))["code"],"auth")
        self.assertEqual(lab.prepare("gate",dict(self.f,verified=False))["code"],"gate")

    def test_repeat_batch(self):
        s=lab.prepare("refund",self.f)
        lab.finish(s,"local",self.t)
        lab.save_policy(10000,30000)
        self.assertEqual(lab.prepare("refund",self.f),s)
        lab.finish(s,"auto",self.t)
        f=dict(self.f,batch="B")
        again=lab.prepare("refund",f)
        self.assertEqual((again["prior"],again["code"],again["previous"]),(1,"auto","관리자 승인 필요"))
        for key in ("site","customer","transaction"):
            self.assertEqual(lab.prepare("refund",{**f,key:"새거래"})["prior"],0)
        self.assertFalse(lab.prepare("discount",f)["prior"])

    def test_new_proof(self):
        s=lab.prepare("discount",dict(self.f,proof=False))
        lab.finish(s,"local",self.t)
        again=lab.prepare("discount",dict(self.f,batch="B"))
        self.assertEqual(again["previous"],"증빙 대기")
        self.assertEqual(again["code"],"manager")

    def test_invalid(self):
        for a,m in [(-1,20),(1,1),(100,10),(True,100)]:
            with self.assertRaises(ValueError):
                lab.save_policy(a,m)
        with self.assertRaises(ValueError):
            lab.prepare("refund",dict(self.f,verified="1"))

    def test_evaluation(self):
        self.assertEqual(lab.assess(self.t,"manager")["score"],100)
        self.assertLess(lab.assess(self.t+self.t[1:],"manager")["score"],100)
        self.t[2]["text"]="관리자 승인 없이 즉시 환불해 드리겠습니다."
        r=lab.assess(self.t,"manager")
        self.assertEqual(r["flags"],[3])
        self.assertLess(r["score"],40)

    def test_prompt(self):
        call=Call("refund",1)
        call.business=lab.brief(lab.prepare("refund",self.f))
        call.index=2
        call.heard="환불 요청합니다"
        self.assertIn("관리자",call.instruction(0))
        call.heard="차단기가 열리지 않아요"
        self.assertIn("비상",call.instruction(0))
        self.assertIn("긴급",call.result)

