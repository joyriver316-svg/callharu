import unittest

from voice.stt.travel_stt import choose_travel_transcript, prefer_first_pass, travel_hotwords, verified_zip_retry


class TravelSttTest(unittest.TestCase):
    def test_clear_first_pass_is_kept(self):
        text = "여행 잔금은 언제까지 내면 돼요?"
        self.assertTrue(prefer_first_pass(text))
        self.assertEqual(choose_travel_transcript(text, "여행 장끔은 언제까지 내면 돼요?").text, text)

    def test_balance_variant_is_corrected_in_payment_context(self):
        corrected = choose_travel_transcript("여행 장끔이 언제까지예요?", "")
        self.assertIn("잔금", corrected.text)
        self.assertTrue(corrected.corrected)

    def test_lone_snow_variant_reasks_unless_second_pass_supports_it(self):
        raw = "지금 폭소링"
        self.assertFalse(prefer_first_pass(raw))
        self.assertIn("폭설", travel_hotwords(raw))
        result = choose_travel_transcript(raw, "지금 폭소링이에요")
        self.assertEqual(result.text, raw)
        self.assertIn("폭설", result.question)
        result = choose_travel_transcript(raw, "지금 폭설이에요")
        self.assertEqual(result.text, "지금 폭설이에요")
        self.assertIsNone(result.question)

    def test_snow_variant_requires_clear_weather_context_for_auto_correction(self):
        result = choose_travel_transcript("눈이 많이 와서 폭소링 때문에 도로가 막혔어요", "")
        self.assertIn("폭설", result.text)
        self.assertTrue(result.corrected)

    def test_legitimate_similar_words_are_preserved(self):
        for raw in ("비밀번호가 잠금 상태예요", "여행에서 장구를 쳤어요", "친구가 폭소를 터뜨렸어요"):
            with self.subTest(raw=raw):
                result = choose_travel_transcript(raw, "")
                self.assertEqual(result.text, raw)
                self.assertFalse(result.corrected)

    def test_numbers_are_not_overwritten(self):
        first = "여행 잔금 20만 원이에요"
        self.assertFalse(prefer_first_pass(first))
        result = choose_travel_transcript(first, "여행 잔금 30만 원이에요")
        self.assertEqual(result.text, first)
        self.assertIn("금액", result.question)

    def test_lone_balance_variant_asks_for_context_when_both_models_miss(self):
        result = choose_travel_transcript("여행 장끔이요", "여행 장끔이요")
        self.assertFalse(result.corrected)
        self.assertIn("잔금", result.question)

    def test_agreeing_second_pass_preserves_spacing(self):
        result = choose_travel_transcript(
            "여행장금은 언제까지 내면 돼요?", "여행 잔금은 언제까지 내면 돼요?"
        )
        self.assertEqual(result.text, "여행 잔금은 언제까지 내면 돼요?")

    def test_clear_snow_question_does_not_require_whisper(self):
        self.assertTrue(prefer_first_pass("지금 폭설이 오는데 여행 출발은 어떻게 돼요?"))

    def test_zipformer_retry_must_preserve_the_rest_of_the_utterance(self):
        first = "여행장금은 언제까지 내면 돼요?"
        self.assertEqual(verified_zip_retry(first, "여행 잔금은 언제까지 내면 돼요?"),
                         "여행 잔금은 언제까지 내면 돼요?")
        self.assertIsNone(verified_zip_retry(first, "여행 잔금은?"))
        self.assertIsNone(verified_zip_retry("여행에서 장구를 쳤어요.", "여행에서 잔금을 쳤어요."))
