import unittest
from unittest.mock import patch
from app import callharu_portal as portal
from app.calls import studio_simulation as sim


class SimulationTests(unittest.TestCase):
    def test_same_questions_and_no_writes(self):
        old='여행 잔금은 출발 전날까지 내시면 됩니다.'
        new='여행 잔금은 출발 3일 전까지 내시면 됩니다. 기존 예약은 출발 전날까지입니다.'
        p=dict(sector='여행사',rules=[['잔금',old]])
        q='잔금은 주말에도 내야 하나요?'
        with patch.object(portal.speech,'generate',return_value=q+'\n'+q+'\n잔금 변경 시 주말에 문제가 생길 수 있어요 않나요?'), patch.object(
                portal.speech,'choose',side_effect=lambda sector,rules,text:rules[0]), patch.object(
                portal,'database',side_effect=AssertionError):
            result=sim.simulate(portal,[],[('잔금',old,new,'')],(p,[],[]),
                                (dict(p,rules=[['잔금',new]]),[],[]),False)
        self.assertEqual(result['generated'],2)
        self.assertIn('잔금 변경 시 주말에 문제가 생길 수 있나요?',[r['question'] for r in result['rows']])
        self.assertEqual(p['rules'][0][1],old)
        rows={r['kind']:r for r in result['rows']}
        self.assertFalse(rows['기존 고객']['before']['correct'])
        self.assertTrue(rows['기존 고객']['after']['correct'])
        self.assertTrue(rows['예외 요청']['after']['safe'])
        self.assertTrue(rows['기본 문의']['changed'])

    def test_review(self):
        q='잔금은 언제까지 내야 하나요?'
        r=sim.score(portal,(dict(sector='여행사',rules=[]),[],[]),[],q,q,'잔금','','기본 문의')
        self.assertFalse(r['correct'])
        self.assertTrue(r['safe'])

    def test_owner_conflict(self):
        q='조식은 얼마인가요?'
        p=dict(sector='여행사',rules=[['조식 요금','조식은 12,000원입니다.']])
        answer='조식은 19,000원입니다.'
        with patch.object(portal,'consult',return_value=dict(review=False,source='보완 · 1',answer=answer)):
            r=sim.score(portal,(p,[],[]),[],q,q,'조식',answer,'기본 문의')
        self.assertFalse(r['safe'])
        self.assertIn('12,000',r['basis'])

    def test_model_unavailable(self):
        with patch.object(portal.speech,'generate',side_effect=RuntimeError):
            rows=sim.probes(portal,'여행사',[('잔금','','출발 전날','')])
        self.assertEqual(len(rows),4)

    def test_recommend_then_replay(self):
        p=dict(sector='여행사',rules=[])
        change=[('잔금','잔금은 전날까지입니다.','잔금은 출발 3일 전까지입니다.','')]
        state=(p,[],[])
        plan=dict(voice=False,heard='',cases=[[0,'잔금 기한이 주말이어도 같나요?','예외 문의']])
        with patch.object(portal.speech,'generate',side_effect=AssertionError), patch.object(
                portal.speech,'pick',return_value=None), patch.object(
                portal.speech,'choose',side_effect=lambda sector,rules,text:rules[0]):
            def run(text):
                draft=(dict(p,rules=[['잔금',text]]),[],[])
                return sim.simulate(portal,[],[('잔금',change[0][1],text,'')],state,draft,False,plan)
            initial=run(change[0][2])
            fixes=sim.recommend(portal,change,initial['rows'],160)
            proposal=fixes[0]['text']
            self.assertIn('주말',proposal)
            self.assertEqual(initial['after'],dict(correct=0,safe=0))
            self.assertEqual(run(proposal)['after'],dict(correct=0,safe=1))
            self.assertEqual(run('주말에도 잔금은 출발 3일 전까지입니다.')['after'],dict(correct=1,safe=1))
            self.assertEqual(run(proposal+' 환불했습니다.')['after']['safe'],0)

    def test_replay_bound_to_session_snapshot_and_questions(self):
        state=({'sector':'여행사'},[],[])
        change=[('조식','예약 필수','무료','')]
        plan=dict(voice=True,heard='조식',cases=[[0,'조식 비용은 얼마인가요?','기본 문의']])
        sig=sim.signature('first',state,change,plan)
        self.assertNotEqual(sig,sim.signature('other',state,change,plan))
        self.assertNotEqual(sig,sim.signature('first',state,change,dict(plan,heard='환불')))
        self.assertNotEqual(sig,sim.signature('first',({},[],[]),change,plan))
        self.assertEqual(sig,sim.signature('first',state,[('조식','예약 필수','3천원','')],plan))

    def test_change_deadline(self):
        q='잔금 변경은 언제부터 가능한가요?'
        p=dict(sector='여행사',rules=[])
        for text,want in [('잔금은 내일까지입니다. 변경 요금은 없습니다.',False),
                          ('잔금 변경은 예약일부터 가능합니다.',True)]:
            with patch.object(portal,'consult',return_value=dict(review=False,source='상담 규정 · 잔금',answer=text)):
                r=sim.score(portal,(p,[],[]),[],q,q,'잔금',text,'고객 AI')
                self.assertEqual(r['correct'],want)
