"""Build narrated chapters: extract -> TTS -> forced alignment + QC -> chapter audio + book.json.

    python reader/build.py --samples                       # same passage, every engine/voice
    python reader/build.py --chapter ch01 --engine ming --voice UK_George
    python reader/build.py --all --engine ming --voice UK_George
    python reader/build.py --chapter ch01 --video          # also render the MP4

Run with the main venv: %USERPROFILE%\\.strudy\\main\\Scripts\\python.exe
Generated chunk audio is cached by text, engine and voice, so reruns resume and are cheap.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import CACHE, ENGINE_PYTHON, EXTRACTION_VERSION, OUTPUT, PROJECT, default_pdf, read_json, write_json  # noqa: E402
from textprep import make_chunks, para_end  # noqa: E402
from quality import encode, qc_row

OUT_SR = 44100
GAP_SENT = 0.30      # seconds between chunks inside a paragraph
GAP_PARA = 0.75      # between paragraphs
GAP_TITLE = 1.30     # after the chapter title
MIN_SENT_PAUSE = 0.32  # least silence between two sentences inside one chunk (the model may run them together)
ASSEMBLY = 5
MAX_SEQUENCE_ERROR = 0.12  # Retain the calibrated retry policy while collecting standard CER.
RETRIES = 3

SAMPLE_VOICES = [
    ("ming", "UK_George"), ("ming", "US_Emma"), ("ming", "UK_Charlotte"),
    ("voxcpm", "narrator_m"), ("voxcpm", "narrator_f"),
    ("kokoro", "am_michael"), ("kokoro", "af_heart"), ("kokoro", "bm_george"),
]


# ---------------------------------------------------------------- helpers
BOOK_GROUP = "Thinking, Fast and Slow"


def book_entries() -> list[dict]:
    """Everything that can be built, in reading order: the book's chapters, then the papers."""
    out = []
    if (OUTPUT / "chapters.json").exists():
        out += [{"id": c["id"], "group": BOOK_GROUP} for c in read_json(OUTPUT / "chapters.json")]
    if (OUTPUT / "papers.json").exists():
        out += [{"id": c["id"], "group": c["group"]} for c in read_json(OUTPUT / "papers.json")]
    return out


def is_paper(ch_id: str) -> bool:
    import extract_paper
    return any(pid == ch_id for pid, _ in extract_paper.PAPERS)


def ensure_extracted(ch_id: str) -> dict:
    path = OUTPUT / ch_id / "extract.json"
    if path.exists():
        data = read_json(path)
        import extract_paper
        source = extract_paper.PAPER_FILES.get(ch_id) if is_paper(ch_id) else next(iter(sorted(PROJECT.glob("*.pdf"))),None)
        if data.get("version") == EXTRACTION_VERSION and (
                not source or not source.exists() or source.stat().st_mtime_ns <= path.stat().st_mtime_ns):
            return data
        # Old projects can still be played without the original PDF on disk.
        if not source or not source.exists():
            return data
    if is_paper(ch_id):
        import extract_paper
        extract_paper.extract([ch_id])
    else:
        import extract
        extract.extract(default_pdf(), [ch_id])
    return read_json(path)


def flat_words(data: dict) -> list[dict]:
    """Words in reading order: page order, or the extraction's "order" (papers move footnotes and
    captions next to the sentence that mentions them)."""
    order = data.get("order") or [(pi, wi) for pi, pg in enumerate(data["pages"]) for wi in range(len(pg["words"]))]
    return [{**data["pages"][pi]["words"][wi], "page": pi, "wi": wi} for pi, wi in order]


def chunk_wav_path(engine: str, voice: str, text: str, attempt: int = 0) -> Path:
    h = hashlib.sha1(f"{engine}|{voice}|{text}".encode()).hexdigest()[:16]
    return CACHE / "tts" / f"{engine}_{voice}" / h[:2] / f"{h}{'' if attempt == 0 else f'_r{attempt}'}.wav"


def run_engine(engine: str, voice: str, items: list[dict], seed: int = 1234) -> None:
    items = [it for it in items if not Path(it["out"]).exists()]
    if not items:
        return
    py = ENGINE_PYTHON[engine]
    if not py.exists():
        raise SystemExit(f"{engine} ortamı yok: {py}")
    jobs = CACHE / "jobs" / f"{engine}_{voice}_{seed}_{os.getpid()}.json"
    write_json(jobs, {"engine": engine, "voice": voice, "seed": seed, "items": items})
    worker = Path(__file__).resolve().parent / "engines" / "worker.py"
    print(f"  [{engine}/{voice}] {len(items)} parça üretiliyor…", flush=True)
    proc = subprocess.Popen([str(py), str(worker), str(jobs)], stdout=subprocess.PIPE, text=True,
                            encoding="utf-8")
    n = 0
    for line in proc.stdout:
        line = line.strip()
        if line.startswith("{"):
            n += 1
            info = json.loads(line)
            print(f"    {n}/{len(items)}  {info['sec']:.1f}s ses, RTF {info['rtf']}", flush=True)
    if proc.wait() != 0:
        raise SystemExit(f"{engine} worker hata ile bitti (kod {proc.returncode})")


def load_clean(path: Path) -> np.ndarray:
    """Mono float32 at OUT_SR with leading/trailing silence trimmed (40 ms kept)."""
    wav, sr = sf.read(str(path), dtype="float32", always_2d=True)
    wav = wav.mean(axis=1)
    if sr != OUT_SR:
        import torch
        import torchaudio.functional as AF
        wav = AF.resample(torch.from_numpy(wav), sr, OUT_SR).numpy()
    win = int(0.02 * OUT_SR)
    if len(wav) > win * 4:
        frames = len(wav) // win
        rms = np.sqrt(np.mean(wav[: frames * win].reshape(frames, win) ** 2, axis=1) + 1e-12)
        thr = max(rms.max() * 10 ** (-40 / 20), 1e-4)
        loud = np.where(rms > thr)[0]
        if len(loud):
            a = max(0, loud[0] * win - 2 * win)
            b = min(len(wav), (loud[-1] + 1) * win + 2 * win)
            wav = wav[a:b]
    return wav.astype(np.float32)


# ---------------------------------------------------------------- one chapter
def align_chunk(path, chunk, aligner):
    """Cache alignment separately from audio, keyed by waveform, target and model."""
    from align import MODEL_ID
    clean = path.with_name(path.stem + "_clean.wav")
    if not clean.exists() or clean.stat().st_mtime_ns < path.stat().st_mtime_ns:
        sf.write(clean, load_clean(path), OUT_SR, subtype="PCM_16")
    tokens = [t for t, _ in chunk.tokens]
    stamp = hashlib.sha256(clean.read_bytes())
    def result_path(device):
        key = stamp.copy()
        key.update(json.dumps([MODEL_ID, device, 1, tokens]).encode())
        return CACHE / "alignment" / key.hexdigest()[:24]
    cache = result_path(aligner.device)
    if not cache.exists() and getattr(aligner, "share_cache", False):
        for device in ("cpu", "cuda", "mps"):
            other = result_path(device)
            if other.is_file():
                cache = other
                break
    if cache.exists():
        result = read_json(cache)
        result["spans"] = [span or (math.nan, math.nan) for span in result["spans"]]
    else:
        result = aligner.align(clean, tokens)
        write_json(cache, {**result, "spans": [s if math.isfinite(s[0]) else None for s in result["spans"]]})
    result["path"] = clean
    return result


def synthesize_and_align(chunks, engine: str, voice: str, aligner) -> list[dict]:
    """Returns per chunk: {wav (clean audio), spans (per token), cer}. Regenerates bad chunks."""
    items = [{"text": c.text, "out": str(chunk_wav_path(engine, voice, c.text))} for c in chunks]
    run_engine(engine, voice, items)
    results: list[dict | None] = [None] * len(chunks)
    pending = list(range(len(chunks)))
    for attempt in range(RETRIES + 1):
        bad = []
        for i in pending:
            c = chunks[i]
            path = chunk_wav_path(engine, voice, c.text, attempt)
            r = align_chunk(path, c, aligner)
            key = lambda item: ("unaligned" in item["flags"], item["sequence_error"], item["cer"])
            if results[i] is None or key(r) < key(results[i]):
                results[i] = r
            if r["sequence_error"] > MAX_SEQUENCE_ERROR or "unaligned" in r["flags"]:
                bad.append(i)
        if not bad or attempt == RETRIES:
            for i in bad:
                print(f"  ! {chunks[i].id}: CER {results[i]['cer']:.2f} (en iyi deneme kullanıldı)\n"
                      f"      beklenen: {chunks[i].text[:120]}\n      duyulan:  {results[i]['heard'][:120]}")
            break
        print(f"  {len(bad)} parça kalite kontrolünden geçmedi, yeniden üretiliyor (deneme {attempt + 1})")
        retry_items = [{"text": chunks[i].text, "out": str(chunk_wav_path(engine, voice, chunks[i].text, attempt + 1))}
                       for i in bad]
        run_engine(engine, voice, retry_items, seed=1234 + 101 * (attempt + 1))
        pending = bad
    return results


def _silence_runs(wav: np.ndarray) -> tuple[np.ndarray, float]:
    """Frame levels (10 ms, dB) of a chunk and the level below which a frame counts as silence."""
    n = int(0.01 * OUT_SR)
    fr = wav[:len(wav) // n * n].reshape(-1, n)
    db = 10 * np.log10((fr ** 2).mean(1) + 1e-12)
    voiced = db[db > -80]
    return db, (np.percentile(voiced, 50) - 30 if len(voiced) else -60)


def sentence_pauses(wav: np.ndarray, c, spans: list, words: list[dict]) -> tuple[np.ndarray, list]:
    """Inside a chunk the model sometimes runs one sentence into the next. Measure the real silence
    (audio level, not the alignment) where one sentence meets the next; if it is shorter than
    MIN_SENT_PAUSE, lengthen it with silence in its middle. Word times after it shift."""
    db, thr = _silence_runs(wav)
    inserts, last_e, last_sent = [], None, None
    for (tok, wi), (s, e) in zip(c.tokens, spans):
        if math.isnan(s):
            continue
        sent = words[wi].get("sent")
        if last_sent is not None and sent != last_sent:
            a, b = max(int((last_e - 0.05) * 100), 0), min(int((s + 0.05) * 100), len(db))
            best, run, at = 0, 0, None
            for k in range(a, b):
                run = run + 1 if db[k] < thr else 0
                if run > best:
                    best, at = run, k - run // 2       # middle of the longest quiet stretch
            have = best / 100
            if at is not None and .02 <= have < MIN_SENT_PAUSE:
                pos = (at + 0.5) / 100
                inserts.append((pos, MIN_SENT_PAUSE - have))
        last_e, last_sent = e, sent
    if not inserts:
        return wav, spans
    out, prev = [], 0
    for pos, add in inserts:
        i = min(int(pos * OUT_SR), len(wav))
        out += [wav[prev:i], np.zeros(int(add * OUT_SR), np.float32)]
        prev = i
    out.append(wav[prev:])
    shift = lambda x: x + sum(add for pos, add in inserts if pos <= x)
    return np.concatenate(out), [(s, e) if math.isnan(s) else (shift(s), shift(e)) for s, e in spans]


def build_chapter(ch_id: str, engine: str, voice: str, aligner, title_for_index: str | None = None) -> dict:
    data = ensure_extracted(ch_id)
    words = flat_words(data)
    chunks = make_chunks(words, ch_id)
    # Same text, voice, reading order and asides as the last build: nothing to redo.
    fp = hashlib.sha1(json.dumps([ASSEMBLY, engine, voice, [c.text for c in chunks], data.get("pages"), data.get("order"), data.get("asides"),
                                  data.get("sections")], ensure_ascii=False).encode()).hexdigest()[:16]
    bk_path = OUTPUT / ch_id / "book.json"
    if bk_path.exists() and (OUTPUT / ch_id / "audio.m4a").exists():
        old = read_json(bk_path)
        from media import playable
        if old.get("fp") == fp and playable(bk_path.parent / "audio.m4a", old["duration"], decode=True):
            print(f"{ch_id}: değişiklik yok, atlanıyor")
            return old
    print(f"{ch_id}: {data['title']} — {len(chunks)} parça, {sum(len(c.text) for c in chunks)} karakter")
    results = synthesize_and_align(chunks, engine, voice, aligner)

    # Assemble chapter audio and global word timings.
    pieces, t = [], 0.0
    starts = {}
    ends = {}
    for ci, (c, r) in enumerate(zip(chunks, results)):
        wav, _ = sf.read(str(r["path"]), dtype="float32")
        wav, spans = sentence_pauses(wav, c, r["spans"], words)
        for (tok, wi), (s, e) in zip(c.tokens, spans):
            if not math.isnan(s):
                starts[wi] = min(starts.get(wi, 1e18), t + s)
                ends[wi] = max(ends.get(wi, -1), t + e)
        pieces.append(wav)
        r["start"] = round(t, 3)
        t += len(wav) / OUT_SR
        r["end"] = round(t, 3)
        if ci + 1 < len(chunks):
            last_w = words[c.words[-1]]
            gap = GAP_TITLE if last_w["para"] == words[0]["para"] and ci == 0 else \
                GAP_PARA if para_end(words, c.words[-1]) else GAP_SENT
            pieces.append(np.zeros(int(gap * OUT_SR), np.float32))
            t += gap
    audio = np.concatenate(pieces)
    # Loudness: whole chapter to about -18 dBFS RMS, peaks kept under -1 dBFS.
    rms = np.sqrt(np.mean(audio[np.abs(audio) > 1e-3] ** 2)) if np.any(np.abs(audio) > 1e-3) else 1
    gain = min(10 ** (-18 / 20) / rms, 10 ** (-1 / 20) / max(np.abs(audio).max(), 1e-6))
    audio = audio * gain
    duration = len(audio) / OUT_SR

    out_dir = OUTPUT / ch_id
    wav_tmp = CACHE / "chapters" / f"{ch_id}_{fp}.wav"
    wav_tmp.parent.mkdir(parents=True, exist_ok=True)
    sf.write(wav_tmp, audio, OUT_SR, subtype="PCM_16")
    try:
        levels = encode(wav_tmp, out_dir / "audio.m4a")
    finally:
        wav_tmp.unlink(missing_ok=True)

    # Words without their own timing (punctuation-only, hyphen continuations): interpolate.
    spoken = [i for i, w in enumerate(words) if w.get("speak", True)]
    for k, i in enumerate(spoken):
        if i in starts:
            continue
        prev_e = next((ends[j] for j in reversed(spoken[:k]) if j in ends), 0.0)
        next_s = next((starts[j] for j in spoken[k + 1:] if j in starts), prev_e)
        starts[i], ends[i] = prev_e, max(prev_e, next_s)
    # Make starts monotonic so the player's binary search is exact.
    last = 0.0
    for i in spoken:
        starts[i] = max(starts[i], last)
        last = starts[i]

    pages = [{"pdf_page": pg["pdf_page"], "image": pg["image"], "width": pg["width"],
              "height": pg["height"], "words": []} for pg in data["pages"]]
    for i in spoken:
        w = words[i]
        pages[w["page"]]["words"].append({
            "t": w["t"], "x0": w["x0"], "y0": w["y0"], "x1": w["x1"], "y1": w["y1"],
            "s": round(starts[i], 3), "e": round(max(ends[i], starts[i]), 3),
            "line": w["line"], "sent": w.get("sent", 0),
        })
    book = {"id": ch_id, "title": data["title"], "audio": "audio.m4a", "duration": round(duration, 3),
            "engine": engine, "voice": voice, "fp": fp, "pages": pages, "loudness": levels}
    write_json(out_dir / "book.json", book)
    attach_sections(ch_id)
    qc = [qc_row(c, r) for c, r in zip(chunks, results)]
    write_json(out_dir / "qc.json", qc, 1)
    cers = [q["cer"] for q in qc]
    print(f"  ✓ {ch_id}: {duration / 60:.1f} dk ses, ortalama CER {np.mean(cers):.3f}, "
          f"en kötü {max(cers):.3f}, inceleme işaretli {sum(bool(q['flags']) for q in qc)} parça")
    update_index(ch_id, data["title"])
    return book


def attach_sections(ch_id: str) -> int:
    """Copy the section headings found at extraction (papers) into book.json with their start time,
    for the player's table of contents. Matches the heading's first word by page and position."""
    ex_path, bk_path = OUTPUT / ch_id / "extract.json", OUTPUT / ch_id / "book.json"
    if not (ex_path.exists() and bk_path.exists()):
        return 0
    ex, bk = read_json(ex_path), read_json(bk_path)
    secs = []
    for sec in ex.get("sections", []):
        w = ex["pages"][sec["page"]]["words"][sec["wi"]]
        page = next((pg for pg in bk["pages"] if pg["pdf_page"] == ex["pages"][sec["page"]]["pdf_page"]), None)
        hit = next((b for b in page["words"] if b["x0"] == w["x0"] and b["y0"] == w["y0"]), None) if page else None
        if hit:
            secs.append({"title": sec["title"], "level": sec["level"], "s": hit["s"]})
    bk["sections"] = sorted(secs, key=lambda x: x["s"])
    # Asides (footnotes, figure and table captions): their time span, and where their section ends,
    # so the player can skip them or play them at the end of the section.
    at = {(pg["pdf_page"], b["x0"], b["y0"]): b for pg in bk["pages"] for b in pg["words"]}
    timeline = sorted(b["s"] for pg in bk["pages"] for b in pg["words"])
    heads = sorted(x["s"] for x in bk["sections"])
    asides = []
    for a in ex.get("asides", []):
        hits = [at.get((ex["pages"][p]["pdf_page"], ex["pages"][p]["words"][i]["x0"], ex["pages"][p]["words"][i]["y0"]))
                for p, i in a["words"]]
        hits = [h for h in hits if h]
        if not hits:
            continue
        s, last = min(h["s"] for h in hits), max(h["s"] for h in hits)
        e = next((t for t in timeline if t > last), bk["duration"])
        if a["type"] == "sur":                     # a surname: keep the pause after it
            e = min(e, max(h["e"] for h in hits) + 0.02)
        sec = next((t for t in heads if t > s), bk["duration"])
        asides.append({"type": a["type"], "label": a["label"], "s": s, "e": e, "sec": sec})
    bk["asides"] = sorted(asides, key=lambda x: x["s"])
    write_json(bk_path, bk)
    return len(secs)


def update_index(ch_id: str, title: str) -> None:
    idx_path = OUTPUT / "index.json"
    idx = read_json(idx_path) if idx_path.exists() else {"chapters": []}
    entries = book_entries()
    order = [e["id"] for e in entries]
    group = {e["id"]: e["group"] for e in entries}
    chs = {c["id"]: c for c in idx["chapters"]}
    chs[ch_id] = {"id": ch_id, "title": title}
    for c in chs.values():
        if c["id"] in group:
            c["group"] = group[c["id"]]
    idx["chapters"] = sorted(chs.values(), key=lambda c: order.index(c["id"]) if c["id"] in order else 999)
    write_json(idx_path, idx, 1)


# ---------------------------------------------------------------- samples
def build_samples(aligner, max_chars: int = 900) -> None:
    data = ensure_extracted("ch01")
    words = flat_words(data)
    chunks = make_chunks(words, "sample")
    picked, n = [], 0
    for c in chunks:
        picked.append(c)
        n += len(c.text)
        if n >= max_chars:
            break
    out = OUTPUT / "samples"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for engine, voice in SAMPLE_VOICES:
        try:
            results = synthesize_and_align(picked, engine, voice, aligner)
        except SystemExit as e:
            print(f"  ! {engine}/{voice} atlandı: {e}")
            continue
        parts = []
        for r in results:
            wav, _ = sf.read(str(r["path"]), dtype="float32")
            parts += [wav, np.zeros(int(GAP_SENT * OUT_SR), np.float32)]
        audio = np.concatenate(parts)
        audio *= 10 ** (-18 / 20) / max(np.sqrt(np.mean(audio[np.abs(audio) > 1e-3] ** 2)), 1e-6)
        audio = np.clip(audio, -0.99, 0.99)
        name = f"{engine}_{voice}.wav"
        sf.write(out / name, audio, OUT_SR, subtype="PCM_16")
        cer = float(np.mean([r["cer"] for r in results]))
        rows.append((engine, voice, name, len(audio) / OUT_SR, cer))
        print(f"  ✓ {name}: {len(audio) / OUT_SR:.1f}s, CER {cer:.3f}")
    text = html.escape(" ".join(c.text for c in picked))
    trs = "\n".join(
        f"<tr><td>{e}</td><td>{v}</td><td><audio controls preload='none' src='{n}'></audio></td>"
        f"<td>{d:.0f} s</td><td>{c:.3f}</td></tr>" for e, v, n, d, c in rows)
    (out / "index.html").write_text(f"""<!DOCTYPE html><html lang="tr"><meta charset="utf-8">
<title>Ses örnekleri</title><style>body{{font:15px system-ui;max-width:900px;margin:30px auto;padding:0 16px}}
td,th{{padding:6px 10px;border-bottom:1px solid #ddd;text-align:left}}p{{color:#555;line-height:1.5}}</style>
<h1>Ses örnekleri — aynı pasaj</h1><p>{text}</p>
<table><tr><th>Motor</th><th>Ses</th><th>Dinle</th><th>Süre</th><th>CER (düşük = metne sadık)</th></tr>
{trs}</table></html>""", encoding="utf-8")
    print(f"\nÖrnekler: {out / 'index.html'}")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", action="store_true")
    ap.add_argument("--chapter", nargs="*", default=[])
    ap.add_argument("--all", action="store_true", help="every chapter of the book")
    ap.add_argument("--papers", action="store_true", help="every paper in sources/ (see extract_paper.py)")
    ap.add_argument("--engine", default="ming", choices=sorted(ENGINE_PYTHON))
    ap.add_argument("--voice", default=None,
                    help="one voice, or several comma-separated voices that alternate chapter by chapter "
                         "(by the chapter's position in the book, so a single rerun keeps its voice)")
    ap.add_argument("--video", action="store_true", help="also render MP4 per chapter")
    ap.add_argument("--summary", action="store_true", help="generate local short and expanded summaries with coverage")
    ap.add_argument("--speed", type=float, default=1.0, help="video narration speed")
    a = ap.parse_args()
    voices = (a.voice or {"ming": "UK_George", "voxcpm": "narrator_m", "kokoro": "am_michael"}[a.engine]).split(",")

    from align import Aligner
    aligner = Aligner()
    if a.samples:
        build_samples(aligner)
    ids = list(a.chapter)
    if a.all:
        if not (OUTPUT / "chapters.json").exists():
            import extract
            extract.extract(default_pdf(), ["__none__"])
        ids = [c["id"] for c in read_json(OUTPUT / "chapters.json")]
    if a.papers:
        import extract_paper
        if not (OUTPUT / "papers.json").exists():
            extract_paper.extract(["__none__"])
        ids += [pid for pid, _ in extract_paper.PAPERS]
    book_order = [e["id"] for e in book_entries()] or ids

    def voice_for(ch: str) -> str:
        return voices[(book_order.index(ch) if ch in book_order else 0) % len(voices)]

    if a.summary:
        import local_summary
        ranker = local_summary.Ranker()
    failed = []
    for n, ch in enumerate(ids, 1):
        voice = voice_for(ch)
        print(f"\n=== [{n}/{len(ids)}] {ch} ({a.engine}/{voice})", flush=True)
        try:
            build_chapter(ch, a.engine, voice, aligner)
            if a.summary:
                local_summary.generate(ch,ranker)
                if OUTPUT == PROJECT / "output" / "updated":
                    import library
                    library.publish()
            if a.video:
                import video
                mp4 = OUTPUT / ch / f"{ch}{'' if a.speed == 1 else f'_{a.speed:g}x'}.mp4"
                if mp4.exists() and mp4.stat().st_mtime >= (OUTPUT / ch / "book.json").stat().st_mtime:
                    print(f"  video {ch}: güncel, atlanıyor")
                else:
                    video.render(ch, speed=a.speed)
        except (Exception, SystemExit) as e:          # one bad chapter must not stop the book
            print(f"  ! {ch} başarısız: {e!r}", flush=True)
            failed.append(ch)
    if failed:
        print(f"\nBaşarısız bölümler (tekrar çalıştırınca kaldığı yerden devam eder): {' '.join(failed)}")
    if ids:
        print(f"\nOynatıcı: cd \"{PROJECT}\" ; python reader/serve.py --open  ->  http://localhost:8765/")


if __name__ == "__main__":
    main()
