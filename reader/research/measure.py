"""Read-only diagnostics for existing output files. Run with the reader's main Python."""
from __future__ import annotations

import argparse
import difflib
import json
import re
import statistics
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import OUTPUT, ffmpeg, read_json
from summarize import document_text, para_boxes, para_times, source_paragraphs
from textprep import align_tokens, spoken_form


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


def quality(rows):
    # Archived files lack the original CTC token array. Only include a reconstructed
    # pair in the comparison if it reproduces the saved score at its stored precision.
    stats = Counter(chunks=len(rows), stored_over_12=0, excluded=0, comparable=0,
                    stored_over_12_matched=0, lev_over_12=0, new_flags=0, cleared=0)
    for q in rows:
        ref, heard = " ".join(align_tokens(q["text"])), q["heard"]
        stored = q.get("sequence_error", q["cer"])
        old = stored > 0.12
        stats["stored_over_12"] += old
        score = 1 - difflib.SequenceMatcher(None, ref, heard, autojunk=False).ratio()
        if not ref or round(score, 4) != stored:
            stats["excluded"] += 1
            continue
        edits = distance(ref, heard)
        flag = edits / len(ref) > 0.12
        stats["comparable"] += 1
        stats["stored_over_12_matched"] += old
        stats["lev_over_12"] += flag
        stats["new_flags"] += flag and not old
        stats["cleared"] += old and not flag
        stats["edits"] += edits
        stats["chars"] += len(ref)
    if stats["chars"]:
        stats["pooled_cer_percent"] = round(100 * stats["edits"] / stats["chars"], 4)
    return dict(stats)


def timing(book):
    words = [w for pg in book["pages"] for w in pg["words"]]
    return {
        "files": 1, "seconds": book["duration"], "words": len(words),
        "zero_duration": sum(w["s"] == w["e"] for w in words),
        "outside": sum(not 0 <= w["s"] <= w["e"] <= book["duration"] + .001 for w in words),
        "duplicate_starts": len(words) - len({w["s"] for w in words}),
        "missing_fp": int("fp" not in book),
    }


def check_summary(folder, data, summary):
    doc, paras = document_text(data["title"], source_paragraphs(data))
    sents = [s for sec in summary["sections"] for s in sec["sentences"]]
    out = dict(source_words=len(doc.split()), sentences=len(sents), paragraphs=len(paras),
               summary_words=sum(len(s["text"].split()) for s in sents),
               target=summary.get("target_words"), duration=summary.get("duration"),
               empty_sources=sum(not s.get("src") for s in sents))
    same = summary["paras"] == [para_boxes(data, p["keys"]) for p in paras]
    out["same_boxes"] = same
    if same and "para_t0" in summary:
        now = para_times(folder.name, summary)
        diffs = [abs(a - b) for a, b in zip(now, summary["para_t0"], strict=True)
                 if a is not None and b is not None]
        out["comparable_times"] = len(diffs)
        if diffs:
            out["fallback_drift_gt_1s"] = sum(d > 1 for d in diffs)
            out["median_drift_s"] = round(statistics.median(diffs), 3)
            out["max_drift_s"] = round(max(diffs), 3)
    return out


def levels(path):
    proc = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-threads", "1", "-i", str(path),
                           "-filter_threads", "1", "-af", "ebur128=peak=true:framelog=verbose",
                           "-f", "null", "-"], capture_output=True, check=True)
    report = proc.stderr.decode("utf-8", "replace").split("Summary:")[-1]
    return {name: float(re.search(key + r":\s*([-.\d]+)", report)[1])
            for name, key in [("LUFS", "I"), ("LRA", "LRA"), ("dBTP", "Peak")]}


def show(label, data):
    print(label, json.dumps(data, ensure_ascii=False), flush=True)


def exponent_probe():
    """Can PDF character positions distinguish 10^-9 and 10^19 from ordinary digits?"""
    import ctypes
    import pypdfium2 as pdf
    import pypdfium2.raw as raw

    path = OUTPUT.parent / "sources" / "p03_vaswani2017.pdf"
    if not path.exists():
        return
    with pdf.PdfDocument(path) as doc:
        for index in (6, 7):
            page = doc[index]
            tp = page.get_textpage()
            x, y = ctypes.c_double(), ctypes.c_double()
            chars, bases, heights = [], [], []
            for k in range(tp.count_chars()):
                raw.FPDFText_GetCharOrigin(tp.raw, k, x, y)
                chars.append(chr(raw.FPDFText_GetUnicode(tp.raw, k)))
                bases.append(y.value)
                _, bottom, _, top = tp.get_charbox(k, loose=True)
                heights.append(top - bottom)
            groups = Counter()
            for m in re.finditer(r"10([−-]?[0-9]+)", "".join(chars)):
                i, j = m.start(), m.start(1)
                # Local heuristic for this PDF's numeric runs, not a general parser.
                raised = (bases[j] - bases[i] > .25 * heights[i]
                          and 0 < heights[j] < .9 * heights[i])
                form = "10^" + m[1] if raised else m[0]
                groups[form] += 1
            show(f"p03/page{index + 1}", groups)
            tp.close()
            page.close()


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--seviye", action="store_true", help="Also decode saved audio with FFmpeg")
    args = arg.parse_args()
    book_stats, book_qc = Counter(), []
    extraction = Counter()
    for path in sorted(OUTPUT.glob("*/extract.json")):
        folder = path.parent
        data = read_json(path)
        if data.get("sections"):
            _, paras = document_text(data["title"], source_paragraphs(data))
            extraction.update(papers=1, pages=len(data["pages"]), paragraphs=len(paras),
                              under_four_words=sum(len(p["text"].split()) < 4 for p in paras))
        if (folder / "book.json").exists() and (folder / "qc.json").exists():
            book = read_json(folder / "book.json")
            rows = read_json(folder / "qc.json")
            if data.get("sections"):
                show(folder.name, {**timing(book), **quality(rows)})
            else:
                book_stats.update(timing(book))
                book_qc.extend(rows)
        if (folder / "summary.json").exists():
            summary = read_json(folder / "summary.json")
            show(folder.name + "/summary", check_summary(folder, data, summary))
            if summary.get("qc"):
                show(folder.name + "/summary_qc", quality(summary["qc"]))
    show("papers", extraction)
    if book_stats:
        book_stats["seconds"] = round(book_stats["seconds"], 3)
        show("book", {**book_stats, **quality(book_qc)})
    for case in ["17×24", "28.4", "10⁻⁹", "10−9", "10^−9", "512²", "-3.5%", "−3.5%", "1e-4", "p<0.05", "¼"]:
        spoken = spoken_form(case)
        show(case, [spoken, align_tokens(spoken)])
    exponent_probe()
    if args.seviye:
        for pattern in ("samples/ab/*.wav", "samples/mix/voxcpm_mix01_desc.wav",
                        "samples/mix/voxcpm_mix_c_p.wav", "*/summary.m4a", "*/audio.m4a"):
            for path in sorted(OUTPUT.glob(pattern)):
                show(str(path.relative_to(OUTPUT)), levels(path))


if __name__ == "__main__":
    main()
