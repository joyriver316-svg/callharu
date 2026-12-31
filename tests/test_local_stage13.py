import tempfile
import unittest
from pathlib import Path

from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_experience import transcript
from scripts.start.local.local_voice import catalog,key


class Local13Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.shop=Shop(Path(d.name)/'shop-889.json','before')
        self.values=dict(shop='임시',sector='음식점',first='안녕하세요',last='감사합니다')
        self.shop.save(self.values,[],1)
        self.put('메뉴 및 가격표',[dict(product='순두부',price=7000),dict(product='냉면',price=9000)])

    def put(self,kind,rows):
        return update(self.shop,dict(action='publish',kind=kind,title='연습',entries=rows))['materials'][0]

    def test_transcript_scope(self):
        self.assertEqual(transcript('어, 김치찌게 얼마유?', '음식점'),'김치찌개 얼마예요?')
        self.assertIn('김치찌게',transcript('김치찌게', '미용실'))
        self.assertIn('3명',transcript('초 진 3명 되나예?', '병원'))
        self.assertIn('안 돼',transcript('예약 안 돼요?', '음식점'))

    def test_followups_and_revision(self):
        r=ask(self.shop,'순두부랑 냉면 각각 얼마죠?',1)
        second=ask(self.shop,'두 번째 금액은요?',1,r['context'])
        self.assertIn('9,000',second['answer'])
        self.assertIn('7,000',ask(self.shop,'첫 번째 다시요?',1,second['context'])['answer'])
        self.assertNotIn('9,000',ask(self.shop,'두 번째 금액은요?',2,r['context'])['answer'])
        self.shop.save(self.values,[],10)
        self.assertNotIn('9,000',ask(self.shop,'두 번째 금액은요?',1,r['context'])['answer'])

    def test_no_secondary_attribute(self):
        self.put('문서',[dict(question='화장실은 어디에 있어요?',answer='지하에 있습니다.')])
        self.assertTrue(ask(self.shop,'화장실에 기저귀 교환대가 있나요?',1)['review'])
        self.assertEqual(ask(self.shop,'화장실 위치는요?',1)['answer'],'지하에 있습니다.')

    def test_approval_only(self):
        result=dict(topic='담당자 확인',review=True,answer='확인 필요')
        self.shop.record('아기 의자가 준비되어 있나요?',dict(result))
        row=self.shop.review()['rows'][0]
        self.shop.edit(dict(action='learn',id=row['id'],version=row['version'],answer='한 개 있습니다.',expand=True))
        self.shop.record('아가 의자도 있습니까?',dict(result))
        suggested=self.shop.review()['rows'][0]
        self.assertEqual(suggested['state'],'pending')
        self.assertEqual(suggested['proposal']['answer'],'한 개 있습니다.')
        approved=suggested['proposal']['approved']
        self.shop.edit(dict(approved,action='learn',answer=suggested['proposal']['answer'],
                            aliases=[*approved['aliases'],suggested['question']],expand=True))
        self.assertEqual(self.shop.ask(suggested['question'])['answer'],'한 개 있습니다.')
        self.shop.save(dict(self.values,sector='학원'),[],30)
        self.assertIsNone(self.shop.review()['rows'][0]['proposal'])

    def test_voice_warmup_invalidation(self):
        item=self.put('문서',[dict(question='보관함?',answer='오른쪽입니다. 이용 가능합니다.')])
        k=key('F1','오른쪽입니다.')
        self.assertIn(k,catalog(self.shop))
        update(self.shop,dict(action='remove',id=item['id']))
        self.assertNotIn(k,catalog(self.shop))
