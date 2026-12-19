"""Regression tests independent of Ollama, hardware decoders and published files."""
from pathlib import Path
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch
from PIL import Image,ImageDraw
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lesson_all import current,signature,evidence,record,PROTOCOL,JUDGE
from lesson_full_check import moments
from lesson_full_repair import regressions,repair
from lesson_director import grounded
from lesson_relations import draw
from lesson_all_report import summarize
from lesson_splice import patch_scene
from lesson_full_audio import replace
from common import write_json


class CheckAllScenes(TestCase):
    def setUp(self):
        self.row=dict(start=5.0,end=8.0,style='comparison',nodes=[dict(tick=256),dict(tick=395)])
        self.pass_result=dict(matched=True,verdict='consistent',alternative=2,forward='A',reverse='B')

    def test_samples_span_actual_scene(self):
        self.assertTrue(all(250<=t<=399 for t in evidence(self.row)))
        for r in (self.row,dict(self.row,at=390)):
            frames=moments(r)
            self.assertEqual(len(set(frames)),6)
            self.assertEqual(frames,sorted(frames))
            self.assertEqual((frames[0],frames[-1]),(250,399))

    def test_all_rows_are_required(self):
        info=dict(motion=dict(sha256='video',pcm='sound'),rows=[{},{}])
        report=dict(protocol=PROTOCOL,sha256='video',pcm='sound',judge=JUDGE,complete=True,
                    rows=[dict(scene=1),dict(scene=2)])
        self.assertTrue(current(info,report))
        for change in (dict(complete=False),dict(sha256='stale'),dict(pcm='other'),
                       dict(rows=[dict(scene=1),dict(scene=1)]),dict(rows=[dict(scene=2)])):
            self.assertFalse(current(info,dict(report,**change)))

    def test_identity_includes_picture_audio_and_alternative(self):
        image=Image.new('RGB',(960,222),'navy')
        def get(lines=('a','b'),model='m',ticks=(1,2,3)):
            return signature(model,lines,0,ticks,image)
        s=get()
        for item in (get(('a','c')),get(('c','b')),get(model='other'),get(ticks=(1,2,4))):
            self.assertNotEqual(s,item)
        image.putpixel((5,7),(1,1,1))
        self.assertNotEqual(s,get())

    def test_neighbor_regression_rejects_patch(self):
        ok=dict(verdict='consistent',pixels=120)
        poor=dict(verdict='unclear',pixels=121)
        scores=[{'margin':0.02},{'margin':0.01}]
        before=[poor,ok]
        self.assertEqual(regressions(before,[ok,poor],scores,scores,{0}),{1})
        self.assertEqual(regressions(before,[ok,ok],scores,scores,{0}),set())
        self.assertEqual(regressions(before,[ok,ok],scores,[scores[0],dict(margin=-.002)],{0}),{1})
        self.assertEqual(regressions(before,[ok,dict(ok,pixels=119)],scores,scores,{0}),{1})
        self.assertEqual(regressions(before,before,scores,scores,{0}),{0})

    def test_automatic_review_retries_unresolved_then_rechecks_media(self):
        info={'motion':{'video':'/video.mp4'}}
        comparison=dict(rows=[dict(margin=.02)])
        with (patch('lesson_full_repair.repair_pass',side_effect=[dict(confirmed=0,total=1),dict(confirmed=1,total=1)]) as stage,
              patch('lesson_full_repair.read_json',side_effect=[info,comparison,info,comparison]),
              patch('lesson_full_repair.writer_identity',return_value='local'),
              patch('lesson_all_report.update') as report,patch('lesson_certify.certify_all') as certify,
              patch('lesson_preference.compare',return_value=[]) as compare):
            result=repair('doc',lambda _:None)
            self.assertEqual(result['confirmed'],1)
            self.assertEqual(stage.call_count,2)
            self.assertTrue(stage.call_args.kwargs['second'])
            certify.assert_called_once_with(['doc'])
            compare.assert_called_once_with(info,'local')
            report.assert_called_once()

    def test_wrong_order_or_static_fails(self):
        for decision,pixels in ((dict(self.pass_result,matched=False),300),(self.pass_result,119)):
            new=record(0,decision,'sig',[1,2,3],pixels,'network',0)
            self.assertNotEqual(new['verdict'],'consistent')

    def test_measured_constraint_cannot_be_removed_or_fabricated(self):
        words='The sample is within 3% of the reference.'.split()
        self.assertFalse(grounded(words,['sample','reference']))
        self.assertFalse(grounded(words,['sample','9%']))
        self.assertEqual(grounded(words,['sample','3%','reference']),[(1,2),(3,5),(7,8)])

    def test_each_director_layout_renders(self):
        for layout in ('panel_stack','panel_pair','panel_focus'):
            parts=[dict(tick=t,icon='meter',label=str(t)) for t in (10,50,90,130)]
            r=dict(end=5,graph=dict(parts=parts,structure='evidence',geometry=layout))
            im=Image.new('RGB',(720,1080))
            draw(ImageDraw.Draw(im),r,170)
            left,top,right,bottom=im.getbbox()
            self.assertTrue(0<left<right<720 and 180<top<bottom<662)

    def test_mismatched_audio_is_not_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            write_json(root/'index.json',dict(motion=dict(video='/video.mp4',sha256='movie',pcm='verified')))
            write_json(root/'video.listen.json',dict(pcm='other',sha256='movie'))
            with patch('lesson_all_report.PROJECT',root),self.assertRaises(ValueError):
                summarize(root/'index.json')

    def test_vtt_rounding_uses_actual_encoded_boundary(self):
        row=dict(start=283.59,end=296.99,beats=[(0,4,14180)])
        with tempfile.TemporaryDirectory() as folder, patch('lesson_splice.encode',return_value=[14180,14849]):
            result=patch_scene(None,None,row,[0,14850],Path(folder))
            self.assertEqual(result['start'],14180)
            with self.assertRaises(ValueError):
                patch_scene(None,None,dict(row,start=283.5),[0,14850],Path(folder))

    def test_locked_checkpoint_retries_without_removing_old_file(self):
        with patch('lesson_full_audio.os.replace',side_effect=[PermissionError(),None]) as move, patch('lesson_full_audio.time.sleep'):
            replace('temp','old')
            self.assertEqual(move.call_count,2)
