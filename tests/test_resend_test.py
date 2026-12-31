"""The e-mail address of the API test page: docs/callharu-api-test/external.md, section 20."""
import os
import unittest
from unittest import mock

from fastapi import HTTPException

from app.tools import resend_test


class Mail(unittest.TestCase):
    def setUp(self):
        routes = self.routes = {}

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
        resend_test.install(Portal, lambda db, uid: self.open)
        self.asked = []
        patch = mock.patch.object(resend_test, 'sent', 0)
        patch.start()
        self.addCleanup(patch.stop)
        self.send = ('POST', '/api/api-test/email')

    def status(self, key, *args):
        with self.assertRaises(HTTPException) as error:
            self.routes[key](*args)
        return error.exception.status_code

    def answers(self, data):
        def ask(method, path, body=None):
            self.asked.append((method, path, body))
            return data
        return mock.patch.object(resend_test, 'ask', ask)

    def test_only_an_allowed_address_and_only_a_few_times(self):
        allow = mock.patch.dict(os.environ, {'CG_MAIL_ALLOW': 'Owner@Shop.test', 'CG_RESEND_FROM': ''})
        with self.answers({'id': 'm1'}):
            self.open = False
            self.assertEqual(self.status(self.send, None, {'to': 'owner@shop.test'}), 404)
            self.open = True
            with mock.patch.dict(os.environ, {'CG_MAIL_ALLOW': ''}), mock.patch.object(resend_test, 'sent', 0):
                self.assertEqual(self.routes[self.send](None, {'to': 'anyone@shop.test'})['id'], 'm1')    # no list: anyone
                self.assertEqual(self.status(self.send, None, {'to': 'not an address'}), 422)
            self.asked.clear()
            with allow:
                for body in ({'to': 'other@shop.test'}, {'to': 'a@b.c, owner@shop.test'}, {},
                             {'to': 'owner@shop.test', 'subject': 'a\nBcc: x@y.z'}, {'to': 'owner@shop.test', 'text': ' '}):
                    self.assertEqual(self.status(self.send, None, body), 422, body)
                self.assertEqual(self.asked, [])
                answer = self.routes[self.send](None, {'to': ' OWNER@shop.test ', 'text': '안녕하세요'})
                self.assertEqual(answer, {'provider': 'resend', 'id': 'm1'})
                body = self.asked[0][2]
                self.assertEqual((body['from'], body['to'], body['subject'], body['text']),
                                 (resend_test.SENDER, ['owner@shop.test'], resend_test.SUBJECT, '안녕하세요'))
                for _ in range(resend_test.RUNS - 1):
                    self.routes[self.send](None, {'to': 'owner@shop.test'})
                self.assertEqual(self.status(self.send, None, {'to': 'owner@shop.test'}), 503)
                self.assertEqual(len(self.asked), resend_test.RUNS)

    def test_only_a_message_that_may_have_gone_out_counts(self):
        for code, counted in ((503, 0), (502, 1)):
            def ask(*args, code=code):
                raise HTTPException(code)
            with mock.patch.object(resend_test, 'sent', 0), mock.patch.object(resend_test, 'ask', ask), \
                    mock.patch.dict(os.environ, {'CG_MAIL_ALLOW': 'owner@shop.test'}):
                self.assertEqual(self.status(self.send, None, {'to': 'owner@shop.test'}), code)
                self.assertEqual(resend_test.sent, counted)

    def test_without_a_key_nothing_is_asked(self):
        with mock.patch.dict(os.environ, {'CG_RESEND_API_KEY': ''}):
            with self.assertRaises(HTTPException) as error:
                resend_test.ask('GET', '/emails/x')
            self.assertEqual(error.exception.status_code, 503)

    def test_a_delivered_message_is_told_from_one_on_its_way(self):
        result = ('GET', '/api/api-test/email/{mail_id}')
        with self.answers({'last_event': 'delivered'}):
            self.assertTrue(self.routes[result]('49a3999c-0ce1-4ea6-ab68-afcd6dc2e794', None)['delivered'])
        with self.answers({'last_event': 'sent'}):
            self.assertFalse(self.routes[result]('49a3999c-0ce1-4ea6-ab68-afcd6dc2e794', None)['delivered'])
            self.assertEqual(self.status(result, '../x', None), 422)


if __name__ == '__main__':
    unittest.main()
