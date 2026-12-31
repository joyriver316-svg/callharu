import sqlite3
import unittest
from datetime import datetime

from fastapi import HTTPException

from core.bookings import store_booking
from app.reports import store_report
from core.bookings.store_schedule import SEOUL


class BookingReport(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(store_booking.SCHEMA)
        self.start = int(datetime(2026, 1, 1, tzinfo=SEOUL).timestamp())
        self.now = self.start + 6 * 86400 + 10

    def add(self, created, status='requested', source='web', mode='manual', uid=1):
        return self.db.execute('''INSERT INTO store_bookings
            (uid,source,mode,status,version,created_at,updated_at,start_at)
            VALUES(?,?,?,?,1,?,?,?)''', (uid, source, mode, status, created, created, self.now)).lastrowid

    def test_korean_midnight_visits_and_store_isolation(self):
        self.add(self.start - 1, 'completed')
        self.add(self.start)
        self.add(self.now, 'no_show', 'phone', 'auto')
        self.add(self.now, 'completed', uid=2)
        self.add(self.now + 1)
        result = store_report.report(self.db, 1, 7, self.now)
        self.assertEqual((result['start'], result['end']), ('2026-01-01', '2026-01-07'))
        total = result['channels']['all']
        self.assertEqual(total['daily'], [1, 0, 0, 0, 0, 0, 1])
        self.assertEqual((total['completed'], total['noShow'], total['pending']), (1, 1, 1))
        self.assertEqual(result['channels']['phone']['requests'], 1)

    def test_confirmation_survives_cancellation_and_customer_only_messages(self):
        bid = self.add(self.start, 'cancelled', 'owner', 'naver_manual')
        self.add(self.start, 'confirmed', 'phone', 'auto')
        for action, delay in [('confirm_external', 120), ('cancel', 300)]:
            self.db.execute('''INSERT INTO store_booking_events
                (uid,booking_id,actor,action,at,command_key,payload_digest,result)
                VALUES(1,?,'owner',?,?,?,'digest','{}')''', (bid, action, self.start + delay, action))
        for role in ('owner', 'customer'):
            self.db.execute('''INSERT INTO store_booking_outbox
                (uid,booking_id,version,recipient_role,kind,due_at,state,dedupe_key)
                VALUES(1,?,1,?,'reminder',100,'claimed',?)''', (bid, role, role))
        total = store_report.report(self.db, 1, 7, self.now)['channels']['all']
        self.assertEqual((total['confirmed'], total['cancelled'], total['manual']), (2, 1, 1))
        self.assertEqual((total['median'], total['p90']), (60, 120))
        self.assertEqual(total['messages']['waiting'], 1)

    def test_period_validation_and_empty_report(self):
        for days in (7, 14, 30):
            total = store_report.report(self.db, 1, days, self.now)['channels']['all']
            self.assertEqual(total['daily'], [0] * days)
            self.assertIsNone(total['median'])
        with self.assertRaises(HTTPException) as error:
            store_report.report(self.db, 1, 10, self.now)
        self.assertEqual(error.exception.status_code, 422)
