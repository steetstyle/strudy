"""Publish available audio from the shared local speech/alignment cache, without a second GPU job."""
from __future__ import annotations

import argparse
import time

from align_library import edition, plan
import build
from common import CACHE, OUTPUT, read_json, write_json
import library
import summarize


class Pending(Exception):
    pass


class CachedAligner:
    device = "cpu"
    share_cache = True

    def align(self, path, tokens):
        raise Pending("Hizalama bekleniyor")


def prerequisites(chunks, voice):
    aligner = CachedAligner()
    retry = []
    for chunk in chunks:
        for attempt in range(build.RETRIES + 1):
            path=build.chunk_wav_path("kokoro",voice,chunk.text,attempt)
            if not path.exists():
                if attempt==0:
                    raise Pending("Ses parçası bekleniyor")
                retry.append((attempt,chunk.text))
                break
            clean=path.with_name(path.stem+"_clean.wav")
            if not clean.exists() or clean.stat().st_mtime_ns < path.stat().st_mtime_ns:
                raise Pending("Hizalama bekleniyor")
            row=build.align_chunk(path,chunk,aligner)
            if row["sequence_error"]<=build.MAX_SEQUENCE_ERROR and "unaligned" not in row["flags"]:
                break
    return retry


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--full",nargs="*",default=[])
    ap.add_argument("--voice",default="af_heart")
    ap.add_argument("--wait",action="store_true")
    a=ap.parse_args()
    available=list(plan(a.full))
    while available:
        pending=[]
        retry=[]
        for key,full,chunks in available:
            if not full:
                brief=read_json(edition(key))
                if not brief.get("coverage",{}).get("writer"):
                    pending.append((key,full,chunks))
                    continue
            try:
                missing=prerequisites(chunks,a.voice)
                if missing:
                    retry.extend(missing)
                    pending.append((key,full,chunks))
                    continue
            except Pending:
                pending.append((key,full,chunks))
                continue
            print(f"{key} · {'tam metin' if full else 'özet'} hazırlanıyor",flush=True)
            if full:
                build.build_chapter(key,"kokoro",a.voice,CachedAligner())
            else:
                summarize.build_audio(key,CachedAligner(),"kokoro",a.voice,automatic=True)
            library.publish()
        write_json(CACHE/"jobs"/"voice_retries.json",retry)
        print(f"{len(pending)} kayıt bekliyor · {len(retry)} deneme", flush=True)
        if not pending or not a.wait:
            break
        if len(pending)==len(available):
            time.sleep(35)
        available=pending


if __name__=="__main__":
    main()
