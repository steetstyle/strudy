"""Checks for event-based evidence and order-independent abstention."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_events import stable_delta,contrast,resolve,refine,event_clock,nearest
from lesson_blind import retrieval_vote


class TestEventChecks(TestCase):
    def test_stability_requires_both_phases(self):
        base=[0.]*8
        positive=[1.,1.,1.,0.]*2
        self.assertEqual(stable_delta(base,positive,.3),1)
        self.assertEqual(stable_delta(positive,base,.3),-1)
        for outlier in ([100.,0.,0.,0.]*2,[1.]*4+[-1.]*4,[.01]*8,[],[1.]*7):
            self.assertEqual(stable_delta(base[:len(outlier)],outlier,.3),0)

    def test_related_alternative_uses_only_speech(self):
        with patch('lesson_events.distractor',return_value=1):
            self.assertEqual(nearest(['a','b','c','d','a'],np.array([[1],[1],[.3],[.9],[1]]),0),3)
            self.assertIsNone(nearest(['a','b'],np.eye(2),0))

    def test_screen_position_is_not_a_decision(self):
        good=dict(answers=['A','B'])
        wrong=dict(answers=['B','A'])
        self.assertEqual(contrast(good,wrong),-1)
        self.assertEqual(contrast(wrong,good),1)
        for label in ('A','B'):
            self.assertEqual(contrast(good,dict(answers=[label,label])),0)

    def test_correlated_votes_and_conflicts_abstain(self):
        for votes in (dict(visibleTerms=1,eventSupport=1),dict(semanticMargin=1,lessonRank=1),
                      dict(evidence=-1,blindRetrieval=-1),dict(visibleTerms=1,timing=1,hardMatch=-1)):
            self.assertEqual(resolve(votes),'inconclusive')
        self.assertEqual(resolve(dict(eventSupport=-1,lessonRank=-1)),'original')

    def test_blind_source_requires_repeated_grounding(self):
        a=dict(anchors=['one','two'],gap=.05,score=.37,rank=11)
        b=dict(a,gap=.1,score=.55,rank=2)
        self.assertEqual(retrieval_vote([a,a],[b,b]),1)
        self.assertEqual(retrieval_vote([b,b],[a,a]),-1)
        for bad in (a,dict(b,rank=28),dict(b,anchors=[]),dict(b,gap=.04)):
            self.assertEqual(retrieval_vote([a,a],[b,bad]),0)

    def test_fixed_event_clock(self):
        row=dict(start=3,end=7,text='one two three four',times=[3,4,5,6])
        times,phrases=event_clock(row)
        self.assertEqual(len(set(times)),8)
        self.assertEqual(' '.join(phrases),row['text'])
        self.assertTrue(all(150<=tick<350 for tick in times))
        self.assertEqual(event_clock(dict(row,times=[3]*4)),([],[]))

    def test_timing_conflict_blocks_ocr_gain_and_swap_is_symmetric(self):
        a=dict(answers=['A','A'],relevance=[0.]*8,alignment=[0.]*8)
        b=dict(a,relevance=[3.]*8,alignment=[-2.]*8)
        self.assertEqual(refine(dict(semanticMargin=1),a,b)['winner'],'inconclusive')
        b['alignment']=[0.]*8
        self.assertEqual(refine(dict(semanticMargin=1),a,b)['winner'],'revised')
        self.assertEqual(refine(dict(semanticMargin=-1),b,a)['winner'],'original')

    def test_insufficient_visible_terms_prevent_ocr_vote(self):
        a=dict(answers=['A','A'],relevance=[0.]*8,alignment=[0.]*8,labels=['']*8)
        b=dict(a,relevance=[4.]*8,labels=['some text']*8)
        self.assertEqual(refine(dict(semanticMargin=1),a,b)['winner'],'inconclusive')

    def test_changed_movie_is_replayed_before_reporting(self):
        from lesson_full_repair import repair
        from contextlib import nullcontext
        old={'motion':{'video':'/old.mp4','sha256':'old'}}
        new={'motion':{'video':'/new.mp4','sha256':'new'}}
        passed=dict(total=5,confirmed=5)
        previous=dict(sha256='old',rows=[dict(winner='original')])
        with (patch('lesson_full_repair.repair_pass',return_value=passed) as step,
              patch('lesson_full_repair.read_json',side_effect=[old,dict(rows=[dict(margin=.1)]),new]),
              patch('lesson_full_repair.writer_identity',return_value='m'),
              patch('lesson_certify.certify_all') as certify,
              patch('lesson_preference.compare',return_value=[1]) as compare,
              patch('lesson_vision.ocr',return_value=nullcontext(None)),
              patch('lesson_adjudicate.adjudicate',return_value=previous) as adjudicate,
              patch('lesson_events.review',return_value=dict(rows=[])) as review,
              patch('lesson_events.collect') as collect,
              patch('lesson_all_report.update') as update):
            repair('doc',lambda _:None)
            self.assertEqual(step.call_args.kwargs['third'],'preference')
            self.assertEqual(certify.call_count,2)
            self.assertEqual(compare.call_count,2)
            self.assertEqual(adjudicate.call_count,2)
            review.assert_called_once()
            collect.assert_called_once()
            update.assert_called_once()
