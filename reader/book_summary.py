"""Assemble an ordered, seekable, chaptered book summary with local narration."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

import av
import numpy as np
import soundfile as sf

from common import CACHE,read_json,write_json,ffmpeg
import listen
import media
import topics

ROOT=media.REVISED
SR=24000
PAUSE=1.6
INTRO_GAP=.8
VERSION=1
MANIFEST=ROOT/"whole.json"


def outline():
    path=ROOT/"chapters.json"
    if not path.exists():
        return None
    entries=read_json(path)
    if not entries:
        return None
    title=""
    for base in (media.ROOT,ROOT):
        if not (base/"index.json").is_file():
            continue
        title=next((x.get("group") for x in read_json(base/"index.json")["chapters"]
                    if x["id"]==entries[0]["id"] and x.get("group")),"")
        if title:
            break
    main=[c for c in entries if not re.match(r"^(?:appendix|appendices)\b",c["label"],re.I)]
    if not main or len({c["id"] for c in entries})!=len(entries):
        raise ValueError("Kitap bölüm dizini eksik veya yinelenmiş.")
    return dict(title=title or "Kitap",chapters=main,extras=[c for c in entries if c not in main])


def heading(c):
    text=re.sub(r"^(\d+)\.\s+",lambda m:"Chapter "+listen.spoken_form(m[1])+". ",c["label"])
    text=text.replace(" Vs. "," versus ")
    if not text.endswith(("?","!",".")):
        text+="."
    return listen.make_chunk(dict(text=text,src=0,offset=0))


def headings(book):
    jobs=[heading(c) for c in book["chapters"]]
    listen.synthesize(jobs,0,gpu=False)
    return [listen.audio_path(j,0) for j in jobs]


def length(wav):
    info=sf.info(wav)
    seconds=info.frames/info.samplerate
    if not 0<seconds<90:
        raise ValueError("Bölüm başlığı okunamadı.")
    return round(seconds*SR)


def timeline(book,plans,headers):
    if not (len(plans)==len(headers)==len(book["chapters"])):
        raise ValueError("Başlık ve bölüm sayısı uyuşmuyor.")
    rows=[]
    samples=0
    for c,p,size in zip(book["chapters"],plans,headers):
        if c["id"]!=p["id"] or p.get("edition")!="topics" or size<=0 or p["duration"]<=0:
            raise ValueError("Kitap sırası değişti.")
        if rows:
            samples+=round(PAUSE*SR)
        start=samples
        samples+=size+round(INTRO_GAP*SR)
        content=samples
        samples+=round(p["duration"]*SR)
        rows.append(dict(id=c["id"],label=c["label"],fingerprint=p["fingerprint"],audio=p["audio"],
                         words=p["audit"]["words"],sections=p["audit"]["sections"],
                         start=start/SR,content=content/SR,end=samples/SR))
    sig=listen.digest([VERSION,SR,book,rows])
    return dict(title=book["title"],id="whole",edition="whole",kind="collection",
                chapters=rows,extras=book["extras"],duration=samples/SR,words=sum(c["words"] for c in rows),
                fingerprint=sig,audio="whole."+sig+".m4a")


def escape(label):
    return re.sub(r"([\\=#;])",r"\\\1",label.replace("\n"," "))


def pcm(path,size,normalize=False):
    data=subprocess.check_output([ffmpeg(),"-v","error","-xerror","-nostdin","-i",str(path),"-ac","1",
                                   "-ar",str(SR),"-f","s16le","-"])
    if abs(len(data)//2-size)>.12*SR:
        raise ValueError(f"Ses uzunluğu zaman çizelgesine uymuyor · {path.name}")
    if normalize:
        x=np.frombuffer(data,dtype="<i2").astype(np.float32)
        peak=np.max(np.abs(x))
        if peak<150:
            raise ValueError("Başlıkta konuşma bulunamadı.")
        data=(x*min(1.4,19000/peak)).astype("<i2").tobytes()
    return data[:2*size].ljust(2*size,b"\0")


def encode(record,wavs):
    """Stream one chapter at a time, cropping AAC padding before computing the next boundary."""
    file=ROOT/record["audio"]
    with tempfile.TemporaryDirectory(dir=ROOT,prefix=".whole-") as tmp:
        target=Path(tmp)/"book.m4a"
        meta=Path(tmp)/"book.ffmeta"
        lines=[";FFMETADATA1","title="+escape(record["title"])]
        for c in record["chapters"]:
            lines.extend(["[CHAPTER]",f"TIMEBASE=1/{SR}",f'START={round(c["start"]*SR)}',
                          f'END={round(c["end"]*SR)}',"title="+escape(c["label"])])
        meta.write_text("\n".join(lines)+"\n",encoding="utf-8")
        cmd=[ffmpeg(),"-v","error","-y","-f","s16le","-ac","1","-ar",str(SR),"-i","pipe:0",
             "-f","ffmetadata","-i",str(meta),"-map","0:a","-map_metadata","1","-map_chapters","1",
             "-af","volume=-1dB","-c:a","aac","-b:a","96k","-movflags","+faststart",str(target)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as sink:
            for c,wav in zip(record["chapters"],wavs):
                if c["start"]:
                    sink.stdin.write(bytes(2*round(PAUSE*SR)))
                size=round((c["content"]-c["start"]-INTRO_GAP)*SR)
                sink.stdin.write(pcm(wav,size,True))
                sink.stdin.write(bytes(2*round(INTRO_GAP*SR)))
                size=round((c["end"]-c["content"])*SR)
                sink.stdin.write(pcm(ROOT/c["id"]/c["audio"],size))
                print(c["id"],"·",round(c["end"]),"saniye",flush=True)
            sink.stdin.close()
            if sink.wait()!=0:
                raise ValueError("Kitap ses dosyası tamamlanamadı.")
        check(record,target)
        os.replace(target,file)


def check(record,file=None):
    file=file or ROOT/record["audio"]
    if not media.playable(file,record["duration"],decode=True):
        raise ValueError("Kitap sesi okunamıyor veya süresi hatalı.")
    with av.open(str(file)) as container:
        audio=container.streams.audio[0]
        if not record["chapters"] or record["duration"]!=record["chapters"][-1]["end"]:
            raise ValueError("Kitabın kapanışı eksik.")
        marks=container.chapters()
        if len(marks)!=len(record["chapters"]):
            raise ValueError("Ses dosyasındaki bölüm sayısı hatalı.")
        for c,mark in zip(record["chapters"],marks):
            if (mark["metadata"].get("title")!=c["label"] or
                    abs(mark["start"]*float(mark["time_base"])-c["start"])>.01):
                raise ValueError("Ses dosyasındaki bölüm başlığı veya konumu değişmiş.")
            target=c["content"]+.2
            container.seek(int(target/audio.time_base),stream=audio)
            frames=container.decode(audio)
            samples=[]
            for frame in frames:
                if frame.time is not None and frame.time>target+1.6:
                    break
                samples.append(frame.to_ndarray())
            if not samples or max(np.max(np.abs(a)) for a in samples)<.001:
                raise ValueError("Ses geçişi okunamadı · "+c["label"])


def carry_over(record,plans,old):
    """Map a saved time or bookmark by PDF span, never by the previous word count."""
    if old["fingerprint"]==record["fingerprint"]:
        if "previous" in old:
            record["previous"]=old["previous"]
        return
    if [c["id"] for c in old["chapters"]]!=[p["id"] for p in plans]:
        return
    rows=[]
    cursor=0
    for chapter,p in zip(old["chapters"],plans):
        spoken=list(listen.sentences(p))
        if chapter["fingerprint"]==p["fingerprint"]:
            linked=[(s["s"],i) for i,s in enumerate(spoken)]
        elif p.get("previous",{}).get("fingerprint")==chapter["fingerprint"]:
            linked=p["previous"]["items"]
        else:
            return
        rows.extend([chapter["content"]+t,cursor+i if i is not None else None] for t,i in linked)
        cursor+=len(spoken)
    record["previous"]=dict(fingerprint=old["fingerprint"],items=rows)


def build(verify=False):
    book=outline()
    if not book:
        return
    plans=[read_json(ROOT/c["id"]/"topics.json") for c in book["chapters"]]
    for p in plans:
        topics.check_audio(p)
    if verify:
        record=read_json(MANIFEST)
        record.pop("previous",None)
        sizes=[round((c["content"]-c["start"]-INTRO_GAP)*SR) for c in record["chapters"]]
        if record!=timeline(book,plans,sizes):
            raise ValueError("Kitap özeti veya bölüm sırası güncel değil.")
        check(record)
        return
    record=assemble(book,plans)
    write_json(MANIFEST,record,1)


def assemble(book,plans):
    """Build a candidate without moving the player's manifest until review succeeds."""
    wavs=headings(book)
    record=timeline(book,plans,[length(w) for w in wavs])
    if MANIFEST.exists():
        carry_over(record,plans,read_json(MANIFEST))
    if (ROOT/record["audio"]).exists():
        check(record)
    else:
        encode(record,wavs)
    return record


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--headings",action="store_true")
    args=parser.parse_args()
    if args.headings:
        headings(outline())
    else:
        build(args.verify)
