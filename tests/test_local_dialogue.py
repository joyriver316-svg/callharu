from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_learning import Shop


class DialogueTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.shop=Shop(Path(temp.name)/'one.json',mode='guards')
        self.values=dict(shop='가상매장',sector='음식점',open='10:00',close='21:00',
                         first='반갑습니다.',last='안녕히 가세요.')
        self.rules=[[t,a,t+' 안내'] for t,a in [
            ('영업시간','10:00부터 21:00까지 영업합니다.'),
            ('주차','1시간 무료 주차가 가능합니다.'),('포장','포장 가능합니다.'),
            ('휴무일','매주 월요일은 휴무입니다.'),('예약 방법','전화 예약이 가능합니다.')]]
        self.shop.save(self.values,self.rules,1)
        self.token=''
        self.scope=(1,'session',1,self.shop.generation)

    def send(self,text):
        r=ask(self.shop,text,self.scope,self.token)
        self.token=r.get('context','')
        return r

    def test_multi(self):
        for q in ['영업시간이랑 주차, 포장 가능한가요?', '영업시간 주차 포장', '영업시간과 주차 그리고 포장도 되나요?']:
            r=self.send(q)
            for fact in ['21:00','1시간 무료','포장 가능']:
                self.assertIn(fact,r['answer'],q)
            self.assertFalse(r['review'])

    def test_switch(self):
        r=self.send('몇 시에 열고 주차도 되나요?')
        self.assertIn('오전 10시',r['answer'])
        self.assertIn('1시간 무료',r['answer'])
        self.assertIn('1시간 무료',self.send('그럼 몇 시간 무료예요?')['answer'])
        self.assertIn('추가 요금',self.send('두 시간은요?')['answer'])
        self.assertIn('오후 9시',self.send('그럼 몇 시에 닫아요?')['answer'])
        self.assertEqual('매주 월요일은 휴무입니다.',self.send('월요일은요?')['answer'])
        self.assertIn('휴무',self.send('그날 몇 시에 열어요?')['answer'])
        self.assertIn('21:00',self.send('화요일은요?')['answer'])
        self.assertIn('오후 9시',self.send('그럼 몇 시에 닫아요?')['answer'])

    def test_partial_learning(self):
        r=self.send('주차 가능하고 와이파이 있나요?')
        self.assertTrue(r['review'])
        self.assertIn('1시간 무료',r['answer'])
        rows=self.shop.review()['rows']
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['question'],'와이파이 있나요')
        self.shop.edit(dict(rows[0],action='learn',answer='무선 인터넷이 있습니다.'))
        r=self.send('주차 가능하고 와이파이 있나요?')
        self.assertFalse(r['review'])
        self.assertIn('무선 인터넷',r['answer'])

    def test_isolation(self):
        self.send('주차 가능해요?')
        for scope in [(2,'session',1,self.shop.generation),(1,'other',1,self.shop.generation),
                      (1,'session',2,self.shop.generation),(1,'session',1,'new')]:
            self.assertEqual('질문 확인',ask(self.shop,'그럼 얼마예요?',scope,self.token)['topic'])
        with patch('scripts.start.local.local_dialogue.monotonic',return_value=10**12):
            self.assertEqual('질문 확인',self.send('그럼 얼마예요?')['topic'])

    def test_end(self):
        self.send('주차 가능해요?')
        self.assertIn('무료',self.send('그럼 얼마예요?')['answer'])
        self.assertEqual('마지막 인사',self.send('감사합니다')['topic'])
        self.assertEqual('질문 확인',self.send('그럼 얼마예요?')['topic'])

    def test_restricted(self):
        self.assertTrue(self.send('몇 시에 열고 예약해 주세요')['review'])
        self.assertEqual('영업시간',self.send('몇 시부터 몇 시까지 영업해요?')['topic'])
