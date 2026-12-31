import unittest

from scripts.start.local.local_speech import spoken


class LocalSpeechTests(unittest.TestCase):
    def test_readings(self):
        examples = {
            '오전 10에 열고 오후9시 닫아요': '오전 열 시에 열고 오후 아홉 시에 닫아요',
            '오후 10시에 열어요': '오후 열 시에 열어요',
            '10:30부터 21:00까지': '오전 열 시 삼십 분부터 오후 아홉 시까지',
            '09:00 ~ 18:30': '오전 아홉 시부터 오후 여섯 시 삼십 분까지',
            '오후 2시30분': '오후 두 시 삼십 분',
            '00:00, 12:00, 14:00': '오전 열두 시, 오후 열두 시, 오후 두 시',
            '24시간 영업, 2시간 무료': '이십사 시간 영업, 두 시간 무료',
            '15,000원, 1만원, 2만 원': '만 오천 원, 만 원, 이만 원',
            '20명, 3명, 4인석, 2인분': '스무 명, 세 명, 사 인석, 이 인분',
            '2026-12-25': '이천이십육년 십이월 이십오일',
            '6월 1일, 10월 3일': '유월 일일, 시월 삼일',
            '010-1234-5678': '공일공 일이삼사 오육칠팔',
            '02-123-4567': '공이 일이삼 사오육칠',
            '1588-0000': '일오팔팔 공공공공',
            '3층, 10%, 2.5km': '삼 층, 십 퍼센트, 이 점 오 킬로미터',
            '1개, 2잔, 3병': '한 개, 두 잔, 세 병',
            '2026-02-31, 25:00, A123': '2026-02-31, 25:00, A123',
            '아홉 시에 닫습니다.': '아홉 시에 닫습니다.',
        }
        for text, expected in examples.items():
            with self.subTest(text=text):
                self.assertEqual(spoken(text), expected)
                self.assertEqual(spoken(expected), expected)

