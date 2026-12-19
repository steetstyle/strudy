"""Check local-only editions, playback timing and video timelines."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import PROJECT,read_json,write_json
import media
from fast_video import frames
from video import cuts_of, highlight, WORD, WORD_EDGE
from PIL import Image, ImageDraw
from unittest.mock import patch
import produce
import local_summary
from types import SimpleNamespace
import numpy as np

UPDATED=PROJECT/"output"/"updated"


class Production(unittest.TestCase):
    def test_tiny_pdf_glyph_highlight(self):
        image = Image.new("RGBA", (32,32))
        draw = ImageDraw.Draw(image)
        # The underscore on page 6 in Zhang et al. is below the corner diameter.
        highlight(draw, (4.914, 8.091, 11.698, 13.9122), 3, fill=WORD, outline=WORD_EDGE, width=2)
        self.assertIsNotNone(image.getbbox())
        self.assertEqual(image.getpixel((8,11)), WORD)

    def test_late_narration_refreshes_only_the_automatic_track(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(media, "ROOT", Path(tmp)):
            path = Path(tmp) / "updated" / "test"
            summary = dict(paras=[[dict(page=0,boxes=[[0,0,1,1]])]],para_t0=[None])
            write_json(path / "summary.local.json", summary)
            write_json(path / "summary.json", summary)
            write_json(path / "book.json", dict(fp="voice1", pages=[
                dict(words=[dict(x0=.1,x1=.2,y0=.1,y1=.2,s=5.2)])]))
            produce.link_recordings([dict(id="test", audio="updated/test/audio.m4a",
                                          summaryAudio="updated/test/summary.local.m4a")])
            synced = read_json(path / "summary.local.json")
            self.assertEqual(synced["para_t0"], [5.2])
            self.assertEqual(synced["book_fp"], "voice1")
            self.assertEqual(read_json(path / "summary.json"), summary)

    def test_placeholder_is_not_a_playable_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"empty.mp4"
            self.assertFalse(media.playable(path,10,video=True))
            path.touch()
            self.assertFalse(media.playable(path,10,video=True))
            path.write_bytes(b"not an MP4")
            self.assertFalse(media.playable(path,10,video=True))

    def test_video_removes_only_configured_intervals(self):
        def word(t):
            return dict(x0=.3,x1=.5,y0=.4,y1=.5,line=1,s=t,e=t+.22)
        doc=dict(pages=[dict(words=[word(0),word(1.2),word(2.4),word(3.2)])],
                 asides=[dict(type="cite",s=1,e=2),dict(type="fn",s=2.4,e=2.6)])
        cuts=cuts_of(doc)
        layout=SimpleNamespace(cam_for=lambda _:0)
        sequence=list(frames(doc,layout,cuts,3))
        self.assertEqual((sequence[0][0],sequence[-1][0]),(0,75))
        self.assertLess(len(sequence),76)
        self.assertEqual({w["s"] for _,_,w,_,_ in sequence if w}, {0,2.4,3.2})
        self.assertEqual([f for f,_,w,_,_ in sequence if w and w["s"]==2.4][0],35)

    def test_reaudit_removes_obsolete_links(self):
        report=dict(blocks=[dict(kind="body", ids=[0], points=[
            dict(text="Source evidence.",extract=0,match="exact",sentence=33)])])
        fake=SimpleNamespace(encode=lambda rows:np.ones((len(rows),1)))
        local_summary.audit(report, [dict(sentences=[dict(text="Different text.",src=[1])])],fake)
        p=report["blocks"][0]["points"][0]
        self.assertEqual(p["match"],"missing")
        self.assertNotIn("sentence",p)

    @unittest.skipUnless((UPDATED/"media.json").is_file(),"No media index")
    def test_published_local_tracks(self):
        for entry in read_json(UPDATED/"media.json"):
            if not entry["local"]:
                continue
            with self.subTest(key=entry["id"]):
                folder=UPDATED/entry["id"]
                path=folder/"summary.local.json"
                if path.exists():
                    edited=read_json(folder/"summary.json")
                    self.assertEqual(edited["coverage"]["input"],read_json(path)["source_fp"])
                    self.assertNotEqual(edited.get("audio"),"summary.local.m4a")
                else:
                    path=folder/"summary.json"
                data=read_json(path)
                self.assertEqual(data["method"],"local-excerpts")
                self.assertTrue(data["coverage"]["writer_id"])
                self.assertTrue(data["coverage"]["verifier"])
                if "summaryAudio" not in entry:
                    continue
                self.assertEqual((folder/data["audio"]).resolve(),
                                 (media.ROOT/entry["summaryAudio"]).resolve())
                self.assertTrue(media.playable(folder/data["audio"],data["duration"]))
                words=[w for sec in data["sections"] for sent in sec["sentences"] for w in sent["words"]]
                starts=[w["s"] for w in words]
                self.assertEqual(starts,sorted(starts))
                self.assertTrue(all(0<=w["s"]<=w["e"]<=data["duration"]+.01 for w in words))
                self.assertEqual(data["qc"][-1]["end"],data["duration"])


if __name__=="__main__":
    unittest.main()
