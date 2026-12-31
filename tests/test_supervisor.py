import json
import secrets
import unittest
from unittest.mock import patch
from tests import test_travel_terms
from tests import test_policy_access
from admin.policies import policy_center as c
from admin.operations import supervisor as sv

class Review(unittest.TestCase):
    def setUp(self):
        test_travel_terms.Travel.setUp(self)
        self.q="개인 사정으로 숙박 여행을 출발 이틀 전에 취소하면 위약금을 줄일 수 있을까요?"
        self.cfg=dict(projectId=self.pid,revision=self.p["revision"],limit=2,question=self.q)
        self.call=c.ProjectCall(self.cfg)

    def turn(self,line,heard=None):
        sv.capture(self.call,dict(role=1,text=self.q))
        sv.capture(self.call,dict(role=0,text=line,input_used=heard or self.q,plan="적용 정책 인용"))

    def test_no_contradiction_without_prior(self):
        self.q="잔금은 언제 내야 할까요?"
        self.turn("잔금은 출발 전날까지 내시면 됩니다.")
        with patch.object(sv,"judge",return_value="D"):
            r=sv.review(self.call,None)
        self.assertNotIn("앞선 답변과 불일치",str(r))
        self.assertEqual(r["journey"]["eligible"],0)

    def test_learn(self):
        self.turn("여행요금의 10퍼센트를 배상하셔야 합니다.")
        r=sv.review(self.call,None)
        self.assertEqual(r["learned"],["위약금 감면"])
        self.assertNotIn(self.q,json.dumps(r,ensure_ascii=False))
        self.assertTrue(sv.save(self.call,"local",r))
        self.assertFalse(sv.save(self.call,"local",r))
        new=c.ProjectCall(self.cfg)
        new.index=2
        new.heard=self.q
        text=new.generate(None)
        self.assertIn("감면",text)
        self.assertIn("10퍼센트",text)
        self.assertNotIn("위약금 감면",self.call.advisor.guides)
        with c.connection(True) as db:
            db.execute("UPDATE supervisor_rules SET enabled=0")
        self.assertFalse(c.ProjectCall(self.cfg).advisor.guides)
        other=c.save_project(dict(company="다른기업",category="여행사",active=True,greeting="테스트"))
        self.assertFalse(c.snapshot(other["id"])[1].guides)
        c.save_project(dict(self.p,active=True,greeting="변경한 첫 안내"))
        self.assertFalse(sv.save(new,"auto",r))
        self.assertFalse(c.snapshot(self.pid)[1].guides)

    def test_wrong_number(self):
        self.turn("여행요금의 30퍼센트를 배상합니다.","취소 문의입니다")
        r=sv.review(self.call,None)
        self.assertIn("정책 수치 불일치",str(r))
        self.assertFalse(r["learned"])

    def test_unverified_and_permissions(self):
        self.call.p["profile"]["permissions"]=[]
        self.turn("담당자 확인이 필요합니다.")
        with patch.object(sv,"judge",return_value="C"):
            r=sv.review(self.call,object())
        self.assertFalse(r["learned"])
        self.assertFalse(r["items"][0]["sources"])

    def test_model_candidate_never_teaches(self):
        self.q="잔금은 언제까지인가요?"
        self.turn("잔금은 출발 전날까지 내셔야 합니다.")
        with patch.object(sv,"judge",return_value="B"):
            r=sv.review(self.call,object())
        self.assertIn("AI 검토 후보",str(r))
        self.assertFalse(r["learned"])

    def test_same_turn_and_mic(self):
        sv.capture(self.call,dict(role=0,text="안녕하세요"))
        sv.capture(self.call,dict(role=1,text="모의 고객"))
        sv.capture(self.call,dict(role=0,input_used="질문",text="답변"),True)
        self.assertEqual(self.call.audit,[(3,"","질문","답변","")])

class API(unittest.TestCase):
    setUp=test_policy_access.Accounts.setUp
    req=test_policy_access.Accounts.req
    def test_authorization(self):
        owner=self.req("/policy-auth/setup",dict(login="author",name="담당자",password=secrets.token_urlsafe(16)))
        self.req("/project-options",dict(company="테스트",active=True,greeting="안녕하세요",category="주차장"),owner)
        url="/project-options/1/supervision"
        self.req(url,status=401)
        r=self.req(url,cookie=owner)
        self.assertTrue(r["manage"])
        with c.connection(True) as db:
            db.execute("INSERT INTO supervisor_rules(project,revision,rule) VALUES(1,?,?)",(r["revision"],"기한 연장"))
        data=dict(enabled=False,rule="기한 연장",revision=r["revision"])
        self.req(url,dict(data,revision=999),owner,409)
        self.req(url,data,owner)
        self.assertFalse(self.req(url,cookie=owner)["rules"][0]["enabled"])
