import unittest, json, secrets
from admin.operations import coach_learning as cl
from admin.policies import policy_center as c
from tests import test_customer_calls as tc
from admin.operations.advisor import intent


class Learning(unittest.TestCase):
    setUp=tc.Operations.setUp
    req=tc.Operations.req
    path='/project-options/1/coach-feedback'

    def sample(self,line='많이 걱정되셨겠어요.',feedback='이제 해결됐어요'):
        with c.connection(True) as db:
            p=c.project(db,1)
            q='잔금이 걱정돼요'
            turns=[dict(role=1,text=q),dict(role=0,operator=1,text=line,coaching=dict(reply='안녕하세요.',request=q)),dict(role=1,text=feedback)]
            cid=db.execute("""insert into customer_calls(project,revision,started,origin,suffix,seconds,digest,transcript,summary,state)
                values(1,?,datetime('now','localtime'),'검증용 예시','',10,?,?,?,'확인 필요')""",
                (p['revision'],secrets.token_hex(),json.dumps(turns,ensure_ascii=False),q)).lastrowid
            for _ in range(2):cl.collect(db,p,cid,turns)
            return dict(cid=cid,pos=1,revision=p['revision'])

    def test_scope(self):
        self.req(self.path,status=401)
        self.sample()
        self.sample(feedback='감사합니다.')
        self.assertFalse(self.req(self.path,cookie=self.owner)['rules'][0]['active'])
        self.sample()
        self.sample(feedback='아직 해결이 안 됐어요')
        data=self.req(self.path,cookie=self.owner)
        self.assertEqual((data['total'],data['unknown'],data['resolved']),(4,1,2))
        self.assertTrue(data['rules'][0]['active'])
        self.assertEqual(self.req(self.path.replace('/1/','/2/'),cookie=self.owner)['total'],0)
        self.sample(feedback='해결 안 됐어요')
        self.assertFalse(self.req(self.path,cookie=self.owner)['rules'][0]['active'])

    def test_review(self):
        path=self.path+'/review'
        body=self.sample('많이 걱정되셨겠어요. 5만원 환불 가능합니다.')
        self.assertEqual(self.req(self.path,cookie=self.owner)['rules'],[])
        self.req(path,dict(body,decision='반려'),self.owner)
        self.req(path,dict(body,decision='반려'),self.owner,409)
        other=self.sample('무료입니다.')
        self.assertEqual(body['revision'],other['revision'])
        approve=dict(other,decision='승인',kind='요금',text='추가 요금은 담당자가 확인합니다.')
        self.req(path,dict(approve,revision=-1),self.owner,409)
        self.req(path,approve,self.owner)
        self.assertEqual(self.req(self.path,cookie=self.owner)['revision'],other['revision']+1)
        self.req(path,approve,self.owner,409)

    def test_feedback(self):
        for text in ['해결됐어요?', '감사합니다.', '불편해요', '해결됐다고요?', '']:
            self.assertEqual(cl.response_outcome(text),cl.UNKNOWN)
        from admin.policies.policy_speech import spoken_korean
        self.assertIn('약관',spoken_korean('잔금기준은약간어디에서확인할수있을까요'))
        self.assertEqual(spoken_korean('약간 늦었어요'),'약간 늦었어요')
        self.assertEqual(intent('잔금납부일을늦출수있나요'),'연장')
