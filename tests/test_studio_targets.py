from shared.db import sqlstore
import unittest
from datetime import datetime
from unittest.mock import patch
from fastapi import HTTPException
from app.dashboard import studio_targets as t


class Targets(unittest.TestCase):
    def setUp(self):
        self.db = sqlstore.temporary()
        self.addCleanup(self.db.close)
        self.db.executescript(t.SCHEMA)
        self.now = int(datetime(2027,12,31,23,59,tzinfo=t.KST).timestamp())
        self.v = dict(target=800,price=110,cost=10,fixed=0,freeCost=0,organic=0,
                      cpa=20,days=22,months=1,paid=0,churn=0,conversion=10)
        self.r = dict(month='2027-12',paid=0,joined=17,converted=2,profit=100,
                      estimates=1,sales=110,cost=10)
        self.data = dict(action='save',params=self.v,month='2027-12',added=10)
        mock = patch.object(t,'report',return_value=dict(rows=[self.r]))
        self.report = mock.start()
        self.addCleanup(mock.stop)

    def test_daily(self):
        self.assertFalse(t.record(self.db,self.now)['history'])
        first = t.record(self.db,self.now,self.data,'admin')
        self.assertEqual(first['goals'][0]['deadline'],'2028-01-31')
        r = first['history'][0]
        self.assertEqual((r['remaining'],r['extra'],r['percent'],r['eta']),(83,160,-12.5,'추세 부족'))
        t.record(self.db,self.now+1,scheduled=True)
        self.assertEqual(self.report.call_count,1)
        spend = dict(action='spend',month='2027-12',amount=90,id=1)
        history = t.record(self.db,self.now,spend)['history']
        self.assertEqual(len(history),1)
        self.assertEqual(history[0]['extra'],50)
        self.r.update(month='2028-01',joined=100)
        t.record(self.db,self.now+60,scheduled=True)
        history = t.record(self.db,self.now+60)['history']
        self.assertEqual([d['day'] for d in history],['2028-01-01','2027-12-31'])
        self.assertIsNone(history[0]['spent'])
        self.assertEqual(history[0]['remaining'],0)
        with self.assertRaises(HTTPException):
            t.record(self.db,self.now+60,spend)

    def test_versions_and_validation(self):
        for n in (9,11,True,-1):
            with self.assertRaises(HTTPException):
                t.plan(self.v,n,self.r)
        with self.assertRaises(HTTPException):
            t.plan(dict(self.v,conversion=0),10,self.r)
        for target in (800,790):
            self.v['target']=target
            state=t.record(self.db,self.now,self.data,'admin')
        self.assertEqual([g['target'] for g in state['goals']],[790,800])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM goal_progress').fetchone()[0],2)

    def test_eta(self):
        g=t.plan(self.v,10,self.r)
        date=datetime.fromtimestamp(self.now,t.KST).date()
        rows=[dict(paid=5,prior=0,total=5),self.r]
        self.assertEqual(t.measure(g,rows,date,None)['eta'],'2028-02-29')
        self.r.update(profit=1000)
        self.assertEqual(t.measure(g,rows,date,None)['eta'],'2027-12-31')
