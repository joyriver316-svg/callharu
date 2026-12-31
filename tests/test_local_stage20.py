import numpy as np
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.start.local import local_terms,local_relevance,local_stream,local_asr,local_dialogue
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update

class MultiVoiceTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shop=Shop(Path(tmp.name)/'shop.json','local')
        self.shop.save(dict(shop='달빛여관',sector='숙박업',first='시작',last='끝'),[],1)
        update(self.shop,dict(action='publish',kind='문서',title='안내',entries=[
            dict(question='세탁실은 어디에 있나요?',answer='일층 맞은편입니다.'),
            dict(question='조식은 어디에서 먹나요?',answer='일층 식당입니다.')]))

    def test_reschedule_inflections(self):
        from scripts.start.local.local_intents import _RULES
        from scripts.start.local.local_relevance import intent_checks
        key='예약 시간 변경'
        for verb in ('앞당겨','미뤄','늦춰'):
            q='예약시간을'+verb+'주세요'
            self.assertRegex(q,_RULES['음식점'][key])
            self.assertRegex(q,intent_checks()[key])

    def test_lost_item_order(self):
        from scripts.start.local.local_intents import _RULES
        rule=_RULES['음식점']['분실물 문의']
        for q in ('깜빡한가방찾으러갈게요','가방을깜빡했어요'):
            self.assertRegex(q,rule)
        self.assertNotRegex('예약시간을깜빡했어요',rule)

    def test_scoped(self):
        self.assertIn('달빛여관',self.shop.library.vocabulary)
        self.assertIn('세탁실',self.shop.library.vocabulary)
        self.assertNotIn('맞은편',self.shop.library.vocabulary)
        self.assertLessEqual(len(self.shop.library.vocabulary),40)

    def test_repair(self):
        self.assertTrue(local_terms.near('세탁실','세닥실'))
        self.assertFalse(local_terms.near('세탁실','세탁기'))
        self.assertIn('세탁실',local_asr.phonetic(self.shop,'세닥실 위치가 어디죠'))
        self.assertEqual(local_asr.phonetic(self.shop,'세닥실 2개 맞나요'),'세닥실 2개 맞나요')

    def test_boundaries(self):
        samples=np.ones(32000,dtype='<i2')*1000
        samples[13000:19000]=0
        text='세탁실은 어디죠 조식은 어디죠'
        self.assertIn('?',local_stream.pause_boundaries(text,samples.tobytes()))
        self.assertEqual(text,local_stream.pause_boundaries(text,bytes(64000)))
        self.assertEqual('세탁실 말고 조식',local_stream.pause_boundaries('세탁실 말고 조식',samples.tobytes()))

    def test_display(self):
        self.assertEqual(local_asr.display_text('어디죠 또 언제죠','어디죠 그리고 언제죠'),'어디죠 또 언제죠')
        self.assertEqual(local_asr.display_text('아기','아기 의자'),'아기 의자')

    def test_secondary(self):
        for q in ('세탁실에 자판기가 있나요','세탁실에 자동판매기 있어요','세탁실에 건조기가 있습니까'):
            r=local_dialogue.ask(self.shop,q,'test')
            self.assertTrue(r['review'],r)
            self.assertNotIn('맞은편',r['answer'])

    def test_classification(self):
        self.assertIn('세탁실 위치',local_relevance.weak_labels(self.shop.library,'빨래할곳이어디죠'))
        self.assertEqual(local_relevance.weak_labels(self.shop.library,'빨래할곳이어디죠취소'),{})
