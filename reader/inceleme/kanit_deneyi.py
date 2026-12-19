"""Small retrieval test for the existing p03 summary. CPU only, uses the local MiniLM cache."""
import hashlib
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

os.environ.update(HF_HUB_OFFLINE="1", CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="2",
                  MKL_NUM_THREADS="2", TOKENIZERS_PARALLELISM="false")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import OUTPUT, read_json
from summarize import STOP, document_text, embed, source_paragraphs, top_sections

# One hand-picked reference set per sentence, in order. All indices refer to
# summary.json's zero-based paras, NOT the one-based labels in the LLM prompt.
# These measure retrieval of target passages, not the truth of the claims.
TARGETS = [
    {0, 89}, {90}, {1, 2}, {3}, {4}, {5}, {6}, {8}, {10}, {12}, {13},
    {16, 18}, {28, 33}, {44, 45}, {51, 52, 53}, {54}, {56}, {61}, {61},
    {62, 64}, {65, 69, 70}, {71}, {74}, {85, 86}, {89}, {90}, {91},
]


def terms(text):
    return set(re.findall(r"[a-z]+|[0-9]+(?:\.[0-9]+)?", re.sub(r"(?<=\d),(?=\d)", "", text.lower()))) - STOP


def experiment():
    folder = OUTPUT / "p03_vaswani2017"
    summary = read_json(folder / "summary.json")
    data = read_json(folder / "extract.json")
    items = source_paragraphs(data)
    _, paras = document_text(data["title"], items)
    allowed = dict(top_sections(items))
    rows = [(sec["title"], s) for sec in summary["sections"] for s in sec["sentences"]]
    questions = [s["text"] for _, s in rows]
    texts = [p["text"] for p in paras]
    fingerprint = hashlib.sha256("\n".join(questions + texts).encode()).hexdigest()
    if fingerprint != "6c1818d3d7160d51b22e2ca683de557562e85ddddd0cc9f73716be9f67716186":
        raise SystemExit("Metin değişmiş. Paragraf ve cümle etiketlerini yeniden denetleyin.")
    similarities = (embed(questions) @ embed(texts).T).tolist()
    bags = [terms(t) for t in texts]
    df = Counter(w for bag in bags for w in bag)
    weights = {w: math.log((len(texts) + 1) / (count + 1)) for w, count in df.items()}

    methods = {"stored": [], "top3": [], "coverage": [], "same_budget": []}
    for (section, sent), scores in zip(rows, similarities):
        candidates = [j - 1 for j in allowed.get(section, [])] or list(range(len(texts)))
        ranked = sorted(candidates, key=lambda j: -scores[j])
        methods["stored"].append(sent["src"])
        methods["top3"].append(ranked[:3])
        # Use the closest paragraph as anchor. Fill up to two remaining slots
        # with passages covering as-yet unexplained words in the same section.
        chosen = ranked[:1]
        remaining = terms(sent["text"]) - bags[chosen[0]]
        for _ in range(2):
            def gain(j):
                return math.fsum(weights[w] for w in remaining & bags[j])

            pick = max(ranked, key=gain)
            if gain(pick) <= 0:
                break
            chosen.append(pick)
            remaining -= bags[pick]
        methods["coverage"].append(chosen)
        methods["same_budget"].append(chosen[:len(sent["src"])])

    for name, selections in methods.items():
        hits = sum(len(g.intersection(s)) for g, s in zip(TARGETS, selections, strict=True))
        print(name, json.dumps({
            "all_targets_found": sum(g.issubset(s) for g, s in zip(TARGETS, selections)),
            "sentences": len(rows), "target_hits": hits, "targets": sum(map(len, TARGETS)),
            "candidates": sum(map(len, selections)),
            "misses": [i for i, (g, s) in enumerate(zip(TARGETS, selections), 1) if not g.issubset(s)],
        }))
    for i, target in enumerate(TARGETS):
        print(f"{i + 1:2}  {sorted(target)}", *(selections[i] for selections in methods.values()))


if __name__ == "__main__":
    experiment()
