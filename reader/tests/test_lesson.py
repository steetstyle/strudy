"""Reproducible lesson checks without a running LLM or user PDFs."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import lesson_guide
import lesson_video
import lesson_art
from lesson_plan import illustration, split_rows, spans


class LessonTest(TestCase):
    def test_spans_do_not_invent_source_labels(self):
        text='The model can only work under a stated constraint.'
        cue={'subject':'novel theory','detail':'stated constraint'}
        self.assertEqual(spans(text,cue),[(7,9)])

    def test_condition_is_not_silently_dropped(self):
        lines=[dict(text=t) for t in ('Background.', 'Only when the assumption holds.', 'Result.')]
        with patch.object(lesson_guide,'highlights',return_value=(2,0)):
            route=lesson_guide.route(lines,5)
        self.assertEqual([x['index'] for x in route],[5,6,7])
        self.assertEqual(route[1]['label'],'Koşul veya ayrım')

    def test_captions_preserve_text_and_last_word(self):
        words=('Start in the first clause, then move further and finally reach the last statement with a qualification.').split()
        row=dict(start=0,end=9,text=' '.join(words),clauses=split_rows(words),
                 times=[i*.42 if i!=3 else None for i in range(len(words))])
        vtt=lesson_video.subtitles(dict(rows=[row]))
        self.assertEqual(' '.join(s for s in vtt.splitlines()[1:] if s and '-->' not in s).split(),words)
        self.assertIn('00:00:09.000',vtt)

    def test_percentage_delta_is_not_a_score(self):
        self.assertEqual(illustration('We achieve 46% accuracy.'),'percent')
        self.assertIsNone(illustration('We outperform the baseline by 46% accuracy.'))

    def test_signal_follows_words(self):
        text='We compute dot products and divide by the square root before softmax weights on values.'
        row=dict(text=text,kind=illustration(text),times=[i*.4 for i in range(len(text.split()))],
                 clauses=split_rows(text.split()),start=0)
        self.assertEqual(row['kind'],'weights')
        self.assertEqual(list(lesson_video.events(row)),[0,100,220,280])

    def test_render_checks_detect_and_repair_clipping(self):
        d=lesson_art.CheckedDraw(Image.new('RGB',(720,1080)))
        d.text((360,400),'machine translation accuracy',font=lesson_art.font(80),anchor='mm',fill='white')
        self.assertEqual(d.repairs,1)
        self.assertTrue(0<=d.bounds[0][0]<d.bounds[0][2]<=720)
