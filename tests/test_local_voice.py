import base64
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.start.local.local_voice import VoiceBank, sentences
from scripts.start.local.local_experience import clarification


class VoiceTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        self.calls=[]
        self.shop=SimpleNamespace(data={'values':dict(first='반갑습니다.',last='감사합니다.',voice='F1')},
                                  options={'주차':'무료입니다. 지하 1층입니다.'})
        self.audio=base64.b64encode(b'RIFF0000WAVE'+bytes(80)).decode()
        self.bank=VoiceBank(self.home,self.make)

    def make(self,text,voice):
        self.calls.append((text,voice))
        return self.audio

    def fill(self):
        self.bank.prepare(7,self.shop)
        end=time.monotonic()+5
        while self.bank.running and time.monotonic()<end:
            time.sleep(.02)
        self.assertFalse(self.bank.running)
        return self.bank.status(7)

    def test_persist_change_and_scope(self):
        self.assertEqual(self.fill(),dict(ready=4,total=4,done=True))
        self.assertIsNone(self.bank.read(8,'F1','무료입니다.'))
        self.calls.clear()
        self.bank=VoiceBank(self.home,self.make)
        self.fill()
        self.assertEqual(self.calls,[])
        self.shop.options['주차']='유료입니다. 지하 1층입니다.'
        self.fill()
        self.assertEqual(self.calls,[('유료입니다.','F1')])
        self.assertIsNone(self.bank.read(7,'F1','무료입니다.'))
        self.bank.store(7,'F1','등록하지 않은 문장',self.audio)
        self.assertIsNone(self.bank.read(7,'F1','등록하지 않은 문장'))
        self.shop.data['values']['voice']='M1'
        self.assertEqual(self.fill()['ready'],4)
        self.assertIsNone(self.bank.read(7,'F1','유료입니다.'))
        self.assertEqual(self.bank.read(7,'M1','유료입니다.'),self.audio)

    def test_retry_and_corruption(self):
        with patch.object(self.bank,'generate',side_effect=RuntimeError):
            self.assertEqual(self.fill()['ready'],0)
        self.fill()
        next(self.home.rglob('*.wav')).write_bytes(b'bad')
        self.calls.clear()
        self.assertEqual(self.fill()['ready'],4)
        self.assertEqual(len(self.calls),1)

    def test_parts_and_clarification(self):
        self.assertEqual(sentences('1.5시간입니다. 2층입니다.'),['1.5시간입니다.','2층입니다.'])
        self.assertEqual(len(sentences('안녕하세요. '*20)),8)
        self.assertTrue(clarification('교차 비용이 얼마인가요?'))
        self.assertFalse(clarification('주차 비용이 얼마인가요?'))
