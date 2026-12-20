import os
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import acceleration as acc


@patch.dict(os.environ, {"STRUDY_CPU": "0"})
class AccelerationTests(unittest.TestCase):
    @patch.object(sys, "platform", "darwin")
    def test_mac(self):
        torch = Mock()
        torch.cuda.is_available.return_value = False
        torch.backends.mps.is_available.return_value = True
        self.assertEqual(acc.torch_device(torch), "mps")
        self.assertEqual(acc.torch_device(torch, "cuda"), "mps")
        self.assertEqual(acc.torch_device(torch, "cpu"), "cpu")
        torch.backends.mps.is_available.return_value = False
        self.assertEqual(acc.torch_device(torch), "cpu")

    def test_cuda_and_cpu_override(self):
        torch = Mock()
        torch.cuda.is_available.return_value = True
        self.assertEqual(acc.torch_device(torch), "cuda")
        with patch.dict(os.environ, {"STRUDY_CPU": "1"}):
            self.assertEqual(acc.torch_device(torch, "cuda"), "cpu")
            self.assertEqual(acc.video_encoder(True), "libx264")

    @patch.object(sys, "platform", "darwin")
    @patch.object(acc, "apple_video_available")
    def test_video(self, available):
        available.return_value = True
        self.assertEqual(acc.video_encoder(True), "h264_videotoolbox")
        self.assertEqual(acc.video_encoder(False), "libx264")
        available.return_value = False
        self.assertEqual(acc.video_encoder(True), "libx264")


class AlignmentTests(unittest.TestCase):
    def test_cpu_assembly_reads_mps_alignment(self):
        import tempfile
        from types import SimpleNamespace
        import build
        from assemble_library import CachedAligner

        with tempfile.TemporaryDirectory() as tmp, patch.object(build, "CACHE", Path(tmp)):
            path = Path(tmp) / "piece.wav"
            path.write_bytes(b"audio")
            path.with_name("piece_clean.wav").write_bytes(b"clean")
            chunk = SimpleNamespace(tokens=[("WORD", 0)])
            mps = Mock(device="mps", share_cache=True)
            mps.align.return_value = {"spans": [[0.0, 0.5]]}
            build.align_chunk(path, chunk, mps)
            result = build.align_chunk(path, chunk, CachedAligner())
            self.assertEqual(result["spans"], [[0.0, 0.5]])
