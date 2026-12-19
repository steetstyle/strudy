"""Deterministic tests for the stop condition, source checks and book order."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import topic_summary as ts
import topics
import book_summary as book
import listen
import second_pass
import source_repair
import pronunciation


class Ranker:
    def encode(self,texts):
        return np.tile([1.,0.],(len(texts),1))

    def scores(self,pairs):
        return np.zeros(len(pairs))

    def entailment(self,pairs):
        return np.zeros(len(pairs))


def trial(total=5):
    texts=[f"Readers in group {n} recalled several more details when they were allowed to pause between paragraphs."
           for n in range(total)]
    paras=[dict(text=t) for t in texts]+[dict(text="Speaking of Reading"),
           dict(text="The last line of a classroom exercise is an unrelated example for the reader.")]
    blocks=[dict(title="Reading",kind="body",ids=list(range(len(paras))))]
    notes=dict(paras=[[dict(page=i)] for i in range(len(paras))],coverage=dict(blocks=blocks))
    groups,audit=ts.summarize("Recall",blocks,paras,False,Ranker())
    contexts={str(i):dict(text=p["text"],parts=notes["paras"][i]) for i,p in enumerate(paras)}
    return dict(kind="book",groups=groups,audit=audit,contexts=contexts),paras,notes


class TopicTests(unittest.TestCase):
    def test_independent_pass_rejects_missing_qualifications(self):
        plan,paras,notes=trial(6)
        s=plan["groups"][0]["items"][2]
        old=s["text"]
        text="The effect is smaller and does not apply to participants working without breaks."
        paras[s["src"]]["text"]=text
        # Rebuild from the edited source, without any previously selected points.
        blocks=notes["coverage"]["blocks"]
        groups,audit=ts.summarize("Recall",blocks,paras,False,Ranker())
        plan.update(groups=groups,audit=audit)
        plan["contexts"][str(s["src"])]["text"]=text
        self.assertNotEqual(text,old)
        self.assertTrue(any(x["reason"]=="qualification" for x in audit["rescan"]["probes"]))
        topics.verify_text(plan,paras,notes)
        audit["rescan"]["probes"].clear()
        with self.assertRaises(ValueError):
            topics.verify_text(plan,paras,notes)

    def test_brief_needs_approved_source_and_preserved_span(self):
        plan,paras,notes=trial(5)
        orig=paras[1]["text"]
        brief=orig.replace("several more","additional")
        blocks=notes["coverage"]["blocks"]
        point=dict(src=[1],extract=1,status="excerpt",text=orig,offset=0,brief=brief,nli=.99)
        blocks[0]["points"]=[point]
        groups,audit=ts.summarize("Recall",blocks,paras,False,Ranker())
        plan.update(groups=groups,audit=audit)
        item=next(s for s in listen.sentences(plan) if s["src"]==1)
        self.assertEqual(item["text"],orig)
        self.assertIn("additional",listen.make_chunk(item).text)
        topics.verify_text(plan,paras,notes)
        point["nli"]=.80
        with self.assertRaises(ValueError):
            topics.verify_text(plan,paras,notes)

    def test_reading_repairs_require_unique_word_in_source(self):
        t="There was a con37;badnection between these events."
        self.assertEqual(source_repair.substitutions(t,set()),{})
        self.assertEqual(source_repair.substitutions(t,{"connection","conection"}),{})
        changes=source_repair.substitutions(t,{"connection"})
        self.assertIn("a connection",source_repair.corrected(t,changes))
        self.assertEqual(source_repair.corrected("No defect.",changes),"No defect.")

    def test_phonetic_hints_are_not_read_back_as_reference_text(self):
        item=dict(text="They spell it kitab-ı in this sentence.",src=1,offset=0,trPhones=True)
        c=listen.make_chunk(item)
        self.assertIn("kitab-ı",c.text)
        self.assertNotIn("[",c.text)
        self.assertIn("ɯ",c.synthesis)
        self.assertNotEqual(listen.audio_path(c,0),listen.audio_path(listen.make_chunk(dict(item,trPhones=False)),0))
        self.assertEqual(pronunciation.marked("No markup here."),"No markup here.")

    def test_different_values_are_read_together(self):
        primary="The result was 51.5 points on the entire evaluation."
        alt="The result was 52.1 points on the entire evaluation."
        paragraphs=[dict(text=primary),dict(text=alt),dict(text="We finish with an overview of our findings.")]
        point=dict(extract=1,src=[0,1],status="conflict",comparison=True,
                   text="This study reports two values, 51.5 and 52.1 points.",
                   evidence=[dict(src=0,quote=primary),dict(src=1,quote=alt)])
        blocks=[dict(kind="body",title="Results",points=[point],ids=[0,1,2])]
        last=ts.Sentence(0,2,0,paragraphs[2]["text"],False,False)
        def candidates():
            return second_pass.evidence_map(blocks,paragraphs,True,last,ts.lines,ts.DIALOGUE)
        self.assertEqual(candidates()[1,0,len(alt)].refs,(0,1))
        paragraphs[0]["text"]="This row has changed."
        self.assertFalse(candidates())

    def test_content_governs_length_and_termination(self):
        small,_,_=trial(6)
        large,paras,notes=trial(90)
        a=large["audit"]
        self.assertGreater(a["words"],1000)
        self.assertLess(small["audit"]["words"],a["words"])
        self.assertEqual(a["closing"][0],89)
        self.assertGreater(a["uncovered"][0],0)
        self.assertEqual(a["uncovered"][-1],0)
        self.assertEqual(topics.verify_text(large,paras,notes),90)

    def test_bad_source_missing_proof_or_forged_ending_fails(self):
        plan,paras,notes=trial()
        topics.verify_text(plan,paras,notes)
        for change in ("context","cut","trace","goal","text"):
            altered=deepcopy(plan)
            items=altered["groups"][-1]["items"]
            if change=="context":
                altered["contexts"]["0"]["parts"][0]["page"]=99
            elif change=="cut":
                items.pop()
                altered["audit"]["words"]=sum(len(s["text"].split()) for s in items)
                altered["audit"]["closing"][0]-=1
            elif change=="trace":
                altered["audit"]["uncovered"][-1]=1
            elif change=="goal":
                altered["audit"]["goals"].pop(1)
            else:
                items[1]["text"]=items[1]["text"].replace("pause","sleep")
            with self.subTest(change=change),self.assertRaises(ValueError):
                topics.verify_text(altered,paras,notes)

    def test_qualified_conclusion_precedes_exercises(self):
        a="Participants remembered more of the story in a quiet room."
        b="However, this advantage disappeared when the passage was unfamiliar."
        paras=[dict(text=a+" "+b)]
        pool=[ts.Sentence(0,0,0,a,False,False),ts.Sentence(0,0,len(a)+1,b,False,False)]
        self.assertEqual(ts.context(pool,0,paras),{0,1})
        self.assertEqual(ts.context(pool,1,paras,True),{0,1})
        pool.append(ts.Sentence(1,1,0,"Supporting information appears in the supplementary material.",False,False))
        self.assertEqual(ts.ending(pool,[dict(title="5 Conclusion"),dict(title="Appendix")],True),1)

    def test_near_duplicate_requires_support_and_preserved_numbers(self):
        a="We found a benefit after 14 days of rest."
        b="The benefit from rest could be observed after 14 days."
        pool=[ts.Sentence(0,i,0,t,False,False) for i,t in enumerate([a,a,b,b.replace("14","12")])]
        targets={0:"section",1:"topic",2:"topic",3:"evidence"}
        vec=Ranker().encode(pool)
        self.assertEqual(ts.supported_pairs(targets,pool,vec,Ranker()),{1:{0:1.0}})
        model=Ranker()
        model.entailment=lambda pairs:[.99]*len(pairs)
        approved=ts.supported_pairs(targets,pool,vec,model)
        self.assertIn(2,approved)
        self.assertNotIn(3,approved)

    def test_timeline_keeps_every_chapter(self):
        outline=dict(title="Test",chapters=[dict(id=k,label=k) for k in ["start","end"]],extras=[])
        plans=[dict(id=k,edition="topics",duration=d,audit=dict(words=12,sections=1),
                    fingerprint=k,audio=k+".m4a") for k,d in [("start",7.125),("end",5.5)]]
        sizes=[book.SR,2*book.SR]
        timeline=book.timeline(outline,plans,sizes)
        a,b=timeline["chapters"]
        self.assertAlmostEqual(b["start"]-a["end"],book.PAUSE)
        self.assertAlmostEqual(b["content"]-b["start"],2+book.INTRO_GAP)
        self.assertEqual(b["end"],timeline["duration"])
        self.assertEqual(timeline["words"],24)
        for bad in [plans[:1],plans[::-1]]:
            with self.assertRaises(ValueError):
                book.timeline(outline,bad,sizes)


if __name__=="__main__":
    unittest.main()
