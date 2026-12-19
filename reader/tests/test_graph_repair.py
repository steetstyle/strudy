"""Local graph reconstruction checks independent of the model cache and GPU."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from PIL import Image,ImageChops
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_graph import locate,spans,incomplete
from lesson_motion_review import comparison
from lesson_graph_check import judge
from lesson_graph_repair import status,verify_graph,instants
from lesson_diagrams import graph_frame,graph_layer

class GroundedGraphTest(TestCase):
    def setUp(self):
        self.row = dict(words='The index does not contain the answer.'.split(),
            times=[0,.18,.49,.74,1,1.2,1.5],end=2.5,emphasis=[[1,2],[6,7]],
            graph=dict(structure='qualification',revision=1,core=False,parts=[
                dict(label='index',span=[1,2],tick=9,icon='pages',frame='tile'),
                dict(label='answer',span=[6,7],tick=75,icon='bubble',frame='ring')]))

    def test_local_model_cannot_insert_a_label(self):
        self.assertIsNone(locate(self.row['words'],'the missing answer'))
        self.assertEqual(locate(self.row['words'],'the answer'),(5,7))
        verify_graph(self.row)
        self.row['graph']['parts'][0]['label']='database'
        with self.assertRaises(ValueError):
            verify_graph(self.row)

    def test_negation_attached_and_no_anchor_drift(self):
        pool,_,_=spans(self.row,{'entities':['index','contain','answer']})
        self.assertNotIn((4,5),pool)
        self.assertIn((3,5),pool)
        self.row['graph']['parts'][1]['tick']+=1
        with self.assertRaises(ValueError):
            verify_graph(self.row)

    def test_motion_stays_in_diagram_and_within_sentence(self):
        start,middle,stop = instants(self.row)
        self.assertTrue(0<=start<middle<stop<125)
        layers = graph_layer(self.row)
        first,last = [Image.new('RGB',(720,1080)) for _ in range(2)]
        graph_frame(first,self.row,layers,start)
        graph_frame(last,self.row,layers,stop)
        left,top,right,bottom = ImageChops.difference(first,last).getbbox()
        self.assertTrue(0<=left<right<720 and 181<=top<bottom<=662)

    def test_position_bias_cannot_clear_a_review(self):
        for responses,expected in [(['A','A'],'unclear'),(['B','B'],'unclear'),
                                   (['B','A'],'unclear'),(['A','B'],'consistent')]:
            with patch('lesson_graph_check.identify',side_effect=responses), \
                    patch('lesson_graph_check.evaluate',return_value=['consistent']):
                result = judge(None,['the source','some other words'],0)
            self.assertEqual(status(result,121),expected)
            self.assertEqual(status(result,119),'static')
            self.assertEqual(status(dict(result,verdict='contradiction'),121),'contradiction')

    def test_fragment_and_lost_quantity_are_not_clean_labels(self):
        r = self.row
        r['text'] = ' '.join(r['words'])
        self.assertFalse(incomplete(r))
        r['graph']['parts'][1]['label']='choices of'
        self.assertTrue(incomplete(r))
        r['graph']['parts'][1]['label']='answers'
        r['text']='The index contains 35% of answers.'
        self.assertTrue(incomplete(r))
        r['graph']['parts'][1]['label']='35% of answers'
        self.assertFalse(incomplete(r))

    def test_original_cut_lookup_rejects_missing_history(self):
        self.assertIsNone(comparison({'video':'unused'}))
        self.assertIsNone(comparison({'audit':'/missing/repair.json'}))
