import sqlite3
import unittest
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
from fastapi import HTTPException
from app.dashboard import studio_briefing as b
from app import callharu_portal as app


class Morning(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(app.SCHEMA)
        self.ts=int(datetime(2027,1,10,7,59,tzinfo=b.KST).timestamp())
        self.contact=dict(recipient='test@example.org',phone='01000000000')
        alerts=SimpleNamespace(settings=lambda db:self.contact,delivery=Mock(),
            target=lambda path,p,ch,db,test:('준비 완료',p['phone' if ch=='kakao' else 'recipient'],p))
        self.portal=SimpleNamespace(now=lambda:self.ts,database=self.session,ADMIN=None,lead_alerts=alerts)
        self.sender=alerts.delivery
        self.config=dict(clock='08:00',email=True,kakao=True,template='test')
        with self.db:b.configure(self.db,self.portal,'demo',self.config,self.ts)

    @contextmanager
    def session(self):
        with self.db:yield self.db

    def test_unclear_financial_term(self):
        from unittest.mock import patch
        with patch.object(app.speech,'travel_asr',object()), patch(
                'voice.stt.voice.replay_complete_zipformer',side_effect=['계약금 가격','위약금 가격']):
            with self.assertRaises(HTTPException) as error:
                app.speech.listen(bytes([20,10])*4000,'여행사')
            self.assertEqual(error.exception.status_code,422)

    def test_daily_once(self):
        b.tick(self.portal)
        self.sender.mail.assert_not_called()
        self.ts+=60
        b.tick(self.portal)
        b.tick(self.portal)
        self.sender.mail.assert_called_once()
        self.sender.kakao.assert_called_once()
        self.assertIn('오늘의 우선 업무',self.sender.mail.call_args.kwargs['receipt'][1])
        self.assertEqual(self.sender.kakao.call_args.args[3]['template'],'test')
        self.ts+=86400
        b.tick(self.portal)
        self.assertEqual(self.sender.mail.call_count,2)

    def test_offline_and_address_change(self):
        self.portal.MONTHLY_OFFLINE=True
        self.ts+=60
        b.tick(self.portal)
        self.assertEqual(self.db.execute('SELECT count(*) FROM ceo_mornings').fetchone()[0],1)
        self.sender.mail.assert_not_called()
        self.sender.kakao.assert_not_called()
        self.portal.MONTHLY_OFFLINE=False
        self.contact['recipient']='other@example.org'
        self.sender.kakao.side_effect=OSError('error')
        b.tick(self.portal)
        b.tick(self.portal)
        self.sender.mail.assert_not_called()
        self.sender.kakao.assert_called_once()
        self.assertIn('확인 필요',self.db.execute("SELECT state FROM ceo_dispatch WHERE channel='kakao'").fetchone()[0])

    def test_no_goal_or_mail(self):
        self.ts+=3600
        with self.db:
            b.configure(self.db,self.portal,'demo',dict(clock='08:00'),self.ts)
            result=b.build(self.db,self.ts)
        self.assertEqual(len(result['tasks']),3)
        self.assertEqual(result['phase'],'목표 미설정')
        b.tick(self.portal)
        self.sender.mail.assert_not_called()
        with self.assertRaises(HTTPException):
            b.configure(self.db,self.portal,'demo',dict(clock='18:00'),self.ts)

    def test_previous_day(self):
        import json
        g=dict(target=90000,added=2,budget=0,fixed=0,price=30000,cost=1000,churn=1,
               conversion=10,cpa=9000,deadline='2027-06-30',trials=20)
        base=dict(fixed=0,budget=0,profit=-200,state=dict(paid=[],trial=[1],joined=[1]),
                  monthly=dict(conversion=0,churn=None))
        with self.db:
            self.db.execute("INSERT INTO business_goals VALUES(1,1,'demo',?)",(json.dumps(g),))
            self.db.execute("INSERT INTO goal_tasks VALUES(1,'2027-01-09','convert')")
            self.db.execute("INSERT INTO goal_actions VALUES(1,'2027-01-09','convert',?)",(json.dumps(base),))
            self.db.execute("INSERT INTO businesses(id,login,profile) VALUES(1,'demo','{}')")
            self.db.execute("INSERT INTO billing_account VALUES(1,'2027-01',1,30000,1000,1)")
            result=b.build(self.db,self.ts)
        self.assertEqual(result['done'],['전환율 개선'])
        self.assertIn('전환 100',result['effects'][0])
        self.assertIn('+29,200원',result['effects'][0])
        self.assertEqual(len(set(result['tasks'])),3)
