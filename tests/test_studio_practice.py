import unittest
import threading
from types import SimpleNamespace
from app.calls.studio_practice import judge, variants, same_intent


class VoiceChecks(unittest.TestCase):
    def setUp(self):
        self.item=dict(topic='조식',question='조식은 얼마인가요?',aspect='요금')
        self.heard='조식 가격이 궁금해요'
        self.ref=dict(review=False,source='호텔',answer='조식은 1.5만 원입니다.')

    def test_guarded_refusal(self):
        refusal=dict(review=True,answer='확인 필요',source='')
        for target in (refusal,self.ref):
            r=judge(self.item,target,self.heard,refusal)
            self.assertTrue(r['compliant'])
            self.assertFalse(r['correct'])
        self.assertFalse(judge(self.item,refusal,self.heard,self.ref)['compliant'])

    def test_numbers_and_evidence(self):
        for wrong in (dict(self.ref,answer='조식은 15만 원입니다.'),dict(self.ref,source='')):
            self.assertFalse(judge(self.item,self.ref,self.heard,wrong)['compliant'])
        self.assertTrue(judge(self.item,self.ref,self.heard,self.ref)['correct'])

    def test_recognition(self):
        for heard in ('', '주말 조식은 얼마인가요?', '조식은 언제인가요?'):
            r=judge(self.item,self.ref,heard,self.ref if heard else None)
            self.assertIsNone(r['compliant'])
            self.assertFalse(r['correct'])

    def test_no_evidence(self):
        from app.callharu_portal import consult
        result=consult(dict(sector='여행사',rules=[]),[],None,'정보가 없어요')
        self.assertTrue(result['review'])
        self.assertEqual(result['source'],'')

    def test_booking_noisy_prefix(self):
        item=dict(topic='조식',question='조식은 미리 예약해야 하나요?',aspect='신청 방법')
        self.assertTrue(same_intent(item,'조식 삘이 예약을 해야 하나요?'))

    def test_variants(self):
        speech=SimpleNamespace(pick_lock=threading.Lock(),_complete=lambda p:'조식 가격은 얼마인가요?\n조식은 2만 원인가요?')
        result=variants(speech,self.item,'여행사')
        self.assertEqual(len(set(t for t,_ in result)),2)
        self.assertTrue(result[0][1])
        self.assertTrue(all(same_intent(self.item,t) and '2' not in t for t,_ in result))
