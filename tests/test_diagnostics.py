from unittest import TestCase

from labs.diagnostics import lookups


class LookupLogTest(TestCase):
    def test_old_turn_numbers_and_new_utterance_ids_are_kept_separate(self):
        events = [
            {"call": "old", "turn": 1, "phase": "transcript", "text": "잔금"},
            {"call": "old", "turn": 1, "phase": "answer_audio", "elapsed_ms": 5213.2},
            {"call": "old", "turn": 1, "phase": "transcript", "text": "폭설"},
            {"call": "old", "turn": 1, "phase": "answer_audio", "elapsed_ms": 7923.5},
            {"call": "new", "turn": 1, "utterance": 1, "phase": "transcript", "text": "잔금 재시험", "rechecked": False},
            {"call": "new", "turn": 1, "utterance": 2, "phase": "transcript", "text": "폭설 재시험"},
            {"call": "new", "turn": 1, "utterance": 1, "phase": "stt_received", "elapsed_ms": 1100},
            {"call": "new", "turn": 1, "utterance": 2, "phase": "reply", "text": "답변", "server_reply_ms": 20},
            {"call": "new", "turn": 1, "utterance": 2, "phase": "preview_audio", "elapsed_ms": 2000},
            {"call": "new", "turn": 1, "utterance": 2, "phase": "answer_audio", "elapsed_ms": 3000},
        ]
        snow, balance, old_snow, old_balance = lookups(events)
        self.assertEqual(snow["timing"], {"server_reply_ms": 20, "preview_audio": 2000, "answer_audio": 3000})
        self.assertEqual(balance["timing"], {"stt_received": 1100})
        self.assertFalse(balance["whisper_called"])
        self.assertEqual(old_snow["timing"]["answer_audio"], 7923.5)
        self.assertEqual(old_balance["timing"]["answer_audio"], 5213.2)

    def test_salon_reply_records_proposed_slot_and_saved_receipt(self):
        proposed = {"starts_at": "2026-12-14T13:00:00+09:00", "service": "커트"}
        saved = {**proposed, "id": "OG-TEST"}
        rows = lookups([
            {"call": "salon", "topic": "salon", "turn": 1, "phase": "transcript", "text": "다음 날로"},
            {"call": "salon", "topic": "salon", "turn": 1, "phase": "reply", "text": "바꿔드릴까요?",
             "intent": "change_date", "proposal": proposed},
            {"call": "salon", "topic": "salon", "turn": 2, "phase": "transcript", "text": "네"},
            {"call": "salon", "topic": "salon", "turn": 2, "phase": "reply", "text": "예약됐어요.",
             "intent": "confirm", "booking": saved},
        ])
        self.assertEqual(rows[1]["proposal"], proposed)
        self.assertNotIn("booking", rows[1])
        self.assertEqual(rows[0]["booking"], saved)
        self.assertEqual(rows[0]["topic"], "salon")

    def test_topic_selected_before_limiting_records(self):
        def transcript(call, text, **extra):
            return {"call": call, "turn": 1, "phase": "transcript", "text": text, **extra}

        entries = [
            transcript("old", "과거 약관 조회"),
            transcript("now", "약관 질문", topic="travel"),
            transcript("salon", "다음 날 예약", topic="salon"),
        ]
        self.assertEqual([row["question"] for row in lookups(entries, limit=1, topic="travel")], ["약관 질문"])
        self.assertEqual([row["question"] for row in lookups(entries, topic="salon")], ["다음 날 예약"])
        self.assertEqual([row["topic"] for row in lookups(entries, topic="travel")], ["travel", "travel"])
