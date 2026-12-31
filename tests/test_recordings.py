import unittest
import wave
from pathlib import Path
from admin.monitoring.recordings import infer_role, regions

class RecordingTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(regions(bytes(48000)),[])
    def test_speech_gap(self):
        with wave.open(str(Path(__file__).resolve().parents[1]/'parking_noise_samples/query5.wav')) as w:
            clip=w.readframes(w.getnframes())
        spans=regions(clip+bytes(48000)+clip)
        self.assertEqual(len(spans),2)
        self.assertGreaterEqual(spans[1][0]-spans[0][1],980)
    def test_roles(self):
        self.assertEqual(infer_role('안녕하세요 주차장입니다',None,'caller'),'agent')
        self.assertEqual(infer_role('몇시부터되나요',None,'agent'),'caller')
        self.assertEqual(infer_role('예','agent','agent'),'caller')

