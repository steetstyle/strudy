"""Measure each continuous take once. Never chase individual syllables."""

import re
import subprocess

import numpy as np

from common import ffmpeg


def balanced_take(pcm, rate):
    report = subprocess.run(
        [
            ffmpeg(),
            "-hide_banner",
            "-nostats",
            "-f",
            "s16le",
            "-ar",
            str(rate),
            "-ac",
            "1",
            "-i",
            "-",
            "-af",
            "ebur128=peak=true:framelog=verbose",
            "-f",
            "null",
            "-",
        ],
        input=pcm,
        stderr=subprocess.PIPE,
        check=True,
    ).stderr.decode(errors="replace")
    level = re.search(r"\bI:\s*(-?[\d.]+) LUFS", report)
    peak = re.search(r"Peak:\s*(-?[\d.]+) dBFS", report)
    if not level or not peak or float(level[1]) <= -60:
        return pcm, None
    loudness, true_peak = float(level[1]), float(peak[1])
    # Leave headroom for AAC encoding. Cap boosts on unusually quiet recordings.
    gain = round(min(8.0, -21.0 - loudness, -2.0 - true_peak), 2)
    samples = np.frombuffer(pcm, dtype="<i2")
    output = np.rint(samples * 10 ** (gain / 20)).clip(-32768, 32767)
    return output.astype("<i2").tobytes(), dict(
        lufs=loudness, gainDb=gain, peakDb=true_peak
    )
