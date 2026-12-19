"""Check linked phrases against the development set without calling any model."""
import argparse
from collections import Counter
from pathlib import Path
import sys

READER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(READER))
from common import PROJECT, read_json
from summarize import document_text, source_paragraphs, target_words
from local_summary import short_sections


def sentences(summary):
    for section in summary["sections"]:
        for row in section["sentences"]:
            yield row


def expanded(summary):
    # Match the text initially visible in detailView. Do not count collapsed evidence.
    rows = list(sentences(summary))
    used = set()
    for block in summary["coverage"]["blocks"]:
        points = block.get("points", [])
        for j in block["short"]:
            if j in used:
                continue
            used.add(j)
            point = next((p for p in points if p["match"] == "exact" and p["sentence"] == j), {})
            yield rendered(rows[j], point.get("brief"))
        for point in points:
            if point["match"] != "exact":
                yield rendered(point, point.get("brief"))
    for j, row in enumerate(rows):
        if j not in used:
            yield row


def rendered(row, brief):
    if brief and row.get("status") not in ("review", "conflict"):
        return dict(row, text=brief)
    return row


def check(folder, checks, missing):
    current = read_json(folder / "summary.json")
    path = folder / "summary.baseline.json"
    if path.exists():
        old = read_json(path)
    elif current.get("method") == "reviewed-v2":
        old = current  # the existing edited track was retained
    else:
        raise ValueError(f"Karşılaştırma için önceki özet gerekli, {folder.name}")
    source = read_json(folder / "extract.json")
    text, paras = document_text(source["title"], source_paragraphs(source))
    # The source outline is computed before the existing summary is read into audit().
    # Reconstruct both automatic views using only that outline, ignoring the reviewed rows.
    blocks = current["coverage"]["blocks"]
    auto = short_sections(blocks, target_words(len(text.split())), paras)
    versions = {
        "old": list(sentences(old)),
        "short": list(sentences(current)),
        "wide": list(expanded(current)),
        "auto_short": list(sentences(dict(sections=auto))),
        "auto_wide": [rendered(p, p.get("brief")) for b in blocks for p in b.get("points", [])],
    }
    result = Counter()
    for no, anchor, question, _, required, *extra in checks:
        for n, key in [(no, anchor), *(extra[0] if extra else [])]:
            if not 1 <= n <= len(paras) or key not in paras[n-1]["text"]:
                raise ValueError(f"Kaynak değişmiş, {folder.name} P{n} yeniden incelenmeli.")
        for variant, rows in versions.items():
            if any(no-1 in row["src"] and all(term in row["text"].lower()
                   for term in required.split("|")) for row in rows):
                result[variant] += 1
            elif variant in ("wide", "auto_wide"):
                missing.setdefault(f"{folder.name} P{no} · {question}", []).append(
                    "oynatıcı" if variant == "wide" else "otomatik")
        result["count"] += 1
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=PROJECT / "output" / "updated")
    args = ap.parse_args()
    checks = read_json(READER / "tests" / "coverage_reference.json")
    totals, missing = Counter(), {}
    print(f"{'Kaynak':22} Önce   Kısa  Geniş  Oto kısa  Oto geniş  Toplam")
    def show(title, scores):
        print(f"{title:22} {scores['old']:4} {scores['short']:6} {scores['wide']:6} "
              f"{scores['auto_short']:9} {scores['auto_wide']:10} {scores['count']:7}")
    for doc, cases in checks.items():
        result = check(args.root / doc, cases, missing)
        totals.update(result)
        show(doc, result)
    show("Toplam", totals)
    if missing:
        print("Geniş özette bağlantı ve ifade birlikte bulunamadı")
        for label, views in missing.items():
            print(label, "·", ", ".join(views))
    print("Bu geliştirme kontrolü anlam doğruluğunu veya tam kapsamı ölçmez.")


if __name__ == "__main__":
    main()
