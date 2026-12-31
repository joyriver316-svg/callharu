import unittest
from voice.languages.voice_numbers import Guard, check, gap, parse, repeat_question


class NumbersTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(parse("계약금이 십만 원이고 위약금이 이십 퍼센트"),
                         {"금액": (100000,), "비율": (20,)})
        self.assertEqual(parse("20만 5천 원"), parse("205,000원"))
        self.assertEqual(parse("당일 여행 닷새 전"), {"일수": (5,)})
        self.assertEqual(parse("시월 삼일"), parse("10월 3일"))

    def test_calendar(self):
        self.assertEqual(gap("십이월 이십오일 출발, 십이월 이십삼일 취소"), 2)
        self.assertEqual(gap("2026년 12월 31일 취소 2027년 1월 1일 출발"), 1)
        self.assertEqual(gap("출발일은 12월 25일, 취소일은 12월 23일"),2)
        self.assertIsNone(gap("2월 30일 출발 2월 28일 취소"))
        self.assertIsNone(gap("12월 23일 출발 12월 25일 취소"))
        self.assertEqual(check("4월 31일"), ("날짜", None))

    def test_disagreement(self):
        g=Guard()
        g.alternate="숙박 여행 2일 전 취소"
        self.assertIn("며칠", g.resolve("숙박 여행 3일 전 취소")[1])
        self.assertIn("며칠", g.resolve("네")[1])
        self.assertIn("직원",g.resolve("모르겠어요")[1])
        self.assertIsNone(g.pending)

    def test_correct(self):
        g=Guard()
        self.assertIn("20만 원",g.resolve("계약금 20만원인가요")[1])
        self.assertIn("30만 원",g.resolve("아니요 30만원입니다")[1])
        used,prompt=g.resolve("네 맞습니다.")
        self.assertIsNone(prompt)
        self.assertIn("계약금",used)
        self.assertEqual(parse(used),{"금액": (300000,)})

    def test_no_false_yes(self):
        g=Guard()
        q="12월 25일 출발 12월 23일 취소"
        prompt=g.resolve(q)[1]
        self.assertEqual(repeat_question(q,g.pending,prompt),"네, 맞습니다.")
        self.assertEqual(repeat_question(q,g.pending,prompt.replace("23","13")),q)
        g.alternate="아니요"
        self.assertTrue(g.resolve("네")[1])

    def test_partial(self):
        for q in ("위약금 20 맞나요", "다 세전에 취소", "이틀 전인지 사흘 전인지", "2.5%", "20% 말고 30%"):
            self.assertTrue(Guard().resolve(q)[1])
        self.assertEqual(check("이틀 전","2일 전"), (None,None))
        self.assertEqual(check("20%","30%"), ("비율",None))
