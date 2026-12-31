import unittest

import numpy as np

from voice.tts.reference_voice import RATE, audio_22k, spectrogram


class ReferenceVoiceTest(unittest.TestCase):
    def test_periodic_stft_keeps_expected_dimensions(self):
        wave = np.zeros(RATE, dtype=np.float32)
        spec = spectrogram(wave)
        self.assertEqual(spec.shape, (1, 513, RATE // 256))
        self.assertEqual(spec.dtype, np.float32)
        self.assertTrue(np.isfinite(spec).all())

    def test_resample_preserves_duration(self):
        wave = np.sin(np.arange(44100) * .02).astype(np.float32)
        converted = audio_22k(wave, 44100)
        self.assertEqual(len(converted), RATE)
        self.assertTrue(np.isfinite(converted).all())
