import sqlite3
import unittest
from types import SimpleNamespace
from fastapi import HTTPException,FastAPI
from portal import studio_history as hist
from portal import studio_knowledge as knowledge
from portal import studio_learning as learn
from portal import answerly_portal as portal


class HistoryTest(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(knowledge.SCHEMA+learn.SCHEMA)
        self.p=dict(sector='여행사',rules=[])
        self.rev=learn.version(self.p,[])
        self.rule=dict(ref='1-0',topic='조식',aspect='요금',heard='조식 이용요가 어떻게 되나요?',
                       patch='조식 이용료가 어떻게 되나요?',phrase='이용료',word='이용 요금')
        learn.save(db,1,self.rev,[self.rule])
        db.executescript(hist.SCHEMA)
        hist.migrate(db)
        hist.migrate(db)
        db.commit()
        fake=SimpleNamespace(app=FastAPI(),field=portal.field,now=lambda:12345678,
            current=lambda db,uid:(uid,self.p),database=lambda *args:db,studio_knowledge=knowledge)
        hist.install(fake)
        self.get,self.put=[r.endpoint for r in fake.app.routes if r.path=='/api/history']

    def update(self,**kwargs):
        snapshot=self.get(1)
        self.put(1,dict(id=snapshot['items'][0]['id'],revision=snapshot['revision'],**kwargs))
        return self.get(1)['items'][0]

    def test_edit_and_restore(self):
        old=self.get(1)
        first=old['items'][0]
        self.assertIsNone(first['versions'][0]['created'])
        self.assertEqual(first['head'],1)
        new=self.update(patch='조식 가격은 얼마인가요?',phrase='',word='')
        self.assertEqual(new['head'],2)
        def correct():
            return learn.correct(self.rule['heard'],learn.read(self.db,1,self.rev))
        self.assertEqual(correct(),'조식 가격은 얼마인가요?')
        self.update(disabled=True)
        self.assertEqual(correct(),self.rule['heard'])
        self.assertEqual(self.update(restore=1)['head'],4)
        self.assertEqual(correct(),self.rule['patch'])
        with self.assertRaises(HTTPException) as err:
            self.put(1,dict(id=first['id'],revision=old['revision'],disabled=True))
        self.assertEqual(err.exception.status_code,409)
        self.assertEqual(self.get(2)['items'],[])
        with self.assertRaises(HTTPException) as err:
            self.put(2,dict(id=first['id'],revision=self.get(2)['revision'],disabled=True))
        self.assertEqual(err.exception.status_code,404)

    def test_new_learning(self):
        learn.save(self.db,2,self.rev,[self.rule])
        learn.save(self.db,2,'copy',[self.rule])
        self.db.commit()
        row=self.get(2)['items'][0]
        self.assertEqual(row['head'],1)
        self.assertEqual(row['versions'][0]['action'],'자동 학습')
        self.assertTrue(row['versions'][0]['created'])
        for wrong in [dict(restore=0),dict(patch='조식은 500원인가요?'),dict(phrase='이용료',word='위치')]:
            with self.assertRaises(HTTPException) as err:self.update(**wrong)
            self.assertEqual(err.exception.status_code,422)
