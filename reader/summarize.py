"""Create a linked short summary and an expanded, source-first coverage report.

    python reader/summarize.py --library                # book and installed papers
    python reader/summarize.py --chapter ch01 --local   # local encoders + Ollama
    python reader/summarize.py --papers --encoders-only # no generation
    python reader/summarize.py --chapter ch01 --audio   # also narrate the short track

The default uses cached local encoders. Qwen adds study questions and proposed
compressions, with verbatim fallback. --draft, --extractive and standalone
--model select the older editing, rule-based or whole-document workflows.
Output is <STRUDY_OUTPUT>/<id>/summary.json. Paragraph indices are zero-based.
"""


from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUTPUT, PROJECT, read_json, write_json  # noqa: E402

OLLAMA = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = "qwen4:35b-a3b-q4_K_M"       # Qwen4 35B-A3B (Apache-2.0): best in the comparison
METHOD = "evidence-v2"
STOP = set("""a an the and or but of to in on at by for with from as is are was were be been being this that these
those it its their they them we our you your he she his her not no than then so such can could would should may might
will also which who whom whose what when where while into over under more most less very about between both each other
same only just there here have has had do does did""".split())


# ---------------------------------------------------------------- source text

def source_paragraphs(data: dict) -> list[dict]:
    """The document as headings and paragraphs, in reading order, from the extraction:
    [{"head": title} | {"text", "page", "keys"}]. Include remarks and table evidence. Exclude
    citations, the reference list, the author block (papers: everything before the Abstract except the
    title) and the acknowledgments. A paragraph id that changes mid-sentence (a line, column or page
    break the layout analysis took for a paragraph) does not start a new paragraph."""
    order = data.get("order") or [[pi, wi] for pi, pg in enumerate(data["pages"]) for wi in range(len(pg["words"]))]
    W = lambda k: data["pages"][k[0]]["words"][k[1]]
    skip = {tuple(k) for a in data.get("asides", []) if a["type"] in ("cite", "ref") for k in a["words"]}
    # A numbered list item the heading detector took for a heading ("2. False answers are plausible ...,")
    # stays text.
    heads = {(s["page"], s["wi"]): s["title"] for s in data.get("sections", [])
             if len(s["title"].split()) <= 9 and not re.search(r"[,;]$", s["title"])}
    items, cur, cur_para = [], None, None
    table_rows = {}
    for k in map(tuple, order):
        w = W(k)
        if k in heads:
            items.append({"head": heads[k]})
            cur, cur_para = None, None
        if w.get("ref") or k in skip:
            continue
        if w.get("table_id"):
            row = (k[0], w["table_id"], w["line"])
            if row not in table_rows:
                table_rows[row] = {"table": w["table_id"], "page": k[0], "words": [], "keys": []}
                items.append(table_rows[row])
            table_rows[row]["words"].append(w["t"])
            table_rows[row]["keys"].append(list(k))
            cur = None
            continue
        if not w["speak"] and not w.get("remark"):
            continue
        t = w.get("before_remark", w["t"])
        if cur is not None and w["para"] != cur_para:
            prev = cur["words"][-1]
            if re.search(r"[.!?:][\"'’”)\]]*$", prev) or not re.match(r"[a-z(]", t):
                cur = None
        if cur is None:
            cur = {"words": [], "keys": [], "page": k[0]}
            items.append(cur)
        cur["words"].append(t)
        cur["keys"].append(list(k))
        cur_para = w["para"]
    out = []
    for it in items:
        if "head" in it:
            out.append(it)
            continue
        words = it.pop("words")
        text = " ".join(words)
        if it.get("table"):
            it["text"] = f"Table {it['table']} | " + text
            out.append(it)
            continue
        text = re.sub(r"(\w)- (\w+)", lambda m: m.group(1) + ("-" if "-" in m.group(2) or (data.get("version") and m.group(2) == "to") else "") + m.group(2), text)
        text = re.sub(r"\s*\[\d+(?:\s*[,–—-]\s*\d+)*\]", "", text)      # numeric citations
        if out and "head" in out[-1] and text.strip(" .") == out[-1]["head"].strip(" ."):
            continue                                                         # the heading line itself
        it["text"] = text
        out.append(it)
    if data.get("sections"):                                                 # a paper
        ab = next((i for i, it in enumerate(out) if it.get("head", "").lower() == "abstract"), None)
        if ab:
            out = out[ab:]
        cut = next((i for i, it in enumerate(out)
                    if re.fullmatch(r"(\d+\s+)?(References|Bibliography)", it.get("head", ""), re.I)), None)
        if cut is not None:
            out = out[:cut]
        keep, drop = [], False
        for it in out:
            if "head" in it:
                drop = bool(re.search(r"acknowledg", it["head"], re.I))
            if not drop and not (data.get("version") and re.match(r"^Acknowledg(e)?ments?\b", it.get("text", ""), re.I)):
                keep.append(it)
        out = keep
    return out


def para_boxes(data: dict, keys: list) -> list[dict]:
    """A paragraph's text lines as boxes (fractions of the page), grouped by page: what the player tints
    while the summary talks about it."""
    out, by = [], {}
    for pi, wi in keys:
        w = data["pages"][pi]["words"][wi]
        b = by.setdefault((pi, w["line"]), [1, 1, 0, 0])
        b[0], b[1] = min(b[0], w["x0"]), min(b[1], w["y0"])
        b[2], b[3] = max(b[2], w["x1"]), max(b[3], w["y1"])
    for (pi, _), b in by.items():
        if not out or out[-1]["page"] != pi:
            out.append({"page": pi, "boxes": []})
        out[-1]["boxes"].append([round(x, 4) for x in b])
    return out


def document_text(title: str, items: list[dict]) -> tuple[str, list[dict]]:
    """Numbered paragraphs ("[P12] ...") under "## heading" lines; returns the text and the paragraphs."""
    lines, paras = [f"# {title}"], []
    for it in items:
        if "head" in it:
            lines.append(f"\n## {it['head']}")
        else:
            paras.append(it)
            lines.append(f"[P{len(paras)}] {it['text']}")
    return "\n".join(lines), paras


def top_sections(items: list[dict]) -> list[tuple[str, list[int]]]:
    """Main sections and their paragraph numbers ("3.2 Attention" belongs to "3 Model Architecture")."""
    out, n = [], 0
    for it in items:
        if "head" in it:
            if not re.match(r"\d+\.\d", it["head"]) or not out:
                out.append((it["head"], []))
            continue
        n += 1
        if not out:
            out.append(("", []))
        out[-1][1].append(n)
    return [s for s in out if s[1]]


# ---------------------------------------------------------------- model

def chat(model: str, messages: list[dict], num_ctx: int, num_predict: int = 3000, think: bool = False) -> dict:
    from local_summary import local_post, writer_identity
    writer_identity(model)
    body = {"model": model, "messages": messages, "stream": False, "think": think, "keep_alive": "5m",
            "options": {"temperature": 0.3, "top_p": 0.9, "seed": 7, "num_ctx": num_ctx,
                        "num_predict": num_predict}}
    return local_post("chat", body, timeout=7200)


# ---------------------------------------------------------------- alignment

_EMB = None


def embed(texts: list[str]):
    """all-MiniLM-L6-v2 sentence embeddings (Apache-2.0), mean pooled, unit length."""
    global _EMB
    import torch
    from transformers import AutoModel, AutoTokenizer
    if _EMB is None:
        name = "sentence-transformers/all-MiniLM-L6-v2"
        _EMB = (AutoTokenizer.from_pretrained(name, local_files_only=True),
                AutoModel.from_pretrained(name, local_files_only=True).eval())
    tok, mod = _EMB
    out = []
    for i in range(0, len(texts), 64):
        b = tok(texts[i:i + 64], padding=True, truncation=True, max_length=256, return_tensors="pt")
        with torch.no_grad():
            h = mod(**b).last_hidden_state
        m = b["attention_mask"].unsqueeze(-1).float()
        out.append(torch.nn.functional.normalize((h * m).sum(1) / m.sum(1), dim=-1))
    return torch.cat(out)


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    return [s for s in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", text) if s]


def link_sentences(sections: list[dict], paras: list[dict], allowed: dict[str, list[int]] | None = None) -> None:
    """Give each summary sentence the source paragraphs closest in meaning (src, 0-based). Within a
    paper section only that section's paragraphs are candidates."""
    import evidence
    evidence.link(sections, paras, allowed, embed)


# ---------------------------------------------------------------- summarizing

SYSTEM = ("You are an expert science communicator. You write faithful summaries that will be read aloud by a "
          "text-to-speech voice to a listener who is not looking at the text.")

RULES = """Rules:
- Use only information stated in the document. Do not add background knowledge, opinions or praise.
- Keep the key numbers (results, sizes, costs) exactly as written in the document.
- Write for listening: plain, complete English sentences. No bullet points, no tables, no formulas, no symbols,
  no parentheses, no markdown other than the section lines described below. Say what an abbreviation stands for
  the first time you use it, unless it is the name of a model or dataset.
- Make one factual claim per sentence. Preserve qualifications, limitations, and the direction
  and scope of comparisons. Distinguish causal claims from correlations.
- If the same measurement is reported differently, say where each value appears.
- Prefix EVERY sentence with its supporting paragraph identifiers, e.g. [P12] or [P12,P13].
  The player removes these labels before speaking. Never cite an unrelated paragraph."""


def target_words(n_words: int) -> int:
    """About an eighth of the text, at least 250 and at most 1000 words (two to seven minutes)."""
    return int(min(1000, max(250, 0.12 * n_words)) // 10 * 10)


def summarize_text(text: str, secs: list[tuple[str, list[int]]], kind: str, model: str, verify: bool = True) -> dict:
    n_words = len(text.split())
    tw = target_words(n_words)
    num_ctx = 1024 * (int(n_words * 1.45 / 1024) + 6)
    doc = f"<document>\n{text}\n</document>"
    if kind == "paper":
        names = "\n".join(f"## {t}" for t, _ in secs if t.lower() != "abstract")
        task = (f"Write a section-by-section summary of this paper of about {tw} words, and no more than {int(tw * 1.15)} words in all.\n"
                f"Start with the line '## Overview' and two or three sentences on what the paper does and finds. "
                f"Then, for each of these sections, in this order, write the section line exactly as given and "
                f"a short paragraph summarizing it; give more space to the sections that carry the main ideas "
                f"and results:\n{names}")
    else:
        task = (f"Write a summary of this book chapter of about {tw} words, and no more than {int(tw * 1.15)} words in all, as four to seven paragraphs that "
                f"follow the chapter's order. Start each paragraph with a line '## Part N' (N = 1, 2, ...).")
    msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"{doc}\n\n{task}\n\n{RULES}"}]
    t0 = time.time()
    summary = chat(model, msgs, num_ctx)["message"]["content"].strip()
    draft, issues = None, None
    if verify:
        check = ("Below is a summary of the document above. Check every sentence of it against the document. "
                 "First list, one per line, each statement that is wrong, not stated in the document, or "
                 "misleading, with the correction. Verify each paragraph ID, number, unit, baseline and limitation. "
                 "Then write the line === CORRECTED === and the full corrected "
                 "summary, in the same format and with the same section lines, changing only what is wrong.\n\n"
                 f"<summary>\n{summary}\n</summary>")
        msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": f"{doc}\n\n{check}\n\n{RULES}"}]
        out = chat(model, msgs, num_ctx + 2048, 4000)["message"]["content"]
        if "=== CORRECTED ===" in out:
            issues, fixed = (x.strip() for x in out.split("=== CORRECTED ===", 1))
            if len(fixed.split()) > 0.6 * len(summary.split()):
                draft, summary = summary, fixed
    return {"summary": summary, "draft": draft, "issues": issues, "target_words": tw, "seconds": round(time.time() - t0)}


def parse_sections(summary: str) -> list[dict]:
    """"## Title" blocks into [{title, sentences: [{text}]}]; stray markdown and labels removed."""
    secs, cur = [], None
    for line in summary.splitlines():
        m = re.match(r"\s*#+\s*(.*?)\s*#*\s*$", line)
        if m:
            cur = {"title": m.group(1).strip("* "), "text": []}
            secs.append(cur)
            continue
        if line.strip():
            if cur is None:
                cur = {"title": "", "text": []}
                secs.append(cur)
            cur["text"].append(line.strip())
    out = []
    for s in secs:
        text = " ".join(s["text"])
        text = re.sub(r"\*\*|__|^[-*•]\s+|`", "", text)
        sents = []
        hints = []
        for part in re.split(r"(\[P\d+(?:\s*[,\-–]\s*P?\d+)*\])", text):
            if part.startswith("[P") and part.endswith("]"):
                hints.extend(int(n)-1 for n in re.findall(r"\d+", part))
                continue
            for x in split_sentences(part):
                sents.append({"text": x, "hints": hints})
                hints = []
        if sents:
            out.append({"title": re.sub(r"^Part \d+$", "", s["title"]).strip(), "sentences": sents})
    return out


def summarize_doc(doc_id: str, model: str, force: bool = False, *, extractive=False, draft_path=None):
    """Create a timed-source summary. Local excerpts work without a GPU or Ollama."""
    import evidence
    from build import ensure_extracted
    data = ensure_extracted(doc_id)
    items = source_paragraphs(data)
    text, paras = document_text(data["title"], items)
    kind = "paper" if data.get("sections") else "chapter"
    method = "excerpts-v2" if extractive else "reviewed-v2" if draft_path else METHOD
    source = draft_path.read_text(encoding="utf-8-sig") if draft_path else ""
    model = "local" if extractive else "editor" if draft_path else model
    boxes = [para_boxes(data, p["keys"]) for p in paras]
    fp = hashlib.sha256(json.dumps([method, model, text, source, boxes], ensure_ascii=False).encode()).hexdigest()[:16]
    out_path = OUTPUT / doc_id / "summary.json"
    if out_path.exists() and not force:
        old = read_json(out_path)
        if old.get("source_fp") == fp:
            print(f"{doc_id}: özet güncel, atlanıyor")
            return old
        if extractive and old.get("method") != method:
            print(f"{doc_id}: mevcut özet korundu")
            return old
    secs = top_sections(items)
    allowed = {t: ids for t, ids in secs} if kind == "paper" else None
    budget = target_words(len(text.split()))
    res = {"draft": None, "issues": None}
    t0 = time.time()
    if extractive:
        sections = evidence.extractive(paras, secs, budget)
        evidence.link(sections, paras, allowed)
    else:
        if not draft_path:
            res = summarize_text(text, secs, kind, model)
            source = res["summary"]
        sections = parse_sections(source)
        # Enforce the word limit only at sentence boundaries, prioritizing
        # coverage of sections over an extra sentence in a long section.
        while sum(len(s["text"].split()) for sec in sections for s in sec["sentences"]) > int(1.15 * budget):
            longest = max(sections, key=lambda sec: len(sec["sentences"]))
            longest["sentences"].pop()
            if not longest["sentences"]:
                sections.remove(longest)
        if draft_path:
            evidence.link(sections, paras, allowed, reviewed=True)
        else:
            link_sentences(sections, paras, allowed)
    words = sum(len(s["text"].split()) for sec in sections for s in sec["sentences"])
    summary = {"id": doc_id, "title": data["title"], "model": model, "method": method, "source_fp": fp,
               "words": words, "target_words": budget, "seconds": round(time.time()-t0),
               "sections": sections, "draft": res["draft"], "issues": res["issues"],
               "paras": boxes, "questions": evidence.questions(sections)}
    write_json(out_path, summary, 1)
    print(f"  ✓ {doc_id}: {words} kelimelik özet, {len(summary['questions'])} soru")
    return summary


# ---------------------------------------------------------------- narration

def summary_words(summary: dict) -> list[dict]:
    """The words the voice reads: "Summary of <title>.", then each section's name and sentences.
    Each word knows its section and sentence (sec, sid)."""
    words = []

    def add(text, para, sec=None, sid=None):
        for t in text.split():
            words.append({"t": t, "para": para, "speak": True, "sec": sec, "sid": sid})

    title = re.sub(r"\s*\([^)]*\)", "", summary['title']).strip().rstrip('.')   # "(Vaswani et al., 2017)" is not read
    add(f"Summary of {title}.", 0)
    para = 1
    for k, sec in enumerate(summary["sections"]):
        name = re.sub(r"^\d+(\.\d+)*\s*", "", sec["title"]).strip()
        if name:
            add(name.rstrip(".:") + ".", para, k)
            para += 1
        for j, sent in enumerate(sec["sentences"]):
            add(sent["text"], para, k, j)
        para += 1
    return words


def para_times(doc_id: str, summary: dict, *, pages=None) -> list:
    """When each source paragraph starts in the text's own audio (book.json), for "listen in the text".
    A paragraph's line boxes are matched to the timed words of book.json on the same page."""
    if pages is None:
        bk = OUTPUT / doc_id / "book.json"
        if not bk.exists() and OUTPUT == PROJECT / "output" / "updated":
            bk = PROJECT / "output" / doc_id / "book.json"
        if not bk.exists():
            return [None] * len(summary["paras"])
        pages = read_json(bk)["pages"]
    out = []
    for parts in summary["paras"]:
        t = None
        for part in parts:
            words = pages[part["page"]]["words"] if part["page"] < len(pages) else []
            for x0, y0, x1, y1 in part["boxes"]:
                hits = [w["s"] for w in words if x0 - 0.002 <= w["x0"] and w["x1"] <= x1 + 0.002
                        and y0 - 0.003 <= w["y0"] and w["y1"] <= y1 + 0.003]
                if hits:
                    t = min(hits)
                    break
            if t is not None:
                break
        out.append(t)
    return out


def build_audio(doc_id: str, aligner, engine: str | None = None, voice: str | None = None, *,
                automatic=False) -> dict | None:
    """Narrate output/<id>/summary.json with the chapter's own voice: summary.m4a, and the time of every
    sentence and word in summary.json."""
    import numpy as np
    import soundfile as sf
    import build
    from common import CACHE
    from quality import encode, qc_row
    from textprep import make_chunks, para_end

    path = OUTPUT / doc_id / "summary.json"
    if automatic and path.with_name("summary.local.json").is_file():
        path = path.with_name("summary.local.json")
    audio_path = path.with_suffix(".m4a")
    if not path.exists():
        return None
    summary = read_json(path)
    if automatic and summary.get("method") != "local-excerpts":
        raise ValueError(f"{doc_id} · otomatik özet bulunamadı")
    import evidence
    for sec in summary["sections"]:
        for sent in sec["sentences"]:
            unresolved = any(set(c["values"]) - evidence.numbers(sent["text"])
                             for c in sent.get("conflicts", []))
            if sent.get("missing_numbers") or unresolved:
                raise ValueError(f"Seslendirmeden önce sayısal iddiayı kontrol edin: {sent['text']}")
    bk = OUTPUT / doc_id / "book.json"
    if not bk.exists() and OUTPUT == PROJECT / "output" / "updated":
        bk = PROJECT / "output" / doc_id / "book.json"
    book = read_json(bk) if bk.exists() else {}
    # Ses seçimi: komut satırı, sonra .env (STRUDY_VOICE_ENGINE, STRUDY_VOICE), sonra kitabın kaydı.
    chosen = os.environ.get("STRUDY_VOICE_ENGINE")
    engine = engine or chosen or book.get("engine") or "voxcpm"
    if engine not in ("voxcpm", "ming", "kokoro"):
        raise SystemExit(f"STRUDY_VOICE_ENGINE voxcpm, ming veya kokoro olmalı, {engine!r} verildi.")
    if voice is None and os.environ.get("STRUDY_VOICE") and engine == (chosen or engine):
        voice = os.environ["STRUDY_VOICE"]
    if voice is None and engine == book.get("engine"):
        voice = book.get("voice")
    voice = voice or {"voxcpm": "mix01_desc", "ming": "UK_George", "kokoro": "af_heart"}[engine]
    words = summary_words(summary)
    chunks = make_chunks(words, f"{doc_id}_sum")
    fp = hashlib.sha1(json.dumps([build.ASSEMBLY, engine, voice, [c.text for c in chunks]]).encode()).hexdigest()[:16]
    from media import playable
    if summary.get("audio_fp") == fp and playable(audio_path, summary["duration"], decode=True):
        if not book.get("fp") or summary.get("book_fp") != book["fp"]:
            summary.update(para_t0=para_times(doc_id, summary), book_fp=book.get("fp"))
            write_json(path, summary, 1)
        print(f"{doc_id}: özet sesi güncel, atlanıyor")
        return summary
    print(f"{doc_id}: özet seslendiriliyor — {len(chunks)} parça ({engine}/{voice})")
    results = build.synthesize_and_align(chunks, engine, voice, aligner)
    pieces, t, starts, ends = [], 0.0, {}, {}
    for ci, (c, r) in enumerate(zip(chunks, results)):
        wav, _ = sf.read(str(r["path"]), dtype="float32")
        wav, spans = build.sentence_pauses(wav, c, r["spans"], words)
        for (tok, wi), (s, e) in zip(c.tokens, spans):
            if s == s:                                            # not NaN
                starts[wi] = min(starts.get(wi, 1e18), t + s)
                ends[wi] = max(ends.get(wi, -1), t + e)
        pieces.append(wav)
        r["start"] = round(t, 3)
        t += len(wav) / build.OUT_SR
        r["end"] = round(t, 3)
        if ci + 1 < len(chunks):
            gap = build.GAP_TITLE if ci == 0 else build.GAP_PARA if para_end(words, c.words[-1]) else build.GAP_SENT
            pieces.append(np.zeros(int(gap * build.OUT_SR), np.float32))
            t += gap
    audio = np.concatenate(pieces)
    loud = np.abs(audio) > 1e-3
    rms = np.sqrt(np.mean(audio[loud] ** 2)) if loud.any() else 1
    audio = audio * min(10 ** (-18 / 20) / rms, 10 ** (-1 / 20) / max(np.abs(audio).max(), 1e-6))
    wav_tmp = CACHE / "chapters" / f"{doc_id}_{path.stem}_{fp}.wav"
    wav_tmp.parent.mkdir(parents=True, exist_ok=True)
    sf.write(wav_tmp, audio, build.OUT_SR, subtype="PCM_16")
    try:
        summary["loudness"] = encode(wav_tmp, audio_path)
    finally:
        wav_tmp.unlink(missing_ok=True)
    summary["book_fp"] = book.get("fp")
    # Words without a time of their own: between their neighbours; then monotonic.
    last = 0.0
    for i in range(len(words)):
        if i not in starts:
            nxt = next((starts[j] for j in range(i + 1, len(words)) if j in starts), last)
            starts[i], ends[i] = last, max(last, nxt)
        starts[i] = max(starts[i], last)
        last = starts[i]
    head = [{"t": w["t"], "s": round(starts[i], 3), "e": round(max(ends[i], starts[i]), 3)}
            for i, w in enumerate(words) if w["sec"] is None]
    summary["intro_words"] = head
    for k, sec in enumerate(summary["sections"]):
        tw = [i for i, w in enumerate(words) if w["sec"] == k and w["sid"] is None]
        sec["s"] = round(starts[tw[0]], 3) if tw else None
        for j, sent in enumerate(sec["sentences"]):
            idx = [i for i, w in enumerate(words) if w["sec"] == k and w["sid"] == j]
            sent["words"] = [{"t": words[i]["t"], "s": round(starts[i], 3), "e": round(max(ends[i], starts[i]), 3)}
                             for i in idx]
            sent["s"], sent["e"] = sent["words"][0]["s"], sent["words"][-1]["e"]
        if sec["s"] is None:
            sec["s"] = sec["sentences"][0]["s"]
    summary["para_t0"] = para_times(doc_id, summary)
    summary.update({"audio": audio_path.name, "duration": round(len(audio) / build.OUT_SR, 3), "engine": engine,
                    "voice": voice, "audio_fp": fp,
                    "qc": [qc_row(c, r) for c, r in zip(chunks, results)]})
    write_json(path, summary, 1)
    cers = [r["cer"] for r in results]
    print(f"  ✓ {doc_id}: özet {summary['duration'] / 60:.1f} dk, ortalama CER {np.mean(cers):.3f}")
    return summary


def watch_papers(writer):
    """Watch only sources/*.pdf. No background service is registered."""
    import extract_paper
    import local_summary
    import library
    previous, handled, ranker = {}, {}, None
    print("sources klasörü izleniyor. Durdurmak için Ctrl+C.", flush=True)
    try:
        while True:
            catalog, paths = extract_paper.discover_papers(extract_paper.SOURCES, extract_paper.CATALOG)
            extract_paper.PAPERS, extract_paper.PAPER_FILES = catalog, paths
            current = {}
            for doc_id, pdf in paths.items():
                try:
                    stat = pdf.stat()
                except OSError:
                    continue
                stamp = current[doc_id] = (stat.st_size, stat.st_mtime_ns)
                # Wait for two equal observations. Never re-run a failed file in a tight loop.
                if not stat.st_size or previous.get(doc_id) != stamp or handled.get(doc_id) == stamp:
                    continue
                handled[doc_id] = stamp
                path = OUTPUT/doc_id/"summary.json"
                try:
                    if path.exists() and path.stat().st_mtime_ns >= stat.st_mtime_ns and (path.parent/"topic-text.json").is_file():
                        if read_json(path).get("coverage", {}).get("version") == local_summary.VERSION:
                            continue
                    print(f"{pdf.name} · hazırlanıyor", flush=True)
                    if ranker is None:
                        ranker = local_summary.Ranker()
                    local_summary.generate(doc_id, ranker, writer)
                    if OUTPUT == PROJECT/"output"/"updated":
                        import topics
                        topics.text_edition(doc_id,ranker)
                        library.publish()
                    print(f"{pdf.name} · hazır, oynatıcıyı yenileyin.", flush=True)
                except (Exception, SystemExit) as exc:
                    print(f"{pdf.name} · işlenemedi ({exc}). Dosya değişince yeniden denenecek.", flush=True)
            previous = current
            handled = {k:v for k,v in handled.items() if k in current}
            time.sleep(3)
    except KeyboardInterrupt:
        print("İzleme durduruldu.")


def main():
    for stream in (sys.stdout, sys.stderr):        # the console may be cp1252: keep ✓ and Turkish letters
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapter", nargs="*", default=[])
    ap.add_argument("--all", action="store_true", help="every chapter of the book")
    ap.add_argument("--papers", action="store_true")
    ap.add_argument("--library", action="store_true", help="available papers and book chapters, including new sources/*.pdf")
    ap.add_argument("--watch", action="store_true", help="summarize new and changed sources/*.pdf until Ctrl+C")
    ap.add_argument("--model", help="Ollama model. With --local choose the small local writer.")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--audio", action="store_true", help="also narrate the summaries (TTS, same voice as the text)")
    ap.add_argument("--engine", choices=["voxcpm", "ming", "kokoro"])
    ap.add_argument("--voice")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--local", action="store_true", help="offline MiniLM + local Ollama questions and coverage")
    mode.add_argument("--encoders-only", action="store_true", help="offline MiniLM coverage without Ollama")
    mode.add_argument("--extractive", action="store_true", help="local source excerpts, no Ollama")
    mode.add_argument("--draft", type=Path, help="link a reviewed summary with ## headings and [P...] references")
    a = ap.parse_args()
    if a.watch:
        if a.chapter or a.all or a.papers or a.library or a.audio or a.draft or a.extractive or a.force:
            ap.error("--watch yalnızca yeni ve değişen PDF dosyalarını işler. --local veya --encoders-only seçilebilir.")
        import local_summary
        return watch_papers(None if a.encoders_only else (a.model or local_summary.WRITER))
    ids = list(a.chapter)
    if a.library:
        from extract_paper import PAPER_FILES
        papers = [k for k,p in PAPER_FILES.items() if p.is_file()]
        ids += sorted(papers, key=lambda k: (OUTPUT/k/"summary.json").exists())
        if (OUTPUT/"chapters.json").exists() or any(PROJECT.glob("*.pdf")):
            a.all = True
    if a.all:
        if not (OUTPUT / "chapters.json").exists():
            import extract
            from common import default_pdf
            extract.extract(default_pdf(), ["__none__"])
        ids += [c["id"] for c in read_json(OUTPUT / "chapters.json")]
    if a.papers:
        from extract_paper import PAPER_FILES
        ids += [k for k,p in PAPER_FILES.items() if p.is_file() or (OUTPUT/k/"extract.json").exists()]
    ids = list(dict.fromkeys(ids))
    if a.draft and len(ids) != 1:
        ap.error("--draft için tek bir bölüm seçin")
    local = a.local or a.encoders_only or not (a.model or a.extractive or a.draft)
    failed = []
    if local:
        import local_summary
        try:
            ranker = local_summary.Ranker()
        except OSError as exc:
            raise SystemExit("Yerel modeller yüklenemedi. Önce reader/setup_summary.py çalıştırın. " + str(exc))
        writer = None if a.encoders_only else (a.model or local_summary.WRITER)
        for doc_id in ids:
            try:
                first_run = not (OUTPUT/doc_id/"summary.json").exists()
                local_summary.generate(doc_id, ranker, writer, force=a.force)
                if OUTPUT == PROJECT / "output" / "updated":
                    import topics
                    topics.text_edition(doc_id,ranker)
                if first_run and OUTPUT == PROJECT / "output" / "updated":
                    import library
                    library.publish()
            except (Exception, SystemExit) as exc:
                if not a.library:
                    raise
                print(f"{doc_id} · işlenemedi ({exc})",flush=True)
                failed.append(doc_id)
        del ranker
    else:
        for doc_id in ids:
            summarize_doc(doc_id, a.model or DEFAULT_MODEL, a.force, extractive=a.extractive, draft_path=a.draft)
    if a.audio and not (local or a.extractive or a.draft):
        # The language model and the voice model do not share the graphics card: unload the first.
        req =urllib.request.Request(OLLAMA.replace("/api/chat", "/api/generate"),
                                     data=json.dumps({"model": a.model, "keep_alive": 0}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=60).read()
        except Exception:
            pass
    if a.audio:
        from align import Aligner
        aligner = Aligner()
        for doc_id in ids:
            if doc_id not in failed:
                build_audio(doc_id, aligner, a.engine, a.voice, automatic=local)
    if OUTPUT == PROJECT / "output" / "updated":
        import library
        library.publish()
    if failed:
        raise SystemExit("Özetlenemeyen kaynaklar: "+", ".join(failed))


if __name__ == "__main__":
    main()
