import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from admin.policies import policy_center as c
from admin.policies import policy_review as audit


class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(c,"DB",Path(tmp.name)/"test.sqlite")
        db.start()
        self.addCleanup(db.stop)
        def create(name):
            return c.save_project(dict(company=name,category="주차장",active=True,greeting="안녕하세요"))["id"]
        self.a=create("가")
        self.b=create("나")
        self.body=dict(title="기준",kind="요금",text="기본 요금 1,000원")
        self.did=c.note(self.a,self.body)["id"]
        self.apply(self.did)

    def apply(self,did):
        c.publish(self.a,did,dict(active=True,selected=[0]))

    def test_scope_and_conflict(self):
        did=c.note(self.b,self.body)["id"]
        self.assertFalse(audit.check(self.b,did,None)["alerts"])
        text="기본요금 1000원\n기본 요금 2000원\n추가 요금 500원"
        new=c.note(self.a,dict(self.body,kind="할인",text=text))["id"]
        reports=audit.check(self.a,new,None)["alerts"]
        self.assertEqual({r["status"] for r in reports},{"중복","충돌 의심"})
        self.assertFalse(any("추가" in r["new"]["text"] for r in reports))
        with self.assertRaises(c.HTTPException):
            audit.move(self.b,self.did,dict(restore=False,state="적용 중"))

    def test_semantic(self):
        new=c.note(self.a,dict(self.body,text="처음 주차 비용은 천 원"))["id"]
        with patch.object(audit,"classify",return_value="A"):
            self.assertEqual(audit.check(self.a,new,None)["alerts"][0]["status"],"중복 의심")
        with patch.object(audit,"classify",side_effect=TimeoutError()):
            self.assertTrue(audit.check(self.a,new,None)["unavailable"])

    def test_edit_and_trash(self):
        rev=audit.edit(self.a,self.did,dict(name="새 요금",kind="운영 안내",lines=["기본 요금 3000원"]))["id"]
        self.assertEqual(c.snapshot(self.a)[1][0]["document"],self.did)
        self.apply(rev)
        self.assertEqual([r["document"] for r in c.snapshot(self.a)[1]],[rev])
        audit.move(self.a,rev,dict(restore=False,state="적용 중"))
        self.assertFalse(c.snapshot(self.a)[1])
        with self.assertRaises(c.HTTPException):
            self.apply(rev)
        audit.move(self.a,rev,dict(restore=True,state="삭제됨"))
        self.assertFalse(c.snapshot(self.a)[1])
        self.apply(rev)
        self.apply(self.did)
        self.assertEqual([r["document"] for r in c.snapshot(self.a)[1]],[self.did])

