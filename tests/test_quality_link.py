"""The one-time pass from the management pages to the quality center (admin/quality_link.py)."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from admin import quality_link
from app import api_test, callharu_portal as portal
from quality import auth, mariadb

TICKETS = re.search(r'CREATE TABLE IF NOT EXISTS quality_tickets \(.*?\) ENGINE', (
    Path(__file__).resolve().parents[1] / 'quality/schema.sql').read_text('utf8'), re.S)[0].removesuffix(' ENGINE')
SERVER = {'CG_HOST_ADMIN': 'admin-dev.example.kr', 'CG_HOST_QUALITY': '', 'CALLHARU_API_TEST': '1',
          'CALLHARU_API_TEST_LOGIN': 'quality-link-shop'}


class Issue(unittest.TestCase):
    def setUp(self):
        with portal.database() as db:
            db.executescript(portal.SCHEMA)
            db.execute(TICKETS)
        with portal.database(True) as db:
            db.execute('DELETE FROM quality_tickets')
            db.execute('DELETE FROM businesses WHERE login=?', ('quality-link-shop',))
            self.uid = db.execute('INSERT INTO businesses(login,profile) VALUES(?,?)',
                                  ('quality-link-shop', json.dumps({}))).lastrowid

    def test_pass_names_a_fresh_session_of_the_test_shop(self):
        with patch.dict(os.environ, SERVER):
            url = quality_link.issue(portal, api_test)['url']
        host, ticket = url.split('/#enter=')
        self.assertEqual(host, 'https://quality-dev.example.kr')
        with portal.database() as db:
            key, login, session, expires = db.execute('SELECT id,login,session,expires FROM quality_tickets').fetchone()
            owner = db.execute('SELECT uid FROM sessions WHERE `key`=?', (portal.digest(session),)).fetchone()
        self.assertEqual(key, hashlib.sha256(ticket.encode()).hexdigest())
        self.assertEqual((login, owner[0]), ('quality-link-shop', self.uid))
        self.assertLessEqual(expires - portal.now(), quality_link.LIFETIME)
        self.assertNotIn(session, url)

    def test_only_a_development_server_with_a_quality_center_issues_passes(self):
        for change in ({'CALLHARU_API_TEST': ''}, {'CG_HOST_ADMIN': 'admin.example.kr'},
                       {'CALLHARU_API_TEST_LOGIN': 'nobody-here'}):
            with patch.dict(os.environ, {**SERVER, **change}), self.assertRaises(HTTPException) as refused:
                quality_link.issue(portal, api_test)
            self.assertEqual(refused.exception.status_code, 404)
        with portal.database() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM quality_tickets').fetchone()[0], 0)


@unittest.skipUnless(mariadb.isolated_test() and not mariadb.HOSTED, 'requires a private MariaDB test schema')
class Redeem(unittest.TestCase):
    def save(self, ticket, session, life):
        with closing(mariadb.database()) as db, db:
            db.execute('INSERT INTO quality_tickets VALUES(%s,%s,%s,UNIX_TIMESTAMP()+%s)',
                       (hashlib.sha256(ticket.encode()).hexdigest(), 'admin', session, life))

    def test_a_pass_works_once(self):
        ticket, session = 't' * 43, 's' * 43
        self.save(ticket, session, 60)
        name, token = auth.redeem(ticket)
        self.assertEqual((name, token.host, token.cookie, token.value), ('admin', auth.DEV, 'callharu_beta', session))
        with self.assertRaises(HTTPException) as again:
            auth.redeem(ticket)
        self.assertEqual(again.exception.status_code, 401)

    def test_late_unknown_and_malformed_passes_are_refused(self):
        self.save('l' * 43, 's' * 43, -1)
        for ticket, status in (('l' * 43, 401), ('u' * 43, 401), ('short', 422), (None, 422), ("x' OR '1'='1" * 4, 422)):
            with self.assertRaises(HTTPException) as refused:
                auth.redeem(ticket)
            self.assertEqual(refused.exception.status_code, status)


if __name__ == '__main__':
    unittest.main()
