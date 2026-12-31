import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from app.stores import studio_questions as sq


class ExpectedQuestions(unittest.TestCase):
    def setUp(self):
        self.p=dict(sector='여행사',rules=[])
        self.doc=dict(name='호텔.docx',facts=[dict(subject='조식',text='조식은 오전 7시부터 9시까지입니다.',place='1줄')])
        self.portal=SimpleNamespace(speech=Mock())
        self.portal.speech.generate.return_value='조식은 언제 제공되나요?\n조식은 몇 시인가요?\n비밀번호는 얼마인가요?'
        self.items=sq.generate(self.portal,'여행사',self.doc)

    def test_generation(self):
        self.assertEqual([x['aspect'] for x in self.items if x['model']],['시간'])
        self.assertTrue(all(x['topic']=='조식' for x in self.items))
        self.portal.speech.generate.side_effect=OSError
        self.assertTrue(any(x['aspect']=='요금' for x in sq.generate(self.portal,'여행사',self.doc)))

    def check(self,q):
        return sq.resolve(sq.match_expected(q,self.items),[self.doc],self.p)

    def test_evidence(self):
        self.assertIn('7시',self.check('아침 식사는 언제인가요?')['answer'])
        for question in ('조식은 얼마인가요?', '주말 조식은 몇 시인가요?', '조식은 어디에서 먹나요?'):
            self.assertTrue(self.check(question)['review'])

    def test_supplement(self):
        self.doc['facts'].append(dict(subject='조식',predicate='요금',expected='1-1',
            text='한 분당 만 원입니다.',question='조식은 얼마인가요?',place='음성'))
        self.assertIn('만 원',self.check('아침 식사 가격이 궁금해요')['answer'])
        self.assertTrue(self.check('어린이 조식은 얼마인가요?')['review'])
        self.assertIn('7시',self.check('조식 시간은 언제인가요?')['answer'])

    def test_conflicting_evidence(self):
        self.doc['facts'].append(dict(subject='조식',text='조식은 오전 10시입니다.',place='2줄'))
        self.assertTrue(self.check('조식은 언제 제공되나요?')['review'])
        self.assertTrue(sq.blocked('병원','이 약을 먹어도 되나요?'))
