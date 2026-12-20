"""Regression checks for feedback, rendering and the two-baseline release gate."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch
from PIL import Image
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_conflicts import accepted
from lesson_focus_map import mathematical
from lesson_quantity_map import shape
from lesson_quantity_map import direct
from lesson_holdout import extra_clock
from lesson_replan import feedback,proposals
from lesson_sequence import draw
from lesson_graph_repair import verify_graph
from lesson_semantics import SYMBOLS


class ConflictTests(TestCase):
    def test_reference_year_is_distinct_from_percentage(self):
        from lesson_evidence_board import measured_label
        text='The score in 2017 was 12.5%'
        self.assertEqual(measured_label(text,dict(notation='recap'),False),text)
        for recap in (False,True):
            label=measured_label(text,dict(notation='dates'),recap)
            self.assertIn('2017',label)
            self.assertIn('twelve point five per cent',label)
        self.assertEqual(measured_label(text,dict(notation='dual'),True),
                         measured_label(text,dict(reading=True),True))

    def test_release_requires_both_baselines(self):
        good=dict(winner='revised')
        self.assertTrue(accepted(dict(original=good,revised=good)))
        for result in ('inconclusive','equal','original'):
            weak=dict(winner=result)
            self.assertFalse(accepted(dict(original=weak,revised=good)))
            self.assertFalse(accepted(dict(original=good,revised=weak)))

    def test_formula_preserves_expression(self):
        words='quantity equals O(a + b)'.split()
        cuts=mathematical(words)
        self.assertEqual(cuts,((0,2),(2,5)))
        self.assertEqual(mathematical('set the rate = 10'.split()),((0,3),(3,5)))
        self.assertIsNone(mathematical('a short statement'.split()))

    def test_measurements_require_compatible_units(self):
        nums=shape('Group A achieved 12.5% and group B achieved 4%.'.split())
        self.assertEqual(nums['fractions'],[.125,.04])
        self.assertEqual(shape('A range between 22% and 37%'.split())['unit'],'interval')
        self.assertEqual(shape('An error up to 28%'.split())['unit'],'upper bound')
        self.assertIsNone(shape('A range between 41% and 7%'.split()))
        self.assertEqual(shape('Count 1,000 tokens versus 500 tokens'.split())['fractions'],[1,.5])
        for text in ('A 4% and B 6 tokens','A 450% and B 200%','In 2018 and in 2021','A -8% and B 5%'):
            self.assertIsNone(shape(text.split()))

    def test_holdout_ticks_never_reuse_selection_clock(self):
        r=dict(start=0.,end=4.,times=[0.,1.,2.,3.])
        used=set(extra_clock(r,set()))
        again=extra_clock(r,used)
        self.assertEqual(len(again),4)
        self.assertFalse(used.intersection(again))
        self.assertEqual(extra_clock(r,set(range(200))),[])

    def test_years_stay_attached_to_measurements(self):
        words='The score was 4% in 2017 and 5% in 2018'.split()
        data=shape(words)
        with patch('lesson_quantity_map.local_post',return_value={'message':{'content':'{"choice":0}'}}):
            first,second=direct(words,data)
        self.assertIn('2017',words[slice(*first)])
        self.assertIn('2018',words[slice(*second)])

    def test_no_shared_axis_if_units_are_uncertain(self):
        words='First 4% of cases, next 5% of items, then 6% of patients.'.split()
        data=shape(words)
        with patch('lesson_quantity_map.local_post',return_value={'message':{'content':'{"comparable":false}'}}):
            self.assertEqual(len(direct(words,data)),3)
        self.assertNotIn('fractions',data)

    def test_weakest_window_is_paired_by_time(self):
        event={'votes':{'a':1,'b':-1},'phrases':list('abcd'),
               'revised':dict(blind=[],labels=list('abcdefgh'),alignment=[1,-1,3,4,0,-2,0,1])}
        obs=feedback(event)
        self.assertTrue(obs['conflict'])
        self.assertEqual(obs['weakestQuarter'],2)
        self.assertEqual(obs['observed'][1],dict(early='b',late='f',phrase='b'))
        event['votes']['b']=0
        self.assertFalse(feedback(event)['conflict'])

    def test_plans_copy_source_and_render_motion(self):
        words='first group and second group move'.split()
        row=dict(words=words,times=list(range(6)),end=6,style='graph_context',graph={'core':False})
        direction=dict(first=0,second=0,quarter=2,intent='chain',diagnosisKey='id')
        class Local:
            def encode(self,lines):
                return np.ones((len(lines),3))
        with patch('lesson_replan.encoder',return_value=(Local(),None,np.ones((len(SYMBOLS),3)))), \
             patch('lesson_focus_map.concepts',return_value=[dict(label=words[0],span=[0,1],tick=0,icon='path')]):
            for stage in (1,2,3,4,6,7,8):
                items=list(proposals(row,'local',[((0,2),(2,4),(4,6))],direction,stage))
                self.assertTrue(items)
                for r in items:
                    verify_graph(r)
                    self.assertEqual(' '.join(p['label'] for p in r['graph']['parts']),' '.join(words))
                    first=Image.new('RGB',(720,1080))
                    last=first.copy()
                    draw(first,r,0)
                    draw(last,r,280)
                    self.assertNotEqual(first.tobytes(),last.tobytes())

    def test_measured_text_rejects_overflow(self):
        from lesson_evidence_board import fit
        with self.assertRaises(ValueError):
            fit('X'*400,420,90,31)
        size,lines=fit('several words on a card',420,90,31)
        self.assertGreaterEqual(size,18)
        self.assertEqual(' '.join(lines),'several words on a card')

    def test_new_time_probes_are_disjoint(self):
        r=dict(start=0.,end=4.,times=[0.,1.,2.,3.])
        old=extra_clock(r,set())
        new=extra_clock(r,set(old),.16)
        self.assertEqual(len(new),4)
        self.assertTrue(set(old).isdisjoint(new))
        self.assertTrue(all(a>b for a,b in zip(old,new)))

    def test_local_context_keeps_complete_entities(self):
        from lesson_evidence_board import context_windows
        words='several groups and more groups were observed here'.split()
        class Local:
            def scores(self,pairs):
                return [1.]*len(pairs)
        spans=[(0,2),(2,4),(4,6),(6,8)]
        ranges=context_windows(words,spans,[dict(span=(3,5))],Local())
        self.assertEqual(ranges,[[0,2],[2,5],[3,6],[6,8]])

    def test_held_frames_are_avoided(self):
        row=dict(start=0.,end=4.,times=[0.,1.,2.,3.])
        track=list(range(0,200,25))
        self.assertEqual(extra_clock(row,{8,58,108,158},.16,tracks=[track]),[25,75,125,175])

    def test_opening_returns_to_existing_graph(self):
        from lesson_evidence_board import opening
        intro=dict(head='',stem='first group',light=True,until=60)
        row=dict(start=0,graph=dict(opening=intro,geometry='outline',parts=[
            dict(label='first group',tick=0),dict(label='second group',tick=60)],core=False),end=3)
        frame=Image.new('RGB',(720,1080))
        copy=frame.copy()
        draw(frame,row,20)
        opening(copy,row,20)
        self.assertEqual(frame.tobytes(),copy.tobytes())
        frame=Image.new('RGB',(720,1080))
        copy=frame.copy()
        draw(frame,row,80)
        del row['graph']['opening']
        draw(copy,row,80)
        self.assertEqual(frame.tobytes(),copy.tobytes())
