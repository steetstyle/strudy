"""Decode the exported AAC and perform a fresh local ASR pass without reference prompts."""
import argparse
import hashlib
from collections import Counter
from pathlib import Path
import subprocess
import sys
import numpy as np

READER=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(READER))
from common import ffmpeg,read_json,write_json,CACHE
from align import Aligner,SR,MODEL_ID
from quality import recognition
import listen
import topics
from engines.gpu_queue import gpu_slot
from contextlib import nullcontext


def pcm(path,start,duration):
    raw=subprocess.check_output([ffmpeg(),"-nostdin","-loglevel","error","-xerror","-ss",str(start),
        "-i",str(path),"-map","0:a","-t",str(duration),"-ac","1","-ar",str(SR),"-f","f32le","-"])
    if abs(len(raw)/4/SR-duration)>.1:
        raise ValueError("Ses uzunluğu dışa aktarımdan sonra değişti.")
    return np.frombuffer(raw,dtype="<f4")


def readback(aligner,clip,s):
    result=aligner.greedy(aligner.logprobs(clip))
    chunk=listen.make_chunk(s)
    if chunk.text!=s["spoken"]:
        raise ValueError("Seslendirme planı güncel değil.")
    expected=" ".join(t for t,_ in chunk.tokens)
    return dict(src=s["src"],s=s["s"],e=s["e"],expected=expected,**recognition(expected,result))


def review_key(sound,plan,offset,hashes):
    if sound not in hashes:
        with sound.open("rb") as stream:
            hashes[sound]=hashlib.file_digest(stream,"sha256").hexdigest()
    return listen.digest([1,MODEL_ID,hashes[sound],offset,plan["duration"],plan["fingerprint"],
                          [(s["s"],s["e"],s["spoken"]) for s in listen.sentences(plan)]])


def release(cpu=False,*,diagnose=False):
    """Automatic production check, independent of any hand-written question set."""
    root=topics.ROOT
    book=read_json(root/"whole.json") if (root/"whole.json").exists() else None
    return review(book,cpu=cpu,save=True,diagnose=diagnose)


def review(book,*,cpu=False,plans=None,model=None,save=False,diagnose=False):
    """Read the delivered bytes, also for unpublished candidates. Never prompt ASR."""
    root=topics.ROOT
    chapters={c["id"]:c for c in book["chapters"]} if book else {}
    hashes={}
    reports={}
    total=Counter()
    for row in read_json(root/"media.json"):
        key=row["id"]
        folder=root/key
        path=folder/"audio-review.json"
        p=plans[key] if plans is not None else read_json(folder/"topics.json")
        c=chapters.get(key)
        if c and c["fingerprint"]!=p["fingerprint"]:
            raise ValueError("Kitap özeti güncel değil.")
        offset=c["content"] if c else 0
        sound=root/book["audio"] if c else folder/p["audio"]
        stamp=review_key(sound,p,offset,hashes)
        report=read_json(path) if path.is_file() else {}
        if report.get("stamp")!=stamp:
            model=model or Aligner("cpu" if cpu else "cuda")
            wav=pcm(sound,offset,p["duration"])
            alerts=[]
            checked=[]
            count=Counter()
            for i,s in enumerate(listen.sentences(p)):
                clip=wav[round(s["s"]*SR):round(s["e"]*SR)]
                if not len(clip) or np.max(np.abs(clip))<.001:
                    raise ValueError(key+" · Dışa aktarılan ses boş.")
                q=readback(model,clip,s)
                count.update(clips=1,chars=q["chars"],edits=q["edits"])
                if s.get("delivery"):
                    checked.append(dict(q,index=i))
                if q["flags"] or q["sequence_error"]>.12:
                    alerts.append(dict(q,index=i))
            report=dict(stamp=stamp,model=MODEL_ID,fingerprint=p["fingerprint"],audio=sound.name,
                        offset=offset,counts=dict(count),alerts=alerts,checked=checked)
            if save:
                write_json(path,report,1)
            print(key,count["clips"],"parça yeniden dinlendi.",flush=True)
        if not diagnose:
            require_complete(key,report)
        reports[key]=report
        total.update(report["counts"])
        total.update(warnings=len(report["alerts"]))
    print("Son dosya denetimi",dict(total),flush=True)
    return reports


def require_complete(key,report):
    for q in report["alerts"]:
        if set(q["flags"]) & {"repeat","ending"}:
            raise ValueError(f"{key} · {q['index']+1}. cümlede tekrar veya eksik son bulundu.")


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--all",action="store_true",help="Include every sentence, including the final merged book audio")
    ap.add_argument("--cpu",action="store_true")
    ap.add_argument("--release",action="store_true",help="Check local releases without reading evaluation cases")
    args=ap.parse_args()
    if args.release:
        with (nullcontext() if args.cpu else gpu_slot()):
            release(args.cpu)
        return
    tests=read_json(READER/"tests"/"coverage_reference.json")
    root=topics.ROOT
    model=Aligner("cpu" if args.cpu else "cuda")
    totals=Counter()
    results={}
    chapters={}
    book=None
    if args.all and (root/"whole.json").exists():
        book=read_json(root/"whole.json")
        chapters={c["id"]:c for c in book["chapters"]}
    for row in read_json(root/"media.json"):
        k=row["id"]
        if not args.all and k not in tests:
            continue
        plan=read_json(root/k/"topics.json")
        c=chapters.get(k)
        if c and c["fingerprint"]!=plan["fingerprint"]:
            raise ValueError("Kitabın bölüm kaydı değişti.")
        selected={n-1 for n,*_ in tests.get(k,[])}
        sound=root/book["audio"] if c else root/k/plan["audio"]
        wav=pcm(sound,c["content"] if c else 0,plan["duration"])
        output=[]
        items=list(listen.sentences(plan))
        for s in items:
            if not args.all and s["src"] not in selected:
                continue
            clip=wav[round(s["s"]*SR):round(s["e"]*SR)]
            if not len(clip) or np.max(np.abs(clip))<.001:
                raise ValueError("Boş ses aralığı · "+k)
            q=readback(model,clip,s)
            output.append(q)
            totals.update(clips=1,chars=q["chars"],edits=q["edits"],
                          warnings=int(bool(q["flags"]) or q["sequence_error"]>.12))
            totals.update(q["flags"])
        for n,anchor,question,_,terms,*_ in tests.get(k,[]):
            def relevant(s):
                return s["src"]==n-1 and any(t in s.get("wording",s["text"]).lower() for t in terms.split("|"))
            script=" ".join(s.get("wording",s["text"]) for s in items if relevant(s)).lower()
            if not all(t in script for t in terms.split("|")):
                print(k,n,"metin eksik",flush=True)
                continue
            times={s["s"] for s in items if relevant(s)}
            clips=[q for q in output if q["s"] in times]
            ok=bool(clips) and all(not q["flags"] and q["sequence_error"]<=.12 for q in clips)
            totals.update(script=1,clean=int(ok))
            if not ok:
                print(k,n,"kontrol",[(round(q["s"],1),q["flags"],q["sequence_error"]) for q in clips],flush=True)
        results[k]=dict(audio=sound.name,offset=c["content"] if c else 0,checks=output)
        print(k,len(output),"parça",flush=True)
    if not totals["chars"]:
        raise ValueError("Denetlenecek ses bulunamadı.")
    totals["cer"]=round(totals["edits"]/totals["chars"],6)
    path=CACHE/"jobs"/("readback-all.json" if args.all else "readback.json")
    write_json(path,dict(totals=dict(totals),results=results),1)
    print(dict(totals),flush=True)
    if totals["ending"] or totals["repeat"]:
        raise SystemExit("Dışa aktarılan seste olası atlama veya tekrar var.")


if __name__=="__main__":
    main()
