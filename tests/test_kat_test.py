"""KAT Cloud addresses of the API test page: docs/callharu-api-test/external.md, section 19."""
import os
import unittest
from unittest import mock

from fastapi import HTTPException

from app.tools import kat_test


class Kat(unittest.TestCase):
    def setUp(self):
        self.routes = {}
        routes = self.routes

        class App:
            def get(self, path):
                return lambda handler: routes.setdefault(('GET', path), handler)

            def post(self, path):
                return lambda handler: routes.setdefault(('POST', path), handler)

        class Portal:
            app = App()
            database = staticmethod(lambda: mock.MagicMock())
            current = staticmethod(lambda db, request: (2, {}))
        self.open = True
        kat_test.install(Portal, lambda db, uid: self.open)
        self.asked = []
        for patch in (mock.patch.object(kat_test, 'placed', 0), mock.patch.object(kat_test, 'group_id', 7)):
            patch.start()
            self.addCleanup(patch.stop)

    def status(self, key, *args):
        with self.assertRaises(HTTPException) as error:
            self.routes[key](*args)
        return error.exception.status_code

    def answers(self, data):
        def ask(method, path, body=None, headers=None):
            self.asked.append((method, path, body))
            return data
        return mock.patch.object(kat_test, 'ask', ask)

    def test_nobody_but_the_test_account(self):
        self.open = False
        with self.answers({}):
            for (method, path), handler in self.routes.items():
                args = ['x'] * ('{' in path) + [None] + [{}] * (path.endswith('/call'))
                self.assertEqual(self.status((method, path), *args), 404, path)
        self.assertEqual(self.asked, [])

    def test_without_a_key_nothing_is_asked(self):
        with mock.patch.dict(os.environ, {'CG_KAT_API_KEY': ''}):
            self.assertEqual(self.status(('GET', '/api/api-test/kat/key'), None), 503)

    def test_numbers_are_answered_with_the_middle_hidden(self):
        with self.answers([{'id': 1, 'phoneNumber': '07012345678', 'displayName': '가', 'isPrimary': True}]):
            self.assertEqual(self.routes[('GET', '/api/api-test/kat/numbers')](None)['numbers'][0]['number'], '070****5678')
        with self.answers({'total': 1, 'data': [{'fromNumber': '01012345678', 'toNumber': '07012345678', 'summary': 'secret'}]}):
            row = self.routes[('GET', '/api/api-test/kat/calls')](None)['calls'][0]
            self.assertEqual((row['caller'], row['callee']), ('010****5678', '070****5678'))
            self.assertNotIn('secret', str(row))

    def test_what_kat_wraps_is_unwrapped(self):
        class Answer:
            status = 200
            read = staticmethod(lambda: b'{"code":"0","message":"ok","result":{"name":"k"}}')

        class Conn:
            def __init__(self, *args, **kwargs): pass
            connect = request = close = lambda self, *args: None
            getresponse = lambda self: Answer
        with mock.patch.dict(os.environ, {'CG_KAT_API_KEY': 'k'}), mock.patch.object(kat_test.http.client, 'HTTPSConnection', Conn):
            self.assertEqual(kat_test.ask('GET', '/auth-check'), {'name': 'k'})

    def test_the_way_calls_reach_the_server_is_shown_without_the_address(self):
        with mock.patch.dict(os.environ, {'CG_KAT_SENDER': '070-1111-2222'}), \
                self.answers({'mode': 'WEBSOCKET', 'sipTrunk': None, 'stream': {'streamUrl': 'wss://tel.example/phone/stream?x=1', 'codec': 'PCMU'}}):
            answer = self.routes[('GET', '/api/api-test/kat/routing')](None)
        self.assertEqual((answer['mode'], answer['streamHost'], answer['sipTrunk'], answer['number']), ('WEBSOCKET', 'tel.example', False, '070****2222'))

    def test_a_delivered_message_is_told_from_one_that_is_not(self):
        result = self.routes[('GET', '/api/api-test/kat/messages/{chat_id}')]
        with self.answers({'sendStatus': 'SUCCESS', 'resultStatus': '4100'}):
            self.assertTrue(result('a' * 32, None)['delivered'])
        with self.answers({'sendStatus': 'SUCCESS'}):
            self.assertFalse(result('a' * 32, None)['delivered'])
            self.assertEqual(self.status(('GET', '/api/api-test/kat/messages/{chat_id}'), '../x', None), 422)

    def test_a_call_goes_only_to_an_allowed_number_and_only_a_few_times(self):
        call = ('POST', '/api/api-test/kat/call')
        ready = {'CG_CALL_ALLOW': '010-1234-5678', 'CG_KAT_SENDER': '07011112222',
                 'CG_KAT_STREAM_URL': 'wss://tel-dev.callharu.kr/phone/stream'}
        with self.answers({'callId': 'c1', 'status': 'queued'}):
            with mock.patch.dict(os.environ, dict(ready, CG_CALL_ALLOW='')):
                self.assertEqual(self.status(call, None, {'to': '01012345678'}), 503)      # no list: nobody
            with mock.patch.dict(os.environ, dict(ready, CG_KAT_STREAM_URL='')):
                self.assertEqual(self.status(call, None, {'to': '01012345678'}), 503)
            with mock.patch.dict(os.environ, ready):
                self.assertEqual(self.status(call, None, {'to': '01000000000'}), 422)      # not on the list
                self.assertEqual(self.status(call, None, {}), 422)
                self.assertEqual(self.asked, [])
                self.assertEqual(self.routes[call](None, {'to': '010 1234 5678'})['callId'], 'c1')
                method, path, body = self.asked[0]
                self.assertEqual((method, path), ('POST', '/group/7/media-stream/calls'))
                self.assertEqual((body['from'], body['to'], body['timeLimit']), ('07011112222', '01012345678', kat_test.CALL_SECONDS))
                for _ in range(kat_test.CALL_RUNS - 1):
                    self.routes[call](None, {'to': '01012345678'})
                self.assertEqual(self.status(call, None, {'to': '01012345678'}), 503)      # the run's share is used up
                self.assertEqual(len(self.asked), kat_test.CALL_RUNS)

    def test_only_a_call_that_may_have_been_placed_counts(self):
        ready = {'CG_CALL_ALLOW': '01012345678', 'CG_KAT_SENDER': '07011112222', 'CG_KAT_STREAM_URL': 'wss://x/phone/stream'}
        for code, counted in ((503, 0), (502, 1)):
            def ask(*args, code=code):
                raise HTTPException(code)
            with mock.patch.object(kat_test, 'placed', 0), mock.patch.object(kat_test, 'ask', ask), mock.patch.dict(os.environ, ready):
                self.assertEqual(self.status(('POST', '/api/api-test/kat/call'), None, {'to': '01012345678'}), code)
                self.assertEqual(kat_test.placed, counted)


if __name__ == '__main__':
    unittest.main()
