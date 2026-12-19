"""Turn PDF words into speakable text, sentences and TTS chunks.

Every PDF word gets a *spoken form* (numbers and symbols expanded). The TTS input and the
forced-alignment transcript are both built from those forms, so each aligned spoken token
maps straight back to the PDF word it came from: no fuzzy text matching is needed.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import inflect

_p = inflect.engine()

ABBREV = {
    "mr.": "Mister", "mrs.": "Missus", "ms.": "Miz", "dr.": "Doctor", "prof.": "Professor",
    "st.": "Saint", "vs.": "versus", "etc.": "et cetera", "e.g.": "for example",
    "i.e.": "that is", "cf.": "compare", "jr.": "Junior", "sr.": "Senior", "no.": "number",
    "approx.": "approximately", "fig.": "figure", "ch.": "chapter", "vol.": "volume",
    # Citations and reference lists: "Wei et al., 2022" is read without a stop after "al".
    "al.,": "al,", "pp.": "pages", "proc.": "proceedings", "conf.": "conference", "eds.": "editors",
    "assoc.": "association", "comput.": "computational", "linguist.": "linguistics",
    "syst.": "systems", "adv.": "advances",
}
# Abbreviations whose trailing period does not end a sentence.
NON_TERMINAL = {"mr.", "mrs.", "ms.", "dr.", "prof.", "st.", "vs.", "e.g.", "i.e.", "cf.", "no.",
                "approx.", "fig.", "ch.", "vol.", "al.", "eq.", "eqs.", "sec.", "tab.", "figs.",
                "pp.", "proc.", "conf.", "eds.", "assoc.", "comput.", "linguist.", "syst.", "adv."}
SYMBOLS = {"×": "times", "&": "and", "%": "percent", "+": "plus", "=": "equals", "÷": "divided by",
           "°": "degrees", "#": "number", "@": "at", "½": "one half", "¼": "one quarter",
           "¾": "three quarters"}
# Math and markup found in research papers. A word containing any of these is split at them and
# every piece is spoken on its own ("ht−1" -> "ht minus one", "√dk" -> "square root of dk").
MATH = {
    "−": " minus ", "·": " times ", "∗": " ", "√": " square root of ", "∑": " sum of ", "∏": " product of ",
    "→": " to ", "⇒": " implies ", "←": " gets ", "⇌": " in equilibrium with ", "≤": " less than or equal to ",
    "≥": " greater than or equal to ", "≈": " approximately ", "∼": " about ", "~": " about ",
    "∈": " in ", "∉": " not in ", "∩": " intersect ", "∪": " union ", "∧": " to the power ", "^": " to the power ",
    "∞": " infinity ", "±": " plus or minus ", "◦": " degrees ", "⊃": " contains ", "⊂": " subset of ",
    "∂": " partial ", "∇": " nabla ", "∝": " proportional to ", "≠": " not equal to ", "≡": " equivalent to ",
    "§": " section ", "|": " ", "_": " ", "\\": " ", "{": " ", "}": " ", "<<": " ", ">>": " ",
    "α": " alpha ", "β": " beta ", "γ": " gamma ", "δ": " delta ", "Δ": " delta ", "∆": " delta ",
    "ε": " epsilon ", "ϵ": " epsilon ", "ζ": " zeta ", "η": " eta ", "θ": " theta ", "ι": " iota ", "κ": " kappa ",
    "λ": " lambda ", "μ": " mu ", "µ": " mu ", "ν": " nu ", "ξ": " xi ", "π": " pi ", "ρ": " rho ",
    "σ": " sigma ", "Σ": " sigma ", "τ": " tau ", "φ": " phi ", "ϕ": " phi ", "χ": " chi ", "ψ": " psi ",
    "ω": " omega ", "Ω": " omega ", "ħ": " h bar ",
}
# Marks that are only typography (footnote symbols, bullets, check marks, LaTeX quotes): dropped.
SILENT_CHARS = "*†‡♡♠♣♢♦•▷✗✓`ˆÆ\ufe03\ufffd"
_MATH_RE = re.compile("|".join(sorted(map(re.escape, MATH), key=len, reverse=True)))
TRANSLATE = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                           " ": " ", "ﬁ": "fi", "ﬂ": "fl", "‐": "-",
                           "‑": "-", "­": ""})


_SUPER = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789−+")


def clean(s: str) -> str:
    # Some PDFs put a combining accent before its letter, sometimes after a space ("Gümü ̧s"):
    # drop the space, move the accent after the letter, then compose.
    s = re.sub(r"\s+(?=[̀-ͯ])", "", s.translate(TRANSLATE))
    s = re.sub(r"([̀-ͯ])(\w)", r"\2\1", s)
    # Preserve the distinction between a raised digit and an ordinary digit before NFKC.
    s = re.sub(r"(?<=[\w)])([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "^" + m[1].translate(_SUPER), s)
    return "".join(ch if ch in "½¼¾" else unicodedata.normalize("NFKC", ch)
                   for ch in unicodedata.normalize("NFC", s))


def _int_words(n: int) -> str:
    return _p.number_to_words(n, andword="", zero="zero").replace(",", "")


def _year_words(y: int) -> str:
    hi, lo = divmod(y, 100)
    if lo == 0:
        return _int_words(hi) + " hundred" if y % 1000 else _int_words(y)
    if hi == 20 and lo < 10:
        return _int_words(y)
    return f"{_int_words(hi)} {'oh ' + _int_words(lo) if lo < 10 else _int_words(lo)}"


def _number(tok: str, prev: str = "") -> str:
    """Expand a numeric token like 12,609 / 3.5 / 1970s / 21st / $40 / 10-20 / 65%."""
    m = re.fullmatch(r"(\$|£|€)?(\d[\d,]*)(\.\d+)?(s|st|nd|rd|th)?(%)?", tok)
    if not m:
        rng = re.fullmatch(r"(\d[\d,.]*)[-–](\d[\d,.]*)", tok)
        if rng:
            return f"{_number(rng.group(1))} to {_number(rng.group(2))}"
        return tok
    cur, ip, frac, suf, pct = m.groups()
    n = int(ip.replace(",", ""))
    plain = "," not in ip and not frac and not cur
    if plain and 1100 <= n <= 2099 and (suf in (None, "s")) and not pct:
        words = _year_words(n)
        if suf == "s":
            words = words[:-1] + "ies" if words.endswith("y") else words + "s"
        return words
    if suf in ("st", "nd", "rd", "th"):
        return _p.ordinal(_int_words(n))
    words = _int_words(n)
    if suf == "s":
        words = words[:-1] + "ies" if words.endswith("y") else words + "s"
    if frac:
        words += " point " + " ".join(_int_words(int(d)) for d in frac[1:])
    if pct:
        words += " percent"
    if cur:
        unit = {"$": "dollar", "£": "pound", "€": "euro"}[cur]
        words += f" {unit}" + ("" if n == 1 and not frac else "s")
    return words


_LEAD = re.compile(r"^[\"'(\[{—–-]+")
_TRAIL = re.compile(r"[\"')\]}.,;:!?—–-]+$")


_VOCAB: set[str] | None = None


def _vocab() -> set[str]:
    """Lowercase English words seen in the book's own text: tells a capitalised ordinary word
    ("INTRODUCTION", "QUESTION:") from an acronym ("MGSM", "BPE"). Cached under ~/.strudy/cache."""
    global _VOCAB
    if _VOCAB is None:
        import json
        from common import CACHE, OUTPUT
        path = CACHE / "vocab_en.txt"
        if not path.exists():
            words = set()
            for f in OUTPUT.glob("*/extract.json"):
                data = json.loads(f.read_text(encoding="utf-8"))
                for pg in data["pages"]:
                    for w in pg["words"]:
                        if not w.get("speak", True):
                            continue
                        t = re.sub(r"[^A-Za-z]", "", w["t"])
                        t = t.lower() if t[1:].islower() else ""      # "word" or "Word", never "WORD"
                        if len(t) >= 3:
                            words.add(t)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(sorted(words)), encoding="utf-8")
        _VOCAB = set(path.read_text(encoding="utf-8").split())
    return _VOCAB


SMALL_WORDS = {"of", "on", "in", "to", "is", "as", "at", "by", "or", "an", "we", "be", "do", "no", "if", "up", "so"}


def _decap(core: str) -> str:
    """ALL-CAPS ordinary words (headings, labels) are read as words, not spelled out."""
    if core.isalpha() and core.isupper() and core.lower() in SMALL_WORDS:
        return core.capitalize()
    if len(core) >= 3 and core.isalpha() and core.isupper() and re.search(r"[AEIOUY]", core) \
            and not re.fullmatch(r"[IVXLCDM]+", core) and core.lower() in _vocab():
        return core.capitalize()
    return core


def _mixed(core: str) -> str:
    """Numbers inside identifiers and model names: "GPT-3.5" -> "GPT three point five",
    "2023b" -> "twenty twenty-three b", "0613" -> "zero six one three", "8.5K" -> "eight point five K"."""
    def num(m):
        s = m.group(0)
        if len(s) > 1 and s[0] == "0" and "." not in s:
            return " " + " ".join(_int_words(int(d)) for d in s) + " "
        return " " + _number(s) + " "
    core = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", core)  # "100,000+" -> "100000+"
    core = re.sub(r"(?<=\d)\+$", " plus", core)
    core = re.sub(r"(?<![\w])\.(\d+)", lambda m: " point " + " ".join(_int_words(int(d)) for d in m.group(1)) + " ",
                  core)                                  # ".05" -> "point zero five"
    core = re.sub(r"\d+(?:\.\d+)?", num, core)
    core = re.sub(r"(?<=\S)-(?=\s)|(?<=\s)-(?=\S)|(?<=\s)-(?=\s)", " ", core)   # "GPT- three" -> "GPT three"
    return re.sub(r"\s+", " ", core).strip()


def spoken_form(word: str) -> str:
    """Speakable text for one PDF word, keeping surrounding punctuation for prosody."""
    # Expand vulgar fractions before compatibility normalization erases their form.
    w = re.sub(r"[½¼¾]", lambda m: " " + SYMBOLS[m[0]] + " ", word).strip()
    w = clean(w).replace("⁄", "/")
    w = re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)[eE]([+−-]?\d+)(?!\w)", r"\1 × 10^\2", w)
    w = re.sub(r"(^|[(=<>^])-(?=\d|\.\d)", r"\1−", w)
    w = re.sub(r"(?<=\d)\^([23])(?=$|[,;:!?]|\.(?!\d))",
               lambda m: " squared" if m[1] == "2" else " cubed", w)
    # Keep tags such as <unk> intact.
    if re.search(r"[<>]=?(?=[+−-]?\d|\.\d)", w):
        w = w.replace("<=", "≤").replace(">=", "≥")
        w = w.replace("<", " less than ").replace(">", " greater than ")
    if " " in w:
        return " ".join(spoken_form(part) for part in w.split())
    w = re.sub(r"<<[^<>]*>>", "", w)                     # GSM8K calculator notes: "$<<2*9=18>>18"
    w = re.sub(r"(?<=[\d)])\*(?=[\d(])", "×", w)
    # Control characters (unmapped math glyphs), leftover combining marks, typographic symbols.
    w = "".join(c for c in w if unicodedata.category(c) not in ("Cc", "Mn", "Me") and c not in SILENT_CHARS)
    if w.startswith("<") and w.rstrip(".,;:)").endswith(">") and len(w) > 2:     # "<unk>" -> "unk"
        w = w[1:].replace(">", "", 1)
    if _MATH_RE.search(w) and w not in SYMBOLS:
        parts = [p for p in _MATH_RE.sub(lambda m: f" {MATH[m.group(0)].strip()} ", w).split() if p]
        if parts != [w]:
            return " ".join(spoken_form(p) for p in parts)
    if w in ("<", ">"):
        return "less than" if w == "<" else "greater than"
    low = w.lower()
    if low in ABBREV:
        return ABBREV[low]
    lead = _LEAD.match(w)
    lead = lead.group(0) if lead else ""
    core = w[len(lead):]
    trail = _TRAIL.search(core)
    trail = trail.group(0) if trail else ""
    core = core[: len(core) - len(trail)] if trail else core
    if core.lower() + "." in ABBREV and trail.startswith("."):
        return lead + ABBREV[core.lower() + "."] + trail[1:]
    if core in SYMBOLS:
        return lead + SYMBOLS[core] + trail
    core = "-".join(_decap(p) for p in core.split("-"))
    if re.search(r"\d", core):
        parts = re.split(r"(/)", core)
        core = " ".join("over" if p == "/" else _number(p) for p in parts if p)
        # Leftover digits mixed with letters ("B12", "GPT-3.5", "2023b"): read the numbers in place.
        if re.search(r"\d", core):
            core = _mixed(core)
    for sym, rep in SYMBOLS.items():
        if sym in core and len(core) > 1:
            core = core.replace(sym, f" {rep} ")
    return lead + re.sub(r"\s+", " ", core).strip() + trail


_DOTLESS = str.maketrans({"ı": "i", "İ": "I", "ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "ß": "ss"})


def align_tokens(spoken: str) -> list[str]:
    """Tokens for the CTC transcript: uppercase letters and apostrophes only."""
    out = []
    for t in re.split(r"[\s\-—–/]+", spoken):
        t = re.sub(r"[^A-Za-z']", "", unicodedata.normalize("NFKD", t.translate(_DOTLESS))).strip("'").upper()
        if t:
            out.append(t)
    return out


def ends_sentence(word: str) -> bool:
    w = clean(word).lower()
    if w in NON_TERMINAL:
        return False
    w = w.rstrip("\"')]}")
    return bool(re.search(r"[.!?]$", w)) and not re.fullmatch(r"[a-z]\.", w)


@dataclass
class Chunk:
    id: str
    text: str                      # what the TTS engine reads
    words: list[int]               # global word indices covered, in order
    tokens: list[tuple[str, int]] = field(default_factory=list)  # (CTC token, word index)


# Words no English sentence or heading ends on: after one, the sentence goes on.
OPEN_WORDS = set("a an the of to in on for with by at from and or nor but as that than between into onto "
                 "via per is are was were be been being our their its his her my your this these those "
                 "such whose which who when where while if whether".split())


def goes_on(prev: str, nxt: str) -> bool:
    """Does the text after `prev` (the last word of a line, page or column) carry on with the same
    sentence? Yes when `prev` has no closing punctuation and either `nxt` is lowercase or `prev` is a
    word like "the" or "and"."""
    if re.search(r"[.!?:;]['\")\]\u201d\u2019]*$", prev):
        return False
    return bool(re.match(r"[a-z]", nxt)) or prev.lower() in OPEN_WORDS


def ends_sentence_after(words: list[dict], i: int) -> bool:
    """After an abbreviation at word i, does a new sentence start? Yes before a capitalised word
    ("Brown, et al. Language models are..."), no before a lowercase word or a number."""
    j = i + 1
    while j < len(words) and not words[j].get("speak", True):
        j += 1
    return j >= len(words) or bool(re.match(r"[A-Z]", words[j]["t"]))


def para_end(words: list[dict], i: int) -> bool:
    """Does a paragraph end after word i? The next spoken word must start another paragraph, and
    not go on with a sentence that word i left open: a page, column or figure break inside a
    sentence is no paragraph end."""
    j = i + 1
    while j < len(words) and not words[j].get("speak", True):
        j += 1
    if j >= len(words):
        return True
    if words[j]["para"] == words[i]["para"]:
        return False
    return not goes_on(words[i]["t"], words[j]["t"])


def make_chunks(words: list[dict], prefix: str, max_chars: int = 380, min_chars: int = 120) -> list[Chunk]:
    """Group words into sentence-aligned chunks; prefer breaking at paragraph ends.

    `words` items need: t (text), para (paragraph id), speak (bool). Sets w["sent"] in place.
    """
    sentences: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if not w.get("speak", True):
            continue
        cur.append(i)
        if ends_sentence(w["t"]) or para_end(words, i):
            sentences.append(cur)
            cur = []
    if cur:
        sentences.append(cur)
    for si, sent in enumerate(sentences):
        for i in sent:
            words[i]["sent"] = si

    chunks: list[Chunk] = []
    buf: list[int] = []
    buf_len = 0

    def flush():
        nonlocal buf, buf_len
        if buf:
            chunks.append(_build_chunk(words, buf, f"{prefix}_{len(chunks):04d}"))
        buf, buf_len = [], 0

    for sent in sentences:
        slen = sum(len(words[i]["t"]) + 1 for i in sent)
        if buf and buf_len + slen > max_chars:
            flush()
        buf.extend(sent)
        buf_len += slen
        is_title = words[sent[0]]["para"] == words[0]["para"] and not chunks
        if para_end(words, sent[-1]) and (buf_len >= min_chars or is_title):
            flush()
    flush()
    return chunks


_VIP = re.compile(r"(\d+)(?:\((\d+)\))?(?::(\d+)(?:[–—-](\d+))?)?([.,;]?)")


def ref_numbers(t: str) -> str | None:
    """Volume, issue and pages in a reference list entry: "9(8):1735–1780," -> "volume nine, issue
    eight, pages seventeen thirty-five to seventeen eighty,"; "160:781–793." and "15(2)," too."""
    m = _VIP.fullmatch(t)
    if not m or not (m.group(2) or m.group(3)):
        return None
    v, i, p1, p2, end = m.groups()
    parts = [f"volume {_number(v)}"]
    if i:
        parts.append(f"issue {_number(i)}")
    if p1:
        parts.append(f"pages {_number(p1)} to {_number(p2)}" if p2 else f"page {_number(p1)}")
    return ", ".join(parts) + end


def _build_chunk(words: list[dict], idxs: list[int], cid: str) -> Chunk:
    parts, tokens = [], []
    members = set(idxs)
    skip = set()
    for i in idxs:
        if i in skip:
            continue
        text, last = words[i]["t"], i
        if words[i].get("hy") and i + 1 in members:      # "effort-" + "less" -> "effortless"
            text = text[:-1] + words[i + 1]["t"]
            skip.add(i + 1)
            last = i + 1
        elif text.endswith("-") and len(text) > 2 and i + 1 in members and \
                (words[i + 1].get("line"), words[i + 1].get("page")) != (words[i].get("line"), words[i].get("page")) and \
                words[i + 1]["t"][:1].isalnum() and words[i + 1]["t"].lower().strip(",.") not in ("and", "or", "to", "nor"):
            text = text + words[i + 1]["t"]                # "Faster-" + "Transformer" at a line break
            skip.add(i + 1)
            last = i + 1
        sp = (words[i].get("ref") and ref_numbers(text)) or spoken_form(text)
        if text == "al." and not ends_sentence_after(words, last):
            sp = "al"                                    # "Wei et al. showed": no stop after "al"
        if text == "*" and 0 < i < len(words) - 1 and re.search(r"\d\)?$", words[i - 1]["t"]) \
                and re.match(r"\(?\d", words[i + 1]["t"]):
            sp = "times"                                 # "2 * 9"; elsewhere a star is a bullet or a marker
        if para_end(words, last) and not re.search(r"[.!?:;,]['\")\]]*$", sp):
            sp += "."                                    # headings, formulas: end with a full stop
        parts.append(sp)
        for tok in align_tokens(sp):
            tokens.append((tok, i))
    text = tidy_punct(re.sub(r"\s+", " ", " ".join(parts)).strip())
    return Chunk(id=cid, text=text, words=list(idxs), tokens=tokens)


def tidy_punct(text: str) -> str:
    """Leftovers of silenced words: "Bayram , Ali", "pi. .", "two, ." -> one mark, no space before it."""
    text = text.replace("...", "\u2026")
    text = re.sub(r"\s+(?=[,.;:!?](\s|$))", "", text)
    text = re.sub(r"[,;:]\s*(?=[.!?](\s|$))", "", text)            # "two, ." -> "two."
    text = re.sub(r"([.!?])(?:\s*[.,;:])+(?=\s|$)", r"\1", text)   # "pi. ." -> "pi."
    text = re.sub(r"([,;:])(?:\s*[,;:])+(?=\s|$)", r"\1", text)   # ", ," -> ","
    return text.replace("\u2026", "...")


if __name__ == "__main__":
    for s in ["17", "×", "12,609", "1970s", "21st", "$40", "65%", "3.5", "10-20", "Dr.",
              "e.g.,", "(1974).", "B12", "“Hello,”", "1/3"]:
        print(f"{s!r:14} -> {spoken_form(s)!r:40} {align_tokens(spoken_form(s))}")
