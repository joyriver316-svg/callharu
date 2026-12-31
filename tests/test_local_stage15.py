"""Stage 15 safeguards for local registered material and voice."""
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
from scripts.start.local import local_voice as voice,local_experience
from scripts.start.local.local_materials import update
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_dialogue import ask


class Local15(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shop=Shop(Path(tmp.name)/'test.json','local')
        self.shop.save(dict(shop='연습',sector='음식점',first='처음',last='끝'),[],1)
        update(self.shop,dict(action='publish',kind='메뉴 및 가격표',title='식사',entries=[
            dict(product='쫄면',price=7000),dict(product='순두부',price=9000)]))
        update(self.shop,dict(action='publish',kind='문서',title='위치',entries=[
            dict(question='화장실 위치가 어디예요?',answer='정문 맞은편입니다.'),
            dict(question='유아 의자 있나요?',answer='두 개 있어요.')]))

    def test_last_price(self):
        for q in ['쫄면 가격, 아니 순두부 가격을 알려주세요','쫄면이 아니고 순두부 얼마죠','쫄면 가격, 정정합니다 순두부']:
            answer=ask(self.shop,q,1)['answer']
            self.assertIn('9,000',answer)
            self.assertNotIn('7,000',answer)
        self.assertNotIn('7,000',ask(self.shop,'쫄면 말고 비빔밥 가격',1)['answer'])

    def test_detail(self):
        r=ask(self.shop,'화장실에 비데가 있습니까?',1)
        self.assertTrue(r['review'])
        self.assertNotIn('정문',r['answer'])

    def test_combination(self):
        r=ask(self.shop,'쫄면 가격이 어떻게 되는지요? 문의 좀 할게요, 유아 의자 있어요? 화장실에 비데 있나요?',1)
        self.assertTrue(r['review'])
        self.assertIn('7,000',r['answer'])
        self.assertIn('두 개',r['answer'])
        self.assertEqual(len(r['unresolved']),1)

    def test_audio(self):
        text='기본 상담이 모두 끝나신 다음에는, 건너편 안내 데스크에 주차 등록을 부탁드립니다.'
        self.assertEqual(len(voice.sentences(text)),2)
        self.assertEqual(' '.join(voice.sentences(text)),text)
        self.assertEqual(voice.sentences('단품은 5,000원입니다.'),['단품은 5,000원입니다.'])
        self.assertIn('출차',local_experience.transcript('정산 후 출처해야 하나요','주차장'))
        self.assertNotIn('출차',local_experience.transcript('정산 후 출처해야 하나요','학원'))
