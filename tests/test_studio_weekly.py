import sqlite3
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import HTTPException
from app.dashboard import studio_growth as growth
from app.stores import studio_knowledge as knowledge
from app.stores import studio_questions as sq
from app.reports import studio_weekly as weekly
from app import callharu_portal as portal


class WeeklyTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript(weekly.SCHEMA+growth.SCHEMA+knowledge.SCHEMA)
        self.addCleanup(self.db.close)
        self.now=int(datetime(2026,12,20,10,tzinfo=growth.KST).timestamp())
        self.item=dict(ref='1-0',question='조식은 얼마인가요?',topic='조식',name='요금표',aspect='요금')
        self.profile=dict(sector='여행사',rules=[])
        self.portal=SimpleNamespace(now=lambda:self.now,field=portal.field)
        self.fake=patch.object(sq,'load',return_value=[self.item])
        self.fake.start()
        self.addCleanup(self.fake.stop)

    def report(self,period=''):
        return weekly.review(self.db,1,self.profile,self.now,period)

    def test_report_window(self):
        failure=dict(correct=False,reason='답변 보류',changes=[],before=dict(correct=False,reason='답변 보류'))
        growth.record(self.db,1,'1-0',[failure,failure],self.now-9*86400)
        self.assertFalse(self.report()['actions'][0]['errors'])
        self.assertTrue(self.report('2026-12-12')['actions'][0]['errors'])
        with self.assertRaises(HTTPException):self.report('2026-12-21')
        with self.assertRaises(HTTPException):self.report('wrong')

    def test_revision_and_tenant(self):
        args=dict(revision=self.report()['revision'],answer='조식은 만 원입니다.',method='음성')
        doc=weekly.prepare(self.portal,self.db,1,self.profile,self.item,args)
        t=dict(correct=True,compliant=True,before=dict(correct=False,compliant=None))
        weekly.commit(self.db,1,'1-0',doc,[t],self.now)
        self.assertFalse(self.report()['actions'])
        self.assertEqual(self.report()['recent'][0]['before']['checked'],0)
        self.assertFalse(weekly.review(self.db,2,self.profile,self.now)['recent'])
        with self.assertRaises(HTTPException):weekly.prepare(self.portal,self.db,1,self.profile,self.item,args)

    def test_homophone_scope(self):
        from app.stores import studio_learning as learn
        item=dict(self.item,aspect='신청 방법',question='조식은 미리 예약해야 하나요?')
        heard='조식 이야기 필수인가요?'
        original='조식 예약이 필수인가요?'
        rule=learn.propose(item,dict(review=False,source='문서'),original,heard,[item],[])
        self.assertEqual(learn.correct(heard,[rule]),original)
        self.assertEqual(learn.correct('주말 '+heard,[rule]),'주말 '+heard)

    def test_question_scope(self):
        doc=weekly.prepare(self.portal,self.db,1,self.profile,self.item,
                           dict(revision=self.report()['revision'],answer='만 원입니다.',method='텍스트'))
        other=dict(self.item,ref='1-1',question='주말 조식은 얼마인가요?')
        self.assertTrue(sq.resolve(other,[doc],self.profile)['review'])
        self.assertFalse(sq.resolve(self.item,[doc],self.profile)['review'])
