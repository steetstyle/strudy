"""Offline tests. Run from the project root with the main venv."""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import evidence
import quality
from common import PROJECT, read_json
from summarize import document_text, source_paragraphs, parse_sections, summary_words
from textprep import spoken_form

UPDATED = PROJECT / "output" / "updated"


class Speech(unittest.TestCase):
    def test_scientific_notation(self):
        for written, spoken in [
            ("10⁻⁹", "ten to the power minus nine"), ("10^−9", "ten to the power minus nine"),
            ("512²", "five hundred twelve squared"), ("¼", "one quarter"), ("−9", "minus nine"),
            ("1e-4", "one times ten to the power minus four"), ("p<0.05", "p less than zero point zero five"),
            ("3.5", "three point five"), ("90.29%", "ninety point two nine percent"),
            ("41.0", "forty-one point zero")]:
            with self.subTest(written=written):
                self.assertEqual(spoken_form(written), spoken)

    def test_actual_cer(self):
        self.assertEqual(quality.distance("kitten","sitting"), 3)
        self.assertEqual(quality.distance("AAA",""),3)
        q = quality.recognition("ABCD","AB")
        self.assertEqual(q["cer"],.5)
        self.assertNotEqual(q["cer"],q["sequence_error"])
        self.assertEqual(quality.recognition("FOUR HOURS","FIVE DAYS")["flags"], ["numbers","units"])
        self.assertIn("repeat",quality.recognition("SOME TEXT","A B C D A B C D")["flags"])

    def test_pauses_require_real_silence(self):
        wav = np.ones(build.OUT_SR,dtype=np.float32) * .2
        meta = (SimpleNamespace(tokens=[("ONE",0),("TWO",1)]),[(0,.48),(.52,.8)],[{"sent":0},{"sent":1}])
        steady, times = build.sentence_pauses(wav,*meta)
        np.testing.assert_array_equal(steady,wav)
        wav[int(build.OUT_SR*.48):int(build.OUT_SR*.52)]=0
        changed, after = build.sentence_pauses(wav,*meta)
        self.assertGreater(len(changed),len(wav))
        self.assertAlmostEqual(after[1][0]-times[1][0],(len(changed)-len(wav))/build.OUT_SR,places=4)
        self.assertEqual(after[0],times[0])

    def test_aac_after_decoding(self):
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"test.wav", Path(folder)/"out.m4a"
            sf.write(src,.04*np.sin(np.arange(48000)*2*np.pi*330/24000),24000)
            stats = quality.encode(src,dst)
            check = quality.measure(dst)
            self.assertLessEqual(check["dBTP"],quality.PEAK_DBTP)
            self.assertAlmostEqual(check["LUFS"],quality.TARGET_LUFS,delta=.3)
            self.assertEqual(check["LUFS"],stats["LUFS"])


class Evidence(unittest.TestCase):
    def test_citations_are_not_narrated(self):
        secs = parse_sections("## Results\n[P2,P1] A small example. [P3] Another result.")
        self.assertEqual([s["hints"] for s in secs[0]["sentences"]],[[1,0],[2]])
        w = summary_words({"sections":secs,"title":"Example"})
        self.assertNotIn("[P"," ".join(x["t"] for x in w))

    def test_unsupported_number(self):
        secs = parse_sections("[P9] The model required 120 hours.")
        evidence.link(secs,[{"text":"The model required 12 hours."}],None)
        s=secs[0]["sentences"][0]
        self.assertEqual((s["status"],s["missing_numbers"]),("review",["120"]))
        self.assertFalse(evidence.questions(secs))
        with self.assertRaises(ValueError):
            evidence.link(parse_sections("[P9] Result."),[{"text":"One"}],None,reviewed=True)

    def test_conflict_requires_matched_task(self):
        paras = [{"text":f"WMT 2014 English-to-{lang} got a BLEU score of {score}."}
                 for lang,score in (("French","41.8"),("German","28.4"),("French","41.0"))]
        secs=parse_sections("[P1] English-to-French got 41.8 BLEU.")
        evidence.link(secs,paras,None)
        s=secs[0]["sentences"][0]
        self.assertEqual(s["status"],"conflict")
        self.assertEqual(s["conflicts"][0]["values"],{"41.8":0,"41.0":2})
        self.assertFalse(evidence.questions(secs))

    def test_no_invented_extract(self):
        secs = [{"title":"","sentences":[{"text":"Invented.","extract":0}]}]
        with self.assertRaises(ValueError):
            evidence.link(secs,[{"text":"Source."}],None)


@unittest.skipUnless((UPDATED/"library.json").exists(),"Build the optional local library first")
class Library(unittest.TestCase):
    def test_paper_examples(self):
        def data(doc):
            return read_json(UPDATED/doc/"extract.json")
        a,b=data("p03_vaswani2017"),data("p04_bayram2025")
        self.assertIn("10^−9",[w["t"] for w in a["pages"][6]["words"] if w["speak"]])
        for doc,no,target,table in [(a,8,"23.75","2"),(a,8,"41.8","2"),(b,7,"2.91","1"),(b,7,"90.29%","2")]:
            self.assertTrue(any(w["t"]==target and w.get("table_id")==table and not w["speak"]
                                for w in doc["pages"][no-1]["words"]))
        for doc,phrase in [(a,"3.5 days"),(a,"Table 2 | Transformer (big) 28.4 41.8"),(b,"kitaplarımızdan")]:
            self.assertIn(phrase,document_text("",source_paragraphs(doc))[0])

    def test_sources_and_questions(self):
        for doc,meta in read_json(UPDATED/"library.json").items():
            if not meta.get("summary"):
                continue
            with self.subTest(doc=doc):
                d = read_json(UPDATED/doc/"summary.json")
                data = read_json(UPDATED/doc/"extract.json")
                _,paras = document_text("",source_paragraphs(data))
                self.assertEqual(len(d["paras"]),len(paras))
                self.assertTrue(d["questions"])
                self.assertLessEqual(d["words"],int(1.15*d["target_words"]))
                for sec in d["sections"]:
                    for s in sec["sentences"]:
                        self.assertTrue(s["src"])
                        self.assertEqual([e["src"] for e in s["evidence"]],s["src"])
                        for e in s["evidence"]:
                            self.assertIn(e["quote"],paras[e["src"]]["text"])
                            self.assertTrue(d["paras"][e["src"]])
                        if s.get("extract") is not None:
                            self.assertIn(s["text"],paras[s["extract"]]["text"])
                for q in d["questions"]:
                    self.assertIn(q["prompt"].replace("____",q["answer"]),paras[q["src"]]["text"])
                if doc=="p03_vaswani2017":
                    hits=[s for sec in d["sections"] for s in sec["sentences"] if s["status"]=="conflict"]
                    if d.get("method") == "local-excerpts":
                        # The narrated excerpts exclude disputed scores. The expanded
                        # comparison must link both claims and the original table.
                        self.assertEqual(hits, [])
                        hits = [p for block in d["coverage"]["blocks"] for p in block.get("points", [])
                                if p.get("comparison") and p["status"] == "conflict"]
                        self.assertEqual(len(hits), 1)
                        refs = hits[0]["evidence"]
                        self.assertEqual(len({e["src"] for e in refs}), 3)
                        for ref in refs:
                            self.assertIn(ref["quote"], paras[ref["src"]]["text"])
                        self.assertTrue(any(e["quote"].startswith("Table 2 | Transformer (big)")
                                            and "41.8" in e["quote"] for e in refs))
                        scores = [e for e in refs if "English-to-French" in e["quote"]]
                        self.assertEqual(len(scores), 2)
                        for value in ("41.0", "41.8"):
                            self.assertEqual(sum(value in evidence.numbers(e["quote"]) for e in scores), 1)
                    self.assertEqual(len(hits),1)
                    self.assertTrue({"41.0","41.8"} <= evidence.numbers(hits[0]["text"]))

    def test_revised_audio(self):
        folder=UPDATED/"p03_vaswani2017"
        if not (folder/"book.json").exists():
            self.skipTest("Narration not built")
        b,d=read_json(folder/"book.json"),read_json(folder/"summary.json")
        self.assertEqual(b["fp"],d["book_fp"])
        self.assertEqual((b["engine"],b["voice"]),(d["engine"],d["voice"]))
        for doc in (b,d):
            self.assertLessEqual(doc["loudness"]["dBTP"],quality.PEAK_DBTP)
            self.assertTrue((folder/doc["audio"]).is_file())
        for rows,doc in [(read_json(folder/"qc.json"),b),(d["qc"],d)]:
            self.assertEqual(rows[0]["start"],0)
            self.assertEqual(rows[-1]["end"],doc["duration"])
            self.assertTrue(all(r["start"]<r["end"] for r in rows))
            self.assertTrue(all(x["end"]<=y["start"] for x,y in zip(rows,rows[1:])))
        times=[w["s"] for sec in d["sections"] for s in sec["sentences"] for w in s["words"]]
        self.assertEqual(times,sorted(times))
        self.assertLessEqual(times[-1],d["duration"])
        for page in b["pages"]:
            for w in page["words"]:
                self.assertTrue(0<=w["s"]<=w["e"]<=b["duration"]+.05)


if __name__ == "__main__":
    unittest.main()
