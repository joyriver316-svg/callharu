import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock,patch

from scripts.start.local.local_experience import AudioCache,meaning,voice_text,clarification
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_semantic import Router


class Experience(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'shop.json'
        self.s=Shop(self.path,'guards')
        self.values=dict(shop='달빛',sector='음식점',first='안녕하세요',last='안녕히 가세요')
        self.rules=[['반려동물','반려견 입장 가능합니다.','강아지 동반']]
        self.s.save(self.values,self.rules,1)
        self.router=Router(Mock(),.3)
        self.router.link.ready.return_value=True
        self.router.link.complete.return_value='1'
        self.addCleanup(self.router.pool.shutdown)
        self.question='댕댕이 입장 되나요'
        self.other='저기요 댕댕이 입장 괜찮나요'

    def test_approval_and_undo(self):
        r=ask(self.s,self.question,1,router=self.router)
        self.assertFalse(r['review'])
        self.assertEqual(len(self.s.matches),0)
        row=self.s.review()['rows'][0]
        self.assertEqual(row['category'],'학습 후보')
        self.assertIsNone(self.s.similar(self.other))
        self.s.edit(dict(row,action='learn',topic='반려동물',expand=True))
        s=Shop(self.path,'guards')
        self.assertEqual(s.similar(self.other)['answer'],self.rules[0][1])
        self.assertIsNone(s.similar('댕댕이 입장 안 되나요'))
        self.assertIsNone(s.similar('댕댕이 입장 비용 괜찮나요'))
        s.save(self.values,[['반려동물','반려동물 입장 불가입니다.','반려견']],2)
        self.assertIn('불가',s.similar(self.other)['answer'])
        s.edit(dict(s.review()['rows'][0],action='undo'))
        self.assertIsNone(s.similar(self.other))

    def test_declined(self):
        for _ in range(2):
            ask(self.s,self.question,1,router=self.router)
        row,=self.s.review()['rows']
        self.assertEqual(row['count'],2)
        self.s.edit(dict(row,action='ignore'))
        ask(self.s,self.question,1,router=self.router)
        self.assertEqual(self.s.review()['rows'][0]['state'],'ignored')
        self.assertFalse(self.s.matches)

    def test_limits(self):
        self.assertNotEqual(meaning('두 시간 되나요'),meaning('세 시간 되나요'))
        self.assertNotEqual(meaning('5명 단체 되나요'),meaning('6명 단체 되나요'))
        self.assertNotEqual(meaning('오늘도 되나요'),meaning('내일도 되나요'))
        self.assertTrue(clarification('화요일 오후 내일 영업해요'))
        self.assertEqual(voice_text('영없 시깐'), '영업시간')

    def test_cache(self):
        c=AudioCache(limit=8,ttl=3)
        c.put((1,1,'F1'),'a'*6)
        self.assertIsNone(c.get((2,1,'F1')))
        self.assertIsNone(c.get((1,2,'F1')))
        c.put((1,2,'F2'),'b'*4)
        self.assertIsNone(c.get((1,1,'F1')))
        self.assertEqual(c.get((1,2,'F2')),'bbbb')
        with patch('scripts.start.local.local_experience.time.monotonic',return_value=10**12):
            self.assertIsNone(c.get((1,2,'F2')))
