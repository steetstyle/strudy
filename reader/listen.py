"""Create a local listening edition with sentence boundaries, natural gaps and source context."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

import build
import deep
import flow
import media
import passages
import quality
import recall
import summarize
from common import CACHE, ENGINE_PYTHON, read_json, write_json
from local_summary import BI, CROSS, Ranker
from textprep import Chunk, align_tokens, spoken_form, tidy_punct

ROOT = media.REVISED
WORK = CACHE / "listening"
VOICE = "af_heart"
GAP = .45
BREAK = .90
VERSION = 1
SPEEDS = (1.0, .94, 1.04)
DEEP_SELECTOR = hashlib.sha256(Path(deep.__file__).read_bytes()).hexdigest()
FLOW_SELECTOR = hashlib.sha256(Path(flow.__file__).read_bytes()).hexdigest()
# The source and display are unchanged. Only expand unambiguous spoken forms.
READINGS = {
    "LLM": "L L M", "LLMs": "L L Ms", "LMs": "L Ms", "GPT": "G P T",
    "ChatGPT": "Chat G P T", "GPQA": "G P Q A", "MGSM": "M G S M",
    "MMLU": "M M L U", "GSM8K": "G S M, eight K", "BLEU": "blue", "PaLM": "palm",
    "questionanswering": "question answering", "chain-ofthought": "chain of thought",
    "wordin-context": "word in context", "nearrandom": "near random",
    "knowledgeintensive": "knowledge intensive", "sequencealigned": "sequence aligned",
    "knowthat": "know that", "selfcorrect":"self-correct", "SCIBENCH": "Sci Bench", "seq2seq":"sequence to sequence",
    "WMT": "W M T", "GPUs": "G P Us", "TPUs": "T P Us",
    "(i)": "first,", "(ii)": "second,", "(iii)": "third,",
}


def voice_word(word):
    bare=word.rstrip('.,;:!?')
    if bare in READINGS:
        return READINGS[bare]+word[len(bare):]
    def unit(m):
        n,suffix=m.groups()
        return spoken_form(n)+" "+{"B":"billion","ms":"milliseconds","GB":"gigabytes"}[suffix]
    word=re.sub(r"(?<![\w.])(\d+(?:\.\d+)?)(B|ms|GB)\b",unit,word)
    word=re.sub(r"\bGPT-(?=\d)", "G P T ", word)
    word=re.sub(r"(?<=[A-Za-z])[/—–](?=[A-Za-z])",lambda m:" slash " if m[0]=="/" else ", ",word)
    return spoken_form(word)


def make_chunk(item):
    if item.get("wording"):
        item={**item,"text":item["wording"]}
    words=item["text"].split()
    parts=[voice_word(t) for t in words]
    for i,word in enumerate(words):
        if item.get("expanded"):
            parts[i]=deep.pronunciation(word) or parts[i]
            if word=="al." and i and words[i-1]=="et" and i+1<len(words) and words[i+1].startswith("("):
                parts[i-1:i+1]=["and","colleagues,"]
            if i and words[i-1].lower() in {"decision","condition","group","step","experiment"}:
                numeral=re.fullmatch(r"(i|ii|iii|iv|v|vi)([,.:;]?)",word)
                if numeral:
                    parts[i]=("one","two","three","four","five","six")[
                        ("i","ii","iii","iv","v","vi").index(numeral[1])]+numeral[2]
            if (re.fullmatch("[A-D]",word) and words[i+1:i+3]==["in","decision"]
                    and i+3<len(words) and re.fullmatch(r"(?:i|ii|iii|iv|v|vi)[,.:;]?",words[i+3])):
                parts[i]="option "+word+","
        before=" ".join(words[max(0,i-2):i])
        after=words[i+1] if i+1<len(words) else ""
        # Expand a count as a quantity rather than a calendar year.
        count=re.fullmatch(r"(1[1-9]\d{2}|20\d{2})(-tokens?)?([.,;:]?)",word)
        if count and (count[2] or before.lower().endswith("context length") or
                      re.match(r"^(?:tokens|samples|examples|participants|questions)\b",after,re.I)):
            parts[i]=spoken_form(f"{int(count[1]):,}")+(" token" if count[2] else "")+count[3]
        if i and words[i-1] in ("January","February","March","April","May","June","July",
                                 "August","September","October","November","December"):
            day=re.fullmatch(r"([1-9]|[12]\d|3[01])([.,]?)",word)
            if day:
                n=int(day[1])
                suffix="th" if 11<=n<=13 else {1:"st",2:"nd",3:"rd"}.get(n%10,"th")
                parts[i]=spoken_form(str(n)+suffix)+day[2]
        if re.fullmatch(r"\$\d+",word) and re.match(r"^bill\b",after,re.I):
            parts[i]=parts[i].removesuffix("s")
    if item.get("flow"):
        parts=flow.speech(parts,words,item)
    if "reason" in item:
        from narration import normalize
        parts=normalize(parts,words,item.get("readingKind")=="comparison")
    if item.get("delivery"):
        from delivery import render
        parts=render(parts,words,item["delivery"])
    tokens=[(tok,i) for i,t in enumerate(parts) for tok in align_tokens(t)]
    chunk=Chunk(f'p{item["src"]}_{item["offset"]}',tidy_punct(" ".join(p for p in parts if p)),list(range(len(words))),tokens)
    if item.get("trPhones"):
        from pronunciation import marked
        chunk.synthesis=marked(chunk.text)
    if item.get("delivery",{}).get("style")=="articulated":
        from delivery import articulate
        chunk.synthesis=articulate(getattr(chunk,"synthesis",chunk.text))
    return chunk


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:20]


def sentences(plan):
    for g in plan["groups"]:
        yield from g["items"]


def link_previous(plan,previous):
    """Carry bookmarks and resume positions only across identical source spans."""
    if previous.get("id")!=plan["id"] or previous.get("fingerprint")==plan["fingerprint"]:
        return
    current=list(sentences(plan))
    items=[]
    for old in sentences(previous):
        idx=next((j for j,s in enumerate(current)
                  if old["src"]==s["src"] and s["offset"]<=old["offset"] and
                  s["text"].find(old["text"],old["offset"]-s["offset"])==old["offset"]-s["offset"]),None)
        items.append([old["s"],idx])
    if any(j is not None for _,j in items):
        plan["previous"]=dict(fingerprint=previous["fingerprint"],items=items)


def summary_path(row):
    if "notesPath" in row:
        return Path(row["notesPath"])
    return (media.ROOT/row["summaryAudio"]).with_suffix(".json")


def source(row):
    path=ROOT/row["id"]
    data=read_json(path/"extract.json")
    notes=read_json(summary_path(row))
    _,paras=summarize.document_text(data["title"],summarize.source_paragraphs(data))
    return data,notes,paras


def signature(row,extended=False):
    notes=read_json((media.ROOT/row["summaryAudio"]).with_suffix(".json"))
    base=digest([VERSION,BI,CROSS,VOICE,GAP,BREAK,SPEEDS,READINGS,FLOW_SELECTOR,DEEP_SELECTOR,
                   [(s["extract"],s["text"]) for sec in notes["sections"] for s in sec["sentences"]],
                   hashlib.sha256((ROOT/row["id"]/"extract.json").read_bytes()).hexdigest(),
                   notes["coverage"]["input"],
                   hashlib.sha256(Path(passages.__file__).read_bytes()).hexdigest()])
    if not extended:
        return base
    short=read_json(ROOT/row["id"]/"listen.json")
    return digest(["deep-v1",base,short["fingerprint"],DEEP_SELECTOR])


def plan_path(key,extended,fingerprint):
    return WORK/(key+(f".{fingerprint}.deep" if extended else "")+".json")


def plan_doc(row,model,extended=False):
    data,notes,paras=source(row)
    args=(row["title"],paras,notes["coverage"]["blocks"],row["kind"]=="paper",model)
    if extended:
        short=read_json(ROOT/row["id"]/"listen.json")
        groups=deep.extend(*args,short["groups"])
    else:
        groups=flow.compose(notes,paras,passages.passages(*args),row["kind"]=="paper")
        flow.readings(groups,paras)
    if not groups:
        raise ValueError(row["id"]+" · bağımsız pasaj bulunamadı")
    plan=dict(id=row["id"],title=row["title"],kind=row["kind"],fingerprint=signature(row,extended),
              groups=groups,models=[BI,CROSS],voice=VOICE,engine="kokoro",contexts={})
    if extended:
        plan.update(edition="deep",base=short["fingerprint"])
    for s in sentences(plan):
        i=s["src"]
        p=paras[i]
        parts=summarize.para_boxes(data,p["keys"])
        if not parts or parts!=notes["paras"][i]:
            raise ValueError(row["id"]+" · PDF konumu değişmiş")
        plan["contexts"][str(i)]=dict(text=p["text"],parts=parts)
    plan["summarySentences"]=flow.check(plan,notes)
    write_json(plan_path(row["id"],extended,plan["fingerprint"]),plan,1)
    return plan


def audio_path(chunk,attempt,speeds=SPEEDS):
    return WORK/"audio"/(digest(["kokoro",VOICE,speeds[attempt],getattr(chunk,"synthesis",chunk.text)])+".wav")


def synthesize(chunks,attempt,gpu=False,speeds=SPEEDS):
    jobs={str(path):getattr(c,"synthesis",c.text) for c in chunks if not (path:=audio_path(c,attempt,speeds)).is_file()}
    if not jobs:
        return
    spec=WORK/f"kokoro_{os.getpid()}.json"
    write_json(spec,dict(engine="kokoro",voice=VOICE,speed=speeds[attempt],seed=1234,
                         items=[dict(text=t,out=path) for path,t in jobs.items()]))
    print(f"Ses · {len(jobs)} cümle · {speeds[attempt]:.2f}×",flush=True)
    env=dict(os.environ,CUDA_VISIBLE_DEVICES="-1",STRUDY_CPU="1",HF_HUB_OFFLINE="1",PYTHONUTF8="1")
    if gpu:
        env.pop("CUDA_VISIBLE_DEVICES",None)
        env.pop("STRUDY_CPU",None)
    with subprocess.Popen([str(ENGINE_PYTHON["kokoro"]),str(Path(__file__).parent/"engines"/"worker.py"),str(spec)],
                          stdout=subprocess.PIPE,env=env) as proc:
        for n,line in enumerate(proc.stdout,1):
            if not n%25:
                print("Ses",n,"/",len(jobs),flush=True)
        if proc.wait():
            raise SystemExit("Kokoro çalıştırılamadı.")


def penalty(result):
    flags=set(result["flags"])
    return (bool(flags & {"unaligned","ending","repeat"}), "numbers" in flags,
            result["sequence_error"]>.12, "units" in flags, result["cer"])


def align(chunks,aligner,speeds=SPEEDS):
    best={}
    pending=list(chunks)
    for attempt in range(len(speeds)):
        if not pending:
            break
        synthesize(pending,attempt,gpu=aligner.device=="cuda",speeds=speeds)
        retry=[]
        for j,c in enumerate(pending):
            result=build.align_chunk(audio_path(c,attempt,speeds),c,aligner)
            result["flags"]=quality.review_flags(result["flags"]," ".join(t for t,_ in c.tokens),result["heard"])
            if c.text not in best or penalty(result)<penalty(best[c.text]):
                result["attempt"]=attempt
                best[c.text]=result
            if any(penalty(best[c.text])[:4]):
                retry.append(c)
            if (j+1)%25==0:
                print("Hizalama",j+1,"/",len(pending),flush=True)
        pending=retry
    return best


def publish_track(plan,results,*,save=True,by_id=False):
    parts=[]
    samples=0
    sr=build.OUT_SR
    for g in plan["groups"]:
        for j,s in enumerate(g["items"]):
            c=make_chunk(s)
            r=results[c.id if by_id else c.text]
            if "unaligned" in r["flags"] or not all(math.isfinite(x) for pair in r["spans"] for x in pair):
                raise ValueError(plan["id"]+" · zaman eşleşmesi başarısız")
            if samples:
                silence=round(sr*(GAP if j else BREAK))
                samples+=silence
                parts.append(np.zeros(silence,np.float32))
            wav,rate=sf.read(r["path"],dtype="float32")
            if rate!=sr or not len(wav):
                raise ValueError("Geçersiz ses parçası")
            parts.append(wav)
            s["s"]=round(samples/sr,3)
            samples+=len(wav)
            s["e"]=round(samples/sr,3)
            s["qc"]={k:r[k] for k in ("flags","cer","sequence_error","heard","edits","chars","attempt")}
            s["spoken"]=c.text
            first={}
            for (_,idx),(a,b) in zip(c.tokens,r["spans"]):
                first.setdefault(idx,round(s["s"]+a,3))
            s["times"]=[first.get(i) for i in c.words]
        g["s"],g["e"]=g["items"][0]["s"],g["items"][-1]["e"]
    plan["duration"]=round(samples/sr,3)
    folder=ROOT/plan["id"]
    stem=plan.get("edition","listen")
    plan["audio"]=stem+"."+digest([plan["fingerprint"],[(s["spoken"],s["qc"]["attempt"]) for s in sentences(plan)]])+".m4a"
    target=folder/plan["audio"]
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        wave=Path(temp)/"guide.wav"
        sf.write(wave,np.concatenate(parts),sr,subtype="PCM_16")
        plan["loudness"]=quality.encode(wave,target)
    verify(plan)
    if stem=="deep":
        deep.validate(plan,read_json(folder/"listen.json"))
    path=folder/(stem+".json")
    if path.exists():
        link_previous(plan,read_json(path))
    if save:
        write_json(path,plan,1)
    print(f'{plan["id"]} · {plan["duration"]:.0f} saniye',flush=True)


def verify(plan):
    if not media.playable(ROOT/plan["id"]/plan["audio"],plan["duration"],decode=True):
        raise ValueError(plan["id"]+" · ses doğrulanamadı")
    if plan["loudness"]["dBTP"]>quality.PEAK_DBTP:
        raise ValueError("Tepe düzeyi yüksek")
    end=0
    for g in plan["groups"]:
        if not g["items"] or g["s"]!=g["items"][0]["s"] or g["e"]!=g["items"][-1]["e"]:
            raise ValueError("Bölüm zamanları geçersiz")
        for j,s in enumerate(g["items"]):
            context=plan["contexts"][str(s["src"])]
            off=s["offset"]
            if not context["parts"] or off<0 or context["text"][off:off+len(s["text"])]!=s["text"]:
                raise ValueError("Kaynak eşleşmiyor")
            times=[t for t in s["times"] if t is not None]
            if (not times or len(s["times"])!=len(s.get("wording",s["text"]).split()) or times!=sorted(times)
                    or not s["s"]<=times[0]<=times[-1]<=s["e"] or s["s"]>=s["e"]
                    or abs(s["s"]-end-((GAP if j else BREAK) if end else 0))>.002):
                raise ValueError("Cümle zamanları geçersiz")
            end=s["e"]
    if end!=plan["duration"]:
        raise ValueError("Son cümle ile ses süresi uyuşmuyor")


def reuse_voice(path,plan):
    """Keep an existing audio file only if the words and every break are unchanged."""
    if not path.exists():
        return False
    old=read_json(path)
    original=old["fingerprint"]
    if (old.get("voice")!=VOICE or old.get("engine")!="kokoro" or
            [len(g["items"]) for g in old["groups"]]!=[len(g["items"]) for g in plan["groups"]]):
        return False
    try:
        verify(old)
    except ValueError:
        return False
    for a,b in zip(sentences(old),sentences(plan)):
        c=make_chunk(b)
        if a["text"]!=b["text"] or a["spoken"]!=c.text:
            return False
        a.update(b)
        qc=a["qc"]
        qc["flags"]=quality.review_flags(qc["flags"], " ".join(t for t,_ in c.tokens),qc["heard"])
    for a,b in zip(old["groups"],plan["groups"]):
        a.update(label=b["label"],role=b["role"],extra=b.get("extra",False))
    for key in ("title","contexts","fingerprint","models","base","edition","summarySentences"):
        if key not in plan:
            continue
        old[key]=plan[key]
    verify(old)
    if original!=old["fingerprint"]:
        old["previous"]=dict(fingerprint=original,items=[[s["s"],j] for j,s in enumerate(sentences(old))])
    write_json(path,old,1)
    return True


def index(rows,check=False,extended=False):
    listing={}
    for r in rows:
        path=ROOT/r["id"]/("deep.json" if extended else "listen.json")
        if not path.exists():
            continue
        plan=read_json(path)
        if check:
            verify(plan)
            if extended:
                deep.validate(plan,read_json(path.with_name("listen.json")))
            data,notes,paras=source(r)
            flow.check(plan,notes)
            for key,p in plan["contexts"].items():
                actual=paras[int(key)]
                if (p["text"]!=actual["text"] or p["parts"]!=summarize.para_boxes(data,actual["keys"])
                        or p["parts"]!=notes["paras"][int(key)]):
                    raise ValueError(path.parent.name+" · kaynak değişmiş")
            changed=False
            for s in sentences(plan):
                qc=s["qc"]
                original=qc.get("originalFlags",qc["flags"])
                flags=quality.review_flags(original," ".join(align_tokens(s["spoken"])),qc["heard"])
                if flags!=qc["flags"]:
                    qc.update(originalFlags=original,flags=flags)
                    changed=True
            if changed:
                write_json(path,plan,1)
        listing[r["id"]]=dict(duration=plan["duration"],groups=len(plan["groups"]),audio=plan["audio"],fingerprint=plan["fingerprint"],
            extra=sum(bool(g.get("extra")) for g in plan["groups"]),
            recall=recall.prompts(plan["groups"],plan["title"]))
    write_json(ROOT/("deep.json" if extended else "listening.json"),listing,1)
    return listing


def render_plans(plans,rows,gpu,extended=False):
    from align import Aligner
    aligner=None
    for i in range(0,len(plans),11):
        batch=plans[i:i+11]
        jobs=[make_chunk(s) for plan in batch for s in sentences(plan)]
        chunks=list({c.text:c for c in jobs}.values())
        synthesize(chunks,0,gpu=gpu)
        aligner=aligner or Aligner("cuda" if gpu else "cpu")
        aligner.share_cache=True
        results=align(chunks,aligner)
        for plan in batch:
            publish_track(plan,results)
        index(rows,extended=extended)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--only",nargs="+")
    ap.add_argument("--plan",action="store_true")
    ap.add_argument("--verify",action="store_true")
    ap.add_argument("--deep",action="store_true",help="Add longer, contiguous evidence passages to the short edition")
    ap.add_argument("--gpu",action="store_true",help="Queue Kokoro and alignment on the local GPU")
    args=ap.parse_args()
    rows=read_json(ROOT/"media.json")
    selected=[r for r in rows if not args.only or r["id"] in args.only]
    if not selected or (args.only and len(selected)!=len(set(args.only))):
        raise SystemExit("Kayıt bulunamadı")
    if not args.verify:
        WORK.mkdir(parents=True,exist_ok=True)
        plans=[]
        model=None
        for row in selected:
            path=ROOT/row["id"]/("deep.json" if args.deep else "listen.json")
            fingerprint=signature(row,args.deep)
            if path.is_file():
                current=read_json(path)
                if current["fingerprint"]==fingerprint and all(
                        s["spoken"]==make_chunk(s).text for s in sentences(current)):
                    try:
                        verify(current)
                        if args.deep:
                            deep.validate(current,read_json(path.with_name("listen.json")))
                        continue
                    except ValueError:
                        pass
            cache=plan_path(row["id"],args.deep,fingerprint)
            plan=read_json(cache) if cache.is_file() else {}
            if plan.get("fingerprint")!=fingerprint:
                model=model or Ranker()
                plan=plan_doc(row,model,args.deep)
            print(row["id"],len(plan["groups"]),"pasaj",flush=True)
            if not args.plan and not reuse_voice(path,plan):
                plans.append(plan)
        del model
        if args.plan:
            return
        if plans:
            from contextlib import nullcontext
            from engines.gpu_queue import gpu_slot
            with (gpu_slot() if args.gpu else nullcontext()):
                render_plans(plans,rows,args.gpu,args.deep)
    complete=index(rows,True,args.deep)
    if any(row["id"] not in complete for row in selected):
        raise SystemExit("Eksik dinleme kaydı")
    print(f"{len(complete)}/{len(rows)} dinleme kaydı doğrulandı.")


if __name__=="__main__":
    main()
