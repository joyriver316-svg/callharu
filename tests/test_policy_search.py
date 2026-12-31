import unittest
from app.stores import studio_knowledge as k, studio_questions as sq


def source(*texts):
    rows=[dict(text=t,place=f'{i}줄') for i,t in enumerate(texts,1)]
    return dict(name='매장 안내',facts=k.build(rows))


class PolicySearchTests(unittest.TestCase):
    def test_holiday(self):
        d=source('정기휴무: 매주 수요일','공휴일: 오전 11시부터 영업')
        for q,word,place in [('휴일이 언제 인가요?','수요일','1줄'),('빨간 날도 영업해요?','11시','2줄')]:
            hit=k.lookup([d],q)
            self.assertFalse(hit['review'])
            self.assertIn(word,hit['answer'])
            self.assertIn(place,hit['source'])

    def test_conflict(self):
        d=source('정기휴무: 매주 화요일','휴무일: 매주 화요일은 쉽니다.')
        self.assertFalse(k.lookup([d],'쉬는 날은요?')['review'])
        self.assertTrue(k.lookup([d,source('매주 금요일 휴무')],'쉬는 날은요?')['review'])
        self.assertTrue(k.lookup([d],'공휴일 쉬어요?')['review'])

    def test_filter(self):
        d=source('S01 매장 기본정보','DEMO | 가상의 매장','SALON-POLICY-012 / v2','Callharu / SALON-12','평일 09:00~18:00')
        self.assertEqual(len(d['facts']),1)
        self.assertEqual([n for n,f in sq.candidates(d)],['영업시간'])

    def test_exceptions(self):
        d=source('매주 화요일 휴무, 공휴일은 별도 확인합니다.','시술 고객은 주차 3시간 무료입니다.','평일 10:00~19:00')
        self.assertIn('화요일',k.lookup([d],'화요일 영업하나요?')['answer'])
        self.assertIn('19:00',k.lookup([d],'수요일 몇 시까지 해요?')['answer'])
        self.assertIn('3시간',k.lookup([d],'주차비는요?')['answer'])

    def test_isolation(self):
        for price in ('22,000','33,000','22,000'):
            d=source('아동 커트 '+price+'원 25분')
            self.assertIn(price,k.lookup([d],'어린이 컷 가격은요?')['answer'])

    def test_discount(self):
        d=source('첫 방문 고객은 펌 5% 할인합니다.')
        r=k.lookup([d],'수험생 할인 있나요?')
        self.assertTrue(not r or r['review'])
