"""Claiming an existing business never relies on a number supplied by the claimant."""
import os
import unittest
import re
from unittest.mock import patch

from tests import test_members as base
from app import callharu_portal as p

PHONE = base.PHONE
SHOP = '하루 헤어 역삼점'
NUMBER = '01055550123'


class Claims(unittest.TestCase):
    setUp = base.Members.setUp
    code = base.Members.code
    join = base.Members.join

    def enroll(self):
        body = dict(name='점주', phone=PHONE, code=self.code(), password='password1', terms=True, privacy=True)
        status, state = self.web.member('enroll', **body)
        self.assertEqual(status, 200, state)
        self.assertEqual(state['shops'], [])
        self.assertEqual(self.web('GET', '/api/me')[0], 401)

    def publish(self, number=NUMBER):
        old = base.Browser()
        body = dict(login='legacy-id', password='original-pass', shop=SHOP, sector='미용실')
        self.assertEqual(old('POST', '/api/join', body)[0], 200)
        uid = old.member('shops')[1]['current']
        self.assertEqual(old.member('publish', number=number, address='서울 강남구 한길 12',
                                    password='incorrect', consent=True)[0], 403)
        self.assertEqual(old.member('publish', number=number, address='서울 강남구 한길 12',
                                    password=body['password'], consent=True)[0], 200)
        return old, uid, body

    def find(self, query='강남구 한길'):
        status, data = self.web.member('search', query=query)
        self.assertEqual(status, 200, data)
        self.assertNotIn(NUMBER, str(data))
        self.assertEqual(len(data['results']), 1, data)
        return dict(ref=data['results'][0]['ref'], query=query)

    def send(self, place):
        status, data = self.web.member('challenge', **place)
        self.assertEqual(status, 200, data)
        self.assertNotIn('code', data)
        self.assertEqual(self.texts[-1][3], NUMBER)
        return dict(**place, ticket=data['ticket'], code=re.search(r'[0-9]{6}', self.texts[-1][4])[0])

    def test_first_account_claim_keeps_existing_uid_and_revokes_old_login(self):
        self.enroll()
        self.web('POST', '/api/logout')
        self.assertEqual(self.web.member('shops')[0], 401)
        self.assertEqual(self.web.member('login', phone=PHONE, password='password1')[1]['shops'], [])
        old, uid, body = self.publish()
        self.assertEqual(base.Browser().member('search', query='하루')[0], 401)
        self.assertEqual(self.find('하루헤어')['ref'], self.find()['ref'])
        place = self.find()
        self.assertEqual(self.web.member('challenge', **place, number='01099999999')[0], 422)
        answer = self.send(place)
        self.assertEqual(self.web.member('challenge', **place)[0], 429)
        self.assertEqual(self.web.member('confirm', **dict(answer, code='12345x'))[0], 422)
        status, state = self.web.member('confirm', **answer)
        self.assertEqual(status, 200, state)
        self.assertEqual((state['current'], len(state['shops']), state['shops'][0]['shop']), (uid, 1, SHOP))
        self.assertEqual(state['shops'][0]['address'], '서울 강남구 한길 12')
        self.assertEqual(old('GET', '/api/me')[0], 401)
        self.assertEqual(old('POST', '/api/login', body)[0], 401)
        self.assertNotEqual(self.web.member('confirm', **answer)[0], 200)
        self.web('POST', '/api/logout')
        self.assertEqual(self.web.member('login', phone=PHONE, password='password1')[1]['current'], uid)
        with p.database() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM businesses').fetchone()[0], 1)

    def test_isolation_expiry_wrong_code_and_withdrawal(self):
        self.join()
        other = base.Browser()
        self.join('다른 가게', other, '01055550002')
        self.assertEqual(self.web.member('search', query='다른')[1]['results'], [])
        old, _, body = self.publish()
        place = self.find()
        answer = self.send(place)
        self.assertNotEqual(other.member('confirm', **answer)[0], 200)
        self.assertNotEqual(self.web.member('confirm', **dict(answer, ref='fake'))[0], 200)
        wrong = '000000' if answer['code'] != '000000' else '111111'
        for _ in range(5):
            self.assertEqual(self.web.member('confirm', **dict(answer, code=wrong))[0], 422)
        self.assertEqual(self.web.member('confirm', **answer)[0], 429)
        self.clock += 65
        answer = self.send(place)
        self.clock += 181
        self.assertEqual(self.web.member('confirm', **answer)[0], 422)
        answer = self.send(place)
        self.assertEqual(old.member('withdraw', password=body['password'])[0], 200)
        self.assertNotEqual(self.web.member('confirm', **answer)[0], 200)
        self.assertEqual(self.web.member('search', query='강남구')[1]['results'], [])
        self.assertEqual(len(self.web.member('shops')[1]['shops']), 1)

    def test_resend_and_two_owners(self):
        self.join()
        other = base.Browser()
        self.join('나의 가게', other, '01055550002')
        _, uid, _ = self.publish()
        place = self.find()
        first = self.send(place)
        self.clock += 61
        second = self.send(place)
        self.assertNotEqual(self.web.member('confirm', **first)[0], 200)
        self.clock += 61
        status, data = other.member('challenge', **place)
        self.assertEqual(status, 200)
        reply = dict(**place, ticket=data['ticket'], code=re.search(r'[0-9]{6}', self.texts[-1][4])[0])
        self.assertEqual(self.web.member('confirm', **second)[1]['current'], uid)
        self.assertEqual(other.member('confirm', **reply)[0], 409)
        self.assertEqual(other.member('switch', shop=uid)[0], 404)
        self.assertEqual(other.member('challenge', **place)[0], 409)

    def test_no_shop_can_register_directly_instead(self):
        self.enroll()
        self.assertEqual(self.web.member('add', shop='새매장', sector='학원')[0], 200)
        self.assertEqual(self.web('GET', '/api/me')[1]['profile']['shop'], '새매장')

    def test_request_bound_to_details_displayed_in_search(self):
        from app.settings import shop_claims
        self.enroll()
        item = dict(id='882', place_name='다른 매장', road_address_name='서울역 앞', phone=NUMBER)
        with patch.object(shop_claims, 'kakao', return_value=[item]):
            result = self.web.member('search', query='서울역')[1]['results'][0]
            item['phone'] = '01055558888'
            self.assertEqual(self.web.member('challenge', query='서울역', ref=result['ref'])[0], 409)
        self.assertEqual(len(self.texts), 1)

    def test_landline_must_use_signed_call_and_only_deliver_once(self):
        from app.settings import shop_claims
        self.enroll()
        self.publish('02-123-4567')
        place = self.find()
        with patch.dict(os.environ, {'CG_CALL_ALLOW':'021234567', 'CG_KAT_API_KEY':'test',
                                     'CG_KAT_STREAM_URL':'wss://test/phone/stream', 'CG_KAT_SENDER':'07000001234'}), \
                patch.object(shop_claims, 'start_callback', return_value='kat-id') as call:
            status, data = self.web.member('challenge', **place)
        self.assertEqual(status, 200, data)
        self.assertEqual((data['channel'], call.call_args.args[2]), ('voice', '021234567'))
        token = call.call_args.args[-1]
        self.assertIsNone(shop_claims.voice_code(p, token, 'wrong-call'))
        code = shop_claims.voice_code(p, token, 'kat-id')
        self.assertRegex(code, r'^[0-9]{6}$')
        self.assertIsNone(shop_claims.voice_code(p, token, 'kat-id'))
        self.assertEqual(self.web.member('confirm', **place, ticket=data['ticket'], code=code)[0], 200)

    def test_external_place_is_rechecked_and_never_matches_by_name(self):
        from app.settings import shop_claims
        self.enroll()
        self.publish()
        place = dict(id='345', place_name=SHOP, road_address_name='서울역 앞', phone=NUMBER)
        with patch.object(shop_claims, 'kakao', return_value=[place]):
            ref = self.find('서울역')
            answer = self.send(ref)
            place['phone'] = '01011112222'
            self.assertNotEqual(self.web.member('confirm', **answer, sector='학원')[0], 200)
            place['phone'] = NUMBER
            state = self.web.member('confirm', **answer, sector='학원')[1]
            self.assertEqual(state['shops'][0]['address'], '서울역 앞')
            self.assertEqual(state['shops'][0]['sector'], '학원')
            self.assertEqual(self.web.member('challenge', **ref)[0], 409)
