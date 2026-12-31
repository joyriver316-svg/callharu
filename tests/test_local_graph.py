import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts.start.local.local_graph import Graph, OWNER, PARK, SCHEDULE, read
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_dialogue import ask


class GraphTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.graph = Graph(self.path/'db')
        self.addCleanup(self.graph.close)
        self.s = Shop(self.path/'shop-1.json','before')
        self.v = dict(shop='가게',sector='음식점',first='안녕하세요',last='감사합니다',open='10:00',close='21:00')
        self.rules = [[t,a,t] for t,a in [('영업시간','10:00부터 21:00까지 영업합니다.'),
                     ('휴무일','매주 월요일은 휴무입니다.'),('브레이크타임','브레이크타임은 15:00 ~ 17:00입니다.'),
                     ('주차','1시간 무료 주차가 가능합니다.')]]
        self.s.save(self.v,self.rules,1)
        self.graph.attach(self.s)

    def test_spoken_schedule_followup(self):
        first=ask(self.s,'화요일 오후 세 시 반에도 영업해요?',1)
        self.assertIn('브레이크타임',first['answer'])
        second=ask(self.s,'그럼 오후 6시에는요?',1,first['context'])
        self.assertIn('화요일 18:00',second['answer'])
        self.assertIn('영업합니다',second['answer'])

    def test_scope(self):
        other = Shop(self.path/'shop-2.json','before')
        other.save(self.v,[['주차','주차가 어렵습니다.','주차']],1)
        self.graph.attach(other)
        self.assertFalse(read(other,PARK)['주차 가능'])
        self.assertEqual(read(self.s,PARK)['무료 주차 시간(분)'],60)
        self.s.save(self.v,self.rules[:-1],2)
        self.assertFalse(read(self.s,PARK))
        self.graph.attach(self.s)
        self.assertNotIn(PARK,read(self.s))
        self.assertIn(PARK,read(other))

    def test_learning(self):
        q = '두 시간 주차 요금은요?'
        self.assertTrue(ask(self.s,q,1)['review'])
        self.assertNotIn(OWNER,read(self.s))
        row = self.s.review()['rows'][0]
        self.s.edit(dict(row,action='learn',answer='2천 원입니다.',aliases=['120분 주차비']))
        self.graph.attach(self.s)
        self.assertEqual(len(read(self.s,OWNER)),2)
        self.assertEqual(ask(self.s,q,1)['answer'],'2천 원입니다.')
        self.s.edit(dict(self.s.review()['rows'][0],action='undo'))
        self.graph.attach(self.s)
        self.assertNotIn(OWNER,read(self.s))
        self.assertTrue(ask(self.s,q,1)['review'])

    def test_context(self):
        token=ask(self.s,'수요일 영업하나요?',1)['context']
        self.assertIn('브레이크타임',ask(self.s,'그날 오후 4시는요?',1,token)['answer'])
        self.assertNotIn('브레이크타임',ask(self.s,'그날 오후 4시는요?',2,token)['answer'])
        self.assertTrue(ask(self.s,'수요일 오후 4시 예약해 주세요',1)['review'])

    def test_offline(self):
        with patch.object(self.s.graph,'read',side_effect=RuntimeError):
            self.assertFalse(read(self.s,SCHEDULE))
        self.assertIn('오전 10시',ask(self.s,'몇 시에 문 열어요?',1)['answer'])
