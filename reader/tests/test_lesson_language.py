"""Offline regression tests for source-first narration."""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lesson_language as lang
from illustrated import stamp
from illustrated_full import chunks
from illustrated_paragraphs import blocks
from narrative_numbers import spoken


class NarrationTests(unittest.TestCase):
    def test_translation_bypass(self):
        chapters = [dict(title='Başlangıç')]
        translator = Mock(side_effect=AssertionError)
        for target in (None, '', 'tr', 'TR_tr', 'tr-TR'):
            self.assertIs(lang.finish(chapters, 'tr', target, translator), chapters)
        translator.assert_not_called()

    def test_translation_after_all_chapters(self):
        with (
            TemporaryDirectory() as temp,
            patch.object(lang, 'CACHE', Path(temp)),
            patch('illustrated_full.pages', return_value=[(1, 'First.'), (45, 'Last.')]),
            patch.object(lang, 'writer_identity', return_value='model'),
            patch('narrative_order.classify', return_value=['explanation', 'results']),
            patch.object(lang, 'ask') as ask,
            patch.object(lang, 'translate') as translate,
        ):
            pdf = Path(temp) / 'example.pdf'
            pdf.write_bytes(b'example')
            ask.side_effect = [
                dict(title='Example', block0=dict(speech='2 steps.')),
                dict(accepted=True, feedback=''),
            ] * 2

            def convert(chapter, target, previous):
                self.assertEqual(ask.call_count, 4)
                self.assertTrue(list(Path(temp).rglob('source.json')))
                self.assertEqual(target, 'tr')
                return dict(chapter, paragraphs=[dict(speech='2 adım.')])

            translate.side_effect = convert
            edition, key = lang.manuscript(pdf, 'en', 'tr-TR')
            self.assertEqual(translate.call_count, 2)
            self.assertEqual(
                lang.read_json(edition / 'final-0001.json')['paragraphs'][0]['speech'], 'iki adım.'
            )
            self.assertEqual(lang.read_json(edition / 'final-0001.json')['page'], 45)
            orig, original_key = lang.manuscript(pdf, 'en')
            self.assertNotEqual(key, original_key)
            self.assertEqual(lang.read_json(orig / 'final-0000.json')['paragraphs'][0]['speech'], '2 steps.')
            self.assertEqual(translate.call_count, 2)
            self.assertEqual(ask.call_count, 4)

    def test_translation_cannot_drop_repeated_measurement(self):
        p = dict(label='t', left='x', right='y', speech='4 by 4')
        with patch.object(lang, 'ask', return_value=dict(title='t', p0=dict(p, speech='4'))) as ask:
            with self.assertRaises(ValueError):
                lang.translate(dict(title='t', paragraphs=[p]), 'tr')
            self.assertEqual(ask.call_count, 3)

    def test_source_default(self):
        import lesson_english

        record = dict(groups=[dict(items=[dict(text='A passage')])])
        with (
            patch.object(lesson_english, 'record_for', return_value=record),
            patch.object(lesson_english, 'english', side_effect=AssertionError),
            patch.object(lang, 'detect', return_value='en'),
        ):
            self.assertIs(lesson_english.source('doc'), record)
            self.assertIs(lesson_english.source('doc', translate_to_english=True), record)

    def test_order_and_timing(self):
        text = ' '.join(f'Bir örnek {n}.' for n in range(1300))
        self.assertEqual(' '.join(chunks(text)), text)
        self.assertEqual(' '.join(p['speech'] for p in blocks(dict(paragraphs=[dict(speech=text)]))), text)
        self.assertEqual(stamp(4187.833), '01:09:47.833')

    def test_pronunciation(self):
        self.assertEqual(spoken('0,907'), 'sıfır virgül dokuz yüz yedi')
        self.assertEqual(spoken('100,000'), 'yüz bin')
        self.assertEqual(spoken('0.05'), 'sıfır virgül sıfır beş')
        with patch.object(lang, 'ask', return_value=dict(speech='Adım sayısı 4.')):
            self.assertEqual(lang.turkish_speech('step_num = 4.'), 'Adım sayısı dört.')

    def test_promises_and_real_sequence(self):
        from narrative_order import announced

        for text in (
            'Bir sonraki bölümde bunu göreceğiz.',
            'Birazdan bakacağız.',
            'We will see later.',
            'In the next chapter',
        ):
            self.assertTrue(announced(text))
        self.assertFalse(announced('Bir sonraki kelimenin olasılığını hesaplar.'))

    def test_results_move_without_dropping_evidence(self):
        from narrative_order import source_order

        source = [(1, 'Question. Scores.'), (2, 'Mechanism.'), (3, 'Conditions.'), (4, 'Closing.')]
        with patch(
            'narrative_order.classify',
            return_value=['explanation', 'results', 'explanation', 'setup', 'closing'],
        ):
            result = source_order(source, None, 'model')
        self.assertEqual(
            [(page, text) for page, text, _ in result],
            [(1, 'Question.'), (2, 'Mechanism.'), (3, 'Conditions.'), (1, 'Scores.'), (4, 'Closing.')],
        )

    def test_svg_does_not_run_active_content(self):
        from narrative_svg import parse

        for markup in (
            '<script/>',
            '<image href="file:///a"/>',
            '<rect onload="run()"/>',
            '<foreignObject/>',
            '<path fill="url(#x)"/>',
            '<use/>',
            '<animate/>',
        ):
            with self.subTest(markup=markup), self.assertRaises(ValueError):
                parse('<svg><g>' + markup + '</g><g/></svg>')

    def test_layered_illustration_retries_after_bad_link(self):
        from narrative_svg import generate, layers

        p = dict(label='A', left='B', right='C', speech='B explains C.')
        result = dict(
            base='<circle cx="50" cy="50" r="12"/>',
            action='<path d="M50 50H250" stroke="red"/>',
            outcome='<rect x="250" y="50" width="40" height="40"/>',
        )
        with TemporaryDirectory() as temp, patch('narrative_svg.ask') as ask:
            ask.side_effect = [
                result,
                dict(accepted=False, feedback='Arrow'),
                result,
                dict(accepted=True, feedback=''),
            ]
            svg = generate(p, Path(temp), 'model')
            self.assertEqual(len(list(layers(svg))), 3)
            self.assertEqual(generate(p, Path(temp), 'model'), svg)
            self.assertEqual(ask.call_count, 4)

    def test_untranslated_labels_are_reviewed(self):
        p = dict(label='A sentence', left='A word', right='A meaning', speech='What is it?')
        translated = dict(label='Cümle', left='Sözcük', right='Anlam', speech='Bu nedir?')
        with patch.object(lang, 'ask') as ask:
            ask.side_effect = [
                dict(title='Sentence', p0=dict(p, speech='Bu nedir?')),
                dict(accepted=False, feedback='Translate the labels.'),
                dict(title='Cümle', p0=translated),
                dict(accepted=True, feedback=''),
            ]
            out = lang.translate(dict(title='Sentence', paragraphs=[p]), 'tr')
            self.assertEqual(out['paragraphs'], [translated])
            self.assertEqual(out['title'], 'Cümle')
