import unittest
import uuid
from admin.policies import policy_center as c
from admin.operations import comparison_history as history
from tests.test_customer_calls import Operations
from fastapi import HTTPException

class History(unittest.TestCase):
    setUp=Operations.setUp
    req=Operations.req

    def test_rounds(self):
        path="/project-options/1/test-history"
        self.req(path,status=401)
        token=c.access.session.set(c.access.digest(self.owner.split('=',1)[1]))
        self.addCleanup(c.access.session.reset,token)
        p,_=c.snapshot(1)
        cfg=dict(projectId=1,revision=p["revision"],limit=1,question="주차 요금은 얼마인가요?")
        test=dict(id='TX-12345678',kind="new",prior=0,batch=uuid.uuid4().hex,fields=dict(departure="2026-12-26",deposit="10000000",extra="010-1234-5678"))
        turns=[dict(role=1,text=cfg["question"],moves=["근거 요청"]),dict(role=0,text="기본 요금은 1000원입니다.",heard=cfg["question"])]
        for engine in ["local","hybrid"]:
            history.prepare(1,test,engine)
            history.save(cfg,test,engine,turns)
        rows=self.req(path,cookie=self.owner)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["n"],1)
        self.assertEqual(rows[0]["fields"],dict(departure="2026-12-26",deposit="10000000",extra="[번호]"))
        self.assertEqual(self.req("/project-options/2/test-history",cookie=self.owner),[])
        with self.assertRaises(HTTPException):history.prepare(1,test,"local")
        next_test=dict(test,kind="repeat",prior=1,batch=uuid.uuid4().hex)
        with self.assertRaises(HTTPException):history.prepare(2,next_test,"local")
        cfg["question"]="약관 근거가 궁금해요."
        ref=history.prepare(1,next_test,"local")
        call=c.ProjectCall(dict(cfg,resume=ref))
        self.assertEqual(call.memory.goal,turns[0]["text"])
        self.assertEqual(call.memory.moves,["근거 요청"])
        self.assertEqual(len(call.advisor.history),1)
        self.assertEqual(call.memory.replies,[turns[1]["text"]])
        from unittest.mock import patch
        bot=c.ProjectCall(dict(cfg,resume=ref,autonomous=True,question="고객 AI 자동 질문"))
        bot.index=1
        with patch("core.consultation.project_calls.opening_question",return_value="주차비 할인도 받을 수 있나요?") as generate:
            self.assertEqual(bot.generate(None),"주차비 할인도 받을 수 있나요?")
            self.assertIn(turns[1]["text"],generate.call_args.args[2])
        history.save(cfg,next_test,"local",turns)
        self.assertEqual(self.req(path,cookie=self.owner)[0]["n"],2)
        self.assertEqual(len(self.req(path+"/"+test["id"],cookie=self.owner)),3)
        with self.assertRaises(HTTPException):history.prepare(1,dict(next_test,batch=uuid.uuid4().hex),"auto")
