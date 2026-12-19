"""Local storyboarding contract. No external model or audio dependency."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import studio
import studio_art


def sentence(i):
    return dict(s=i*10, e=i*10+9, text='Neural networks process input.',
                times=[i*10+n for n in range(4)], src=i)


class StudioTests(unittest.TestCase):
    def test_every_sentence_survives_partition(self):
        parts = studio.passages(dict(groups=[dict(label='Chapter', items=[sentence(i) for i in range(19)])]))
        self.assertEqual([s['src'] for p in parts for s in p['lines']], list(range(19)))
        self.assertEqual(parts[-1]['end'], 189)
        self.assertTrue(all(len(p['lines']) <= 6 for p in parts))

    def test_model_labels_are_verbatim_or_flagged(self):
        response = {'style':'orbit', 's1':{'phrase':'neural networks','icon':'network'},
                    's2':{'phrase':'fabricated claim','icon':'layers'}}
        part = studio.passages(dict(groups=[dict(label='Test', items=[sentence(0),sentence(1)])]))[0]
        with patch.object(studio, 'writer_identity'), patch.object(studio, 'local_post',
                return_value={'message':{'content':json.dumps(response)}}):
            result = studio.plan_for(part)
        self.assertEqual(result['scenes'][0]['phrase'], 'Neural networks')
        self.assertTrue(result['scenes'][1]['fallback'])
        self.assertIn(result['scenes'][1]['phrase'],part['lines'][1]['text'])

    def test_traversal_and_custom_media_are_rejected(self):
        for name,edition in [('../doc','topics'), ('doc','../../file'), ('a:b','listen')]:
            with self.assertRaises(ValueError):
                studio.record_for(name,edition)

    def test_no_card_overlap(self):
        for n in range(1,7):
            points = studio_art.positions(n,'orbit')
            for i,(x,y) in enumerate(points):
                self.assertTrue(135 <= x <= 585 and 220 <= y <= 830)
                for a,b in points[:i]:
                    self.assertTrue(abs(x-a)>270 or abs(y-b)>133)

    def test_animation_covers_last_sentence(self):
        part = studio.passages(dict(groups=[dict(label='Test', items=[sentence(0)])]))[0]
        art = dict(title='Test', scenes=[dict(icon='focus', phrase='Neural networks')])
        first,second = studio_art.frames(art,'orbit',part,0.1)
        self.assertEqual(first.size,(720,1280))
        self.assertNotEqual(first.tobytes(),second.tobytes())
