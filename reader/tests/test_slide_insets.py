import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import read_json, write_json
from narrative_video import track_entry
from slide_insets import notation, align_steps, design, valid, timed_nodes, ICONS, KINDS
from slide_drawing import frame


def sample():
    return dict(
        title="Bellek işlemleri",
        kind="flow",
        a=dict(label="Girdi", icon="tokens"),
        b=dict(label="SiLU kapısı", icon="gate"),
        c=dict(label="Bellek", icon="matrix"),
        hit=[0, 1],
    )


class Insets(unittest.TestCase):
    def test_group_only_unmatched_and_repeat(self):
        with TemporaryDirectory() as folder:
            work = Path(folder)
            write_json(work / "parts.json", [[1, "Başlık"]])
            path = work / "focus-review/page-0000.json"
            fixed = [0, 0, "Bir", 0, dict(lines=[0])]
            write_json(
                path,
                [
                    dict(
                        review=[
                            fixed,
                            [0, 4, "iki", -1, -1],
                            [0, 8, "üç", -1, -1],
                            fixed,
                        ]
                    )
                ],
            )
            plan = [[dict(speech="Bir iki üç.", focus_lines=[0])]]
            with (
                patch("slide_motion.plan_motion", return_value={}),
                patch("slide_insets.layout", return_value=[]),
                patch("slide_insets.writer_identity", return_value="test"),
                patch("slide_lecture.model_capacity", return_value=8192),
                patch("slide_insets.refine", return_value=sample()),
                patch("slide_insets.ground", return_value=sample()) as gen,
            ):
                for _ in range(2):
                    design(work, None, plan)
                    a, b, c, d = read_json(path)[0]["review"]
                    self.assertEqual((a, d), (fixed, fixed))
                    self.assertEqual([b[4]["step"], c[4]["step"]], [0, 1])
                    self.assertEqual(len(b), 5)
                self.assertEqual(gen.call_count, 2)

    def test_invalid(self):
        self.assertTrue(valid(sample(), 2))
        for changes in [
            dict(hit=[3, 0]),
            dict(hit=[True, 0]),
            dict(hit=[]),
            dict(kind="exec"),
            dict(title="x" * 56),
            dict(a=sample()["b"]),
        ]:
            self.assertFalse(valid({**sample(), **changes}, 2))

    def test_acoustic_switch(self):
        cue = dict(text="Girdi SiLU kapısı", offset=6, fraction=0.2)
        words = [
            dict(offset=6, start=2),
            dict(offset=12, start=5),
            dict(offset=18, start=6),
        ]
        entries = [
            track_entry(at, value)
            for at, _, value in timed_nodes(
                cue, dict(scene=sample(), step=0), words, 10
            )
        ]
        self.assertEqual(
            [(e["fraction"], e["highlight"]) for e in entries],
            [(0.2, "Girdi"), (0.5, "SiLU kapısı")],
        )
        self.assertEqual(track_entry(0.2, "A"), dict(fraction=0.2, focus="A"))

    def test_continuation_respects_new_target(self):
        scene = sample()
        scene["hit"] = [0, 0, 2]
        align_steps(
            scene,
            [
                "Girdi SiLU kapısından geçer,",
                "sayıları düzenler,",
                "ardından kaydedilir.",
            ],
        )
        self.assertEqual(scene["hit"], [0, 1, 2])

    def test_mathematical_values(self):
        self.assertEqual(notation("Puan eksi sonsuz"), "−∞")
        self.assertEqual(notation("Pay sıfır"), "0")
        self.assertEqual(notation("Puan 0,09"), "0,09")
        self.assertEqual(notation("Sürüm 2.1"), "")
        self.assertEqual(notation("2 veya 3"), "")

    def test_render(self):
        for i, icon in enumerate(ICONS):
            scene = sample()
            scene["kind"] = KINDS[i % 4]
            scene["a"] = dict(label="A", icon=icon)
            value = dict(scene=scene, step=0)
            image = frame(640, 1, value, 0.45, i % 2)
            self.assertEqual(image.size, (640, 360))
            self.assertNotEqual(
                image.tobytes(), frame(640, 1, value, 0.8, i % 2).tobytes()
            )
