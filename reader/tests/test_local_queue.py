"""Exercise the local watcher without contacting Ollama or starting GPU workers."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import local_queue as queue
import media
from common import read_json,write_json


class LocalQueue(unittest.TestCase):
    def test_original_tracks_are_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            key="paper_1"
            item=root/key
            for name in ("extract","summary","listen","deep"):
                write_json(item/(name+".json"),dict(audio="x",duration=12))
            with patch.object(queue,"ROOT",root),patch.object(media,"row",return_value={
                    field:True for field in media.REQUIRED}),patch.object(media,"playable",return_value=True):
                self.assertFalse((item/"book.json").exists())
                self.assertFalse(queue.complete(key))
                write_json(item/"topics.json",dict(audio="x",duration=12,fingerprint="a"))
                write_json(item/"topic-text.json",dict(fingerprint="b"))
                self.assertFalse(queue.complete(key))
                write_json(item/"topic-text.json",dict(fingerprint="a"))
                self.assertTrue(queue.complete(key))

    def test_release_rolls_back_if_index_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"output"
            live=root/"updated"
            stage=root/"trial"
            staged=stage/"output"/"updated"
            key="paper_2"
            for folder,value in [(live,"original"),(staged,"new")]:
                write_json(folder/"papers.json",[dict(id=key,label=value)])
                write_json(folder/key/"summary.json",dict(title=value))
            with patch.object(queue,"ROOT",live),patch.object(media,"ROOT",root), \
                    patch.object(queue,"refresh",side_effect=[OSError("retry"),None]):
                with self.assertRaises(OSError):
                    queue.promote(stage,key)
            self.assertEqual(read_json(live/key/"summary.json")["title"],"original")
            self.assertEqual(read_json(live/"papers.json")[0]["label"],"original")

    def test_bad_paper_does_not_block_next_or_publish_bad_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp)
            root=project/"output"/"updated"
            inputs=project/"sources"
            inputs.mkdir()
            (inputs/"A.pdf").write_bytes(b"incomplete")
            (inputs/"B.pdf").write_bytes(b"complete")
            with patch.multiple(queue,PROJECT=project,ROOT=root,STATE=root/"status.json",STOP=root/"stop"), \
                    patch.object(queue,"process",side_effect=[ValueError("unreadable"),dict(sentences=12)]) as build:
                with self.assertRaises(SystemExit):
                    queue.watch(once=True,interval=0)
                state=read_json(queue.STATE)
                self.assertEqual(build.call_count,2)
                self.assertEqual([v["name"] for v in state["errors"].values()],["A.pdf"])
                self.assertEqual([v["name"] for v in state["files"].values()],["B.pdf"])
                self.assertEqual(next(iter(state["files"].values()))["sha256"],hashlib.sha256(b"complete").hexdigest())

    def test_decision_numbers(self):
        import listen
        cue=listen.make_chunk(dict(src=0,offset=0,expanded=True,text="They chose A in decision i and D in decision ii."))
        self.assertIn("option A, in decision one",cue.text)
        self.assertIn("option D, in decision two.",cue.text)
