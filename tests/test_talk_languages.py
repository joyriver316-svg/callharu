"""TALK device language, KAT and the live Korean policy turn, without external API traffic."""
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch, call
from fastapi import HTTPException

from phone.kat import kat_phone as kat
from phone.inbound import talk_calls as calls, inbound_phone as phone
from voice.providers import openai_voice as voice

LOCALES = ['ko', 'en', 'ja', 'zh-Hans', 'zh-Hant', 'vi', 'th']


def telephone(locale):
    call = object.__new__(kat.Call)
    call.language = locale
    call.app = SimpleNamespace(state=SimpleNamespace())
    call.project = SimpleNamespace(p=dict(category='미용실', greeting='안녕하세요. 테스트 매장입니다.'))
    return call


class Multilingual(unittest.TestCase):
    def test_chat_and_voice_use_the_korean_consultation(self):
        for locale in LOCALES:
            with self.subTest(locale=locale), patch.object(kat,'cloud',return_value=True), \
                    patch('service.quality_release.simulate_turn',return_value=('22,000원입니다.', '정책')) as engine, \
                    patch.object(voice,'interpret',side_effect=['가격은요?', 'translated [[PRICE_0]]']) as translate:
                shop=object()
                question='가격은요?' if locale=='ko' else 'localized question'
                result=calls.consultation(shop,question,locale)
                engine.assert_called_once_with(shop,'가격은요?',True)
                self.assertEqual(result,('22,000원입니다.' if locale=='ko' else 'translated 22,000'+calls.WON_UNITS[locale],'정책'))
                target=calls.LANGUAGES[locale]
                self.assertEqual(translate.call_args_list,[] if locale=='ko' else [
                    call(question,target,'Korean'),call('[[PRICE_0]]입니다.','Korean',target,keep_prices=True)])

    def test_prices_are_restored_by_identity_and_missing_amounts_rejected(self):
        with patch.object(voice,'interpret',side_effect=['[[PRICE_1]]・[[PRICE_0]]','22,000円']):
            self.assertEqual(calls.translate_reply('22,000원, 65000원','ja'),'65000ウォン・22,000ウォン')
            with self.assertRaises(ValueError):
                calls.translate_reply('22,000원','ja')

    def test_translation_failure_does_not_return_a_sample_or_korean_reply(self):
        for replies in [[RuntimeError()],['얼마예요?',RuntimeError()]]:
            with patch.object(kat,'cloud',return_value=False), \
                    patch('service.quality_release.simulate_turn',return_value=('22,000원입니다.', '정책')) as engine, \
                    patch.object(voice,'interpret',side_effect=replies), self.assertRaises(HTTPException) as error:
                calls.consultation(object(),'How much?', 'en')
            self.assertEqual(error.exception.status_code,503)
            self.assertEqual(engine.call_count,len(replies)-1)

    def test_all_requested_locales(self):
        with patch.dict(os.environ, CALLHARU_TALK_LANGUAGES=','.join(LOCALES + ['en','unknown']), OPENAI_API_KEY='test'):
            self.assertEqual(calls.languages(), LOCALES)

    def test_both_chinese_variants_and_each_turn(self):
        for locale in LOCALES[1:]:
            with self.subTest(locale=locale), patch.object(voice, 'transcribe', return_value='audio question') as listen, \
                    patch.object(voice, 'interpret', side_effect=['localized welcome','가격이 얼마예요?','localized price']) as translate, \
                    patch.object(voice, 'speak',return_value=b'pcm') as speak, \
                    patch.object(phone, 'respond',return_value='커트는 22,000원입니다.') as respond:
                target=calls.LANGUAGES[locale]
                call=telephone(locale)
                hello=call.project.p['greeting']+' '+phone.NOTICE
                self.assertEqual(call.voice(hello),b'pcm')
                translate.assert_called_with(hello,'Korean',target)
                speak.assert_called_with('localized welcome',language=locale)
                row={}
                reply=call.answer(b'audio',row)
                listen.assert_called_once_with(b'audio',language=locale.split('-')[0])
                translate.assert_called_with('audio question',target,'Korean')
                respond.assert_called_once_with(call.project,b'audio',row,heard='가격이 얼마예요?')
                self.assertEqual(call.voice(reply),b'pcm')
                translate.assert_called_with(reply,'Korean',target)
                speak.assert_called_with('localized price',language=locale)

    def test_instructions_carry_spoken_locale(self):
        with patch.object(voice,'ask',return_value=bytes(960)) as ask, patch.dict(os.environ, CG_OPENAI_TTS='gpt-4o-mini-tts'):
            for locale,expected in [('en','English'),('ja','Japanese'),('zh-Hans','Mandarin'),
                                    ('zh-Hant','Taiwan'),('vi','Vietnamese'),('th','Thai')]:
                self.assertEqual(len(voice.speak('test',language=locale)),320)
                self.assertIn(expected,json.loads(ask.call_args.args[1])['instructions'])
            voice.speak('기존 발신')
            self.assertNotIn('instructions',json.loads(ask.call_args.args[1]))

    def test_unavailable_recognition_uses_retry_not_a_korean_answer(self):
        call=telephone('vi')
        with patch.object(voice,'transcribe',side_effect=RuntimeError('provider unavailable')), \
                patch.object(voice,'interpret') as translate:
            row={}
            self.assertIn('다시 말씀',call.answer(b'audio',row))
            self.assertEqual(row['text'],'[미인식]')
            translate.assert_not_called()

    def test_no_locale_bleed_on_unprepared_calls(self):
        with patch.object(kat,'cloud',return_value=True), patch.object(kat,'speak',return_value=b'ko') as korean, \
                patch.object(voice,'speak',return_value=b'en'), patch.object(voice,'interpret',return_value='Hello'):
            self.assertEqual(telephone('en').voice('안녕하세요'),b'en')
            self.assertEqual(telephone('ko').voice('안녕하세요'),b'ko')
            korean.assert_called_once_with('안녕하세요')
