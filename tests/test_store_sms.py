"""Paid booking messages. SOLAPI is replaced by a fake: nothing is ever sent from here."""
import json
import os
from shared.db import sqlstore
import unittest
from contextlib import contextmanager
from unittest import mock

from core.bookings import store_booking
from app.messages import store_sms
from app.messages.store_notifications import Rejected, Temporary

PHONE = '01055550000'
KEYS = {'CG_SMS_PROVIDER': 'solapi', 'CG_SOLAPI_KEY': 'k', 'CG_SOLAPI_SECRET': 's', 'CG_SOLAPI_SENDER': '02-000-0000',
        'CG_KAT_API_KEY': 'kk', 'CG_KAT_SENDER': '070-1234-5678'}
OK = {'groupInfo': {'groupId': 'G1', 'count': {'registeredSuccess': 1}}, 'failedMessageList': []}


class Sending(unittest.TestCase):
    def setUp(self):
        for name in ('CG_SMS_ALLOW', 'CG_SMS_DAILY_LIMIT'):
            os.environ.pop(name, None)
        for patch in (mock.patch.dict(os.environ, KEYS), mock.patch.object(store_sms, 'sent_today', return_value=0),
                      mock.patch('app.messages.store_sms.http.client.HTTPSConnection')):
            self.http = patch.start()
            self.addCleanup(patch.stop)
        self.conn = self.http.return_value
        self.answer(200, OK)

    def answer(self, status, body):
        response = self.conn.getresponse.return_value
        response.status, response.read.return_value = status, json.dumps(body).encode()

    def test_accepted_message_returns_the_group_id_and_lets_solapi_pick_the_type(self):
        self.assertEqual(store_sms.send(PHONE, '안내'), 'G1')
        method, path, payload, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ('POST', '/messages/v4/send-many/detail'))
        self.assertEqual(json.loads(payload), {'messages': [{'to': PHONE, 'from': '020000000', 'text': '안내'}]})
        self.http.assert_called_with('api.solapi.com', timeout=10)
        self.assertRegex(headers['Authorization'],
                         r'^HMAC-SHA256 apiKey=k, date=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ, salt=[0-9a-f]{32}, signature=[0-9a-f]{64}$')

    def test_rate_limit_and_no_connection_are_tried_again(self):
        self.answer(429, {'errorCode': 'TooManyRequests'})
        with self.assertRaises(Temporary):
            store_sms.send(PHONE, '안내')
        self.conn.connect.side_effect = ConnectionRefusedError
        self.conn.request.reset_mock()
        with self.assertRaises(Temporary):
            store_sms.send(PHONE, '안내')
        self.conn.request.assert_not_called()

    def test_refusals_are_final(self):
        for status, body in ((403, {'errorCode': 'SignatureDoesNotMatch'}),
                             (200, {'groupInfo': {'count': {'registeredSuccess': 0}},
                                    'failedMessageList': [{'statusCode': '3040'}]})):
            self.answer(status, body)
            with self.assertRaises(Rejected):
                store_sms.send(PHONE, '안내')

    def test_unclear_results_are_neither_retried_nor_called_refused(self):
        self.answer(502, {})
        with self.assertRaises(OSError):
            store_sms.send(PHONE, '안내')
        self.conn.getresponse.side_effect = TimeoutError
        with self.assertRaises(TimeoutError) as error:
            store_sms.send(PHONE, '안내')
        self.assertNotIsInstance(error.exception, (Temporary, Rejected))

    def test_kat_is_the_default_and_sends_from_the_shop_number(self):
        for answer in ('c' * 32, {'code': '0', 'message': 'Success', 'result': 'c' * 32}):
            self.answer(201, answer)
            with mock.patch.dict(os.environ, {'CG_SMS_PROVIDER': ''}):
                self.assertEqual(store_sms.send(PHONE, '안내'), 'c' * 32)
        self.http.assert_called_with('api.katcloud.kr', timeout=10)
        method, path, payload, headers = self.conn.request.call_args.args
        self.assertEqual((method, path, headers['x-api-key']), ('POST', '/message/send', 'kk'))
        self.assertEqual(json.loads(payload), {'fromPhoneNumber': '07012345678', 'toPhoneNumber': PHONE, 'content': '안내'})

    def test_kat_answers_follow_the_same_rules(self):
        with mock.patch.dict(os.environ, {'CG_SMS_PROVIDER': 'kat'}):
            for status, body, error in ((429, {'code': 'G429'}, Temporary), (402, {'code': 'CB001'}, Rejected),
                                        (404, {'code': 'CH001'}, Rejected), (503, {'code': 'CH002'}, OSError),
                                        (201, {'code': '0'}, ValueError)):
                self.answer(status, body)
                with self.subTest(status), self.assertRaises(error) as raised:
                    store_sms.send(PHONE, '안내')
                if error not in (Temporary, Rejected):
                    self.assertNotIsInstance(raised.exception, (Temporary, Rejected))

    def test_guards_refuse_before_any_request(self):
        cases = [({'CG_SMS_PROVIDER': 'other'}, 0), ({'CG_SMS_PROVIDER': 'kat', 'CG_KAT_API_KEY': ''}, 0),
                 ({'CG_SMS_PROVIDER': 'kat', 'CG_KAT_SENDER': ''}, 0), ({'CG_SOLAPI_SENDER': ''}, 0), ({'CG_SOLAPI_SECRET': ''}, 0),
                 ({'CG_SMS_ALLOW': '010-1111-2222, 01033334444'}, 0),
                 ({'CG_SMS_DAILY_LIMIT': '3'}, 3), ({}, 200), ({'CG_SMS_DAILY_LIMIT': 'many'}, 0)]
        for values, already in cases:
            with self.subTest(values), mock.patch.dict(os.environ, values), \
                    mock.patch.object(store_sms, 'sent_today', return_value=already):
                with self.assertRaises(Rejected):
                    store_sms.send(PHONE, '안내')
        self.http.assert_not_called()

    def test_listed_number_under_the_limit_is_sent(self):
        with mock.patch.dict(os.environ, {'CG_SMS_ALLOW': '010-5555-0000', 'CG_SMS_DAILY_LIMIT': '3'}), \
                mock.patch.object(store_sms, 'sent_today', return_value=2):
            self.assertEqual(store_sms.send(PHONE, '안내'), 'G1')


class Counting(unittest.TestCase):
    def test_only_paid_messages_since_midnight_in_seoul_count(self):
        db = sqlstore.temporary()
        self.addCleanup(db.close)
        db.executescript(store_booking.SCHEMA)
        midnight = 1798210800   # 2026-12-26 00:00 in Seoul
        rows = [('accepted', 1, midnight), ('unknown', 1, midnight + 5), ('accepted', 1, midnight - 1),
                ('simulated', 0, midnight + 5), ('failed', 1, midnight + 5), ('sending', 1, None)]
        for i, (state, live, finished) in enumerate(rows, 1):
            db.execute("""INSERT INTO store_booking_outbox(id,uid,booking_id,version,recipient_role,kind,due_at,state,dedupe_key)
                          VALUES(?,1,1,1,'customer','confirmed',0,?,?)""", (i, state, str(i)))
            db.execute('INSERT INTO store_message_content(job_id,body,live,expires,finished) VALUES(?,?,?,0,?)',
                       (i, '', live, finished))

        @contextmanager
        def database():
            yield db
        with mock.patch('app.callharu_portal.database', database), \
                mock.patch('app.callharu_portal.now', return_value=midnight + 3600):
            self.assertEqual(store_sms.sent_today(), 2)


if __name__ == '__main__':
    unittest.main()
