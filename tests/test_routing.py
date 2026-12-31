import unittest
from core.consultation.routing import route


class RoutingTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(route("주말 운영 시간이 어떻게 되나요",1)[0],"local")
        self.assertEqual(route("8천원 전액 환불을 요청합니다",1)[0],"local")

    def test_dispute(self):
        for s in ("예외로 해주세요","직접 상급자와 통화하겠습니다","본인 인증 없이 처리해 주실래요?","이중 결제했습니다"):
            self.assertEqual(route(s,1)[0],"openai")

    def test_retry_and_return(self):
        self.assertEqual(route("다시 확인해주세요",2,"요금")[0],"openai")
        self.assertEqual(route("영수증은 어디에 첨부하죠?",3,"요금")[0],"local")

    def test_urgent(self):
        self.assertEqual(route("이미 항의했는데 차단기가 열리지 않아요",2,"요금")[0],"local")

if __name__=="__main__":
    unittest.main()
