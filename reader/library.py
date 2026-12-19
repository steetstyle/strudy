"""Index optional revised editions, and measure legacy tracks without rewriting them."""
import argparse
import os
from common import PROJECT, read_json, write_json
from quality import measure

ROOT = PROJECT / "output"
EDITIONS = ROOT / "updated"


def publish(levels=False):
    EDITIONS.mkdir(exist_ok=True)
    path = EDITIONS / "library.json"
    prior = read_json(path) if path.exists() else {}
    library = {}
    entries = {d.name for parent in (ROOT, EDITIONS) for d in parent.iterdir()
               if d.is_dir() and (d / "extract.json").exists()}
    for doc in sorted(entries):
        edition = EDITIONS / doc
        info = {}
        for key, name in (("summary", "summary.json"), ("book", "book.json"), ("text", "extract.json"),
                          ("topicText","topic-text.json")):
            if (edition / name).is_file():
                info[key] = True
        if info.get("summary") and (edition / "summary.local.json").is_file():
            base=read_json(edition / "summary.json")
            alt=read_json(edition / "summary.local.json")
            if base.get("coverage",{}).get("input") == alt.get("source_fp") and alt.get("source_fp"):
                info["localSummary"] = True
        for key, name in (("original", "book.json"), ("originalSummary", "summary.json")):
            old = ROOT / doc / name
            if not old.exists():
                continue
            obj = read_json(old)
            fp = obj.get("audio_fp") or obj.get("fp") or [obj.get(k) for k in ("engine","voice","duration")]
            prev = prior.get(doc, {}).get(key, {})
            if obj.get("loudness") or not obj.get("audio") or not fp:
                continue
            if prev.get("fp") == fp:
                info[key] = prev
            elif levels:
                stats = measure(old.parent / obj["audio"])
                info[key] = dict(fp=fp, **stats)
                print(doc, name, stats["LUFS"], flush=True)
        library[doc] = info
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    write_json(tmp, library, 1)
    tmp.replace(path)
    print(f"{len(library)} kaynak, {sum(bool(d.get('summary')) for d in library.values())} güncel özet")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--levels", action="store_true", help="measure old files for playback-only attenuation")
    publish(p.parse_args().levels)
