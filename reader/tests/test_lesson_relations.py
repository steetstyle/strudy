"""Source and timing invariants for the local relation compiler."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from PIL import Image,ImageChops,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_relations import draw,progress,programs,paired
from lesson_graph_repair import verify_graph,instants


class Encoder:
    def encode(self,lines):
        return np.ones((len(lines),1))


class RelationTests(TestCase):
    def test_production_replays_even_when_previous_reviews_were_positive(self):
        from lesson_graph_refine import improve
        with patch('lesson_graph_repair.revise'), patch('lesson_graph_refine.refine'), patch('lesson_relation_pass.repair') as replay, patch('lesson_full_repair.repair') as full:
            improve('document')
            replay.assert_called_once_with('document',print)
            full.assert_called_once_with('document',print)

    def test_incomplete_replay_is_not_a_cache_hit(self):
        from lesson_replay import confirmed,JUDGE
        m = dict(audit='/audit.json',video='/video.mp4',sha256='current')
        audit = dict(sha256='current',rows=[dict(scene=1),dict(scene=2)])
        results = {'1':dict(verdict='consistent')}
        report = dict(model=JUDGE,sha256='current',results=results)
        with patch('pathlib.Path.is_file',return_value=True), patch('lesson_replay.read_json',side_effect=[report,audit]*3):
            self.assertFalse(confirmed(m))
            results['2'] = dict(verdict='unclear')
            self.assertFalse(confirmed(m))
            results['2']['verdict']='consistent'
            self.assertTrue(confirmed(m))

    def plan(self,text,entities,relation=''):
        row = dict(words=text.split(),text=text,graph=dict(core=False))
        row['times'] = [i*.4 for i in range(len(row['words']))]
        row['end'] = row['times'][-1]+.2
        with patch('lesson_relations.proposal',return_value=dict(entities=entities,relation=relation)), \
             patch('lesson_relations.encoder',return_value=(Encoder(),None,np.ones((1,1)))):
            result = programs(row,'test')
        for r in result:
            verify_graph(r)
        return result

    def test_preserve_bound_and_reference(self):
        rows = self.plan('The sample falls within 2.3% of the reference.',['sample','reference'],'falls within 2.3% of')
        self.assertEqual([p['label'] for p in rows[0]['graph']['parts']],['sample','within 2.3%','of the reference'])
        self.assertFalse(self.plan('A value within 1% of a reference',['fabricated']))

    def test_denial_cannot_become_equivalence(self):
        rows = self.plan('A cycle is not called a line.',['cycle','line'])
        self.assertEqual(rows[0]['graph']['structure'],'condition')
        self.assertIn('not',' '.join(p['label'] for p in rows[0]['graph']['parts']).split())

    def test_cyclic_definition_is_not_a_progression(self):
        rows = self.plan('This loop is known as X or Y.',['loop','X','Y'])
        self.assertTrue(rows[0]['graph']['cyclic'])
        self.assertEqual(rows[0]['graph']['parts'][-1]['label'],'X or Y')
        self.assertFalse(self.plan('The term is called alpha.',['term','alpha'])[0]['graph']['cyclic'])

    def test_short_animation_finishes(self):
        row = dict(end=2)
        self.assertEqual([progress(row,t,{'tick':93}) for t in (92,93,96,99)],[0,0,.5,1])

    def test_question_keeps_both_sides(self):
        rows = self.plan('Is the reading more or less than 10 units?',['reading','10 units'])
        for r in rows:
            self.assertEqual(r['graph']['structure'],'open_range')
            self.assertEqual(r['graph']['parts'][1]['label'],'more or less than')
            self.assertTrue(r['graph']['parts'][-1]['label'].endswith('?'))

    def test_long_condition_preserves_each_word(self):
        text = 'Unless the sample contains enough material for comparison we cannot determine the outcome of the measurement.'
        rows = self.plan(text,['sample','outcome'])
        self.assertTrue(rows)
        for r in rows:
            words = [k for p in r['graph']['parts'] for k in range(*p['span'])]
            self.assertEqual(words,list(range(len(text.split()))))

    def test_pairs_require_explicit_contrast(self):
        slots = [('clause',i,i+2) for i in range(0,8,2)]
        words = 'Unlike A, which rises, group B stays level.'.split()
        self.assertTrue(paired(words,slots))
        words[0] = 'For'
        self.assertFalse(paired(words,slots))

    def test_motion_does_not_cross_caption_or_header(self):
        cases = [('This loop is called alpha.',['loop','alpha']),
                 ('The sample falls within 5% of the reference.',['sample','reference']),
                 ('We call this method alpha.',['method','alpha']),
                 ('Despite their size, the two samples differ.',['size','samples'])]
        for text,names in cases:
            for row in self.plan(text,names):
                start,_,stop = instants(row)
                frames = []
                for t in (start,stop):
                    im = Image.new('RGB',(720,1080))
                    draw(ImageDraw.Draw(im),row,t)
                    frames.append(im)
                left,top,right,bottom = ImageChops.difference(*frames).getbbox()
                self.assertTrue(0<left<right<720 and 181<=top<bottom<=662,(text,row['graph']['geometry']))
