"""Sign-in by mobile number: codes, sign-up, several shops, reset, lock and trial shops."""
import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import callharu_portal as p
from app.customers import lead_alerts
from app.settings import members
from app.messages import store_sms
from app.messages.store_notifications import Rejected

KEYS = {'CALLHARU_CODE_SOLAPI_KEY': 'k', 'CALLHARU_CODE_SOLAPI_SECRET': 's', 'CALLHARU_CODE_SOLAPI_SENDER': '0212345678'}
PHONE = '01055550001'


class Browser:
    def __init__(self):
        self.cookie = ''

    def __call__(self, method, path, body=None):
        raw = json.dumps(body or {}).encode()
        headers = [(b'host', b'127.0.0.1:8017'), (b'cookie', self.cookie.encode()), (b'origin', b'http://127.0.0.1:8017'),
                   (b'x-callharu', b'1'), (b'content-type', b'application/json'), (b'content-length', str(len(raw)).encode())]
        scope = dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method=method, scheme='http', path=path,
                     raw_path=path.encode(), query_string=b'', root_path='', headers=headers,
                     client=('127.0.0.1', 1), server=('127.0.0.1', 8017))
        sent, inbox = [], [{'type': 'http.request', 'body': raw, 'more_body': False}]

        async def receive():
            if inbox:
                return inbox.pop()
            await asyncio.Event().wait()

        async def send(message):
            sent.append(message)
        p.limits.clear()
        asyncio.run(p.app(scope, receive, send))
        for name, value in sent[0]['headers']:
            if name == b'set-cookie':
                self.cookie = value.decode().split(';')[0]
        data = b''.join(m.get('body', b'') for m in sent[1:])
        try:
            data = json.loads(data)
        except ValueError:
            pass
        return sent[0]['status'], data

    def member(self, action, **body):
        return self('POST', '/api/member', dict(body, action=action))


class Members(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.texts, self.clock = [], 1_800_000_000
        for patcher in (patch.object(p, 'DB', Path(folder.name) / 'members.sqlite'), patch.dict(os.environ, KEYS),
                        patch.object(p, 'now', lambda: self.clock),
                        patch.object(store_sms, 'solapi_send', lambda *a: self.texts.append(a))):
            patcher.start()
            self.addCleanup(patcher.stop)
        with p.database() as db:
            db.executescript(p.SCHEMA + lead_alerts.SCHEMA)
        self.web = Browser()

    def code(self, phone=PHONE):
        self.clock += members.WAIT
        self.assertEqual(self.web.member('code', phone=phone)[0], 200)
        return re.search(r'\d{6}', self.texts[-1][4])[0]

    def join(self, shop='봄날학원', web=None, phone=PHONE, password='first-pass', **change):
        body = dict(phone=phone, password=password, code=self.code(phone), name='시험', shop=shop, sector='학원', terms=True, privacy=True)
        return (web or self.web).member('join', **dict(body, **change))

    def test_join_opens_the_shop(self):
        self.assertEqual(self.join()[0], 200)
        status, me = self.web('GET', '/api/me')
        self.assertEqual((status, me['profile']['shop'], me['profile']['sector']), (200, '봄날학원', '학원'))
        self.assertEqual(self.web('POST', '/api/logout')[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[0], 401)
        self.assertEqual(self.web.member('login', phone='010-5555-0001', password='first-pass')[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['shop'], '봄날학원')

    def test_forms_get_the_members_own_details(self):
        self.join()
        self.assertEqual(self.join('2호점', name='새이름')[0], 200)
        state = self.web.member('shops')[1]
        self.assertEqual((state['name'], state['phone'], state['shops'][-1]['shop']), ('새이름', '01055550001', '2호점'))
        trial = Browser()
        self.assertEqual(trial.member('trial')[0], 200)
        self.assertNotIn('phone', trial.member('shops')[1])

    def test_code_is_required_and_used_once(self):
        code = self.code()
        body = dict(phone=PHONE, password='first-pass', name='시험', shop='가', sector='학원', terms=True, privacy=True)
        wrong = '000000' if code != '000000' else '111111'
        self.assertEqual(self.web.member('join', code=wrong, **body)[0], 422)
        self.assertEqual(self.web.member('join', code=code, **dict(body, phone='01055550002'))[0], 422)
        self.assertEqual(self.web.member('join', code=code, **dict(body, privacy=False))[0], 422)
        self.assertEqual(self.web.member('join', code=code, **body)[0], 200)
        self.assertEqual(self.web.member('reset', phone=PHONE, password='other-pass', code=code)[0], 422)
        code = self.code()
        for _ in range(5):
            self.assertEqual(self.web.member('reset', phone=PHONE, password='other-pass', code='x' * 6)[0], 422)
        self.assertEqual(self.web.member('reset', phone=PHONE, password='other-pass', code=code)[0], 429)
        code = self.code()
        self.clock += members.VALID + 1
        self.assertEqual(self.web.member('reset', phone=PHONE, password='other-pass', code=code)[0], 422)

    def test_two_shops_and_strangers(self):
        first = self.join()[1]['current']
        status, state = self.join('봄날학원 2호점')
        self.assertEqual((status, len(state['shops'])), (200, 2))
        self.assertEqual(self.join('봄날 학원')[0], 409)
        self.assertEqual(self.web.member('switch', shop=first)[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['shop'], '봄날학원')
        other = Browser()
        self.assertEqual(self.join('남의 가게', other, '01055550002')[0], 200)
        self.assertEqual(other.member('switch', shop=first)[0], 404)
        self.assertEqual([s['shop'] for s in other.member('shops')[1]['shops']], ['남의 가게'])
        self.assertEqual(Browser().member('shops')[0], 401)

    def test_reset_ends_other_sessions(self):
        self.join()
        other = Browser()
        self.assertEqual(other.member('reset', phone=PHONE, password='second-pass', code=self.code())[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[0], 401)
        self.assertEqual(self.web.member('login', phone=PHONE, password='first-pass')[0], 401)
        self.assertEqual(self.web.member('login', phone=PHONE, password='second-pass')[0], 200)
        self.assertEqual(self.web.member('reset', phone='01055550009', password='second-pass', code=self.code('01055550009'))[0], 404)

    def test_lock_after_five_wrong_passwords(self):
        self.join()
        self.assertEqual([self.web.member('login', phone=PHONE, password='wrong')[0] for _ in range(5)], [401] * 4 + [429])
        self.assertEqual(self.web.member('login', phone=PHONE, password='first-pass')[0], 429)
        self.clock += members.LOCK + 1
        self.assertEqual(self.web.member('login', phone=PHONE, password='first-pass')[0], 200)

    def test_paid_texts_are_limited(self):
        self.code()
        self.assertEqual(self.web.member('code', phone=PHONE)[0], 429)
        for _ in range(members.PER_PHONE - 1):
            self.code()
        self.clock += members.WAIT
        self.assertEqual(self.web.member('code', phone=PHONE)[0], 429)
        with patch.dict(os.environ, {'CALLHARU_CODE_DAILY_LIMIT': '6'}):
            self.code('01055550002')
            self.assertEqual(self.web.member('code', phone='01055550003')[0], 429)
        self.assertEqual(len(self.texts), 6)

    def test_refused_text_does_not_count_and_no_keys_means_no_code(self):
        def refuse(*_):
            raise Rejected('no')
        with patch.object(store_sms, 'solapi_send', refuse):
            self.assertEqual(self.web.member('code', phone=PHONE)[0], 502)
        with p.database() as db:
            self.assertEqual([db.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0] for t in ('member_texts', 'member_codes')], [0, 0])
        with patch.dict(os.environ, {'CALLHARU_CODE_SOLAPI_KEY': ''}):
            status, answer = self.web.member('code', phone=PHONE)
        self.assertEqual((status, list(answer)), (503, ['detail']))
        self.assertEqual(self.web.member('join', phone=PHONE, password='first-pass', code='123456', name='a',
                         shop='b', sector='학원', terms=True, privacy=True)[0], 422)

    def test_code_goes_by_the_telephone_company_without_keys_of_its_own(self):
        sent = []
        with patch.dict(os.environ, {'CALLHARU_CODE_SOLAPI_KEY': '', 'CG_KAT_API_KEY': 'k', 'CG_KAT_SENDER': '070-1234-5678'}), \
                patch.object(store_sms, 'kat', lambda phone, body: sent.append((phone, body))):
            self.clock += members.WAIT
            self.assertEqual(self.web.member('code', phone=PHONE), (200, dict(sent=True, valid=members.VALID, wait=members.WAIT)))
        self.assertEqual((len(self.texts), sent[0][0]), (0, PHONE))
        code = re.search(r'\d{6}', sent[0][1])[0]
        self.assertEqual(self.web.member('join', phone=PHONE, password='first-pass', code=code, name='a',
                         shop='b', sector='학원', terms=True, privacy=True)[0], 200)

    def test_signed_in_member_adds_a_shop(self):
        self.assertEqual(self.web.member('add', shop='둘째', sector='학원')[0], 401)
        self.join()
        self.assertEqual(self.web.member('add', shop='둘째', sector='학원', business='1234567890')[0], 422)
        status, state = self.web.member('add', shop='둘째', sector='학원', business='2208162517')
        self.assertEqual((status, [s['shop'] for s in state['shops']], state['business']), (200, ['봄날학원', '둘째'], '2208162517'))
        self.assertEqual(self.web.member('switch', shop=state['shops'][0]['id'])[1]['business'], '')
        self.assertEqual(state['current'], state['shops'][1]['id'])
        self.assertEqual(self.web.member('add', shop='둘 째', sector='학원')[0], 409)
        stranger = Browser()
        self.assertEqual(stranger.member('trial')[0], 200)
        self.assertEqual(stranger.member('add', shop='셋째', sector='학원')[0], 403)

    def test_find_store_page_and_direct_registration(self):
        self.assertEqual(self.web('GET', '/connect')[0], 200)
        status, state = self.join('별빛 학원', address='서울 강남구 도산대로 10', business='220-81-62517')
        self.assertEqual(status, 200)
        self.assertEqual(state['business'], '2208162517')
        self.assertEqual(state['shops'][0]['address'], '서울 강남구 도산대로 10')
        first = state['current']
        details = dict(shop='LUNA 강남점', sector='미용실', address='서울 강남구 강남대로 100')
        status, state = self.web.member('add', **details)
        self.assertEqual(status, 200)
        second = state['current']
        self.assertNotEqual(first, second)
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['rules'], [['위치', details['address']]])
        self.assertEqual(self.web.member('add', shop='luna강남점', sector='미용실')[0], 409)
        self.web('POST', '/api/logout')
        login = self.web.member('login', phone=PHONE, password='first-pass')[1]
        self.assertEqual([(s['id'], s['address']) for s in login['shops']],
                         [(first, '서울 강남구 도산대로 10'), (second, details['address'])])
        other = Browser()
        self.assertEqual(self.join('다른 학원', other, '01055550002')[0], 200)
        self.assertEqual(other.member('switch', shop=second)[0], 404)
        self.assertEqual(len(other.member('shops')[1]['shops']), 1)

    def test_direct_registration_never_resets_an_existing_members_password(self):
        original = self.join()[1]['current']
        another = Browser()
        status, _ = another.member('register', phone=PHONE, code=self.code(), password='different-pass',
                                   name='둘째', shop='2호점', sector='학원', terms=True, privacy=True)
        self.assertEqual(status, 409)
        self.assertEqual(self.web.member('shops')[1]['current'], original)
        status, state = another.member('login', phone=PHONE, password='first-pass')
        self.assertEqual((status, len(state['shops'])), (200, 1))

    def test_invalid_shop_details_do_not_create_or_change_shop(self):
        self.assertEqual(self.join(business='1234567890')[0], 422)
        self.assertEqual(self.web.member('shops')[0], 401)
        first = self.join()[1]['current']
        self.assertEqual(self.web.member('add', shop='지점', sector='학원', address='가' * 301)[0], 422)
        state = self.web.member('shops')[1]
        self.assertEqual((state['current'], len(state['shops'])), (first, 1))

    def test_test_numbers(self):
        test = '01000000001'
        with patch.dict(os.environ, {'CALLHARU_CODE_SOLAPI_KEY': ''}):
            self.assertEqual(self.web.member('code', phone=test)[0], 503)
            self.assertNotIn('data-test', self.web('GET', '/login')[1].decode())
            with patch.dict(os.environ, {'CALLHARU_CODE_TEST': '1'}):
                self.assertIn('data-test', self.web('GET', '/login')[1].decode())
                status, answer = self.web.member('code', phone=PHONE)
                self.assertEqual((status, list(answer)), (503, ['detail']))
                code = self.web.member('code', phone=test)[1]['code']
                body = dict(phone=test, password='first-pass', name='시험', shop='가', sector='학원', terms=True, privacy=True)
                self.assertEqual(self.web.member('join', code=code, **dict(body, phone=PHONE))[0], 422)
                self.assertEqual(self.web.member('join', code=code, **body)[0], 200)
        with patch.dict(os.environ, {'CALLHARU_CODE_TEST': '1'}):
            self.assertNotIn('code', self.web.member('code', phone=PHONE)[1])
        self.assertEqual(len(self.texts), 1)

    def test_reservation_keeps_business_number(self):
        body = dict(shop='오후헤어', sector='미용실', contact='시험', phone='010-5555-0001', volume=p.VOLUME[0],
                    needs=[p.NEEDS[0]], channel='', consent=True)
        self.assertEqual(self.web('POST', '/api/apply', dict(body, business='123-45-67890'))[0], 422)
        self.assertEqual(self.web('POST', '/api/apply', dict(body, business='123-45-67891'))[0], 200)
        self.assertEqual(self.web('POST', '/api/apply', dict(body, shop='번호 없음'))[0], 200)
        with patch.object(p, 'admin', return_value=dict(login='a', admin=1, name='a', id=1)), \
                patch.object(p.lead_follow, 'accounts', return_value={}):
            rows = self.web('GET', '/api/leads')[1]['rows']
        self.assertEqual({r['shop']: r['business'] for r in rows}, {'오후헤어': '1234567891', '번호 없음': ''})
        with p.database(True) as db:
            db.execute('DELETE FROM leads')
            self.assertEqual(db.execute('SELECT COUNT(*) FROM lead_business').fetchone()[0], 0)

    def test_trial_and_id_sign_in(self):
        self.assertEqual(self.web.member('trial')[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['shop'], '체험 매장')
        owner = Browser()
        self.assertEqual(owner('POST', '/api/join', dict(login='old-id', password='id-password', shop='옛 가게', sector='병원'))[0], 200)
        self.assertEqual(owner.member('shops')[1]['shops'][0]['shop'], '옛 가게')
        with patch.object(members, 'TRIALS', 1):
            self.assertEqual(Browser().member('trial')[0], 429)
        with p.database() as db:
            login = db.execute("SELECT login FROM businesses WHERE login LIKE 't:%'").fetchone()[0]
        self.assertEqual(owner('POST', '/api/login', dict(login=login, password='whatever-pass'))[0], 422)

    def test_pages(self):
        self.assertIn('/portal/login.js', self.web('GET', '/login')[1].decode())
        for path in ('/portal/login.js', '/portal/login.css'):
            self.assertEqual(self.web('GET', path)[0], 200)
        self.assertIn('data-login="/login"', self.web('GET', '/app')[1].decode())

    def test_caller_first_and_owner_entry(self):
        def check(role):
            self.assertEqual(self.web.member('access'), (200, {'role': role}))
            self.assertIn(b'/talk/main.js', self.web('GET', '/')[1])
        check('guest')
        self.assertEqual(self.web('GET', '/business')[0], 200)
        status, state = self.web.member('enroll', phone=PHONE, name='고객', code=self.code(),
                                       password='first-pass', terms=True, privacy=True)
        self.assertEqual((status, state['shops']), (200, []))
        check('member')
        self.assertEqual(self.web('GET', '/api/me')[0], 401)
        self.assertEqual(self.web.member('add', shop='내 매장', sector='병원')[0], 200)
        check('owner')
        self.assertEqual(self.web('GET', '/business')[0], 307)
        self.web('POST', '/api/logout')
        check('guest')


if __name__ == '__main__':
    unittest.main()
