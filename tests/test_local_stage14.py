from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fastapi import HTTPException
from scripts.start.local import local_clauses as parser
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_voice import VoiceBank, key
from unittest.mock import patch


class Stage14Tests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.shop=Shop(self.root/'sample.json','before')
        self.values=dict(shop='테스트',sector='음식점',first='처음',last='끝')
        self.shop.save(self.values,[],1)
        self.publish('메뉴 및 가격표', [dict(product=n,price=i*1000) for i,n in enumerate(('만두','라면','김밥'),1)])
        self.publish('문서',[dict(question='화장실은 어디에 있습니까?',answer='복도 오른편입니다.'),
                              dict(question='아기 의자가 있나요?',answer='보유 중입니다.'),
                              dict(question='무선 인터넷 비밀번호는요?',answer='벽에 안내가 있습니다.')])

    def publish(self,kind,entries):
        return update(self.shop,dict(action='publish',kind=kind,title='안내',entries=entries))

    def test_three_prices_and_correction(self):
        res=ask(self.shop,'만두랑 라면하고 김밥 각각 얼마예요?',1)
        self.assertFalse(res['review'])
        for amount in ('1,000','2,000','3,000'):
            self.assertIn(amount,res['answer'])
        reply=ask(self.shop,'만두 말고 김밥 가격',1)
        self.assertNotIn('만두',reply['answer'])
        self.assertIn('3,000',reply['answer'])
        self.assertEqual(ask(self.shop,'아기 의자는 필요 없어요',1)['topic'],'질문 확인')

    def test_partial_omission(self):
        res=ask(self.shop,'화장실 위치? 김밥 가격? 그리고 미끄럼틀 이용 기준?',1)
        self.assertTrue(res['review'])
        self.assertIn('3,000',res['answer'])
        self.assertIn('오른편',res['answer'])
        self.assertTrue(any('미끄럼틀' in q for q in res['unresolved']))

    def test_approval_needed(self):
        q='아기 의자가 있나요?'
        reply=ask(self.shop,q,1)
        self.shop.remember_reply(q,reply)
        ticket=reply['ticket']
        report=self.shop.report(ticket)
        self.assertEqual(report['state'],'pending')
        self.assertEqual(self.shop.review()['rows'][0]['category'],'오답 신고')
        self.assertEqual(ask(self.shop,q,1)['answer'],reply['answer'])
        with self.assertRaises(HTTPException):
            self.shop.report(ticket)
        self.shop.remember_reply(q,reply)
        self.shop.save(self.values,[],2)
        with self.assertRaises(HTTPException):
            self.shop.report(reply['ticket'])

    def test_frequency_cache(self):
        keeper=VoiceBank(self.root,None)
        answer='보유 중입니다.'
        for _ in range(3):
            keeper.observe(11,self.shop,dict(answer=answer,review=False))
        data=(self.root/'voice-bank/11/frequency.json').read_text()
        self.assertNotIn('보유',data)
        with patch('scripts.start.local.local_voice.threading.Thread'):
            keeper.prepare(11,self.shop)
            keeper.prepare(12,self.shop)
            self.assertIn(key('F1',answer),keeper.plans[11]['items'])
            self.assertNotIn(key('F1',answer),keeper.plans[12]['items'])
            self.shop.save(dict(self.values,shop='이전'),[],2)
            keeper.prepare(11,self.shop)
            self.assertNotIn(key('F1',answer),keeper.plans[11]['items'])

    def test_speech_safety(self):
        q='화장실은 어디에 있습니까?'
        heard=q.replace('실','시')
        self.assertEqual(parser.transcript(self.shop,heard,False),q)
        self.assertEqual(parser.transcript(self.shop,heard,True),heard)
        self.assertEqual(parser.transcript(self.shop,heard+' 3명',False),heard+' 3명')
