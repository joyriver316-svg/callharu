"""Development prompt editor integration with the real bank and no external speech traffic."""
import base64
import io
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from fastapi import HTTPException
from phone.kat import prompt_bank as bank, prompt_editor as editor, kat_phone
from phone.inbound import inbound_phone as phone, talk_calls
from voice.providers import openai_voice


class Editor(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        from pathlib import Path
        self.one = dict(id=17, greeting='어서 오세요.', profile={})
        self.two = dict(self.one, id=18)
        directory = {'0017': dict(project=17, name='가 매장'), '0018': dict(project=18, name='나 매장')}
        catalog = [(None, {phone.NOTICE}, 'common'), (self.one, {self.one['greeting']}, 'one'),
                   (self.two, {self.two['greeting']}, 'two')]
        for p in (patch.dict(os.environ, CALLHARU_PREPARED_AUDIO='1', CALLHARU_ENV='dev', CG_DB_NAME='callharu_dev'),
                  patch.object(bank,'root',return_value=Path(folder.name)),
                  patch.object(bank,'catalog',return_value=catalog),
                  patch.object(talk_calls,'directory',return_value=directory),
                  patch.object(kat_phone, 'project', side_effect=lambda pid: SimpleNamespace(
                      p=self.one if pid == 17 else self.two, quality_answers={})),
                  patch.object(talk_calls,'languages',return_value=['ko','en']),
                  patch.object(kat_phone,'announce',return_value=b'ko'*800),
                  patch.object(openai_voice,'interpret',return_value='Welcome.'),
                  patch.object(openai_voice,'speak',return_value=b'en'*800)):
            p.start()
            self.addCleanup(p.stop)
        self.assertTrue(bank.prepare(build=True))
        self.target = dict(scope='0017', language='en')

    def api(self, action='list', **values):
        return editor.execute(dict(self.target, action=action, **values), 'admin')

    def edit(self, row, action, **values):
        return self.api(action, line=row['line'], version=row['version'], **values)

    def test_preview_publish_restore_and_isolation(self):
        row = self.api()['rows'][0]
        self.assertEqual(row['text'], 'Welcome.')
        with patch.object(openai_voice,'interpret',side_effect=AssertionError), \
                patch.object(openai_voice,'speak',return_value=b'ab'*800) as speak:
            preview = self.edit(row, 'generate', text='Hello again.')
            speak.assert_called_once_with('Hello again.',language='en')
            self.assertEqual(self.api()['rows'][0]['draft']['text'], 'Hello again.')
            self.assertEqual(bank.playback(self.one['greeting'],'en',self.one),b'en'*800)
            wav = self.edit(preview, 'listen', track='draft')['wav']
            with wave.open(io.BytesIO(base64.b64decode(wav))) as player:
                self.assertEqual(player.getparams()[:3], (1,2,8000))
                self.assertEqual(player.readframes(800), b'ab'*800)
            applied = self.edit(preview, 'apply')
            self.assertTrue(applied['custom'])
            self.assertTrue(bank.prepare(build=True))
            self.assertEqual(bank.playback(self.one['greeting'],'en',self.one), b'ab'*800)
            self.assertEqual(bank.playback(self.two['greeting'],'en',self.two), b'en'*800)
            self.assertEqual(bank.playback(self.one['greeting'],'ko',self.one), b'ko'*800)
            with self.assertRaises(HTTPException) as stale:
                self.edit(preview,'apply')
            self.assertEqual(stale.exception.status_code,409)
            self.assertFalse(self.edit(applied,'restore')['custom'])
            self.assertEqual(bank.playback(self.one['greeting'],'en',self.one),b'en'*800)
            speak.assert_called_once()

    def test_common_edit_regenerate_cancel_and_errors(self):
        self.target = dict(scope='common', language='ko')
        row = self.api()['rows'][0]
        with patch.object(kat_phone,'announce',return_value=b'xy'*800):
            draft = self.edit(row, 'generate', text=row['text'])
            clean = self.edit(draft, 'discard')
            self.assertIsNone(clean['draft'])
            with self.assertRaises(HTTPException):
                self.edit(clean,'apply')
            active = self.edit(self.edit(clean,'generate',text='수정한 안내입니다.'),'apply')
            for project in (self.one,self.two):
                self.assertEqual(bank.playback(phone.NOTICE,'ko',project),b'xy'*800)
        with patch.object(kat_phone,'announce',side_effect=RuntimeError('failed')):
            with self.assertRaises(HTTPException):
                self.edit(active, 'generate', text='실패하는 수정')
        self.assertEqual(bank.playback(phone.NOTICE,'ko'),b'xy'*800)

    def test_untrusted_input_cannot_generate(self):
        row = self.api()['rows'][0]
        with patch.object(openai_voice,'speak',side_effect=AssertionError):
            for params in (dict(scope='../../'),dict(scope='0018'),dict(text='  '),
                           dict(language='fr'), dict(line='../fake'),dict(text='x'*501)):
                data = dict(line=row['line'],version=row['version'],text='Changed')
                data.update(params)
                with self.assertRaises(HTTPException):
                    self.api('generate', **data)
            with patch.dict(os.environ, CALLHARU_ENV='prod'):
                with self.assertRaises(HTTPException):
                    self.api()

    def full_catalog(self, scope='0017'):
        from phone.kat import interpretation
        talk_calls.languages.return_value = ['ko', *interpretation.LANGS]
        self.assertTrue(bank.prepare(build=True))
        self.target.update(scope=scope, language='ko')
        openai_voice.speak.reset_mock()
        openai_voice.interpret.reset_mock()
        kat_phone.announce.reset_mock()
        return self.api()['rows'][0]

    def finished(self):
        import time
        for _ in range(300):
            row = self.api()['rows'][0]
            if not row['batch']['running']:
                return row
            time.sleep(.01)
        self.fail('unfinished batch')

    def test_all_locales_require_separate_review(self):
        row = self.full_catalog()
        changed = '오늘은 저녁 여덟 시에 닫습니다.'
        self.edit(row, 'batch', text=changed, groupVersion=row['groupVersion'])
        ko = self.finished()
        self.assertEqual(ko['draft']['text'], changed)
        self.assertEqual(set(ko['batch']['states'].values()), {'ready'})
        self.assertEqual(len(ko['batch']['states']), 7)
        kat_phone.announce.assert_called_once_with(changed)
        self.assertCountEqual([c.args for c in openai_voice.interpret.call_args_list],
                              [(changed,'Korean',talk_calls.LANGUAGES[l]) for l in talk_calls.languages()[1:]])
        self.assertEqual(openai_voice.speak.call_count, 6)
        self.target['language'] = 'ja'
        ja = self.api()['rows'][0]
        self.assertEqual(ja['batch']['text'],changed)
        self.assertFalse(ja['custom'])
        with self.assertRaises(HTTPException):
            self.edit(ja,'apply')
        fixed = self.edit(ja,'generate',text='夜八時に閉店いたします。')
        with self.assertRaises(HTTPException):
            self.edit(fixed,'apply',reviewed=ja['version'])
        active = self.edit(fixed,'apply',reviewed=fixed['version'])
        self.assertEqual(active['text'],'夜八時に閉店いたします。')
        self.assertEqual(active['batch']['states']['ja'],'applied')
        self.assertEqual(active['batch']['states']['ko'],'ready')
        self.assertFalse(self.api(language='ko')['rows'][0]['custom'])
        self.assertFalse(self.api(scope='0018')['rows'][0]['batch'])
        self.assertTrue(bank.prepare(build=True))
        self.assertEqual(self.api()['rows'][0]['batch']['states']['ja'],'applied')

    def test_translated_greeting_keeps_the_store_name_distinct_from_callharu(self):
        from phone.kat import prompt_batch, interpretation
        project = dict(company='하루헤어 강남점')
        original = '안녕하세요. 하루헤어 강남점입니다.'
        with patch.object(openai_voice, 'interpret', return_value='Welcome to [[SHOP_NAME]].') as provider:
            for i, lang in enumerate(interpretation.LANGS):
                text = prompt_batch.translate(original, project, lang)
                self.assertIn(interpretation.NAMES['9801'].split('|')[i], text)
                self.assertNotIn('하루헤어', provider.call_args.args[0])
                self.assertNotIn('[[SHOP_NAME]]', text)
        with patch.object(openai_voice, 'interpret', return_value='Welcome to Callharu.'):
            with self.assertRaises(ValueError):
                prompt_batch.translate(original, project, 'en')

    def test_thai_translation_uses_one_spoken_ending_and_explicit_hours(self):
        from phone.kat import prompt_batch
        openai_voice.interpret.return_value = 'สวัสดีครับ/ค่ะ เปิด 10:00 น. ถึง 20:30 น.'
        self.assertEqual(prompt_batch.translate('안녕하세요', None, 'th'),
                         'สวัสดีค่ะ เปิด สิบนาฬิกา ถึง ยี่สิบนาฬิกาสามสิบนาที')

    def test_retry_only_failed_target(self):
        row = self.full_catalog('common')
        def translate(text, source, target):
            if target == talk_calls.LANGUAGES['th']:
                raise RuntimeError('translation unavailable')
            return 'Translation'
        with patch.object(openai_voice,'interpret',side_effect=translate):
            self.edit(row,'batch',text='다시 말씀해 주세요.',groupVersion=row['groupVersion'])
            initial = self.finished()
        self.assertEqual(initial['batch']['states']['th'],'failed')
        self.assertEqual(list(initial['batch']['states'].values()).count('ready'),6)
        self.assertIsNone(self.api(language='th')['rows'][0]['draft'])
        self.edit(initial,'retry',batchId=initial['batch']['id'])
        done=self.finished()
        self.assertEqual(set(done['batch']['states'].values()),{'ready'})
        openai_voice.interpret.assert_called_once_with('다시 말씀해 주세요.', 'Korean',talk_calls.LANGUAGES['th'])
        self.assertEqual(openai_voice.speak.call_count,6)
        self.assertFalse(done['custom'])

    def test_stale_batch_cannot_replace_another_language_draft(self):
        row = self.full_catalog()
        ja = self.api(language='ja')['rows'][0]
        self.edit(ja, 'generate', language='ja', text='日本語の修正')
        with self.assertRaises(HTTPException) as conflict:
            self.edit(row,'batch',text='수정',groupVersion=row['groupVersion'])
        self.assertEqual(conflict.exception.status_code,409)
        with self.assertRaises(HTTPException):
            self.edit(row,'batch',text=' ',groupVersion=row['groupVersion'])
        self.assertEqual(self.api(language='ja')['rows'][0]['draft']['text'], '日本語の修正')
        openai_voice.interpret.assert_not_called()

    def test_center_restricts_reads_and_writes_and_returns_wav(self):
        from fastapi import FastAPI
        from quality import auth, releases
        app = FastAPI()
        releases.install(app)
        post = next(r.endpoint for r in app.routes if r.path == '/quality/prompts')
        for actor, host in [('staff', auth.DEV), ('admin', auth.LOCAL)]:
            with patch.object(auth, 'current', return_value=(actor,SimpleNamespace(host=host))), \
                    patch.object(releases, 'query', side_effect=AssertionError):
                with self.assertRaises(HTTPException) as denied:
                    post(None, dict(action='list', **self.target))
                self.assertEqual(denied.exception.status_code,403)
        def query(action, name, body):
            self.assertEqual((action,name), ('prompts','admin'))
            return editor.execute(body,name)
        with patch.object(auth, 'current', return_value=('admin',SimpleNamespace(host=auth.DEV))), \
                patch.object(releases, 'query', side_effect=query):
            row = post(None, dict(action='list',**self.target))['rows'][0]
            response = post(None, dict(action='listen',line=row['line'],version=row['version'],
                                       track='current',**self.target))
            self.assertEqual(response.media_type, 'audio/wav')
            self.assertTrue(response.body.startswith(b'RIFF'))
