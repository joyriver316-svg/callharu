"""Salon suggestions never commit a policy or silently change numeric conditions."""
import threading
import unittest
from types import SimpleNamespace
from app.stores.salon import assist_value, polish


class AssistantTests(unittest.TestCase):
    def test_utterances(self):
        for name,phrase,want in [
            ('hours','오전 10시부터 오후 8시까지','10:00~20:00'),
            ('sat','휴무입니다','휴무'), ('off','매주 월요일, 화요일','월화'),
            ('chest','4만 원',40000),('shoulder','20,000원',20000),
            ('discount','10퍼센트',10), ('channels','전화 및 방문','전화, 방문')
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(assist_value(name,phrase),want)
        self.assertTrue(assist_value('item','전체 염색 80,000원부터 90분')['minimum'])

    def test_invalid_fields(self):
        for name,phrase in [('hours','10시부터 9시까지'),('discount','150%'),
                            ('off','월요일 제외'),('chest','-20,000원')]:
            with self.subTest(phrase=phrase), self.assertRaises(ValueError):
                assist_value(name,phrase)

    def test_polish_keeps_terms(self):
        def suggest(before,after):
            speech=SimpleNamespace(pick_lock=threading.Lock(),_complete=lambda payload:after)
            return polish(SimpleNamespace(speech=speech),'note',before)
        for after in ['주차는 3시간 무료입니다.', '주차는 2시간 유료입니다.', '주차는 무료입니다.']:
            with self.assertRaises(ValueError):
                suggest('주차는 2시간 무료예요.',after)
        self.assertEqual(suggest('예약 가능해요','예약 가능해요'),'예약 가능합니다.')
