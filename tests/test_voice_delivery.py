import unittest
from types import SimpleNamespace
import numpy as np
from voice.streaming.voice_delivery import analyze, acoustic, deliver
from core.policies.answer_design import DEFAULT


def wave(f,amp=.12,duration=.6):
    t=np.arange(int(24000*duration))/24000
    return (amp*32767*np.sin(2*np.pi*f*t)).astype('<i2').tobytes()


class Delivery(unittest.TestCase):
    def setUp(self):
        self.c=SimpleNamespace(p=dict(profile=dict(tone='격식체'),design=dict(DEFAULT,empathy=True,style='공감 우선')),
                               plan="적용 정책 인용",numbers=SimpleNamespace(pending=False),confirming=False)

    def test_metrics(self):
        a=acoustic(wave(160)+bytes(24000)+wave(210))
        self.assertEqual(a['contour'],'상승')
        self.assertTrue(440<=a['pause_ms']<=520)
        self.assertAlmostEqual(acoustic(wave(160))['hz'],160,delta=3)
        self.assertAlmostEqual(acoustic(wave(160,.24))['dbfs']-acoustic(wave(160))['dbfs'],6,delta=.2)
        self.assertIsNone(acoustic(bytes(64000)))
        self.assertIsNone(acoustic(np.random.default_rng(1).integers(-2000,2000,24000,dtype='<i2').tobytes()))

    def test_changes(self):
        p=analyze(self.c,'잔금을 언제까지 내야 하나요',wave(135,.08))
        self.assertEqual(p['cue'],'중립')
        self.assertEqual(analyze(self.c,'네',wave(135,.08))['cue'],'중립')
        p=analyze(self.c,'잔금을 언제까지 내야 하나요',wave(185,.23,.9))
        self.assertEqual(p['cue'],'강한 강조')
        s='출발 전날까지입니다.'
        first,speed=deliver(self.c,p,s,1.08)
        self.assertLess(speed,1.08)
        self.assertTrue(first.endswith(s))
        self.assertEqual(deliver(self.c,p,s,1.08)[0],s)

    def test_design(self):
        p=analyze(self.c,'취소가 걱정돼요',wave(155))
        line='문의해 주셔서 감사합니다. 계약금은 10%입니다.'
        self.assertIn('걱정이 크시겠습니다. 계약금은 10%입니다.',deliver(self.c,p,line,1)[0])
        self.c.p['profile']['tone']='해요체'
        self.c.p['design']['banned']=['걱정']
        self.assertEqual(deliver(self.c,p,line,1)[0],line)
        self.c.p['design']['banned']=[]
        self.c.p['design']['empathy']=False
        self.assertEqual(deliver(self.c,p,line,1)[0],line)
        self.c.p['design']['empathy']=True
        self.c.numbers.pending=True
        self.assertEqual(deliver(self.c,p,'10%인가요?',1)[0],'10%인가요?')
        self.assertEqual(analyze(self.c,'걱정 없어요',wave(155))['cue'],'중립')

    def test_no_cross_call_baseline(self):
        a=analyze(self.c,'안녕하세요',wave(125))
        self.assertEqual(a['cue'],'중립')
        self.setUp()
        self.assertEqual(analyze(self.c,'납부일을 알려주세요',wave(225,.3))['cue'],'중립')
        self.assertEqual(analyze(self.c,'납부일이 언제죠',wave(150)+bytes(28800)+wave(200))['cue'],'망설임 가능')
