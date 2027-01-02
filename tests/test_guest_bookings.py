import os
import unittest
from unittest.mock import patch

from cryptography.fernet import Fernet
from app import callharu_portal as portal
from phone.inbound import talk_calls
from tests import test_members


class GuestBookings(unittest.TestCase):
    def setUp(self):
        test_members.Members.setUp(self)
        for mock in (patch.dict(os.environ, CALLHARU_ENV='dev', CG_DB_NAME='callharu_dev',
                                CALLHARU_CODE_TEST='1', CALLHARU_BOOKING_RETENTION_DAYS='30',
                                CALLHARU_BOOKING_KEY=Fernet.generate_key().decode()),
                     patch.object(talk_calls, 'directory', return_value={
                         '9801':dict(project=41, name='하루헤어 강남점', demo=True)})):
            mock.start()
            self.addCleanup(mock.stop)

    def api(self, op, **data):
        return self.web('POST', '/api/talk/phone', dict(action='booking', op=op, code='9801', **data))

    def ok(self, op, **data):
        status, body = self.api(op, **data)
        self.assertEqual(status, 200, body)
        return body

    def lookup(self, phone):
        otp = self.ok('code', phone=phone)['code']
        rows = self.ok('mine', phone=phone, otp=otp)['bookings']
        self.assertEqual(self.api('mine', phone=phone, otp=otp)[0], 422)
        return rows

    def book(self,phone='010-0000-0012'):
        start = self.ok('start')
        common = dict(conversation=start['conversation'], serviceId='visit', staffId='main', option='기본')
        slots = self.ok('slots', date=start['booking']['date'], **common)['slots']
        fields = dict(common, startAt=slots[0], customerName='테스트', phone=phone)
        review = self.ok('prepare', **fields)
        for _ in range(2):
            result = self.ok('confirm', confirmed=True, requestKey=review['requestKey'], **fields)
            self.assertEqual(result['status'], 'confirmed')
        return phone,start['booking']['date'],slots

    def test_email_booking(self):
        address,day,slots=self.book('Visitor-42@example.test')
        self.assertEqual(self.lookup('visitor42@example.test'),[])
        row,=self.lookup(address.lower())
        moved=self.ok('move',ticket=row['ticket'],startAt=slots[1])['booking']
        self.ok('cancel',ticket=moved['ticket'])
        self.assertEqual(self.lookup(address)[0]['status'],'cancelled')
        for value in ['01000000012@not-valid','@example.test','a@example.test,other@x.test']:
            self.assertEqual(self.api('code',phone=value)[0],422)

    def test_email_delivery_mock(self):
        import re
        with patch('app.tools.resend_test.ask') as send, patch.dict(os.environ,CG_MAIL_ALLOW=''):
            address='01000001234@example.org'
            result=self.ok('code',phone=address,language='mn')
            self.assertNotIn('code',result)
            payload=send.call_args.args[-1]
            self.assertEqual(payload['to'],[address])
            self.assertIn('Захиалгын код',payload['text'])
            self.ok('mine',phone=address,otp=re.search(r'[0-9]{6}',payload['text'])[0])
            self.assertEqual(self.api('code',phone=address)[0],429)

    def test_guest_flow(self):
        phone,day,slots = self.book()
        self.assertEqual(self.lookup('01000000013'), [])
        row, = self.lookup(phone)
        self.assertEqual((row['shop'],row['startAt'],row['status']), ('하루헤어 강남점',slots[0],'confirmed'))
        ticket = row['ticket']
        self.assertEqual(self.api('cancel',ticket='fake')[0],403)
        times = self.ok('times',ticket=ticket,date=day)['slots']
        self.assertNotIn(slots[0],times)
        self.assertEqual(self.api('move',ticket=ticket,startAt=slots[1]+1)[0],409)
        moved = self.ok('move',ticket=ticket,startAt=times[0])['booking']
        self.assertEqual(moved['startAt'],times[0])
        self.assertEqual(self.api('cancel',ticket=ticket)[0],409)
        cancelled = self.ok('cancel',ticket=moved['ticket'])['booking']
        self.assertNotIn('ticket',cancelled)
        self.assertEqual(self.lookup(phone)[0]['status'],'cancelled')
        self.assertFalse(self.web.cookie)
        self.clock += 31*86400
        self.assertEqual(self.lookup(phone), [])

    def test_approval_and_expiry(self):
        phone,day,slots = self.book()
        ticket = self.lookup(phone)[0]['ticket']
        self.clock += 301
        self.assertEqual(self.api('cancel',ticket=ticket)[0],403)
        with portal.database(True) as db:
            db.execute("UPDATE store_booking_config SET mode='owner'")
            db.execute("UPDATE store_bookings SET mode='owner'")
        ticket = self.lookup(phone)[0]['ticket']
        result = self.ok('move',ticket=ticket,startAt=slots[1])['booking']
        self.assertEqual((result['pending'],result['proposed'],result['startAt']),('move',slots[1],slots[0]))
        self.assertEqual(self.api('cancel',ticket=ticket)[0],409)
        self.assertNotIn('ticket',self.lookup(phone)[0])

    def test_isolation_and_attempts(self):
        phone = '01000000012'
        code = self.web.member('code', phone=phone)[1]['code']
        self.assertEqual(self.api('mine', phone=phone, otp=code)[0], 422)
        otp = self.ok('code', phone=phone)['code']
        wrong = '000000' if otp!='000000' else '111111'
        for _ in range(5):
            self.assertEqual(self.api('mine', phone=phone, otp=wrong)[0], 422)
        self.assertEqual(self.api('mine', phone=phone, otp=otp)[0], 429)
        with patch.dict(os.environ, CALLHARU_ENV='prod'):
            self.assertEqual(self.api('start')[0], 422)
