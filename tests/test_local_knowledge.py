import unittest
from scripts.start.local.local_knowledge import answer, triples


def fixture(sector='음식점', **entries):
    values = dict(shop='테스트점', sector=sector, first='반갑습니다.', last='안녕히 가세요.')
    rules = [[t,a,t+'에 대해 알려주세요'] for t,a in entries.items()]
    return dict(values=values,rules=rules)


class ShopTest(unittest.TestCase):
    def setUp(self):
        self.shop = fixture(영업시간='오전 10에 열고  오후9시 닫아요', 주차='1시간 무료 주차가 가능합니다.',
                            휴무일='월요일 휴무', 위치='서울', 브레이크타임='15시부터 17시', 포장='됩니다')

    def test_aliases_and_existing_files(self):
        for value, questions in [
            ('오전 10시에', ['가게 오픈 시간은 몇시에요','가게 여는 시간은 몇 시예요?', '몇 시에 열어요?',
                         '문 몇 시에 여세요?', '몇 시부터 영업하시나요?', '개점 시간', '오픈 몇시','장사 언제 시작해요']),
            ('오후 9시에', ['문 닫는 시간은요?', '언제 마감해요?', '폐점 시간','그럼 몇 시까지 해요?']),
            ('10:00부터 21:00까지', ['영업시간', '몇 시부터 몇 시까지 해요?']),
            ('1시간 무료', ['차 댈 데 있나요','주차비는 얼마?', '파킹 가능?', '주차는 몇 시간 무료예요?']),
            ('월요일', ['쉬는 날은 언제인가요?', '정기휴일이 언제예요']),
            ('서울', ['주소 좀 알려주세요','어떻게 가나요?']),
            ('15시', ['브레이크 타임은 언제죠?', '중간에 쉬나요?']),
            ('됩니다', ['테이크아웃 돼요?','포장 되나요?']),
            ('안녕히', ['감사합니다'])]:
            for question in questions:
                with self.subTest(question=question):
                    self.assertIn(value, answer(self.shop,question)['answer'])

    def test_facts(self):
        self.shop['values'].update(open='11:30',close='01:00')
        facts = triples(self.shop['values'],self.shop['rules'])
        self.assertIn(['테스트점','무료 주차 시간(분)',60],facts)
        self.assertIn(['테스트점','영업 시작','11:30'],facts)
        self.shop['facts'] = facts
        self.assertIn('오전 11시 30분',answer(self.shop,'언제 열어요')['answer'])
        self.assertIn('오전 1시',answer(self.shop,'언제 닫아요')['answer'])
        self.assertIn('다음 날',answer(self.shop,'운영시간')['answer'])

    def test_no_guess(self):
        for question in ['라스트 오더 몇 시까지?', '예약해 주세요', '메뉴 가격은?', '버스 몇 시까지 있어요?', '날씨 어때요?']:
            self.assertTrue(answer(self.shop,question)['review'],question)
        for hours in ['평일 09:00~18:00, 토요일 09:00~12:00','10시부터 9시까지','24시간 영업합니다.']:
            self.assertEqual(answer(fixture(영업시간=hours),'개점 시간')['answer'],hours)

    def test_sectors(self):
        for sector, topic, q in [
            ('학원','수강료','학원비 얼마예요?'),('병원','접수 마감','접수는 언제까지?'),
            ('미용실','서비스 가격','커트 비용은요?'),('미용실','시술 가격','커트 비용은요?'),('숙박업','입퇴실','체크인은 몇시부터?'),
            ('주차장','요금','주차비는요?'),('여행사','잔금','남은 여행비는?'),
            ('CS 콜센터','배송','택배가 언제 오나요?')]:
            self.assertEqual(answer(fixture(sector,**{topic:'예시'}),q)['answer'],'예시')
        self.assertTrue(answer(fixture('병원',위치='서울'),'수술 부위는 어디예요?')['review'])

