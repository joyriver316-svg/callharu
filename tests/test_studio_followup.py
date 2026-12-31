import json
import sqlite3
from unittest import TestCase
from app import callharu_portal as portal
from app.customers import studio_followup as follow
from app.reports import studio_conversion as cv

DAY=follow.DAY


class Followup(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        self.today=follow.perf.day_start(1800000000)
        self.now=self.today+13*3600
        self.tip=dict(reason='상담량 감소',text='링크 확인')
        self.db.execute("INSERT INTO businesses(id,profile) VALUES(1,?)",(json.dumps(dict(shop='여행사')),))

    def plan(self,ts,tier):
        month=follow.billing.months(ts)[0]
        self.db.execute("REPLACE INTO billing_account VALUES(1,?,?,NULL,NULL,1)",(month,tier))

    def volume(self,d,n):
        self.db.executemany("INSERT INTO studio_calls(uid,started,outcome) VALUES(1,?,'ai')",
                           [(self.today+d*DAY,)]*n)

    def answers(self,d,n,bad):
        for label,count in [('AI 안내',n-bad),('정책 근거 부족',bad),('고객의 직접 요청',50)]:
            follow.perf.bump(self.db,1,self.today+d*DAY,label,'기타',count)

    def result(self,n):
        return follow.history(self.db,self.now+31*DAY)[0]['checks'][n]['result']

    def test_dates_and_immutable_results(self):
        self.plan(self.now,1)
        self.volume(-1,5)
        self.volume(0,22)
        self.answers(-2,20,9)
        self.assertFalse(follow.start(self.db,1,self.now,None))
        self.assertTrue(follow.start(self.db,1,self.now,self.tip))
        self.assertFalse(follow.start(self.db,1,self.now+DAY,self.tip))
        self.volume(1,7)
        self.answers(7,20,7)
        due=self.today+8*DAY
        self.assertEqual(follow.capture(self.db,due-1),0)
        self.assertEqual(follow.capture(self.db,due),1)
        first=self.result(7)
        self.assertEqual(first['gain'],2)
        self.assertEqual(first['quality'],10)
        self.assertEqual(first['protected'],29000)
        self.assertIsNone(self.result(14))
        self.volume(1,50)
        self.assertEqual(follow.capture(self.db,self.today+31*DAY),2)
        self.assertEqual(self.result(7),first)
        self.assertFalse(self.result(30)['kept'])
        self.assertEqual(follow.capture(self.db,self.today+31*DAY),0)

    def test_return_visit_only_in_correct_window(self):
        follow.start(self.db,1,self.now,self.tip)
        cv.mark(self.db,1,'visit',self.now)
        cv.mark(self.db,1,'visit',self.today+8*DAY)
        cv.mark(self.db,1,'visit',self.today+21*DAY)
        follow.capture(self.db,self.today+31*DAY)
        self.assertFalse(self.result(7)['kept'])
        self.assertTrue(self.result(14)['kept'])
        self.assertFalse(self.result(30)['kept'])
        self.assertEqual(self.result(14)['protected'],0)

    def test_catchup_after_archive_and_sparse_quality(self):
        self.answers(-4,9,9)
        follow.start(self.db,1,self.now,self.tip)
        self.answers(2,15,0)
        self.volume(2,6)
        self.volume(12,8)
        late=self.today+42*DAY
        follow.perf.archive(self.db,late)
        follow.capture(self.db,late)
        self.assertEqual(self.result(7)['calls'],6)
        self.assertEqual(self.result(14)['calls'],8)
        self.assertIsNone(self.result(7)['quality'])
        self.assertEqual(self.result(7)['protected'],0)
        follow.capture(self.db,self.now+121*DAY)
        self.assertFalse(self.db.execute('SELECT 1 FROM retention_checks').fetchone())

    def test_free_downgrade_and_inactive_period(self):
        self.plan(self.now,1)
        follow.start(self.db,1,self.now,self.tip)
        self.plan(self.now+30*DAY,0)
        self.volume(27,8)
        follow.capture(self.db,self.today+31*DAY)
        self.assertTrue(self.result(30)['active'])
        self.assertFalse(self.result(30)['kept'])
        self.assertEqual(self.result(30)['protected'],0)

    def test_no_double_counting_subscription_change(self):
        self.plan(self.now,1)
        follow.start(self.db,1,self.now,self.tip)
        self.plan(self.now+30*DAY,2)
        self.volume(27,8)
        follow.capture(self.db,self.today+31*DAY)
        self.assertEqual(self.result(30)['protected'],29000)
        self.assertTrue(follow.start(self.db,1,self.now+31*DAY,self.tip))
        self.assertEqual(len(follow.history(self.db,self.now+31*DAY)),2)
