"""Regression cases for descriptive questions and retained restrictions."""
import unittest
from unittest.mock import patch
from core.search import policy_search, semantic_search as sem
from app.stores import studio_questions as sq


class PolicyDescriptions(unittest.TestCase):
    def test_descriptions(self):
        pairs=[
            ('뜨거운 탕에 들어가려고요','사우나','탕수육 포장'),
            ('객실을 늦게 비우려면요','늦은 퇴실','객실에 늦게 도착해요'),
            ('학생을 데려다주는 버스','통학 차량','차량 주차장은 어디죠?'),
            ('실전같이 응시하고 싶어요','모의고사','시험 결과 발표는요?'),
        ]
        for q,label,unrelated in pairs:
            with self.subTest(q=q):
                target=sem.concepts(sem.key(label))
                self.assertTrue(target & sem.concepts(sem.key(sem.focus(q))))
                self.assertFalse(target & sem.concepts(sem.key(sem.focus(unrelated))))

    def test_qualifiers(self):
        for q,text in [('야간 관광','야경 투어'),('수영 어디서 해요?','수영장'),
                       ('촬영 어디에요','사진 촬영')]:
            self.assertFalse(policy_search.unsupported(policy_search.normalize(q),text))
        for q,text in [('야간 투어','낮 시내 투어'),('야간 수영','수영장'),('영어 촬영 안내','사진 촬영'),
                       ('운영 영어 안내','운영 시간')]:
            self.assertTrue(policy_search.unsupported(policy_search.normalize(q),text))

    def test_children_are_not_infants(self):
        self.assertTrue(sq.evidence('어린이 메뉴','장소','아동 식사 어디에요?','어린이 메뉴는 본관에서 판매'))
        self.assertTrue(sq.evidence('아동 식사','장소','어린이 식사 어디에요?','아동 식사는 2층에서 판매'))
        for name in ('성인','유아'):
            self.assertFalse(sq.evidence(name,'장소','아동 식사 어디에요?',name+' 메뉴는 본관에서 판매'))

    def test_ambiguous_and_missing(self):
        docs=[dict(name='정책',facts=[dict(subject='사우나',text='사우나: '+price,place='1쪽') for price in ['5,000원','9,000원']])]
        with patch.object(sem,'encoder',return_value=None):
            self.assertIsNone(sem.retrieve(docs,'뜨거운 탕에 들어가려면요?'))
            self.assertIsNone(sem.retrieve(docs,'객실을 늦게 비우면요?'))
