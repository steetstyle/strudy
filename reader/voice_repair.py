"""Regenerate only suspect sentences and check the delivered AAC before promotion."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from copy import deepcopy

import book_summary
import build
import delivery
import listen
import narration
import quality
import topics
from align import Aligner
from common import read_json, write_json
from engines.gpu_queue import gpu_slot
from research import audio_evidence

ROOT = topics.ROOT
SPEEDS = listen.SPEEDS + narration.EXTRA_SPEEDS


def flagged(q):
    return bool(q["flags"]) or q["sequence_error"] > .12


def missing_units(expected, heard):
    # Extra checks for expanded expressions outside the general metric's unit list.
    terms = {"THOUSANDTHS", "SECOND", "CENTS", "CENT", "BIT"}
    def units(t):
        return [w for w in t.replace("PER CENT", "PERCENT").split() if w in terms]
    return units(expected) != units(heard)


def problems(plans, reports):
    issues = set()
    for key, plan in plans.items():
        issues.update((key, a["index"]) for a in reports[key]["alerts"])
        issues.update((key, q["index"]) for q in reports[key].get("checked", [])
                      if missing_units(q["expected"], q["heard"]))
        issues.update((key, i) for i, s in enumerate(listen.sentences(plan)) if flagged(s["qc"]))
    return issues


def alternatives(item, paras):
    seen = set()
    support = delivery.supported(item, paras)
    for style in delivery.STYLES:
        mode = dict(style=style)
        if support:
            mode["support"] = support
        c = listen.make_chunk(dict(item, delivery=mode))
        tts = getattr(c, "synthesis", c.text)
        if tts not in seen:
            yield mode, c
            seen.add(tts)


def aligned(c, attempt, model):
    q = build.align_chunk(listen.audio_path(c, attempt, SPEEDS), c, model)
    # As in listen.align, apply current spacing checks even on older alignments.
    flags = quality.review_flags(q["flags"], " ".join(t for t, _ in c.tokens), q["heard"])
    return dict(q, attempt=attempt, flags=flags)


def choose(rows, plans, issues, model, tried, deep=False):
    jobs = []
    for row in rows:
        key = row["id"]
        indices = sorted(i for k, i in issues if key == k)
        if not indices:
            continue
        items = list(listen.sentences(plans[key]))
        paras = listen.source(row)[2]
        for i in indices:
            s = items[i]
            current = listen.make_chunk(s)
            tried[key, i].add((getattr(current, "synthesis", current.text), s["qc"]["attempt"]))
            for mode, c in alternatives(s, paras):
                jobs.append(((key, i), mode, c))
    good = defaultdict(list)
    for attempt in range(len(SPEEDS) if deep else len(listen.SPEEDS)):
        pending = [(pos, mode, c) for pos, mode, c in jobs
                   if (getattr(c, "synthesis", c.text), attempt) not in tried[pos]]
        listen.synthesize([c for _, _, c in pending], attempt, gpu=model.device=="cuda", speeds=SPEEDS)
        for pos, mode, c in pending:
            q = aligned(c, attempt, model)
            expected = " ".join(t for t, _ in c.tokens)
            if not flagged(q) and not missing_units(expected, q["heard"]):
                # Prefer the regular pace for ties. Use natural wording before a paraphrase.
                score = q["cer"] + abs(1-SPEEDS[attempt])*.045 + delivery.STYLES.index(mode["style"])*.002
                good[pos].append((score, mode, c, attempt))
    changed = set()
    for (key, i), choices in sorted(good.items()):
        _, mode, c, attempt = min(choices, key=lambda x: x[0])
        s = list(listen.sentences(plans[key]))[i]
        s["delivery"] = mode
        s["qc"]["attempt"] = attempt
        tried[key, i].add((getattr(c, "synthesis", c.text), attempt))
        changed.add(key)
    print(f"{len(issues)} uyarı · {len(good)} uygun okuma · {len(changed)} kayıt", flush=True)
    return changed


def render(rows, plans, changed, model):
    work = []
    for row in rows:
        if row["id"] not in changed:
            continue
        p = plans[row["id"]]
        p["fingerprint"] = topics.audio_signature(p, topics.signature(row))
        jobs = [(listen.make_chunk(s), s["qc"]["attempt"]) for s in listen.sentences(p)]
        work.append((p, jobs))
    # The original cache can be cold after restoring a library on another machine.
    for attempt in range(len(SPEEDS)):
        listen.synthesize([c for _, jobs in work for c, n in jobs if n == attempt],
                          attempt, gpu=model.device=="cuda", speeds=SPEEDS)
    def publish(target):
        plan, results = target
        listen.publish_track(plan, results, save=False, by_id=True)
        topics.check_audio(plan)
    with ThreadPoolExecutor(max_workers=3 if model.device=="cuda" else 1) as pool:
        futures = []
        for p, jobs in work:
            results = {c.id: aligned(c, n, model) for c, n in jobs}
            futures.append(pool.submit(publish, (p, results)))
        for f in futures:
            f.result()


def combine(plans, changed, record):
    if not record or not any(c["id"] in changed for c in record["chapters"]):
        return record
    book = book_summary.outline()
    return book_summary.assemble(book, [plans[c["id"]] for c in book["chapters"]])


def promote(rows, originals, plans, reports, book):
    """Audio names are immutable. Switch references only after all checks pass."""
    updates = {}
    if read_json(ROOT/"media.json") != rows:
        raise ValueError("Ses denetimi sırasında kütüphane değişti.")
    for r in rows:
        k = r["id"]
        folder = ROOT/k
        p = plans[k]
        if read_json(folder/"topics.json") != originals[k]:
            raise ValueError(k+" · Özet değişti.")
        if originals[k]["fingerprint"] != p["fingerprint"]:
            if not topics.current(p, topics.signature(r)):
                raise ValueError(k+" · Kaynak eski.")
            _, notes, paras = listen.source(r)
            topics.verify_text(p, paras, notes)
            topics.check_audio(p)
            updates[folder/"topic-text.json"] = topics.text_view(p, notes, p["reading"])
            updates[folder/"topics.json"] = p
        updates[folder/"audio-review.json"] = reports[k]
    if book:
        updates[ROOT/"whole.json"] = book
    # Originals stay on disk if validation or the final write fails.
    prior = {path: read_json(path) for path in updates}
    index = ROOT/"topics.json"
    previous = read_json(index)
    try:
        for path, data in updates.items():
            if data != prior[path]:
                write_json(path, data, 1)
        topics.index(rows)
    except BaseException:
        for path, data in prior.items():
            if data != updates[path]:
                write_json(path, data, 1)
        write_json(index, previous, 1)
        raise


def repair(cpu=False, rounds=3):
    rows = read_json(ROOT/"media.json")
    reports = audio_evidence.release(cpu, diagnose=True)
    originals = {r["id"]: read_json(ROOT/r["id"]/"topics.json") for r in rows}
    issues = problems(originals, reports)
    if not issues:
        print("Yeniden seslendirme gerekmiyor.", flush=True)
        return
    plans = deepcopy(originals)
    listen.WORK.mkdir(exist_ok=True, parents=True)
    book = read_json(ROOT/"whole.json") if (ROOT/"whole.json").exists() else None
    model = Aligner("cpu" if cpu else "cuda")
    model.share_cache = True
    tried = defaultdict(set)
    best = set(issues)
    accepted = None
    for n in range(rounds):
        changed = choose(rows, plans, issues, model, tried, deep=n>0)
        if not changed:
            if n:
                break
            continue
        render(rows, plans, changed, model)
        book = combine(plans, changed, book)
        checks = audio_evidence.review(book, plans=plans, model=model, diagnose=True)
        issues = problems(plans, checks)
        print(f"{n+1}. dinleme · {len(issues)} uyarı", flush=True)
        # Never trade a new fault elsewhere for a lower total.
        if issues < best:
            best = set(issues)
            accepted = deepcopy((plans, checks, book))
        if not issues:
            break
    for key, report in (accepted[1] if accepted else reports).items():
        audio_evidence.require_complete(key, report)
    if accepted:
        promote(rows, originals, *accepted)
    if best:
        print(f"{len(best)} parça inceleme bekliyor.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()
    with (nullcontext() if args.cpu else gpu_slot()):
        repair(args.cpu)
