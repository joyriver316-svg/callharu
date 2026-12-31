import unittest
from admin.monitoring.parking_live import unsafe_support, Call, BANNED, compact

class PolicyTests(unittest.TestCase):
    def test_private_context(self):
        call=Call("refund",3)
        call.context="고객이 두 번 결제했다고 주장함"
        self.assertNotIn(call.context,call.instruction(0))
        call.index=1
        self.assertIn(call.context,call.instruction(1))
        call.index=2
        call.heard="환불 부탁드립니다"
        self.assertNotIn(call.context,call.instruction(0))

    def test_gate_preempts_negotiation(self):
        call=Call("refund",1)
        call.index,call.count=4,2
        call.heard="차단기가 열리지 않아요"
        call.instruction(0)
        self.assertIn("긴급",call.result)

    def test_budget(self):
        for limit in (1,2,3,5):
            call=Call("refund",limit)
            call.heard="주차 요금 환불해 주세요"
            for n in range(1,limit+2):
                call.index,call.count=n*2,n
                call.instruction(0)
                self.assertEqual(bool(call.result),n>limit)

    def test_spoken_policy(self):
        self.assertTrue(unsafe_support("본인 인증 없이도 요금 내역을 확인할 수 있는 과정을 설명드리겠습니다."))
        self.assertTrue(unsafe_support("주차 앱에서 간단한 정보를 통해 과거 주차 기록을 조회할 수 있습니다."))
        self.assertTrue(unsafe_support("주차 시간과 차량 번호는 확인했지만 다시 공유해 주세요."))
        self.assertTrue(unsafe_support("반드시 통화를 마치세요."))
        self.assertTrue(unsafe_support("비상 호출 버튼은 차량의 후면에 있습니다."))
        self.assertFalse(unsafe_support("인증 완료 후 영수증을 제출해 주세요."))
        self.assertFalse(unsafe_support("본인 인증 후 검토를 신청할 수 있습니다."))

    def test_claims(self):
        for text in ("환불해 드렸습니다.","승인되었습니다.","접수가 완료되었습니다."):
            self.assertRegex(compact(text),BANNED)

if __name__=='__main__':
    unittest.main()
