import base64
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from slide_focus import column_operations, focus_track
from slide_vision import ground, inspect_image, verified_line
from slide_teaching import deepen, usable


class VisionTests(unittest.TestCase):
    def test_image_bytes_sent_and_changed_pixels_invalidate_cache(self):
        page = Image.new("RGB", (12, 12), "white")
        with (
            TemporaryDirectory() as tmp,
            patch("slide_lecture.page_image", return_value=page),
            patch("local_summary.writer_identity"),
            patch("slide_lecture.model_capacity", return_value=131072),
            patch("local_summary.local_post") as post,
        ):
            post.return_value = {"message": {"content": '{"p0":"örnek"}'}}
            for color in ("white", "white", "black"):
                page.putpixel(
                    (0, 0), (255, 255, 255) if color == "white" else (0, 0, 0)
                )
                inspect_image(Path(tmp), None, 0, [], {"p0": "metin"})
            self.assertEqual(post.call_count, 2)
            data = post.call_args.args[1]["messages"][1]["images"][0]
            self.assertTrue(base64.b64decode(data).startswith(b"\x89PNG"))

    def test_visual_recovery_only_for_unresolved_spans(self):
        lines = [("Girdi", [(0, 0, 50, 20)]), ("Sonuç değeri", [(0, 60, 50, 80)])]
        speech = "Girdi. Çıktıyı inceleyelim."
        row = dict(
            speech=speech,
            focus_lines=[0, 0],
            review=[[0, 0, "Girdi.", 0], [1, 7, "Çıktıyı inceleyelim.", -1]],
        )
        with (
            patch("slide_vision.layout", return_value=lines),
            patch(
                "slide_vision.inspect_image",
                side_effect=[{"p0_1": "Sonuç değeri"}, {"p0_1": 1}],
            ),
            patch("slide_focus.layout", return_value=lines),
        ):
            report = ground(None, None, 0, [row])
            self.assertEqual(list(report), ["p0_1"])
            words = [
                dict(offset=0, start=0.1, end=0.4),
                dict(offset=7, start=1.6, end=2),
            ]
            track = focus_track(None, 0, "", speech, [0, 0], words, 4, row["review"])
            self.assertEqual(
                [(t, v) for t, _, v in track], [(0.025, "Girdi"), (0.4, "Sonuç değeri")]
            )

    def test_reject_wrong_quote_number_and_footer(self):
        lines = [
            ("%10", [(0, 0, 50, 20)]),
            ("%80", [(0, 60, 50, 80)]),
            ("13", [(20, 670, 40, 690)]),
        ]
        self.assertIsNone(verified_line(lines, "%80", 0, 0, 0, "yüzde seksen"))
        self.assertIsNone(verified_line(lines, "%10", 0, 0, 0, "yüzde seksen"))
        self.assertIsNone(verified_line(lines, "13", 2, 2, 2, "on üç"))
        self.assertIsNone(verified_line(lines, "", -1, 1, 0, "giriş"))

    def test_numeric_roles_follow_column_not_identical_value_elsewhere(self):
        lines = []
        for j, t in enumerate(["Girdi 2 4", "Filtre 0,1 0,2", "Katkı 0,2 0,8"]):
            chars = [
                (i, 30 * j, i + 1, 30 * j + 10) for i in range(len(t.replace(" ", "")))
            ]
            lines.append((t, chars))
        speech = "dört çarpı sıfır virgül iki eşittir sıfır virgül sekiz."
        words = [
            dict(
                offset=speech.index(w) if i < 6 else speech.rindex(w),
                start=i,
                end=i + 0.7,
            )
            for i, w in enumerate(speech.split())
        ]
        track = column_operations(lines, speech, words, 10)[0]
        self.assertEqual(
            [(t, l) for t, b, l in track], [(0, "4"), (0.2, "0,2"), (0.6, "0,8")]
        )
        self.assertEqual(track[1][1][0][1], 30)

    def test_pair_only_when_the_visible_results_match(self):
        from slide_vision import visual_group

        data = [("a [1, 2]", [(0, 0, 50, 10)]), ("b [1, 2]", [(0, 30, 50, 40)])]
        self.assertEqual(
            visual_group(data, "[1, 2]", 0, "Sonuçlar aynı.")["lines"], [0, 1]
        )
        self.assertIsNone(visual_group(data, "[1, 2]", 0, "İlk satır."))
        self.assertIsNone(visual_group(data, "[2, 1]", 0, "Sonuçlar aynı."))
        vector = [("1", [(20, 10, 30, 20)]), ("0", [(20, 40, 30, 50)])]
        self.assertEqual(
            visual_group(vector, "1 0", 0, "Sabit terim bir.")["lines"], [0]
        )

    def test_teaching_preserves_original_and_checks_evidence_indices(self):
        plan = [dict(speech="Ölçek büyüyor."), dict(speech="Bölme yapıyoruz.")]
        self.assertFalse(usable("Şimdi ne olur?", plan))
        self.assertFalse(
            usable("Ölçek sekiz kat değişti. Bu sonuç her zaman aynı kalır.", plan)
        )
        extra = dict(
            line=0,
            after=0,
            speech="Bölen de aynı oranda büyüyor. Bu yüzden payla paydadaki ortak çarpanı sadeleştirebiliriz.",
        )
        with patch(
            "slide_teaching.inspect_image",
            side_effect=[{"a": extra}, {"revision": extra}],
        ):
            revised = deepen(None, None, 0, "Ölçek", plan)
        self.assertEqual([r for r in revised if not r.get("insight")], plan)
        self.assertEqual(revised[1]["focus_lines"], [0, 0])
