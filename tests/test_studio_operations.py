import sqlite3
import unittest
from datetime import datetime
from fastapi import HTTPException
from app import callharu_portal as portal
from app.calls import studio_operations as ops


class DashboardTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        self.now=int(datetime(2026,1,5,0,0,tzinfo=ops.KST).timestamp())

    def test_confirmed_only_and_tenant_isolation(self):
        db,t=self.db,self.now
        token=ops.track(portal,db,1,dict(pcm='x'),t,'ai')
        new=ops.track(portal,db,1,dict(conversation=token),t+1,'ai')
        a=ops.report(db,1,t+1)
        self.assertEqual((a['total'],a['turns'],a['rate'],a['voice']),(1,2,0,1))
        with self.assertRaises(HTTPException):ops.confirm(portal,db,token,t+1)
        ops.confirm(portal,db,new,t+1)
        with self.assertRaises(HTTPException):ops.confirm(portal,db,new,t+1)
        ops.track(portal,db,1,dict(conversation=new),t+2,'away')
        ops.track(portal,db,2,dict(conversation=new),t+2,'transfer')
        a=ops.report(db,1,t+3)
        self.assertEqual((a['total'],a['rate'],a['saved'],a['hours'][0]),(2,50,1250,2))
        self.assertEqual(ops.report(db,2,t+3)['saved'],0)
        db.execute('INSERT INTO studio_labor VALUES(1,18000,10)')
        self.assertEqual(ops.report(db,1,t+3)['saved'],3000)

    def test_day_boundary_and_inactivity(self):
        db,t=self.db,self.now
        self.assertIsNone(ops.report(db,1,t)['rate'])
        token=ops.track(portal,db,1,{},t-1,'ai')
        with self.assertRaises(HTTPException):ops.confirm(portal,db,token,t)
        token=ops.track(portal,db,1,dict(conversation=token),t,'review')
        token=ops.track(portal,db,1,dict(conversation=token),t+1800,'transfer')
        with self.assertRaises(HTTPException):ops.confirm(portal,db,token,t+1801)
        self.assertEqual(ops.report(db,1,t+1801)['total'],2)

    def test_queue_separate_from_today(self):
        db,t=self.db,self.now
        db.executemany('INSERT INTO studio_requests(uid,created,reply) VALUES(?,?,?)',
                       [(1,t-1,''),(1,t-2592000,''),(1,t,''),(1,t,'답변'),(2,t,'')])
        a=ops.report(db,1,t)
        self.assertEqual((a['transfers'],a['pending'],a['replied']),(2,2,1))
        self.assertEqual([r['created'] for r in a['queue']],[t-1,t])
