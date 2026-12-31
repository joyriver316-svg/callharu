import unittest
import numpy as np
from admin.monitoring.parking_asr import clean, select_text

class ParkingRecognition(unittest.TestCase):
    def test_no_speech(self):
        self.assertFalse(clean(bytes(24000)).size)
        self.assertEqual(select_text("","")[0],"")
    def test_fallback_and_disagreement(self):
        self.assertEqual(select_text("출구차단기고장","")[0],"출구차단기고장")
        self.assertEqual(select_text("영수증제출","어디인가요")[0],"영수증제출")
        self.assertEqual(select_text("들어가","일요일새벽에입차되나요")[0],"일요일새벽에입차되나요")
    def test_filter(self):
        t=np.arange(24000)/24000
        s=(1500*np.sin(2*np.pi*80*t)+1200*np.sin(2*np.pi*740*t)).astype("<i2")
        out=clean(s.tobytes())
        self.assertEqual(len(out),16000)
        self.assertLessEqual(max(abs(out)),1)
        spectrum=abs(np.fft.rfft(out))
        self.assertGreater(spectrum[740],2*spectrum[80])

