"""Automatic acceptance checks for locally produced papers. No reference answers required."""
from collections import Counter
import math
from common import read_json,write_json
import listen
import media
import deep
import flow
import refine
import topics
from inceleme.akicilik import quiet_track, gap_ms


def measure_track(folder,stem,paras,notes):
    plan=read_json(folder/(stem+".json"))
    listen.verify(plan)
    covered=flow.check(plan,notes) if stem!="topics" else None
    if stem=="deep":
        deep.validate(plan,read_json(folder/"listen.json"))
    quiet=quiet_track(folder/plan["audio"])
    counts=Counter()
    end=None
    gaps=[]
    for group in plan["groups"]:
        for item in group["items"]:
            i=item["src"]
            loc=item["offset"]
            text=item["text"]
            if (not 0<=i<len(paras) or paras[i]["text"][loc:loc+len(text)]!=text
                    or plan["contexts"][str(i)]["parts"]!=notes["paras"][i]
                    or listen.make_chunk(item).text!=item["spoken"]):
                raise ValueError("Ses, kaynak metin ve sayfa konumu eşleşmiyor.")
            qc=item["qc"]
            if set(qc["flags"]) & {"unaligned","repeat","ending"}:
                raise ValueError("Tekrar veya eksik ses bulundu.")
            counts["warnings"]+=int(bool(qc["flags"]) or qc["sequence_error"]>.12)
            counts.update(sentences=1,edits=qc["edits"],chars=qc["chars"])
            if end is not None:
                gaps.append(gap_ms(quiet,end,item["s"]))
            end=item["e"]
    if not counts["sentences"] or min(gaps,default=300)<300:
        raise ValueError("Boş kayıt veya 300 ms altında bir geçiş bulundu.")
    report=dict(short_summary_sentences=covered) if covered is not None else dict(
        goals=len(plan["audit"]["goals"]),missing=plan["audit"]["uncovered"][-1],words=plan["audit"]["words"],
        sections=plan["audit"]["sections"],review=plan["audit"]["review"],
        added=plan["audit"]["rescan"]["added"],unresolved=plan["audit"]["rescan"]["unresolved"])
    return dict(counts,**report,cer=round(counts["edits"]/max(1,counts["chars"]),5),
                duration=plan["duration"],shortest_gap_ms=min(gaps,default=None),
                extra=sum(bool(g.get("extra")) for g in plan["groups"]))


def inspect(row):
    key=row["id"]
    folder=media.REVISED/key
    if row.get("missing") or any(not row.get(k) for k in media.REQUIRED):
        raise ValueError("Eksik yerel üretim aşaması.")
    data,notes,paras=listen.source(row)
    if not data["pages"] or not all((folder/page["image"]).is_file() for page in data["pages"]):
        raise ValueError("Kaynak sayfa görseli eksik.")
    report=notes["coverage"]
    refine.verify(report,paras)
    if not report.get("writer_id") or not report.get("verifier"):
        raise ValueError("Yerel dil modeli veya doğrulayıcı çalışmadı.")
    for sec in notes["sections"]:
        for s in sec["sentences"]:
            i=s["extract"]
            if not 0<=i<len(paras) or s["text"] not in paras[i]["text"] or not notes["paras"][i]:
                raise ValueError("Kısa özet alıntısı doğrulanamadı.")
    counts=Counter()
    for block in report["blocks"]:
        if block["kind"]!="body":
            continue
        for p in block.get("points",[]):
            if p.get("comparison"):
                if not all(notes["paras"][i] for i in p["src"]):
                    raise ValueError("Karşılaştırmanın sayfa bağlantısı eksik.")
                counts["conflicts"]+=1
                continue
            i=p["extract"]
            if not 0<=i<len(paras):
                raise ValueError("Paragraf numarası geçersiz.")
            text=paras[i]["text"]
            off=p.get("offset",text.find(p["text"]))
            end=off+len(p["text"])
            around=p.get("around",{})
            if (not notes["paras"][i] or off<0 or text[off:end]!=p["text"]
                    or not text[:off].rstrip().endswith(around.get("before",""))
                    or not text[end:].lstrip().startswith(around.get("after",""))):
                raise ValueError("Geniş özet bağlamı doğrulanamadı.")
            if p.get("brief") and (not math.isfinite(p.get("nli",0)) or p.get("nli",0)<.90):
                raise ValueError("Destek puanı yetersiz.")
            counts["quotes"]+=1
            counts["conflicts"]+=int(p["status"]=="conflict")
    topics.verify(row)
    tracks={name:measure_track(folder,name,paras,notes) for name in ("listen","deep","topics")}
    return dict(id=key,passed=True,writer=report["writer"],verifier=report["verifier"],
                manual=row["manual"],coverage=report["stats"],refinement=report["refinement"],tracks=tracks,
                sentences=tracks["deep"]["sentences"],**counts)


if __name__=="__main__":
    for item in media.inventory(decode=True):
        result=inspect(item)
        write_json(media.REVISED/item["id"]/"checks.json",result,1)
        print(item["id"],result["sentences"],"cümle doğrulandı.",flush=True)
