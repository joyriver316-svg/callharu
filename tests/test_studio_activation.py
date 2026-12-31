import json
import sqlite3
import unittest
from datetime import datetime
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock,patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from app import callharu_portal as base
from app.dashboard import studio_activation as act, studio_automation as auto


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.db=db=sqlite3.connect(':memory:',check_same_thread=False)
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(base.SCHEMA+base.lead_alerts.SCHEMA)
        self.profile=dict(sector='여행사',rules=[],shop='여행 테스트')
        db.execute('INSERT INTO businesses(id,profile) VALUES(1,?)',(json.dumps(self.profile),))
        self.ts=int(datetime(2026,5,5,10,tzinfo=act.service.KST).timestamp())
        self.delivery=Mock()
        self.p=SimpleNamespace(app=FastAPI(),database=lambda *args:db,now=lambda:self.ts,
            current=lambda db,r:(1,self.profile),field=base.field,digest=base.digest,
            EXAMPLES=base.EXAMPLES,studio_conversion=base.studio_conversion,
            lead_alerts=SimpleNamespace(delivery=self.delivery,public_info=base.lead_alerts.public_info))
        auto.install(self.p)
        act.install(self.p)
        self.client=TestClient(self.p.app)
        self.addCleanup(self.client.close)
        self.data=dict(activation=True,days=7,email='owner@example.org',kakao='01000000000',consent=True)
        sender=patch.object(auto,'sender',return_value={})
        sender.start()
        self.addCleanup(sender.stop)

    def save(self,**values):
        return self.client.post('/api/automation',json={**self.data,**values}).status_code

    def register(self):
        with patch.object(auto.secrets,'randbelow',return_value=123456):
            for ch in auto.CHANNELS:
                self.assertEqual(self.client.post('/api/automation/code',json={**self.data,'channel':ch}).status_code,200)
        self.assertEqual(self.save(emailCode='123456',kakaoCode='123456'),200)
        self.delivery.reset_mock()

    def tick(self):
        act.tick(self.p,Event())

    def test_consent_and_verification(self):
        self.assertEqual(self.save(consent=False),422)
        self.assertEqual(self.save(days=2),422)
        self.assertEqual(self.save(emailCode='012345'),422)
        self.assertEqual(act.settings(self.db,1)['changed'],0)
        self.register()
        self.assertEqual(self.save(email='other@example.org'),422)
        self.assertFalse(auto.settings(self.db,1)['email'])
        self.assertEqual(self.save(email='',kakao='',consent=False),200)
        self.assertFalse(act.settings(self.db,1)['changed'])

    def test_timing_and_revisit(self):
        self.register()
        self.ts+=7*act.DAY-1
        self.tick()
        self.assertFalse(self.delivery.mock_calls)
        self.ts+=1
        self.tick()
        self.tick()
        self.ts+=8*act.DAY
        self.tick()
        self.delivery.mail.assert_called_once()
        self.delivery.kakao.assert_called_once()
        self.assertIn('여행사',self.delivery.kakao.call_args.args[2])
        result=self.client.post('/api/activation').json()
        self.assertEqual(len(result['runs']),2)
        self.assertEqual(result['guide']['action'],'policy')
        self.ts+=6*act.DAY
        self.tick()
        self.delivery.mail.assert_called_once()
        self.ts+=act.DAY
        self.tick()
        self.assertEqual(self.delivery.mail.call_count,2)

    def test_suppression(self):
        self.register()
        self.ts+=8*act.DAY
        self.p.MONTHLY_OFFLINE=True
        self.tick()
        self.p.MONTHLY_OFFLINE=False
        self.db.execute("INSERT INTO trial_feedback VALUES(1,'도입 의사 없음',1,'admin')")
        self.tick()
        self.db.execute('DELETE FROM trial_feedback')
        base.studio_conversion.mark(self.db,1,'paid',self.ts)
        self.tick()
        self.assertFalse(self.delivery.mock_calls)

    def test_channel_failure(self):
        self.register()
        self.ts+=14*act.DAY
        self.delivery.mail.side_effect=RuntimeError('private')
        self.tick()
        self.tick()
        self.delivery.kakao.assert_called_once()
        runs=self.client.post('/api/activation').json()['runs']
        self.assertEqual({r['state'] for r in runs},{'확인 필요','발송 접수'})
        self.assertNotIn('private',str(runs))
