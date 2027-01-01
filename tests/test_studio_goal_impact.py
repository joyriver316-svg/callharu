from shared.db import sqlstore
import unittest
from app.dashboard import studio_goal_impact as impact, studio_goal_coach as coach
from datetime import date


class Impact(unittest.TestCase):
    def setUp(self):
        self.db=sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(impact.SCHEMA)
        self.day='2028-02-27'
        self.base=dict(paid=list(range(10)),trial=list(range(10,20)))
        self.after=dict(paid=list(range(12)),trial=list(range(12,20)))
        self.g=dict(fixed=10,budget=20)
        self.r=dict(day=self.day,profit=100,spent=20,estimates=0)

    def observe(self,n,state=None,profit=180,spent=20):
        impact.observe(self.db,impact.shift(self.day,n),state or self.base,
                       dict(profit=profit,estimates=0),spent)

    def start(self,key='convert',done=True):
        impact.action(self.db,1,self.g,self.r,self.base,dict(task=key,done=done),dict(best=key))

    def get(self,n):
        return impact.summary(self.db,impact.shift(self.day,n))

    def test_checkpoints_and_learning(self):
        for n in impact.DAYS:
            self.observe(-n)
        self.start()
        self.start()
        for n in impact.DAYS:
            self.observe(n,self.after)
            self.observe(n,self.after)
            report=self.get(n+1)
            item=report['entries'][0]
            self.assertEqual(item['vote'],(n,1))
            self.assertEqual(report['samples']['convert'],1)
            m=item['checks'][impact.DAYS.index(n)]['metrics']
            self.assertEqual((m['after']['conversion'],m['after']['churn'],m['delta']),(20,0,50))
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM goal_reviews').fetchone()[0],3)
        v=dict(price=40000,cost=10000,deadline='2028-12-31',churn=3,
               conversion=10,cpa=16000,budget=20,target=1000000)
        r=dict(self.r,eta='2028-10-31',short=10,growth=1)
        args=(v,r,dict(paid=10,trial=50),date.fromisoformat(self.day),coach.DEFAULTS)
        self.assertEqual(coach.compare(*args)['best'],'ads')
        self.assertEqual(coach.compare(*args,report['weights'])['best'],'convert')
        self.observe(35)
        self.assertNotIn('"state"',self.db.execute('SELECT baseline FROM goal_actions').fetchone()[0])

    def test_undo_and_missing(self):
        self.start('check')
        self.start()
        self.start(done=False)
        self.assertFalse(self.get(1)['entries'])
        self.start()
        self.observe(14,self.after)
        item=self.get(15)['entries'][0]
        self.assertTrue(item['checks'][0]['missed'])
        self.assertIsNone(item['vote'])
        self.assertIsNone(item['checks'][1]['metrics']['before'])

    def test_overlapping_or_estimated(self):
        self.observe(-7)
        self.start()
        self.observe(7,self.after,spent=None)
        self.assertEqual(self.get(8)['weights']['convert'],1)
        self.start('retain')
        self.observe(7,self.after)
        self.assertEqual(self.get(8)['weights']['convert'],1)

    def test_ads_only_new_signups(self):
        first=dict(self.base,joined=list(range(20)))
        last=dict(self.after,joined=list(range(24)),paid=list(range(12))+[20])
        self.assertEqual(impact.rates(first,last,'ads')['conversion'],25)
        self.assertEqual(impact.rates(first,last,'convert')['conversion'],20)

    def test_decline(self):
        self.observe(-7,dict(paid=list(range(8)),trial=list(range(8,20))))
        self.start()
        self.observe(7,profit=110)
        self.assertLess(self.get(8)['weights']['convert'],1)
