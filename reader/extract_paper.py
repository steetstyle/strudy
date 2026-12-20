"""Extract research papers (sources/*.pdf) in the same format as the book chapters.

One paper = one "chapter" (output/<id>/extract.json, page PNGs), listed in output/papers.json.
On top of extract.page_words this marks as not spoken (still shown, never highlighted):
  - the arXiv stamp in the left margin (dropped), running headers/footers, page numbers
  - text inside figures (image and form objects), table bodies (rows split by wide gaps or mostly numbers)
  - the reference list (from the References heading to the first appendix heading)
  - e-mail addresses and URLs, and glyphs the PDF does not map to text
Read: title, authors, body, footnotes, figure/table captions, in-text citations, equations, appendices.
"""
from __future__ import annotations

import argparse
import hashlib
import re
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from common import EXTRACTION_VERSION, OUTPUT, PROJECT, write_json
from extract import TARGET_H, page_words
from textprep import ends_sentence, goes_on

SOURCES = PROJECT / "sources"
GROUP = "Makaleler"
# id (file name in sources/), label shown in the player
CATALOG = [
    ("p03_vaswani2017", "Attention Is All You Need (Vaswani et al., 2017)"),
    ("p04_bayram2025", "Tokens with Meaning: Hybrid Tokenization for Turkish (Bayram et al., 2025)"),
    ("p05_shi2022", "Language Models are Multilingual Chain-of-Thought Reasoners (Shi et al., 2022)"),
    ("p07_wei2022", "Chain-of-Thought Prompting Elicits Reasoning (Wei et al., 2022)"),
    ("p08_zhang2024", "How Language Model Hallucinations Can Snowball (Zhang et al., 2024)"),
    ("p09_huang2024", "LLMs Cannot Self-Correct Reasoning Yet (Huang et al., 2024)"),
    ("p10_pope2023", "Efficiently Scaling Transformer Inference (Pope et al., 2023)"),
    ("p11_hendrycks2021", "Measuring Massive Multitask Language Understanding (Hendrycks et al., 2021)"),
    ("p12_rein2024", "GPQA: A Graduate-Level Google-Proof Q&A Benchmark (Rein et al., 2024)"),
    ("p13_wang2024", "SciBench (Wang et al., 2024)"),
    ("p14_lewis2020", "Retrieval-Augmented Generation (Lewis et al., 2020)"),
]

def discover_papers(folder, catalog):
    """Keep the original ids. Uncatalogued file names may contain spaces and URL punctuation."""
    paths = {key:folder / f"{key}.pdf" for key,_ in catalog}
    extra = []
    for pdf in sorted(folder.glob("*.pdf")):
        if pdf in paths.values() or not pdf.is_file():
            continue
        key = "paper_" + hashlib.sha256(pdf.name.encode("utf-8")).hexdigest()[:16]
        paths[key] = pdf
        extra.append((key,pdf.stem.replace("_"," ")))
    return [*catalog,*extra],paths


PAPERS, PAPER_FILES = discover_papers(SOURCES, CATALOG)

REF_HEAD = re.compile(r"(\d+\.?\s+)?(references|bibliography|literature cited)", re.I)
APPX_HEAD = re.compile(r"(appendix|appendices|supplementary|supplemental)\b|[A-H](\.\d+)?\.?\s+[A-Z][A-Za-z]", re.I)
EQ_NUM = re.compile(r"\((?:[A-Z]\.)?\d{1,2}[a-z]?\)[.,]?")
CELL = re.compile(r"[(]?[+−±]?\d+(\.\d+)?%?[)]?|[(][-+−]\d+(\.\d+)?[)]|[–—]|\d+/\d+|\.\d+")
LINK_PART = re.compile(r"[.@/:]?[\w.@/:%?=&#~+-]*[,;]?")
LINK = re.compile(r"\S+@\S+|https?://|^https?:?$|^@\w|www\.|\.(com|org|edu|net|io)\b|github\.|\{.*,.*\}@|"
                  r"arXiv:\s*\d|^(abs/)?\d{4}\.\d{4,5}(v\d+)?[.,;]?$|^doi:?$|^10\.\d{4,}/", re.I)
ALGO_LINE = re.compile(r"\d{1,3}:|(Input|Output|Require|Ensure|procedure|function)\b")
VENUE = re.compile(r"\d+(st|nd|rd|th)\s+(Annual\s+)?(Conference|Workshop|Symposium)\b|Proceedings of|Published as a|"
                   r"Preprint\b|Under review|Copyright|©|grants? permission|licensed under", re.I)
NUMERIC = re.compile(r"[-+±(]?\d[\d.,]*%?[)*†‡]?|[-–—✓✗]|n/a|N/A")


def _object_rects(page, W: float, H: float) -> list[tuple]:
    """Bounding boxes (PDF units) of images and form XObjects: figure areas."""
    rects = []
    for obj in page.get_objects(max_depth=1):
        if obj.type not in (pdfium_c.FPDF_PAGEOBJ_IMAGE, pdfium_c.FPDF_PAGEOBJ_FORM):
            continue
        l, b, r, t = obj.get_bounds()
        if (r - l) * (t - b) < 0.6 * W * H and (r - l) > 20 and (t - b) > 20:
            rects.append((l / W, 1 - t / H, r / W, 1 - b / H))
    return rects


def _lines(words):
    by = {}
    for w in words:
        by.setdefault(w["line"], []).append(w)
    return by


def _mark_page(words: list[dict], rects: list[tuple], W: float, first: bool = False) -> list[dict]:
    words = [w for w in words if w["x1"] > 0.085]               # arXiv stamp in the left margin
    # A figure box of one column that pokes a little past the gutter would swallow the first or
    # last words of the other column's lines: clip it at the middle of the page.
    rects = [(l, t, 0.495 if (l + r) / 2 < 0.5 and 0.5 < r < 0.62 else r, b) for l, t, r, b in rects]
    rects = [(0.505 if (l + r) / 2 > 0.5 and 0.38 < l < 0.5 else l, t, r, b) for l, t, r, b in rects]
    body = sorted(w["fs"] for w in words) or [10]
    body_fs = body[len(body) // 2]
    front = first                       # title block of page 1 (authors sit in wide-gap rows): no table rule
    for ln in _lines(words).values():
        text = " ".join(w["t"] for w in ln)
        if front and re.fullmatch(r"\d*\.?\s*abstract\.?", text.strip(), re.I):
            front = False
        caption = re.match(r"(Figure|Fig\.|Table)\s*\d+", text)
        if re.search(r"(\.\s*){5,}", text):            # "A.1 Textbook Sources . . . . . 12": contents line
            for w in ln:
                w["speak"] = False
            continue
        # Figure interiors: words inside an image/form object, unless they form a caption line.
        for w in ln:
            cx, cy = (w["x0"] + w["x1"]) / 2, (w["y0"] + w["y1"]) / 2
            if not caption and any(l <= cx <= r and t <= cy <= b for l, t, r, b in rects):
                w["speak"] = False
                w["fig"] = True
        # A figure box that reaches a little into the next column catches the edge words of body
        # lines ("nificantly", "happens,"): a line that is mostly outside every box is text.
        inside = [w for w in ln if w.get("fig")]
        if inside and len(ln) - len(inside) >= 4 and len(inside) <= 0.3 * len(ln):
            for w in inside:
                w["speak"] = True
                w.pop("fig")
        # Table rows: several wide gaps inside the line, or mostly numeric cells.
        gaps = [b["x0"] - a["x1"] for a, b in zip(ln, ln[1:])]
        wide = sum(g > 2.0 * body_fs / W for g in gaps)          # gaps are page fractions, fs in points
        nums = sum(bool(NUMERIC.fullmatch(w["t"])) for w in ln)
        run = best = 0
        for w in ln:                                   # numbers side by side with nothing between them
            run = run + 1 if CELL.fullmatch(w["t"]) else 0
            best = max(best, run)
        if not caption and not front and ((wide >= 2 and len(ln) >= 3) or (len(ln) >= 3 and nums / len(ln) >= 0.6)
                                          or best >= 3 or (len(ln) >= 2 and nums == len(ln) and wide >= 1)):
            for w in ln:
                w["speak"] = False
                w["tab"] = True
    for w in words:
        if LINK.search(w["t"]) or re.fullmatch(r"[�-]+[.,;:]?", w["t"]):
            w["speak"] = False
            w["link"] = bool(LINK.search(w["t"]))
        w["t"] = re.sub(r"(?<=\d)\s*�\s*(?=\d)", "×", w["t"])
    # An address split across font runs ("avaswani@google" "." "com"): pieces glued to a silenced
    # link stay silent too.
    for ln in _lines(words).values():
        for a, b in zip(ln, ln[1:]):
            joined = a["t"][-1:] in "./@-:" or b["t"][:1] in "./@:" or "/" in b["t"]
            if a.get("link") and joined and LINK_PART.fullmatch(b["t"]) \
                    and b["x0"] - a["x1"] < 0.8 * b["fs"] / W:
                b["speak"] = False
                b["link"] = True
        for a, b in reversed(list(zip(ln, ln[1:]))):              # "jeffhj" "@illinois": the user name too
            if b.get("link") and b["t"][:1] in "@." and re.fullmatch(r"[{\w.-]+", a["t"]) \
                    and b["x0"] - a["x1"] < 0.8 * b["fs"] / W:
                a["speak"] = False
                a["link"] = True
    # Vertical text (rotated axis labels): one letter per line, stacked in a column.
    singles = [w for w in words if w.get("speak", True) and len(w["t"]) == 1 and w["t"].isalpha()
               and sum(1 for x in words if x["line"] == w["line"]) == 1]
    for w in singles:
        if sum(1 for x in singles if x is not w and abs(x["x0"] - w["x0"]) < 0.006 and abs(x["y0"] - w["y0"]) < 0.04) >= 2:
            w["speak"] = False
    # Equation numbers: "(1)" closing a line, set apart from the formula by a wide gap
    # (or alone on its line when the formula itself is an image).
    for ln in _lines(words).values():
        sp = [w for w in ln if w.get("speak", True)]
        if sp and EQ_NUM.fullmatch(sp[-1]["t"]) and (
                len(sp) == 1 or sp[-1]["x0"] - sp[-2]["x1"] > 2.0 * sp[-1]["fs"] / W):
            sp[-1]["speak"] = False
    # Program output set as data, a list of quoted tokens over several lines
    # (["At" , "asöz" , "leri" , ...]): not read.
    lns = list(_lines(words).values())
    i = 0
    while i < len(lns):
        text = " ".join(w["t"] for w in lns[i])
        if not (re.match(r'\[\s*"', text) and text.count('"') >= 6):
            i += 1
            continue
        j = i
        while True:
            for w in lns[j]:
                w["speak"] = False
            if "]" in " ".join(w["t"] for w in lns[j]) or j + 1 >= len(lns) or j - i > 30 \
                    or " ".join(w["t"] for w in lns[j + 1]).count('"') < 2:
                break
            j += 1
        i = j + 1
    # Ligature glyphs of a figure that came out on lines of their own ("rt", "fb", "ffi"): not words.
    for ln in _lines(words).values():
        if all(re.fullmatch(r"ff?[iltb]?|[rt]t?|fb", w["t"]) for w in ln):
            for w in ln:
                w["speak"] = False
    _mark_algorithms(words)
    _mark_table_heads(words, W)
    _table_blocks(words)
    if first:
        _mark_notices(words)
    # A summation sign set in a math font comes out as "P" glued to its upper limit ("Pdk" "i=1").
    for a, b in zip(words, words[1:]):
        if re.fullmatch(r"P[a-z]{0,3}", a["t"]) and re.match(r"[a-z]=\d", b["t"]):
            a["t"] = "sum"
    return words


def _sorted_lines(words):
    return sorted(_lines(words).values(), key=lambda l: (l[0]["y0"], l[0]["x0"]))


def _mfs(ln):
    return sorted(w["fs"] for w in ln)[len(ln) // 2]


def _mark_algorithms(words: list[dict]) -> None:
    """Pseudocode boxes ("Algorithm 1 ..." and its numbered lines) are not read."""
    lines = _sorted_lines(words)
    for i, ln in enumerate(lines):
        if not re.match(r"Algorithm\s*\d+\b", " ".join(w["t"] for w in ln)):
            continue
        below = [l for l in lines[i + 1:] if _overlap(l, ln) and l[0]["y0"] > ln[0]["y0"]]
        if not below or not ALGO_LINE.match(below[0][0]["t"]) or below[0][0]["y0"] - ln[0]["y0"] > 0.04:
            continue                                   # "Algorithm 1 shows ..." in running text
        block, last, pitch, fs = [ln], ln, None, _mfs(below[0])
        for nx in below:
            gap = nx[0]["y0"] - last[0]["y0"]
            if abs(_mfs(nx) - fs) > 0.7 or (pitch and gap > 1.8 * pitch) or gap > 0.04:
                break
            pitch = pitch or gap
            block.append(nx)
            last = nx
        for l in block:
            for w in l:
                w["speak"] = False


def _mark_table_heads(words: list[dict], W: float) -> None:
    """Header rows and row labels of a table (its number rows are already silent): a line of short
    cells set far apart just above the rows ("Model  NQ  TQA  WQ"), a cell beside such a header
    ("Model"), or a label between two rows ("(A)", "Book")."""
    lines = _sorted_lines(words)
    rows = [l for l in lines if any(w.get("tab") for w in l)]
    if not rows:
        return
    near = lambda l, r, lo, hi: lo < r[0]["y0"] - l[0]["y0"] < hi and _overlap(l, r)
    heads = []
    for _ in range(3):                                 # headers can be two or three lines deep
        for l in lines:
            if l in rows or not all(w["speak"] for w in l) or CAPTION.match(" ".join(w["t"] for w in l)):
                continue
            gaps = [b["x0"] - a["x1"] for a, b in zip(l, l[1:])]
            cells = len(l) >= 2 and min(gaps) > 0.9 * _mfs(l) / W
            short = len(l) <= 2 and l[-1]["x1"] - l[0]["x0"] < 0.15
            between = any(near(r, l, 0, 0.03) for r in rows) and any(near(l, r, 0, 0.03) for r in rows)
            above = any(near(l, r, 0, 0.035) for r in rows)
            beside = any(abs(h[0]["y0"] - l[0]["y0"]) < 0.02 for h in heads)
            if (short and (between or (above and beside))) or (cells and (above or between)):
                for w in l:
                    w["speak"] = False
                    w["tab"] = True
                rows.append(l)
                heads.append(l)


def _table_blocks(words):
    """Complete short, captioned tabular runs. Retain the cells as evidence."""
    lines = list(_lines(words).values())
    for i, caption in enumerate(lines):
        title = " ".join(w["t"] for w in caption)
        m = re.match(r"Table\s+(\d+)[.:]", title, re.I)
        if not m:
            continue
        # Allow a wrapped caption. A run must have multiple numeric rows and
        # either existing table marks or a recurrent column of numeric values.
        block = []
        for row in lines[i+1:]:
            y = row[0]["y0"]
            delta = y - (block[-1][0] if block else caption[0])["y0"]
            text = " ".join(w["t"] for w in row)
            if delta < -.015 or delta > (.035 if block else .06) or CAPTION.match(text):
                break
            marked = any(w.get("tab") for w in row)
            if not marked and (len(row) > 9 or re.search(r"[.!?]$", text)):
                if not block and delta < .03:
                    continue
                break
            if not marked and (len(row) > 5 and row[-1]["x1"] - row[0]["x0"] > .5):
                break
            block.append(row)
        numeric = [row for row in block if CELL.fullmatch(row[-1]["t"]) or
                   re.fullmatch(r"\d+\^[−-]?\d+", row[-1]["t"])]
        if len(numeric) < 2:
            continue
        aligned = any(sum(abs(r[-1]["x0"] - row[-1]["x0"]) < .015 for r in numeric) >= 3
                      for row in numeric)
        if not aligned and sum(any(w.get("tab") for w in r) for r in block) < 2:
            continue
        # Stop at the last numeric/marked row so subsequent prose is never appended.
        end = max(j for j, r in enumerate(block) if r in numeric or any(w.get("tab") for w in r))
        for row in block[:end+1]:
            for w in row:
                w.update(tab=True, speak=False, table_id=m[1])


def _mark_notices(words: list[dict]) -> None:
    """First page: the venue line ("31st Conference on ...") and permission notices are not read."""
    lines = _sorted_lines(words)
    for i, ln in enumerate(lines):
        y = ln[0]["y0"]
        if (y < 0.2 or y > 0.85) and VENUE.search(" ".join(w["t"] for w in ln)):
            group, last = [ln], ln
            for nx in lines[i + 1:]:                   # the notice's next lines (same block)
                if not _overlap(nx, last) or nx[0]["y0"] - last[0]["y0"] > 0.025:
                    break
                group.append(nx)
                last = nx
            for l in group:
                for w in l:
                    w["speak"] = False


def _mark_running(pages: list[list[dict]]) -> None:
    """Lines that repeat near the top/bottom of many pages (running heads, footers)."""
    seen = {}
    for pi, words in enumerate(pages):
        for ln in _lines(words).values():
            y = ln[0]["y0"]
            if y < 0.08 or y > 0.92:
                key = re.sub(r"\d+", "#", " ".join(w["t"] for w in ln)).strip()
                seen.setdefault(key, set()).add(pi)
    common = {k for k, v in seen.items() if len(v) >= max(2, 0.3 * len(pages))}
    for words in pages:
        for ln in _lines(words).values():
            key = re.sub(r"\d+", "#", " ".join(w["t"] for w in ln)).strip()
            if key in common or re.fullmatch(r"#", key):
                for w in ln:
                    w["speak"] = False


def _mark_references(pages: list[list[dict]]) -> tuple[int, int] | None:
    """Mark (w["ref"]) everything from the References heading up to the first appendix heading:
    the list is read only when the listener asks for it (player setting), never inside the text."""
    in_refs, start = False, None
    for pi, words in enumerate(pages):
        if pi < 1 and not in_refs:
            continue
        for ln in _lines(words).values():
            text = " ".join(w["t"] for w in ln).strip()
            if not in_refs:
                if REF_HEAD.fullmatch(text) and (ln[0]["bold"] or ln[0]["fs"] > 1.05 * _median_fs(words)):
                    in_refs, start = True, pi
            elif any(w["speak"] or w.get("fig") for w in ln):  # a running head is never a heading
                styled = all(w["bold"] for w in ln) or ln[0]["fs"] > 1.1 * _median_fs(words)
                no_year = not re.search(r"\(\d{4}\)|\d{4}[a-z]?\.", text)
                # Appendix-like heading, or any short fully-bold/large heading line after the list.
                head = styled and no_year and len(ln) <= 14 and (APPX_HEAD.match(text) or len(ln) <= 6)
                if head or CAPTION.match(text):                 # an appendix may open with a table
                    return start, pi
            if in_refs:
                for w in ln:
                    w["ref"] = True
    return (start, len(pages)) if in_refs else None


def _ref_entries(pages: list[dict]) -> None:
    """One paragraph per entry of the reference list, so each is read as a unit and the line breaks
    inside an entry ("Chelsea / Finn") are not. An entry starts at its label ("[13]", read "13.")
    or, in a list set with a hanging indent, at a line flush with the column's left edge; a list
    with neither keeps the paragraphs the layout gave it. "URL" before a (silent) link is not read."""
    lines = []                                       # (column key, words), in reading order
    for pi, pg in enumerate(pages):
        by_line: dict[int, list] = {}
        for w in pg["words"]:
            if w.get("ref"):
                by_line.setdefault(w["line"], []).append(w)
        lines += [((pi, ln[0]["x0"] >= 0.5), ln) for ln in by_line.values()]
    if not lines:
        return
    label = re.compile(r"\[\d+\]")
    numbered = sum(bool(label.fullmatch(ln[0]["t"])) for _, ln in lines) >= 5
    edge: dict = {}
    for c, ln in lines:
        edge[c] = min(edge.get(c, 1.0), ln[0]["x0"])
    hung = {c: sum(ln[0]["x0"] > edge[c] + 0.008 for d, ln in lines if d == c) /
            sum(1 for d, _ in lines if d == c) for c in edge}
    nid = max(w["para"] for pg in pages for w in pg["words"]) + 1
    cur, prev_para, in_link = None, None, False
    for c, ln in lines:
        text = " ".join(w["t"] for w in ln).strip()
        if REF_HEAD.fullmatch(text) or cur is None:
            start = True
        elif numbered:
            start = bool(label.fullmatch(ln[0]["t"]))
        elif hung[c] > 0.15:
            start = ln[0]["x0"] <= edge[c] + 0.008
        else:
            start = ln[0]["para"] != prev_para
        prev_para = ln[0]["para"]
        if start:
            cur, nid, in_link = nid, nid + 1, False
        for w in ln:
            w["para"] = cur
            # A web address ends an entry ("2021. URL https://arxiv.org/abs/2108.07732."), and the
            # rest of the entry is more of it, split into pieces ("2", "108", ".", "07732.").
            # An arXiv number ("arXiv:2108.07732, 2021.") is not an address: it is silent on its own.
            t = w["t"]
            if t in ("URL", "URL:") or re.match(r"(https?\b|www\.|//|doi:?$|(github|arxiv|huggingface)\.?$)", t, re.I) \
                    or re.search(r"\w\.\w+/|^(com|org|net|io|edu)/|\w/\w+/", t):
                in_link = True
            if in_link or re.fullmatch(r"\[[a-z]{2}(\.[A-Z]{2})?\][.,;]?", t):      # "[cs]", "[cs.CL]"
                w["speak"] = False
            if t.rstrip(":") in ("ISSN", "ISBN") or re.fullmatch(r"\d{4}-\d{3}[\dX][.,]?|[\d-]{13,17}[.,]?", t):
                w["speak"] = False                                               # "ISSN 1554-0669."
        if numbered and label.fullmatch(ln[0]["t"]):
            ln[0]["t"] = ln[0]["t"][1:-1] + "."


CITE_OPEN = re.compile(r"([(]?)\[(\d*)(?:[,\u2013\u2014-]\d*)*([\],\u2013\u2014-]?)(.*)")
CITE_MID = re.compile(r"\d+(?:[,\u2013\u2014-]\d*)*[,\u2013\u2014-]?|[\s\u0300-\u036f]+")  # or a stray accent
CITE_END = re.compile(r"\d+\](.*)")


def _mark_citations(pages: list[list[dict]], refs: tuple[int, int] | None) -> int:
    """Numbered in-text citations ("[13]", "[35, 5].") are marked (w["cite"] = its number) so the
    player can skip them, but only when the reference list itself is numbered: elsewhere "[0, 1]"
    is an interval."""
    if not refs:
        return 0
    labels = sum(bool(re.fullmatch(r"\[\d+\]", w["t"])) for words in pages[refs[0]:refs[1]] for w in words)
    if labels < 5:
        return 0
    seq = [w for words in pages for w in words if w["speak"] and not w.get("ref")]
    n, i = 0, 0
    while i < len(seq):
        m = CITE_OPEN.fullmatch(seq[i]["t"])
        if not m:
            i += 1
            continue
        lead, close, rest = m.group(1), m.group(3), m.group(4)
        span = [seq[i]]
        if close != "]":                       # "[35," ... "5]." : continue to the closing bracket
            j = i + 1
            while j < len(seq) and j - i < 8 and CITE_MID.fullmatch(seq[j]["t"]) and "]" not in seq[j]["t"]:
                span.append(seq[j])
                j += 1
            e = CITE_END.fullmatch(seq[j]["t"]) if j < len(seq) else None
            if not e:
                i += 1
                continue
            span.append(seq[j])
            rest = e.group(1)
        n += 1
        for w in span:
            w["cite"] = n
        i += len(span)
    return n


HEAD_NUM = re.compile(r"((\d+(\.\d+){0,3})|([A-H](\.\d+){0,3}))\.?\s+[A-Z(]")
HEAD_NAMED = re.compile(r"(abstract|introduction|conclusions?|discussion|related work|limitations?|acknowledge?ments?|"
                        r"appendix|appendices|broader impacts?|ethics statement|reproducibility statement|checklist|"
                        r"supplementary material)\b", re.I)


def _sections(pages: list[dict]) -> list[dict]:
    """Section headings for the table of contents: short, fully bold (or larger) spoken lines that
    are numbered ("3.2.1 Scaled ...", "A.1 ...") or have a standard name ("Abstract", "Limitations").
    A heading that wraps onto a second styled line is joined. Returns {title, level, page, wi}."""
    out = []
    for pi, pg in enumerate(pages):
        words = pg["words"]
        med = _median_fs(words)
        lines = list(_lines(words).values())
        # Bold, or set larger (small-caps headings: a large first word, the rest a little smaller).
        styled = [all(w["bold"] for w in ln) or (ln[0]["fs"] >= 1.15 * med and
                                                  sum(w["fs"] for w in ln) / len(ln) >= 1.04 * med) for ln in lines]
        for j, ln in enumerate(lines):
            if not styled[j] or not all(w["speak"] for w in ln) or len(ln) > 14:
                continue
            text = " ".join(w["t"] for w in ln)
            if ln[0].get("ref") and not REF_HEAD.fullmatch(text.strip()):
                continue                                   # inside the reference list
            m = HEAD_NUM.match(text)
            if not ((m or HEAD_NAMED.match(text)) or REF_HEAD.fullmatch(text.strip())) \
                    or re.match(r"(Figure|Fig\.|Table)\b", text):
                continue
            nxt = lines[j + 1] if j + 1 < len(lines) else None
            if nxt and styled[j + 1] and not HEAD_NUM.match(" ".join(w["t"] for w in nxt)) and len(nxt) <= 8 \
                    and 0 <= nxt[0]["y0"] - ln[0]["y1"] < ln[0]["y1"] - ln[0]["y0"]:
                text += " " + " ".join(w["t"] for w in lines[j + 1])
            level = m.group(1).count(".") + 1 if m else 1
            out.append({"title": text.rstrip(".:"), "level": level, "page": pi, "wi": words.index(ln[0])})
    return out


FN_START = re.compile(r"(\d{1,2}|[∗*†‡§¶])(?=[A-Z][a-z])")
FN_SYMBOLS = "∗*†‡§¶"
CAPTION = re.compile(r"(Figure|Fig\.|Table)\s+([A-Z]?\d+(?:\.\d+)?)\s*[:.|]")
MENTION = re.compile(r"\(?(Figures?|Figs?\.|Tables?|Tab\.)")
NAME_TOK = re.compile(r"[^\W\d_a-z][^\W\d_]*(?:[-'’][^\W\d_]+)*|[^\W\d_a-z]\.")
AFFIL = re.compile(r"(?<=[^\W\d_])[\d,∗*†‡§¶]*[,∗*†‡§¶][\d,∗*†‡§¶]*$|(?<=[^\W\d_])\d$")


def _overlap(a: list[dict], b: list[dict]) -> bool:
    """Do two lines share a column (horizontal overlap of at least half the narrower one)?"""
    a0, a1 = min(w["x0"] for w in a), max(w["x1"] for w in a)
    b0, b1 = min(w["x0"] for w in b), max(w["x1"] for w in b)
    return min(a1, b1) - max(a0, b0) > 0.5 * min(a1 - a0, b1 - b0)


def _abstract_pos(pages: list[dict]) -> int | None:
    """Index (in page 1's word list) of the "Abstract" heading, the end of the title/author block."""
    if not pages:
        return None
    words = pages[0]["words"]
    for ln in _lines(words).values():
        if re.fullmatch(r"\d*\.?\s*abstract\.?", " ".join(w["t"] for w in ln).strip(), re.I):
            return min(words.index(w) for w in ln)
    return None


def _page_lines(words: list[dict]) -> list[list[dict]]:
    lines = [sorted((w for w in ln if w["speak"]), key=lambda w: w["x0"]) for ln in _lines(words).values()]
    return sorted((l for l in lines if l), key=lambda l: l[0]["y0"])


def _asides(pages: list[dict], heights: list[float], sections: list[dict]) -> tuple[list[list[int]], list[dict]]:
    """Footnotes and figure/table captions ("asides") interrupt the text where the page sets them:
    a footnote at the page bottom cuts the sentence that runs onto the next page. Each aside is moved
    to right after the sentence that first mentions it (its footnote marker, or "Figure 2"/"Table 1");
    with no mention found it goes to the end of the sentence it interrupted. Title-block notes
    (marker after an author's name) go before the Abstract.
    The player can then skip an aside or defer it to the end of its section, from the time span
    recorded for it. Footnote markers are taken out ("prediction.1" -> "prediction.", "4To" -> "To")
    and a footnote is announced as "Footnote:".
    Returns the reading order ([page, word] pairs) and the asides ({type, label, words}).
    """
    seq = [(pi, wi) for pi, pg in enumerate(pages) for wi in range(len(pg["words"]))]
    pos = {k: i for i, k in enumerate(seq)}
    W = lambda k: pages[k[0]]["words"][k[1]]
    abstract = _abstract_pos(pages)
    # Title block: affiliation marks on author names ("Shi1,2,∗", "1Google", a lone small "1").
    if abstract is not None:
        words = pages[0]["words"]
        med0, top = _median_fs(words), max(w["fs"] for w in words)
        prev = None
        for w in words[:abstract]:
            if not w["speak"] or w.get("link") or w["fs"] >= 0.9 * top:
                continue
            was = w["t"]
            w["t"] = re.sub(r"^\d{1,2}(?=[^\W\d_a-z][^\W\d_])", "", AFFIL.sub("", w["t"]) or w["t"])
            w["t"] = re.sub(r"[♡♠♣♢♦◇★☆⋆]+|(?<=[a-z])\?$", "", w["t"]) or w["t"]   # "Zhang♡", "Perez?"
            if w["t"] != was and w["t"].rstrip(",;") == was[:len(w["t"].rstrip(",;"))]:
                w["mark"] = True                                  # an affiliation mark ended this name
            if w["t"] in (",", ";"):                              # "Bayram , Ali": onto the name
                w["speak"] = False
                if prev is not None and prev["t"][-1:] not in ",;":
                    prev["t"] += w["t"]
            if re.fullmatch(r"[\d,∗*†‡§¶]+", w["t"]) and (w["fs"] < 0.8 * med0 or prev and w["fs"] < 0.8 * prev["fs"]) \
                    or re.fullmatch(r"[\d,]*[∗*†‡§¶][\d,∗*†‡§¶]*", w["t"]) or w["t"].startswith("{"):
                w["speak"] = False                                # "†1", a small "1": marks, not words
                if prev is not None and not w["t"].startswith("{"):
                    prev["mark"] = True
            if w["speak"]:
                prev = w

    asides = []
    for pi, pg in enumerate(pages):
        words = pg["words"]
        med = _median_fs(words)
        lines = [l for l in _page_lines(words) if not l[0].get("ref")]
        # Footnotes: a small line low on the page that opens with a marker, plus the lines under it.
        starts = []
        for l in lines:
            m = FN_START.match(l[0]["t"])
            solo = re.fullmatch(r"\d{1,2}|[∗*†‡§¶]", l[0]["t"]) and len(l) > 1 and l[1]["t"][:1].isupper()
            if l[0]["y0"] > 0.55 and l[0]["fs"] < 0.8 * med and (m or solo):
                starts.append((l, m.group(1) if m else l[0]["t"]))
        for k, (st, mk) in enumerate(starts):
            nxt = next((s[0]["y0"] for s, _ in starts[k + 1:] if _overlap(s, st)), 2)
            block = [l for l in lines if st[0]["y0"] - 0.002 <= l[0]["y0"] < nxt - 0.002 and _overlap(l, st)]
            ids = [words.index(w) for l in block for w in l]
            first = st[0]
            if first["t"] == mk:
                first["speak"] = False
                first = st[1]
            else:
                first["t"] = first["t"][len(mk):]
            first["t"] = "Footnote: " + first["t"]
            for i in ids:
                words[i]["para"] = st[0]["para"]
            asides.append({"type": "fn", "label": mk, "page": pi, "ids": ids, "y0": st[0]["y0"], "med": med})
        # Captions: "Figure 2:" / "Table 1." and the lines that continue it (same column, size, spacing).
        taken = {i for a in asides if a["page"] == pi for i in a["ids"]}
        is_caption = lambda l: (lambda m: m if m and (len(l) > 2 or l[-1]["t"].endswith(":")) else None)(
            CAPTION.match(" ".join(w["t"] for w in l)))
        for li, l in enumerate(lines):
            m = is_caption(l)
            if not m or words.index(l[0]) in taken:
                continue
            fs = sorted(w["fs"] for w in l)[len(l) // 2]
            block, cur = [l], l
            for nx in lines[li + 1:]:
                if not _overlap(nx, cur) or nx[0]["y0"] <= cur[0]["y0"]:
                    continue
                nfs = sorted(w["fs"] for w in nx)[len(nx) // 2]
                if nx[0]["y0"] - cur[0]["y0"] > 1.45 * fs / heights[pi] or abs(nfs - fs) > 0.7 \
                        or is_caption(nx):
                    break
                block.append(nx)
                cur = nx
            ids = [words.index(w) for b in block for w in b]
            if any(i in taken for i in ids):
                continue
            taken.update(ids)
            for i in ids:
                words[i]["para"] = l[0]["para"]
            asides.append({"type": "tab" if m.group(1) == "Table" else "fig", "label": m.group(2),
                           "page": pi, "ids": ids, "y0": l[0]["y0"], "med": med})

    out = {(a["page"], i) for a in asides for i in a["ids"]}
    body = [k for k in seq if k not in out]
    # Where each aside is first mentioned.
    for a in asides:
        a["marker"] = None
        if a["type"] == "fn":
            mk, pi = a["label"], a["page"]
            att = re.compile(r"(.*[^\W\d_]['\"]?)" + re.escape(mk) + r"([.,;:]?)" if mk in FN_SYMBOLS else
                             r"(.*[A-Za-z)\]][.,;:)\]'\"]+)" + re.escape(mk))
            for qi in (pi, pi - 1):
                cands = [k for k in body if k[0] == qi and W(k)["speak"] and (qi < pi or W(k)["y0"] < a["y0"])]
                hit = next(((k, "att") for k in cands if att.fullmatch(W(k)["t"])), None) or \
                    next(((k, "solo") for k in cands if W(k)["t"].rstrip(".,;:") == mk
                          and W(k)["fs"] < 0.8 * a["med"]), None)
                if hit:
                    w = W(hit[0])
                    if hit[1] == "att":
                        m = att.fullmatch(w["t"])
                        w["t"] = m.group(1) + (m.group(2) if mk in FN_SYMBOLS else "")
                    else:
                        w["speak"] = False
                    a["marker"] = hit[0]
                    break
        else:
            kind = ("Table", "Tables", "Tab.") if a["type"] == "tab" else ("Figure", "Figures", "Fig.", "Figs.")
            sp = [k for k in body if W(k)["speak"]]
            for j in range(len(sp) - 1):
                m = MENTION.fullmatch(W(sp[j])["t"])
                if m and m.group(1) in kind and \
                        re.match(r"\(?" + re.escape(a["label"]) + r"(?!\d)(?!\.\d)", W(sp[j + 1])["t"]):
                    a["marker"] = sp[j + 1]
                    break

    def sentence_end(k) -> int:
        """Position in `body` of the end of the sentence that holds body word k (or of its paragraph)."""
        i = bpos[k]
        para, last = W(k)["para"], W(k)
        end = i
        while i < len(body) and i - bpos[k] < 120:
            w = W(body[i])
            if w["para"] != para:
                # A new paragraph id mid-sentence is a column or page break: carry on, unless the
                # text before it ended a sentence or this is a heading.
                if re.search(r"[.!?:]['\")\]]*$", last["t"]) or body[i] in heads:
                    break
                para = w["para"]
            if w["speak"]:
                end, last = i, w
                if ends_sentence(w["t"]):
                    break
            i += 1
        return end

    bpos = {k: i for i, k in enumerate(body)}
    heads = {(s["page"], s["wi"]) for s in sections}
    moved = {}
    for a in asides:
        first = min(pos[(a["page"], i)] for i in a["ids"])
        if a["page"] == 0 and abstract is not None and a["type"] == "fn" and (
                a["marker"] is None or (a["marker"][0] == 0 and a["marker"][1] < abstract)):
            anchor = bpos[(0, abstract)] - 1                      # title-block note: before the Abstract
        elif a["marker"] is not None:
            anchor = sentence_end(a["marker"])
        else:                                                     # no mention: end of the sentence it cut
            prev = next((k for k in reversed(seq[:first]) if k in bpos), None)
            anchor = sentence_end(prev) if prev else -1
        a["anchor"] = anchor
        moved.setdefault(anchor, []).append(a)
    order = [k for a in moved.get(-1, []) for k in sorted(((a["page"], i) for i in a["ids"]), key=pos.get)]
    for i, k in enumerate(body):
        order.append(k)
        for a in sorted(moved.get(i, []), key=lambda a: pos.get(a["marker"], 0)):
            order.extend(sorted(((a["page"], j) for j in a["ids"]), key=pos.get))
    # Parenthetical remarks are not read: only now, so that "(see Figure 2)" still placed its caption.
    # Citations in the text ("(Wei et al., 2022)", "[13]") are kept, but read after their sentence,
    # where the player can skip them without cutting the sentence. In footnotes and captions they go.
    key_of = {id(W(k)): k for k in seq}
    body_words = [W(k) for k in body if W(k)["speak"] and not W(k).get("ref")]
    cites: list[list[dict]] = []
    parens = _silence_parens(body_words, cites)
    numbered: dict[int, list] = {}
    for w in body_words:
        if w.get("cite") and w["speak"]:
            numbered.setdefault(w["cite"], []).append(w)
    cites += numbered.values()
    for a in asides:
        words = [W((a["page"], i)) for i in a["ids"] if W((a["page"], i))["speak"]]
        parens += _silence_parens(words, None)
        for w in words:
            if w.get("cite"):
                w["speak"] = False
                _carry(words, words.index(w), _tail(w["t"]))
    order, cite_spans = _place_citations(order, cites, key_of, W)
    ref_span = [k for k in body if W(k).get("ref") and W(k)["speak"]]
    out_asides = [{"type": a["type"], "label": a["label"], "mentioned": a["marker"] is not None,
                   "words": [list(k) for k in sorted(((a["page"], i) for i in a["ids"]), key=pos.get)
                             if W(k)["speak"]]}
                  for a in asides]
    # People: everyone after the first person of the author block or of a name list in the
    # acknowledgments, read where they stand; the player can skip them ("first person only").
    # And each person's surname (all after the given name), for "first names only".
    others, surnames = _people(pages, body, bpos, abstract, sections, W)
    for kind, spans in (("auth", others), ("sur", surnames), ("cite", cite_spans), ("ref", [ref_span])):
        for span in spans:
            out_asides.append({"type": kind, "label": "", "mentioned": False,
                               "words": [list(k) for k in span if W(k)["speak"]]})
    assert len(order) == len(seq) == len(set(order))
    stats = {"parens": parens, "cites": len(cites), "cite_groups": len(cite_spans), "ref_words": len(ref_span)}
    return [list(k) for k in order], [a for a in out_asides if a["words"]], stats


CITE_CUES = {"see", "e.g.", "e.g.,", "eg.,", "cf.", "cf", "cf.,", "i.e.", "i.e.,", "also", "see,"}


def _tail(t: str) -> str:
    """Sentence punctuation after a citation's closing bracket: "2022)." -> ".", "5]," -> ","."""
    m = re.search(r"[)\]]([^)\]]*)$", t)
    return re.sub(r"[^.,;:!?]", "", m.group(1))[-1:] if m else ""


def _carry(seq: list[dict], i: int, tail: str) -> None:
    """Put the punctuation `tail` of a word taken out of seq[i] onto the spoken word before it, so the
    sentence still ends (or pauses) where it did."""
    j = i - 1
    while j >= 0 and not seq[j]["speak"]:
        j -= 1
    if not tail or j < 0:
        return
    prev = seq[j]
    m = re.search(r"([.,;:!?])(['\")\]]*)$", prev["t"])
    if not m:
        prev["t"] += tail
    elif m.group(1) in ",;:" and tail in ".!?":
        prev["t"] = prev["t"][:m.start(1)] + tail + m.group(2)


def _place_citations(order: list, cites: list[list[dict]], key_of: dict, W) -> tuple[list, list[list]]:
    """Move each citation to right after the sentence that holds it, as words of their own:
    "... in prior work (Wei et al., 2022; Kojima et al., 2022)." is read "... in prior work. See Wei
    et al., 2022; Kojima et al., 2022." and "... as in [13]." is read "... as in. See reference 13."
    The citations of one sentence make one span (returned, for the player to skip)."""
    opos = {k: i for i, k in enumerate(order)}
    cites = sorted((c for c in cites if c), key=lambda c: opos[key_of[id(c[0])]])
    ckeys = {key_of[id(w)] for c in cites for w in c}
    spoken = [i for i, k in enumerate(order) if W(k)["speak"] and k not in ckeys]
    nxt_spoken = {}
    for a, b in zip(spoken, spoken[1:]):
        nxt_spoken[a] = b
    groups: dict[int, list[list[dict]]] = {}
    for c in cites:
        # The text: brackets and cue words ("see", "e.g.,") out; the closing punctuation onto the
        # word before the citation.
        i0 = opos[key_of[id(c[0])]]
        last = c[-1]
        tail = _tail(last["t"])
        flat = [W(k) for k in order]
        _carry(flat, i0, tail)
        for w in c:
            w["t"] = re.sub(r"[\[\]]", "", w["t"]) if w.get("cite") else w["t"]
        c[0]["t"] = re.sub(r"^[(\[]+", "", c[0]["t"])
        last["t"] = re.sub(r"[)\]]+[^)\]]*$", "", last["t"]) if re.search(r"[)\]]", last["t"]) else last["t"]
        last["t"] = last["t"].rstrip(",;")
        for w in c:
            if not w["t"].strip():
                w["speak"] = False
        for w in c:
            if not w["speak"]:
                continue
            if w["t"].lower() in CITE_CUES:
                w["speak"] = False
            else:
                break
        # The end of the sentence: the first spoken word, from the one before the citation on, that
        # ends a sentence or a paragraph.
        j = max((i for i in spoken if i < i0), default=None)
        if j is None:
            j = next((i for i in spoken if i > i0), None)
        end = None
        while j is not None:
            w, n = W(order[j]), nxt_spoken.get(j)
            if ends_sentence(w["t"]) or n is None or (W(order[n])["para"] != w["para"] and
                                                     not goes_on(w["t"], W(order[n])["t"])):
                end = j
                break
            j = n
        groups.setdefault(end if end is not None else -1, []).append(c)
    # Rebuild the order with each sentence's citations after it, and their wording.
    spans = []
    groups.pop(-1, None)                                       # nothing spoken at all
    after: dict = {}
    for end, cs in groups.items():
        cs = [[w for w in c if w["speak"]] for c in cs]
        cs = [c for c in cs if c]
        if not cs:
            continue
        nums = sum(len(re.findall(r"\d+", w["t"])) for c in cs for w in c if w.get("cite"))
        first = cs[0][0]
        if first.get("cite"):
            first["t"] = ("See references " if nums > 1 else "See reference ") + first["t"]
        else:
            first["t"] = "See " + first["t"]
        for c in cs:
            c[-1]["t"] = c[-1]["t"].rstrip(",;.") + ";"
        cs[-1][-1]["t"] = cs[-1][-1]["t"][:-1] + "."
        keys = [key_of[id(w)] for c in cs for w in c]
        after[order[end]] = keys
        spans.append(keys)
    moved = {k for ks in after.values() for k in ks}           # brackets and cue words stay put, unspoken
    res = []
    for k in order:
        if k not in moved:
            res.append(k)
            res.extend(after.get(k, []))
    return res, spans


YEAR = re.compile(r"\b(1[89]\d{2}|20[0-2]\d)[a-z]?\b")      # 1800-2029: not "2048 tokens"


def _is_citation(text: str) -> bool:
    """"(Wei et al., 2022)", "(Kojima, 2022; Brown and Smith 2020)". A bare year ("Wei et al.
    (2022) show") is not: the names are in the sentence, and the year is not read."""
    if not YEAR.search(text):
        return False
    # Every ";"-separated part names a work: a year and a few words ("e.g., Brown et al., 2020,
    # inter alia"); not a remark with a citation inside it.
    parts = re.split(r";", text.strip()[1:].rstrip(".,;:!?").rstrip(")"))
    if not all(YEAR.search(p) and len(p.split()) <= 9 for p in parts):
        return False
    return bool(re.search(r"et al\.|[A-Za-z][\w'’\-]+(?:,| and| &)", text))


def _silence_parens(seq: list[dict], cites: list) -> int:
    """Silence "(BPE)", "(see Figure 2)" in a run of spoken words. A bracket glued to a word
    ("Attention(Q, K, V)", "(s)he") is notation and is read. Punctuation after the closing bracket
    moves onto the word before the remark, so sentences still end. Citations ("(Wei et al., 2022)")
    stay, and are collected in `cites` for the player to skip or read."""
    n, i = 0, 0
    while i < len(seq):
        if not seq[i]["t"].startswith("(") or seq[i].get("cite"):
            i += 1
            continue
        depth, end, cut = 0, None, None
        for j in range(i, min(len(seq), i + 80)):
            for c, ch in enumerate(seq[j]["t"]):
                depth += (ch == "(") - (ch == ")")
                if depth == 0:
                    end, cut = j, c
                    break
            if end is not None:
                break
        after = seq[end]["t"][cut + 1:] if end is not None else ""
        after = re.sub(r"(?<=[.,;:])\d{1,2}$", "", after)       # "...=True).5": a footnote marker
        if end is None or re.search(r"\w", after):
            i += 1
            continue
        if cites is not None and _is_citation(" ".join(w["t"] for w in seq[i:end + 1])):
            cites.append(seq[i:end + 1])
            i = end + 1
            continue
        for w in seq[i:end + 1]:
            w["speak"] = False
            w["remark"] = True
        tail = re.sub(r"[^.,;:!?]", "", after)[-1:]
        if tail and i > 0:
            prev = seq[i - 1]
            prev.setdefault("before_remark", prev["t"])
            m = re.search(r"([.,;:!?])(['\")\]]*)$", prev["t"])
            if not m:
                prev["t"] += tail
            elif m.group(1) in ",;:" and tail in ".!?":
                prev["t"] = prev["t"][:m.start(1)] + tail + m.group(2)
        n += 1
        i = end + 1
    return n


def _plain(t: str) -> str:
    return re.sub(r"\s*[\u0300-\u036f]", "", t).rstrip(",;.")


def _surname(person: list, W) -> list:
    """The part of a name after the given name: "Ed [H. Chi]", "M. Ali [Bayram,]"."""
    given = next((i for i, k in enumerate(person) if not re.fullmatch(r"[^\W\d_]\.", W(k)["t"])), None)
    return person[given + 1:] if given is not None else []


def _people(pages, body, bpos, abstract, sections, W) -> tuple[list[list], list[list]]:
    """Spans of body keys naming people after the first one: the rest of the author block, and of
    each list of three or more names ("We thank Jacob Devlin, Claire Cui, ... and Ellie Pavlick")
    in an Acknowledgments section. Also every listed person's surname span."""
    spans, persons = [], []
    if abstract is not None:
        words = pages[0]["words"]
        med0 = _median_fs(words)
        big = max(1.3 * med0, 0.7 * max(w["fs"] for w in words[:abstract] or words))
        title = [i for i, w in enumerate(words[:abstract]) if w["speak"] and w["fs"] >= big]
        if title:
            block = [k for k in body if k[0] == 0 and max(title) < k[1] < abstract and W(k)["speak"]]
            # The first name ends at a comma, an affiliation mark, a line end or a wide gap; with no
            # comma close by ("Jie Huang Xinyun Chen"), after a given name, initials and a surname.
            first = []
            for n, k in enumerate(block):
                w, nxt = W(k), (W(block[n + 1]) if n + 1 < len(block) else None)
                first.append(k)
                same = [W(x) for x in block[n + 1:n + 3]]
                comma_soon = any(x["t"][-1:] in ",;" and x["line"] == w["line"] for x in same)
                named = sum(not re.fullmatch(r"[^\W\d_]\.", W(x)["t"]) for x in first)
                if len(first) >= 4 or w["t"][-1:] in ",;" or w.get("mark") or not nxt or nxt["line"] != w["line"] \
                        or nxt["x0"] - w["x1"] > 0.02 or (named >= 2 and not comma_soon):
                    break
            if block[len(first):]:
                spans.append(block[len(first):])
            # A title over two lines is one paragraph (one breath, no full stop in the middle).
            for i in title:
                words[i]["para"] = words[title[0]]["para"]
            # Names set apart only by spacing ("Jason Wei  Xuezhi Wang  Dale Schuurmans"): a comma
            # after each, so they are not read in one breath.
            for ln in _lines([W(k) for k in block]).values():
                names_only = all(NAME_TOK.fullmatch(w["t"].rstrip(",;")) for w in ln)
                spaced = names_only and len(ln) >= 4 and not any(w["t"][-1:] in ",;" for w in ln)
                # Where the gaps say so: a name boundary is wider than the space inside a name.
                gaps = [b["x0"] - a["x1"] for a, b in zip(ln, ln[1:])]
                cut = None
                if spaced:
                    small = sorted(gaps)[:len(gaps) // 2 + 1]
                    cut = [g > 1.3 * small[len(small) // 2] for g in gaps] + [True]
                    sizes, n = [], 0
                    for c in cut:
                        n += 1
                        if c:
                            sizes.append(n)
                            n = 0
                    if not all(2 <= z <= 4 for z in sizes):
                        cut = None                                 # spacing tells nothing: count words
                named = 0
                for j, w in enumerate(ln):
                    initial = re.fullmatch(r"[^\W\d_]\.", w["t"])
                    named += not initial
                    end = w.get("mark") and names_only or spaced and (
                        cut[j] if cut else named >= 2 and not initial)
                    if end and w["t"][-1:] not in ",;.":
                        w["t"] += ","
                    if end:
                        named = 0
            if block and W(block[-1])["t"].endswith(","):        # the block ends: a full stop
                W(block[-1])["t"] = W(block[-1])["t"][:-1] + "."
            # The people, one by one: name lines set like the first author's name (bold, or the
            # same size), not the affiliation lines between them.
            f0 = W(block[0]) if block else None
            key_of = {id(W(k)): k for k in block}
            for ln in _lines([W(k) for k in block]).values() if f0 else []:
                if not all(NAME_TOK.fullmatch(_plain(w["t"])) for w in ln):
                    continue
                if (f0["bold"] and not all(w["bold"] for w in ln)) or \
                        (not f0["bold"] and abs(_mfs(ln) - f0["fs"]) > 0.5):
                    continue
                cur = []
                for j, w in enumerate(ln):
                    cur.append(key_of[id(w)])
                    initial = re.fullmatch(r"[^\W\d_]\.", w["t"])
                    if w["t"][-1:] in ",;" or (w["t"].endswith(".") and not initial) or j == len(ln) - 1:
                        persons.append(cur)
                        cur = []
    heads = sorted((bpos[(s["page"], s["wi"])] for s in sections if (s["page"], s["wi"]) in bpos))
    for s in sections:
        k0 = (s["page"], s["wi"])
        if k0 not in bpos or not re.search(r"acknowledg", s["title"], re.I):
            continue
        i0 = bpos[k0]
        i1 = next((h for h in heads if h > i0), len(body))
        for groups, span in _name_runs([k for k in body[i0:i1] if W(k)["speak"]], W):
            spans.append(span)
            persons += groups
    return spans, [x for x in (_surname(p, W) for p in persons) if x]


def _name_runs(keys, W) -> list[list]:
    def group(j):                        # "First Last," : end of a 2-4 word name closed by a comma
        k = j
        while k < len(keys) and k - j < 4:
            t = W(keys[k])["t"]
            if not NAME_TOK.fullmatch(t.rstrip(",;")):
                return None
            k += 1
            if t[-1:] in ",;":
                return k if k - j >= 2 else None
        return None
    out, i = [], 0
    while i < len(keys):
        ends, j = [], i
        start = i
        while (e := group(j)) is not None:
            ends.append(e)
            j = e
        if len(ends) < 3:
            i += 1
            continue
        end = j
        groups = [keys[a:b] for a, b in zip([start] + ends[:-1], ends)]
        if end < len(keys) and W(keys[end])["t"] == "and":          # "... and Ellie Pavlick"
            k = end + 1
            while k < len(keys) and k - end <= 4 and NAME_TOK.fullmatch(W(keys[k])["t"].rstrip(",;.")):
                k += 1
                if W(keys[k - 1])["t"][-1:] in ",;.":
                    break
            if k - end - 1 >= 2:
                groups.append(keys[end + 1:k])
                end = k
        out.append((groups, keys[ends[0]:end]))
        i = end
    return out


def _median_fs(words):
    fs = sorted(w["fs"] for w in words)
    return fs[len(fs) // 2] if fs else 10


def extract(which: list[str] | None = None) -> list[dict]:
    write_json(OUTPUT / "papers.json", [{"id": i, "label": t, "group": GROUP} for i, t in PAPERS], 1)
    done = []
    for pid, label in PAPERS:
        if which and pid not in which:
            continue
        pdf = PAPER_FILES[pid]
        if not which and not pdf.is_file():
            continue
        doc = pdfium.PdfDocument(str(pdf))
        raw, sizes = [], []
        for p in range(len(doc)):
            page = doc[p]
            words, W, H = page_words(page)
            raw.append(_mark_page(words, _object_rects(page, W, H), W, first=p == 0))
            sizes.append((W, H))
        _mark_running(raw)
        refs = _mark_references(raw)
        cites = _mark_citations(raw, refs)
        out_dir = OUTPUT / pid
        (out_dir / "pages").mkdir(parents=True, exist_ok=True)
        pages = []
        for p, words in enumerate(raw):
            if not words:
                continue
            W, H = sizes[p]
            scale = TARGET_H / H
            img_rel = f"pages/p{p + 1:03d}.png"
            if not (out_dir / img_rel).exists() or pdf.stat().st_mtime_ns > (out_dir / img_rel).stat().st_mtime_ns:
                doc[p].render(scale=scale).to_pil().save(out_dir / img_rel, optimize=True)
            pages.append({"pdf_page": p + 1, "image": img_rel,
                          "width": round(W * scale), "height": round(H * scale), "words": words})
        base = 0
        for pg in pages:                                   # paper-global paragraph ids
            for w in pg["words"]:
                w["para"] += base
            base = max((w["para"] for w in pg["words"]), default=base - 1) + 1
        _ref_entries(pages)
        sections = _sections(pages)
        order, asides, stats = _asides(pages, [sizes[pg["pdf_page"] - 1][1] for pg in pages], sections)
        data = {"id": pid, "title": label, "group": GROUP, "pages": pages, "sections": sections,
                "version": EXTRACTION_VERSION,
                "order": order, "asides": asides}
        write_json(out_dir / "extract.json", data)
        done.append(data)
        n = sum(len(p["words"]) for p in pages)
        spoken = sum(w["speak"] for p in pages for w in p["words"])
        print(f"{pid}: {len(pages)} sayfa, {n} kelime, {spoken} okunacak, {len(data['sections'])} başlık, {cites} atıf sessiz, "
              + " ".join(f"{sum(a['type'] == t for a in asides)} {name}"
                         for t, name in (("fn", "dipnot"), ("fig", "şekil"), ("tab", "tablo"), ("auth", "isim aralığı"),
                                         ("sur", "soyadı")))
              + f", {stats['parens']} parantez, {stats['cites']} atıf ({stats['cite_groups']} cümlede), "
                f"kaynakça {stats['ref_words']} kelime"
              + (f", kaynakça s.{refs[0] + 1}-{refs[1] + (refs[1] < len(raw))}" if refs else ", kaynakça bulunamadı"))
    return done


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*")
    extract(ap.parse_args().only)
