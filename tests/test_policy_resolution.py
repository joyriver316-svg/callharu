import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from admin.policies import policy_center as c
from admin.policies import policy_review as review
from core.policies import policy_resolution as r


class Resolution(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db=patch.object(c,"DB",Path(folder.name)/"policies.sqlite")
        db.start()
        self.addCleanup(db.stop)
        self.pid=c.save_project(dict(company="테스트",category="주차장",greeting="안녕하세요",active=True))["id"]
        self.old=self.add("기본 요금은 1000원입니다.\n추가 요금은 500원입니다.")
        c.publish(self.pid,self.old,dict(active=True,selected=[0,1]))

    def add(self,text):
        return c.note(self.pid,dict(kind="요금",title="요금표",text=text))["id"]

    def proposal(self,text):
        self.new=self.add(text)
        report=review.check(self.pid,self.new,None)
        self.key=report["alerts"][0]["proposal"]
        return r.draft(self.pid,self.new,self.key,None)

    def apply(self,**kwargs):
        body=dict(approved=True,choice="직접 수정",kind="요금",text="기본 요금은 2000원입니다.")
        body.update(kwargs)
        return r.approve(self.pid,self.new,self.key,body)

    def test_conflict_review_and_stale(self):
        data=self.proposal("기본 요금은 2000원입니다.")
        self.assertTrue(data["choice"])
        self.assertEqual(len(data["options"]),2)
        for invalid in [dict(approved=False),dict(choice=""),dict(text=""),dict(kind="환불")]:
            with self.assertRaises(c.HTTPException):
                self.apply(**invalid)
        self.assertTrue(any("1000원" in a["text"] for a in c.snapshot(self.pid)[1]))
        self.add("추가 공지")
        with self.assertRaises(c.HTTPException):
            self.apply()

    def test_merge(self):
        text="기본 요금은 1000원입니다."
        with patch.object(r,"suggest",return_value=text):
            data=self.proposal(text+"\n정기권은 별도 문의하세요.")
        self.assertFalse(data["choice"])
        self.assertEqual(data["options"][0]["method"],"로컬 AI")
        self.apply(text=text,choice="통합안")
        self.assertCountEqual([x["text"] for x in c.snapshot(self.pid)[1]],[text,"추가 요금은 500원입니다."])
        self.assertEqual(c.directory()["stats"]["pending"],1)
        with self.assertRaises(c.HTTPException):
            self.apply()

    def test_internal(self):
        self.new=self.add("정기권은 매달 갱신합니다.\n정기권은 매달 갱신합니다.")
        reports=review.check(self.pid,self.new,None)
        alert=next(a for a in reports["alerts"] if a["old"]["id"]==self.new)
        self.key=alert["proposal"]
        data=r.draft(self.pid,self.new,self.key,None)
        self.assertEqual(data["options"][0]["method"],"원문 유지")
        self.apply(text="정기권은 매달 갱신합니다.")
        self.assertEqual(len(c.snapshot(self.pid)[1]),3)

