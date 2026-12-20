import re
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slide_notes import paired, edit, repair_number_groups, usable
from slide_focus import focus_track, phrases
from slide_vision import (
    image_candidates,
    matched_cells,
    number_cell,
    distribution,
    selected_group,
    spoken_column,
)
from illustrated_paragraphs import pronunciation


def cells(*rows):
    return [
        (
            s,
            [
                (x + 5 * n, y, x + 5 * n + 4, y + 12)
                for n in range(len(s.replace(" ", "")))
            ],
        )
        for s, x, y in rows
    ]


class NotesTests(unittest.TestCase):
    def test_wrong_page_or_title_rejected(self):
        good = ["Ders\nBir sayı listesi"]
        self.assertEqual(len(paired(good, ["SLAYT 01 / 01\nBir sayı listesi"])), 1)
        for bad in (
            [],
            [""],
            ["SLAYT 02 / 01\nBir sayı listesi"],
            ["SLAYT 01 / 01\nFarklı"],
        ):
            with self.assertRaises(ValueError):
                paired(good, bad)

    def test_untrusted_additions(self):
        for s in (
            "V’ye bas.",
            "Tabloyu göster.",
            "Sonuç 0,44 olur.",
            "Yüzde zero.",
            "x = y",
        ):
            self.assertFalse(usable(s, "0,45"))
        self.assertTrue(usable("Oran 0,45 olur.", "0,45"))

    def test_source_numbers(self):
        self.assertEqual(
            repair_number_groups("otuz üç beş soru", "335"), "üç yüz otuz beş soru"
        )
        self.assertEqual(
            repair_number_groups("üç yüz otuz beş", "305 335"), "üç yüz otuz beş"
        )
        self.assertEqual(repair_number_groups("otuz üç beş", "300"), "otuz üç beş")
        self.assertEqual(pronunciation("qᵢ ve kⱼ"), "ku i ve ke je")

    def test_editor_keeps_main_text_order_with_anchors(self):
        note = dict(body="Hız artıyor. Neden?", answer="Yükseklik azaldı.")
        ch = dict(
            paragraphs=[
                dict(
                    speech="Hız artıyor. Neden? Yükseklik azaldı.",
                    focus_lines=[0, 1, 2],
                )
            ]
        )
        with (
            patch(
                "slide_notes.local_post",
                return_value={"message": {"content": '{"keep":[2]}'}},
            ),
            patch("slide_notes.validate_additions", return_value=[2]),
        ):
            rows = edit(ch, note, "Hız\nSoru\nYükseklik", 131072)["paragraphs"]
        self.assertEqual(
            " ".join(r["speech"] for r in rows), "Hız artıyor. Yükseklik azaldı. Neden?"
        )
        self.assertEqual([v for r in rows for v in r["focus_lines"]], [0, 2, 1])
        self.assertTrue(
            all(len(phrases(r["speech"])) == len(r["focus_lines"]) for r in rows)
        )

    def test_number_cell_not_page_counter(self):
        data = cells(("29 30 31", 10, 60), ("31", 1100, 665))
        hit = number_cell(data, "31", "Örneğin otuz bir.")
        self.assertEqual(hit["lines"], [0])
        self.assertEqual(hit["boxes"][0][0], 30)
        self.assertIsNone(number_cell(data, "31", "Otuz iki."))

    def test_numeric_cells_sorted_by_geometry(self):
        data = cells(("2", 20, 10), ("1", 20, 50), ("−1", 80, 10), ("1", 80, 50))
        choices = image_candidates(data)
        ids = matched_cells(choices, "2 -1")
        self.assertEqual(ids, [0, 2])
        self.assertEqual(selected_group(choices, ids, data, "")["label"], "2 −1")
        self.assertIsNone(selected_group(choices, [-1], data, ""))
        self.assertIsNone(matched_cells(choices, "2 1"))

    def test_value_column_and_percentages(self):
        data = cells(("4 2", 1040, 20), ("2 1", 1040, 60), ("0 0", 1040, 100))
        self.assertEqual(
            spoken_column(image_candidates(data), data, "bir ve sıfır")["lines"], [1, 2]
        )
        probs = cells(("%10", 1040, 30), ("%90", 1040, 70))
        self.assertIsNone(distribution(image_candidates(probs), "Olasılık."))
        self.assertEqual(
            distribution(image_candidates(probs), "Toplamı bir.")["lines"], [0, 1]
        )
        self.assertIsNone(distribution(image_candidates(probs[:1]), "Toplamı bir."))

    def test_single_choice_uses_first_aligned_word(self):
        speech = "Saniyede dokuz virgül sekiz metre."
        data = cells(("A 9,8", 20, 50), ("B 14,0", 20, 100), ("C 19,8", 20, 150))
        words = [
            dict(offset=m.start(), start=i + 0.2, end=i + 0.8)
            for i, m in enumerate(re.finditer(r"\S+", speech))
        ]
        with patch("slide_focus.layout", return_value=data):
            result = focus_track(None, 0, "", speech, [0], words, 5)
        self.assertAlmostEqual(result[0][0], 0.04)
        self.assertEqual(result[0][2], "A 9,8")

    def test_merged_percentages_use_entire_count(self):
        from slide_review import result_cell

        lines = cells(
            ("268 %80,0 304 %90,7", 500, 300), ("300 %89,6 269 %80,3", 500, 345)
        )
        self.assertEqual(
            result_cell(lines, "Türkçede üç yüz dört doğru.")["label"], "304 %90,7"
        )
        self.assertEqual(
            result_cell(lines, "Üç yüz bölü üç yüz otuz beş.")["label"], "300 %89,6"
        )
        self.assertIsNone(result_cell(lines, "Üç yüz otuz beş."))
        self.assertIsNone(result_cell(lines, "İki yüz altmış sekiz ve üç yüz dört."))

    def test_parsed_note_insertions_do_not_override_main(self):
        note = dict(body="Sola bakalım. Ne değişti?", answer="İşaret değişti.")
        ch = dict(paragraphs=[dict(speech=note["body"], focus_lines=[0, 1])])
        with patch(
            "slide_notes.explain_from_answer",
            return_value=(0, [("İşaret değişti.", 1)]),
        ):
            result = edit(ch, note, "Sol\nİşaret", 131072)
        self.assertEqual(
            result["paragraphs"][0]["speech"],
            "Sola bakalım. İşaret değişti. Ne değişti?",
        )

    def test_vector_brackets_use_previous_cells(self):
        from slide_review import array_region

        data = [
            ("[", [(10, 10, 15, 85)]),
            *cells(("3", 20, 19), ("2", 20, 54)),
            ("]", [(30, 10, 35, 85)]),
        ]
        vector = array_region(data, "Vektör tek bir sayı listesi", {"lines": [1, 2]})
        self.assertEqual(vector["boxes"], [(10, 10, 35, 85)])
        self.assertIsNone(array_region(data, "Matris", None))

    def test_signed_margin_disambiguated_by_label(self):
        from slide_review import comparison_cell

        data = cells(("Alfa İngilizce +36", 10, 40), ("Beta Türkçe +36", 10, 80))
        cell = comparison_cell(data, "Türkçede otuz altı fazla doğru var.", None, 0)
        self.assertEqual(cell["label"], "Türkçe +36")
        self.assertIsNone(comparison_cell(data, "Otuz altı fazla doğru.", None, 0))

    def test_short_take_cache(self):
        from illustrated_paragraphs import take_settings

        self.assertEqual(take_settings("Teşekkür ederim.", "tr", "v0")[1], 14)
        self.assertEqual(take_settings("Hello.", "en", "v0"), (812, 10))
