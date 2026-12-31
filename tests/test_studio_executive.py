import json
import sqlite3
from datetime import datetime
from unittest import TestCase
from app import callharu_portal as portal
from app.reports import studio_billing as billing
from app.dashboard import studio_executive as hq


class Executive(TestCase):
    def setUp(self):
        self.now = int(datetime(2026, 2, 10, tzinfo=hq.KST).timestamp())
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(portal.SCHEMA)

    def add(self, uid, month):
        self.db.execute("INSERT INTO businesses(id,profile) VALUES(?,?)",
                        (uid, json.dumps(dict(shop='hidden-shop',sector='여행사'))))
        if month:
            ts = int(datetime.fromisoformat(month+'-01').replace(tzinfo=hq.KST).timestamp())
            portal.studio_conversion.mark(self.db,uid,'join',ts)

    def plan(self, uid, month, tier, sales=None, cost=None):
        self.db.execute('INSERT INTO billing_account VALUES(?,?,?,?,?,1)',(uid,month,tier,sales,cost))

    def rows(self):
        return hq.report(self.db,self.now)['rows']

    def test_no_denominators(self):
        rows = self.rows()
        self.assertEqual(len(rows),12)
        self.assertEqual(rows[0]['month'],'2025-03')
        for name in ('retention','churn','conversion','margin'):
            self.assertIsNone(rows[-1][name])

    def test_exclude_undated_from_signups(self):
        self.add(1,None)
        self.add(2,'2026-02')
        rows = self.rows()
        self.assertEqual(rows[-2]['total'],0)
        self.assertEqual(rows[-1]['total'],2)
        self.assertEqual(rows[-1]['joined'],1)
        self.assertEqual(rows[-1]['unknown'],1)
        self.assertNotIn('hidden-shop',str(rows))

    def test_previous_month_cohort_and_return(self):
        for uid in (1,2,3,4):
            self.add(uid,'2024-09')
        self.add(5,'2026-02')
        for uid in (1,2,3):
            self.plan(uid,'2024-10',1)
        self.plan(1,'2026-01',0)
        self.plan(1,'2026-02',1)
        self.plan(2,'2026-02',0)
        self.plan(3,'2026-02',2)
        self.plan(5,'2026-02',1)
        rows = self.rows()
        self.assertEqual(rows[0]['kept'],3)
        last = rows[-1]
        self.assertEqual((last['trial'],last['free'],last['paid']),(1,2,3))
        self.assertEqual((last['eligible'],last['converted'],last['returned']),(2,1,1))
        self.assertEqual((last['conversion'],last['retention'],last['churn']),(50,50,50))
        self.assertEqual(last['paid'],last['kept']+last['converted']+last['returned'])

    def test_monthly_ledger_parity(self):
        for uid in (1,2,3):
            self.add(uid,'2025-12')
        self.plan(1,'2025-12',1)
        self.plan(2,'2026-01',2,0,250000)
        self.plan(3,'2026-02',0,500,0)
        self.db.execute("INSERT INTO billing_usage VALUES(1,'2026-02',355,12000001,1250)")
        self.db.execute("INSERT INTO billing_usage VALUES(3,'2026-02',10,1,60)")
        config = dict(billing.DEFAULT,unit=[4,10,5])
        self.db.execute("INSERT INTO billing_rates VALUES('2026-02',?,1)",(json.dumps(config),))
        rows = self.rows()
        self.assertLess(rows[-2]['profit'],0)
        self.assertEqual(rows[-1]['units'],[365,202,1310])
        self.assertEqual(rows[-1]['estimatedCost'],355*4+201*10+1250*5)
        for r in rows:
            ledger = billing.report(self.db,None,self.now,r['month'],True)['rows']
            for key,source in [('sales','sales'),('cost','expense'),('profit','profit')]:
                self.assertEqual(r[key],sum(x[source] for x in ledger))

    def test_forecast_completed_months(self):
        for uid in (1,2,3):
            self.add(uid,'2025-11')
        self.plan(1,'2025-11',1,29000,1000)
        self.plan(1,'2026-01',0,0,400)
        self.plan(2,'2025-12',2,79000,2000)
        self.plan(3,'2026-02',3,100000,500000)
        f=hq.report(self.db,self.now)['forecast']
        self.assertEqual(f['history'],['2025-11','2025-12','2026-01'])
        self.assertEqual(f['mix'],[0,1,1])
        self.assertEqual(f['new'],.67)
        self.assertEqual(f['churn'],33.33)
        self.assertEqual(f['variable'],750)
        self.assertEqual(f['freeCost'],133)
        self.assertFalse(f['partialCost'])

    def test_forecast_empty(self):
        f=hq.report(self.db,self.now)['forecast']
        self.assertIsNone(f['new'])
        self.assertIsNone(f['churn'])
        self.assertIsNone(f['variable'])
        self.assertEqual(f['mix'],[0,0,0])

    def test_same_month_signup_conversion(self):
        self.add(1,'2025-12')
        self.add(2,'2025-12')
        self.add(3,'2026-02')
        self.add(4,None)
        self.plan(1,'2025-12',1)
        self.plan(2,'2026-01',1)
        self.plan(3,'2026-02',1)
        self.plan(4,'2026-01',1)
        f=hq.report(self.db,self.now)['forecast']
        self.assertEqual((f['signups'],f['sameMonth'],f['signupRate']),(2,1,50))
