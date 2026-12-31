import sqlite3
from datetime import datetime
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import TestCase
from fastapi import FastAPI,HTTPException
from app import callharu_portal as portal
from app.reports import studio_monthly as monthly, studio_profit as profit
from app.calls import studio_operations as ops


class ProfitTest(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        self.t=int(datetime(2027,1,1,9,tzinfo=ops.KST).timestamp())
        service=SimpleNamespace(app=FastAPI(),database=lambda *a:nullcontext(self.db),
                                current=lambda db,req:(1,{}),now=lambda:self.t)
        profit.install(service)
        self.save=next(r.endpoint for r in service.app.routes if r.path=='/api/monthly/costs')
        self.data=dict(period='2026-12',revision=0,model=100,voice=200,line=300,subscription=400)
        token=ops.track(portal,self.db,1,{},self.t-40000,'ai')
        ops.confirm(portal,self.db,token,self.t-40000)

    def read(self,uid=1,period='2026-12'):
        return monthly.report(self.db,uid,self.t,period)['profit']

    def test_snapshot_and_isolation(self):
        self.assertIsNone(self.read())
        self.save(None,self.data)
        self.assertIsNone(self.read(2))
        self.assertIsNone(self.read(period='2027-01'))
        self.db.execute('INSERT INTO studio_labor VALUES(1,22000,9)')
        result=self.read()
        self.assertEqual((result['labor'],result['net'],result['roi']),(1250,250,25))
        self.assertFalse(result['actual'])
        self.assertIn('순절감 250원',monthly.message(monthly.report(self.db,1,self.t),dict(live=False)))

    def test_actual_loss_zero_and_edit(self):
        self.save(None,dict(self.data,labor=0))
        self.assertEqual(self.read()['roi'],-100)
        self.assertEqual(self.read()['net'],-1000)
        self.assertTrue(self.read()['actual'])
        with self.assertRaises(HTTPException) as e:self.save(None,self.data)
        self.assertEqual(e.exception.status_code,409)
        self.save(None,dict(self.data,model=0,voice=0,line=0,subscription=0,revision=1,labor=2000))
        self.assertIsNone(self.read()['roi'])
        self.assertEqual(self.read()['net'],2000)
        self.save(None,dict(self.data,revision=2))
        self.assertFalse(self.read()['actual'])

    def test_validation(self):
        for k,v in [('labor',True),('period','2027-02'),('line',-1),('model',None),
                    ('voice',0.5),('subscription',10**12),('period','2026-01')]:
            with self.assertRaises(HTTPException):self.save(None,dict(self.data,**{k:v}))
        self.assertIsNone(self.read())
