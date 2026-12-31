import sqlite3
import unittest
from datetime import datetime
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch,Mock
from fastapi import FastAPI,HTTPException
from app import callharu_portal as portal
from app.dashboard import studio_automation as a
from app.dashboard import studio_growth as g


class Automation(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript(a.SCHEMA+g.SCHEMA)
        self.now=datetime(2026,12,21,9,0,tzinfo=g.KST)
        self.cfg=dict(a.DEFAULT,daily=True,email='owner@example.org',kakao='01000000000')

    def test_due_and_catchup(self):
        self.assertEqual(len(list(a.due(self.cfg,self.now.replace(hour=8)))),1)
        self.assertEqual(len(list(a.due(self.cfg,self.now))),3)
        self.assertEqual(len(list(a.due(self.cfg,self.now.replace(day=22)))),3)
        self.cfg.update(changed=int(self.now.timestamp())+1)
        self.assertEqual(len(list(a.due(self.cfg,self.now.replace(day=22)))),1)

    def test_no_duplicate(self):
        for uid in (1,2):
            for ch in ('voice','email','kakao'):
                self.assertTrue(a.claim(self.db,uid,ch,'2026-12-21',1000))
                self.assertFalse(a.claim(self.db,uid,ch,'2026-12-21',1010))

    def test_report(self):
        snapshot=dict(daily=[dict(day='2026-12-20',trials=2,initial=1,correct=2,learned=1)],
                      errors=[],pending=0,total=4,gaps=[dict(question='조식 가격은 얼마인가요?')])
        with patch.object(a,'owner',return_value={}),patch.object(g,'snapshot',return_value=snapshot):
            body=a.build(self.db,1,0)
            for s in ('50%','100%','자동 학습 1건','조식 가격은 얼마인가요?'):self.assertIn(s,body)

    def test_verification(self):
        service=SimpleNamespace(app=FastAPI(),database=lambda *args:nullcontext(self.db),
                    current=lambda db,r:(1,{}),field=portal.field,digest=portal.digest,
                    now=lambda:1000,lead_alerts=SimpleNamespace(delivery=Mock()))
        a.install(service)
        routes={r.path:r.endpoint for r in service.app.routes}
        save=routes['/api/automation']
        issue=routes['/api/automation/code']
        with patch.object(a,'sender',return_value={}),patch.object(a.secrets,'randbelow',return_value=123456):
            for ch in a.CHANNELS:
                issue(None,dict(self.cfg,channel=ch))
                with self.assertRaises(HTTPException):issue(None,dict(self.cfg,channel=ch))
                self.cfg[ch+'Code']='123456'
        with self.assertRaises(HTTPException):save(None,dict(self.cfg,email='changed@example.org'))
        self.assertTrue(save(None,self.cfg)['ok'])
        self.assertEqual(a.settings(self.db,1)['email'],self.cfg['email'])
        self.assertFalse(a.settings(self.db,2)['email'])
        save(None,dict(self.cfg,email='',kakao=''))
        with self.assertRaises(HTTPException):save(None,self.cfg)
