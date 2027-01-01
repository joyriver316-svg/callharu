from shared.db import sqlstore
import unittest
from datetime import date
from fastapi import HTTPException
from app.reports import studio_risk_forecast as fc


def task(day,sales,churn,prior=None,n=7):
    r=dict(before=dict(customers=10),after=dict(customers=11),sales=sales,churn=churn)
    return dict(id=day,title='매출 급감',done=day,kind='sales',action='renew',checks=[
        dict(days=n,result=r,due='2026-04-01',prediction=prior)])


class Scenarios(unittest.TestCase):
    day=date(2026,5,1)

    def setUp(self):
        self.db=sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(fc.SCHEMA)
        self.tasks=[task('2026-01-01',100,-3),task('2026-02-01',200,-1)]
        self.todo=dict(id='x',done=None,kind='sales',action='renew',methods=['renew','other'],checks=[])
        fc.attach(self.db,self.tasks+[self.todo],self.day)

    def test_separation(self):
        a,b=self.tasks
        self.assertFalse(fc.train([a,a],str(self.day)))
        self.assertFalse(fc.train([a,dict(b,action='other')],str(self.day)))
        self.assertFalse(fc.train([a,dict(b,kind='churn')],str(self.day)))
        self.assertFalse(fc.train([a,b],'2026-04-01'))
        b['checks'][0]['result']['after']['customers']=9
        self.assertFalse(fc.train([a,b],str(self.day)))
        self.assertFalse(self.todo['simulations']['other'])

    def test_snapshot_and_errors(self):
        pending=self.todo
        values=pending['simulations']['renew']
        with self.assertRaises(HTTPException):
            fc.freeze(self.db,[pending],self.day,'x','renew',[],True)
        fc.freeze(self.db,[pending],self.day,'x','renew',values,True)
        fc.attach(self.db,[pending],self.day)
        with self.assertRaises(HTTPException):
            fc.freeze(self.db,[pending],self.day,'x','other',[])
        executed=dict(task('2026-03-03',130,-1),id='x')
        fc.attach(self.db,[executed],self.day)
        check=executed['checks'][0]
        self.assertEqual(check['prediction']['sales'],150)
        self.assertEqual(check['errors'],dict(sales=20,churn=1))
        self.assertIn('20원',fc.explain([executed],self.day,'예측오차')['text'])

    def test_bias_and_backoff(self):
        p=dict(sales=0,churn=0,base=dict(sales=0,churn=0))
        cases=[task('a',100,-4,p),task('b',200,-2,p)]
        result=fc.train(cases,str(self.day))['sales','renew'][0]
        self.assertEqual(result['verified'],2)
        self.assertEqual(result['sales'],200)
        self.assertEqual(result['churn'],-4)
        self.assertEqual(result['mae']['sales'],150)
        p['sales']=-100
        self.assertEqual(fc.train(cases,str(self.day))['sales','renew'][0]['sales'],150)
