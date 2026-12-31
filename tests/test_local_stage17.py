from unittest import TestCase
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update
from scripts.start.local.local_candidates import choose
from scripts.start.local import local_stream


class CandidateTests(TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.shop=Shop(Path(temp.name)/'shop.json','local')
        self.shop.save(dict(shop='연습',sector='숙박업',first='처음',last='끝'),[],1)
        update(self.shop,dict(action='publish',kind='문서',title='안내',entries=[
            dict(question='세탁실은 어디에 있나요?',answer='지하 일층입니다.'),
            dict(question='조식은 어디서 먹나요?',answer='입구 맞은편입니다.')]))

    def test_aligned(self):
        self.assertEqual(choose(self.shop,'세탁실은 어디에 있나요?','세 탁실은 어디에 있나요'),('세탁실은 어디에 있나요?',''))

    def test_sensitive(self):
        for a,b in [('숙박 2명','숙박 3명'),('예약 취소','예약 변경'),('체크인 내일','체크인 오늘'),
                    ('취소하면 안 되나요','취소하면 되나요? 아니요'),('5만원','6만원')]:
            self.assertTrue(choose(self.shop,a,b)[1])

    def test_cross_topic(self):
        self.assertTrue(choose(self.shop,'세탁실은 어디에 있나요?','조식은 어디서 먹나요?')[1])

    def test_owner_source(self):
        chosen,prompt=choose(self.shop,'채탁실은 어디에 있나요?','세탁실은 어디에 있나요?')
        self.assertFalse(prompt)
        self.assertIn('세탁실',chosen)

    def test_sequence(self):
        pool=local_stream.Streams()
        with patch.object(local_stream,'Session') as create:
            create.return_value.feed.return_value='중간'
            create.return_value.audio=bytes(6400)
            self.assertEqual(pool.accept((1,1),'숙박업',0,b'00',False)['partial'],'중간')
            with self.assertRaises(ValueError):
                pool.accept((2,1),'숙박업',1,b'',True)
            with patch.object(local_stream,'second',return_value='후보'):
                self.assertEqual(pool.accept((1,1),'숙박업',1,b'',True)['candidate'],'후보')
            with self.assertRaises(ValueError):
                pool.accept((1,1),'숙박업',1,b'',True)
