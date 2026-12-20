from datetime import datetime, date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from labs.booking import BookingStore, Conversation


class BookingTest(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = BookingStore(Path(self.directory.name) / "booking.sqlite")
        self.now = lambda: datetime(2026, 12, 11, 12, tzinfo=ZoneInfo("Asia/Seoul"))

    def call(self):
        return Conversation(self.store, self.now)

    def test_next_day_refers_to_the_proposed_appointment_and_needs_confirmation(self):
        from datetime import datetime
        from labs.booking import SEOUL
        call = Conversation(self.store, now=lambda: datetime(2026, 12, 11, 10, tzinfo=SEOUL))
        initial = call.reply("12월 13일 오후 1시에 예약해 주세요.")
        self.assertIn("2026-12-13T13:00:00", initial.proposal["starts_at"])
        self.assertTrue(call.can_handle("아 네, 선생님?"))
        unsure = call.reply("아 네, 선생님?")
        self.assertEqual(unsure.proposal, initial.proposal)
        self.assertIsNone(unsure.booking)
        self.assertTrue(call.can_handle("아 다음 날로 예약을 해."))
        changed = call.reply("아 다음 날로 예약을 해.")
        self.assertIn("2026-12-14T13:00:00", changed.proposal["starts_at"])
        self.assertEqual(self.store.list(), [])
        confirmed = call.reply("네, 예약해 주세요.")
        self.assertEqual(confirmed.booking["starts_at"], changed.proposal["starts_at"])
        call.reply("네, 예약해 주세요.")
        self.assertEqual(self.store.list(), [confirmed.booking])

    def test_next_day_without_an_anchor_asks_for_a_date(self):
        reply = Conversation(self.store).reply("다음 날로 예약해 주세요.")
        self.assertIsNone(reply.booking)
        self.assertIsNone(reply.proposal)
        self.assertIn("기준", reply.text)

    def test_correction_saves_only_the_latest_confirmed_time(self):
        call = self.call()
        self.assertIn("12일", call.reply("내일 오후 세 시에 커트 돼요?").text)
        self.assertIn("13일", call.reply("아 잠깐만요, 모레로 바꿔 주세요.").text)
        self.assertEqual(self.store.list(), [])
        receipt = call.reply("네, 예약해 주세요.").booking
        self.assertEqual(receipt["starts_at"][:16], "2026-12-13T15:00")
        self.assertEqual(self.store.list(), [receipt])
        call.reply("네")
        self.assertEqual(len(self.store.list()), 1)

    def test_simultaneous_proposals_can_only_book_once(self):
        first, second = self.call(), self.call()
        for call in (first, second):
            call.reply("내일 오후 3시에 커트 예약할게요")
        self.assertIsNotNone(first.reply("네").booking)
        self.assertIsNone(second.reply("네").booking)
        self.assertEqual(len(self.store.list()), 1)

    def test_confirmation_with_a_correction_rechecks(self):
        call = self.call()
        call.reply("내일 3시에 커트 될까요")
        adjusted = call.reply("네, 근데 모레요")
        self.assertIsNone(adjusted.booking)
        self.assertIn("13일", adjusted.text)
        self.assertEqual(self.store.list(), [])

    def test_new_date_without_hour_does_not_save_the_old_proposal(self):
        call = self.call()
        call.reply("내일 3시")
        self.assertIsNone(call.reply("아니 다음 주로 바꿀게요").booking)
        self.assertIsNone(call.reply("네").booking)
        self.assertEqual(self.store.list(), [])

    def test_same_utterance_uses_last_date_and_time(self):
        call = self.call()
        proposed = call.reply("내일 3시에 아 모레 오후 두 시에 커트 돼요")
        self.assertIn("13일", proposed.text)
        self.assertIn("오후 두 시", proposed.text)

    def test_explicit_invalid_date_clears_confirmation(self):
        call = self.call()
        call.reply("내일 3시")
        self.assertIsNone(call.reply("2월 30일은요").booking)
        self.assertIsNone(call.reply("네").booking)
        self.assertEqual(self.store.list(), [])


    def test_asr_number_markers_are_supported(self):
        call = self.call()
        reply = call.reply("내일 오후 [3] 시 의 커트 야기 되나요")
        self.assertEqual(reply.proposal["starts_at"][:16], "2026-12-12T15:00")

    def test_korean_asr_homophone_rechecks_date(self):
        call = self.call()
        call.reply("내일 세 시에 커트 돼요")
        self.assertIn("13일", call.reply("아 모래로 바꿔주세요").text)
        self.assertEqual(self.store.list(), [])

    def test_asr_confirmation_requires_explicit_approval(self):
        call = self.call()
        call.reply("내일 오후 3시")
        self.assertIsNone(call.reply("내").booking)
        call.reply("내일 오후 3시")
        self.assertIsNotNone(call.reply("내 예약해 주세요").booking)
