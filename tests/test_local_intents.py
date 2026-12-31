import tempfile
import unittest
from pathlib import Path

from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_semantic import Router


class Classifier:
    def ready(self):
        return True

    def complete(self, payload):
        self.payload = payload
        return '1'


class IntentTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.shop = Shop(Path(temp.name) / 'shop-888.json', 'before')
        self.shop.save(dict(shop='비공개 식당', sector='음식점', first='안녕하세요', last='감사합니다'), [], 1)
        self.link = Classifier()
        self.router = Router(self.link)
        self.addCleanup(self.router.pool.shutdown)
        self.publish('문서', [
            dict(question='유아용 의자가 있나요?', answer='아동용 좌석은 3개입니다.'),
            dict(question='두고 온 물건이 있어요.', answer='비공개 식당 보관함에서 확인하겠습니다.'),
        ])
        self.publish('메뉴 및 가격표', [dict(product='순두부',price=7000),dict(product='냉면',price=8000)])

    def publish(self, kind, entries):
        return update(self.shop, dict(action='publish', kind=kind, entries=entries, title='시험 자료'))['materials'][0]

    def ask(self,q):
        return ask(self.shop,q,0,router=self.router)

    def test_split_price(self):
        res=self.ask('순두부랑 냉면 각각 얼마죠?')
        self.assertIn('7,000',res['answer'])
        self.assertIn('8,000',res['answer'])
        self.assertEqual(self.router.calls,0)
        self.assertIsNone(self.shop.library.find('순두부 포장 비용 얼마예요?'))
        self.assertIsNone(self.shop.library.find('냉면 학생 할인 있나요?'))

    def test_subjects_and_missing_condition(self):
        self.assertIn('3개',self.ask('아기용 의자 있습니까?')['answer'])
        self.assertTrue(self.ask('아기 의자 무료 대여 되나요?')['review'])
        mixed=self.ask('아기용 의자가 있나요? 냉면 원산지가 어디죠?')
        self.assertTrue(mixed['review'])
        self.assertIn('3개',mixed['answer'])
        self.assertNotIn('8,000',mixed['answer'])

    def test_suggestion_and_invalidation(self):
        question='뭔가 깜빡했어요'
        res=self.ask(question)
        self.assertEqual(self.router.calls,1)
        self.assertNotIn('비공개',str(self.link.payload))
        self.assertIn('보관함',res['answer'])
        self.ask(question)
        self.assertEqual(self.router.calls,1)
        candidate=self.shop.review()['rows'][0]
        self.assertEqual(candidate['state'],'pending')
        self.assertEqual(candidate['proposal']['answer'],res['answer'])
        update(self.shop,dict(action='remove',id=self.shop.data['materials'][-1]['id']))
        self.assertIsNone(self.shop.review()['rows'][0]['proposal'])
        self.assertTrue(self.ask(question)['review'])

    def test_ambiguous_material(self):
        self.publish('문서',[dict(question='아기 의자 있죠?',answer='현재 없습니다.')])
        self.assertIsNone(self.shop.library.find('애기 앉힐 의자 있어요?'))
