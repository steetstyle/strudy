"""Regression checks for narration-grounded vector programs and clocks."""
import sys
from pathlib import Path
from unittest import TestCase
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_motion import align, is_mechanism, connectivity, metrics
from lesson_shapes import action,ACTIONS
from lesson_diagrams import edges, render, mechanism, INK, COLORS
from lesson_sketch import validate


class Diagrams(TestCase):
    def setUp(self):
        self.row = dict(text='One & two',src=1,start=0,end=2,section=0,page=1)
        self.source = dict(groups=[dict(items=[dict(text=self.row['text'],s=0,e=2,
                                                      src=1,times=[0,.3,.96])])])
        self.vtt = 'WEBVTT\n\n00:00:00.000 --> 00:00:00.960\nOne &amp;\n\n00:00:00.960 --> 00:00:02.000\ntwo\n'

    def test_source_and_clock(self):
        r, = align(dict(rows=[self.row]),self.source,self.vtt)
        self.assertEqual(r['beats'],[(0,2,0),(2,3,48)])
        for bad in (self.vtt.replace('two','three'),self.vtt.replace('.960','.990')):
            with self.assertRaises(ValueError):
                align(dict(rows=[self.row]),self.source,bad)

    def test_no_animation_before_the_trigger_or_after_speech(self):
        r, = align(dict(rows=[self.row]),self.source,self.vtt)
        r.update(style='gather',trigger=2,term='two',title='Test',total=1,
                 nodes=[dict(cue=0,tick=0),dict(cue=48,tick=48)])
        frames = {t:im.crop((0,210,720,550)).tobytes() for t,im in render(r)}
        self.assertEqual(frames[0],frames[48])
        self.assertNotEqual(frames[0],frames[75])
        self.assertLess(max(frames),100)
        self.assertEqual(list(frames),sorted(frames))

    def test_collectives_have_different_final_destinations(self):
        for kind in ('gather','scatter'):
            im = Image.new('RGB',(720,680),INK)
            mechanism(ImageDraw.Draw(im),kind,1)
            for i,x in enumerate((158,360,562)):
                for j,c in enumerate(COLORS):
                    if kind=='scatter' and i!=j:
                        continue
                    xx = x if kind=='scatter' else x+48*(j-1)
                    self.assertEqual(im.getpixel((xx,524)),tuple(bytes.fromhex(c[1:])))

    def test_future_tokens_inaccessible(self):
        for phrase,count in [('up to and including that position',6),('a neighborhood of size r',7),('all positions',9)]:
            graph = list(edges('attention',connectivity(phrase)))
            self.assertEqual(len(graph),count)
            if count==6:
                self.assertTrue(all(u<=x for _,x,u in graph))

    def test_no_positive_transfer_from_negation_or_unrelated_mention(self):
        scores = [1.0]*len(ACTIONS)
        self.assertNotEqual(action('does not produce tokens',scores)[0],'flow')
        self.assertEqual(action('two layers of context',scores)[0],'focus')
        self.assertFalse(is_mechanism('Tokenization improves accuracy','definition'))
        self.assertFalse(is_mechanism('retrieving two documents','comparison'))
        self.assertEqual(list(metrics('Figure 3 from 2024 reports 52%'.split())),[5])

    def test_generated_geometry_stays_in_canvas(self):
        ok = [dict(tool='line',points=[[0,0],[100,100]]),dict(tool='box',points=[[10,10],[85,85]])]
        validate(ok)
        for bad in (dict(tool='script',points=[[1,1],[2,2]]),dict(tool='line',points=[[0,4],[102,8]]),ok[1]):
            with self.assertRaises(ValueError):
                validate([*ok,bad])
