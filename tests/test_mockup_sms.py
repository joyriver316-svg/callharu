"""Phone verification of the mockup. No message is ever sent from here."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'labs/mockup'))
import server
import sms

PHONE = '01055550000'
OK = {'groupInfo': {'count': {'registeredSuccess': 1}}, 'failedMessageList': []}


class PhoneCode(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / '.env.sms'
        self.file.write_text('SOLAPI_KEY=k\nSOLAPI_SECRET=s\nSOLAPI_SENDER=02-000-0000\n', 'utf8')
        for patch in (mock.patch.object(sms, 'CONFIG', self.file), mock.patch('sms.http.client.HTTPSConnection')):
            self.http = patch.start()
            self.addCleanup(patch.stop)
        self.answer(200, OK)
        sms.issued.clear(); sms.sent.clear(); server.members.pop(PHONE, None)
        for key in [k for k in server.shops if k[:11] == PHONE]:
            del server.shops[key]

    def answer(self, status, body):
        response = self.http.return_value.getresponse.return_value
        response.status, response.read.return_value = status, json.dumps(body).encode()

    def fails(self, status, call, *args):
        with self.assertRaises(sms.Problem) as caught:
            call(*args)
        self.assertEqual(caught.exception.status, status)
        return caught.exception.detail

    def test_sends_one_message_and_never_returns_the_code(self):
        result = sms.send(PHONE)
        method, path, body, headers = self.http.return_value.request.call_args[0]
        message = json.loads(body)['messages'][0]
        code = sms.issued[PHONE][0]
        self.assertEqual((method, path), ('POST', '/messages/v4/send-many/detail'))
        self.assertEqual((message['to'], message['from'], message['type']), (PHONE, '020000000', 'SMS'))
        self.assertIn(code, message['text'])
        self.assertLessEqual(len(message['text'].encode('cp949')), 90)
        self.assertNotIn(code, json.dumps(result))
        self.assertTrue(headers['Authorization'].startswith('HMAC-SHA256 apiKey=k, date='))

    def test_join_uses_the_code_once(self):
        sms.send(PHONE)
        join = dict(action='join', phone=PHONE, password='mock-1234', name='n', shop='s', sector='학원', code=sms.issued[PHONE][0])
        self.fails(422, server.member, dict(join, code='x'))
        result, signed = server.member(join)
        self.assertEqual(([s['shop'] for s in result['shops']], signed), (['s'], True))
        self.fails(422, server.member, dict(join, action='reset'))

    def test_one_number_keeps_several_shops(self):
        def join(name, sector):
            sms.issued.clear(); sms.sent.clear(); sms.send(PHONE)
            return dict(action='join', phone=PHONE, password='mock-1234', name='n', shop=name, sector=sector, code=sms.issued[PHONE][0])
        server.member(join('가', '학원'))
        self.fails(409, server.member, join('가', '학원'))
        result, _ = server.member(join('나', '음식점'))
        self.assertEqual([(s['shop'], s['sector']) for s in result['shops']], [('가', '학원'), ('나', '음식점')])
        self.assertEqual(server.sector(), '음식점')
        self.fails(401, server.member, dict(action='switch', shop=PHONE))
        self.fails(404, server.member, dict(action='switch', shop=server.DEMO, account=PHONE))
        server.member(dict(action='switch', shop=PHONE, account=result['current']))
        self.assertEqual(server.sector(), '학원')
        result, _ = server.member(dict(action='login', phone=PHONE, password='mock-1234'))
        self.assertEqual(len(result['shops']), 2)

    def test_expiry_and_wrong_answers(self):
        sms.send(PHONE)
        code = sms.issued[PHONE][0]
        for _ in range(5):
            self.fails(422, sms.check, PHONE, 'x')
        self.fails(429, sms.check, PHONE, code)
        sms.issued[PHONE] = [code, 0, 0]
        self.fails(422, sms.check, PHONE, code)

    def test_limits(self):
        sms.send(PHONE)
        self.fails(429, sms.send, PHONE)
        now = sms.time.time()
        sms.sent[:] = [(now - 3600, PHONE)] * 5
        self.fails(429, sms.send, PHONE)
        sms.sent[:] = [(now, str(i)) for i in range(30)]
        self.fails(429, sms.send, PHONE)

    def test_refusal_can_be_retried_but_unknown_result_cannot(self):
        self.answer(200, {'groupInfo': {'count': {'registeredSuccess': 0}},
                          'failedMessageList': [{'statusCode': '1062', 'statusMessage': '발신번호 미등록'}]})
        self.assertIn('발신번호 미등록', self.fails(502, sms.send, PHONE))
        self.assertFalse(sms.sent or sms.issued)
        self.answer(401, {'errorCode': 'X', 'errorMessage': '키 오류'})
        self.assertIn('키 오류', self.fails(502, sms.send, PHONE))
        self.http.return_value.request.side_effect = TimeoutError
        self.fails(502, sms.send, PHONE)
        self.assertIn(PHONE, sms.issued)
        self.fails(429, sms.send, PHONE)

    def test_demo_and_incomplete_settings_send_nothing(self):
        self.assertEqual(sms.send('01000000000'), {'code': '123456'})
        self.file.write_text('SOLAPI_KEY=k\nSOLAPI_SECRET=\nSOLAPI_SENDER=\n', 'utf8')
        self.fails(503, sms.send, PHONE)
        self.file.write_text('SOLAPI_KEY=\n', 'utf8')
        self.assertEqual(sms.send(PHONE), {'code': '123456'})
        self.http.assert_not_called()


if __name__ == '__main__':
    unittest.main()
