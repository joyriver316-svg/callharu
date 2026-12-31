import json
import secrets
import time
from unittest.mock import patch
from tests import test_policy_access as harness
from admin.policies import policy_center as c
from core.policies import answer_design as design

import unittest

class Design(unittest.TestCase):
    req=harness.Accounts.req
    def setUp(self):
        harness.Accounts.setUp(self)
        self.owner=self.req("/policy-auth/setup",dict(login="admin",name="관리자",password=secrets.token_urlsafe(16)))
        self.req("/project-options",dict(company="자동 점검",active=True,greeting="안녕하세요",category="주차장"),self.owner)
        self.base="/project-options/1/"

    def note(self,title,text):
        return self.req(self.base+"notes",dict(title=title,text=text,kind="요금"),self.owner)["id"]


    def test_api(self):
        self.note("일반 요금","기본 요금은 1,000원입니다.")
        p,refs=c.snapshot(1)
        data=self.req(self.base+"design",cookie=self.owner)
        self.assertFalse(data["configured"])
        d=dict(design.DEFAULT,style="공감 우선",empathy=True,length="짧게")
        q="기본 요금은 얼마인가요?"
        path=self.base+"design"
        def preview(**kw):
            return self.req(self.base+"search",dict(question=q,**kw),self.owner)
        self.assertTrue(preview(design=d)["text"].startswith("문의해"))
        self.assertFalse(preview()["text"].startswith("문의해"))
        payload=dict(design=d,revision=data["revision"])
        revision=self.req(path,payload,self.owner)["revision"]
        self.assertEqual(revision,p["revision"]+1)
        self.req(path,payload,self.owner,409)
        self.assertEqual(c.snapshot(1)[0]["design"],d)
        self.assertFalse(c.answer(p,refs,q)["text"].startswith("문의해"))
        self.assertTrue(preview()["text"].startswith("문의해"))
        self.assertIn("직원",preview(design=dict(d,banned=["기 본 요 금"]))["text"])
        self.req(path,dict(payload,revision=revision,design=dict(d,banned=["안녕하세요"])),self.owner,422)
        user=dict(login="staff",name="담당자",password=secrets.token_urlsafe(16))
        self.req("/policy-auth/accounts",user,self.owner)
        self.req(self.base+"members",dict(user=2,role="editor"),self.owner)
        editor=self.req("/policy-auth/login",user)
        self.req(path,dict(payload,revision=revision),editor,403)
        self.req(path,dict(reset=True,revision=revision),self.owner)
        self.assertIsNone(c.snapshot(1)[0]["design"])

    def test_missing(self):
        self.note("기본","평일 경차 기본요금은 1000원입니다.")
        p,r=c.snapshot(1)
        p["design"]=dict(design.DEFAULT,required=["이용 요일","차량 종류"])
        a=c.answer(p,r,"기본 주차요금은 얼마인가요?")
        self.assertTrue(a["pending"])
        self.assertIn("평일",a["text"])
        b=c.answer(p,r,"평일입니다",context=a["context"])
        self.assertIn("차량",b["text"])
        result=c.answer(p,r,"경차예요",context=b["context"])
        self.assertIn("1000",result["text"])
        p["design"]["follow"]="한 번에 모아서"
        a=c.answer(p,r,"기본 주차요금은 얼마인가요?")
        self.assertIn("평일",a["text"])
        self.assertIn("차량",a["text"])
        self.assertNotIn("1000",a["text"])
        p["profile"]["permissions"]=[]
        self.assertEqual(c.answer(p,r,"기본 주차요금")["reason"],"안내 권한 외")

    def test_validation(self):
        for bad in (dict(length="무제한"),dict(empathy="on"),dict(required=["비밀번호"]),dict(banned=["."]),dict(style="공감 우선")):
            with self.assertRaises(c.HTTPException):
                design.validate(dict(design.DEFAULT,**bad))

class Engines(unittest.IsolatedAsyncioTestCase):
    async def test_all(self):
        from unittest.mock import AsyncMock
        from core.consultation.project_calls import Dialogue
        cfg=dict(projectId=1,revision=1,question="기본 요금",limit=0,fixedFirst=True,native=True)
        p=dict(category="주차장",profile=c.DEFAULT_PROFILE,revision=1,
               design=dict(design.DEFAULT,banned=["천원"],required=["이용 요일"]))
        r=[dict(text="평일 기본 요금 천 원입니다.",kind="요금",place="문구")]
        for engine in ["local","hybrid","auto","openai"]:
            with patch.object(c,"snapshot",return_value=(p,r)):
                d=Dialogue(cfg,engine,None)
            d.cloud=AsyncMock(return_value=(b"bad","천원입니다.",None,1,{}))
            meta,_=await d.prepare(0,1,2,b"",None,heard="기본 요금")
            self.assertFalse(meta["result"])
            self.assertIn("평일",meta["text"])
            meta,pcm=await d.prepare(0,1,4,b"",None,heard="평일입니다")
            self.assertFalse(pcm)
            self.assertIn("직원",meta["text"])
            self.assertTrue(meta["result"])
