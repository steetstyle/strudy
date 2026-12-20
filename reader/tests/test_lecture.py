"""Synthetic sound and prompt tests with no model or network dependency."""

import sys
import unittest
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import read_json, write_json
from illustrated_paragraphs import blocks, clip
from lecture_pacing import align_reveals, pace, pauses, pitch
from teaching_plan import prepare, scaffold


class LectureTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(
            concept="Renk",
            prerequisite="Boya",
            example="Mavi",
            mechanism="Karıştır",
            observation="Ton",
            speech="İki boya seç. Birer damla koy. Renkler karışır.",
        )
        self.chapter = dict(
            title="Ders",
            page=1,
            paragraphs=[dict(speech="İki farklı renk.", label="Deney")],
        )
        self.rate = 48000

    def tone(self, hz=220):
        return (
            np.sin(2 * np.pi * hz * np.arange(self.rate) / self.rate).astype("float32")
            * 0.1
        )

    def test_separate_voice_caches(self):
        self.assertEqual(clip(Path("."), "ses"), clip(Path("."), "ses", "v0"))
        self.assertNotEqual(clip(Path("."), "ses"), clip(Path("."), "ses", "v2"))

    def test_plan_precedes_original_without_loss(self):
        intro, main = list(blocks(scaffold(self.chapter, self.plan)))
        self.assertEqual(
            [x["show"] for x in intro["screens"]], ["Mavi", "Karıştır", "Ton"]
        )
        self.assertEqual(
            " ".join(x["spoken"] for x in intro["screens"]), intro["speech"]
        )
        self.assertEqual(main["speech"], self.chapter["paragraphs"][0]["speech"])
        self.assertNotIn("screens", self.chapter["paragraphs"][0])
        self.assertEqual(
            len(scaffold(self.chapter, dict(self.plan, speech=""))["paragraphs"]), 1
        )

    def test_cached_plan_and_revision(self):
        with (
            TemporaryDirectory() as folder,
            patch("teaching_plan.writer_identity", return_value="local"),
            patch("teaching_plan.ask", return_value=self.plan) as ask,
        ):
            path = Path(folder)
            for name, data in [
                ("parts", [1]),
                ("outline", {"language": "tr"}),
                ("final-0000", self.chapter),
            ]:
                write_json(path / (name + ".json"), data)
            for _ in range(2):
                prepare(path, path / "out")
                self.assertEqual(
                    len(read_json(path / "out/final-0000.json")["paragraphs"]), 2
                )
            self.assertEqual(ask.call_count, 2)

    def test_pitch_and_silence(self):
        self.assertAlmostEqual(pitch(self.tone(), self.rate), 220, delta=1)
        self.assertEqual(pitch(np.zeros(self.rate), self.rate), 0)
        self.assertEqual(pauses(self.tone(), self.rate), [])

    @unittest.skipUnless(shutil.which("ffmpeg"), "requires ffmpeg")
    def test_pace_and_stable_pitch(self):
        x = self.tone(265)
        y = pace(x, self.rate, "Bu cümledeki sözcükleri yavaşça dinleyelim.")
        self.assertGreater(len(y), len(x) * 1.04)
        self.assertLess(abs(210 - pitch(y, self.rate)), abs(210 - pitch(x, self.rate)))
        for seconds in (0.26, 1.15):
            raw = np.r_[x, np.zeros(round(seconds * self.rate)), x]
            processed = pace(raw, self.rate, "Kim geldi? Ali geldi.")
            a, b = max(pauses(processed, self.rate), key=lambda p: p[1] - p[0])
            self.assertTrue(0.46 < (b - a) / self.rate < 0.65)

    def test_visual_cues_follow_breaths(self):
        x = self.tone()
        raw = np.r_[x, np.zeros(self.rate // 2), x, x]
        marks = align_reveals([0, 0.35, 0.70, 1], raw, self.rate)
        self.assertAlmostEqual(marks[1], 1.5 / 3.5, places=2)
        self.assertEqual(marks[2:], [0.70, 1])

    def test_section_delta_and_pitch_tracking(self):
        from lecture_audit import summarize

        items = [
            dict(section=i, raw=dict(hz=f, speed=5, db=-20))
            for i, f in [(0, 110), (0, 220), (1, 220)]
        ]
        report = summarize(items, "raw")
        self.assertEqual(report["chapterSemitones"]["median"], 0)
        self.assertEqual(report["paragraphSemitones"]["max"], 12)

    def test_softening_targets_quiet_ring(self):
        from lecture_pacing import soften_tones

        x = np.r_[self.tone(), self.tone(780) * 0.02]
        y = soften_tones(x, self.rate)
        self.assertLess(np.std(y[-24000:]), np.std(x[-24000:]) * 0.1)
        np.testing.assert_allclose(x[:24000], y[:24000])

    def test_turkish_does_not_trigger_english_filter(self):
        from narration_focus import mixed

        self.assertFalse(
            mixed("Her modelin kendi ağırlıkları var. Transformer nasıl çalışır?")
        )
        self.assertTrue(mixed("Cümlede 'its' karşımıza çıkar."))
        self.assertTrue(mixed("The cat chased the mouse."))

    def test_reference_rejects_excerpt_of_narrator_explanation(self):
        from motion_plan import checked_plan

        with self.assertRaises(ValueError):
            checked_plan(
                dict(
                    operation="reference",
                    source="dikkat",
                    target="çıktı",
                    items="çıktı|için|dikkat",
                )
            )

    def test_slides_keep_full_context_and_retry_questions(self):
        from slide_lecture import plan_slide

        history = [["İlk cümle. " + "Sözcük " * 100], ["Son cümle."]]
        deck = dict(pages=[[1, "Önce"], [2, "Hız"], [3, "Enerji"]])
        with patch(
            "slide_lecture.slide_request",
            side_effect=[
                {"p0": dict(anchor="Hız ölçümü", speech="Peki, ne oldu?")},
                {"p0": dict(anchor="Hız ölçümü", speech="Hız ölçümü tamamlandı.")},
            ],
        ) as request:
            rows = plan_slide(
                "Örnek\nHız\nHız ölçümü", history, deck, 131072, page_number=2
            )
        self.assertEqual(request.call_count, 2)
        payload = request.call_args.args[0]
        self.assertEqual(payload["deck"], deck)
        self.assertEqual(payload["narration"], history)
        self.assertEqual(rows[0]["speech"], "Hız ölçümü tamamlandı.")

    def test_slide_numbers_and_capacity(self):
        from slide_lecture import slide_spoken, context_size, source_reading

        wrong = "iki virgül sıfır kırk sekiz"
        self.assertEqual(
            source_reading(wrong, "Vektör 2.048 sayı."), "iki bin kırk sekiz"
        )
        self.assertEqual(source_reading(wrong, "Ölçüm 2,048."), wrong)
        self.assertEqual(source_reading("2,048", "2.048 ve 2,048"), wrong)

        self.assertEqual(
            slide_spoken("saniye kare başına 9,8 m/s²"),
            "saniye kare başına dokuz virgül sekiz metre",
        )
        self.assertEqual(slide_spoken("2.048 sayı"), "iki bin kırk sekiz sayı")
        self.assertEqual(
            slide_spoken("1.048.576"), "bir milyon kırk sekiz bin beş yüz yetmiş altı"
        )
        self.assertEqual(slide_spoken("−0,245"), "eksi sıfır virgül iki yüz kırk beş")
        self.assertEqual(slide_spoken("2,048"), "iki virgül sıfır kırk sekiz")
        self.assertGreater(context_size("ç" * 70000, 4096, 262144), 131072)
        with self.assertRaises(ValueError):
            context_size("ç" * 70000, 4096, 32768)

    def test_numeric_rows_keep_all_values(self):
        from slide_lecture import row_values_match, table_lines

        row = "Örnek 42 (%49,4) 36 (%42,4) +7,1 0,263 0 / 0"
        table = "Ders\nSayılar\nBaşlık\n" + "\n".join([row] * 3) + "\nNot"
        self.assertEqual(table_lines(table), [row] * 3)
        self.assertTrue(row_values_match(row, row))
        self.assertFalse(row_values_match(row, row.replace("36 ", "")))
        self.assertFalse(row_values_match(row, row.replace("+7,1", "−7,1")))
        self.assertFalse(row_values_match(row, "Yüz kırk sekiz soruda " + row))
        self.assertFalse(row_values_match(row, row.replace("0 / 0", "0")))

    def test_table_fallback_preserves_order(self):
        from slide_lecture import table_row_template

        data = dict(passages={"p1": "Deneme 4 2"})
        words = dict(
            before0="Başlangıçta", before1="kayıt vardı. Geriye", end="kayıt kaldı."
        )
        with patch("slide_lecture.slide_request", return_value=words):
            row = table_row_template(data, "p1", 131072)
        self.assertEqual(
            row["speech"], "Başlangıçta dört kayıt vardı. Geriye iki kayıt kaldı."
        )
        self.assertEqual(row["anchor"], "Deneme 4 2")

    def test_turkish_names_change_audio_only(self):
        from illustrated_paragraphs import pronunciation

        text = "Qwen'in ve Decider'ın puanları."
        self.assertEqual(pronunciation(text), "Kuen'in ve Disaydır'ın puanları.")
        self.assertEqual(pronunciation(text, "en"), text)
        self.assertEqual(pronunciation("Qwenli"), "Qwenli")
        self.assertNotEqual(clip(Path("."), text), clip(Path("."), text, language="en"))

    def test_repeated_boundary_and_missing_anchor(self):
        from slide_lecture import connect_blocks
        from slide_focus import map_pages

        text = "Sıcaklık ölçümü burada sona eriyor."
        chapter = dict(
            page=1,
            paragraphs=[
                dict(label="Hava", speech=text),
                dict(label="Kayıp", speech=text + " Ölçüm tamamlandı."),
            ],
        )
        chapter["paragraphs"] = connect_blocks(chapter)
        self.assertEqual(chapter["paragraphs"][1]["speech"], "Ölçüm tamamlandı.")
        with patch(
            "slide_lecture.slide_request", return_value={"s1_0_0": 0, "s1_1_0": 1}
        ):
            map_pages([chapter], dict(pages=[(1, "Hava\nDerece")]), [], 131072)
        self.assertEqual(chapter["paragraphs"][1]["focus_lines"], [1])

    def test_highlight_complete_lines_without_first_word_fallback(self):
        from slide_focus import complete_line, exact_lines, regions, focus_track

        lines = [
            ("Başlangıç hızını", [(10, 20, 140, 37)]),
            ("hesaplayalım.", [(10, 42, 130, 59)]),
            ("Model açık 40 64", [(20, 80, 260, 102)]),
            ("Model kapalı 58 50", [(20, 112, 279, 134)]),
        ]
        self.assertEqual(complete_line(lines, 1), [0, 1])
        self.assertEqual(exact_lines(lines, "Model"), [])
        self.assertEqual(exact_lines(lines, "Model yanlış"), [])
        self.assertEqual(exact_lines(lines, "Model kapalı 58 50"), [3])
        self.assertEqual(regions(lines, [3]), [(20, 112, 279, 134)])
        with patch("slide_focus.layout", return_value=lines):
            track = focus_track(
                None,
                0,
                "Model",
                "Hız değişti. Sonuç burada.",
                [1, 3],
                [dict(offset=0, start=0.1, end=0.3), dict(offset=13, start=1.7, end=2)],
                2,
            )
        self.assertEqual(len(track[0][1]), 2)
        self.assertEqual(track[1][1], [(20, 112, 279, 134)])
        self.assertGreater(track[1][0], 0)

    def test_split_slide_retains_numbers_and_one_line(self):
        from slide_lecture import split_slide, topic

        self.assertEqual(split_slide("Bir soru"), ["Bir soru"])
        self.assertEqual(topic("Başlık"), "Başlık")
        self.assertEqual(
            split_slide("Ders\nSoru\nYükseklik 20\nSonuç 03", 3), ["Yükseklik 20 Sonuç"]
        )

    def test_slide_anchor_is_on_actual_page(self):
        from slide_lecture import locate, Slide
        import pypdfium2 as pdf

        with TemporaryDirectory() as folder:
            file = Path(folder) / "test.pdf"
            with pdf.PdfDocument.new() as doc:
                doc.new_page(160, 90)
                doc.save(file)
            self.assertIsNone(locate(file, 0, "bir ifade"))
            self.assertEqual(
                Slide(file, 0, "bir ifade", 0, 1).frame(0.5).size, (1280, 720)
            )

    def test_hd_slide_tracks_scaled_coordinates_without_mutating_page(self):
        from PIL import Image
        from slide_lecture import Slide

        page = Image.new("RGB", (1920, 1080), "white")
        track = [(0.25, [(600, 300, 720, 340)], "Başlık")]
        with patch("slide_lecture.page_image", return_value=page), patch(
            "slide_focus.layout", return_value=[]
        ), patch("slide_focus.focus_track", return_value=track):
            slide = Slide(None, 0, "Başlık", 0, 1, duration=4, width=1920)
        self.assertEqual(slide.frame(0.2).getpixel((990, 480)), (255, 255, 255))
        focused = slide.frame(0.4)
        self.assertLess(focused.getpixel((990, 480))[2], 255)
        self.assertEqual(focused.getpixel((660, 320)), (255, 255, 255))
        self.assertEqual(page.getpixel((990, 480)), (255, 255, 255))

    def test_default_narration_preserves_every_pcm_sample(self):
        import soundfile as sf
        from narrative_video import timing, FPS

        raw = np.r_[
            np.zeros(9600),
            self.tone() * 30000,
            np.zeros(24000),
            self.tone(262) * 20000,
            np.zeros(12500),
        ].astype("int16")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "raw.wav"
            sf.write(path, raw, self.rate)
            audio, duration, count = timing(
                path, dict(speech="Bir soru. İkinci cümle."), False
            )
            values = np.frombuffer(audio, dtype="<i2")
            np.testing.assert_array_equal(raw, values[: len(raw)])
            self.assertFalse(np.any(values[len(raw) :]))
            self.assertEqual(len(raw) / self.rate, duration)
            self.assertEqual(len(values), count * self.rate // FPS)
