import unittest
from types import SimpleNamespace
import numpy as np
from core.consultation.customer_outcome import judge, evaluate, ACCEPT, MORE, STAFF
from voice.streaming.voice_delivery import level_pcm
from admin.operations import comparison_history


class CustomerOutcome(unittest.TestCase):
    def test_accept_and_stop_early(self):
        q="잔금은 언제 내야 하나요?"
        self.assertEqual(judge(q,"걱정이 크시겠습니다. 잔금은 출발 전날까지 내시면 됩니다.",3)[0],ACCEPT)
        self.assertEqual(judge(q,"문의해 주셔서 감사합니다. 출발 전날까지 내시면 됩니다.",0)[0],ACCEPT)
        for a in ("담당 직원에게 문의해 주세요.","계약금은 출발 전날까지 내세요.","","잔금 기한을 확인해야 합니다."):
            self.assertEqual(judge(q,a,1)[0],MORE)
            self.assertEqual(judge(q,a,0)[0],STAFF)

    def test_homophone(self):
        from admin.policies.policy_speech import heard_advisor
        for term in ("장금","참금"):
            spoken=term+"은출발전날까지내시면됩니다"
            self.assertEqual(heard_advisor(spoken,"잔금은 언제 내나요?"),"잔금은출발전날까지내시면됩니다")
            self.assertEqual(heard_advisor(spoken,"계약금은 언제 내나요?"),spoken)

    def test_unresolved(self):
        for q in ("잔금 기한 연장이 되나요?", "잔금을 나눠 낼 수 있나요?"):
            self.assertEqual(judge(q,"잔금은 출발 전날까지 내세요.",1)[0],MORE)
            self.assertEqual(judge(q,"잔금은 출발 전날까지 내세요.",1,True)[0],STAFF)
        self.assertEqual(judge("잔금은 언제 내나요?", "걱정이 크시겠습니다. 잔금은 출발 전날까지 내시면 됩니다.",0)[0],ACCEPT)
        self.assertEqual(judge("담당자와 통화할 수 있나요?", "확인하겠습니다.",3)[0],STAFF)

    def test_goal_before_side_question(self):
        call=SimpleNamespace(count=2,limit=1,question="잔금 연장이 되나요?",asked=["약관 몇 쪽인가요?"],
            heard="약관 2쪽입니다.",memory=SimpleNamespace(replies=["직원 검토가 필요합니다."]))
        self.assertIn("담당자",evaluate(call))
        self.assertTrue(call.ending)
        self.assertEqual(call.verdict['action'],STAFF)

    def test_history(self):
        rows=[dict(role=1,text="잔금을 언제 내나요?"),dict(role=0,text="잔금은 출발 전날까지 내세요.")]
        extra=[dict(role=1,text="감사합니다.",terminal=True),dict(role=0,text="감사합니다.",terminal=True)]
        self.assertEqual(comparison_history.next_question(rows),comparison_history.next_question(rows+extra))

    def test_volume(self):
        x=(np.sin(np.arange(24000)*.08)*2600).astype("<i2")
        y=np.frombuffer(level_pcm(x.tobytes()),dtype="<i2")
        self.assertGreater(y.max(),x.max())
        self.assertEqual(len(y),len(x))
        self.assertTrue(np.all(np.sign(x)==np.sign(y)))
        self.assertEqual(level_pcm(bytes(48000)),bytes(48000))
        loud=x*12
        self.assertLessEqual(np.abs(np.frombuffer(level_pcm(loud.tobytes()),dtype="<i2")).max(),30800)
