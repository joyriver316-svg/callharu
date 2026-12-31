import json
from unittest import TestCase

from labs.policy import DOCUMENT, PolicyIndex, PolicyGenerator, TravelPolicy, streamed_objects
from voice.stt.voice import policy_hotword_lines


def sse(fragment):
    return ("data: " + json.dumps({"choices": [{"delta": {"content": fragment}}]}) + "\n").encode()


class PolicyOntologyTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = PolicyIndex(DOCUMENT)

    def test_registration_links_concepts_and_terms_to_actual_document(self):
        graph = self.index.ontology
        self.assertIn("남은 여행비", graph.concepts["잔금"].aliases)
        self.assertIn(10, graph.concepts["잔금"].chunk_ids)
        self.assertIn("폭설", graph.hotwords())
        self.assertNotIn("폭설", graph.concepts["천재지변"].aliases)
        hints = policy_hotword_lines(graph.hotwords())
        self.assertIn("계좌이체 :1.5", hints)

    def test_payment_deadline_has_a_grounded_first_reply(self):
        policy = TravelPolicy(self.index, None)
        first = next(policy.stream_replies("남은 여행비는 언제까지 내면 돼요?"))
        self.assertIn("여행 출발 전날", first.text)
        self.assertEqual(first.sources[0]["page"], 2)
        self.assertIn("잔금을 여행출발 전일까지", first.sources[0]["quote"])
        self.assertIsNone(policy.direct_ontology_reply("오늘 잔금 기한을 넘겼는데 환불되나요?"))

    def test_weather_does_not_guarantee_a_departure_or_cancellation(self):
        policy = TravelPolicy(self.index, None)
        reply = next(policy.stream_replies("폭설이면 여행 출발은 어떻게 돼요?"))
        self.assertIn("여행 목적을 달성할 수 없으면", reply.text)
        self.assertNotIn("%", reply.text)
        self.assertIn("천재지변", reply.sources[0]["quote"])

    def test_first_response_object_is_yielded_before_second_arrives(self):
        def events():
            yield sse('[{"text":"첫 문장')
            yield sse('입니다."},')
            raise AssertionError("Looked beyond the first complete claim")

        self.assertEqual(next(streamed_objects(events())), {"text": "첫 문장입니다."})

    def test_unsupported_quote_is_not_spoken(self):
        def generate(question, history, chunks, stopped):
            yield {
                "kind": "answer", "sources": [chunks[0].id],
                "text": "무조건 99% 전액 환불됩니다.",
            }

        model = PolicyGenerator("http://localhost", "")
        model.stream = generate
        first = next(TravelPolicy(self.index, model).stream_replies("여행자 보험에 대해 설명해 주세요."))
        self.assertNotIn("전액 환불", first.text)
