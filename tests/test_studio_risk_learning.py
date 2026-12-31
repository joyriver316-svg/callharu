import unittest
from app.reports.studio_risk_learning import METHODS, learn, prioritize


def sample(day,sales=50,churn=-1,kind='sales',index=0,windows=(30,),customers=20):
    result=dict(before=dict(customers=customers),after=dict(customers=customers),sales=sales,churn=churn)
    return dict(kind=kind,level=1,done=day,action=METHODS[kind][index],
                checks=[dict(days=n,result=result) for n in windows])


class Learning(unittest.TestCase):
    def test_independent(self):
        first=sample('a',windows=(7,14,30,0))
        self.assertFalse(learn([first,first,sample('b',churn=None),sample('c',customers=9)]))
        pick=learn([first,sample('b')])['sales']
        self.assertEqual((pick['count'],pick['window']),(2,'30일'))

    def test_no_cross_pooling(self):
        self.assertFalse(learn([sample('a'),sample('b',windows=(7,)),sample('c',index=1),sample('d',kind='churn')]))

    def test_balance(self):
        self.assertFalse(learn([sample('a',churn=1),sample('b',churn=2)]))
        self.assertFalse(learn([sample('a',sales=-1,kind='churn'),sample('b',sales=-1,kind='churn')]))
        self.assertFalse(learn([sample('a'),sample('b',sales=-1)]))
        self.assertTrue(learn([sample('a',kind='churn',sales=0),sample('b',kind='churn',sales=0)]))

    def test_order_and_downgrade(self):
        tasks=[sample('a',churn=0),sample('b',churn=0),sample('c',index=1),sample('d',index=1)]
        pending=sample(None)
        prioritize(tasks+[pending])
        self.assertEqual(pending['methods'][0],METHODS['sales'][1])
        self.assertEqual(tasks[0]['action'],METHODS['sales'][0])
        tasks.extend([sample('e',index=1,sales=-50),sample('f',index=1,sales=-50)])
        self.assertEqual(learn(tasks)['sales']['method'],METHODS['sales'][0])
