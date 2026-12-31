import unittest
import sqlite3
from datetime import datetime
from fastapi import HTTPException
from app import callharu_portal as portal
from app.calls import studio_service as svc


class ServiceTests(unittest.TestCase):
    def test_hours_in_korea(self):
        def opened(c,day,hour):
            return svc.is_open(c,datetime(2026,1,day,hour,tzinfo=svc.KST).timestamp())
        c=dict(svc.DEFAULT,days=[0])
        self.assertTrue(opened(c,5,9))
        self.assertFalse(opened(c,5,18))
        self.assertFalse(opened(c,6,10))
        night=dict(c,start='22:00',end='02:00',days=[6])
        self.assertTrue(opened(night,4,23))
        self.assertTrue(opened(night,5,1))
        self.assertFalse(opened(night,5,2))
        self.assertFalse(opened(night,4,1))
        self.assertTrue(opened(dict(c,allDay=True),5,0))

    def test_validation(self):
        for update in [dict(days=[]),dict(days=[True]),dict(start='24:01'),dict(end='09:00'),
                       dict(triggers=['other']),dict(away='other'),dict(message=' ')]:
            with self.assertRaises(HTTPException):
                svc.validate(portal,dict(svc.DEFAULT,**update))

    def test_request_rules(self):
        self.assertEqual(svc.handoff(svc.DEFAULT,'여행사','직원 연결해 주세요',False),'직접 연결 요청')
        self.assertEqual(svc.handoff(svc.DEFAULT,'여행사','예외로 승인해 주세요',False),'권한 외 요청')
        self.assertEqual(svc.handoff(svc.DEFAULT,'여행사','모르는 질문',True),'답변 확인 필요')
        self.assertFalse(svc.handoff(dict(svc.DEFAULT,triggers=[]),'여행사','직원 연결해 주세요',True))
        self.assertEqual(svc.handoff(dict(svc.DEFAULT,triggers=['complaint']),'여행사','불만이 있습니다',False),'불만 접수')

    def test_rehearsal_gate(self):
        db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(portal.SCHEMA)
        p=dict(sector='여행사',rules=[],voice='F1',speed=1)
        result=dict(voice=True,verdict='개통 가능')
        svc.record(db,1,p,[],[],dict(result,voice=False),1234)
        self.assertIsNone(svc.load(db,1))
        svc.record(db,1,p,[],[],result,1234)
        self.assertTrue(svc.describe(portal,db,1,p)['valid'])
        self.assertFalse(svc.describe(portal,db,2,p)['valid'])
        db.execute('UPDATE studio_services SET running=1 WHERE uid=1')
        changed=dict(p,voice='M1')
        self.assertFalse(svc.describe(portal,db,1,changed)['running'])
        svc.record(db,1,changed,[],[],result,1235)
        self.assertFalse(svc.load(db,1)['running'])
        svc.record(db,1,changed,[],[],dict(result,verdict='보완 필요'),1236)
        self.assertFalse(svc.describe(portal,db,1,changed)['valid'])
