import json
import secrets
import time
from unittest.mock import patch
from tests import test_policy_access as harness
from admin.policies import policy_center as c
from admin.policies import policy_autoscan as auto

import unittest

class Automation(unittest.TestCase):
    req=harness.Accounts.req
    def setUp(self):
        harness.Accounts.setUp(self)
        self.owner=self.req("/policy-auth/setup",dict(login="admin",name="관리자",password=secrets.token_urlsafe(16)))
        self.req("/project-options",dict(company="자동 점검",active=True,greeting="안녕하세요",category="주차장"),self.owner)
        self.base="/project-options/1/"

    def note(self,title,text):
        return self.req(self.base+"notes",dict(title=title,text=text,kind="요금"),self.owner)["id"]

    def wait_for_scan(self,did):
        # Do not request the listing or the status endpoint until the server has persisted it.
        for _ in range(100):
            if not auto.status(1)[did].get("pending"):
                return
            time.sleep(.05)
        self.fail("background scan did not complete")

    def test_background(self):
        first=self.note("기본","기본요금은 1000원입니다.")
        second=self.note("추가 기준","기본요금은 2000원입니다.")
        self.wait_for_scan(second)
        status=self.req(self.base+"checks",cookie=self.owner)
        self.assertEqual(status[str(first)]["total"],0)
        self.assertEqual(status[str(second)]["total"],1)
        path=self.base+"docs/"+str(second)+"/analysis"
        with patch("admin.policies.policy_review.compare",side_effect=AssertionError):
            issue=self.req(path,cookie=self.owner)["alerts"][0]
            self.assertEqual(issue["status"],"충돌 의심")
            self.assertIn("proposal",issue)
        self.assertFalse(c.answer(*c.snapshot(1),"기본요금")["policyText"])
        user=dict(login="staff",name="담당자",password=secrets.token_urlsafe(16))
        self.req("/policy-auth/accounts",user,self.owner)
        self.req(self.base+"members",dict(user=2,role="editor"),self.owner)
        editor=self.req("/policy-auth/login",user)
        self.req(self.base+"checks",cookie=editor,status=403)
        self.req(path,cookie=editor,status=403)
        self.req(self.base+"docs/"+str(first),{"active":False},self.owner)
        self.wait_for_scan(second)
        self.assertEqual(auto.status(1)[second]["total"],0)
        self.req(path,cookie=self.owner,status=409)

    def test_alias(self):
        did=self.note("별칭","보관료(별칭: 짐값)는 3000원입니다.")
        self.wait_for_scan(did)
        with c.connection() as db:
            e=json.loads(db.execute("SELECT entries FROM search_terms WHERE document=?",(did,)).fetchone()[0])[0]
            self.assertIn("짐값",e["words"]["보관료"])
            self.assertEqual(e["relations"][0],["보관료","문서 기재 내용","3000원입니다."])
        with patch("admin.policies.policy_terms.dictionary_entry",side_effect=AssertionError):
            answer=c.answer(*c.snapshot(1),"짐값은 얼마인가요?")
            self.assertIn("3000원",answer["policyText"])
            self.assertEqual(answer["evidence"][0]["dictionaryMatch"],["보관료","짐값"])
        self.assertFalse(c.answer(*c.snapshot(1),"주말 짐값은 얼마인가요?")["policyText"])

    def test_same_document(self):
        did=self.note("내부","기본요금은 1000원입니다.\n기본 요금은 1,000원입니다.")
        self.wait_for_scan(did)
        self.assertEqual(auto.report(1,did)["alerts"][0]["status"],"중복")
        self.req(self.base+"docs/"+str(did),dict(active=True,selected=[0]),self.owner)
        self.wait_for_scan(did)
        self.assertEqual(auto.status(1)[did]["total"],0)
