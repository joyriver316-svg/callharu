import sqlite3
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from core.bookings import store_booking
from core.stores import store_commands, store_operations as ops


class BookingControls(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(store_booking.SCHEMA)
        self.db.execute("INSERT INTO store_booking_config(uid,mode,revision) VALUES(1,'auto',1)")

    def test_pause_replay_conflict_and_resume(self):
        cmd = ops.Change(commandKey='pause', target='intake', paused=True, revision=1)
        result = ops.change(self.db, 1, cmd, 100)
        self.assertEqual(ops.change(self.db, 1, cmd, 101), result)
        cfg = store_booking.config(self.db, 1)
        self.assertTrue(cfg['intakePaused'])
        self.assertNotIn('_intakePaused', cfg['policy'])
        with self.assertRaises(HTTPException):
            store_commands.create(self.db, 1, cfg, None, 101, 'owner')
        resume = ops.Change(commandKey='resume', target='intake', paused=False, revision=1)
        with self.assertRaises(HTTPException) as error:
            ops.change(self.db, 1, resume, 102)
        self.assertEqual(error.exception.status_code, 409)
        ops.change(self.db, 1, resume.model_copy(update={'revision': 2}), 103)
        self.assertFalse(store_booking.config(self.db, 1)['intakePaused'])

    def test_pause_skips_only_unsent_jobs_for_this_store(self):
        self.db.execute("INSERT INTO store_message_settings(uid,revision,prefs) VALUES(1,1,'{}')")
        for i, state in enumerate(['pending', 'claimed', 'unknown', 'sending', 'pending']):
            self.db.execute('''INSERT INTO store_booking_outbox
                (uid,booking_id,version,recipient_role,kind,due_at,state,dedupe_key)
                VALUES(?,1,1,'customer','reminder',100,?,?)''', (2 if i == 4 else 1, state, str(i)))
        for rev, paused in [(1, True), (2, False)]:
            cmd = ops.Change(commandKey=str(rev), target='messages', paused=paused, revision=rev)
            self.assertEqual(ops.change(self.db, 1, cmd, 100)['skipped'], 2 if paused else 0)
            self.assertEqual(ops.status(self.db, 1, {})['messagesPaused'], paused)
        states = self.db.execute('SELECT state FROM store_booking_outbox ORDER BY id')
        self.assertEqual([r[0] for r in states], ['skipped', 'skipped', 'unknown', 'sending', 'pending'])

    @patch('app.callharu_portal.now', return_value=2000)
    def test_wait_threshold(self, clock):
        for created in (200, 201):
            self.db.execute('''INSERT INTO store_bookings
                (uid,source,mode,status,version,created_at,updated_at)
                VALUES(1,'web','manual','requested',1,?,?)''', (created, created))
        self.assertEqual([r['longWait'] for r in store_booking.pending(self.db, 1)], [True, False])
