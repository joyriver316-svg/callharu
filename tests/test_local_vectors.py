import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.start.local import local_vectors
from scripts.start.local.local_learning import Shop


class VectorTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.shop=Shop(Path(d.name)/'shop.json')
        self.values=dict(shop='식당',sector='음식점',first='안녕하세요',last='잘 가세요')
        self.rules=[['주차','1시간 무료 주차가 가능합니다.','주차 가능한가요?']]

    def test_offline_fallback(self):
        with patch.object(local_vectors,'encoder',return_value=None):
            self.shop.save(self.values,self.rules,1)
            self.assertFalse(self.shop.ask('주차 가능해요?')['review'])
            self.assertTrue(self.shop.ask('주차장 높이는요?')['review'])

    def test_confirm_update_remove(self):
        if not (local_vectors.ROOT/'tokenizer.json').exists():
            self.skipTest('Install local search model for integration test')
        self.shop.save(self.values,self.rules,1)
        self.assertTrue(self.shop.ask('아기 의자가 있나요?')['review'])
        row=self.shop.review()['rows'][0]
        q='유아용 의자 있어요?'
        self.assertTrue(self.shop.ask(q)['review'])
        self.shop.edit(dict(row,action='learn',answer='두 개 있습니다.'))
        self.assertIn('유사 질문', self.shop.ask(q)['source'])
        self.assertEqual(self.shop.ask(q)['answer'],'두 개 있습니다.')
        self.assertTrue(self.shop.ask('아기 의자 대여료가 얼마인가요?')['review'])
        self.assertTrue(self.shop.ask('예약해 주세요')['review'])
        self.shop.edit(dict(row,action='learn',answer='한 개 있습니다.',version=1))
        self.assertEqual(Shop(self.shop.path).ask(q)['answer'],'한 개 있습니다.')
        self.shop.edit(dict(row,action='undo',version=2))
        self.assertTrue(self.shop.ask(q)['review'])

