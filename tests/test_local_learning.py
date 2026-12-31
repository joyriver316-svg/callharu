import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from scripts.start.local.local_learning import get, Shop


class ShopLearningTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'shop-1.json'
        self.shop = get(self.path)
        self.values = dict(shop='시험 매장',sector='음식점',first='안녕하세요',last='감사합니다')
        self.rules = [['주차','1시간 무료','주차 가능해요?']]
        self.shop.save(self.values,self.rules,1)

    def review(self, question):
        result = self.shop.ask(question)
        self.assertTrue(result['review'])
        return next(r for r in self.shop.review()['rows'] if r['id']==result['pending'])

    def test_approval_and_undo(self):
        row = self.review('유아 의자 있나요?')
        self.assertEqual(self.review('유아의자 있어요')['count'],2)
        self.shop.edit(dict(row, action='learn',answer='두 개 있습니다.',aliases=['아기 의자 있나요?']))
        self.assertEqual(self.shop.ask('아기의자 있어요?')['answer'],'두 개 있습니다.')
        self.assertEqual(Shop(self.path).ask('유아 의자 있나요?')['answer'],'두 개 있습니다.')
        self.assertTrue(self.shop.ask('유아 의자 없나요?')['review'])
        with self.assertRaises(HTTPException):
            self.shop.edit(dict(row,action='undo'))
        self.shop.edit(dict(row,action='undo',version=1))
        self.assertTrue(self.shop.ask('아기 의자 있나요?')['review'])

    def test_link_and_cache(self):
        row = self.review('자동차 이용 문의')
        self.shop.edit(dict(row,action='learn',topic='주차'))
        q = row['question']
        self.assertEqual(self.shop.ask(q)['answer'],'1시간 무료')
        get(self.path).ask(q)
        self.assertEqual(self.shop.responses.cache_info().hits,1)
        self.shop.save(self.values,[['주차','유료','주차 가능해요?']],2)
        self.assertEqual(self.shop.ask(q)['answer'],'유료')
        self.shop.save(self.values,[],3)
        self.assertTrue(self.shop.ask(q)['review'])

    def test_isolation_and_ignore(self):
        q = '아기 의자 있나요?'
        row = self.review(q)
        self.shop.edit(dict(row,action='ignore'))
        self.assertNotIn('pending',self.shop.ask(q))
        self.shop.edit(dict(row,action='undo',version=1))
        self.shop.edit(dict(row,action='learn',version=2,answer='있습니다.'))
        second = get(self.path.with_name('shop-2.json'))
        second.save(self.values,self.rules,1)
        self.assertTrue(second.ask(q)['review'])
        self.assertFalse(self.shop.ask(q)['review'])
        Shop(self.path).save(dict(self.values,shop='새 가게'),self.rules,2)
        self.assertTrue(get(self.path).ask(q)['review'])

    def test_restricted(self):
        row = self.review('예약해 주세요')
        self.assertTrue(row['protected'])
        with self.assertRaises(HTTPException):
            self.shop.edit(dict(row,action='learn',answer='예약 완료'))

