"""Regression checks for parallel audio editions and the reading overlay."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import read_json
import deep
import listen
import quality
import reading_context
import recall
import summarize


class Selection(unittest.TestCase):
    def choices(self, text):
        paras=[dict(text=text)]
        pool=list(deep.body_spans(paras,[dict(ids=[0],title="Results",kind="body")]))
        return pool,list(deep.windows(pool,paras,set()))

    def test_complete_citation_returns_exact_characters(self):
        text=("We compare the two models with the baseline using the same number of samples. "
              "However, the baseline proposed by Doe et al. (2023) performed better with identical budgets.")
        pool,groups=self.choices(text)
        self.assertEqual(groups,[[0,1]])
        self.assertEqual(" ".join(p.text for p in pool),text)
        self.assertIn("Doe and colleagues",listen.make_chunk(dict(src=0,offset=0,expanded=True,text=pool[1].text)).text)

    def test_skip_ocr_and_do_not_jump_over_a_formula(self):
        last="We obtained slightly lower scores than expected despite collecting more training examples for comparison."
        for start in ["This study includes a number of previously reported experiments on this task.",
                      "We repeated the trials using a model released as model-110 6-preview to compare with the baseline.",
                      "We tried to read the figure but recognized a word that included Љ in the sentence.",
                      "The authors used several complementary data sources to compare different strong baselines. x = 10.",
                      "The observations were sufficient to calibrate the system and to perform repeated independent tests. Equation 1 is given below."]:
            self.assertEqual(self.choices(start+" "+last)[1],[],start)

    def test_do_not_mask_a_real_measurement_change(self):
        for a,b,flag in [("ANYONE WITH TWO","ANY ONE WITH THREE","numbers"),
                         ("OVER TIME IN SECONDS","OVERTIME IN HOURS","units"),
                         ("NINE MILLISECONDS","NINE SECONDS","units")]:
            self.assertIn(flag,quality.recognition(a,b)["flags"])
        for a,b in [("SOMEONE","SOME ONE"),("ANYONE","ANY ONE"),("OVER TIME","OVERTIME"),
                    ("OVERCONFIDENT","OVER CONFIDENT"),("OVERALL","OVER ALL")]:
            checked=quality.recognition(a,b)
            self.assertEqual(checked["flags"],[])
            self.assertEqual(checked["heard"],b)
            self.assertGreater(checked["cer"],0)

    def test_abbreviations_and_range(self):
        s=dict(src=0,offset=0,expanded=True,text="From 8–31% for this (PoT) model.")
        self.assertEqual(listen.make_chunk(s).text,"From eight to thirty-one percent for this (P O T) model.")
        self.assertIsNone(deep.pronunciation("1998-2001"))

    def test_never_lose_base_or_skip_middle(self):
        p=dict(text="This is the first sentence.",src=1,offset=0)
        a=dict(text="The test worked.",src=2,offset=0)
        b=dict(text="We know why.",src=2,offset=19)
        short=dict(fingerprint="base",groups=[dict(items=[p])])
        plan=dict(base="base",contexts={"2":dict(text="The test worked. X We know why.")},
                  groups=[dict(items=[p]),dict(extra=True,items=[a,b])])
        with self.assertRaises(ValueError):
            deep.validate(plan,short)
        plan["groups"]=plan["groups"][1:]
        with self.assertRaises(ValueError):
            deep.validate(plan,short)

    def test_reading_context_and_idempotence(self):
        prefix="Our study includes four independent samples from different locations."
        main="These samples show an increase in the number of visits."
        suffix="However, the smallest group showed no improvement in December."
        paras=[dict(text=" ".join([prefix,main,suffix]))]
        report=dict(blocks=[dict(title="Study",kind="body",ids=[0],
                    points=[dict(text=main,status="excerpt",extract=0)])])
        reading_context.attach(report,paras)
        p=report["blocks"][0]["points"][0]
        self.assertEqual(p["around"],dict(before=prefix,after=suffix))
        first=copy.deepcopy(report)
        reading_context.attach(report,paras)
        self.assertEqual(report,first)
        self.assertEqual(p["text"],main)

    def test_unexplained_radical_is_not_reconstructed(self):
        text="We divide the total by √ n and report the arithmetic result."
        b=dict(ids=[0])
        self.assertIsNone(reading_context.root_explanation(b,[dict(text="We have many examples in our training set. "+text)]))
        full="The training set consists of n examples selected at random. "+text
        self.assertEqual(reading_context.root_explanation(b,[dict(text=full)])["text"],full)


@unittest.skipUnless((listen.ROOT/"deep.json").is_file(),"No local deep edition")
class Library(unittest.TestCase):
    def test_quotes_breaks_and_cues(self):
        index=read_json(listen.ROOT/"deep.json")
        for r in read_json(listen.ROOT/"media.json"):
            key=r["id"]
            with self.subTest(key=key):
                folder=listen.ROOT/key
                plan=read_json(folder/"deep.json")
                self.assertEqual(plan["audio"],index[key]["audio"])
                deep.validate(plan,read_json(folder/"listen.json"))
                listen.verify(plan)
                self.assertEqual(plan["fingerprint"],listen.signature(r,True))
                self.assertNotEqual(plan["fingerprint"],plan["base"])
                for s in listen.sentences(plan):
                    self.assertEqual(listen.make_chunk(s).text,s["spoken"])
                    self.assertFalse(set(s["qc"]["flags"]) & {"unaligned","repeat","ending"})
                for g,cue in zip(plan["groups"],index[key]["recall"],strict=True):
                    if cue:
                        j,a,b=cue
                        text=g["items"][j]["text"]
                        self.assertTrue(0<a<b<=len(text))
                        self.assertEqual([w[0].lower() for w in recall.TOKEN.finditer(text)].count(text[a:b].lower()),1)
                    if g.get("extra"):
                        self.assertFalse(any(deep.CORRUPT.search(s["text"]) for s in g["items"]))

    def test_wide_context_is_literal(self):
        for filename in ("summary.json","summary.local.json"):
            for path in listen.ROOT.glob("*/"+filename):
                doc=read_json(path)
                source=read_json(path.parent/"extract.json")
                _,paras=summarize.document_text(source["title"],summarize.source_paragraphs(source))
                for block in doc["coverage"]["blocks"]:
                    for p in block.get("points",[]):
                        if not (p.get("around") or p.get("contextOnly")):
                            continue
                        raw=paras[p["extract"]]["text"]
                        loc=p["offset"]
                        self.assertEqual(raw[loc:loc+len(p["text"])],p["text"])
                        around=p.get("around",{})
                        self.assertTrue(raw[:loc].rstrip().endswith(around.get("before","")))
                        self.assertTrue(raw[loc+len(p["text"]):].lstrip().startswith(around.get("after","")))


if __name__=="__main__":
    unittest.main()
