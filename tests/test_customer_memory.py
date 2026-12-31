import unittest
from types import SimpleNamespace
from core.consultation.customer_memory import Memory, detail
from voice.stt.travel_stt import repair_travel


class CustomerTests(unittest.TestCase):
    def setUp(self):
        self.call=SimpleNamespace(heard="위약금이 있습니다",question="취소 가능한가요?",
            asked=[],confirming=False,numbers=SimpleNamespace(pending=None))
        self.m=Memory("위약금 줄이기")

    def test_adapt(self):
        self.m.receive(self.call)
        self.assertEqual(self.m.current,"근거 요청")
        original=self.m.trace()
        self.call.heard="불가능합니다"
        self.m.receive(self.call)
        self.assertEqual(self.m.current,"대안 협상")
        self.assertIn("위약금이 있습니다",self.m.prompt(self.call))
        self.assertEqual(len(original["answers"]),1)
        self.assertFalse(Memory().moves)
        self.assertTrue(self.m.duplicate(self.call,"취소가능한가요"))

    def test_fast_alternative(self):
        m=Memory("잔금 납부")
        self.call.question="기한 연장이 될까요?"
        self.call.heard="기한을 넘기기는 어렵습니다."
        m.receive(self.call)
        line=m.negotiate(self.call)
        self.assertIn("나눠",line)
        self.call.asked.append(line)
        self.assertIsNone(m.negotiate(self.call))

    def test_confirm(self):
        self.call.numbers.pending=True
        self.m.receive(self.call)
        self.assertFalse(self.m.moves)
        self.assertEqual(detail("숙박 여행 이틀 전 취소",["취소 시점"]),"이틀 전")

    def test_payment_terms_require_acoustic_confirmation(self):
        self.assertEqual(repair_travel("납부 기안을 연장해 주세요","납부 기한을 연장해 주세요"),"납부 기한을 연장해 주세요")
        self.assertEqual(repair_travel("납부 기안을 연장해 주세요","납부 기안을 연장해 주세요"),"납부 기안을 연장해 주세요")
        self.assertEqual(repair_travel("기안을 3일 연장","기한을 5일 연장"),"기안을 3일 연장")

    def test_payment_particles(self):
        from admin.policies.policy_speech import spoken_korean
        self.assertEqual(spoken_korean("잔금 납부일를 연장할 수 있는가요?"),"잔금 납부일을 연장할 수 있나요?")
        self.assertEqual(spoken_korean("국내 여행 무늬를 도와드리겠습니다."),"국내 여행 문의를 도와드리겠습니다.")
        self.assertEqual(spoken_korean("분할 납부가 가능한지 무늬 해주세요."),"분할 납부가 가능한지 문의해주세요.")
        self.assertEqual(spoken_korean("이 조익만으로 알 수 없습니다."),"이 조항만으로 알 수 없습니다.")
        for utterance in ("이 무늬가 예뻐요.", "음식을 드시고 출발하세요.", "납부일을 3일 연장할 수 없나요?", "잔금 30만 원이 아니라 13만 원이에요.", "기한 내 납부가 불가능합니다."):
            self.assertEqual(spoken_korean(utterance),utterance)

    def test_travel(self):
        self.assertEqual(repair_travel("복선 탓에 여행 취소","폭설 탓에 여행 취소"),"폭설 탓에 여행 취소")
        self.assertEqual(repair_travel("계약금한급절차","계약금환급절차"),"계약금환급절차")
        for raw,alt in [("복선 철도","폭설 철도"),("장금 3만원 납부","잔금 5만원 납부"),("복선 일정 취소","다른 일정 취소")]:
            self.assertEqual(repair_travel(raw,alt),raw)
