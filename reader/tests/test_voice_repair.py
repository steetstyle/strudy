"""Regression cases for audio repair, independent of the library's evaluation set."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import delivery
import listen
import quality
import topics
import voice_repair as repair
from research import audio_evidence


def sentence(text, **fields):
    return dict(text=text, src=0, offset=0, expanded=True, reason="context",
                qc=dict(flags=[], sequence_error=0, attempt=0), **fields)


class VoiceRepair(unittest.TestCase):
    def test_decimal_and_currency_units_retain_values(self):
        s = sentence("System 2 costs 10¢ and takes 32.7ms/token.")
        old = deepcopy(s)
        c = listen.make_chunk(dict(s, delivery={"style":"explicit"}))
        self.assertIn("System number two", c.text)
        self.assertIn("ten cents", c.text)
        self.assertIn("thirty-two point seven thousandths of a second per token", c.text)
        self.assertEqual(s, old)
        self.assertEqual(len(c.words), len(s["text"].split()))
        ref = " ".join(t for t, _ in c.tokens)
        self.assertIn("numbers", quality.recognition(ref, ref.replace("TWO", "TOO"))["flags"])
        self.assertTrue(repair.missing_units(ref, ref.replace("THOUSANDTHS", "HUNDREDTHS")))
        self.assertFalse(repair.missing_units("TEN PERCENT", "TEN PER CENT"))

    def test_model_hint_never_enters_expected_words(self):
        s = sentence("The model uses three parameters.")
        c = listen.make_chunk(dict(s,delivery=dict(style="articulated")))
        self.assertIn("[parameters]", c.synthesis)
        self.assertEqual(c.text, s["text"])
        self.assertIn("PARAMETERS", [t for t, _ in c.tokens])
        self.assertNotIn("/", c.text)
        self.assertRaises(ValueError, listen.make_chunk, dict(s, delivery={"style":"replace"}))

    def test_parallel_example_requires_matching_arithmetic_and_evidence(self):
        s = sentence("Tennisbällen macht 12 Tennisbälle.")
        s["src"] = 1
        paras = [{"text": "3 Dosen von jeweils 4"}, {"text": s["text"]},
                 {"text":"3 cans of 4 tennis balls each is 12 tennis balls."}]
        proof = delivery.supported(s, paras)
        self.assertEqual(proof["refs"], [0, 2])
        c = listen.make_chunk(dict(s,delivery=dict(style="clear", support=proof)))
        self.assertIn("three cans of four tennis balls each make twelve tennis balls", c.text)
        paras[2]["text"] = paras[2]["text"].replace("12", "10")
        self.assertIsNone(delivery.supported(s, paras))

    def test_pdf_breaks_require_a_confirming_source(self):
        s = sentence("Temperature (a) ChatGPT (b) GPT-4 ment in accuracy, we observe an issue.")
        s["src"] = 2
        paras = [{"text":"Despite the large improve-"}, {"text":"0.14"}, {"text":s["text"]}]
        mode = dict(style="clear", support=delivery.supported(s,paras))
        c = listen.make_chunk(dict(s,delivery=mode))
        self.assertIn("G P T four. Despite the large improvement", c.text)
        paras[1]["text"] = "Another sentence."
        self.assertIsNone(delivery.supported(s,paras))
        s = sentence("The relati ces maker won between these variables and other variables.")
        paras = [{"text":s["text"]}]
        self.assertIsNone(delivery.supported(s, paras))
        paras.append({"text":"A relation between these variables and other variables."})
        self.assertEqual(delivery.supported(s, paras)["refs"], [1])

    def test_repair_signature_invalidates_original_and_changed_source(self):
        s = sentence("System 5 works.")
        p = dict(groups=[dict(items=[s])],fingerprint="base")
        self.assertTrue(topics.current(p,"base"))
        s["delivery"] = dict(style="clear")
        self.assertFalse(topics.current(p,"base"))
        p["fingerprint"] = topics.audio_signature(p,"base")
        self.assertTrue(topics.current(p,"base"))
        self.assertFalse(topics.current(p,"different"))
        s["qc"]["attempt"] = 2
        self.assertFalse(topics.current(p,"base"))

    def test_export_regression_triggers_retry_and_blocks_promotion(self):
        items = [sentence("System 2."), sentence("Table 4.")]
        plan = dict(groups=[dict(items=items)])
        def alert(i):
            return {"doc":dict(alerts=[dict(index=i,flags=["numbers"])])}
        with (patch.object(repair, "read_json", side_effect=[[{"id":"doc"}],plan,None]),
              patch.object(repair, "Aligner"), patch.object(audio_evidence, "release", return_value=alert(0)),
              patch.object(repair, "choose",return_value={"doc"}) as choose,
              patch.object(repair, "render"), patch.object(repair, "combine"),
              patch.object(audio_evidence, "review",return_value=alert(1)),
              patch.object(repair, "promote") as promote):
            repair.repair(cpu=True, rounds=2)
            self.assertEqual(choose.call_count,2)
            promote.assert_not_called()

    def test_unfinished_clip_always_blocks_publication(self):
        for reason in ("ending", "repeat"):
            with self.assertRaises(ValueError):
                audio_evidence.require_complete("doc", {"alerts":[dict(index=0,flags=[reason])]})
