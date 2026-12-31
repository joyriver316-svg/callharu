import sqlite3
import unittest
from contextlib import nullcontext
from datetime import datetime
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi import FastAPI, HTTPException
from app import callharu_portal as portal
from app.reports import studio_monthly as monthly
from app.dashboard import studio_automation as auto
from app.calls import studio_operations as ops
from app.reports import studio_performance as perf


class Monthly(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        db.row_factory=sqlite3.Row
        self.addCleanup(db.close)
        db.executescript(portal.SCHEMA+portal.lead_alerts.SCHEMA)
        self.now=int(datetime(2027,1,1,9,tzinfo=perf.KST).timestamp())
        self.delivery=Mock()
        self.service=SimpleNamespace(app=FastAPI(),database=lambda *args:nullcontext(db),
            current=lambda db,r:(1,dict(rules=[],sector='여행사')),field=portal.field,digest=portal.digest,
            now=lambda:self.now,lead_alerts=SimpleNamespace(delivery=self.delivery,public_info=portal.lead_alerts.public_info))
        auto.install(self.service)
        monthly.install(self.service)
        self.routes={r.path:r.endpoint for r in self.service.app.routes}
        t=self.now-32401
        ops.track(portal,db,1,{},t-31*perf.DAY,'review')
        token=ops.track(portal,db,1,{},t,'ai')
        ops.confirm(portal,db,token,t)
        ops.track(portal,db,1,{},t,'transfer')
        ops.track(portal,db,1,{},t+1,'ai')
        perf.record(db,1,t,'여행사','수하물 010-0000-0000','불만 접수','transfer')
        perf.record(db,2,t,'여행사','환불','불만 접수','transfer')
        perf.archive(db,self.now)

    def test_rollover(self):
        r=monthly.report(self.db,1,self.now)
        self.assertEqual(r['period'],'2026-12')
        self.assertEqual(r['current']['total'],2)
        self.assertEqual(r['current']['saved'],1250)
        self.assertEqual(r['previous']['total'],1)
        self.assertEqual(r['change'],50)
        self.assertEqual(r['complaints'],[dict(topic='수하물',count=1)])
        self.assertIsNone(monthly.report(self.db,2,self.now)['change'])
        with self.assertRaises(HTTPException):monthly.report(self.db,1,self.now,'2027-02')

    def test_delivery_once_per_channel(self):
        self.db.execute("INSERT INTO owner_monthly VALUES(1,'test@example.org','01000000000',0)")
        with patch.object(auto,'sender',return_value={}):
            self.now-=1
            monthly.tick(self.service,Event())
            self.delivery.mail.assert_not_called()
            self.now+=1
            for _ in range(2):monthly.tick(self.service,Event())
        self.delivery.mail.assert_called_once()
        self.delivery.kakao.assert_called_once()
        body=self.delivery.mail.call_args.kwargs['receipt'][1]
        self.assertEqual(body,self.delivery.kakao.call_args.args[2])
        self.assertIn('1,250원',body)
        self.assertIn('수하물',body)
        self.assertNotIn('010-',body)

    def test_settings(self):
        save=self.routes['/api/automation']
        cfg=dict(monthly=True,email='owner@example.org',kakao='')
        with self.assertRaises(HTTPException):save(None,cfg)
        with patch.object(auto,'sender',return_value={}),patch.object(auto.secrets,'randbelow',return_value=123456):
            self.routes['/api/automation/code'](None,dict(cfg,channel='email'))
        save(None,dict(cfg,emailCode='123456'))
        self.assertEqual(monthly.settings(self.db,1)['email'],cfg['email'])
        self.assertFalse(auto.settings(self.db,1)['email'])
        save(None,dict(cfg,email=''))
        self.assertFalse(monthly.settings(self.db,1)['email'])

    def test_requires_review(self):
        policy=self.routes['/api/monthly/policy']
        data=dict(topic='수하물',period='2026-12',action='apply',text='교통편마다 다릅니다.')
        with patch.object(monthly.service,'state',return_value=([],[],'v2')):
            for rev,ok in [('v1',True),('v2',False)]:
                with self.assertRaises(HTTPException) as e:policy(None,dict(data,revision=rev,approved=ok))
                self.assertEqual(e.exception.status_code,409 if ok else 422)
