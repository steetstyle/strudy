"""Exercise local summarization without network requests or live model downloads."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import PROJECT, read_json
from extract_paper import discover_papers
import local_summary as ls
import refine
import evidence
import extract_paper
import summarize
from summarize import document_text, source_paragraphs

UPDATED = PROJECT / "output" / "updated"


class SameVector:
    """Adversarially high similarity even for unrelated claims."""
    def encode(self, texts):
        return np.ones((len(texts), 1))

    def scores(self, pairs):
        return [0] * len(pairs)

    def entailment(self, pairs):
        return [0.01] * len(pairs)


class LocalSummary(unittest.TestCase):
    def test_watch_waits_for_a_stable_file_and_runs_once(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            paper = folder / "New paper.pdf"
            steps = iter(["start", "copying", "stable", "done"])
            def tick(_):
                phase = next(steps)
                if phase == "start":
                    paper.write_bytes(b"initial")
                elif phase == "copying":
                    paper.write_bytes(b"longer contents")
                elif phase == "stable":
                    generate.assert_not_called()
                else:
                    raise KeyboardInterrupt
            with patch.multiple(extract_paper, SOURCES=folder, CATALOG=[], PAPERS=[], PAPER_FILES={}), \
                    patch.multiple(summarize, OUTPUT=folder, time=Mock(sleep=tick)), \
                    patch.object(ls, "Ranker"), patch.object(ls, "generate") as generate:
                summarize.watch_papers(None)
                generate.assert_called_once()

    def test_new_papers_have_stable_ids(self):
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            for title in ["known.pdf", "Bir çalışma #3 & 4.pdf"]:
                (folder / title).touch()
            catalog = [("known", "Edited title")]
            papers, files = discover_papers(folder, catalog)
            self.assertEqual(papers[0], catalog[0])
            self.assertEqual(len(papers), 2)
            key = papers[1][0]
            self.assertRegex(key, "^paper_[0-9a-f]{16}$")
            self.assertEqual(files[key].name, "Bir çalışma #3 & 4.pdf")
            self.assertEqual((papers, files), discover_papers(folder, catalog))

    def test_rewrite_must_preserve_quantity_and_qualifications(self):
        quote = "The method may not improve accuracy by more than 12%."
        self.assertTrue(ls.valid_rewrite(quote, quote, 1))
        for before, after in [("12%", "13%"), ("12%", "12"), ("not ", ""), ("may ", ""),
                              ("more", "less")]:
            self.assertFalse(ls.valid_rewrite(quote, quote.replace(before, after), 1))
        self.assertFalse(ls.valid_rewrite(quote, quote, .1))
        generic = "The researchers evaluated the performance of several systems."
        detailed = generic[:-1] + " using customer feedback, support tickets and recorded phone calls."
        self.assertFalse(ls.valid_rewrite(detailed, generic, .99))

    def test_complementary_definitions_survive_similarity_deduplication(self):
        texts = ["Phase 1 involves planning and identifying the right resources.",
                 "Phase 2 involves running and reviewing the final experiment."]
        candidates = [(i, {}, t) for i,t in enumerate(texts)]
        self.assertEqual(ls.complementary_points(candidates, 0, 2, [1]), [0])

    def test_remote_writers_receive_no_excerpts(self):
        for name, info in [("model:cloud", {}), ("test", {"remote_host": "example"}),
                           ("test", {"remote_model": "remote"})]:
            with patch.object(ls, "local_post", return_value=info) as call:
                with self.assertRaises(ValueError):
                    ls.writer_identity(name)
                call.assert_called_once_with("show", {"model": name})

    def test_low_entailment_keeps_verbatim(self):
        source = "The first model reduced error rates by 12%."
        point = dict(primary=True, text=source)
        response = dict(question="Which model reduced error rates?", answer=source)
        with patch.object(ls, "writer_identity", return_value="a"), patch.object(ls, "write_point", return_value=response):
            ls.enrich([dict(kind="body", points=[point])], SameVector(), "local")
        self.assertNotIn("brief", point)
        self.assertEqual(point["text"], source)
        self.assertEqual(point["question"], response["question"])

    def test_offline_fallback_needs_no_existing_summary(self):
        source = "We found that the second model improved accuracy by 12%."
        data = dict(id="unseen", title="An experiment", sections=[dict(title="Results")])
        items = [dict(head="Results"), dict(text=source, page=0, keys=[[0, 2]])]
        paras = [items[1]]
        with patch.object(ls, "writer_identity", side_effect=OSError("offline")):
            report = ls.prepare(data, items, paras, SameVector(), "local")
        self.assertIsNone(report["writer"])
        secs = ls.short_sections(report["blocks"], 35, paras)
        self.assertEqual(secs[0]["sentences"][0]["text"], source)
        ls.audit(report, secs, SameVector())
        self.assertEqual(report["matches"], {"exact": 1})

    def test_same_embedding_alone_never_proves_support(self):
        text = "The original model reduced error rates by 12%."
        rows = [dict(text=text.replace("12%", "5%"), src=[0]), dict(text=text, src=[1]),
                dict(text=text, src=[0], status="review")]
        point = dict(text=text, extract=0)
        report = dict(blocks=[dict(kind="body", ids=[0], points=[point]),
                              dict(kind="appendix", ids=[], pages=[3])])
        ls.audit(report, [dict(sentences=rows)], SameVector())
        self.assertEqual(point["match"], "missing")
        self.assertEqual(report["blocks"][0]["short"], [0])
        self.assertEqual(report["stats"]["appendix"]["manual"], 1)
        self.assertEqual(report["stats"]["appendix"]["expanded"], 0)

    def test_short_track_never_invents_a_quote(self):
        bad = dict(primary=True, text="This sentence is absent from the source.", extract=0)
        block = dict(kind="body", title="Results", points=[bad])
        with self.assertRaises(ValueError):
            ls.short_sections([block], 100, [dict(text="The actual result.")])

    @unittest.skipUnless((UPDATED/"library.json").exists(), "No revised editions")
    def test_saved_source_locations_and_rewrites(self):
        for path in UPDATED.glob("*/summary.json"):
            summary = read_json(path)
            if "coverage" not in summary:
                continue
            with self.subTest(doc=summary["id"]):
                data = read_json(path.parent / "extract.json")
                _, paras = document_text("", source_paragraphs(data))
                report = summary["coverage"]
                refine.verify(report, paras)
                rows = [s for sec in summary["sections"] for s in sec["sentences"]]
                for b in report["blocks"]:
                    self.assertTrue(b["pages"])
                    self.assertTrue(all(0 <= i < len(data["pages"]) for i in b["pages"]))
                    for p in b.get("points", []):
                        if b["kind"] == "body":
                            self.assertIn(p["extract"], b["ids"])
                            if p.get("comparison"):
                                # Multi-source comparisons have no single verbatim source.
                                self.assertEqual(p["status"], "conflict")
                                self.assertGreaterEqual(len(set(p["src"])), 2)
                                self.assertEqual(set(p["src"]), {e["src"] for e in p["evidence"]})
                                for conflict in p["conflicts"]:
                                    for value, idx in conflict["values"].items():
                                        self.assertIn(value, evidence.numbers(p["text"]))
                                        self.assertTrue(any(e["src"]==idx and value in evidence.numbers(e["quote"])
                                                            for e in p["evidence"]))
                            else:
                                self.assertIn(p["text"], paras[p["extract"]]["text"])
                        else:
                            self.assertTrue(p["parts"])
                            for part in p["parts"]:
                                self.assertIn(part["page"], b["pages"])
                                self.assertTrue(part["boxes"])
                        if p["match"] == "exact":
                            self.assertEqual(p["text"], rows[p["sentence"]]["text"])
                        for e in p["evidence"]:
                            self.assertIn(e["quote"], paras[e["src"]]["text"])
                        if p.get("brief"):
                            self.assertGreaterEqual(p["nli"], .9)
                            if p.get("revision"):
                                # The expansion can include the adjoining qualification. Verify
                                # the full source span, numbers, and permitted wording exactly.
                                span=p["revision"]["quote"]
                                self.assertTrue(span.startswith(p["text"]))
                                self.assertIn(span, paras[p["extract"]]["text"])
                                self.assertEqual(evidence.numbers(span),evidence.numbers(p["brief"]))
                                self.assertEqual(refine.revision(p,paras),(span,p["brief"]))
                            else:
                                self.assertTrue(ls.valid_rewrite(p["text"], p["brief"], 1))
                        prior=p.get("revision",{}).get("previous",{}) or p.get("restored",{})
                        if prior.get("brief"):
                            self.assertGreaterEqual(prior["nli"],.9)
                            self.assertTrue(ls.valid_rewrite(p["text"],prior["brief"],1))
                        if p.get("question"):
                            self.assertEqual(p["status"], "excerpt")
                for stat in report["stats"].values():
                    self.assertEqual(stat["expanded"] + stat["manual"], stat["total"])


if __name__ == "__main__":
    unittest.main()
