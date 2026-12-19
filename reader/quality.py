"""Separate recognition discrepancies, listening review flags and decoded loudness."""
from __future__ import annotations

import difflib
import math
import os
import re
import subprocess
from pathlib import Path

from common import ffmpeg

TARGET_LUFS = -20.0
PEAK_DBTP = -1.0
NUMBER_WORDS = set("""ZERO ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE THIRTEEN
FOURTEEN FIFTEEN SIXTEEN SEVENTEEN EIGHTEEN NINETEEN TWENTY THIRTY FORTY FIFTY SIXTY SEVENTY
EIGHTY NINETY HUNDRED THOUSAND MILLION BILLION TRILLION""".split())
UNITS = set("""MINUS PLUS POINT PERCENT TIMES OVER POWER EQUALS LESS GREATER SQUARED CUBED
DOLLARS DOLLAR HOURS DAYS SECONDS MILLISECONDS METERS KILOGRAMS""".split())


def distance(a: str, b: str) -> int:
    """Levenshtein distance. Skip common ends for the many nearly identical pairs."""
    start = 0
    while start < min(len(a), len(b)) and a[start] == b[start]:
        start += 1
    a, b = a[start:], b[start:]
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    if len(b) > len(a):
        a, b = b, a
    if not b:
        return len(a)
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row = row, [i]
        for j, y in enumerate(b, 1):
            row.append(min(prev[j] + 1, row[-1] + 1, prev[j - 1] + (x != y)))
    return row[-1]


def unit_sequence(text):
    """Allow the exact British spacing variant, without changing the transcript or CER."""
    return [token for token in re.sub(r"\bPER CENT\b", "PERCENT", text).split() if token in UNITS]


def review_flags(flags, expected, heard):
    """Check token boundaries without altering the ASR transcript or edit counts."""
    out=list(flags)
    if not {"units","numbers"}.intersection(out):
        return out
    # Accept a known spacing difference only when the other text uses the
    # matching form. Never infer a missing number, time unit or conversion.
    a,b=expected,heard
    for split in ("ANY ONE","SOME ONE","EVERY ONE","OVER TIME","OVER ALL","OVER CONFIDENT",
                  "OVER ESTIMATE","OVER ESTIMATED","OVER ESTIMATION","OVER CONFIDENCE"):
        joined=split.replace(" ","")
        if split not in b or joined not in a:
            continue
        if re.search(r"\b"+joined+r"\b",a):
            b=re.sub(r"\b"+split+r"\b",joined,b)
    if "OVER TIME" in a and "OVERTIME" in b:
        b=re.sub(r"\bOVERTIME\b","OVER TIME",b)
    for key,vocab in (("units",UNITS),("numbers",NUMBER_WORDS)):
        if key not in out:
            continue
        raw=lambda t:[x for x in t.split() if x in vocab]
        normalized=unit_sequence if key=="units" else raw
        if raw(expected)!=raw(heard) and normalized(a)==normalized(b):
            out.remove(key)
    return out


def recognition(expected, heard):
    edits = distance(expected, heard)
    score = 1 - difflib.SequenceMatcher(None, expected, heard, autojunk=False).ratio()
    ref, hyp = expected.split(), heard.split()
    flags = []
    if [w for w in ref if w in NUMBER_WORDS] != [w for w in hyp if w in NUMBER_WORDS]:
        flags.append("numbers")
    if unit_sequence(expected) != unit_sequence(heard):
        flags.append("units")
    if len(ref) >= 5 and not set(ref[-4:]).intersection(hyp[-8:]):
        flags.append("ending")
    for i in range(len(hyp) - 7):
        if hyp[i:i+4] == hyp[i+4:i+8] and " ".join(hyp[i:i+8]) not in expected:
            flags.append("repeat")
            break
    return {"cer": round(edits / max(1, len(expected)), 5), "sequence_error": round(score, 4),
            "edits": edits, "chars": len(expected), "heard": heard, "flags": review_flags(flags,expected,heard)}


def qc_row(chunk, result):
    row = {k: result[k] for k in ("cer", "sequence_error", "edits", "chars", "score", "heard", "flags", "start", "end")}
    row.update(text=chunk.text, chunk=chunk.id)
    if re.search(r"[çğıöşüÇĞİÖŞÜ]", chunk.text):
        row["flags"] = [*row["flags"], "check_language"]
    return row


def measure(path: Path):
    proc = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-threads", "1", "-i", str(path),
                           "-filter_threads", "1", "-af", "ebur128=peak=true:framelog=verbose",
                           "-f", "null", "-"], capture_output=True, check=True)
    report = proc.stderr.decode("utf-8", "replace").split("Summary:")[-1]
    out = {}
    for name, key in (("LUFS", "I"), ("LRA", "LRA"), ("dBTP", "Peak")):
        hit = re.search(key + r":\s*(-?[\d.]+|-inf)", report)
        if not hit or not math.isfinite(float(hit[1])):
            raise ValueError(f"Ses düzeyi ölçülemedi ({name}): {path}")
        out[name] = float(hit[1])
    return out


def encode(wav: Path, target: Path):
    """Constant gain keeps pauses, pitch and all alignment timestamps intact."""
    source = measure(wav)
    gain = min(TARGET_LUFS - source["LUFS"], PEAK_DBTP - .25 - source["dBTP"])
    tmp = target.with_name(f".{target.stem}.{os.getpid()}.m4a")
    try:
        for _ in range(3):
            subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(wav),
                            "-af", f"volume={gain:.3f}dB", "-c:a", "aac", "-b:a", "160k",
                            "-movflags", "+faststart", str(tmp)], check=True)
            output = measure(tmp)
            if output["dBTP"] <= PEAK_DBTP:
                os.replace(tmp, target)
                return {**output, "gain_db": round(gain, 3), "target_lufs": TARGET_LUFS}
            gain -= output["dBTP"] - PEAK_DBTP + .25
        raise ValueError(f"AAC tepe sınırı aşıldı: {target}")
    finally:
        tmp.unlink(missing_ok=True)
