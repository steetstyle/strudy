"""Offline regression tests for the media and local-model review gates."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import lesson_checks
import lesson_english
import lesson_storyboard
import lesson_semantics
import lesson_video
import lesson_plan

class ReviewTests(TestCase):
    def setUp(self):
        self.rows=[dict(start=i,end=i+1,kind='guide_sequence') for i in range(2)]
        self.audio=dict(rows=[dict(heard=text,flags=[],cer=0) for text in (
            'networks produce sentence representations','accuracy rose across languages')])
        self.vision=dict(rows=[[dict(label=row['heard'],contrast=20,clip=.2,margin=-.02,t=i)]
            for i,row in enumerate(self.audio['rows'])])
        self.critic=[dict(at=i,verdict='explains',visual='steps') for i in range(2)]

    def check(self):
        return lesson_checks.score(self.rows,self.audio,self.vision,self.critic)

    def test_matching_scenes(self):
        self.assertEqual([r['flags'] for r in self.check()],[[],[]])

    def test_numbered_claims_get_distinct_source_spans(self):
        class Encoder:
            def encode(self,texts):
                return np.eye(len(texts))
        row=dict(text='Results (1) first observation (2) second finding (3) no clear gain',design={})
        with patch.object(lesson_semantics,'encoder',return_value=(Encoder(),None,None)):
            lesson_semantics.bind_numbered_claims(row)
        self.assertEqual(row['kind'],'guide_list')
        self.assertEqual(row['signals'],[4,7])
        self.assertEqual(row['emphasis'],[(2,4),(5,7),(8,11)])

    def test_metric_suffixes_are_case_insensitive(self):
        words='Table 2 compares 36M examples and 32000 words with 1.3B and 12K in 2025.'.split()
        self.assertEqual([words[i] for i in lesson_plan.measurements(words)],['36M','32000','1.3B','12K'])

    def test_protected_span_cannot_omit_negation(self):
        class Encoder:
            def encode(self,texts):
                return np.eye(len(texts))
        row=dict(text='We do not observe an improvement over the original baseline on this benchmark.',design={})
        with patch.object(lesson_semantics,'encoder',return_value=(Encoder(),None,None)):
            lesson_semantics.refocus(row,2)
        self.assertTrue(any(a<=2<b for a,b in row['emphasis']))

    def test_neighbour_swap_overrides_positive_verdict(self):
        self.vision['rows'][0][0]['label']=self.audio['rows'][1]['heard']
        self.assertIn('neighbor',self.check()[0]['flags'])

    def test_decline_blank_mistimed_and_silent(self):
        self.audio['rows'][1]['flags']=['silent']
        self.vision['rows'][1][0].update(contrast=0,t=1.4)
        self.assertEqual(set(self.check()[1]['flags']),{'blank','audio','timing'})

    def test_incomplete_model_verdict_fails_closed(self):
        self.critic.pop()
        with self.assertRaises(ValueError):self.check()

    def test_missing_frame_is_detected(self):
        self.vision['rows'][1].clear()
        with self.assertRaises(ValueError):self.check()

    def test_model_required(self):
        with self.assertRaisesRegex(ValueError,'Missing local model'):
            next(lesson_video.frames({},dict(rows=[{}])))

    def test_progressive_clauses_cover_every_word(self):
        row=dict(clauses=[(0,3),(3,6),(6,9)],times=[i*.32 for i in range(9)],start=0,end=3.2)
        lesson_storyboard.arrange(row,dict(layout='sequence'))
        self.assertEqual([i for a,b in row['beats'] for i in range(a,b)],list(range(9)))
        self.assertEqual(len(lesson_video.events(row)),len(row['beats']))

    def test_reject_translation_with_changed_number(self):
        with patch.object(lesson_english,'writer_identity'),patch.object(lesson_english,'local_post',
                return_value=dict(message=dict(content='{"english":"There are 8 items."}'))):
            with self.assertRaises(ValueError):lesson_english.edit('There are 4 items.')

    def test_language_detection_does_not_require_accented_characters(self):
        self.assertTrue(lesson_english.needs_translation('Bu makale yeni bir model sunuyor.'))
        self.assertFalse(lesson_english.needs_translation('This paper introduces a new model.'))

    def test_refocus_preserves_source_order(self):
        class Encoder:
            def encode(self,texts):
                return np.eye(len(texts))
        row=dict(text='A short example illustrates why results do not always transfer between tasks.',design={})
        with patch.object(lesson_semantics,'encoder',return_value=(Encoder(),None,None)):
            lesson_semantics.refocus(row)
        first,last=row['emphasis']
        self.assertLessEqual(first[1],last[0])
        for k in ('subject','detail'):self.assertIn(row['design'][k],row['text'])
