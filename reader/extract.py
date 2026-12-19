"""Extract chapters, page images and positioned words from a PDF (pypdfium2, Apache-2.0/BSD).

Output per chapter (output/<id>/extract.json):
  { id, title, pages: [{ pdf_page, image, width, height, words: [{t, x0, y0, x1, y1, line, para, speak, hy}] }] }
Coordinates are fractions (0..1) of the rendered page, origin top-left.
"""
from __future__ import annotations

import argparse
import ctypes
import re
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from common import EXTRACTION_VERSION, OUTPUT, default_pdf, write_json
from textprep import clean, goes_on

TARGET_H = 2000   # rendered page height in pixels (this PDF has small, e-book sized pages)


# ---------------------------------------------------------------- words on a page
def page_words(page) -> tuple[list[dict], float, float]:
    """Positioned words with line and paragraph ids, in reading order."""
    W, H = page.get_size()
    tp = page.get_textpage()
    n = tp.count_chars()
    words: list[dict] = []
    cur = None

    def close():
        nonlocal cur
        if cur and cur["t"].strip():
            words.append(cur)
        cur = None

    ox, oy = ctypes.c_double(), ctypes.c_double()
    hi = None
    for i in range(n):
        code = pdfium_c.FPDFText_GetUnicode(tp.raw, i) or 32
        # Characters outside the BMP (math italics, emoji) come as two UTF-16 halves with one box.
        if 0xD800 <= code < 0xDC00:
            hi = code
            continue
        if 0xDC00 <= code < 0xE000:
            code = 0x10000 + ((hi - 0xD800) << 10) + (code - 0xDC00) if hi else 0xFFFD
        hi = None
        ch = chr(code)
        if ch == "\x02" or (ch != "-" and pdfium_c.FPDFText_IsHyphen(tp.raw, i)):
            ch = "-"                                     # line-end hyphen pdfium reports as U+0002
        if ch.isspace() or ch in "\x00\ufffe\uffff":
            close()
            continue
        l, b, r, t = tp.get_charbox(i)
        if r <= l or t <= b:          # generated/invisible char without a box
            close()
            continue
        pdfium_c.FPDFText_GetCharOrigin(tp.raw, i, ox, oy)
        base = oy.value                                  # baseline: same for '.', ',', 'y', 'T'
        # The loose box spans the font's ascent..descent: the same height for every glyph of a
        # font, so it gives a clean text band. (FPDFText_GetFontSize ignores the text matrix
        # and can be several times too large.)
        _, lb, _, lt = tp.get_charbox(i, loose=True)
        size = (lt - lb) if lt > lb else (t - b)
        b, t = min(b, lb), max(t, lt)
        if cur is not None:
            # A baseline jump or a big horizontal gap also ends a word (no generated space there).
            same_line = abs(base - cur["base"]) < 0.5 * max(cur["size"], size)
            gap = l - cur["x1"]
            # "568.A": sentence punctuation directly followed by a capital, with no space char.
            glued = ch.isupper() and len(cur["t"]) > 1 and cur["t"][-1] in ".!?;:" \
                and cur["t"][-2].isalnum() and not re.search(r"(^|\.)[A-Za-z]\.$", cur["t"])
            if not same_line or gap > 0.3 * size or gap < -1.5 * size or glued:
                close()
        if cur is None:
            cur = {"t": "", "x0": l, "x1": r, "y0": b, "y1": t, "base": base, "size": size,
                   "bold": pdfium_c.FPDFText_GetFontWeight(tp.raw, i) >= 600}
        # PDF text often encodes a raised exponent as ordinary glyphs. Keep the
        # actual character sequence too. Do not infer powers from a minus sign alone.
        cur.setdefault("raw", "")
        cur["raw"] += ch
        if (ch in "−-+0123456789" and re.fullmatch(r"\d+(?:\.\d+)?", cur["t"])
                and base - cur["base"] > 0.25 * cur["size"] and size < .90 * cur["size"]):
            cur["t"] += "^"
        cur["t"] += ch
        cur["x0"] = min(cur["x0"], l); cur["x1"] = max(cur["x1"], r)
        cur["y0"] = min(cur["y0"], b); cur["y1"] = max(cur["y1"], t)
    close()
    tp.close()

    # Lines: consecutive words sharing a baseline.
    line = -1
    prev = None
    for w in words:
        if prev is None or abs(w["base"] - prev["base"]) > 0.5 * max(prev["size"], w["size"]) \
                or w["x0"] < prev["x0"] - 1:
            line += 1
        w["line"] = line
        w["h"] = w["size"]
        prev = w
    # Even out box heights per line so highlights look like a text band, not ragged glyph boxes.
    for ln in {w["line"] for w in words}:
        lw = [w for w in words if w["line"] == ln]
        top = max(w["y1"] for w in lw)
        bot = min(w["y0"] for w in lw)
        for w in lw:
            w["y0"], w["y1"] = bot, top
    _paragraphs(words, W)

    out = []
    for w in words:
        out.append({
            "t": clean(w["t"]), "raw": w["raw"],
            "x0": round(w["x0"] / W, 5), "x1": round(w["x1"] / W, 5),
            "y0": round((H - w["y1"]) / H, 5), "y1": round((H - w["y0"]) / H, 5),
            "line": w["line"], "para": w["para"], "speak": True, "hy": False,
            "fs": round(w["size"], 2), "bold": w["bold"],
        })
    _mark_hyphens(out)
    _mark_unspoken(out)
    return out, W, H


def _paragraphs(words: list[dict], page_w: float) -> None:
    """New paragraph on first-line indent, a larger vertical gap, or after a short last line.

    On two-column pages each column gets its own margins and line spacing, and a paragraph
    may continue from the bottom of the left column to the top of the right one."""
    lines: dict[int, list[dict]] = {}
    for w in words:
        lines.setdefault(w["line"], []).append(w)
    if not lines:
        return
    keys = sorted(lines)
    x0 = {k: min(w["x0"] for w in lines[k]) for k in keys}
    x1 = {k: max(w["x1"] for w in lines[k]) for k in keys}
    narrow = sum(0.2 * page_w < x1[k] - x0[k] < 0.48 * page_w for k in keys)
    two_col = len(keys) >= 10 and narrow > 0.35 * len(keys)
    col = {k: (2 if x1[k] - x0[k] > 0.55 * page_w else int((x0[k] + x1[k]) / 2 > page_w / 2)) if two_col else 0
           for k in keys}
    tops = {k: max(w["y1"] for w in lines[k]) for k in keys}
    stats = {}
    for c in set(col.values()):
        ks = [k for k in keys if col[k] == c]
        lefts, rights = sorted(x0[k] for k in ks), sorted(x1[k] for k in ks)
        gaps = sorted(tops[a] - tops[b] for a, b in zip(ks, ks[1:]) if tops[a] > tops[b])
        stats[c] = (lefts[len(lefts) // 10], rights[int(len(rights) * 0.9)], gaps[len(gaps) // 2] if gaps else 0)
    para = 0
    for j, k in enumerate(keys):
        ln = lines[k]
        if j > 0:
            pk = keys[j - 1]
            margin_l, _, typical = stats[col[k]]
            margin_r = stats[col[pk]][1]
            lh = max(w["h"] for w in ln)
            same_col = col[k] == col[pk]
            # A line set flush with the one above is not a first-line indent, even when the whole
            # block is indented (an abstract, a quotation).
            aligned = same_col and abs(x0[k] - x0[pk]) < 0.5 * lh
            indent = x0[k] - margin_l > 0.8 * lh
            if indent and aligned:
                # Flush with the line above in an indented block (an abstract, a quotation, a list of
                # examples): a new paragraph only where the line above closed a sentence, and either
                # stopped well short of the block's right edge or this line closes one too (a list of
                # one-line items).
                near = max(x1[q] for q in keys[max(0, j - 3): j + 2] if col[q] == col[pk])
                closes = lambda q: bool(re.search(r"[.!?:]['\")\]\u201d\u2019]*$", lines[q][-1]["t"]))
                indent = closes(pk) and (x1[pk] < near - 2 * lh or closes(k))
            big_gap = same_col and typical and (tops[pk] - tops[k]) > 1.45 * typical
            short_prev = x1[pk] < margin_r - 4 * lh
            # A line that goes on with the sentence of the line before (it opens with a lowercase word,
            # or that one ended on "the", "and"...): no indent, short line or column change makes that
            # a paragraph.
            col_change = not same_col and 2 in (col[k], col[pk])
            if big_gap or ((indent or short_prev or col_change) and not goes_on(lines[pk][-1]["t"], ln[0]["t"])):
                para += 1
        for w in ln:
            w["para"] = para


def _mark_hyphens(words: list[dict]) -> None:
    """A word ending in '-' at a line end, followed by a lowercase word: a split word."""
    for a, b in zip(words, words[1:]):
        if b["line"] != a["line"] and re.search(r"[A-Za-z]-$", a["t"]) and not a["t"].endswith("--") \
                and re.match(r"[a-z]", b["t"]):
            a["hy"] = True


def _mark_unspoken(words: list[dict]) -> None:
    """Figure labels ('Figure 3' alone on a line) and stray page numbers are not read."""
    by_line: dict[int, list[dict]] = {}
    for w in words:
        by_line.setdefault(w["line"], []).append(w)
    for ln in by_line.values():
        text = " ".join(w["t"] for w in ln)
        if re.fullmatch(r"(Figure|Table)\s+\d+[a-z]?", text) or re.fullmatch(r"\d{1,3}", text):
            for w in ln:
                w["speak"] = False


# ---------------------------------------------------------------- chapters
def first_line(words: list[dict], n: int = 1) -> str:
    """Text of the first n lines of a page."""
    if not words:
        return ""
    lines = sorted({w["line"] for w in words})[:n]
    return " ".join(w["t"] for w in words if w["line"] in lines).strip()


def toc_end(doc, max_pages: int = 12) -> int:
    """Index of the last table-of-contents page (chapters start after it)."""
    seen_contents = False
    for i in range(min(max_pages, len(doc))):
        lines = [clean(s).strip() for s in doc[i].get_textpage().get_text_range().splitlines()]
        seen_contents = seen_contents or "Contents" in lines
        if seen_contents and any(s in ("Index", "Notes", "Acknowledgments") for s in lines):
            return i
    return 0


def toc_titles(doc, max_pages: int = 12) -> list[str]:
    """Chapter titles from the table of contents, one entry per line:
    'Introduction', '1. Title', ..., 'Conclusions', 'Appendix A: ...'."""
    lines = []
    for i in range(min(max_pages, len(doc))):
        lines += [clean(s).strip() for s in doc[i].get_textpage().get_text_range().splitlines()]
    titles, expect, in_toc = [], 1, False
    for s in lines:
        if s == "Contents":
            in_toc = True
            continue
        if not in_toc:
            continue
        m = re.fullmatch(r"(\d{1,2})\. (.+)", s)
        if m and int(m.group(1)) == expect:
            titles.append(m.group(2)); expect += 1
        elif s in ("Introduction", "Conclusions") or s.startswith("Appendix"):
            titles.append(s.split(":")[0])
        elif s in ("Acknowledgments", "Notes", "Index"):
            break
    return titles


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def find_chapters(doc, page_cache) -> list[dict]:
    titles = toc_titles(doc)
    chapters, start = [], toc_end(doc) + 1
    for k, title in enumerate(titles):
        key = norm(title)
        for p in range(start, len(doc)):
            words = page_cache(p)
            fl, fl2 = norm(first_line(words)), norm(first_line(words, 2))
            if fl and (fl == key or fl2 == key or (len(key) > 6 and (fl.startswith(key) or fl2.startswith(key)))):
                chapters.append({"title": title, "start": p})
                start = p + 1
                break
    for c, nxt in zip(chapters, chapters[1:] + [None]):
        c["end"] = (nxt["start"] if nxt else _back_matter(doc, page_cache, c["start"])) - 1
    # Drop trailing part-divider pages ("Part 2", "Heuristics and Biases") from a chapter's range.
    for c in chapters:
        while c["end"] > c["start"] and _is_divider(page_cache(c["end"])):
            c["end"] -= 1
    numbered = 0
    for c in chapters:
        if c["title"] in ("Introduction", "Conclusions") or c["title"].startswith("Appendix"):
            c["id"] = norm(c["title"])[:12]
            c["label"] = c["title"]
        else:
            numbered += 1
            c["id"] = f"ch{numbered:02d}"
            c["label"] = f"{numbered}. {c['title']}"
    return chapters


def _is_divider(words) -> bool:
    return len(words) <= 6


def _back_matter(doc, page_cache, after: int) -> int:
    for p in range(after + 1, len(doc)):
        if first_line(page_cache(p)) in ("Acknowledgments", "Notes", "Index"):
            return p
    return len(doc)


# ---------------------------------------------------------------- main
def extract(pdf: Path, which: list[str] | None) -> list[dict]:
    doc = pdfium.PdfDocument(str(pdf))
    cache: dict[int, tuple] = {}

    def page_cache(p):
        if p not in cache:
            cache[p] = page_words(doc[p])
        return cache[p][0]

    chapters = find_chapters(doc, page_cache)
    write_json(OUTPUT / "chapters.json", [{k: c[k] for k in ("id", "label", "start", "end")} for c in chapters], 1)
    done = []
    for c in chapters:
        if which and c["id"] not in which:
            continue
        out_dir = OUTPUT / c["id"]
        (out_dir / "pages").mkdir(parents=True, exist_ok=True)
        pages = []
        for p in range(c["start"], c["end"] + 1):
            words = page_cache(p)
            if not words:
                continue
            _, W, H = cache[p]
            img_rel = f"pages/p{p + 1:03d}.png"
            img_path = out_dir / img_rel
            scale = TARGET_H / H
            if not img_path.exists():
                pil = doc[p].render(scale=scale).to_pil()
                pil.save(img_path, optimize=True)
            pages.append({"pdf_page": p + 1, "image": img_rel,
                          "width": round(W * scale), "height": round(H * scale), "words": words})
        # Paragraph ids are per page; make them chapter-global, joining a paragraph that runs
        # across a page break (page starts without indent and previous page ended mid-sentence).
        base = 0
        for pi, pg in enumerate(pages):
            if pi > 0 and pg["words"] and pages[pi - 1]["words"]:
                last = pages[pi - 1]["words"][-1]
                continues = not re.search(r"[.!?:\"']$", last["t"])
                offset = base - 1 if continues else base
            else:
                offset = base
            for w in pg["words"]:
                w["para"] += offset
            base = (max(w["para"] for w in pg["words"]) + 1) if pg["words"] else base
        data = {"id": c["id"], "title": c["label"], "pages": pages, "version": EXTRACTION_VERSION}
        write_json(out_dir / "extract.json", data)
        done.append(data)
        print(f"{c['id']}: {c['label']}  (PDF sayfa {c['start'] + 1}-{c['end'] + 1}, "
              f"{sum(len(p['words']) for p in pages)} kelime)")
    return done


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", type=Path, default=None)
    ap.add_argument("--only", nargs="*", help="chapter ids, e.g. ch01 introduction")
    a = ap.parse_args()
    extract(a.pdf or default_pdf(), a.only)
