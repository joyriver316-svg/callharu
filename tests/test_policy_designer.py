import unittest
from admin.policies import policy_center as c
from tests import test_customer_calls as fixture


class Designer(unittest.TestCase):
    setUp=fixture.Operations.setUp
    req=fixture.Operations.req
    base='/project-options/1/designer'
    body=dict(topic="주차권 재발급",scope="등록 고객",kind="요금",decision="review",
              condition="구매 이력이 필요합니다.",step="영수증을 제출해 주세요.")

    def draft(self,**extra):
        data=dict(self.body,**extra)
        result=self.req(self.base+'/review',data,self.owner)
        return dict(data,text=result['text'],token=result['token'],confirm=True)

    def test_signed(self):
        self.req(self.base,status=401)
        d=self.draft()
        self.assertTrue(d['token'])
        self.assertFalse(c.snapshot(1)[1].designed)
        for change,status in [({'text':'주차권 재발급 불가'},409),({'confirm':False},422),({'scope':'전체'},409)]:
            self.req(self.base+'/apply',dict(d,**change),self.owner,status)
        self.req(self.base.replace('/1/','/2/')+'/apply',d,self.owner,409)
        res=self.req(self.base+'/apply',d,self.owner)
        self.req(self.base+'/apply',d,self.owner,409)
        p,refs=c.snapshot(1)
        answer=c.answer(p,refs,'주차권 재발급이 되나요?')
        self.assertEqual(answer['evidence'][0]['document'],res['id'])
        self.assertIn('영수증',answer['text'])
        self.assertFalse(self.draft()['token'])
        self.assertFalse(c.snapshot(2)[1].designed)

    def test_conflict(self):
        for value in ['1,000','2000']:
            self.assertFalse(self.draft(topic="기본 요금",condition=f"기본 요금은 {value}원입니다.")['token'])
        self.assertFalse(self.draft(topic="기본 요금",condition="2,000원이 부과됩니다.")['token'])
        self.assertFalse(self.draft(decision="allow",condition="주차권 재발급은 불가합니다.")['token'])
        self.req(self.base+'/review',dict(self.body,kind='미등록'),self.owner,422)

    def test_stale(self):
        d=self.draft()
        self.req('/project-options/1/notes',dict(title='추가',kind='요금',text='추가 요금은 200원입니다.'),self.owner)
        self.req(self.base+'/apply',d,self.owner,409)
