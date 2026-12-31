import sqlite3
import unittest
from datetime import datetime
from fastapi import HTTPException
from app import callharu_portal as portal
from app.calls import studio_operations as ops
from app.reports import studio_performance as perf


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(portal.SCHEMA)
        self.now=int(datetime(2026,1,1,tzinfo=ops.KST).timestamp())

    def test_kst_and_monday(self):
        db,t=self.db,self.now
        for when in (t-1,t,t+4*perf.DAY):
            ops.track(portal,db,1,{},when,'ai')
        for period,size in [('day',14),('month',12)]:
            rows=perf.report(db,1,t,period)['trend']
            self.assertEqual(len(rows),size)
            self.assertEqual([x['unknown'] for x in rows[-2:]],[1,1])
        rows=perf.report(db,1,t+4*perf.DAY,'week')['trend']
        self.assertEqual([x['total'] for x in rows[-2:]],[2,1])
        with self.assertRaises(HTTPException):perf.report(db,1,t,'year')

    def test_month_archive_and_savings(self):
        db,t=self.db,self.now
        token=ops.track(portal,db,1,{},t,'ai')
        ops.confirm(portal,db,token,t)
        ops.track(portal,db,2,{},t,'review')
        db.execute('INSERT INTO studio_labor VALUES(1,18000,10)')
        now=t+30*perf.DAY
        before=perf.report(db,1,now,'month')
        self.assertEqual(before['month']['saved'],3000)
        for _ in range(2):
            perf.archive(db,now)
            self.assertEqual(before,perf.report(db,1,now,'month'))
            self.assertEqual(perf.report(db,1,now,'day')['month']['total'],1)
            self.assertEqual(perf.report(db,2,now,'month')['month']['saved'],0)
        self.assertEqual(db.execute('SELECT count(*) FROM studio_calls').fetchone()[0],0)
        perf.archive(db,t+401*perf.DAY)
        self.assertEqual(db.execute('SELECT count(*) FROM studio_daily').fetchone()[0],0)

    def test_questions_are_separate_from_session_count(self):
        db,t=self.db,self.now
        for text in ['캐리어 무게','수하물 규정 01012345678']:
            perf.record(db,1,t,'여행사',text,'답변 확인 필요','review')
        perf.record(db,2,t,'여행사','폭설','불만 접수','transfer')
        report=perf.report(db,1,t,'day')
        self.assertEqual(report['causes'],[('정책 근거 부족',2)])
        self.assertEqual(report['faq'][0]['topic'],'수하물')
        self.assertEqual(report['faq'][0]['count'],2)
        self.assertEqual(report['actions'][0]['tab'],'상담 규정')
        self.assertNotIn('01012345678',str(list(map(tuple,db.execute('SELECT * FROM studio_daily')))))
        self.assertEqual(report['month']['total'],0)
