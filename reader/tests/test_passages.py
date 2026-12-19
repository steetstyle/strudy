"""Offline regression tests for listening tracks and context recovery."""
from pathlib import Path
from unittest.mock import patch
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import listen
import local_summary as ls
import passages
import quality
from common import read_json
from inceleme.akicilik import gap_ms


class SourceRules(unittest.TestCase):
    def test_scope_matters_even_with_high_similarity(self):
        for before,after in [
            ("If the sample is small, results should remain uncertain.","If the sample is small, results remain uncertain."),
            ("The effect appeared only when training was repeated.","The effect appeared only during training."),
            ("The strategy struggles with low and high workloads.","The strategy struggles with high workloads.")]:
            self.assertFalse(ls.keeps_conditions(before,after))
        self.assertTrue(ls.keeps_conditions("The system should also work when offline.",
                                           "When offline, the system should work too."))

    def test_unresolved_tail_and_damaged_pdf(self):
        for bad in ("We compare the main method to a baseline similar to.",
                    "These data give the true value of √ k.",
                    "The theory of ass12;velyociation was tested with these objects."):
            self.assertFalse(passages.usable(bad))
        self.assertTrue(passages.usable("We describe a new model for editing source documents."))

    def test_only_the_prose_after_a_formula_is_returned(self):
        paras=[dict(text="x = t + 2"),dict(text="We used a model with hidden layers for the study. We used batch_size = 64.")]
        p=ls.formula_context(dict(ids=[0,1]),paras)
        self.assertEqual(p["text"],paras[1]["text"])
        self.assertTrue(p["contextOnly"])
        self.assertEqual(p["src"],[1])
        b=dict(points=[p],kind="body",title="Approach")
        self.assertEqual(ls.short_sections([b],250,paras),[])
        self.assertIsNone(ls.formula_context(dict(ids=[0]),paras))

    def test_question_about_prompting_is_not_a_prompt_collection(self):
        faq="A.1 How does prompting work?"
        data=dict(pages=[dict(words=[dict(t=txt,para=i,speak=True) for i,txt in enumerate([
            "References",faq,"We looked at the quality of the final answers.","B Prompts","Some examples are here."])])],
            sections=[dict(page=0,wi=1,title=faq),dict(page=0,wi=3,title="B Prompts")])
        rows=ls.appendix_sections(data,dict(page=0,wi=0))
        self.assertEqual(len(rows[0]["rows"]),1)
        self.assertEqual(rows[1]["rows"],[])


class SpeechRules(unittest.TestCase):
    def test_spacing_only_and_real_unit_differences(self):
        raw=quality.recognition("NINE PERCENT","NINE PER CENT")
        self.assertGreater(raw["cer"],0)
        self.assertEqual(raw["heard"],"NINE PER CENT")
        self.assertEqual(raw["flags"],[])
        self.assertEqual(quality.recognition("NINE PERCENT","FIVE PER CENT")["flags"],["numbers"])
        self.assertIn("units",quality.recognition("NINE PERCENT","NINE CENTS")["flags"])
        self.assertEqual(quality.review_flags(["units","ending"],"NINE PERCENT","NINE PER CENT"),["ending"])
        self.assertEqual(quality.review_flags(["units"],"NINE PERCENT PLUS HOURS","NINE PER CENT PLUS"),["units"])

    def test_quantities_and_years(self):
        def read(text):
            return listen.make_chunk(dict(text=text,src=0,offset=0)).text
        self.assertEqual(read("We used a context length 2048."),"We used a context length two thousand forty-eight.")
        self.assertEqual(read("We used a 2048-token window."),"We used a two thousand forty-eight token window.")
        self.assertEqual(read("In 2048."),"In twenty forty-eight.")
        self.assertEqual(read("July 10, 2001."),"July tenth, two thousand one.")
        self.assertEqual(read("A $5 bill."),"A five dollar bill.")

    def test_only_continuous_silence_counts(self):
        quiet=np.ones(95,dtype=bool)
        quiet[45:50]=False
        self.assertEqual(gap_ms(quiet,0,.95),450)
        self.assertEqual(gap_ms(quiet,.2,.3),100)
        self.assertEqual(gap_ms(quiet,.9,.1),0)

    def test_reject_modified_quotation_and_time(self):
        s=dict(text="Correct.",src=1,offset=0,s=0,e=1,times=[.1])
        plan=dict(id="test",audio="test.m4a",duration=1,loudness=dict(dBTP=-1.2),
                  groups=[dict(items=[s],s=0,e=1)],contexts={"1":dict(parts=[{}],text="Correct.")})
        with patch.object(listen.media,"playable",return_value=True):
            listen.verify(plan)
            s["text"]="Incorrect."
            with self.assertRaises(ValueError):
                listen.verify(plan)
            s.update(text="Correct.",times=[2])
            with self.assertRaises(ValueError):
                listen.verify(plan)

    @unittest.skipUnless((listen.ROOT/"listening.json").exists(),"No local recordings")
    def test_current_library(self):
        guides=read_json(listen.ROOT/"listening.json")
        for key,item in guides.items():
            with self.subTest(key=key):
                plan=read_json(listen.ROOT/key/"listen.json")
                self.assertEqual(item["audio"],plan["audio"])
                listen.verify(plan)
                for s in listen.sentences(plan):
                    self.assertEqual(s["spoken"],listen.make_chunk(s).text)
                    self.assertFalse(set(s["qc"]["flags"]) & {"unaligned","repeat","ending"})


if __name__=="__main__":
    unittest.main()
