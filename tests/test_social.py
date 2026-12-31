"""Sign-in with Kakao, Naver or Google, tied to a member's mobile number once (app/settings/social.py, app/settings/members.py)."""
import asyncio
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from app import callharu_portal as p
from app.customers import lead_alerts
from app.settings import members, social
from app.messages import store_sms

KEYS = {'CALLHARU_CODE_SOLAPI_KEY': 'k', 'CALLHARU_CODE_SOLAPI_SECRET': 's', 'CALLHARU_CODE_SOLAPI_SENDER': '0212345678',
        'CALLHARU_SOCIAL_KAKAO_ID': 'kakao-id', 'CALLHARU_SOCIAL_GOOGLE_ID': 'google-id',
        'CALLHARU_SOCIAL_GOOGLE_SECRET': 'google-secret', 'CALLHARU_SOCIAL_NAVER_ID': 'naver-id'}
PHONE = '01055550001'


class Browser:
    """Keeps every cookie, and follows no redirect: (status, body, where it was sent on to)."""

    def __init__(self):
        self.cookies = {}

    def __call__(self, method, path, body=None):
        url, raw = urlsplit(path), json.dumps(body or {}).encode()
        cookie = '; '.join(f'{k}={v}' for k, v in self.cookies.items())
        headers = [(b'host', b'127.0.0.1:8017'), (b'cookie', cookie.encode()), (b'origin', b'http://127.0.0.1:8017'),
                   (b'x-callharu', b'1'), (b'content-type', b'application/json'), (b'content-length', str(len(raw)).encode())]
        scope = dict(type='http', asgi={'version': '3.0'}, http_version='1.1', method=method, scheme='http', path=url.path,
                     raw_path=url.path.encode(), query_string=url.query.encode(), root_path='', headers=headers,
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
        location = None
        for name, value in sent[0]['headers']:
            if name == b'set-cookie':
                key, _, kept = value.decode().split(';')[0].partition('=')
                if 'Max-Age=0' in value.decode() or not kept.strip('"'):
                    self.cookies.pop(key, None)
                else:
                    self.cookies[key] = kept
            if name == b'location':
                location = value.decode()
        data = b''.join(m.get('body', b'') for m in sent[1:])
        try:
            data = json.loads(data)
        except ValueError:
            pass
        return sent[0]['status'], data, location

    def member(self, action, **body):
        return self('POST', '/api/member', dict(body, action=action))[:2]


class Social(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.texts, self.clock, self.asked = [], 1_800_000_000, []
        self.who = ('kakao-user-1', '김하루')

        def identify(*a):
            self.asked.append(a)
            if isinstance(self.who, Exception):
                raise self.who
            return self.who
        for patcher in (patch.object(p, 'DB', Path(folder.name) / 'social.sqlite'), patch.dict(os.environ, KEYS),
                        patch.object(p, 'now', lambda: self.clock), patch.object(social, 'identify', identify),
                        patch.object(store_sms, 'solapi_send', lambda *a: self.texts.append(a))):
            patcher.start()
            self.addCleanup(patcher.stop)
        with p.database() as db:
            db.executescript(p.SCHEMA + lead_alerts.SCHEMA)
        self.web = Browser()

    def code(self, phone=PHONE, web=None):
        self.clock += members.WAIT
        self.assertEqual((web or self.web).member('code', phone=phone)[0], 200)
        return re.search(r'\d{6}', self.texts[-1][4])[0]

    def back(self, service='kakao', web=None):
        """Through the service and back: where our callback sends the browser."""
        web = web or self.web
        status, _, there = web('GET', f'/api/social/{service}/start')
        self.assertEqual(status, 303)
        state = parse_qs(urlsplit(there).query)['state'][0]
        return web('GET', f'/api/social/{service}/callback?code=abc&state={state}')[2]

    def test_only_services_with_keys_are_offered(self):
        # Naver has an ID but no secret; Kakao needs none.
        self.assertIn('data-social="kakao,google"', self.web('GET', '/login')[1].decode())
        self.assertEqual(self.web('GET', '/api/social/naver/start')[0], 404)
        self.assertEqual(self.web('GET', '/api/social/apple/start')[0], 404)
        with patch.dict(os.environ, {'CALLHARU_SOCIAL_KAKAO_ID': '', 'CALLHARU_SOCIAL_GOOGLE_ID': ''}):
            self.assertNotIn('data-social', self.web('GET', '/login')[1].decode())

    def test_start_sends_the_browser_to_the_service(self):
        status, _, there = self.web('GET', '/api/social/google/start')
        url, query = urlsplit(there), parse_qs(urlsplit(there).query)
        self.assertEqual((status, url.netloc, query['client_id'], query['scope']), (303, 'accounts.google.com', ['google-id'], ['openid profile']))
        self.assertEqual(query['redirect_uri'], ['http://127.0.0.1:8017/api/social/google/callback'])
        self.assertEqual(query['state'], [self.web.cookies[members.SOCIAL]])

    def test_a_reply_nobody_asked_for_is_refused(self):
        self.web('GET', '/api/social/kakao/start')
        self.assertEqual(self.web('GET', '/api/social/kakao/callback?code=abc&state=someone-elses')[2], '/login#social-fail')
        self.assertEqual(Browser()('GET', '/api/social/kakao/callback?code=abc&state=')[2], '/login#social-fail')
        self.web('GET', '/api/social/kakao/start')
        state = self.web.cookies[members.SOCIAL]
        self.assertEqual(self.web('GET', f'/api/social/kakao/callback?error=access_denied&state={state}')[2], '/login#social-fail')
        self.assertEqual(self.asked, [])
        self.who = OSError('service is down')
        self.assertEqual(self.back(), '/login#social-fail')
        self.assertEqual((len(self.asked), self.web('GET', '/api/me')[0]), (1, 401))

    def test_new_person_ties_a_number_and_opens_a_shop(self):
        self.assertEqual(self.back(), '/login#link')
        self.assertEqual(self.web('GET', '/api/me')[0], 401)
        self.assertEqual(self.web.member('social'), (200, dict(service='카카오', name='김하루')))
        code = self.code()
        wrong = '000000' if code != '000000' else '111111'
        self.assertEqual(self.web.member('link', phone=PHONE, code=wrong)[0], 422)
        self.assertEqual(self.web.member('link', phone=PHONE, code=code), (200, dict(need='join')))
        shop = dict(name='김하루', shop='하루헤어', sector='미용실')
        self.assertEqual(self.web.member('link', phone=PHONE, code=code, terms=True, privacy=False, **shop)[0], 422)
        # The business number is optional, but a wrong one is refused and the code stays good.
        self.assertEqual(self.web.member('link', phone=PHONE, code=code, terms=True, privacy=True, business='123-45-67890', **shop)[0], 422)
        status, state = self.web.member('link', phone=PHONE, code=code, terms=True, privacy=True, business='220-81-62517', **shop)
        self.assertEqual((status, state['phone'], [s['shop'] for s in state['shops']]), (200, PHONE, ['하루헤어']))
        self.assertEqual(state['business'], '2208162517')
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['shop'], '하루헤어')
        self.assertNotIn(members.SOCIAL, self.web.cookies)
        # The code and the sign-in under way are both used up.
        self.assertEqual(self.web.member('link', phone=PHONE, code=code)[0], 422)
        # From now on the button alone signs in, on any browser.
        other = Browser()
        self.assertEqual(self.back(web=other), '/login#social')
        self.assertEqual(other('GET', '/api/me')[1]['profile']['shop'], '하루헤어')
        self.assertEqual(len(self.texts), 1)

    def test_member_by_number_ties_an_account_and_keeps_the_password(self):
        body = dict(phone=PHONE, password='first-pass', name='시험', shop='봄날학원', sector='학원', terms=True, privacy=True)
        self.assertEqual(self.web.member('join', code=self.code(), **body)[0], 200)
        other = Browser()
        self.who = ('google-user-9', '')
        self.assertEqual(self.back('google', other), '/login#link')
        status, state = other.member('link', phone='010-5555-0001', code=self.code(web=other))
        self.assertEqual((status, [s['shop'] for s in state['shops']]), (200, ['봄날학원']))
        self.assertEqual(self.web('GET', '/api/me')[0], 200)   # the browser signed in by number stays signed in
        self.assertEqual(Browser().member('login', phone=PHONE, password='first-pass')[0], 200)
        # A second service for the same member, and another person's account stays another member.
        self.who = ('kakao-user-1', '시험')
        third = Browser()
        self.assertEqual(self.back(web=third), '/login#link')
        self.assertEqual(third.member('link', phone=PHONE, code=self.code(web=third))[0], 200)
        self.who = ('kakao-user-2', '남')
        self.assertEqual(self.back(web=Browser()), '/login#link')
        with p.database() as db:
            rows = db.execute('SELECT account,phone FROM member_socials ORDER BY account').fetchall()
        self.assertEqual([tuple(r) for r in rows], [('google:google-user-9', PHONE), ('kakao:kakao-user-1', PHONE)])

    def test_nothing_to_tie_without_a_sign_in_under_way(self):
        self.assertEqual(self.web.member('social')[0], 422)
        self.assertEqual(self.web.member('link', phone=PHONE, code=self.code())[0], 422)
        self.assertEqual(self.back(), '/login#link')
        self.clock += members.PENDING + 1
        self.assertEqual(self.web.member('social')[0], 422)
        self.assertEqual(self.web.member('link', phone=PHONE, code=self.code())[0], 422)
        with p.database() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM member_socials').fetchone()[0], 0)

    def test_each_service_says_who_in_its_own_way(self):
        answers = {'kakao': dict(id=4242, kakao_account=dict(profile=dict(nickname='하루'))),
                   'naver': dict(response=dict(id='nv-AbC_12', name='김네이버')),
                   'google': dict(sub='1099', name='Kim Google')}
        calls = []

        def ask(url, form=None, bearer=None):
            calls.append((url, form, bearer))
            return dict(access_token='token-1') if form else answers[service]
        with patch.dict(os.environ, {'CALLHARU_SOCIAL_NAVER_SECRET': 'naver-secret'}), patch.object(social, 'ask', ask):
            real = self.real_identify   # setUp replaced social.identify
            for service, expected in (('kakao', ('4242', '하루')), ('naver', ('nv-AbC_12', '김네이버')), ('google', ('1099', 'Kim Google'))):
                self.assertEqual(real(service, 'code-1', 'https://x/cb', 'state-1'), expected)
            self.assertNotIn('client_secret', calls[0][1])                        # Kakao without a secret
            self.assertEqual((calls[2][1]['client_secret'], calls[2][1]['state']), ('naver-secret', 'state-1'))
            self.assertEqual({c[2] for c in calls if not c[1]}, {'token-1'})
            answers['google'] = dict(name='no id')
            self.assertRaises(ValueError, real, 'google', 'code-1', 'https://x/cb', 'state-1')

    real_identify = staticmethod(social.identify)


if __name__ == '__main__':
    unittest.main()
