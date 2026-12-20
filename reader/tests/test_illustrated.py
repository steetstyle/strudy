"""Offline tests for the Turkish illustrated lesson path."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import illustrated as film


class IllustratedTests(unittest.TestCase):
    def setUp(self):
        self.scene = dict(label='Örnek', style='sequence', left='İlk adım', right='Sonuç',
                          first='İlk adım nedir?', second='Sonuca nasıl ulaşırız?')

    def test_only_complete_sentences_keep_page(self):
        sentence = 'Dinleyici iki ayrı yöntemin hangi adımları kullandığını karşılaştırıyor.'
        self.assertEqual(film.sentences({'8': sentence+' Sonraki cümle yarım'}), {'8-0': sentence})

    def test_unpronounceable_or_oversize_cues(self):
        self.assertTrue(film.validate(self.scene, True))
        for edit in (dict(style='unknown'), dict(left='Z'*43), dict(second='%19,8'),
                     dict(first='Soruyla başlamadı.'), dict(right='')):
            self.assertFalse(film.validate({**self.scene, **edit}, True))

    def test_absence_of_significance_is_not_equality(self):
        evidence = 'Gruplar arasında anlamlı bir fark saptanmamıştır.'
        wrong = dict(self.scene, first='İki grup aynı.', second='Anlamlı fark yok.')
        self.assertFalse(film.preserves_uncertainty(evidence, wrong))
        self.assertTrue(film.preserves_uncertainty(evidence, dict(self.scene, second='Anlamlı fark yok.')))

    def test_review_retains_original_source_even_after_rewrite(self):
        draft = [dict(self.scene, evidence='Source', page='12')]
        with patch.object(film, 'ask', side_effect=[{'scene0': dict(self.scene, left='')},
                                                  {'scene0': self.scene}]) as model:
            result = film.edit('Soru?', draft, {})
            self.assertEqual(result, [dict(draft[0], first='Soru?')])
        self.assertEqual(model.call_count, 2)

    def test_styles_progress_and_caption_rollover(self):
        self.assertEqual(film.stamp(59.9999), '00:01:00.000')
        for style in film.STYLES:
            scene = dict(self.scene, style=style, page=1)
            a = film.frame(scene, 0, 0, .2)
            b = film.frame(scene, 0, 1, .9)
            self.assertEqual(a.size, (1280,720))
            self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_word_roles_and_links(self):
        from illustrated_words import MODES, direct
        from illustrated_check import normalized
        self.assertEqual(normalized('İŞIK, çağrı!'), 'işıkçağrı')
        data = dict(title='Bağ?', subject='Ece', time='dün', place='okulda', object='kitap', verb='okudu')
        for mode in MODES:
            data[mode] = dict(source='3-2', goal='Konu')
        edited = {mode: dict(label='Örnek', first='Ece okudu.', second='Kim okudu?') for mode in MODES}
        with patch.object(film, 'ask', side_effect=[data, {'ok': True}, edited]):
            script = direct({'3-2': 'Source sentence.'}, film.ask, film.obj)
        scenes = script['scenes']
        self.assertEqual(scenes[0]['first'], 'Ece dün okulda kitap okudu.')
        self.assertEqual([s['style'] for s in scenes], list(MODES))
        for i, scene in enumerate(scenes):
            a = film.frame(scene, i, 0, .05)
            b = film.frame(scene, i, 1, .9)
            self.assertNotEqual(a.tobytes(), b.tobytes())
