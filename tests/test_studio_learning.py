from shared.db import sqlstore
import unittest
from app.stores import studio_learning as learn
from app.stores import studio_questions as sq


class Learning(unittest.TestCase):
    def setUp(self):
        self.reference=dict(review=False,source='안내서')
        self.time=dict(topic='조식',aspect='시간',question='조식은 언제 제공되나요?',ref='1-0')
        self.price=dict(topic='조식',aspect='요금',question='조식은 얼마인가요?',ref='1-1')
        self.items=[self.time,self.price]

    def learn(self,item,text,heard):
        return learn.propose(item,self.reference,text,heard,self.items,[])

    def test_missing_time_unit(self):
        original='조식 몇 시부터 이용할 수 있나요?'
        heard='조식 몇 부터 이용할 수 있나요?'
        rule=self.learn(self.time,original,heard)
        self.assertEqual(learn.correct(heard,[rule]),original)
        self.assertEqual(learn.correct('주말 '+heard,[rule]),'주말 '+heard)

    def test_route(self):
        q='조식 이용료가 어떻게 되나요?'
        self.assertIsNone(sq.match_expected(q,self.items))
        r=self.learn(self.price,q,q)
        self.assertEqual(learn.route('조식 이용료를 알려 주세요.',self.items,[r]),self.price)
        for extra in ['주말','어린이','50%','할인','당일']:
            self.assertNotEqual(learn.route(extra+q,self.items,[r]),self.price)

    def test_no_unsafe_training(self):
        for q in ['조식은 5천원인가요?', '주말 조식 이용료가 어떻게 되나요?', '조식은 무료인가요?']:
            self.assertIsNone(self.learn(self.price,q,q))
        self.reference['review']=True
        self.assertIsNone(self.learn(self.price,'조식 이용료가 어떻게 되나요?','조식 이용료가 어떻게 되나요?'))

    def test_account_and_revision(self):
        q='조식 이용료가 어떻게 되나요?'
        r=self.learn(self.price,q,q)
        db=sqlstore.temporary()
        self.addCleanup(db.close)
        db.executescript(learn.SCHEMA)
        learn.save(db,1,'a',[r,r])
        self.assertEqual(learn.read(db,1,'a'),[r])
        self.assertEqual(learn.read(db,2,'a'),[])
        self.assertEqual(learn.read(db,1,'b'),[])
