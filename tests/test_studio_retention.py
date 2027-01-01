import json
from shared.db import sqlstore
from unittest import TestCase
from app import callharu_portal as portal
from app.customers import studio_retention as rt
from app.reports import studio_conversion as cv

class Retention(TestCase):
    def setUp(self):
        self.db = sqlstore.temporary()
        self.db.executescript(portal.SCHEMA)
        self.addCleanup(self.db.close)
        self.now = 1800000000
        for uid in (1,2):
            profile = dict(shop='여행'+str(uid),sector='여행사',rules=[])
            self.db.execute('INSERT INTO businesses(id,profile) VALUES(?,?)',(uid,json.dumps(profile)))
        self.db.execute("INSERT INTO billing_account VALUES(2,?,1,0,0,1)",(rt.billing.months(self.now)[0],))

    def row(self,uid=1):
        return rt.analyze(self.db,self.now,uid)[0]

    def calls(self,age,n):
        t = self.now-age*rt.DAY
        self.db.executemany("INSERT INTO studio_calls(uid,started,updated,outcome,turns) VALUES(1,?,?,'ai',1)",[(t,t)]*n)

    def questions(self,age,good,bad):
        start = rt.perf.day_start(self.now)-age*rt.DAY
        for cause,n in [('AI 안내',good),('정책 근거 부족',bad),('고객의 직접 요청',60),('운영시간 외',90)]:
            rt.perf.bump(self.db,2,start,cause,'수하물',n)

    def test_paid_quality_and_scope(self):
        self.questions(21,19,1)
        self.questions(4,10,10)
        row=self.row(2)
        self.assertTrue(row['paid'])
        self.assertEqual(row['level'],'high')
        self.assertEqual(row['misses'],[1,10])
        self.assertEqual(row['totals'],[20,20])
        self.assertIn('수하물',rt.suggestion(self.db,2,self.now)['text'])
        self.assertIsNone(rt.suggestion(self.db,1,self.now))
        self.assertFalse(self.row()['paid'])

    def test_returning_owner_and_no_customer_reset(self):
        cv.mark(self.db,1,'join',self.now-31*rt.DAY)
        cv.mark(self.db,1,'use',self.now)
        self.assertEqual(self.row()['idle'],31)
        self.assertEqual(self.row()['level'],'high')
        cv.mark(self.db,1,'visit',self.now)
        self.assertEqual(rt.suggestion(self.db,1,self.now)['page'],'상담 규정')
        self.assertEqual(rt.analyze(self.db,self.now)[0]['score'],0)
        self.assertIsNone(rt.suggestion(self.db,1,self.now+rt.DAY))

    def test_combined_signals(self):
        self.calls(28,10)
        self.calls(14,5)
        self.calls(0,20)
        self.calls(29,30)
        self.assertEqual(self.row()['calls'],[10,5])
        self.assertEqual(self.row()['level'],'watch')
        cv.mark(self.db,1,'visit',self.now-15*rt.DAY)
        self.assertEqual(self.row()['level'],'high')
        self.assertEqual(len(self.row()['tips']),2)

    def test_sparse_and_missing_records(self):
        self.calls(22,9)
        self.questions(10,0,9)
        self.assertEqual(self.row()['level'],'unknown')
        self.assertEqual(self.row(2)['score'],0)
        self.calls(21,1)
        self.assertEqual(self.row()['level'],'high')

    def test_moderate_rise(self):
        self.questions(20,19,1)
        self.questions(7,16,4)
        self.assertEqual(self.row(2)['score'],30)
