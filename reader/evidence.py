"""Local evidence retrieval, numeric checks and extractive reading notes.

A source link is a pointer for inspection, never an entailment score. All indices
are zero-based from here on. Quotes come from the extraction, never from the LLM.
"""
from collections import Counter, defaultdict
import math
import re

NUM = re.compile(r"(?<![\w.])[+-]?\d+(?:,\d{3})*(?:\.\d+)?%?(?!\w)")
STOP = set("""a an the of and are for than many more most may on from any as not can by had has have
in if into with is or our it we their that this these those at to be so they was were been while
will when which how all also only using use used such out other but each its between their both""".split())


def terms(text):
    return set(re.findall(r"[a-z]+|\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d)", "", text.lower()))) - STOP


def numbers(text):
    return {s.replace(",", "") for s in NUM.findall(text.replace("−", "-"))}


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“])', text) if s.strip()]


def best_quote(text, query):
    # Preserve contiguous quotations when adjacent sentences carry different
    # parts of a claim. A short heading alone is rarely adequate support.
    keys = terms(query)
    for i, word in enumerate("zero one two three four five six seven eight nine ten".split()):
        if word in keys:
            keys.add(str(i))
    parts = sentences(text) or [text]
    digits = numbers(query) & numbers(text)
    def score(part):
        overlap = keys & terms(part)
        return (len(digits & numbers(part)), len(overlap) - int(len(part.split()) < 7), len(part))
    best = max(range(len(parts)), key=lambda i: score(parts[i]))
    first = last = best
    for j in (best-1, best+1):
        if 0 <= j < len(parts) and len(keys & (terms(parts[j]) - terms(parts[best]))) >= 2:
            first, last = min(first, j), max(last, j)
    quote = " ".join(parts[first:last+1])
    return text if quote not in text or digits - numbers(quote) else quote


# Restrict comparisons to an explicit metric, task and dataset/year. Other changes
# in experimental setup can still explain a difference, so flag rather than correct.
TASK = re.compile(r"\b([A-Za-z]+)-?to-([A-Za-z]+)\b", re.I)
SCORE = re.compile(r"\b(BLEU|F1|ROUGE-?\w*|accuracy|precision|recall)\b"
                   r"(?: score)?(?: of| is| was| =|:)?\s*(\d+(?:\.\d+)?%?)", re.I)
DATASET = re.compile(r"\b(?:WMT\s*\d{4}|[A-Z][A-Z0-9-]{2,}\d+[A-Z0-9-]*)\b")


def comparison_index(paras):
    index = defaultdict(dict)
    for i, p in enumerate(paras):
        if p.get("table"):
            continue
        for phrase in sentences(p["text"]):
            tasks, datasets = TASK.findall(phrase), DATASET.findall(phrase)
            if len(tasks) != 1 or len(datasets) != 1:
                continue
            task = "-to-".join(tasks[0]).lower()
            for metric, value in SCORE.findall(phrase):
                index[(datasets[0], task, metric.upper())][value] = i
    return {k: v for k, v in index.items() if len(v) > 1}


def conflicts(text, index):
    hits = []
    for (dataset, task, metric), values in index.items():
        if task not in text.lower() or metric.lower() not in text.lower():
            continue
        if DATASET.search(text) and dataset not in text:
            continue
        if not numbers(text).intersection(values):
            continue
        hits.append(dict(scope=f"{dataset} · {task} · {metric}", values=values))
    return hits


def link(sections, paras, allowed, embed=None, *, reviewed=False):
    """Semantic anchor + coverage of missing terms. Recheck numbers and references."""
    rows = [(s["title"], t) for s in sections for t in s["sentences"]]
    if not rows or not paras:
        raise ValueError("Özet veya kaynak paragrafı boş.")
    texts = [p["text"] for p in paras]
    bags = [terms(t) for t in texts]
    dfs = Counter(w for bag in bags for w in bag)
    weights = {w: 1 + math.log((1+len(texts))/(n+1)) for w, n in dfs.items()}
    index = comparison_index(paras)
    sims = None
    if embed:
        sims = (embed([t["text"] for _, t in rows]) @ embed(texts).T).tolist()
    for k, (title, s) in enumerate(rows):
        text = s["text"]
        keys = terms(text)
        pool = [n-1 for n in (allowed or {}).get(title, [])] or list(range(len(paras)))
        exact = s.get("extract")
        if exact is not None and (not 0 <= exact < len(paras) or text not in texts[exact]):
            raise ValueError("Alıntı kaynağıyla eşleşmiyor.")
        # Written citations are hints only. Ignore nonexistent or unrelated labels.
        labels = s.pop("hints", [])
        if reviewed and any(not 0 <= i < len(paras) for i in labels):
            raise ValueError(f"Kaynak numarası geçersiz: {text}")
        hints = labels if reviewed else [i for i in labels if i in pool and len(keys & bags[i]) >= 2]
        def fit(i):
            return math.fsum(weights[w] for w in keys & bags[i]) / max(1, len(keys))
        ranked = sorted(pool, key=lambda i: (sims[k][i] if sims else fit(i), fit(i)), reverse=True)
        chosen = [exact] if exact is not None else []
        if not chosen:
            chosen = list(dict.fromkeys(hints if reviewed else hints[:3])) or [ranked[0]]
            remaining = keys.difference(*(bags[i] for i in chosen))
            while remaining and len(chosen) < 3 and not (reviewed and hints):
                def gain(i):
                    return math.fsum(weights[w] for w in remaining & bags[i])
                pick = max(ranked, key=gain)
                covered = bags[pick] & remaining
                if not covered or (len(covered) == 1 and not covered & numbers(text)
                                   and len(next(iter(covered))) < 5):
                    break
                chosen.append(pick)
                remaining -= covered
        s["conflicts"] = conflicts(text, index)
        for issue in s["conflicts"]:
            for j in issue["values"].values():
                if j not in chosen:
                    chosen.append(j)
        s["src"] = chosen
        s["evidence"] = [{"src": i, "quote": text if exact is not None and i == exact
                          else best_quote(texts[i], text)} for i in chosen]
        missing = numbers(text).difference(*(numbers(e["quote"]) for e in s["evidence"]))
        s["missing_numbers"] = sorted(missing)
        weak = not keys or len(keys & set().union(*(bags[i] for i in chosen))) < min(2, len(keys))
        s["status"] = ("conflict" if s["conflicts"] else "review" if missing or weak
                       else "excerpt" if exact is not None else "linked")


def extractive(paras, sections, budget):
    """Select verbatim, readable sentences across sections, without any model."""
    groups = [(name, ids) for name, ids in sections if ids]
    if len(groups) == 1 and not groups[0][0]:
        ids = groups[0][1]
        size = max(1, math.ceil(len(ids) / 5))
        groups = [("", ids[i:i+size]) for i in range(0, len(ids), size)]
    counts = Counter(w for p in paras if not p.get("table") for w in terms(p["text"]))
    candidates = []
    for g, (name, ids) in enumerate(groups):
        options = []
        for n in ids:
            p = paras[n-1]
            if p.get("table"):
                continue
            for j, text in enumerate(sentences(p["text"])):
                if not 9 <= len(text.split()) <= 55 or not re.search(r'[.!?]["”]?$', text):
                    continue
                if (not re.match(r"[A-Z]", text) or re.search(r"[=|\\]|https?://|[{}◇]", text)
                        or re.match(r"^(?:Figure|Table|Footnote|See|In Figure)\b", text)):
                    continue
                words = terms(text)
                score = sum(math.log1p(counts[w]) for w in words)/math.sqrt(len(text.split()))
                if re.search(r"\b(?:propose|find|show|results?|conclude|introduce|achieve|limitations?)\b", text, re.I):
                    score += 2
                options.append((score, n-1, j, text))
        for rank, (_, i, j, text) in enumerate(sorted(options, reverse=True)[:3]):
            candidates.append((rank, g, i, j, text))
    chosen, seen = [], []
    for _, g, i, j, text in sorted(candidates):
        keys = terms(text)
        if len(text.split()) > budget or any(len(keys & old) > .65*len(keys | old) for old in seen):
            continue
        chosen.append((g, i, j, text))
        seen.append(keys)
        budget -= len(text.split())
    out = {}
    for g, i, _, text in sorted(chosen):
        out.setdefault(g, {"title": groups[g][0], "sentences": []})["sentences"].append(
            {"text": text, "extract": i})
    return list(out.values())


def questions(sections):
    """Cloze prompts with source-verbatim answers, one per summary section."""
    out = []
    used = set()
    skip = STOP | {"figure", "table", "section", "appendix", "however", "therefore",
                   "although", "because", "instead", "example", "following", "different"}
    for sec in sections:
        choices = []
        for sent in sec["sentences"]:
            if sent["status"] in ("review", "conflict"):
                continue
            for e, text in ((e, t) for e in sent["evidence"] for t in sentences(e["quote"])):
                if not 9 <= len(text.split()) <= 50 or "|" in text or "=" in text:
                    continue
                if re.search(r"\w{3,}\d{3,}|[{}]", text):
                    continue
                for match in re.finditer(r"\b(?:\d+(?:[.,]\d+)*%?|[A-Z][\w-]{2,}|[a-z]{7,})\b", text):
                    key = match[0]
                    if (match.start() < 2 or key.lower() in skip | used or text.lower().count(key.lower()) != 1
                            or re.search(r"(Figure|Table|Section|Appendix) $", text[:match.start()])):
                        continue
                    score = (2 if key[0].isupper() or key[0].isdigit() else 0) + min(len(key), 12)/10
                    if key.lower() in terms(sent["text"]):
                        score += 2
                    choices.append((score, dict(prompt=text[:match.start()] + "____" + text[match.end():],
                                                answer=key, src=e["src"], title=sec["title"])))
        if choices:
            choice = max(choices, key=lambda pair: pair[0])[1]
            out.append(choice)
            used.add(choice["answer"].lower())
    return out
