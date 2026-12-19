"""Second-pass checks with fresh English inputs, independent of the evaluation questions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import flow
import listen
import local_summary as ls
import refine


class OfflineModel:
    """Use fixed scores to test rejection and destructive edits, not actual model quality."""
    def __init__(self,score=0.01):
        self.score=score
        self.calls=0

    def encode(self,texts):
        import numpy as np
        return np.ones((len(texts),1))

    def scores(self,pairs):
        return [0.0]*len(pairs)

    def entailment(self,pairs):
        self.calls+=1
        return [self.score]*len(pairs)


def setup(text,*extra):
    point=dict(extract=0,src=[0],text=text,status="excerpt",primary=True,match="missing",offset=0,
               evidence=[dict(src=0,quote=text)])
    raw=[dict(text=t) for t in (text,)+extra]
    return dict(blocks=[dict(kind="body",title="Study",ids=list(range(len(raw))),points=[point])]),raw


def run(report,raw,model):
    refine.complete(report,raw,model,ls.candidate_sentences,ls.NLI)
    refine.verify(report,raw)


class SecondPass(unittest.TestCase):
    def test_iterative_retrieval_is_idempotent_and_bound_to_source(self):
        report,raw=setup("Students read a series of short stories about gardens.",
                         "The first group remembered 73% of details after a week.",
                         "Students were less likely to remember details without regular breaks.")
        model=OfflineModel()
        run(report,raw,model)
        info=report["refinement"]
        self.assertEqual((info["before"],info["remaining"],info["added"]),(2,0,2))
        self.assertEqual(info["rounds"],[1,0])
        self.assertGreater(model.calls,2)
        copy=deepcopy(report)
        run(report,raw,model)
        self.assertEqual(copy,report)
        raw[1]["text"]=raw[1]["text"].replace("73%","37%")
        with self.assertRaises(ValueError):
            refine.verify(report,raw)

    def test_restore_overcompressed_claim(self):
        report,raw=setup("Workers were less likely to complete the test without a break.")
        p=report["blocks"][0]["points"][0]
        p.update(brief="Some workers did not complete the test.",nli=.96)
        run(report,raw,OfflineModel())
        self.assertNotIn("brief",p)
        self.assertEqual(report["refinement"]["restored"],1)
        refine.reset(report)
        self.assertEqual(p["nli"],.96)

    def test_reject_unsupported_and_tampered_expansions(self):
        report,raw=setup("For an equivalent number of trials, test accuracy deteriorated after training.")
        p=report["blocks"][0]["points"][0]
        run(report,raw,OfflineModel(.89))
        self.assertFalse(p.get("revision"))
        run(report,raw,OfflineModel(.96))
        self.assertIn("equal number",p["brief"])
        self.assertIn("got worse",p["brief"])
        p["brief"]=p["brief"].replace("worse","better")
        with self.assertRaises(ValueError):
            refine.verify(report,raw)

    def test_no_definition_no_expansion(self):
        phrase="We divide the result by √ r."
        self.assertEqual(refine.plain(phrase),phrase)
        self.assertIn("token dimension",refine.plain("We use tokens of dimension r. "+phrase))
        for t in ('In cases where a student refuses or fails to answer correctly, stop.',
                  'The observer placed the "upper/lower" deck on the scale.',
                  "We compute an equivalent dose of the material."):
            self.assertEqual(refine.plain(t),t)

    def test_comparison_has_separate_evidence_and_no_assumed_winner(self):
        def result(v):
            return f"On WMT 2016 German-to-Italian our model achieves a BLEU score of {v}."
        report,raw=setup(result("27.2"),result("27.9"),"Table 8 | Method BLEU","Table 8 | Small 27.9")
        raw[2]["table"]=raw[3]["table"]=8
        run(report,raw,OfflineModel())
        comparison=next(p for p in report["blocks"][0]["points"] if p.get("comparison"))
        self.assertEqual(comparison["status"],"conflict")
        self.assertEqual(comparison["src"],[0,1,3])
        self.assertIn("Table 8",comparison["text"])
        raw[3]["text"]="Table 8 | Small 28.0"
        with self.assertRaises(ValueError):
            refine.verify(report,raw)


class Reading(unittest.TestCase):
    def test_decimal_model_name_does_not_end_a_sentence(self):
        prefix="We evaluated the final models with net-4 ."
        suffix="2-fast-0 318, using a fixed set of tasks."
        text=prefix+" "+suffix
        selected={0:{prefix}}
        flow.add_context(selected,0,text)
        self.assertEqual(selected[0],{text})
        chunk=listen.make_chunk(dict(src=0,offset=0,flow=True,text=text))
        self.assertIn("four point two fast zero three one eight",chunk.text)
        self.assertTrue(chunk.text.endswith("fixed set of tasks."))
        self.assertEqual(flow.complete_version(prefix,"Two task groups were used."),prefix)
        notes=dict(sections=[dict(sentences=[dict(extract=0,text=prefix)])])
        plan=dict(groups=[dict(items=[dict(text=prefix,src=0,offset=0)])],contexts={"0":dict(text=text)})
        with self.assertRaises(ValueError):
            flow.check(plan,notes)

    def test_follow_matrix_sentence_and_complete_the_summary(self):
        first="We pack all input samples in a single matrix X."
        second="The two remaining arrays are stored in matrices Y and Z ."
        last="The small network learned the task on all three data sets."
        raw=[dict(text=first+" "+second),dict(text=last)]
        blocks=[dict(kind="body",title=t,ids=[i]) for i,t in enumerate(["Model","Conclusion"])]
        notes=dict(title="Study",coverage=dict(blocks=blocks),sections=[dict(sentences=[
            dict(extract=0,text=first),dict(extract=1,text=last)])])
        groups=flow.compose(notes,raw,[],True)
        plan=dict(groups=groups,contexts={str(i):p for i,p in enumerate(raw)})
        self.assertEqual([x["text"] for x in listen.sentences(plan)],[first,second,last])
        self.assertEqual(flow.check(plan,notes),2)
        self.assertEqual(groups[-1]["label"],"Sonuç")
        groups[0]["items"].pop()
        with self.assertRaises(ValueError):
            flow.check(plan,notes)
        groups.pop()
        with self.assertRaises(ValueError):
            flow.check(plan,notes)

    def test_bookmarks_follow_exact_offsets_only(self):
        def plan(key,*lines):
            return dict(id="paper",fingerprint=key,groups=[dict(items=[
                dict(s=j,src=0,offset=off,text=t) for j,(off,t) in enumerate(lines)])])
        a=plan("old",(5,"One."),(27,"Changed."))
        b=plan("new",(20,"Two."),(0,"Here One."),(27,"Different."))
        listen.link_previous(b,a)
        self.assertEqual(b["previous"]["items"],[[0,1],[1,None]])
