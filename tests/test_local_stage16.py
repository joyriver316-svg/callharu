import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from scripts.start.local.local_learning import Shop
from scripts.start.local.local_materials import update
from scripts.start.local.local_dialogue import ask
from scripts.start.local.local_voice import VoiceBank,sentences
from scripts.start.local.local_asr import question,SOFT


class Stage16(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.shop=Shop(self.root/'store.json','local')
        self.shop.save(dict(shop='연습',sector='숙박업',first='처음',last='끝'),[],1)
        update(self.shop,dict(action='publish',kind='문서',title='안내',entries=[
            dict(question='세탁실 위치가 어디예요?',answer='지하 2층입니다.'),
            dict(question='이불 추가로 받을 수 있나요?',answer='프런트에 말씀하세요.'),
            dict(question='객실 드라이기 있나요?',answer='서랍에 비치돼 있습니다.')]))

    def test_floor_and_quantity(self):
        r=ask(self.shop,'세탁실은 몇 층인가요? 이불 하나 더 받을 수 있나요?',1)
        self.assertFalse(r['review'])
        self.assertIn('지하 2층',r['answer'])
        self.assertIn('프런트',r['answer'])

    def test_soft(self):
        s='객실 드라이키 있나요'
        text,warning=question(self.shop,s,True,'객실 드라이기 있나요',SOFT)
        self.assertEqual(text,'객실 드라이기 있나요')
        self.assertFalse(warning)
        self.assertTrue(question(self.shop,s,True,'객실 드라이기 있나요','주의')[1])
        self.assertTrue(question(self.shop,s,True,'세탁실은 어디죠',SOFT)[1])

    def test_value_conflict(self):
        self.assertIn('숫자',question(self.shop,'3명',True,'2명',SOFT)[1])
        self.assertTrue(question(self.shop,'예약 취소',True,'예약 변경',SOFT)[1])

    def test_recover_known(self):
        _,prompt=question(self.shop,'세탁실 어디죠? 주차 가능해요?',True,'세탁실 어디죠? 아침 식사 되나요?',SOFT)
        self.assertIn('지하 2층',prompt)
        self.assertIn('2번째',prompt)

    def test_voice(self):
        voice=VoiceBank(self.root,None)
        started,go=Event(),Event()
        calls=[]
        def gen(text,voice):
            started.set()
            calls.append(text)
            go.wait(3)
            return 'audio'
        with ThreadPoolExecutor(2) as pool:
            first=pool.submit(voice.render,1,'speech','M1',gen)
            self.assertTrue(started.wait(2))
            from unittest.mock import patch
            from concurrent.futures import Future
            original=Future.result
            def result(job,timeout=None):
                go.set()
                return original(job,timeout)
            with patch.object(Future,'result',result):
                self.assertEqual(voice.render(1,'speech','M1',gen),'audio')
            self.assertEqual(first.result(),'audio')
        self.assertEqual(calls,['speech'])
        self.assertFalse(voice.pending)
        self.assertEqual(sentences('총 16,000원입니다.'),['총 16,000원입니다.'])
