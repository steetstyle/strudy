"""Complete missing local summaries, voices and videos. Keep existing playable editions."""
import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import subprocess
import sys

from common import read_json, write_json, PROJECT
from engines.gpu_queue import gpu_slot
import media

HERE=Path(__file__).resolve().parent


def run(script, *args):
    env=os.environ.copy()
    env.update(STRUDY_OUTPUT=str(media.REVISED), HF_HUB_OFFLINE="1", PYTHONUTF8="1",
               HF_HUB_DISABLE_TELEMETRY="1",TRANSFORMERS_OFFLINE="1",TOKENIZERS_PARALLELISM="false")
    if "--cpu" in args:
        env.update(STRUDY_CPU="1", CUDA_VISIBLE_DEVICES="-1")
    result = subprocess.run([sys.executable, "-u", str(HERE / script), *args], env=env, cwd=PROJECT)
    if result.returncode:
        raise SystemExit(result.returncode)


def link_recordings(rows):
    """A short recording may have been made before its full narration existed."""
    from summarize import para_times
    for item in rows:
        if not item.get("audio") or not item.get("summaryAudio"):
            continue
        path = (media.ROOT / item["summaryAudio"]).with_suffix(".json")
        summary = read_json(path)
        book = read_json((media.ROOT / item["audio"]).with_name("book.json"))
        if book.get("fp") and book["fp"] != summary.get("book_fp"):
            summary.update(book_fp=book["fp"], para_t0=para_times(item["id"], summary, pages=book["pages"]))
            write_json(path, summary, 1)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cpu",action="store_true",help="generate speech and align without CUDA")
    ap.add_argument("--verify",action="store_true",help="validate existing media only")
    ap.add_argument("--watch",action="store_true",help="Process new papers locally as they arrive")
    ap.add_argument("--inbox",action="store_true",help="Process a single stable batch of new papers")
    ap.add_argument("--gate",action="store_true",help="Decode narration, measure breaks and check source links before publishing")
    ap.add_argument("--stop",action="store_true",help="Stop the local watcher after its current paper")
    args=ap.parse_args()
    if args.watch or args.stop or args.inbox:
        import local_queue
        if args.stop:
            return local_queue.stop()
        return local_queue.watch(args.cpu,once=args.inbox)
    if args.verify:
        run("media.py","--verify")
        run("listen.py","--verify")
        run("listen.py","--deep","--verify")
        run("topics.py","--verify")
        run("book_summary.py","--verify")
        if args.gate:
            run("inceleme/ses_kaniti.py","--release",*(["--cpu"] if args.cpu else []))
            run("listen_checks.py")
            run("local_checks.py")
        return
    run("summarize.py","--library","--local")
    rows=media.publish(decode=True)
    missing=[r["id"] for r in rows if not r.get("local")]
    if missing:
        raise SystemExit("Yerel dil modelini veya kurulumu kontrol edin · "+", ".join(missing))
    small=[r["id"] for r in rows if not r.get("summaryAudio")]
    full=[r["id"] for r in rows if not r.get("audio")]
    if small or full:
        processor=["--cpu"] if args.cpu else []
        with (nullcontext() if args.cpu else gpu_slot()):
            run("fill_voice_cache.py",*processor,"--chapter",*small,"--full",*full)
            run("align_library.py",*processor,"--full",*full)
        run("assemble_library.py","--full",*full)
        rows=media.publish()
    for entry in rows:
        if not entry.get("audio") or (entry.get("video") and entry["id"] not in full):
            continue
        from fast_video import render
        key=entry["id"]
        folder=(media.ROOT/entry["audio"]).parent
        print(render(key,folder,software=args.cpu),flush=True)
        media.publish()
    link_recordings(rows)
    run("media.py","--verify")
    run("listen.py", *([] if args.cpu else ["--gpu"]))
    run("listen.py","--deep", *([] if args.cpu else ["--gpu"]))
    run("topics.py", *([] if args.cpu else ["--gpu"]))
    run("book_summary.py")
    run("voice_repair.py",*(["--cpu"] if args.cpu else []))
    run("listen_checks.py")
    if args.gate:
        run("local_checks.py")


if __name__=="__main__":
    main()
