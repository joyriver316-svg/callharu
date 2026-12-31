import asyncio,json,unittest,tempfile
from types import SimpleNamespace
from unittest.mock import patch,AsyncMock
from pathlib import Path
from admin.models import model_trials as m
from admin.policies import policy_center as c
from core.usage.meter import Meter

class Trial(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        p=patch.object(c,"DB",Path(temp.name)/"test.sqlite")
        p.start()
        self.addCleanup(p.stop)
        self.d=SimpleNamespace(call=SimpleNamespace(p=dict(id=2,revision=3,profile={})),priority="balanced",
              selection="compare",meter=Meter(AsyncMock(),True),last_answer="계약금은 계약 시 납부합니다.")
        self.q="잔금은 언제 납부하나요?"
        self.line="잔금은 출발 전날까지 납부합니다."

    def test_scoring(self):
        self.assertFalse(m.grade('1,2',['a','b'],[2])[1])
        self.assertFalse(m.grade('1',['a','b'],[1,2])[1])
        self.assertFalse(m.grade('0',['a','b'],[1,2])[1])
        self.assertTrue(m.grade('2,1',['a','b'],[2,1])[1])
        self.assertGreater(m.rank(100,100,1,'fast',1000),m.rank(100,1000,0,'fast',1000))
        self.assertLess(m.rank(100,100,1,'cheap',1000),m.rank(100,1000,0,'cheap',1000))

    async def test_common_input_history(self):
        prompts=[]
        def generate(model,prompt):
            prompts.append(prompt)
            pool=json.loads(prompt.split("\n")[-1])["문장"]
            return next(i for i,x in pool.items() if x==self.line)
        def external(k,p,key,prompt):return generate(None,prompt),1000
        async def realtime(prompt,key):return generate(None,prompt),1000
        def profile(db,k,unlock=False):
            return "mock" if unlock else dict(configured=True,model=k,version=1,rates=[1,2])
        with patch("admin.models.ai_gateway.profile",profile),patch.object(m,"external",external),patch.object(m,"realtime",realtime),patch.object(m,"generate_local",generate):
            actual,report=await m.trial(self.d,self.q,self.line,None)
            self.assertEqual(actual,self.line)
            self.assertEqual(len(prompts),4)
            self.assertEqual(len(set(prompts)),1)
            self.assertEqual(len(report["rows"]),4)
            self.assertEqual(report["selected"],"local")
            with c.connection() as db:self.assertEqual(db.execute("select count(*) from ai_spend").fetchone()[0],3)
            self.d.selection='smart'
            _,report=await m.trial(self.d,self.q,self.line,None)
            self.assertEqual(len(report['history']),4)
            self.assertEqual(len(prompts),5)
            self.d.call.p["revision"]=4
            _,report=await m.trial(self.d,self.q,self.line,None)
            self.assertEqual(report["history"],{})
            self.d.selection="compare"
            self.d.meter.exhausted=True
            _,report=await m.trial(self.d,self.q,self.line,None)
            self.assertEqual(len(prompts),7)
            self.assertEqual(report["rows"][1]["status"],"예산 도달")

    async def test_exclude_unsafe(self):
        self.d.meter.exhausted=True
        with patch.object(m,"generate_local",return_value="99"):
            value,report=await m.trial(self.d,self.q,self.line,None)
            self.assertEqual(value,self.line)
            self.assertEqual(report["selected"],"policy")
