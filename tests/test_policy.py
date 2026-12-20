import unittest
import numpy as np
from labs.policy import DOCUMENT, PolicyIndex, TravelPolicy, build_evidence


class TravelPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = PolicyIndex(DOCUMENT)

    def test_every_pdf_page_is_indexed(self):
        self.assertEqual({chunk.page for chunk in self.index.chunks}, set(range(1, 10)))
        split = [chunk for chunk in self.index.chunks if chunk.label.startswith("제10조")]
        self.assertEqual({chunk.page for chunk in split}, {2, 3})

    def test_previously_unhandled_topics_retrieve_document_sources(self):
        for query, expected in (
            ("여행계약을 팩시밀리로 신청하고 승낙을 받으면 약관을 받은 건가요?", 2),
            ("여행이 종료된 날부터 하자의 시정은 언제까지 청구할 수 있나요?", 3),
            ("약관 해석에 다툼이 있고 합의가 안 되면 어떻게 결정하나요?", 5),
            ("여행 중 운송 미완수로 피해를 보면 어떻게 하나요?", 9),
        ):
            with self.subTest(query=query):
                self.assertIn(expected, {chunk.page for chunk in self.index.search(query)})

    def test_quotes_validate_against_actual_retrieved_page(self):
        def generate(question, history, chunks):
            source = next(chunk for chunk in chunks if chunk.label.startswith("제17조"))
            return {"kind": "answer", "text": "변경된 중요 사항도 설명해야 해요.", "sources": [source.id]}
        reply = TravelPolicy(self.index, generate).reply("계약서에 정한 중요한 내용과 변경사항 설명 의무가 있어요?")
        self.assertEqual(reply.sources[0]["page"], 5)
        self.assertIn("중요한 내용 및 그 변경사항", reply.sources[0]["quote"])

    def test_rejects_invented_citation(self):
        def generate(question, history, chunks):
            return {"kind": "answer", "text": "항상 100% 환불돼요.",
                    "sources": [99999]}
        reply = TravelPolicy(self.index, generate).reply("잠시 후 취소할 수 있나요?")
        self.assertFalse(reply.sources)
        self.assertNotIn("100%", reply.text)

    def test_follows_up_and_can_refuse_unrelated_question(self):
        def generate(question, history, chunks):
            if "?" not in question:
                self.assertIn("취소", history[0][0])
                return {"kind": "missing", "text": "내용을 확인할 수 없어요.", "sources": []}
            return {"kind": "clarify", "text": "당일여행인가요, 숙박여행인가요?", "sources": []}
        call = TravelPolicy(self.index, generate)
        self.assertIn("숙박", call.reply("제가 취소하면 어떻게 돼요?").text)
        self.assertFalse(call.reply("날씨").sources)


    def test_evidence_is_compact_and_keeps_source_text(self):
        query = "숙박 여행을 제가 출발 이틀 전에 취소하면 어떻게 되나요?"
        matches = self.index.search(query)
        evidence = build_evidence(matches, query)
        self.assertLessEqual(sum(len(excerpt.text) for excerpt in evidence), 900)
        self.assertTrue(any(excerpt.page == 7 and "10%" in excerpt.text for excerpt in evidence))
        for excerpt in evidence:
            match = next(chunk for chunk in matches if chunk.id == excerpt.id)
            self.assertIn(excerpt.text, match.text)

    def test_clear_cancellation_reads_correct_party_from_pdf_without_generation(self):
        def slow_generation(*args):
            self.fail("A fully specified table row should be read directly from the document.")
        call = TravelPolicy(self.index, slow_generation)
        reply = call.reply("숙박 여행을 제가 출발 이틀 전에 취소하면 어떻게 되나요?")
        self.assertIn("고객이 여행요금의 10%를 배상", reply.text)
        self.assertEqual(reply.sources[0]["page"], 7)
        self.assertIn("10% 배상", reply.sources[0]["quote"])

    def test_cancellation_special_terms_are_not_inferred_from_general_table(self):
        def generate(question, history, chunks):
            return {"kind": "missing", "text": "특약 확인이 필요해요.", "sources": []}
        call = TravelPolicy(self.index, generate)
        reply = call.reply("특약이 있는데 숙박 여행을 제가 출발 이틀 전에 취소하면?")
        self.assertFalse(reply.sources)

    def test_unrelated_question_can_be_rejected_before_generation(self):
        def embed(texts):
            return np.array([[0.4, 0.9] if "부산 날씨" in text else [1.0, 0.0] for text in texts])
        index = PolicyIndex(DOCUMENT, embed)
        def generate(*args):
            self.fail("The weather question should not be sent to the model.")
        response = TravelPolicy(index, generate).reply("이번 주말 부산 날씨 어때요?")
        self.assertFalse(response.sources)
        self.assertIn("근거", response.text)

    def test_fax_delivery_reads_document_and_includes_conditions(self):
        def generate(*args):
            self.fail("Verified document conditions should be read directly.")
        result = TravelPolicy(self.index, generate).reply("팩시밀리로 계약하고 승락을 받으면 약관을 받은 건가요?")
        self.assertEqual(result.sources[0]["page"], 2)
        self.assertIn("약관에 동의", result.text)
        self.assertIn("여행사가 승낙", result.text)
