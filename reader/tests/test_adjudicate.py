"""Offline invariance and semantic segmentation tests."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_adjudicate import decide,grounding,reversal_gap,windows,rate
from lesson_sequence import partitions,percent_rows,date_pair
from PIL import Image


def score(name,value=1,**changes):
    result=dict(digest=name,grounding=0.,margin=0.,temporal=0.,
                ratings=[dict(evidence=value,movement=value) for _ in range(2)])
    result.update(changes)
    return result


class TestSecondOpinion(TestCase):
    def test_identical_input_is_a_tie(self):
        self.assertEqual(decide(score('a'),score('a',2))[0],'equal')

    def test_swapping_versions_reverses_decision(self):
        a,b=score('a'),score('b',grounding=.1,margin=.02)
        self.assertEqual(decide(a,b)[0],'revised')
        self.assertEqual(decide(b,a)[0],'original')
        b['temporal']=-.01
        self.assertEqual(decide(a,b)[0],'inconclusive')

    def test_unstable_ordinal_vote_abstains(self):
        a,b=score('a'),score('b',2)
        b['ratings'][1]['movement']=0
        verdict,votes=decide(a,b)
        self.assertEqual(votes['movement'],0)
        self.assertEqual(verdict,'inconclusive')

    def test_scale_and_rubric_reversed_without_reversing_frames(self):
        with patch('lesson_adjudicate.local_post',return_value={'message':{
                'content':'{"movement":"partial","evidence":"clear"}'}}) as post:
            frame=Image.new('RGB',(32,22))
            self.assertEqual(rate(frame,'test'),rate(frame,'test',True))
            a,b=[call.args[1] for call in post.call_args_list]
            x,y=[item['format']['properties'] for item in (a,b)]
            self.assertEqual(list(x),list(y)[::-1])
            self.assertEqual(x['movement']['enum'],y['movement']['enum'][::-1])
            self.assertEqual(a['messages'][1],b['messages'][1])

    def test_time_control(self):
        ordered=np.eye(4)
        self.assertGreater(reversal_gap(ordered,ordered),0)
        self.assertEqual(reversal_gap(ordered,ordered),-reversal_gap(ordered[::-1],ordered))
        self.assertEqual(reversal_gap(np.ones_like(ordered),ordered),0)
        with patch('lesson_video.timing',return_value=[0,0,0,0]):
            self.assertEqual(windows(dict(text='a b c d',end=1)),([],[]))

    def test_grounding_penalizes_unrelated_terms(self):
        self.assertGreater(grounding('green planet','green planet','orange circle'),
                           grounding('orange circle','green planet','orange circle'))

    def test_segmentation_retains_every_source_token(self):
        words='A group with 12% of the sample and another with 4% of the sample'.split()
        choices=partitions(words,{})
        self.assertTrue(choices)
        for group in choices:
            self.assertEqual([i for a,b in group for i in range(a,b)],list(range(len(words))))

    def test_percentages_keep_their_condition_and_units(self):
        parts=[dict(label=x) for x in ['Condition','(12.5% with the 2017 group and 2015 points','4% in 2014)']]
        data=percent_rows(parts)
        self.assertEqual(data[0][1],.125)
        self.assertEqual(data[1],('4%',.04,'in 2014'))
        self.assertEqual(date_pair(data[0][2]).groups(),('2017','group','2015','points'))
        self.assertIsNone(date_pair(data[1][2]))
        for invalid in ('101% of cases','12% or 6%','-1% fall','3 points'):
            self.assertEqual(percent_rows(parts[:2]+[dict(label=invalid)]),[])
