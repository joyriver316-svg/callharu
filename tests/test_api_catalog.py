"""The API catalog behind the /api-test page: sound, complete, and shown only on a development server."""
import os
import sqlite3
import unittest
from unittest import mock

from fastapi import HTTPException

from portal import api_test


def registered(routes, prefix=''):
    """Every (method, path) the server answers, mounted applications included."""
    for route in routes:
        inner = getattr(getattr(route, 'app', None), 'routes', None)
        if inner is not None:
            yield from registered(inner, prefix + route.path)
        elif type(route).__name__ == 'APIWebSocketRoute':
            yield 'WS', prefix + route.path
        else:
            for method in (getattr(route, 'methods', None) or ()):
                if method not in ('HEAD', 'OPTIONS'):
                    yield method, prefix + route.path


class Catalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = api_test.catalog()
        cls.items = [item for group in cls.groups for item in group['items']]

    def test_every_file_follows_the_format(self):
        self.assertEqual(api_test.problems(self.groups), [])

    def test_outside_services_are_named_and_marks_are_checked(self):
        # docs/callharu-api-test/external.md
        services = api_test.services()
        ids = [s['id'] for s in services]
        self.assertEqual(len(ids), len(set(ids)))
        for s in services:
            self.assertTrue(any(s['id'] in item.get('uses', []) + item.get('later', []) for item in self.items), s['id'] + ' has no item')
        item = dict(id='x', name='n', desc='d', path='/x', method='GET')
        services = [{k: v for k, v in s.items() if k != 'unset'} for s in services]
        group = lambda **more: [dict(group='g', auth='store', items=[dict(item, **more)])]
        self.assertEqual(api_test.problems(group(uses=['model']), services), [])
        self.assertTrue(api_test.problems(group(uses=['telepathy']), services))
        self.assertTrue(api_test.problems(group(later='sms'), services))
        self.assertTrue(api_test.problems(group(), [dict(services[0], unset=['missing.item'])]))

    def test_groups_have_distinct_names(self):
        names = [group['group'] for group in self.groups]
        self.assertEqual(len(names), len(set(names)))

    def test_what_must_not_run_by_itself_is_manual(self):
        # docs/callharu-api-test/design.md, section 6.
        for item in self.items:
            if item['method'] == 'WS' or item['path'] in ('/api/logout', '/api/join', '/policy-auth/logout'):
                self.assertEqual(item.get('mode'), 'manual', item['id'])

    def test_every_address_of_the_server_is_listed_and_none_is_made_up(self):
        from admin import phone_server   # the whole server: management pages with the portal mounted
        server = set(registered(phone_server.app.routes))
        listed = {api_test.route(item) for item in self.items}
        self.assertEqual(sorted(server - listed), [], 'on the server but not in portal/api_catalog')
        self.assertEqual(sorted(listed - server), [], 'in portal/api_catalog but not on the server')


class Gate(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('CREATE TABLE businesses(id INTEGER PRIMARY KEY,login TEXT)')
        self.db.executemany('INSERT INTO businesses VALUES(?,?)', [(1, 'admin'), (2, 'shop1'), (3, 'tester')])

    def allowed(self, uid, **env):
        with mock.patch.dict(os.environ, env):
            for name in ('CALLHARU_API_TEST', 'CALLHARU_API_TEST_LOGIN'):
                if name not in env:
                    os.environ.pop(name, None)
            return api_test.allowed(self.db, uid)

    def test_off_unless_the_server_says_development(self):
        self.assertFalse(self.allowed(1))
        self.assertFalse(self.allowed(1, CALLHARU_API_TEST='0'))
        self.assertFalse(self.allowed(1, CALLHARU_API_TEST_LOGIN='admin'))

    def test_only_the_test_account(self):
        self.assertTrue(self.allowed(1, CALLHARU_API_TEST='1'))
        self.assertFalse(self.allowed(2, CALLHARU_API_TEST='1'))
        self.assertFalse(self.allowed(99, CALLHARU_API_TEST='1'))
        self.assertTrue(self.allowed(3, CALLHARU_API_TEST='1', CALLHARU_API_TEST_LOGIN='tester'))
        self.assertFalse(self.allowed(1, CALLHARU_API_TEST='1', CALLHARU_API_TEST_LOGIN='tester'))

    def test_page_and_catalog_do_not_exist_elsewhere(self):
        routes = {}

        class App:
            def get(self, path):
                return lambda handler: routes.setdefault(path, handler)

        class Portal:
            app, WEB = App(), api_test.FOLDER.parent
            database = staticmethod(lambda: mock.MagicMock())
            current = staticmethod(lambda db, request: (2, {}))
        api_test.install(Portal)
        with mock.patch.dict(os.environ, {'CALLHARU_API_TEST': ''}):
            with self.assertRaises(HTTPException) as page:
                routes['/api-test']()
            self.assertEqual(page.exception.status_code, 404)
        with mock.patch.object(api_test, 'allowed', return_value=False):
            with self.assertRaises(HTTPException) as listing:
                routes['/api/api-test/catalog'](None)
            self.assertEqual(listing.exception.status_code, 404)
        with mock.patch.object(api_test, 'allowed', return_value=True):
            self.assertIn('groups', routes['/api/api-test/catalog'](None))


if __name__ == '__main__':
    unittest.main()
