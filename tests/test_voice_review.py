import base64
import unittest
from unittest.mock import patch
from fastapi import HTTPException
from portal import answerly_portal as app


class VoiceReviewTests(unittest.TestCase):
    profile = dict(sector='여행사', voice='F1', speed=1)
    sample = base64.b64encode(bytes(16000)).decode()

    def ask(self, *transcripts):
        with patch.object(app.speech, 'listen', side_effect=transcripts), \
             patch.object(app.speech, 'audio', return_value='prompt'):
            return app.voice_question(self.profile, [], self.sample)

    def test_stable(self):
        result = self.ask('잔금은 언제까지 내나요?', '잔금은 언제까지 내나요.')
        self.assertEqual(result, {'text': '잔금은 언제까지 내나요?'})

    def test_material_disagreement(self):
        for a,b in [('계약금','위약금'),('5월 4일','5월 14일'),('10%','20%'),('6만 원','7만 원')]:
            with self.subTest(a=a):
                result = self.ask(a+' 맞나요?', b+' 맞나요?')
                self.assertTrue(result['confirm'])
                self.assertNotIn('answer', result)
                self.assertEqual(result['text'], a+' 맞나요?')

    def test_exception(self):
        self.assertTrue(self.ask('이번만 예외로 승인해 주세요.')['confirm'])

    def test_empty(self):
        result = self.ask('')
        self.assertTrue(result['confirm'])
        self.assertEqual(result['text'], '')

    def test_invalid_pcm(self):
        with self.assertRaises(HTTPException):
            app.voice_question(self.profile, [], 'bad')

    def test_audio_outage_does_not_bypass_review(self):
        with patch.object(app.speech,'listen',return_value='예외 승인해 주세요.'), \
             patch.object(app.speech,'audio',side_effect=RuntimeError):
            result = app.voice_question(self.profile, [], self.sample)
            self.assertTrue(result['confirm'])
            self.assertEqual(result['audio'],'')
