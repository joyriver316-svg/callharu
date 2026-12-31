from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from scripts.start.local.local_graph import Graph
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_understanding import inherit, remember


class PhoneTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Graph(Path(tmp.name)/'graph')
        self.addCleanup(self.db.close)
        self.shop=Shop(Path(tmp.name)/'shop.json','guards')
        values=dict(shop='별빛',sector='음식점',first='안녕하세요',last='안녕히 가세요',open='09:00',close='19:00')
        rules={'영업시간':'09:00부터 19:00까지 영업합니다.','휴무일':'매주 목요일은 휴무입니다.',
               '브레이크타임':'브레이크타임은 14:00 ~ 16:00입니다.',
               '단체 예약':'최소 4명 최대 8명','포장':'포장 가능, 용기비 500원','배달':'배달 불가합니다.'}
        self.shop.save(values,[[k,v,k] for k,v in rules.items()],1)
        self.db.attach(self.shop)
        self.token=''

    def send(self,q):
        r=ask(self.shop,q,1,self.token)
        self.token=r.get('context','')
        return r

    def test_slot_scope(self):
        self.assertIn('14:25',self.send('토요일 오후 두 시 이십오 분 영업하세요')['answer'])
        self.assertIn('휴무',self.send('목요일 같은 시간에는요')['answer'])
        self.assertNotIn('14:25',ask(self.shop,'토요일 같은 시간에는요',2,self.token)['answer'])

    def test_count(self):
        self.assertIn('맞지 않습니다',self.send('세 명 단체 예약 가능한가요')['answer'])
        self.assertIn('3명',self.send('같은 인원으로 가능한가요')['answer'])
        self.assertNotIn('맞지 않습니다',self.send('여섯 명 단체 예약 가능한가요')['answer'])

    def test_price(self):
        self.assertIn('500원',self.send('포장 용기값은 얼마예요')['answer'])
        self.assertTrue(self.send('포장 용기비 900원 맞나요')['review'])
        slots={}
        remember(slots,'가격은 2만원인가요')
        self.assertEqual('2만원인가요',inherit('같은 금액인가요',slots,''))

    def test_review(self):
        self.assertTrue(self.send('포장 주문 넣어 주세요')['review'])
        row=self.shop.review()['rows'][0]
        self.assertTrue(row['protected'])
        self.assertEqual(row['category'],'오안내 주의')
        self.assertIn('접수되지',row['preview'])
        self.assertTrue(self.send('영업시간이랑 와이파이 가능한가요')['review'])
        self.assertTrue(self.shop.review()['rows'][0]['partial'])

    def test_correction(self):
        self.send('몇 시에 문 닫아요')
        self.assertIn('오전 9시',self.send('끝나는 거 말고 시작 시간은요')['answer'])
        self.assertIn('브레이크타임',self.send('수요일 오전 열 시가 아니라 오후 세 시에 영업해요')['answer'])

    def test_split(self):
        r=self.send('포장이나 배달 돼요')
        self.assertIn('포장 가능',r['answer'])
        self.assertIn('배달 불가',r['answer'])
