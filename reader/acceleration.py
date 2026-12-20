"""Choose local accelerators without importing torch or PyAV at startup."""
import os
import sys
from functools import lru_cache


def torch_device(torch, requested=None):
    if requested == "cpu" or os.getenv("STRUDY_CPU") == "1":
        return "cpu"
    if requested not in (None, "cuda"):
        return requested
    if torch.cuda.is_available():
        return "cuda"
    if sys.platform == "darwin" and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


@lru_cache
def apple_video_available():
    if sys.platform != "darwin":
        return False
    import av
    try:
        codec = av.CodecContext.create("h264_videotoolbox", "w")
        codec.width, codec.height, codec.pix_fmt = 720, 1080, "yuv420p"
        codec.bit_rate = 8_000_000
        from fractions import Fraction
        codec.time_base = Fraction(1, 30)
        codec.open()
        return True
    except (ValueError, RuntimeError, av.error.FFmpegError):
        return False


def video_encoder(hardware):
    if not hardware or os.getenv("STRUDY_CPU") == "1":
        return "libx264"
    if sys.platform == "darwin":
        return "h264_videotoolbox" if apple_video_available() else "libx264"
    from video import has_encoder
    import av
    return "h264_nvenc" if "h264_nvenc" in av.codecs_available and has_encoder("h264_nvenc") else "libx264"
