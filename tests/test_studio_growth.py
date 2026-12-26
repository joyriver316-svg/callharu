import sqlite3
import unittest
from datetime import datetime,timezone
from portal.studio_growth import SCHEMA,record,summarize


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.row_factory=sqlite3.Row
        self.db.executescript(SCHEMA)
        self.addCleanup(self.db.close)
        self.now=datetime(2026,12,20,15,0,tzinfo=timezone.utc).timestamp()
        self.items=[dict(ref='1-0',question='조식 요금은 얼마인가요?')]
        self.failed=dict(before=dict(reason='정책 불일치',correct=False),
                         reason='정책 불일치',correct=False,changes=[])
        self.fixed=dict(self.failed,correct=True,reason='일치',changes=['동의어','정책 연결'])

    def summary(self,days=7):
        return summarize(self.db,1,self.now,days,self.items)

    def test_midnight_and_period(self):
        record(self.db,1,'1-0',[self.fixed],self.now)
        record(self.db,1,'1-0',[self.failed],self.now-1)
        record(self.db,1,'1-0',[self.failed],self.now-7*86400)
        data=self.summary()
        self.assertEqual(data['daily'][0],dict(day='2026-12-21',initial=0,correct=1,learned=1,trials=1))
        self.assertEqual(data['daily'][1]['trials'],1)
        self.assertEqual(data['daily'][2]['trials'],0)
        self.assertEqual(data['errors'][0]['remaining'],1)
        self.assertEqual(self.summary(30)['errors'][0]['count'],3)

    def test_grouping_and_isolation(self):
        record(self.db,2,'1-0',[self.failed]*3,self.now)
        record(self.db,1,'1-0',[self.failed],self.now)
        record(self.db,1,'2-1',[self.failed],self.now)
        self.assertFalse(self.summary()['errors'])
        record(self.db,1,'2-1',[self.failed],self.now)
        self.assertFalse(self.summary()['errors'][0]['active'])
        self.assertEqual(self.summary()['daily'][0]['trials'],3)

    def test_learning_once_per_turn(self):
        record(self.db,1,'1-0',[self.fixed,self.fixed],self.now)
        d=self.summary()['daily'][0]
        self.assertEqual((d['learned'],d['trials'],d['correct']),(2,2,2))

    def test_mariadb_growth_column_is_not_a_table(self):
        from shared import sqlstore
        from portal import callharu_portal as portal
        from unittest.mock import Mock
        schema=portal.SCHEMA+portal.lead_alerts.SCHEMA
        tables=sqlstore.tables(schema)
        def prefix(sql):
            return sqlstore.rename(sql,'portal_',tables)
        ddl=next(sql for sql in sqlstore.schema(prefix(schema),'portal_')
                 if sql.startswith('CREATE TABLE IF NOT EXISTS portal_studio_growth('))
        self.assertIn('`trials` BIGINT',ddl)
        self.assertNotIn('portal_trials',ddl)
        db=Mock()
        record(db,1,'1-0',[],0)
        query=sqlstore.translate(prefix(db.executemany.call_args.args[0]))
        self.assertIn('ON DUPLICATE KEY UPDATE',query)
        self.assertNotIn('portal_trials',query)
        self.assertIn('VALUES(trials)',query)
