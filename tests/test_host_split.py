"""Each address serves its own pages only (shared/config/hosts.py, docs/callharu-domain/stage3-host-split.md)."""
import asyncio
import os
import re
import unittest
from unittest.mock import patch

from shared.config import hosts

NAMES = dict(CG_HOST_HOME='home.test', CG_HOST_APP='app.test', CG_HOST_ADMIN='admin.test', CG_HOST_TEL='tel.test')


async def inner(scope, receive, send):
    if scope['type'] == 'websocket':
        await send({'type': 'websocket.accept'})
        return
    await send({'type': 'http.response.start', 'status': 200, 'headers': []})
    await send({'type': 'http.response.body', 'body': b'served'})


def ask(host, path, method='GET', kind='http', query=b''):
    """(status, location) the gate answers; 200 when the request reaches the program."""
    sent = []

    async def receive():
        return {'type': 'websocket.connect' if kind == 'websocket' else 'http.request'}

    async def send(message):
        sent.append(message)
    scope = dict(type=kind, path=path, query_string=query, headers=[(b'host', host.encode())])
    if kind == 'http':
        scope['method'] = method
    asyncio.run(hosts.Gate(inner)(scope, receive, send))
    if kind == 'websocket':
        return sent[0]['type'], None
    return sent[0]['status'], dict(sent[0]['headers']).get(b'location', b'').decode() or None


class Routes(unittest.TestCase):
    def test_every_served_path_has_a_rule(self):
        # A new page must be given to an address, or it is served on the management one only.
        from service import main
        paths = set()

        def walk(routes, prefix=''):
            for r in routes:
                path = prefix + getattr(r, 'path', '')
                if type(r).__name__ == 'Mount' and getattr(r, 'routes', None) is not None:
                    walk(r.routes, path)
                else:
                    paths.add(re.sub(r'\{[^}]+\}', 'x1', path))
        walk(main.app.routes)
        self.assertGreater(len(paths), 200)
        self.assertEqual(sorted(p for p in paths if hosts.rule(p) is None), [])

    def test_pages_load_what_their_address_serves(self):
        # The files of each role name only paths that its own address serves (pages are sent on).
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        known = {(hosts.HOME, '/api/logout'),    # only once signed in, which never happens on this address
                 (hosts.HOME, '/api/member'),    # the same: a member's own details for the forms (learn in site.js)
                 (hosts.ADMIN, '/phone/stream')}  # shown as text: the address KAT Cloud calls
        literal = re.compile(r'''["'`(]((?:/[A-Za-z0-9_.-]+)+)''')
        blocked = set()
        for role in (hosts.HOME, hosts.APP, hosts.ADMIN):
            for file in (root / role).rglob('*'):
                if file.suffix not in ('.js', '.html', '.css') or file.name == 'api_test.js':   # the API test page: the tunnel only
                    continue
                for path in literal.findall(file.read_text(encoding='utf8')):
                    found = hosts.rule(path)
                    if found and role not in found[0] and not found[1] and (role, path) not in known:
                        blocked.add((file.name, path))
        self.assertEqual(sorted(blocked), [])

    def test_the_program_has_the_gate(self):
        from service import main
        self.assertIn(hosts.Gate, [m.cls for m in main.app.user_middleware])


class Split(unittest.TestCase):
    @patch.dict(os.environ, CG_HOST_TALK='talk.test')
    def test_standalone_talk_can_only_prepare_calls(self):
        self.assertEqual(ask('talk.test','/api/talk/phone','POST')[0],200)
        for path in ('/api/login','/api/member','/admin/ready','/phone/stream'):
            self.assertEqual(ask('talk.test',path,'POST')[0],404)

    def setUp(self):
        env = patch.dict(os.environ, NAMES)
        env.start()
        self.addCleanup(env.stop)

    def test_each_address_serves_its_own(self):
        for host, path in [('home.test', '/'), ('home.test', '/faq'), ('home.test', '/site.js'),
                           ('home.test', '/haru-audio/haru-01.mp3'), ('home.test', '/api/apply'),
                           ('home.test', '/api/appointment'), ('home.test', '/portal/appointment.js'),
                           ('app.test', '/app'), ('app.test', '/login'), ('app.test', '/leads'),
                           ('app.test', '/api/store-booking/list'), ('app.test', '/api/desk'),
                           ('app.test', '/store-feedback'), ('app.test', '/portal/site.css'), ('app.test', '/haru.css'),
                           ('app.test', '/haru-logo.png'),
                           ('admin.test', '/admin'), ('admin.test', '/admin/console.js'),
                           ('admin.test', '/policy-auth/login'), ('admin.test', '/project-options/3/members'),
                           ('admin.test', '/calls'), ('admin.test', '/sidebar.js'),
                           ('admin.test', '/PretendardVariable.woff2'), ('tel.test', '/phone/stream'),
                           ('APP.test:443', '/app')]:
            with self.subTest(host=host, path=path):
                self.assertEqual(ask(host, path), (200, None))
        self.assertEqual(ask('app.test', '/api/login', 'POST'), (200, None))
        self.assertEqual(ask('tel.test', '/phone/stream', kind='websocket'), ('websocket.accept', None))
        self.assertEqual(ask('admin.test', '/phone/admin/compare', kind='websocket'), ('websocket.accept', None))

    def test_a_page_is_sent_to_its_address(self):
        for host, path, to in [('home.test', '/app', 'https://app.test/app'),
                               ('home.test', '/login', 'https://app.test/login'),
                               ('home.test', '/admin', 'https://admin.test/admin'),
                               ('admin.test', '/app', 'https://app.test/app'),
                               ('admin.test', '/leads', 'https://app.test/leads'),
                               ('app.test', '/admin', 'https://admin.test/admin'),
                               ('app.test', '/calls', 'https://admin.test/calls'),
                               ('app.test', '/faq', 'https://home.test/faq'),
                               ('app.test', '/', '/app'), ('admin.test', '/', '/admin')]:
            with self.subTest(host=host, path=path):
                self.assertEqual(ask(host, path), (307, to))
        self.assertEqual(ask('home.test', '/app', query=b'join=1'), (307, 'https://app.test/app?join=1'))

    def test_the_rest_is_not_served(self):
        for host, path, method in [('home.test', '/api/login', 'POST'), ('home.test', '/api/store-booking/list', 'GET'),
                                   ('home.test', '/policy-auth/status', 'GET'), ('home.test', '/admin/console.js', 'GET'),
                                   ('home.test', '/app', 'POST'), ('app.test', '/policy-auth/login', 'POST'),
                                   ('app.test', '/project-options', 'GET'), ('app.test', '/site.js', 'GET'), ('admin.test', '/haru.css', 'GET'),
                                   ('admin.test', '/api/me', 'GET'), ('admin.test', '/api/leads', 'GET'),
                                   ('admin.test', '/phone/stream', 'GET'), ('app.test', '/phone/stream', 'GET'),
                                   ('home.test', '/no-such-page', 'GET'), ('app.test', '/no-such-page', 'GET'),
                                   ('tel.test', '/', 'GET'), ('tel.test', '/admin', 'GET'), ('tel.test', '/app', 'GET'),
                                   ('tel.test', '/admin/console.js', 'GET'), ('tel.test', '/api/options', 'GET'),
                                   ('tel.test', '/policy-auth/status', 'GET'), ('tel.test', '/portal/site.css', 'GET')]:
            with self.subTest(host=host, path=path):
                self.assertEqual(ask(host, path, method), (404, None))
        self.assertEqual(ask('app.test', '/phone/stream', kind='websocket'), ('websocket.close', None))
        self.assertEqual(ask('tel.test', '/phone/admin/compare', kind='websocket'), ('websocket.close', None))
        self.assertEqual(ask('home.test', '/operator/1/key', kind='websocket'), ('websocket.close', None))

    def test_other_addresses_are_left_alone(self):
        # A developer's PC, the SSH tunnel and the program calling itself (app/customers/lead_desk.py).
        for host in ('127.0.0.1:8027', '127.0.0.1:8017', 'localhost:8030', 'testserver', ''):
            for path in ('/', '/app', '/admin', '/policy-auth/login', '/api/me', '/phone/stream'):
                self.assertEqual(ask(host, path), (200, None))

    def test_links_go_to_the_role_address(self):
        self.assertEqual(hosts.address(hosts.APP, 'old.test'), 'app.test')
        self.assertEqual(hosts.address(hosts.HOME, 'old.test'), 'home.test')


class Shared(unittest.TestCase):
    """The public page and the shop's pages on one address (dev.callharu.kr, callharu.kr)."""

    def setUp(self):
        env = patch.dict(os.environ, dict(NAMES, CG_HOST_APP='home.test'))
        env.start()
        self.addCleanup(env.stop)

    def test_one_address_serves_both(self):
        for path in ('/', '/faq', '/site.js', '/api/apply', '/app', '/login', '/leads', '/store-feedback',
                     '/api/me', '/api/member', '/api/store-booking/list', '/haru.css', '/portal/site.css'):
            with self.subTest(path=path):
                self.assertEqual(ask('home.test', path), (200, None))
        self.assertEqual(ask('home.test', '/api/login', 'POST'), (200, None))
        self.assertEqual(ask('home.test', '/api/logout', 'POST'), (200, None))

    def test_the_other_addresses_stay_apart(self):
        self.assertEqual(ask('home.test', '/admin'), (307, 'https://admin.test/admin'))
        self.assertEqual(ask('admin.test', '/app'), (307, 'https://home.test/app'))
        self.assertEqual(ask('admin.test', '/faq'), (307, 'https://home.test/faq'))
        self.assertEqual(ask('admin.test', '/'), (307, '/admin'))
        for host, path, method in [('home.test', '/policy-auth/status', 'GET'), ('home.test', '/admin/console.js', 'GET'),
                                   ('home.test', '/phone/stream', 'GET'), ('admin.test', '/api/login', 'POST'),
                                   ('tel.test', '/app', 'GET'), ('tel.test', '/', 'GET')]:
            with self.subTest(host=host, path=path):
                self.assertEqual(ask(host, path, method), (404, None))

    def test_the_earlier_shop_address_is_not_named(self):
        # app.test is no longer one of the server's addresses, so the gate does not look at it;
        # the pages themselves refuse an address the server does not name (CG_PUBLIC_HOST).
        self.assertNotIn('app.test', hosts.hosts())
        self.assertEqual(hosts.address(hosts.APP, 'old.test'), 'home.test')

    def test_the_public_page_signs_in_on_its_own_address(self):
        from app import callharu_portal
        landing = next(r.endpoint for r in callharu_portal.app.routes if getattr(r, 'path', '') == '/')
        html = landing().body.decode('utf8')
        self.assertIn('data-login="/login"', html)
        self.assertNotIn('data-join=', html)
        with patch.dict(os.environ, NAMES):   # the shop's pages on an address of their own
            html = landing().body.decode('utf8')
        self.assertIn('data-login="https://app.test/login" data-join="https://app.test/login#join"', html)


class Off(unittest.TestCase):
    def test_nothing_changes_without_the_settings(self):
        with patch.dict(os.environ):
            for key in NAMES:
                os.environ.pop(key, None)
            self.assertEqual(hosts.hosts(), {})
            for host in ('home.test', 'app.test', 'admin.test', 'tel.test'):
                for path in ('/', '/app', '/admin', '/policy-auth/login', '/api/me'):
                    self.assertEqual(ask(host, path), (200, None))
            self.assertEqual(hosts.address(hosts.APP, 'old.test'), 'old.test')

    def test_one_named_address_alone(self):
        # Only the addresses that are named are held to their role.
        with patch.dict(os.environ, CG_HOST_TEL='tel.test'):
            for key in ('CG_HOST_HOME', 'CG_HOST_APP', 'CG_HOST_ADMIN'):
                os.environ.pop(key, None)
            self.assertEqual(ask('tel.test', '/admin'), (404, None))
            self.assertEqual(ask('tel.test', '/app'), (404, None))
            self.assertEqual(ask('other.test', '/admin'), (200, None))


if __name__ == '__main__':
    unittest.main()
