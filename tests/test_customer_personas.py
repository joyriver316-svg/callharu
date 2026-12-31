import unittest
from types import SimpleNamespace
from core.consultation.customer_personas import LABELS, opening, assess, probe
from core.consultation.customer_outcome import ACCEPT, STAFF, MORE, evaluate
from core.consultation.customer_memory import Memory
from admin.operations.comparison_history import capture


class ProfileTests(unittest.TestCase):
    def call(self,kind):
        return SimpleNamespace(persona=kind,persona_replies=[],count=1,limit=1,
            memory=Memory(),question=opening(kind,"잔금은 언제 내나요?"),asked=[],
            numbers=SimpleNamespace(pending=None),confirming=False,
            heard="잔금은 출발 전날까지 내시면 됩니다.")

    def test_same_answer_different_requirements(self):
        expected=dict(rational=ACCEPT,benefit=MORE,proof=MORE,upset=MORE,human=STAFF)
        self.assertEqual(set(LABELS),set(expected))
        for kind,action in expected.items():
            with self.subTest(kind):
                c=self.call(kind)
                evaluate(c)
                self.assertEqual(c.verdict["action"],action)
                if action==MORE:
                    c.memory.receive(c)
                    plan=c.memory.negotiate(c)
                    self.assertTrue(plan)
                    self.assertIn(dict(proof="약관",benefit="할인",upset="걱정")[kind],plan)

    def test_complementary_information(self):
        for kind,reply in [('proof','국내여행약관 2쪽에서 확인하세요.'),('upset','많이 걱정되셨겠어요.'),
                           ('benefit','여행요금 할인이 적용됩니다.')]:
            with self.subTest(kind):
                c=self.call(kind)
                evaluate(c)
                c.memory.receive(c)
                c.asked.append(c.memory.negotiate(c))
                c.count+=1
                c.heard=reply
                evaluate(c)
                self.assertEqual(c.verdict['action'],ACCEPT)

    def test_unverified_or_missing_facts(self):
        for kind,reply in [('proof','약관을 확인해 보세요.'),('benefit','할인은 직원 확인이 필요합니다.'),
                           ('upset','죄송합니다.'),('proof','등록된 약관 2쪽입니다.')]:
            c=self.call(kind)
            c.limit=0
            c.heard=reply
            evaluate(c)
            self.assertEqual(c.verdict['action'],STAFF)

    def test_transfer_request(self):
        from core.consultation.customer_outcome import acknowledge_transfer
        c=self.call("human")
        c.heard="이 통화에서는 직원 연결이 어렵습니다."
        self.assertIn("직접 담당자에게",evaluate(c))
        self.assertEqual(c.verdict['action'],STAFF)
        reply="잔금은 출발 전날까지 내시면 됩니다."
        self.assertTrue(acknowledge_transfer("잔금이 궁금해요. 담당자와 직접 통화하고 싶어요.",reply).startswith("담당자"))
        for q in ["담당자와 통화하고 싶지 않아요","담당자 이름이 뭔가요","기한이 언제예요"]:
            self.assertEqual(acknowledge_transfer(q,reply),reply)

    def test_safety(self):
        c=self.call('benefit')
        c.heard+=' 할인은 적용되지 않습니다.'
        evaluate(c)
        self.assertEqual(c.verdict['action'],MORE)
        self.assertFalse(self.call('benefit').persona_replies)
        t=capture(dict(role=0,text='안내',persona='upset',phase='before',patterns=[]))
        self.assertEqual((t['persona'],t['phase']),('upset','before'))
