import sqlite3
import unittest
from datetime import datetime
from fastapi import HTTPException
from app import callharu_portal as portal
from app.dashboard import studio_coach as coach
from app.calls import studio_operations as ops


class CoachTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript(portal.SCHEMA)
        self.t=int(datetime(2026,12,5,tzinfo=ops.KST).timestamp())
        self.base=dict(period='2026-12',total=6,solved=3,rate=50,minutes=5,wage=15000,eligible=1)

    def turn(self,uid=1,topic='',previous='',version='v',offset=0):
        at=self.t+offset
        token=ops.track(portal,self.db,uid,dict(conversation=previous),at,'review' if topic else 'ai')
        coach.track(portal,self.db,uid,token,version,topic,at)
        return token

    def test_terminal_gap(self):
        first=self.turn(topic='수하물')
        next_token=self.turn(topic='수하물',previous=first)
        self.turn(uid=2,topic='수하물')
        r=dict(period='2026-12',current=self.base)
        def count():return coach.baseline(self.db,1,r,'수하물')['eligible']
        self.assertEqual(count(),1)
        self.turn(previous=next_token)
        self.assertEqual(count(),0)

    def test_forecast_and_signature(self):
        a=coach.estimate(self.base,50,True)
        self.assertEqual((a['expected'],a['added']),(58.3,625))
        self.assertEqual(coach.estimate(self.base,100,False)['added'],0)
        self.assertIsNone(coach.estimate(dict(self.base,total=0,eligible=0,solved=0),50,True)['expected'])
        key=lambda text:coach.signature('v','수하물',text,50,self.base)
        self.assertNotEqual(key('수정 전'),key('수정 후'))
        with self.assertRaises(HTTPException):
            coach.commit(portal,self.db,1,{},'수하물','보완',50,self.base,'v')

    def test_followups_scope_and_expiry(self):
        import json
        self.db.execute("INSERT INTO coach_changes(uid,topic,applied,version,forecast) VALUES(1,'수하물',?,'v',?)",
                        (self.t,json.dumps(coach.estimate(self.base,50,True))))
        self.turn(uid=2)
        self.turn(version='old')
        token=self.turn(previous=self.turn())
        ops.confirm(portal,self.db,token,self.t)
        with self.assertRaises(HTTPException):ops.confirm(portal,self.db,token,self.t)
        self.turn(offset=coach.WINDOW)
        x=coach.results(self.db,1,'v',self.t+coach.WINDOW)[0]
        self.assertTrue(x['closed'])
        self.assertEqual((x['total'],x['solved'],x['added'],x['comparable']),(1,1,625,3750))
        self.assertEqual(coach.results(self.db,2,'v',self.t),[])
