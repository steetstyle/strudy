"""Repair recognizable text-layer corruption only with evidence elsewhere in the same book."""
from functools import lru_cache
import re
from common import read_json

# Keep both the undamaged prefix and suffix. Accept a reconstruction only
# if the resulting word is unambiguous and occurs intact in this book.
NOISE=re.compile(r"\b([a-z]{2,})\d+;([a-z]{4,})\b|"
                 r"\b([a-z]{2,}) [a-z]{1,2} [A-Z][a-z]+-([a-z]{4,})\b|"
                 r"\b([a-z]{2,})[A-Z][a-z]{3,} [a-z]{1,3} ([a-z]{4,})\b")
ECHO=re.compile(r"\b([a-z]{1,12}) ([A-Z][a-z]{2})[a-z] [a-z]{1,5},? \1 \2([a-z]*)\b")
JOIN=re.compile(r"\b([A-Za-z][a-z]{2,})([A-Z][a-z]{2,})\b")


@lru_cache(maxsize=64)
def terms(path,mtime):
    return tuple(w["t"] for page in read_json(path)["pages"] for w in page["words"] if w.get("speak",True))


@lru_cache(maxsize=2)
def lexicon(stamps):
    return {w for path,stamp in stamps for t in terms(path,stamp) for w in re.findall(r"\b[A-Za-z]+\b",t)}


def substitutions(text,words):
    out={}
    for m in NOISE.finditer(text):
        start,tail=[v for v in m.groups() if v]
        valid={start+tail[i:] for i in range(len(tail)-2) if start+tail[i:] in words}
        if len(valid)==1:
            out[m[0]]=valid.pop()
    for m in ECHO.finditer(text):
        word=m[1]+m[3]
        if word in words:
            out[m[0]]=word
    for m in JOIN.finditer(text):
        # Restrict name splitting to known neighboring words. Preserve acronyms
        # and brand names without independent support for both halves.
        if m[1] in words and m[2] in words and m[1].lower() in {"with","when","why","say","from","and","the","for","about","that"}:
            out[m[0]]=m[1]+" "+m[2]
    return out


def for_book(root,key):
    path=root/"chapters.json"
    if not path.exists():
        return {}
    files=[root/c["id"]/"extract.json" for c in read_json(path)]
    stamps=tuple((p,p.stat().st_mtime_ns) for p in files if p.is_file())
    words=lexicon(stamps)
    here=root/key/"extract.json"
    return substitutions(" ".join(terms(here,here.stat().st_mtime_ns)),words)


def corrected(text,changes):
    for old,new in changes.items():
        if old in text:
            text=re.sub(r"(?<!\w)"+re.escape(old)+r"(?!\w)",new,text)
    return text
