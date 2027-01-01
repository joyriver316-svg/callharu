from datetime import date
from shared.db import sqlstore
import unittest

from fastapi import HTTPException
from app.dashboard import studio_goal_coach as coach


class GoalCoach(unittest.TestCase):
    def setUp(self):
        self.db=sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(coach.SCHEMA)
        self.day=date(2027,2,28)
        self.g=dict(price=40000,cost=10000,deadline='2027-12-31',churn=3,
                    conversion=10,cpa=30000,budget=300000,target=1000000)
        self.r=dict(day=self.day.isoformat(),eta='2027-10-31',short=10,profit=800000,
                    growth=1,spent=300000)
        self.row=dict(paid=100,trial=50)

    def calc(self,**settings):
        return coach.compare(self.g,self.r,self.row,self.day,dict(coach.DEFAULTS,**settings))

    def test_three_rankings_and_loss(self):
        result=self.calc()
        self.assertEqual(result['best'],'convert')
        self.assertEqual(result['options'][1]['gain'],1.5)
        self.assertEqual(result['options'][1]['daily'],50)
        self.assertIn('funnel',result['tasks'])
        self.assertEqual(self.calc(trialCost=1000)['best'],'retain')
        self.assertEqual(self.calc(trialCost=1000,paidCost=1000)['best'],'ads')
        self.g['cpa']=100000
        self.assertIsNone(self.calc(trialCost=5000,paidCost=3000)['best'])

    def test_existing_budget_and_churn_limits(self):
        self.r.update(spent=0)
        self.assertEqual(self.calc()['need'],0)
        self.assertIn('budget',self.calc()['tasks'])
        self.r.update(spent=None)
        self.g.update(cpa=0,conversion=100,churn=0)
        self.assertIsNone(self.calc()['best'])
        self.assertIn('review',self.calc()['tasks'])

    def test_on_track_and_late(self):
        self.r.update(short=0)
        self.assertIn('watch',self.calc()['tasks'])
        self.r.update(eta='추세 부족',growth=0)
        self.assertEqual(self.calc()['pace'],1)
        self.g.update(deadline='2027-01-31')
        self.assertIsNone(self.calc()['best'])
        self.assertIn('reset',self.calc()['tasks'])

    def test_checklist_isolation_and_settings(self):
        day=self.r['day']
        def read(goal=1):
            return coach.advise(self.db,goal,self.g,self.r,self.row,self.day)
        data=dict(action='task',day=day,id=1,task='check',done=True)
        for _ in range(2):
            coach.update(self.db,1,day,data)
        self.assertEqual(read()['done'],['check'])
        self.assertEqual(read(2)['done'],[])
        self.r.update(day='2027-03-01')
        self.assertFalse(read()['done'])
        with self.assertRaises(HTTPException):
            coach.update(self.db,1,self.r['day'],data)
        self.r.update(day=day)
        coach.update(self.db,1,day,dict(data,done=False))
        self.assertFalse(read()['done'])
        settings=dict(coach.DEFAULTS,trialCost=1000)
        data.update(action='assumptions',settings=settings)
        coach.update(self.db,1,day,data)
        self.assertEqual(read()['best'],'retain')
        self.assertEqual(read(2)['best'],'convert')
        settings['lift']=-1
        with self.assertRaises(HTTPException):
            coach.update(self.db,1,day,data)
