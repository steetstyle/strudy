import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slide_motion import validate, motion_cues, MODES
from motion_canvas import number, draw_motion
from slide_sound import clear_voice


def example(mode, rows):
    return dict(mode=mode, rows=rows, title="Değişim", takeaway="Hesaplanır.")


class AnimationTests(unittest.TestCase):
    def test_check_arithmetic_in_model_rows(self):
        good = example(
            "equation",
            [["İlk satır", "2 × 3 − 1 × 2 + 1 = 5"], ["Sonuç", "6 + (−2) = 4"]],
        )
        self.assertTrue(validate(good))
        good["rows"][0][1] = "3 × 3 − 1 × 2 + 1 = 5"
        self.assertFalse(validate(good))

    def test_shapes(self):
        self.assertEqual(number("2.048 simge"), 2048)
        self.assertEqual(number("9,8 m/s²"), 9.8)
        for mode, row in [
            ("layers", ["X", "0"]),
            ("layers", ["X", "100000"]),
            ("bars", ["A", "eksi"]),
            ("scan", ["test", "y", "rule"]),
            ("parallel", ["a", "b"]),
        ]:
            self.assertFalse(validate(example(mode, [row, row])))
        self.assertFalse(validate(example("fall", [["2", "-1"]])))

    def test_every_mode_changes_inside_drawing(self):
        for mode in MODES:
            rows = [["A", "2", "işlem", "B"], ["B", "4", "işlem", "C"]]
            if mode in ("fall", "energy"):
                rows = [["10", "9,8"]]
            if mode == "scan":
                rows = [["tek", "t", "ilk"], ["tek", "k", "son"]]
            m = example(mode, rows)
            self.assertTrue(validate(m))

            def draw(t):
                return (
                    draw_motion(640, 1, m, t, False).crop((0, 100, 640, 295)).tobytes()
                )

            self.assertNotEqual(draw(0.03), draw(0.87), mode)

    def test_cross_phrase_and_word_clock(self):
        scene = dict(
            hit=[0, 1],
            motion=example("equation", [[s, "x"] for s in ("A", "B", "C", "Sonuç")]),
        )
        cue = dict(text="Şimdi sonuç", fraction=0.25, offset=18)
        cues = list(
            motion_cues(cue, dict(scene=scene, step=1), [dict(offset=24, start=6)], 10)
        )
        self.assertEqual([c[0] for c in cues], [0.25, 0.6])
        self.assertEqual([c[2]["interval"] for c in cues], [[0.5, 0.75], [0.75, 1]])

    def test_clear_voice_removes_rumble_without_moving_words(self):
        t = np.arange(48000) / 48000
        a = (
            np.sin(2 * np.pi * 78 * t) * 7200 + np.sin(2 * np.pi * 220 * t) * 5200
        ).astype("<i2")
        b = np.frombuffer(clear_voice(a.tobytes(), 48000), dtype="<i2")
        self.assertEqual(len(a), len(b))
        levels = np.abs(np.fft.rfft(b)) / np.maximum(1, np.abs(np.fft.rfft(a)))
        self.assertLess(levels[78], 0.23)
        self.assertGreater(levels[220], 0.8)
        self.assertEqual(clear_voice(bytes(96000), 48000), bytes(96000))
