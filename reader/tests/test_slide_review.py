import re
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import write_json
from slide_focus import choice_mentions, focus_track, regions
from slide_review import numeric_evidence, pieces, resolve, review


def lines(*texts):
    return [(t, [(0, i * 60, 120, i * 60 + 20)]) for i, t in enumerate(texts)]


class ReviewTests(unittest.TestCase):
    def test_two_percentages_in_one_sentence_even_if_both_passes_are_wrong(self):
        speech = "Yüzde on olasılık varken yüzde seksen düzeyine yükseldi."
        checks = [[k, pos, s, 0] for k, pos, s in pieces(speech)]
        times = [0.1, 0.4, 0.6, 1.1, 2.6, 3.1, 3.4, 3.8]
        words = [
            dict(offset=m.start(), start=t, end=t + 0.15)
            for m, t in zip(re.finditer(r"\S+", speech), times, strict=True)
        ]
        with patch("slide_focus.layout", return_value=lines("%10 2,30", "%80 0,22")):
            result = focus_track(None, 0, "", speech, [0], words, 4, checks)
        self.assertEqual(
            [(t, label) for t, _, label in result],
            [(0.025, "%10 2,30"), (0.65, "%80 0,22")],
        )

    def test_disagreement_clears_previous_focus(self):
        speech = "Kaynak açık. Biraz düşünelim."
        checks = [[k, pos, s, 0 if k == 0 else -1] for k, pos, s in pieces(speech)]
        words = [dict(offset=0, start=0, end=0.2), dict(offset=13, start=1, end=1.2)]
        with patch(
            "slide_focus.layout", return_value=lines("Kaynak açık", "Kaynak kapalı")
        ):
            result = focus_track(None, 0, "", speech, [0, 1], words, 2, checks)
        self.assertEqual(result[-1], (0.5, [], ""))

    def test_choice_value_and_suffix_are_distinct(self):
        data = lines("A 9,8", "B 14,0", "C 19,8", "D 39,2")
        choices = list(
            enumerate(
                [
                    "dokuz virgül sekiz",
                    "on dört virgül sıfır",
                    "on dokuz virgül sekiz",
                    "otuz dokuz virgül iki",
                ]
            )
        )
        self.assertEqual(
            choice_mentions(data, choices, "on dokuz virgül sekiz"), [(0, 2)]
        )
        self.assertEqual(choice_mentions(data, choices, "B şıkkı"), [(0, 1)])

    def test_numeric_collision_and_sign(self):
        self.assertIsNone(numeric_evidence(lines("%10", "%10"), "yüzde on"))
        self.assertIsNone(numeric_evidence(lines("%10"), "yüzde on iki"))
        self.assertEqual(
            numeric_evidence(lines("0,25", "−0,25"), "eksi sıfır virgül yirmi beş"), 1
        )
        self.assertEqual(
            resolve(
                lines("1 × 2 2", "2 × 2 4"), 0, 0, "iki çarpı iki eşittir dört", "", {}
            ),
            1,
        )
        self.assertEqual(
            resolve(lines("Giriş", "12"), -1, 99, "Başlayalım", "", {}), -1
        )

    def test_ambiguous_columns_do_not_default_to_left(self):
        left, right = "Dikkat mekanizması", "Konum bilgisinin etkisi"
        glyphs = [
            (x + i, 0, x + i + 1, 10)
            for x, t in [(0, left), (300, right)]
            for i in range(len(t.replace(" ", "")))
        ]
        data = [(left + " " + right, glyphs)]
        self.assertEqual(regions(data, [0], "Bu örnek"), [])
        self.assertEqual(regions(data, [0], "Konum bilgisini alıyoruz")[0][0], 300)

    def test_second_pass_sees_full_deck_and_is_cached(self):
        with (
            TemporaryDirectory() as d,
            patch("slide_lecture.model_capacity", return_value=262144),
            patch("local_summary.local_post") as ask,
        ):
            work = Path(d)
            write_json(work / "parts.json", [[1, "A"], [2, "B"]])
            for i, text in enumerate(["Birinci.", "İkinci."]):
                write_json(
                    work / f"final-{i:04}.json", dict(paragraphs=[dict(speech=text)])
                )
            ask.return_value = {"message": {"content": '{"0":-1}'}}
            first = review(work)
            self.assertEqual(first, review(work))
            self.assertEqual(ask.call_count, 2)
            self.assertIn(
                "İkinci.", ask.call_args_list[0].args[1]["messages"][1]["content"]
            )
            self.assertEqual(first[0][0]["review"][0][-1], -1)
