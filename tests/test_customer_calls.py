import json, secrets, time, unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from tests import test_policy_access as fixture

class Operations(unittest.TestCase):
    req=fixture.Accounts.req

    def setUp(self):
        fixture.Accounts.setUp(self)
        self.owner=self.req('/policy-auth/setup',dict(login='author',name='담당자',password=secrets.token_urlsafe(16)))
        for name in ['테스트','둘째']:
            self.req('/project-options',dict(company=name,active=True,greeting='안녕하세요',category='주차장'),self.owner)
        self.req('/project-options/1/notes',dict(title='요금',kind='요금',text='기본 요금은 1000원입니다.'),self.owner)
        self.root='/project-options/1/customer-calls'

    def upload(self,consent=True):
        meta=json.dumps(dict(started='2026-01-01T12:00',consent=consent,suffix='1234',
            turns=[dict(role=1,text='주차 요금은 얼마인가요?',at=0),dict(role=0,text='기본 요금은 1000원입니다.',at=1),
                   dict(role=1,text='직원 연결해 주세요.',at=2)])).encode()
        req=Request(self.url+self.root,len(meta).to_bytes(4,'little')+meta+bytes(144000),
            {'Cookie':self.owner,'X-CG-Policy':'1','Origin':self.url,'Content-Type':'application/octet-stream'})
        with urlopen(req) as res:return json.load(res)['id']

    def test_history(self):
        self.req(self.root,status=401)
        self.assertEqual(len(self.req('/project-customer-options',cookie=self.owner)),2)
        with self.assertRaises(HTTPError) as error:self.upload(False)
        self.assertEqual(error.exception.code,422)
        cid=self.upload()
        with self.assertRaises(HTTPError) as error:self.upload()
        self.assertEqual(error.exception.code,409)
        path=self.root+'/'+str(cid)
        self.req(path.replace('/1/customer','/2/customer'),cookie=self.owner,status=404)
        with urlopen(Request(self.url+path+'/audio',headers={'Cookie':self.owner})) as res:
            self.assertEqual(res.read(4),b'RIFF')
        for _ in range(80):
            detail=self.req(path,cookie=self.owner)
            if detail['analysis']!='분석 중':break
            time.sleep(.05)
        self.assertTrue(detail['review']['unanswered'])
        self.assertEqual(len(detail['turns']),3)
        data=self.req(self.root+'?status=pending&q=1234',cookie=self.owner)
        self.assertEqual(data['total'],1)
        body=dict(state='처리 중',assignee=data['staff'][0]['id'],version=detail['version'])
        self.req(path+'/work',dict(body,assignee=999),self.owner,422)
        self.req(path+'/work',body,self.owner)
        self.req(path+'/work',body,self.owner,409)
        body.update(state='처리 완료',version=body['version']+1)
        self.req(path+'/work',body,self.owner,422)
        self.req(path+'/work',dict(body,note='연락 완료'),self.owner)
        self.assertEqual(len(self.req(path,cookie=self.owner)['actions']),3)
        self.assertEqual(self.req(self.root+'?status=pending',cookie=self.owner)['total'],0)

    def test_direct(self):
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from core.consultation.project_calls import ProjectStream
        from shared.auth import policy_access
        from admin.policies import policy_center
        async def run():
            ws=SimpleNamespace(cookies=dict([self.owner.split('=',1)]),app=SimpleNamespace(state=SimpleNamespace()),send_json=AsyncMock())
            policy_access.ws_access(ws,1)
            p,_=policy_center.snapshot(1)
            cfg=dict(projectId=1,mode="direct",limit=2,revision=p["revision"],question="직접 문의",customerCall=True,consent=True)
            session=ProjectStream(ws,cfg)
            session.mic_token=1
            session.reasoner=None
            with patch('core.consultation.project_calls.voice',return_value=bytes(48000)),patch.object(session.dialogue.call,'recognize',return_value='기본 요금이 얼마인가요?'):
                await session.reply(0,0,0)
                session.serial=2
                session.turns[2]=dict(role=1,heard='기본 요금이 얼마인가요?',parts=[],count=1)
                await session.reply(0,1,2,bytes(24000),item=True)
                session.heard_until(3,12000)
                await session.close()
                from admin.monitoring import customer_calls
                await asyncio.gather(*list(customer_calls.tasks))
            self.assertEqual(ws.send_json.call_args.args[0]["type"],"customerSaved")
        asyncio.run(run())
        d=self.req(self.root+'/1',cookie=self.owner)
        self.assertEqual([r["role"] for r in d["turns"]],[0,1,0])
        self.assertTrue(d["turns"][-1]["cut"])
        self.assertTrue(d["review"]["unanswered"])

    def test_access(self):
        cid=self.upload()
        new=dict(login="helper",name="담당자2",password=secrets.token_urlsafe(16))
        self.req('/policy-auth/accounts',new,self.owner)
        auth=self.req('/policy-auth/login',new)
        path=self.root+'/'+str(cid)
        self.req('/project-options/1/members',dict(user=2,role="editor"),self.owner)
        self.assertEqual(self.req(path,cookie=auth)['suffix'],'1234')
        self.req('/project-options/1/members',dict(user=2,role="viewer"),self.owner)
        self.assertEqual(self.req('/project-customer-options',cookie=auth),[])
        for target in [self.root,path,path+'/audio']:
            self.req(target,cookie=auth,status=403)
        self.req(path+'/work',dict(version=1,state="처리 중",assignee=2),auth,403)
