import shutil
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slide_sound import balanced_take


@unittest.skipUnless(shutil.which("ffmpeg"), "requires FFmpeg loudness meter")
class SlideSoundTests(unittest.TestCase):
    def test_constant_gain_keeps_pauses_and_timbre(self):
        x = np.sin(2 * np.pi * 440 * np.arange(48000) / 48000)
        pcm = np.r_[x * 1800, np.zeros(5000), x * 2800].astype("<i2")
        result, info = balanced_take(pcm.tobytes(), 48000)
        self.assertGreater(info["gainDb"], 0)
        self.assertLessEqual(info["gainDb"], 8)
        self.assertLessEqual(info["peakDb"] + info["gainDb"], -1.99)
        np.testing.assert_allclose(
            np.frombuffer(result, dtype="<i2"),
            pcm * 10 ** (info["gainDb"] / 20),
            atol=0.51,
        )

    def test_silence_stays_silent(self):
        self.assertEqual(balanced_take(bytes(96000), 48000), (bytes(96000), None))

    def test_peak_limits_boost(self):
        x = np.zeros(48000, dtype="<i2")
        x[::100] = 32000
        result, info = balanced_take(x.tobytes(), 48000)
        self.assertLess(info["gainDb"], 0)
        self.assertLess(np.max(np.frombuffer(result, dtype="<i2")), 27000)
