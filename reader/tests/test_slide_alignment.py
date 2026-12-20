import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slide_alignment import decode, tokens
from slide_focus import focus_track, speech_track, word_spots


class AcousticTests(unittest.TestCase):
    def test_ctc_follows_audio_silence_instead_of_word_length(self):
        def align(gap):
            frames = [0, 1, 1, 0, 3] + [0] * gap + [2, 2, 0]
            logits = np.full((len(frames), 4), -20.0)
            logits[np.arange(len(frames)), frames] = 0.0
            model = SimpleNamespace(
                logprobs=lambda _: logits,
                vocab={"a": 1, "b": 2},
                sep=3,
                blank=0,
                hop=320,
            )
            return decode(None, "A. B.", model)["words"]

        early, late = align(2), align(42)
        self.assertEqual(early[0], late[0])
        self.assertAlmostEqual(late[1]["start"] - early[1]["start"], 0.8)
        self.assertAlmostEqual(speech_track("A. B.", late, 2)[1]["fraction"], 0.47)
        self.assertEqual(late[1]["index"], 1)

    def test_names_punctuation_and_acronyms(self):
        self.assertEqual(
            list(tokens("İki [ Qwen ] σ")),
            [(0, 0, ["iki"]), (2, 6, ["kuen"]), (4, 13, ["sigma"])],
        )
        with self.assertRaises(ValueError):
            speech_track("Eksik.", [], 2)

    def test_switch_column_and_compare_full_formulas(self):
        lines = [
            ("F(x) = a", [(10, 100, 75, 120)]),
            ("b", [(65, 120, 75, 139)]),
            ("Other(x) = c", [(410, 100, 480, 120)]),
            ("d", [(460, 120, 475, 139)]),
        ]
        speech = "Önce solda. Other ile devam. Doğrudan böleriz. İki yöntemin farkı."
        offsets = [speech.index(t) for t in ["Önce", "Other", "Doğrudan", "İki"]]
        words = [
            dict(offset=o, start=t, end=t + 0.2)
            for o, t in zip(offsets, [0.1, 1.5, 3.1, 4.8])
        ]
        with patch("slide_focus.layout", return_value=lines):
            result = focus_track(None, 0, "", speech, [0, 0, 0, 0], words, 5)
        self.assertEqual(
            [v[1] for v in result],
            [
                [(10, 100, 75, 139)],
                [(410, 100, 480, 139)],
                [(10, 100, 75, 139), (410, 100, 480, 139)],
            ],
        )
        self.assertAlmostEqual(result[1][0], 0.3)

    def test_value_uses_spoken_span_only_in_active_row(self):
        chars = [(i, 2, i + 1, 10) for i in range(5)]
        words = [dict(index=i, start=i, end=i + 0.7) for i in range(4)]
        self.assertEqual(
            word_spots(
                [("2.048", chars)],
                [(0, [(0, 2, 5, 10)], "")],
                "iki bin kırk sekiz",
                words,
                4,
            ),
            [(0, 0.925, (0, 2, 5, 10))],
        )
