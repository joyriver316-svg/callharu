import json
import sqlite3
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
from fastapi import FastAPI,HTTPException
from app import callharu_portal as portal
from app.reports import studio_conversion as cv
from app.calls import studio_service as service


class Conversion(TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(portal.SCHEMA)
        self.now=1800000000
        self.p=dict(shop='테스트 여행',sector='여행사',rules=[['취소','비공개 문구']])
        db.execute('INSERT INTO businesses(id,profile) VALUES(1,?)',(json.dumps(self.p),))
        self.admin=Mock(return_value='admin')
        app=FastAPI()
        cv.install(SimpleNamespace(app=app,database=lambda *args:db,now=lambda:self.now,admin=self.admin))
        self.save=app.routes[-1].endpoint
        self.view=app.routes[-2].endpoint

    def row(self):
        return cv.report(portal,self.db,self.now)['rows'][0]

    def test_legacy(self):
        row=self.row()
        self.assertFalse(row['joined'])
        self.assertFalse(row['stalled'])
        self.assertNotIn('비공개 문구',str(row))
        self.assertEqual(row['stages'],[True,True,False,False,False])

    def test_milestones_and_stall(self):
        for k in ['join','policy','test','test']:
            cv.mark(self.db,1,k,self.now-7*cv.DAY)
        row=self.row()
        self.assertTrue(row['stalled'])
        self.assertEqual(row['stages'],[True,True,True,False,False])
        cv.mark(self.db,1,'test',self.now)
        self.assertFalse(self.row()['stalled'])

    def test_ranking_and_conversion(self):
        db=self.db
        service.record(db,1,self.p,[],[],dict(voice=True,verdict='개통 가능'),self.now)
        db.execute("UPDATE studio_services SET running=1,access='fixture'")
        cv.mark(db,1,'open',self.now)
        cv.billing.meter(db,1,self.now,True,None,None,True)
        self.assertTrue(self.row()['recommend'])
        self.save(None,dict(uid=1,reason='도입 일정 보류',changed=0))
        self.assertFalse(self.row()['recommend'])
        with self.assertRaises(HTTPException):self.save(None,dict(uid=1,reason='',changed=0))
        self.save(None,dict(uid=1,reason='',changed=self.now))
        cv.mark(db,1,'paid',self.now)
        self.assertFalse(self.row()['recommend'])
        self.assertTrue(all(self.row()['stages']))

    def test_admin_only(self):
        self.admin.side_effect=HTTPException(403)
        with self.assertRaises(HTTPException):self.view(None)
        with self.assertRaises(HTTPException):self.save(None,{})
