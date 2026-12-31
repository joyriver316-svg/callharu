import asyncio
import json
import os
import unittest
from unittest.mock import AsyncMock,patch
from admin.models import ai_gateway as g
from admin.policies import policy_center as c
from tests import test_system_settings
from core.usage.meter import Meter


class Connections(unittest.TestCase):
    setUp=test_system_settings.Settings.setUp
    req=test_system_settings.Settings.req
    owner=test_system_settings.Settings.owner
    root="/policy-auth/system"

    def test_profiles(self):
        owner=self.owner()
        url=self.root+"/provider"
        self.req(url,{},status=401)
        user=dict(login='editor',name='담당자',password='testpassword123')
        self.req('/policy-auth/accounts',user,owner)
        other=self.req('/policy-auth/login',user)
        self.req(url,{},other,403)
        with patch.dict(os.environ,{v:'' for v in g.ENV.values()}):
            for name in g.ENV:
                secret='test-placeholder-123456'
                data=dict(provider=name,key=secret,model='model-v1',action='save',version=0)
                saved=self.req(url,data,owner)
                self.assertTrue(saved['configured'])
                self.req(url,data,owner,409)
                with c.connection() as db:
                    self.assertEqual(g.profile(db,name,True),secret)
                    self.assertNotIn(secret.encode(),db.execute("SELECT secret FROM ai_profiles WHERE provider=?",(name,)).fetchone()[0])
                    self.assertNotIn(secret,str(db.execute("SELECT detail FROM events ORDER BY rowid DESC").fetchone()[0]))
                self.assertNotIn(secret,json.dumps(self.req(self.root,cookie=owner)))
                if name=='openai':
                    with patch('admin.monitoring.stream_calls.open_peer',new_callable=AsyncMock) as connect:
                        self.req(url,dict(data,key='',action='test'),owner)
                        connect.assert_awaited_once_with(secret)
                else:
                    self.req(url,dict(data,model='../url'),owner,422)
                    with patch('admin.models.ai_gateway.metadata') as probe:
                        self.req(url,dict(data,key='',action='test'),owner)
                        probe.assert_called_once_with(name,'model-v1',secret)
                self.assertFalse(self.req(url,dict(data,action='remove',version=1),owner)['configured'])

    def test_accounting(self):
        owner=self.owner()
        settings=self.req(self.root,cookie=owner)
        settings["values"].update(budget=5,fx=1000)
        self.req(self.root,settings,owner)
        usage=dict(input_tokens=1000,output_tokens=100,input_token_details=dict(text_tokens=1000),output_token_details=dict(text_tokens=100))
        self.assertEqual(g.price(usage),64000)
        self.assertFalse(g.blocked())
        async def consume():
            meter=Meter(AsyncMock(),track=True)
            await meter.start('peer',0,'turn')
            await meter.observe('peer',dict(type="response.done",response=dict(id='same',usage=usage)))
            self.assertTrue(meter.local_only())
        asyncio.run(consume())
        self.assertTrue(g.blocked())
        g.record(dict(response_id='same',usage=usage))
        s=self.req(self.root,cookie=owner)
        self.assertEqual(s['status']['spend']['spent'],6.4)
        with patch('admin.models.ai_gateway.month',return_value='2040-03'):
            self.assertFalse(g.blocked())
        s["values"]["budget"]=0
        self.req(self.root,s,owner)
        self.assertFalse(g.blocked())

    def test_rates(self):
        self.assertIsNone(g.price(None))
        usage=dict(input_tokens=100,output_tokens=20,input_token_details=dict(text_tokens=60,audio_tokens=40,cached_tokens=10,
            cached_tokens_details=dict(text_tokens=5,audio_tokens=5)),output_token_details=dict(text_tokens=10,audio_tokens=10))
        self.assertEqual(g.price(usage),55*40+35*320+10*4+10*240+10*640)

    def test_gpu(self):
        from shared.gpu_stats import busiest
        self.assertEqual(busiest([("pid_1_luid_x_eng_0",25),("pid_2_luid_x_eng_0",17),("pid_2_luid_x_eng_1",10)]),42)
        self.assertIsNone(busiest([]))


class Switch(unittest.IsolatedAsyncioTestCase):
    async def test_over_budget_project(self):
        from core.consultation.project_calls import Dialogue
        project=dict(id=1,category="주차장",revision=7,greeting="주차장입니다.",profile=c.DEFAULT_PROFILE)
        cfg=dict(projectId=1,revision=7,limit=0,question="기본 요금은?",fixedFirst=True)
        refs=[dict(kind="요금",text="기본 요금 천 원입니다.",place="1행")]
        with patch("admin.policies.policy_center.snapshot",return_value=(project,refs)):
            for mode in ("hybrid","openai","auto"):
                meter=Meter(None)
                meter.exhausted=True
                session=Dialogue(cfg,mode,meter)
                session.cloud=AsyncMock()
                meta,_=await session.prepare(0,1,2,b"",None,heard="기본요금")
                self.assertEqual(meta["engine"],"local")
                session.cloud.assert_not_called()
                self.assertIn("천 원",meta["text"])
