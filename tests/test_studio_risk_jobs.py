import unittest
from shared.db import sqlstore
from datetime import date,timedelta
from fastapi import HTTPException
from app.reports import studio_risk_jobs as jobs


class RiskJobTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(jobs.SCHEMA)
        self.start=date(2026,1,29)
        self.alert=dict(month='2026-01',kind='sales',title='매출',reason='급감',action='확인')
        self.done=('2026-01-sales','manager')

    def check(self,n,paid=8,sales=100,done=None,complete=True):
        day=self.start+timedelta(days=n)
        months=['2025-11','2025-12','2026-01','2026-02','2026-03']
        rows=[dict(month=m,enteredSales=150,complete=True,prior=10,churn=10)
              for m in months if m<=day.strftime('%Y-%m')]
        rows[-1].update(enteredSales=sales,complete=complete)
        jobs.track(self.db,day,[self.alert] if n<=0 else [],rows,list(range(paid)),done)
        result=jobs.listing(self.db,day)
        self.assertEqual(len(result),1)
        return result[0]

    def test_same_period_and_month_reset(self):
        self.check(-7,10,60)
        self.check(0,done=self.done)
        self.assertEqual(self.check(1,done=(self.done[0],'other'))['actor'],'manager')
        result=self.check(7,sales=40)['checks'][0]['result']
        self.assertEqual(result['before']['sales'],40)
        self.assertEqual(result['after']['sales'],90)
        self.assertEqual(result['sales'],50)
        self.assertEqual(result['churn'],-20)
        spoken=jobs.briefing(self.db,self.start+timedelta(days=7),'개선업무')['text']
        self.assertIn('50원 증가',spoken)
        self.assertIn('20.0퍼센트포인트 하락',spoken)
        self.assertTrue(self.check(15)['checks'][1]['missed'])
        self.assertIsNotNone(self.check(30)['checks'][2]['result'])
        monthly=self.check(31)['checks'][3]['result']
        self.assertEqual(monthly['before']['month'],'2025-12')
        self.assertEqual(monthly['after']['month'],'2026-02')

    def test_gaps(self):
        self.check(0,done=self.done)
        result=self.check(7,complete=False)['checks'][0]['result']
        self.assertIsNone(result['sales'])
        self.assertIsNone(result['after']['sales'])
        self.assertIsNone(result['churn'])
        with self.assertRaises(HTTPException):
            self.check(8,done=('missing','manager'))
