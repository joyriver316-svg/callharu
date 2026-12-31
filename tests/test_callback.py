"""The trial call by industry: its prompt, the language model, the call and what is kept (docs/callback/design.md)."""
import asyncio
import json
import os
import struct
import tempfile
import unittest
import wave
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from core.calls import callback as cb
from app import callharu_portal as p
from app.tools import kat_test
from app.customers import lead_alerts
from tests.test_members import Browser

KAT = {'CG_KAT_API_KEY': 'k', 'CG_KAT_SENDER': '07052776402', 'CG_KAT_STREAM_URL': 'wss://tel.test/phone/stream',
       'CG_KAT_GROUP': '7', 'CG_CALL_ALLOW': '010-5555-0001, 01055550002', 'SILICONFLOW_API_KEY': 'sk-test'}
MONDAY = datetime(2026, 12, 28, 17, 50, tzinfo=cb.SEOUL)


class Answered:
    """Stands in for http.client.HTTPSConnection: remembers what was asked and answers as told."""
    asked, status, content, error = [], 200, '네, 가능합니다.', None

    def __init__(self, host, timeout=None):
        self.host, self.timeout = host, timeout

    def request(self, method, path, body, headers):
        if Answered.error:
            raise Answered.error
        Answered.asked.append((self.host, path, json.loads(body), headers, self.timeout))

    def getresponse(self):
        outer = self

        class Response:
            status = Answered.status

            def read(self):
                return json.dumps({'choices': [{'message': {'content': Answered.content}}]}).encode()
        return Response()

    def close(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        Answered.asked, Answered.status, Answered.content, Answered.error = [], 200, '네, 가능합니다.', None
        for patcher in (patch.dict(os.environ, KAT), patch.object(cb.http.client, 'HTTPSConnection', Answered),
                        patch.dict(cb.talks, clear=True)):
            patcher.start()
            self.addCleanup(patcher.stop)


class Prompt(Base):
    def test_every_industry_of_the_page_has_its_prompt(self):
        parts = cb.read()
        for name, code in cb.SECTORS.items():
            with self.subTest(name=name):
                self.assertIn(code, parts['sectors'])
                self.assertIn(name, parts['today'])
                prompt, greeting, silence = cb.compose(name, '0001', MONDAY)
                self.assertNotRegex(prompt, r'\{[^}]*\}')        # every variable was filled in
                self.assertTrue(greeting.startswith('안녕하세요'))
                self.assertTrue(silence)

    def test_three_parts_in_order_with_the_time_of_the_call(self):
        prompt, greeting, _ = cb.compose('미용실', '1234', MONDAY)
        places = [prompt.index(mark) for mark in ('# 역할', '# 업종 정보: 미용실', '# 변동 정보 (기준 시각:', '# 변동 정보 사용 규칙')]
        self.assertEqual(places, sorted(places))
        self.assertIn('현재 일시: 2026년 12월 28일 월요일 오후 5시 50분', prompt)
        self.assertIn('고객 전화번호 뒤 4자리: 1234', prompt)
        self.assertIn('미용실 업종을 선택하고', prompt)
        self.assertIn('예약 가능: 내일 오전 11시 지민', prompt)
        self.assertNotIn('# 업종 정보: 네일아트', prompt)
        self.assertIn('하루헤어', greeting)

    def test_the_clock_reads_like_speech(self):
        self.assertEqual(cb.clock(datetime(2026, 1, 3, 0, 0)), '2026년 1월 3일 토요일 오전 12시')
        self.assertEqual(cb.clock(datetime(2026, 1, 4, 12, 5)), '2026년 1월 4일 일요일 오후 12시 5분')

    def test_an_industry_that_is_not_open_is_refused(self):
        for name in ('필라테스·헬스', 'fitness', '', '미용실 '):
            with self.assertRaises(HTTPException) as refused:
                cb.compose(name, '0001')
            self.assertEqual(refused.exception.status_code, 422)


class Model(Base):
    def test_asks_siliconflow_with_the_agreed_settings(self):
        self.assertEqual(cb.reply([dict(role='user', content='내일 돼요?')]), '네, 가능합니다.')
        host, path, body, headers, timeout = Answered.asked[0]
        self.assertEqual((host, path, timeout), ('api.siliconflow.com', '/v1/chat/completions', 5))
        self.assertEqual(headers['Authorization'], 'Bearer sk-test')
        self.assertEqual({k: body[k] for k in ('model', 'enable_thinking', 'temperature', 'top_p', 'top_k', 'min_p',
                                              'frequency_penalty', 'max_tokens', 'stream')},
                         dict(model='Qwen/Qwen3-8B', enable_thinking=False, temperature=0.6, top_p=0.95, top_k=20, min_p=0,
                              frequency_penalty=0, max_tokens=160, stream=False))

    def test_the_answer_is_made_fit_to_read_aloud(self):
        Answered.content = '<think>가격을 묻는다</think>\n**여성 컷**은 이만 오천 원입니다.\n\n예약 도와드릴까요?'
        self.assertEqual(cb.reply([]), '여성 컷은 이만 오천 원입니다. 예약 도와드릴까요?')

    def test_no_answer_is_unavailable(self):
        for change in (dict(status=500), dict(content=''), dict(content='<think>끝나지 않은 생각'), dict(error=TimeoutError())):
            with self.subTest(change=change):
                for name, value in change.items():
                    setattr(Answered, name, value)
                with self.assertRaises(cb.Unavailable):
                    cb.reply([])
                Answered.status, Answered.content, Answered.error = 200, '네.', None
        with patch.dict(os.environ, SILICONFLOW_API_KEY=''), self.assertRaises(cb.Unavailable):
            cb.reply([])

    def test_a_conversation_remembers_its_turns(self):
        talk = cb.Talk('음식점', '0001', MONDAY)
        talk.heard('오늘 저녁 일곱 시에 네 명 돼요?')
        Answered.content = '성함을 알려 주시겠어요?'
        talk.heard('네 예약할게요')
        sent = Answered.asked[-1][2]['messages']
        self.assertEqual([m['role'] for m in sent], ['system', 'assistant', 'user', 'assistant', 'user'])
        self.assertEqual(sent[0]['content'], talk.prompt)
        self.assertEqual(sent[1]['content'], talk.greeting)
        self.assertEqual(sent[2]['content'], '오늘 저녁 일곱 시에 네 명 돼요?')
        self.assertEqual([t['role'] for t in talk.turns], ['haru', 'guest', 'haru', 'guest', 'haru'])

    def test_words_the_model_did_not_answer_are_not_sent_again(self):
        talk = cb.Talk('병원', '0001', MONDAY)
        Answered.status = 503
        with self.assertRaises(cb.Unavailable):
            talk.heard('토요일에 진료해요?')
        self.assertEqual(len(talk.messages), 2)
        self.assertEqual(talk.turns[-1], dict(role='guest', text='토요일에 진료해요?'))   # the page still shows them

    def test_conversations_are_apart(self):
        one, two = cb.Talk('미용실', '0001', MONDAY), cb.Talk('주차장', '0002', MONDAY)
        one.heard('커트 얼마예요?')
        self.assertEqual(len(two.messages), 2)
        self.assertNotEqual(one.token, two.token)


class Web(Base):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder, self.placed = Path(folder.name), []

        def kat(method, path, body=None, headers=None):
            self.placed.append((method, path, body))
            return dict(callId='3f0c6c9e-6a1e-4b8e-9d0a-2b1f7c6e1a10', status=self.status)
        self.status, self.texts = 'queued', []

        def text(number, body):
            self.texts.append((number, body))
            return 'sent'
        for patcher in (patch.dict(cb.codes, clear=True), patch.dict(cb.passes, clear=True),
                        patch.dict(cb.store_sms.PROVIDERS, kat=text)):
            patcher.start()
            self.addCleanup(patcher.stop)
        for patcher in (patch.object(p, 'DB', self.folder / 'callback.sqlite'), patch.object(cb, 'AUDIO', self.folder / 'audio'),
                        patch.object(kat_test, 'ask', kat), patch.dict(os.environ, CALLHARU_API_TEST='1')):
            patcher.start()
            self.addCleanup(patcher.stop)
        with p.database() as db:
            db.executescript(p.SCHEMA + lead_alerts.SCHEMA)
        self.web = Browser()

    def ring(self, **change):
        """Ask for the call. Unless the test says otherwise, the number was proved already."""
        asked = dict(dict(sector='미용실', phone='010-5555-0001', consent=True), **change)
        if 'pass' not in asked and 'code' not in asked:
            cb.passes['proved'] = (cb.store_sms.digits(str(asked.get('phone'))), cb.time.time() + 60)
            asked['pass'] = 'proved'
        return self.web('POST', '/api/callback', asked)

    def code(self, **change):
        return self.web('POST', '/api/callback/code', dict(dict(phone='010-5555-0001', consent=True), **change))

    def test_the_page_is_told_what_this_server_offers(self):
        with patch.dict(os.environ, dict(NAVER_CLOVA_CLIENT_ID='id', NAVER_CLOVA_CLIENT_SECRET='secret')):
            self.assertEqual(self.web('GET', '/api/callback'), (200, dict(phone=True, mic=True, engines=dict(api=True, own=True, llm=False), models=dict(sllm=True, llm=False))))
        with patch.dict(os.environ, dict(NAVER_CLOVA_CLIENT_ID='', NAVER_CLOVA_CLIENT_SECRET='')), patch.object(cb, 'CALLS', False):
            self.assertEqual(self.web('GET', '/api/callback'), (200, dict(phone=False, mic=True, engines=dict(api=False, own=True, llm=False), models=dict(sllm=True, llm=False))))

    def test_the_answering_model_is_chosen_per_conversation(self):
        with patch.dict(os.environ, OPENAI_API_KEY='sk-openai'):
            made = self.web('POST', '/api/callback', dict(sector='미용실', via='mic', model='llm', engine='llm', consent=True))[1]
            talk = cb.find(made['id'])
            self.assertEqual((talk.model, talk.engine), ('llm', 'llm'))
            self.assertEqual(talk.heard('내일 돼요?'), '네, 가능합니다.')
            host, path, body, headers, _ = Answered.asked[-1]
            self.assertEqual((host, path, body['model'], headers['Authorization']), ('api.openai.com', '/v1/chat/completions', 'gpt-4o-mini', 'Bearer sk-openai'))
            self.assertNotIn('enable_thinking', body)      # SiliconFlow's own settings stay with it
            self.assertEqual(body['messages'][0]['content'], talk.prompt)
            self.assertEqual(cb.find(self.web('POST', '/api/callback', dict(sector='미용실', via='mic', consent=True))[1]['id']).model, 'sllm')
        self.assertEqual(self.web('POST', '/api/callback', dict(sector='미용실', via='mic', model='llm', consent=True))[0], 422)   # no key for it
        with patch.dict(os.environ, SILICONFLOW_API_KEY='', OPENAI_API_KEY='sk-openai'):
            self.assertEqual((cb.model(), cb.ready()), ('llm', True))      # the one this server has

    def test_the_microphone_way_calls_nobody(self):
        status, made = self.web('POST', '/api/callback', dict(sector='미용실', via='mic', engine='own', consent=True))
        self.assertEqual((status, self.placed), (200, []))
        talk = cb.find(made['id'])
        self.assertEqual((talk.phone, talk.state, talk.engine), (cb.MIC, 'calling', 'own'))
        self.assertEqual(self.web('GET', '/api/callback/' + made['id'])[1]['state'], 'calling')
        self.assertEqual(self.web('POST', '/api/callback', dict(sector='미용실', via='mic'))[0], 422)   # consent: it is recorded
        with patch.dict(os.environ, dict(NAVER_CLOVA_CLIENT_ID='', NAVER_CLOVA_CLIENT_SECRET='')):
            self.assertEqual(self.web('POST', '/api/callback', dict(sector='미용실', via='mic', engine='api', consent=True))[0], 422)

    def test_a_call_carries_the_speech_that_was_chosen(self):
        with patch.dict(os.environ, dict(NAVER_CLOVA_CLIENT_ID='id', NAVER_CLOVA_CLIENT_SECRET='secret')):
            self.assertEqual(cb.find(self.ring()[1]['id']).engine, 'api')
            cb.talks.clear()
            self.assertEqual(cb.find(self.ring(engine='own')[1]['id']).engine, 'own')

    def test_a_listed_number_is_called(self):
        status, made = self.ring()
        self.assertEqual((status, made['seconds']), (200, 180))
        method, path, body = self.placed[0]
        self.assertEqual((method, path), ('POST', '/group/7/media-stream/calls'))
        self.assertEqual({k: body[k] for k in ('from', 'to', 'streamUrl', 'timeLimit')},
                         {'from': '07052776402', 'to': '01055550001', 'streamUrl': 'wss://tel.test/phone/stream', 'timeLimit': 180})
        self.assertEqual(body['metadata'], dict(purpose='callback', cb=made['id']))
        status, seen = self.web('GET', '/api/callback/' + made['id'])
        self.assertEqual((status, seen['state'], seen['sector']), (200, 'calling', '미용실'))

    def test_any_other_number_is_told_and_not_called(self):
        status, answer = self.ring(phone='01099990000')
        self.assertEqual((status, answer['detail']), (403, '지금은 등록된 번호만 체험 전화를 받을 수 있습니다.'))
        self.assertEqual(self.placed, [])

    def test_what_is_wrong_is_not_called(self):
        for change, code in ((dict(consent=False), 422), (dict(phone='0212345678'), 422), (dict(sector='부동산'), 422)):
            with self.subTest(change=change):
                self.assertEqual(self.ring(**change)[0], code)
        with patch.dict(os.environ, SILICONFLOW_API_KEY=''):
            self.assertEqual(self.ring()[0], 503)
        with patch.dict(os.environ, CG_CALL_ALLOW=''):
            self.assertEqual(self.ring()[0], 403)
        self.assertEqual(self.placed, [])

    def test_a_star_opens_the_call_to_any_mobile_number(self):
        self.assertEqual(self.ring(phone='01077770000')[0], 403)
        with patch.dict(os.environ, CG_CALL_ALLOW='*'):
            self.assertEqual(self.ring(phone='01077770000')[0], 200)
            self.assertEqual(self.ring(phone='0212345678')[0], 422)      # still mobile numbers only
        self.assertEqual(len(self.placed), 1)

    def test_the_call_waits_for_the_code_texted_to_the_number(self):
        self.assertEqual(self.ring(code='')[0], 401)                  # nothing proves the number
        self.assertEqual(self.ring(**{'pass': 'guessed'})[0], 401)
        self.assertEqual(self.code(), (200, dict(seconds=180, again=30)))
        (number, body), = self.texts
        code = body[-6:]
        self.assertEqual((number, code.isdigit(), self.placed), ('01055550001', True, []))
        wrong = '000000' if code != '000000' else '111111'
        self.assertEqual(self.ring(code=wrong)[0], 422)
        self.assertEqual(self.ring(phone='01055550002', code=code)[0], 422)      # the code is that number's own
        self.assertEqual(self.placed, [])
        status, made = self.ring(code=code)
        self.assertEqual((status, len(self.placed)), (200, 1))
        self.assertEqual(self.ring(code=code)[0], 409)                # on the line; and the code is spent
        cb.talks.clear()
        self.assertEqual(self.ring(code=code)[0], 422)
        self.assertEqual(self.ring(**{'pass': made['pass']})[0], 200)  # the same page is not asked again for a while
        self.assertEqual(self.ring(phone='01055550002', **{'pass': made['pass']})[0], 401)

    def test_a_code_is_good_for_a_few_tries_and_a_few_minutes(self):
        self.code()
        code = self.texts[0][1][-6:]
        wrong = '000000' if code != '000000' else '111111'
        for _ in range(cb.CODE_TRIES):
            self.assertEqual(self.ring(code=wrong)[0], 422)
        self.assertEqual(self.ring(code=code)[0], 422)                # used up: a new one is needed
        cb.codes.clear()
        self.code()
        code = self.texts[1][1][-6:]
        with patch.object(cb.time, 'time', return_value=cb.time.time() + cb.CODE_SECONDS + 1):
            self.assertEqual(self.ring(code=code)[0], 422)
        self.assertEqual(self.placed, [])

    def test_texts_are_limited(self):
        for change, status in ((dict(consent=False), 422), (dict(phone='0212345678'), 422), (dict(phone='01077770000'), 403)):
            self.assertEqual(self.code(**change)[0], status)
        self.assertEqual(self.code()[0], 200)
        self.assertEqual(self.code()[0], 429)                         # not again within half a minute
        for _ in range(cb.CODE_DAILY - 1):
            cb.codes.clear()
            self.assertEqual(self.code()[0], 200)
        cb.codes.clear()
        self.assertEqual(self.code()[0], 429)                         # this number's day is used up
        self.assertEqual(len(self.texts), cb.CODE_DAILY)
        with patch.dict(os.environ, CG_CALLBACK_SMS_DAILY=str(cb.CODE_DAILY)):
            self.assertEqual(self.code(phone='01055550002')[0], 503)  # and so is the server's
        with p.database() as db:
            self.assertNotIn('01055550001', [r[0] for r in db.execute('SELECT phone FROM callback_codes')])

    def test_a_text_that_fails_leaves_no_code(self):
        def fails(number, body):
            raise cb.Rejected('no')
        with patch.dict(cb.store_sms.PROVIDERS, kat=fails):
            self.assertEqual(self.code()[0], 502)
        self.assertEqual(cb.codes, {})

    def test_no_second_call_while_one_is_on(self):
        self.assertEqual(self.ring()[0], 200)
        self.assertEqual(self.ring(sector='병원')[0], 409)
        self.assertEqual(self.ring(phone='01055550002')[0], 200)      # another number is not held up
        self.assertEqual(len([1 for call in self.placed if call[0] == 'POST']), 2)

    def test_a_call_nobody_answered_frees_the_number(self):
        token = self.ring()[1]['id']
        self.status = 'no-answer'
        self.assertEqual(self.web('GET', '/api/callback/' + token)[1]['state'], 'missed')
        token = self.ring()[1]['id']
        self.status = 'completed'      # answered, but the stream never reached this server
        cb.find(token).checked = 0
        self.assertEqual(self.web('GET', '/api/callback/' + token)[1]['state'], 'failed')
        self.assertEqual(self.ring()[0], 200)

    def test_the_stream_takes_a_conversation_once(self):
        token = self.ring()[1]['id']
        talk = cb.claim(token)
        self.assertEqual((talk.sector, talk.state, talk.last4), ('미용실', 'talking', '0001'))
        self.assertIsNone(cb.claim(token))
        self.assertIsNone(cb.claim('no-such-token'))
        self.assertIsNone(cb.claim(None))

    def test_another_page_cannot_read_a_call(self):
        self.ring()
        self.assertEqual(self.web('GET', '/api/callback/guess')[0], 404)

    def test_a_finished_call_is_kept(self):
        talk = cb.Talk('학원', '0001', MONDAY)
        talk.heard('중학생 수학 수강료가 얼마예요?')
        cid = cb.store(p, talk, 1_800_000_000, bytes(48000))
        with p.database() as db:
            row = db.execute('SELECT sector,phone,seconds,transcript,audio FROM callback_calls WHERE id=?', (cid,)).fetchone()
        self.assertEqual(tuple(row)[:3], ('학원', '0001', 1.0))
        self.assertEqual([t['role'] for t in json.loads(row[3])], ['haru', 'guest', 'haru'])
        with wave.open(str(self.folder / 'audio' / row[4])) as kept:
            self.assertEqual((kept.getframerate(), kept.getnframes()), (24000, 24000))

    def test_the_test_page_is_for_the_test_account(self):
        self.assertEqual(self.web('GET', '/api/callback-test/sectors')[0], 401)
        self.assertEqual(self.web('POST', '/api/callback-test/start', dict(sector='미용실'))[0], 401)
        self.assertEqual(self.web('GET', '/api/callback-test/calls')[0], 401)
        self.assertEqual(self.web('POST', '/api/join', dict(login='visitor1', password='visitor-pass', shop='가게', sector='미용실'))[0], 200)
        self.assertEqual(self.web('GET', '/api/callback-test/sectors')[0], 404)
        self.assertEqual(self.web('POST', '/api/logout')[0], 200)
        self.assertEqual(self.web('POST', '/api/join', dict(login='admin', password='admin-pass', shop='가게', sector='미용실'))[0], 200)
        status, info = self.web('GET', '/api/callback-test/sectors')
        self.assertEqual((status, info['sectors'], info['key'], info['calls']), (200, list(cb.SECTORS), True, True))

    def test_the_test_page_talks_in_turns(self):
        self.web('POST', '/api/join', dict(login='admin', password='admin-pass', shop='가게', sector='미용실'))
        status, made = self.web('POST', '/api/callback-test/start', dict(sector='주차장'))
        self.assertEqual(status, 200)
        self.assertIn('하루주차장', made['greeting'])
        self.assertEqual(made['characters'], len(made['prompt']))
        status, got = self.web('POST', '/api/callback-test/say', dict(id=made['id'], text='두 시간 주차하면 얼마예요?'))
        self.assertEqual((status, got['answer']), (200, '네, 가능합니다.'))
        self.web('POST', '/api/callback-test/say', dict(id=made['id'], text='할인돼요?'))
        self.assertEqual(len(Answered.asked[-1][2]['messages']), 5)
        self.assertEqual(Answered.asked[-1][4], 20)          # the page waits longer than a caller would
        Answered.status = 500
        self.assertEqual(self.web('POST', '/api/callback-test/say', dict(id=made['id'], text='네?'))[0], 503)
        self.assertEqual(self.web('POST', '/api/callback-test/say', dict(id='none', text='네?'))[0], 404)
        # A call's conversation is not one the test page may speak into.
        token = self.ring()[1]['id']
        self.assertEqual(self.web('POST', '/api/callback-test/say', dict(id=token, text='네?'))[0], 404)


class Phone(Base):
    """The call itself, with the hearing and the voice replaced: no model runs here."""

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        for patcher in (patch.object(p, 'DB', Path(folder.name) / 'phone.sqlite'), patch.object(cb, 'AUDIO', Path(folder.name) / 'audio')):
            patcher.start()
            self.addCleanup(patcher.stop)
        with p.database() as db:
            db.executescript(p.SCHEMA + lead_alerts.SCHEMA)

    def call(self, heard, wait=0.05):
        """Run talk() for a caller who says these things (None: stays silent). Returns (what Haru said, the conversation)."""
        from phone.callback import callback_call as line
        talk = cb.Talk('미용실', '0001', MONDAY)
        said, script = [], list(heard)

        class Writer:
            def write(self, data):
                pass

            async def drain(self):
                pass

        class Call(line.Call):
            def voice(self, text, profile=None):
                said.append(text)
                return bytes(320)

            def hear(self, pcm):
                return script.pop(0)

        async def run():
            call = Call(None, None, Writer(), talk, 'key')
            for words in heard:
                if words is not None:
                    call.put(bytes(32000), {})
            await call.talk()
            return call
        with patch.object(line, 'WAIT', wait):
            call = asyncio.run(run())
        return said, talk, call

    def test_greets_then_answers_each_turn(self):
        Answered.content = '여성 컷은 이만 오천 원입니다.'
        said, talk, call = self.call(['여자 커트 얼마예요', '네 감사합니다'])
        self.assertEqual(said[0], '이 체험 통화는 녹음됩니다. ' + talk.greeting)
        self.assertEqual(said[1:3], ['여성 컷은 이만 오천 원입니다.'] * 2)
        self.assertEqual([t['role'] for t in talk.turns][:5], ['haru', 'guest', 'haru', 'guest', 'haru'])
        self.assertEqual([t['text'] for t in call.turns if t['role']], ['여자 커트 얼마예요', '네 감사합니다'])

    def test_ends_when_haru_says_goodbye(self):
        Answered.content = '체험해 주셔서 감사합니다. 좋은 하루 보내세요.'
        said, talk, _ = self.call(['이제 끊을게요', '더 있어요'])
        self.assertEqual(len(said), 2)
        self.assertEqual(len(Answered.asked), 1)

    def test_silence_is_spoken_into_once_then_the_call_ends(self):
        from phone.callback import callback_call as line
        said, talk, _ = self.call([])
        self.assertEqual(said[1:], [talk.silence, line.QUIET])
        self.assertEqual(Answered.asked, [])

    def test_what_was_not_heard_is_asked_again_without_the_model(self):
        from phone.callback import callback_call as line
        said, talk, _ = self.call(['', '커트 얼마예요'])
        self.assertEqual(said[1], line.AGAIN)
        self.assertEqual(len(Answered.asked), 1)

    def test_a_short_noise_that_is_not_words_is_let_pass(self):
        from phone.callback import callback_call as line
        with patch.object(line, 'UNCLEAR', 64000):
            said, talk, call = self.call(['', '커트 얼마예요'])
        self.assertNotIn(line.AGAIN, said)
        self.assertEqual((len(Answered.asked), call.thinking), (1, False))

    def test_a_model_that_does_not_answer_twice_ends_the_call(self):
        from phone.callback import callback_call as line
        Answered.status = 500
        said, talk, _ = self.call(['커트 얼마예요', '여보세요', '아직 있어요'])
        self.assertEqual(said[1:], [line.RETRY, line.SORRY])
        self.assertEqual([t['text'] for t in talk.turns if t['role'] == 'guest'], ['커트 얼마예요', '여보세요'])

    def line(self, frames, state):
        """Run listen() over these 20 ms frames (True: speech). Returns the call."""
        import struct
        import sys
        import types
        from phone.callback import callback_call as line

        class Vad:
            def __init__(self, mode):
                pass

            def is_speech(self, chunk, rate):
                return chunk[0] == 1
        talk = cb.Talk('미용실', '0001', MONDAY)

        async def run():
            reader = asyncio.StreamReader()
            for speech in frames:
                reader.feed_data(struct.pack('!BH', 16, 320) + bytes([1 if speech else 0]) * 320)
            reader.feed_data(bytes(3))
            call = line.Call(None, reader, None, talk, 'key')
            for name, value in state.items():
                setattr(call, name, value)
            await call.listen()
            return call
        with patch.dict(sys.modules, webrtcvad=types.SimpleNamespace(Vad=Vad)):
            return asyncio.run(run())

    def test_words_are_heard_when_it_is_the_callers_turn(self):
        call = self.line([True] * 50 + [False] * 30, {})
        self.assertEqual(call.queue.qsize(), 1)

    def test_words_said_while_haru_works_on_an_answer_are_not_kept(self):
        call = self.line([True] * 50 + [False] * 30, dict(thinking=True))
        self.assertEqual((call.queue.qsize(), call.pending, call.interrupted), (0, b'', False))

    def test_speaking_over_haru_stops_her_and_is_heard_next(self):
        call = self.line([True] * 50 + [False] * 30, dict(thinking=True, speaking=True))
        self.assertTrue(call.interrupted)
        self.assertEqual(call.queue.qsize(), 1)
        self.assertGreater(len(call.queue.get_nowait()), 50 * 320 - 1)     # from its first word

    def test_a_short_noise_does_not_stop_haru(self):
        call = self.line(([True] * 5 + [False] * 10) * 6, dict(speaking=True))
        self.assertEqual((call.interrupted, call.queue.qsize()), (False, 0))

    def test_an_interrupted_answer_stops_at_once(self):
        from phone.callback import callback_call as line
        talk = cb.Talk('미용실', '0001', MONDAY)
        sent = []

        class Writer:
            def write(self, data):
                sent.append(data)

            async def drain(self):
                if len(sent) == 3:
                    call.interrupted = True

        class Call(line.Call):
            def voice(self, text, profile=None):
                return bytes(320 * 50)

        async def run():
            nonlocal call
            call = Call(None, None, Writer(), talk, 'key')
            call.thinking = True
            await call.say('여성 컷은 이만 오천 원입니다.')
        call = None
        asyncio.run(run())
        self.assertEqual(len(sent), 3)
        self.assertEqual((call.speaking, call.thinking, call.turns[-1]['cut']), (False, False, True))

    def test_the_conversation_chooses_naver_or_the_servers_own_speech(self):
        from phone.callback import callback_call as line
        from phone.kat import kat_phone

        class Own:
            def recognize(self, pcm, sector):
                return 'own heard ' + sector

            def synthesize(self, text, profile=None):
                return b'own' + text.encode()
        app = type('App', (), {'state': type('State', (), {'portal_speech': Own()})()})()
        keys = dict(NAVER_CLOVA_CLIENT_ID='id', NAVER_CLOVA_CLIENT_SECRET='secret')
        with patch.dict(os.environ, keys), patch.object(kat_phone, 'speak', lambda text: b'naver' + text.encode()), \
                patch.object(kat_phone, 'naver', lambda path, body, kind: json.dumps({'text': '여자 커트 얼마예요?'}).encode()):
            self.assertEqual(cb.engines(), dict(api=True, own=True, llm=False))
            talk = cb.Talk('미용실', '0001', MONDAY)
            self.assertEqual(talk.engine, 'api')      # Naver when the server has its keys
            call = line.Call(app, None, None, talk, 'key')
            self.assertEqual(call.hear(bytes(4800)), '여자 커트 얼마예요?')      # the spaces stay
            self.assertEqual(call.voice('네'), b'naver' + '네'.encode())
            talk.engine = 'own'
            self.assertEqual(call.hear(bytes(4800)), 'own heard 미용실')
            self.assertEqual(call.voice('네'), b'own' + '네'.encode())
        with patch.dict(os.environ, dict(NAVER_CLOVA_CLIENT_ID='', NAVER_CLOVA_CLIENT_SECRET='')):
            self.assertEqual((cb.engine('api'), cb.Talk('미용실', '0001', MONDAY).engine), ('own', 'own'))   # no keys: the server's own

    def test_openai_hears_and_speaks_when_the_conversation_chose_it(self):
        from phone.callback import callback_call as line
        from voice.providers import openai_voice
        asked = []

        def ask(path, body, kind, timeout=15):
            asked.append((path, body, kind))
            return bytes(4800) if path.endswith('speech') else json.dumps({'text': '여자 커트 얼마예요?'}).encode()
        app = type('App', (), {'state': type('State', (), {})()})()
        with patch.dict(os.environ, OPENAI_API_KEY='sk-openai'), patch.object(openai_voice, 'ask', ask):
            talk = cb.Talk('미용실', '0001', MONDAY)
            talk.engine = 'llm'
            call = line.Call(app, None, None, talk, 'key')
            self.assertEqual(call.hear(bytes(4800)), '여자 커트 얼마예요?')
            self.assertEqual(len(call.voice('네')), 1600)      # 24 kHz comes back as the line's 8 kHz
        (heard, form, kind), (spoken, body, _) = asked
        self.assertEqual((heard, spoken), ('/v1/audio/transcriptions', '/v1/audio/speech'))
        self.assertIn(b'name="language"\r\n\r\nko', form)
        self.assertIn(b'RIFF', form)
        self.assertTrue(kind.startswith('multipart/form-data; boundary='))
        self.assertEqual(json.loads(body)['response_format'], 'pcm')

    def test_every_step_of_a_conversation_is_logged_and_kept(self):
        from admin.monitoring import trial_calls
        talk = cb.Talk('미용실', '0000', MONDAY)
        talk.state, talk.phone = 'calling', cb.MIC
        cb.keep(talk)
        self.assertEqual(talk.variables, {'업종명': '미용실', '현재일시': cb.clock(MONDAY), '고객번호_뒤4자리': '0000'})
        self.assertEqual(talk.heard('내일 돼요?'), '네, 가능합니다.')
        asked = talk.log[-1]
        self.assertEqual((asked['kind'], asked['ok'], asked['model'], asked['host'], asked['status'], asked['answer']),
                         ('llm', True, 'Qwen/Qwen3-8B', 'api.siliconflow.com', 200, '네, 가능합니다.'))
        self.assertEqual(asked['settings']['enable_thinking'], False)
        self.assertEqual(asked['sent'][-1], dict(role='user', content='내일 돼요?'))      # what was sent, without the prompt
        self.assertNotIn('sk-test', json.dumps(talk.log))      # never the key
        Answered.status = 429
        with self.assertRaises(cb.Unavailable):
            talk.heard('주차 돼요?')
        self.assertEqual((talk.log[-1]['ok'], talk.log[-1]['error'], talk.log[-1]['status']), (False, 'HTTP 429', 429))
        Answered.status = 200
        self.microphone(talk)
        kinds = [e['kind'] for e in talk.log]
        self.assertEqual((kinds[2], kinds[3], kinds[-1]), ('start', 'tts', 'end'))
        spoken = talk.log[3]
        self.assertEqual((spoken['ok'], spoken['audio']), (True, 0.04))
        self.assertTrue(talk.log[-1]['reason'])
        with p.database() as db:
            row = db.execute('SELECT k.id,k.sector,k.phone,k.started,k.seconds,k.audio,l.data FROM callback_calls k JOIN callback_logs l ON l.call_id=k.id').fetchone()
        record = json.loads(row[6])
        self.assertEqual((record['way'], record['modelName'], record['prompt'], record['variables']), ('mic', 'Qwen/Qwen3-8B', talk.prompt, talk.variables))
        told = trial_calls.summary(row, record)
        self.assertEqual((told['way'], told['failed'], told['ended']), ('mic', 1, talk.log[-1]['reason']))

    def test_the_time_from_the_callers_last_word_to_harus_voice_is_logged(self):
        said, talk, call = self.call(['여자 커트 얼마예요?'])
        steps = [e for e in talk.log if e['kind'] in ('stt', 'llm', 'tts', 'response')]
        first = next(i for i, e in enumerate(steps) if e['kind'] == 'stt')
        self.assertEqual([e['kind'] for e in steps[first:first + 4]], ['stt', 'llm', 'tts', 'response'])
        self.assertEqual(steps[first]['text'], '여자 커트 얼마예요?')
        self.assertGreaterEqual(steps[first + 3]['seconds'], 0.56)      # the quiet that ended the caller's turn is part of it
        self.assertEqual(sum(e['kind'] == 'response' for e in steps), 1)      # once a turn, not for what Haru says into a silence

    def microphone(self, talk, origin='http://dev.test', frames=()):
        """Open the page's socket for this conversation. Returns (how it was closed or None, what was sent)."""
        from phone.callback import callback_call as line
        import base64
        sent, inbox, closed = [], [json.dumps(dict(event='media', media=dict(payload=base64.b64encode(f).decode()))) for f in frames], []

        class Socket:
            path_params = dict(token=talk.token)
            headers = {'host': 'dev.test', 'origin': origin}
            app = type('App', (), {'state': type('State', (), {})()})()

            async def accept(self):
                closed.append('accepted')

            async def close(self, code=1000):
                closed.append(code)

            async def receive_text(self):
                if inbox:
                    return inbox.pop(0)
                return json.dumps(dict(event='stop'))

            async def send_text(self, text):
                sent.append(json.loads(text))
        with patch.object(line.Call, 'voice', lambda self, text, profile=None: bytes(640)), \
                patch.object(line.Call, 'hear', lambda self, pcm: ''):
            asyncio.run(line.mic(Socket()))
        return closed, sent

    def test_the_pages_microphone_is_a_call_like_any_other(self):
        from phone.callback import callback_call as line
        talk = cb.Talk('미용실', '0000', MONDAY)
        talk.state, talk.phone = 'calling', cb.MIC
        cb.keep(talk)
        closed, sent = self.microphone(talk, frames=[bytes(321)])      # an odd frame is trimmed, not an error
        self.assertEqual(closed[0], 'accepted')
        self.assertEqual((talk.state, line.live), ('ended', set()))
        self.assertTrue(sent and all(m['event'] == 'media' and m['streamSid'] == 'mic' for m in sent))   # the greeting, as sound
        with p.database() as db:
            self.assertEqual([tuple(r) for r in db.execute('SELECT sector,phone FROM callback_calls')], [('미용실', '0000')])
        self.assertEqual(self.microphone(talk)[0], [1013])      # a conversation is opened once

    def test_the_microphone_socket_is_refused_to_another_site_and_to_a_phone_call(self):
        talk = cb.Talk('미용실', '0000', MONDAY)
        talk.state, talk.phone = 'calling', cb.MIC
        cb.keep(talk)
        self.assertEqual(self.microphone(talk, origin='https://elsewhere.test'), ([1008], []))
        self.assertEqual(talk.state, 'calling')
        phone = cb.Talk('미용실', '0001', MONDAY)
        phone.state, phone.phone = 'calling', '01055550001'
        cb.keep(phone)
        self.assertEqual(self.microphone(phone), ([1008], []))

    def test_the_stream_start_message_leads_to_this_call(self):
        import inspect
        from phone.kat import kat_phone
        source = inspect.getsource(kat_phone.stream)
        self.assertLess(source.index('callback_call.answer'), source.index('Gate('))   # before any service code is asked


if __name__ == '__main__':
    unittest.main()
