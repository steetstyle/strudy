"""Measure source continuity, decoded pauses, and ASR differences for the local editions."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import subprocess
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from common import ffmpeg,read_json,write_json
import listen
import deep
import media
from passages import DEPENDENT, BROKEN

SR=16000


def quiet_track(filename):
    raw=subprocess.run([ffmpeg(),"-nostdin","-v","error","-xerror","-threads","1","-i",str(filename),
                        "-ac","1","-ar",str(SR),"-f","f32le","-"],capture_output=True,check=True).stdout
    pcm=np.frombuffer(raw,dtype="<f4")
    step=SR//100
    level=np.mean(np.square(pcm[:len(pcm)//step*step].reshape(-1,step)),axis=1)
    return level<10**(-55/10)


def gap_ms(quiet,end,start):
    # Search only in the interval bounded by the sentence timings. Ignore isolated quiet frames.
    if start<=end:
        return 0
    frames=quiet[round(end*100):round(start*100)]
    best=run=0
    for silent in frames:
        run=run+1 if silent else 0
        best=max(best,run)
    return int(best*10)


def contiguous(a,b,paras):
    if a is None or a["src"]!=b["src"] or a["src"] is None:
        return False
    return (a["text"]+" "+b["text"]) in paras[a["src"]]["text"]


def measure(rows,guide):
    counts=Counter()
    gaps=[]
    breaks=[]
    times=[]
    for row in rows:
        key=row["id"]
        data,notes,paras=listen.source(row)
        if guide:
            plan=read_json(media.REVISED/key/("deep.json" if guide=="deep" else "listen.json"))
            listen.verify(plan)
            if guide=="deep":
                deep.validate(plan,read_json(media.REVISED/key/"listen.json"))
                counts["additional_passages"]+=sum(bool(g.get("extra")) for g in plan["groups"])
            groups=[g["items"] for g in plan["groups"]]
            qc=[s["qc"] for s in listen.sentences(plan)]
            sound=media.REVISED/key/plan["audio"]
            times.append(plan["duration"])
        else:
            groups=[[dict(text=s["text"],src=s.get("extract",(s.get("src") or [None])[0]),s=s["s"],e=s["e"])
                     for s in sec["sentences"]] for sec in notes["sections"]]
            sound=media.ROOT/row["summaryAudio"]
            qc=notes["qc"]
            times.append(notes["duration"])
        quiet=quiet_track(sound)
        prev=None
        counts["groups"]+=len(groups)
        counts["edits"]+=sum(q["edits"] for q in qc)
        counts["chars"]+=sum(q["chars"] for q in qc)
        counts["checks"]+=len(qc)
        counts["flagged"]+=sum(bool(q["flags"]) or q["sequence_error"]>.12 for q in qc)
        for group in groups:
            for i,s in enumerate(group):
                counts["sentences"]+=1
                counts["words"]+=len(s["text"].split())
                linked=s["src"] is not None and s["text"] in paras[s["src"]]["text"]
                counts["exact"]+=int(linked)
                counts["format_filter"]+=int(bool(BROKEN.search(s["text"])))
                counts["complete_citations"]+=int(bool(deep.CITATION.search(s["text"])))
                together=contiguous(prev,s,paras)
                counts["consecutive"]+=int(together)
                counts["dependent"]+=int(bool(DEPENDENT.search(s["text"])) and not together)
                if prev and (guide or i):
                    (gaps if i else breaks).append(gap_ms(quiet,prev["e"],s["s"]))
                prev=s
    def describe(values):
        if not values:
            return {}
        return dict(n=len(values),median=float(np.median(values)),minimum=min(values),
                    under300=sum(n<300 for n in values))
    return dict(counts,seconds=round(sum(times),2),median_seconds=round(float(np.median(times)),2),
                cer=round(counts["edits"]/max(counts["chars"],1),5),
                sentence_gap_ms=describe(gaps),passage_gap_ms=describe(breaks))


def main():
    rows=read_json(media.REVISED/"media.json")
    if not rows:
        raise SystemExit("Kütüphane boş")
    output={}
    for key,subset in (("papers",[r for r in rows if r["kind"]=="paper"]),("all",rows)):
        if not subset:
            continue
        output[key]={}
        for guide,name in ((False,"short"),(True,"passages"),("deep","deep")):
            if guide=="deep" and not (media.REVISED/"deep.json").exists():
                continue
            results=measure(subset,guide)
            print(key,name,results,flush=True)
            output[key][name]=results
            if guide and (results["exact"]!=results["sentences"] or results["sentence_gap_ms"].get("under300",0)
                          or results["passage_gap_ms"].get("under300",0)):
                raise SystemExit("Kaynak veya sessizlik kontrolü başarısız")
    write_json(media.REVISED/"listening_review.json",output,2)


if __name__=="__main__":
    main()
