"""TALK -> KAT, with isolated portal data. Never contact the carrier or a speech service."""
import asyncio
import json
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

from app import callharu_portal as portal
from app.messages import store_sms
from phone.inbound import talk_calls as calls
from phone.kat import kat_phone
from voice.providers import openai_voice
from tests import test_members
from tests.test_members import PHONE

NUMBER = '07012345678'
SHOPS = {'0017': {'project': 42, 'name': '강남 미용실'}, '1122': {'project': 58, 'name': '소담 식당'}}
SETTINGS = dict(CG_KAT_SECRET='only-test', CG_KAT_SECRET_FILE='', CALLHARU_TALK_NUMBER=NUMBER,
                CALLHARU_TALK_SHOPS=json.dumps(SHOPS), CG_HOST_HOME='dev.callharu.kr',
                CALLHARU_TALK_LANGUAGES='ko,ja', OPENAI_API_KEY='test')


class Routing(unittest.TestCase):
    join, code = test_members.Members.join, test_members.Members.code

    def setUp(self):
        test_members.Members.setUp(self)
        for m in (patch.dict(os.environ, SETTINGS), patch.object(calls, 'active_projects', return_value={'0017':42,'1122':58}),
                  patch.object(store_sms, 'send', return_value='sms-id'), patch.object(calls, 'sms_enabled', return_value=True)):
            m.start()
            self.addCleanup(m.stop)

    def api(self, action='prepare', **kw):
        return self.web('POST', '/api/talk/phone', dict(dict(code='0017', language='ja'), action=action, **kw))

    def incoming(self, key='one', phone=PHONE):
        return calls.receive(portal, phone, NUMBER, key)

    def test_verified_session_one_use_and_replay(self):
        self.assertEqual(self.join()[0], 200)
        self.assertEqual(self.api('list')[1]['suffix'], PHONE[-4:])
        self.assertEqual(self.api(phone='01033335555')[0], 403)
        status, dial = self.api()
        self.assertEqual((status, dial['number'], dial['ttl']), (200, NUMBER, 120))
        self.assertIs(dial['ready'],True)
        self.assertEqual((dial['code'],dial['language'],dial['suffix']),('0017','ja',PHONE[-4:]))
        self.assertNotIn(PHONE,json.dumps(dial))
        self.assertTrue(self.api('status',ticket=dial['ticket'])[1]['active'])
        self.assertEqual(self.api(code='1122')[0], 409)
        self.assertEqual(self.incoming('other', '01066660001')['kind'], 'direct')
        self.assertEqual(self.incoming('other2', 'anonymous')['kind'], 'code')
        hit = self.incoming(phone='+82 10-5555-0001')
        self.assertEqual((hit['kind'], hit['code'], hit['project'], hit['language']), ('match','0017',42,'ja'))
        self.assertEqual(self.incoming()['kind'], 'duplicate')
        self.assertFalse(self.api('status',ticket=dial['ticket'])[1]['active'])
        self.assertEqual(self.incoming('new')['kind'], 'direct')

    def test_guest_proof_is_separate_and_one_time(self):
        self.assertEqual(self.api(phone=PHONE)[0], 422)
        login = self.code()
        self.clock += 61
        self.assertEqual(self.api('verify', phone=PHONE)[0], 200)
        proof = re.search(r'\d{6}', self.texts[-1][4])[0]
        self.assertEqual(self.api(phone=PHONE, otp='bad')[0], 422)
        if login != proof:
            self.assertEqual(self.api(phone=PHONE, otp=login)[0], 422)
        status, dial = self.api(phone=PHONE, otp=proof)
        self.assertEqual(status, 200)
        self.assertEqual(self.api('cancel', ticket=dial['ticket'])[0], 200)
        self.assertEqual(self.api(phone=PHONE, otp=proof)[0], 422)
        self.assertEqual(self.incoming()['kind'], 'direct')

    def test_expired_reassigned_and_unsupported(self):
        self.assertEqual(self.join()[0], 200)
        self.assertEqual(self.api(language='xx')[0], 422)
        self.assertEqual(self.api(code='0000')[0], 404)
        self.assertEqual(self.api()[0], 200)
        self.clock += 120
        self.assertEqual(self.incoming()['kind'], 'direct')
        self.assertEqual(self.api()[0], 200)
        calls.active_projects.return_value={'0017':73}
        self.assertEqual(self.incoming('again')['kind'], 'code')
        self.assertEqual(self.api()[0], 404)

    def test_concurrent_calls_and_direct_sms(self):
        self.assertEqual(self.join()[0], 200)
        self.assertEqual(self.api()[0], 200)
        with ThreadPoolExecutor(2) as pool:
            first, other = pool.map(self.incoming, ('first', 'other'))
        self.assertEqual(sorted([first['kind'],other['kind']]), ['direct','match'])
        self.assertFalse(store_sms.send.called)
        route = next(x for x in (first,other) if x['kind']=='direct')
        self.assertEqual(calls.send_link(portal, route), 'sent')
        self.assertNotEqual(calls.send_link(portal, route), 'sent')
        self.assertNotEqual(calls.send_link(portal, self.incoming('next')), 'sent')
        store_sms.send.assert_called_once()

        number, text = store_sms.send.call_args.args
        self.assertEqual(number, PHONE)
        self.assertIn('https://dev.callharu.kr/', text)
        self.assertNotIn(PHONE, text)

    def test_link_budget_is_shared(self):
        self.assertEqual(store_sms.sent_today(), 0)
        self.assertEqual(calls.send_link(portal, self.incoming()), 'sent')
        self.assertEqual(store_sms.sent_today(), 1)
        self.clock += 301
        with patch.dict(os.environ, CG_SMS_DAILY_LIMIT='1'):
            self.assertEqual(calls.send_link(portal, self.incoming('second')), 'limited')
        store_sms.send.assert_called_once()

    def test_talk_auth_code_cannot_reset_an_account(self):
        self.assertEqual(self.join()[0],200)
        self.clock += 61
        self.assertEqual(self.api('verify', phone=PHONE)[0],200)
        otp = re.search(r'\d{6}', self.texts[-1][4])[0]
        self.assertNotEqual(self.web.member('reset', phone=PHONE, code=otp, password='not-a-reset')[0],200)

    def stream(self, call_id, digits='', **start):
        import hmac
        import time
        stamp = str(int(time.time()))
        sig = hmac.digest(b'only-test', f'{stamp}.{call_id}.stream'.encode(), 'sha256').hex()
        event = {'callId': call_id, 'streamId':'stream', 'from':PHONE, 'to':NUMBER, **start}
        events = [dict(event='start', start=event)]
        events += [dict(event='dtmf', dtmf=dict(digit=k)) for k in digits]
        events.append(dict(event='stop'))
        async def noop(*args):
            pass
        async def read():
            return json.dumps(events.pop(0))
        ws = SimpleNamespace(headers={'x-webhook-timestamp':stamp,'x-webhook-signature':'v1='+sig,
                                     'x-kat-call-id':call_id,'x-kat-stream-id':'stream'},
                             app=SimpleNamespace(state=SimpleNamespace()), accept=noop, close=noop,
                             send_text=noop,receive_text=read)
        answered, prompts = [], []
        async def answer(ws, start, sid, service):
            answered.append((service['code'], service.get('language','ko')))
        def lookup(code):
            if code in SHOPS:
                return dict(code=code, project=SHOPS[code]['project'], handler='local')
        def audio(name, *_):
            prompts.append(name)
            return bytes(160)
        with patch.object(kat_phone,'service',side_effect=lookup), patch.dict(kat_phone.HANDLERS, local=answer), \
                patch.object(kat_phone,'cloud',return_value=False), patch('phone.kat.kat_gate.prompt',side_effect=audio):
            asyncio.run(kat_phone.stream(ws))
        return answered, prompts

    def test_signed_stream_routes_without_keypad_and_direct_consent(self):
        self.assertEqual(self.join()[0], 200)
        self.assertEqual(self.api()[0], 200)
        self.assertEqual(self.stream('auto'), ([('0017','ja')], []))
        self.assertEqual(self.stream('auto','1'), ([], []))
        self.assertEqual(self.stream('different', '1', callId='wrong'), ([], []))
        self.assertEqual(self.stream('hangup')[0], [])
        self.assertEqual(self.stream('manual','21122')[0], [('1122','ko')])
        self.assertFalse(store_sms.send.called)
        self.assertEqual(self.stream('direct','1')[1], ['talk_menu','talk_sent'])
        self.assertEqual(self.stream('again','1')[1], ['talk_menu','talk_limited'])
        store_sms.send.assert_called_once()

    def test_disabled_sms_other_line_and_failure(self):
        self.assertEqual(self.stream('other','1122',to='07000001111')[0], [('1122','ko')])
        calls.sms_enabled.return_value = False
        self.assertEqual(self.stream('offline','1122')[0], [('1122','ko')])
        self.assertFalse(store_sms.send.called)
        calls.sms_enabled.return_value = True
        store_sms.send.side_effect = TimeoutError
        self.assertIn('talk_unknown',self.stream('lost','1')[1])
        self.assertIn('talk_limited',self.stream('retry','1')[1])
        store_sms.send.assert_called_once()


class Language(unittest.TestCase):
    def test_audio_is_interpreted_per_call_before_and_after_store_policy(self):
        call = object.__new__(kat_phone.Call)
        call.app = SimpleNamespace(state=SimpleNamespace())
        call.project = object()
        call.language = 'ja'
        def provider(path, body, kind):
            if path == '/v1/audio/transcriptions':
                self.assertIn(b'name="language"\r\n\r\nja', body)
                return json.dumps(dict(text='何時ですか')).encode()
            data = json.loads(body)
            if path == '/v1/chat/completions':
                text = data['messages'][1]['content']
                result = {'何時ですか':'몇 시인가요', '세 시입니다':'三時です'}[text]
                return json.dumps(dict(choices=[dict(finish_reason='stop', message=dict(content=result))])).encode()
            self.assertEqual((path,data['input']),('/v1/audio/speech','三時です'))
            return bytes(960)
        with patch.object(openai_voice, 'ask', side_effect=provider), \
                patch.object(kat_phone.phone,'respond',return_value='세 시입니다') as policy:
            row = {}
            reply = call.answer(bytes(160),row)
            policy.assert_called_once_with(call.project, bytes(160),row,heard='몇 시인가요')
            self.assertTrue(call.voice(reply))
            self.assertEqual(kat_phone.Call.language, 'ko')

    def test_sms_is_opt_in_per_feature(self):
        with patch.dict(os.environ, CG_HOST_HOME='dev.callharu.kr', CALLHARU_SMS_LIVE='1', CALLHARU_TALK_SMS_LIVE='0'):
            self.assertFalse(calls.sms_enabled())
        with patch.dict(os.environ, CG_HOST_HOME='dev.callharu.kr', CALLHARU_SMS_LIVE='0', CALLHARU_TALK_SMS_LIVE='1'):
            self.assertTrue(calls.sms_enabled())
        with patch.dict(os.environ, OPENAI_API_KEY='', CALLHARU_TALK_LANGUAGES='ja,en'):
            self.assertEqual(calls.languages(), ['ko'])
