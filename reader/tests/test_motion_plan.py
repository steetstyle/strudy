"""No model or network needed for the classroom renderer checks."""

import sys
import unittest
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from motion_plan import checked_plan, validate
from presentation import unique
from presentation_svg import board, cues, geometry, strokes


class StoryboardTests(unittest.TestCase):
    def setUp(self):
        self.words = 'the Law|its|application'
        self.step = dict(
            labels=self.words,
            source='its',
            target='the Law',
            relation='reference',
            svg='',
            focus='A & B',
            caption='Bağ < örnek',
            anchor='its',
        )
        self.step['svg'] = geometry(self.step)

    def test_visual_links_use_explicit_token_direction(self):
        segments = strokes(self.step['svg'])
        self.assertAlmostEqual(segments[0][1][0], 160)
        self.assertLess(segments[-1][2][0], 85)
        svg = board([self.step] * 3)
        self.assertIn('A & B', ''.join(ET.fromstring(svg).itertext()))
        self.assertNotIn('< örnek', svg)
        with self.assertRaises(ValueError):
            board([dict(self.step, svg='M1 2"><script>')])

    def test_cues_are_ordered_even_when_anchor_is_missing(self):
        markers = cues(
            'the Law and its application', [self.step, dict(self.step, anchor='missing'), self.step]
        )
        self.assertTrue(all(a < b for a, b in zip(markers, markers[1:])))
        self.assertEqual((markers[0], markers[-1]), (0, 1))

    def test_reject_ambiguous_antecedents_and_non_tokens(self):
        with self.assertRaises(ValueError):
            validate(dict(operation='reference', items='its|the Law|its', source='its', target='the Law'))
        with self.assertRaises(ValueError):
            validate(dict(operation='reference', items='its|Law|its application', source='its', target='Law'))
        with self.assertRaises(ValueError):
            checked_plan(dict(operation='mask', items='step 1: mask|a|b|c'))
        with self.assertRaises(ValueError):
            validate(dict(operation='compare', items='x|y'))

    def test_spoken_numbers_and_signs_survive_review(self):
        from presentation import amounts
        from illustrated_check import normalized

        self.assertNotEqual(amounts('iki bin dört'), amounts('iki bin on dört'))
        self.assertNotEqual(amounts('on üzeri eksi dokuz'), amounts('on üzeri dokuz'))
        self.assertEqual(normalized('25.000'), normalized('yirmi beş bin'))
        self.assertNotEqual(normalized('0.125'), normalized('125'))

    def test_auto_uses_installed_local_planner_only_for_turkish(self):
        from illustrated import MODEL, motion_model, visual_mode

        with patch('importlib.util.find_spec', return_value=True):
            self.assertEqual(visual_mode('auto', 'tr'), 'manim')
            self.assertEqual(visual_mode('auto', 'en'), 'svg')
            self.assertEqual(visual_mode('basic', 'tr'), 'basic')
        with patch('illustrated.writer_identity', return_value='local'):
            self.assertEqual(motion_model(None), 'qwen3-coder-next')
        with patch('illustrated.writer_identity', side_effect=OSError):
            self.assertEqual(motion_model(None), MODEL)
            self.assertEqual(motion_model('other'), 'other')

    def test_blank_and_out_of_range_sources_have_no_evidence(self):
        import pypdfium2
        from motion_plan import source_excerpt

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'example.pdf'
            doc = pypdfium2.PdfDocument.new()
            doc.new_page(72, 72)
            doc.save(path)
            doc.close()
            self.assertEqual(source_excerpt(path, 1), '')
            self.assertEqual(source_excerpt(path, 2), '')

    def test_anchor_order_and_omitted_multiplier(self):
        from motion_plan import align_cues

        cues = [dict(anchor='İkinci', caption='İkinci.'), dict(anchor='İlk', caption='İlk aralık on bin pi.')]
        ordered = align_cues('İlk aralık on bin çarpı iki pi. İkinci.', cues)
        self.assertEqual(ordered[0]['caption'], 'İlk aralık on bin çarpı iki pi.')

    def test_repeated_rows_keep_different_measurements(self):
        a = dict(speech='Model, aynı veriyle eğitildiği deneyde toplam on beş puan elde etti.')
        b = dict(speech=a['speech'].replace('beş', 'üç'))
        with TemporaryDirectory() as tmp, patch('presentation.ask', side_effect=AssertionError):
            self.assertEqual(unique([a, a, b], Path(tmp)), [a, b])

    @unittest.skipUnless(importlib.util.find_spec('manim'), 'optional Manim CE')
    def test_all_renderers_change_pixels_inside_the_diagram(self):
        from manim_board import Motion
        from PIL import ImageChops

        for op, items in dict(
            reference=self.words,
            parallel='A|B|C|D',
            mask='A|B|C|D',
            wave='A|B',
            chain='A|B',
            split='A|B|C',
            join='A|B|C',
            compare='A = 1|B = 2',
            facts='A = 1|B = 2',
        ).items():
            with self.subTest(op=op):
                m = checked_plan(dict(operation=op, items=items, source='its', target='the Law'))
                scene = Motion(
                    dict(
                        motion=m, label='Örnek', speech='the Law and its application', steps=[self.step] * 3
                    ),
                    0,
                    0,
                    1,
                )
                self.assertEqual(ET.fromstring(scene.svg('Türkçe & örnek')).get('width'), '1280')
                images = [scene.frame(t).crop((80, 148, 1200, 468)) for t in (0, 0.43, 1)]
                self.assertIsNotNone(ImageChops.difference(images[0], images[-1]).getbbox())
