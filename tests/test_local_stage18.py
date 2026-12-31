from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from scripts.start.local import local_dialogue, local_candidates, local_attributes, local_asr
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update


class DetailTests(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.shop=Shop(Path(tmp.name)/'shop.json','local')
        self.shop.save(dict(shop='연습',sector='음식점',first='처음',last='끝'),[],1)
        self.publish([('유아 의자가 있나요?', '유아용 의자 두 개가 준비되어 있습니다.'),
                      ('화장실 위치가 어디인가요?', '일층 복도 끝입니다.')])

    def publish(self,items):
        update(self.shop,dict(action='publish',kind='문서',title='이용 안내',
               entries=[dict(question=q,answer=a) for q,a in items]))

    def ask(self,q):
        return local_dialogue.ask(self.shop,q,'test')

    def test_detail_missing(self):
        for q in ('유아 의자는 무슨 색이에요?', '화장실에 콘센트가 있나요?'):
            result=self.ask(q)
            self.assertTrue(result['review'],result)
            self.assertNotIn('두 개',result['answer'])
            self.assertNotIn('복도',result['answer'])

    def test_owner_detail(self):
        self.publish([('유아 의자 색상이 뭔가요?', '흰색입니다.')])
        self.assertIn('흰색',self.ask('아기 의자는 무슨 색이에요?')['answer'])

    def test_independent(self):
        r=self.ask('화장실 위치가 어디인가요 그 다음 에 유아 의자는 무슨 색이에요?')
        self.assertIn('일층',r['answer'])
        self.assertNotIn('두 개',r['answer'])
        self.assertTrue(r['review'])

    def test_preserve_known(self):
        a='유아 의자가 있나요? 그리고 두 명 예약할게요'
        b='유아 의자가 있나요? 그리고 세 명 예약할게요'
        _,prompt=local_candidates.choose(self.shop,a,b)
        self.assertTrue(prompt)
        response=local_candidates.partial_prompt(self.shop,a,b,prompt)
        self.assertIn('두 개',response)
        self.assertIn('두 번째',response)
        self.assertNotIn('세 명',response)

    def test_incomplete(self):
        for text in ('화장실에 콘 가 있어요', '싱글룸의 욕 교가 있습니까'):
            self.assertTrue(local_candidates.choose(self.shop,'뭔가요',text)[1])
            self.assertTrue(local_asr.question(self.shop,text)[1])

    def test_attribute_evidence(self):
        self.assertFalse(local_attributes.supported('세탁기는 몇 대죠?', '지하에 있습니다.'))
        self.assertFalse(local_attributes.supported('테이블 재질이 뭔가요?', '세 개입니다.'))
        self.assertTrue(local_attributes.supported('의자 몇 개 있어요?', '두 개입니다.'))
        self.assertIsNone(local_attributes.subject('유아 의자 말고요'))

    def test_different_attributes(self):
        _,prompt=local_candidates.choose(self.shop,'유아 의자 색상이 뭔가요?', '유아 의자 수량이 뭔가요?')
        self.assertTrue(prompt)

    def test_retracted_part(self):
        msg='한 번 더 말씀해 주세요.'
        a='유아 의자가 있나요? 그리고 아니요 말고 세 명'
        b='유아 의자가 있나요? 그리고 네 명'
        self.assertEqual(local_candidates.partial_prompt(self.shop,a,b,msg),msg)
