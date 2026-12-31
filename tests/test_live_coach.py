import json
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from admin.policies import policy_center as c
from tests import test_travel_terms
from admin.operations.live_coach import Coach, focus
from admin.policies.policy_speech import spoken_korean

class Coaching(unittest.TestCase):
    setUp=test_travel_terms.Travel.setUp

    def test_handoff(self):
        call=c.ProjectCall(dict(projectId=self.pid,revision=self.p["revision"],limit=3,question="잔금 문의"))
        call.index=2
        call.heard="잔금은 언제까지 내나요?"
        call.generate(None)
        original=list(call.advisor.history)
        call.resume={"prior":1}
        coach=Coach(call)
        self.assertIn("잔금",coach.data["previous"]["question"])
        coach.listen("잔금 납부일을 연장할 수 있을까요?",dict(cue="중립",active=True))
        self.assertIn("연장",coach.data["reply"])
        self.assertTrue(coach.data["sources"])
        self.assertTrue(coach.data["related"])
        coach.listen("그럼 잔금을 나눠 낼 수 있을까요?",dict(cue="중립",active=True))
        self.assertIn("분할 납부가",coach.data["reply"])
        self.assertEqual(original,call.advisor.history)

    def test_limits(self):
        coach=Coach(None)
        coach.update("010-1234-5678 너무 답답해요. 환불 말고요","담당자 확인",dict(cue="불만 표현"),
                     "안내 권한 외",[dict(text="비공개")])
        self.assertNotIn("1234",str(coach.data))
        self.assertTrue(coach.data["issue"] and coach.data["rejected"])
        self.assertFalse(coach.data["sources"])
        self.assertIn("확인",coach.data["reply"])
        coach.update("해결됐어요","네",dict(cue="해결 확인"))
        self.assertFalse(coach.data["issue"])

    def test_preserve_request(self):
        coach=Coach(None)
        coach.update("잔금 납부일을 연장하고 싶어요","검토가 필요합니다.",dict(cue="중립"),
                     evidence=[dict(text="납부 기한은 출발 전날입니다.")])
        coach.update("담당자 연결해주세요","",dict(cue="중립",reason="고객이 연결 요청"))
        self.assertTrue(coach.data["related"])
        self.assertIn("연장",coach.data["request"])
        coach.update("다른 문의입니다.","",dict(cue="중립"))
        self.assertFalse(coach.data["sources"])

    def test_focus(self):
        history=[dict(who="고객",text=t) for t in ("납부일 연장","직원 연결")]
        with patch("admin.operations.live_coach.urlopen") as http:
            response=http.return_value.__enter__.return_value
            for choice,expected in (("1","납부일 연장"),("9",""),("환불 승인","")):
                response.read.return_value=json.dumps(dict(choices=[dict(message=dict(content=choice))]))
                self.assertEqual(focus(SimpleNamespace(url="http://127.0.0.1",token=""),history),expected)

    def test_retry(self):
        from core.consultation.project_calls import recover_tail
        pcm=b"\x01\x02"*9000+bytes(4800)+b"\x01\x02"*9000
        text="어렵습니다원하시는납정의담당권에"
        with patch("core.consultation.project_calls.decode",return_value="원하시는납부일을정해담당직원에게문의해주세요"):
            self.assertTrue(recover_tail(pcm,text).endswith("문의해주세요"))
            self.assertEqual(recover_tail(pcm,text+"3만원"),text+"3만원")
        with patch("core.consultation.project_calls.decode",return_value="원하시는납부일을승인합니다"):
            self.assertEqual(recover_tail(pcm,text),text)

    def test_asr(self):
        self.assertEqual(spoken_korean("잔금브이를연장할수있나요").replace(" ",""),"잔금납부일을연장할수있나요")
        self.assertEqual(spoken_korean("브이를 보여주세요"),"브이를 보여주세요")
