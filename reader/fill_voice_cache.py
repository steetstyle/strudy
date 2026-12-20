"""Batch local speech synthesis across documents while leaving room for existing GPU jobs."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
import time

import build
import summarize
from common import OUTPUT, CACHE, ENGINE_PYTHON, read_json, write_json
from textprep import make_chunks


def gpu_free():
    if sys.platform == "darwin":
        import torch
        if not torch.backends.mps.is_available():
            return 0
        budget = torch.mps.recommended_max_memory() - torch.mps.driver_allocated_memory()
        return max(0, budget // 2**20)
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                                  text=True, timeout=15)
    return int(out.splitlines()[0])


def tasks(keys, voice, full=False):
    items = {}
    for key in keys:
        folder = OUTPUT / key
        if full:
            words = build.flat_words(read_json(folder / "extract.json"))
        else:
            path = folder / "summary.local.json"
            if not path.is_file():
                path = folder / "summary.json"
            data = read_json(path)
            if data.get("method") != "local-excerpts":
                raise ValueError(f"{key} için otomatik sürüm hazırlanmalı")
            words = summarize.summary_words(data)
        for c in make_chunks(words, key if full else key + "_sum"):
            path = build.chunk_wav_path("kokoro", voice, c.text)
            items[path] = dict(text=c.text, out=str(path))
    return items


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--chapter", nargs="*")
    ap.add_argument("--full", nargs="*", default=[])
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--reverse", action="store_true")
    a = ap.parse_args()
    if sys.platform == "darwin" and not a.cpu:
        import torch
        a.cpu = not torch.backends.mps.is_available() or gpu_free() < 7800
    keys = sorted(read_json(OUTPUT/"library.json")) if a.chapter is None else a.chapter
    items = tasks(keys, a.voice)
    items.update(tasks(a.full, a.voice, True))
    path = CACHE / "jobs" / f"prefill_{os.getpid()}.json"
    worker = Path(__file__).parent / "engines" / "worker.py"
    env = os.environ.copy()
    if a.cpu:
        env.update(STRUDY_CPU="1", CUDA_VISIBLE_DEVICES="-1")
    else:
        env.pop("STRUDY_CPU", None)
        env.pop("CUDA_VISIBLE_DEVICES", None)
    env.update(HF_HUB_OFFLINE="1", PYTHONUTF8="1")
    print(f"{len(items)} parça · {path}", flush=True)
    while True:
        todo = [job for target,job in items.items() if not target.is_file()]
        if not todo:
            print("Tüm ses parçaları hazır.", flush=True)
            return
        if not a.cpu and gpu_free() < 7800:
            time.sleep(12)
            continue
        if a.reverse:
            todo.reverse()
        print(f"{len(todo)} bekleyen parça", flush=True)
        write_json(path, dict(engine="kokoro", voice=a.voice, seed=1234, items=todo,
                              reserve_gpu_mb=0 if a.cpu else 4600))
        command = [str(ENGINE_PYTHON["kokoro"]), str(worker), str(path)]
        with subprocess.Popen(command, stdout=subprocess.PIPE, text=True, encoding="utf-8", env=env) as proc:
            for n, line in enumerate(proc.stdout, 1):
                if n == 1 or n % 50 == 0:
                    print(f"{n}/{len(todo)} · {line.strip()[-45:]}", flush=True)
            if proc.wait():
                raise SystemExit(f"Ses motoru çıkış kodu {proc.returncode}")
        time.sleep(3)


if __name__ == "__main__":
    main()
