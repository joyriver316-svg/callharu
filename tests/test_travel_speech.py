import unittest

from voice.stt.travel_stt import repair_travel
from core.consultation.customer_memory import polish


class Speech(unittest.TestCase):
    def test_context(self):
        for raw,alt,expected in (
                ("잔금나쁘기안을연장","잔금납부기한을연장","잔금납부기한을연장"),
                ("약간조건을알려줄수있나요","약관 조건을 알려줄 수 있나요","약관조건을알려줄수있나요"),
                ("약과를따르면위약금", "약관에 따르면 위약금", "약관에따르면위약금"),
                ("복사리발생해서여행취소", "폭설이 발생해서 여행 취소", "폭설이발생해서여행취소"),
                ("약권에따르면잔금나쁘기되나요", "약관에 따르면 잔금 납부기한 어떻게 되나요", "약관에따르면잔금납부기한되나요")):
            self.assertEqual(repair_travel(raw,alt),expected)

    def test_ambiguous(self):
        for raw,alt in (("약간 늦게 출발해요","약관 늦게 출발해요"),
                        ("여행 간식 약과","여행 간식 약관"),
                        ("복사리 여행 취소 2일 전","폭설이 여행 취소 3일 전"),
                        ("약과를 따르면 위약금 3만원","약관에 따르면 위약금 5만원"),
                        ("복사리 여행 취소","복사리 여행 취소"),
                        ("복사리 말고 여행 취소","폭설이 여행 취소")):
            self.assertEqual(repair_travel(raw,alt),raw)

    def test_customer(self):
        for line,want in (("위약금을 줄이는 방법 궁금한 점이 있어요요요,요, 요, 요가요?","위약금을 줄이는 방법을 알려 주실 수 있나요?"),
                          ("예외 조건이 있으시나요?","예외 조건이 있나요?"),
                          ("담당자가 있으신가요?","담당자가 있으신가요?"),
                          ("방법이 있으시면 알려주세요?","방법이 있으면 알려 주실 수 있나요?"),
                          ("잔금 납부 기한 연장은 어떻게 되나요?","잔금 납부 기한을 연장할 수 있나요?"),
                          ("이틀 전 환급이 가능하신가요?", "이틀 전 환급이 가능한가요?")):
            self.assertEqual(polish(line),want)
