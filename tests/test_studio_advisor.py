from datetime import datetime
import json
import sqlite3
import unittest

from fastapi import HTTPException
from app import callharu_portal as app
from app.dashboard import studio_advisor as a
from app.dashboard.studio_executive import KST, report


class Advisor(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript(app.SCHEMA)
        self.now=int(datetime(2027,1,15,12,tzinfo=KST).timestamp())
        for uid in range(1,4):
            self.db.execute("INSERT INTO businesses(id,login,profile) VALUES(?,?,?)",(uid,str(uid),'{}'))
        self.db.executemany('INSERT INTO billing_account VALUES(?,?,?,?,?,1)',[
            (1,'2026-12',1,50000,5000),(1,'2027-01',1,44000,6000),
            (2,'2026-12',1,30000,5000),(2,'2027-01',0,0,0),
            (3,'2027-01',1,20000,4000)])
        plan=dict(price=40000,cost=10000,churn=10,cpa=25000,fixed=5000,budget=10000)
        self.db.execute("INSERT INTO business_goals VALUES(1,1,'test',?)",(json.dumps(plan),))
        self.db.execute("INSERT INTO goal_spend VALUES('2027-01',15000)")

    def test_spoken_money(self):
        from voice.tts.advisor_speech import spoken
        self.assertEqual(spoken('2027-01 매출 1,000,000원'), '이천이십칠년 일월 매출 백만 원')
        self.assertEqual(spoken('영업이익 -12,345원'), '영업이익 마이너스 일만 이천삼백사십오 원')
        self.assertEqual(spoken('0.25%'), '영 점 이오 퍼센트')
        self.assertEqual(spoken('3개월'), '세 개월')

    def test_interruption_chain(self):
        ctx={}
        for q,n in [('지난달광고비백만원더쓰면',1000000),('그럼절반이면',500000),('3개월은',500000),('그럼두배면',1000000)]:
            topic=a.intent(q,ctx.get('topic'),None)
            self.assertEqual(topic,'ads')
            result=a.answer(self.db,self.now,q,topic,ctx)
            ctx=result['context']
            self.assertEqual(ctx['month'],'2026-12')
            self.assertEqual(ctx['budget'],n)
            self.assertIn(f'{n:,}원',result['text'])
            if '3개월' in q:self.assertIn('3개월 누적',result['text'])
        self.assertIn('알려주세요',a.answer(self.db,self.now,'절반이면','ads',{})['text'])

    def test_missing_word_consensus(self):
        from unittest.mock import patch
        with patch.object(app.speech,'travel_asr',object()), patch('voice.stt.voice.replay_complete_zipformer',
                side_effect=['얼마를 내야 하나요?', '계약금은 얼마를 내야 하나요?', '위약금은 얼마를 내야 하나요?']):
            with self.assertRaises(HTTPException):
                app.speech.listen(bytes([20,10])*4000,'여행사')

    def test_moves(self):
        moves={}
        data=report(self.db,self.now,movements=moves)
        row=data['rows'][-1]
        self.assertEqual(moves[row['month']],dict(new=20000,returned=0,lost=-30000,continuing=-6000,other=0))
        self.assertEqual(sum(moves[row['month']].values()),row['sales']-data['rows'][-2]['sales'])
        before=self.db.total_changes
        result=a.answer(self.db,self.now,'이번달영업이익','profit',{})
        self.assertIn('34,000원',result['text'])
        self.assertIn('21,000원',result['text'])
        self.assertIn('이탈',result['text'])
        self.assertIn('추정',result['text'])
        self.assertEqual(before,self.db.total_changes)

    def test_month(self):
        r=a.answer(self.db,self.now,'지난달매출','sales',{})
        self.assertEqual(r['month'],'2026-12')
        self.assertEqual(a.answer(self.db,self.now,'그럼이익은','profit',r['context'])['month'],'2026-12')
        with self.assertRaises(HTTPException):
            a.answer(self.db,self.now,'2024년1월','sales',{})

    def test_amounts(self):
        for text,v in [('백만 원',1000000),('오십만 원',500000),('1,000,000원',1000000),
                       ('1억 2천만 원',120000000),('1.5만원',15000),('100만원에서 200만원',None),
                       ('10%',None),('광고비 100만원 줄이면',None),('백만원 더',1000000)]:
            self.assertEqual(a.amount(text),v,text)
        self.assertEqual(a.intent('그럼50만원은','ads',None),'ads')
        self.assertEqual(a.intent('영업이익이왜줄었어',None,None),'profit')

    def test_korean_followups(self):
        self.assertEqual(a.intent('이번달남긴돈은?',None,None),'profit')
        self.assertEqual(a.intent('매출늘리려면?',None,None),'improve')
        self.assertIn('30,000원',a.answer(self.db,self.now,'본전은','ads',{})['text'])

    def test_ads(self):
        result=a.answer(self.db,self.now,'광고비백만원','ads',{})
        self.assertIn('40.00곳',result['text'])
        self.assertIn('+200,000원',result['text'])
        self.assertIn('+2,252,000원',str(result['details']))
        self.db.execute('DELETE FROM business_goals')
        self.assertIn('단가',a.answer(self.db,self.now,'광고비백만원','ads',{})['text'])
        self.assertIn('금액',a.answer(self.db,self.now,'광고비','ads',{})['text'])

    def test_example(self):
        self.db.execute('DELETE FROM business_goals')
        self.db.execute('DELETE FROM businesses')
        r=a.answer(self.db,self.now,'광고비백만원','ads',{})
        self.assertTrue(r['text'].startswith('예시'))
        self.assertIn('30,000원 가정',str(r['details']))
        self.assertIn('50.00곳',a.answer(self.db,self.now,'광고비백만원','ads',{},20000)['text'])

    def test_empty(self):
        self.db.execute('DELETE FROM businesses')
        self.assertIn('없습니다',a.answer(self.db,self.now,'매출','sales',{})['text'])
