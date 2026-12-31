import sqlite3
import unittest
from types import SimpleNamespace
from fastapi import HTTPException,FastAPI
from app.calls import studio_history as hist
from app.stores import studio_knowledge as knowledge
from app.stores import studio_learning as learn
from app import callharu_portal as portal


class HistoryTest(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory=sqlite3.Row
        db.executescript(knowledge.SCHEMA+learn.SCHEMA+'CREATE TABLE trials(id INTEGER,uid INTEGER,created INTEGER,question TEXT);')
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
            current=lambda db,uid:(uid,self.p),database=lambda *args:db,studio_knowledge=knowledge,consult=portal.consult)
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

    def seed_fee(self):
        import json
        self.p['rules']=[['조식 요금','조식은 12,000원입니다.']]
        q='조식은 얼마인가요?'
        question=dict(question=q,topic='조식',aspect='요금')
        fact=dict(subject='조식',predicate='시간',object='오전 8시',aliases=[],place='첫 줄',
                  text='조식은 오전 8시부터입니다.',expectedQuestions=[question])
        self.db.execute("INSERT INTO studio_sources VALUES(1,1,'시간표','문서',1,?)",(json.dumps([fact]),))
        fee=dict(subject='조식',predicate='요금',expected='1-0',question=q,aliases=[],place='음성',
                 object='조식은 12,000원입니다.',text='조식은 12,000원입니다.')
        self.db.execute("INSERT INTO studio_sources VALUES(2,1,'보완','보완',2,?)",(json.dumps([fee]),))
        self.db.executemany("INSERT INTO trials VALUES(?,?,?,?)",[
            (1,1,12345670,'조식은 몇 시부터 이용하나요?'),(2,1,12345671,'조식은 얼마인가요?'),
            (3,2,12345670,'다른 고객의 문의'),(4,1,1,'기한이 지난 질문')])
        self.db.commit()

    def propose(self,**data):
        view=self.get(1)
        owner=next(g for g in view['items'] if g['kind']=='owner')
        return self.put(1,dict(id=owner['id'],revision=view['revision'],**data))

    def test_recheck_policy_and_restore(self):
        self.seed_fee()
        start=self.get(1)
        bad=dict(text='조식은 19,000원입니다.')
        warning=self.propose(**bad)
        self.assertFalse(warning['ok'])
        r=warning['safety']
        self.assertEqual((r['total'],r['before'],r['after'],r['drops'],r['violations']),(2,2,1,1,1))
        self.assertIn('12,000',r['issues'][0]['policy'])
        self.assertEqual(self.get(1),start)
        confirm=warning['confirmation']
        self.assertFalse(self.propose(text='조식은 29,000원입니다.',confirmation=confirm)['ok'])
        self.assertTrue(self.propose(**bad,confirmation=confirm)['ok'])
        self.assertNotIn('issues',self.get(1)['safety'])
        self.assertIsNone(self.get(2)['safety'])
        self.assertEqual(self.propose(restore=1)['safety']['after'],2)
        self.assertFalse(self.propose(restore=2)['ok'])
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM trials').fetchone()[0],4)

    def test_disable_learned_phrase(self):
        self.seed_fee()
        docs=knowledge.sources(self.db,1)
        learn.save(self.db,1,learn.version(self.p,docs),[self.rule])
        self.db.commit()
        view=self.get(1)
        ai=next(g for g in view['items'] if g['kind']=='ai')
        r=self.put(1,dict(id=ai['id'],revision=view['revision'],disabled=True))
        self.assertFalse(r['ok'])
        self.assertGreater(r['safety']['drops'],0)
        self.assertEqual(view,self.get(1))
