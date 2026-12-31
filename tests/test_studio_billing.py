import base64
from datetime import datetime
from io import BytesIO
import json
import sqlite3
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
import wave
from fastapi import FastAPI,HTTPException
from app import callharu_portal as portal
from app.reports import studio_billing as b


class Billing(TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        for uid in [1,2]:
            self.db.execute('INSERT INTO businesses(id,profile) VALUES(?,?)',
                (uid,json.dumps(dict(shop=str(uid),sector='여행사'))))
        self.now=int(datetime(2027,1,1,tzinfo=b.perf.KST).timestamp())
        self.admin=Mock()
        app=FastAPI()
        b.install(SimpleNamespace(app=app,now=lambda:self.now,database=lambda *a:self.db,
            admin=self.admin,current=lambda db,r:(1,{})))
        self.save=app.routes[-1].endpoint
        self.view=app.routes[-2].endpoint

    def test_measurement(self):
        buf=BytesIO()
        with wave.open(buf,'wb') as w:
            w.setparams((1,2,8000,0,'NONE',''))
            w.writeframes(bytes(16000))
        pcm=base64.b64encode(bytes(32000))
        b.meter(self.db,1,self.now-1,True,pcm,'',True)
        b.meter(self.db,1,self.now,True,pcm,base64.b64encode(buf.getvalue()),True)
        b.meter(self.db,1,self.now,False,pcm,'',False)
        row=b.report(self.db,1,self.now)
        self.assertEqual((row['ms'],row['usage']),(3000,[1,1,1]))
        self.assertEqual(b.report(self.db,1,self.now,'2026-12')['ms'],1000)
        self.assertEqual(b.report(self.db,2,self.now)['usage'],[0,0,0])
        for k in ('unit','rows','expense','sales'):self.assertNotIn(k,row)

    def test_lowest_price(self):
        for usage,i in [([30,15,100],0),([31,15,100],1),([1200,800,5000],2),([4000,3000,18000],3)]:
            self.assertEqual(b.quote(b.DEFAULT['plans'],usage,0)['best'],i)
        self.assertEqual(b.quote(b.DEFAULT['plans'],[301,201,1201],1)['prices'][1],29187)

    def test_owner_account(self):
        cfg=dict(period='2026-12',uid=1,tier=1,revenue=20000,cost=22000,revision=0,action='account')
        self.save(None,cfg)
        self.assertEqual(self.view(None,'2026-12')['rows'][0]['profit'],-2000)
        self.assertEqual(self.view(None)['rows'][0]['sales'],29000)
        self.assertEqual(self.view(None)['rows'][1]['sales'],0)
        with self.assertRaises(HTTPException):self.save(None,cfg)
        self.admin.side_effect=HTTPException(403)
        with self.assertRaises(HTTPException):self.view(None)
        with self.assertRaises(HTTPException):self.save(None,cfg)

    def test_month_rates(self):
        cfg=dict(b.DEFAULT,action='rates',revision=0,period='2027-01',unit=[1,2,3])
        self.save(None,cfg)
        self.assertEqual(self.view(None)['unit'],[1,2,3])
        self.assertEqual(self.view(None,'2026-12')['unit'],b.DEFAULT['unit'])
        with self.assertRaises(HTTPException):self.save(None,dict(cfg,unit=[-1,0,2]))
