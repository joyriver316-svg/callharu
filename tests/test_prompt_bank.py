"""Exercise the production registration, lookup, and call paths without speech APIs."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from phone.kat import prompt_bank as bank, kat_phone as kat, kat_gate, interpretation
from phone.inbound import demo_shops, inbound_phone as phone, talk_calls
from voice.providers import openai_voice
from tests.test_talk_languages import telephone, LOCALES


class Bank(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for mock in (patch.dict(os.environ, CALLHARU_PREPARED_AUDIO='1'),
                     patch.object(bank, 'root', return_value=Path(folder.name)),
                     patch.object(bank, 'catalog', side_effect=self.catalog),
                     patch.object(talk_calls, 'languages', return_value=LOCALES)):
            mock.start()
            self.addCleanup(mock.stop)
        self.project = dict(id=13, greeting='테스트 매장입니다.', revision=1, profile={})
        self.call = SimpleNamespace(p=self.project)
        self.answer = '오늘은 쉽니다.'
        self.store = {self.answer, self.project['greeting']}

    def catalog(self):
        yield None, bank.common(), bank.digest(sorted(bank.common()))
        yield self.project, self.store, bank.stamp(self.call)

    def register(self, count=None):
        with patch.object(kat, 'announce', return_value=b'ko') as ko, \
                patch.object(openai_voice, 'interpret', side_effect=lambda t, *_: t), \
                patch.object(openai_voice, 'speak', side_effect=lambda t, language: language.encode().ljust(8)) as tts:
            self.assertTrue(bank.prepare(build=True))
            if count is not None:
                self.assertEqual(count, tts.call_count + ko.call_count)

    def test_reuse_and_language_isolation(self):
        self.register()
        self.register(0)
        with patch.object(openai_voice, 'ask', side_effect=AssertionError), \
                patch.object(kat, 'speak', side_effect=AssertionError):
            for locale in LOCALES:
                self.assertTrue(bank.ready(self.call, locale))
                call = telephone(locale)
                call.project = self.call
                pcm = b'ko' if locale == 'ko' else locale.encode().ljust(8)
                for kind in (phone.RECORDED, phone.WRITTEN):
                    text = f"{self.project['greeting']} {kind} {phone.NOTICE}"
                    self.assertEqual(call.voice(text), bytes(1600).join([pcm] * 3))
                self.assertEqual(call.voice(self.answer), pcm)
                self.assertEqual(call.voice(phone.RETRY), pcm)
                self.assertEqual(bank.playback(kat_gate.TEXT['talk_busy'], locale), pcm)
            with self.assertRaises(interpretation.SpeechUnavailable):
                bank.playback(self.answer, 'ja', dict(id=14))
            self.assertIsNone(bank.playback('임의의 동적 답변', 'ja', self.project))

    def test_demo_times_and_addresses_match_the_store(self):
        with patch.object(demo_shops, 'development', return_value=True), \
                patch.object(openai_voice, 'ask', side_effect=AssertionError):
            for store in demo_shops.STORES:
                project = dict(projectName=demo_shops.PREFIX + store[0], company=store[1])
                hours, address = demo_shops.facts(store)[:2]
                for lang in LOCALES[1:]:
                    for fact in (hours, address):
                        text = '네. 적용 기준을 안내드립니다. ' + fact
                        translated, _ = interpretation.localized(text, lang, project)
                        self.assertNotRegex(translated, '[가-힣]')
                        if fact == address:
                            self.assertIn(store[3].split()[-1], translated)
                            self.assertIn(interpretation.NAMES[store[0]].split('|')[interpretation.LANGS.index(lang)], translated)
            self.assertIn('mười giờ sáng', interpretation.opening_hours('10:00', '20:00', 'vi'))
            self.assertIn('tám giờ tối', interpretation.opening_hours('10:00', '20:00', 'vi'))
            self.assertIn('nine thirty p.m.', interpretation.opening_hours('11:30', '21:30', 'en'))
            self.assertIn('twenty-four', interpretation.opening_hours('00:00', '24:00', 'en'))

    def test_stale_or_broken_audio_does_not_invoke_a_provider(self):
        self.register()
        key = bank.clip_id('en',self.answer,self.project)
        (bank.root() / (key + '.pcm')).write_bytes(b'x')
        self.assertFalse(bank.ready(self.call, 'en'))
        with self.assertRaises(interpretation.SpeechUnavailable):
            bank.playback(self.answer, 'en', self.project)
        self.register(1)
        self.store.remove(self.project['greeting'])
        self.project.update(greeting='다른 인사말입니다.', revision=2)
        self.store.add(self.project['greeting'])
        self.assertFalse(bank.ready(self.call, 'en'))
        with self.assertRaises(interpretation.SpeechUnavailable):
            bank.playback(self.project['greeting'], 'en', self.project)
        self.register(7)
        self.assertTrue(bank.ready(self.call, 'en'))
