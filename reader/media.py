"""Inventory the playable local editions. Validate before marking media as ready."""
import argparse
from pathlib import Path
import time

import av
from common import PROJECT, read_json, write_json
from video import cuts_of

ROOT=PROJECT/"output"
REVISED=ROOT/"updated"


def playable(file, expected, video=False, decode=False):
    if not file.is_file() or not file.stat().st_size:
        return False
    try:
        with av.open(str(file)) as container:
            streams=[container.streams.audio[0]]
            if video:
                picture=container.streams.video[0]
                if (picture.codec_context.width,picture.codec_context.height)!=(1920,1080):
                    return False
                streams.append(picture)
            for s in streams:
                if not s.duration or abs(float(s.duration*s.time_base)-expected)>.3:
                    return False
                if decode:
                    for at in (0, .5, .98):
                        container.seek(int(s.duration*at),stream=s,backward=True)
                        frame=next(container.decode(s))
                        if frame.time is None or frame.time>expected+.3:
                            return False
    except (IndexError,OSError,StopIteration,ValueError,av.error.FFmpegError):
        return False
    return True


def link(path):
    return path.relative_to(ROOT).as_posix()


def row(key, decode=False):
    folder=REVISED/key
    path=folder/"summary.local.json"
    if not path.exists():
        path=folder/"summary.json"
    summary=read_json(path) if path.is_file() else {}
    report=summary.get("coverage",{})
    points=[p for b in report.get("blocks",[]) for p in b.get("points",[])]
    model=report.get("writer") if summary.get("method")=="local-excerpts" else None
    r=dict(id=key, title=summary.get("title",key), writer=model,
           local=bool(model and report.get("verifier") and report.get("stats")),
           questions=len(summary.get("questions",[]))+sum(bool(p.get("question")) for p in points),
           manual=sum(s["manual"] for s in report.get("stats",{}).values()),
           stats=report.get("stats",{}))
    if summary.get("audio"):
        audio=folder/summary["audio"]
        if playable(audio,summary["duration"],decode=decode):
            r.update(summaryAudio=link(audio),summarySeconds=summary["duration"])
    if not (folder/"book.json").exists():
        folder=ROOT/key
    if (folder/"book.json").exists():
        book=read_json(folder/"book.json")
        audio=folder/book["audio"]
        if playable(audio,book["duration"],decode=decode):
            r.update(audio=link(audio), seconds=book["duration"], engine=book.get("engine"),voice=book.get("voice"))
        length=book["duration"]-sum(b-a for a,b in cuts_of(book))
        mp4=folder/f"{key}.mp4"
        if playable(mp4,length,video=True,decode=decode):
            r.update(video=link(mp4),videoSeconds=round(length,2))
    return r


def inventory(decode=False):
    library=read_json(REVISED/"library.json")
    ordered={}
    for name in ("papers.json","chapters.json"):
        for base in (REVISED,ROOT):
            if not (base/name).is_file():
                continue
            for item in read_json(base/name):
                key=item["id"]
                if key in library and key not in ordered:
                    ordered[key]="paper" if name=="papers.json" else "book"
    for key in library:
        ordered.setdefault(key,"paper" if key.startswith("p") else "book")
    return [dict(row(key,decode),kind=kind) for key,kind in ordered.items()]


REQUIRED=("local","questions","summaryAudio","audio","video")


def publish(decode=False):
    rows=inventory(decode)
    for item in rows:
        item["missing"]=[k for k in REQUIRED if not item.get(k)]
    write_json(REVISED/"media.json",rows,1)
    print(len(rows),{k:sum(bool(r.get(k)) for r in rows) for k in REQUIRED},flush=True)
    return rows


def render_ready(keys,wait=False):
    from fast_video import render
    pending=list(keys)
    while pending:
        ready=[]
        for key in pending:
            folder=REVISED/key
            if not (folder/"book.json").is_file():
                continue
            ready.append(key)
            if not row(key).get("video"):
                print(render(key,folder),flush=True)
                publish()
        pending=[k for k in pending if k not in ready]
        if pending and not wait:
            raise SystemExit("Ana kaydı bekleyenler · "+", ".join(pending))
        if pending:
            time.sleep(25)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify",action="store_true",help="also decode samples from the start, middle and end")
    ap.add_argument("--render",nargs="+",default=[])
    ap.add_argument("--wait",action="store_true")
    args=ap.parse_args()
    render_ready(args.render,args.wait)
    rows=publish(args.verify)
    if args.verify:
        from listen_checks import publish as checks
        checks(rows)
        for r in rows:
            if r["missing"]:
                print(r["id"],"·",", ".join(r["missing"]))
        if not rows or any(r["missing"] for r in rows):
            raise SystemExit(1)
