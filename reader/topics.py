"""Build and verify the topic-based reading and listening edition on this machine."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path

from common import read_json,write_json,CACHE
from engines.gpu_queue import gpu_slot
import listen
import local_summary as ls
import media
import topic_summary
import second_pass
import narration
import source_repair
import pronunciation

ROOT=media.REVISED
WORK=CACHE/"topics"
VERSION=sha256(b"".join(Path(m.__file__).read_bytes() for m in (topic_summary,second_pass,narration))).hexdigest()[:20]


def signature(row):
    notes=read_json(listen.summary_path(row))
    repairs=source_repair.for_book(ROOT,row["id"]) if row["kind"]=="book" else {}
    if turkish_examples(row):
        repairs["phonemes"]=sha256(Path(pronunciation.__file__).read_bytes()).hexdigest()
    return listen.digest(([repairs] if repairs else [])+[VERSION,listen.FLOW_SELECTOR,listen.VOICE,listen.SPEEDS,listen.GAP,listen.BREAK,
                          row["title"],row["kind"],notes["coverage"],sha256((ROOT/row["id"]/"extract.json").read_bytes()).hexdigest()])


def turkish_examples(row):
    return "turkish" in row.get("title","").lower() or "türkçe" in row.get("title","").lower()


def audio_signature(plan,base):
    changes=[]
    for i,s in enumerate(listen.sentences(plan)):
        if s.get("delivery"):
            c=listen.make_chunk(s)
            changes.append((i,s["delivery"],getattr(c,"synthesis",c.text),s["qc"]["attempt"]))
    return listen.digest([base,changes]) if changes else base


def current(plan,base):
    return plan.get("fingerprint")==audio_signature(plan,base)


def create(row,model):
    data,notes,paras=listen.source(row)
    groups,audit=topic_summary.summarize(row["title"],notes["coverage"]["blocks"],paras,row["kind"]=="paper",model)
    plan=dict(id=row["id"],title=row["title"],kind=row["kind"],edition="topics",fingerprint=signature(row),
              groups=groups,audit=audit,models=[ls.BI,ls.CROSS,ls.NLI],voice=listen.VOICE,engine="kokoro",contexts={})
    repairs=source_repair.for_book(ROOT,row["id"]) if row["kind"]=="book" else {}
    for s in listen.sentences(plan):
        i=s["src"]
        if turkish_examples(row) and pronunciation.DISTINCT.search(s.get("wording",s["text"])):
            s["trPhones"]=True
        if repairs and not s.get("wording"):
            corrected=source_repair.corrected(s["text"],repairs)
            if corrected!=s["text"]:
                s.update(wording=corrected,readingKind="restored",refs=[i])
                audit["words"]+=len(corrected.split())-len(s["text"].split())
        plan["contexts"][str(i)]=dict(text=paras[i]["text"],parts=notes["paras"][i])
    verify_text(plan,paras,notes)
    return plan


def verify_text(plan,paras,notes):
    """Revisit each obligation, qualification and the last source paragraph before publication."""
    items=list(listen.sentences(plan))
    audit=plan["audit"]
    keys=set()
    blocks=notes["coverage"]["blocks"]
    paper=plan["kind"]=="paper"
    repairs=source_repair.for_book(ROOT,plan["id"]) if not paper and plan.get("id") else {}
    pool,limit=topic_summary.inventory(blocks,paras,paper)
    if not pool:
        raise ValueError("Doğrulanabilir kaynak cümlesi bulunamadı.")
    last=pool[topic_summary.ending(pool,blocks,paper)]
    inventory={(s.src,s.offset,len(s.text)):s.block for s in pool}
    extra=second_pass.evidence_map(blocks,paras,paper,last,topic_summary.lines,topic_summary.DIALOGUE)
    for k,v in extra.items():
        inventory.setdefault(k,v.block)
    checked={s["block"] for s in items}
    review=[b["title"] for n,b in enumerate(blocks) if n not in checked and b["kind"]=="body"
            and not topic_summary.DIALOGUE.match(b["title"]) and any(i<limit for i in b["ids"])]
    if (audit["closing"]!=[last.src,last.offset,len(last.text)] or audit["eligible"]!=len(pool)
            or audit["words"]!=sum(len(s.get("wording",s["text"]).split()) for s in items)
            or audit["sections"]!=len(checked) or audit["review"]!=review):
        raise ValueError("Kapanış veya kapsam bilgisi kaynaktan doğrulanamadı.")
    def key(s):
        return (s["src"],s["offset"],len(s["text"]))
    for s in items:
        i,off,n=key(s)
        if s.get("delivery"):
            from delivery import supported
            if s["delivery"].get("support")!=supported(s,paras):
                raise ValueError("Okunuşun ek kaynağı doğrulanamadı.")
        if bool(s.get("trPhones"))!=bool(turkish_examples(plan) and pronunciation.DISTINCT.search(s.get("wording",s["text"]))):
            raise ValueError("Türkçe telaffuz bilgisi doğrulanamadı.")
        alt=extra.get(key(s))
        corrected=source_repair.corrected(s["text"],repairs)
        if corrected!=s["text"] and (not alt or alt.wording==alt.text):
            if s.get("wording")!=corrected or s.get("readingKind")!="restored" or s.get("refs")!=[i]:
                raise ValueError("PDF sözcüğü kitapta doğrulanamadı.")
        elif s.get("wording") or (alt and alt.wording!=alt.text):
            if (not alt or alt.wording!=s.get("wording") or list(alt.refs)!=s.get("refs")
                    or alt.kind!=s.get("readingKind") or not all(notes["paras"][j] for j in alt.refs)):
                raise ValueError("Seslendirilen açıklama kaynağıyla uyuşmuyor.")
        if (not 0<=i<len(paras) or not notes["paras"][i] or off<0 or n<1 or
                paras[i]["text"][off:off+n]!=s["text"] or
                plan["contexts"].get(str(i))!=dict(text=paras[i]["text"],parts=notes["paras"][i])
                or inventory.get(key(s))!=s["block"] or key(s) in keys):
            raise ValueError("Konunun sayfa ve alıntı bağlantısı geçersiz.")
        keys.add(key(s))
    if not items or key(items[-1])!=tuple(audit["closing"]):
        raise ValueError("Kapanış cümlesi eksik.")
    trace=audit["uncovered"]
    targets={tuple(x["span"]) for x in audit["goals"]}
    scan=audit["rescan"]
    required={second_pass.span(pool[j]) for j,_ in second_pass.probes(pool,topic_summary.ending(pool,blocks,paper),paper)}
    rescanned={tuple(t["span"]) for t in scan["probes"]}
    unresolved={tuple(k) for k in scan["unresolved"]}
    if (not required<=rescanned or not rescanned<=keys or scan["checked"]!=len(rescanned|set(extra))
            or unresolved!={k for k in set(extra)-keys if not second_pass.contains(k,keys)}
            or any(not second_pass.overlaps(k,keys) and extra[k].block in checked for k in unresolved)):
        raise ValueError("Bağımsız taramada eksik kanıt var.")
    if (not trace or trace[-1]!=0 or any(a<=b for a,b in zip(trace,trace[1:]))
            or len(targets)!=len(audit["goals"]) or trace[0]>len(targets)
            or not targets.issubset(inventory) or tuple(audit["closing"]) not in targets
            or any(key(s) not in targets for s in items if s["reason"]!="context")):
        raise ValueError("Denetim tamamlanmadı.")
    for target in audit["goals"]:
        i,off,size=target["span"]
        if not 0<=i<len(paras) or off<0 or size<1 or off+size>len(paras[i]["text"]):
            raise ValueError("Denetlenen kaynak aralığı geçersiz.")
        if (i,off,size) in keys:
            continue
        via=tuple(target.get("by",[]))
        if (via not in keys or inventory[via]!=inventory[(i,off,size)]
                or not .93<=target.get("support",0)<=1):
            raise ValueError("Karşılanmayan konu tespit edildi.")
    return len(items)


def reading_notes(plan,notes,paras):
    """Retain verified written evidence, including tables that cannot be read as continuous speech."""
    spoken={}
    group_for={}
    for n,g in enumerate(plan["groups"]):
        for s in g["items"]:
            group_for[s["block"]]=n
            spoken.setdefault(s["src"],[]).append(s["text"] if s.get("readingKind")=="restored" else s.get("wording",s["text"]))
    lines={k:" ".join(values) for k,values in spoken.items()}
    added=[]
    for idx,block in enumerate(notes["coverage"]["blocks"]):
        if block["kind"]!="body" or topic_summary.DIALOGUE.match(block["title"]):
            continue
        for p in block.get("points",[]):
            if p["status"] not in ("excerpt","conflict"):
                continue
            src=p["extract"]
            if plan["kind"]=="book" and src>plan["audit"]["closing"][0]:
                continue
            brief=p.get("brief") if p["status"]=="excerpt" and .90<=p.get("nli",0)<=1 else None
            text=brief or p["text"]
            if text in lines.get(src,""):
                continue
            if not all(0<=i<len(paras) and notes["paras"][i] for i in p["src"]):
                raise ValueError("Okuma notunun kaynağı eksik.")
            if not p.get("comparison") and p["text"] not in paras[src]["text"]:
                raise ValueError("Okuma notunun alıntısı değişmiş.")
            nearest=idx if idx in group_for else min(group_for,key=lambda b:abs(b-idx))
            added.append(dict(group=group_for[nearest],text=text,src=p["src"],
                              pages=[notes["paras"][i][0]["page"]+1 for i in p["src"]],
                              kind="brief" if brief else p["status"]))
    return added


def text_view(plan,notes,added):
    groups=[dict(label=g["label"],items=[dict(text=s.get("wording",s["text"]),src=s.get("refs",[s["src"]]),
                                         status=s.get("readingKind","excerpt"),evidence=[dict(src=s["src"],quote=s["text"])])
                                         for s in g["items"]]) for g in plan["groups"]]
    a=plan["audit"]
    return dict(id=plan["id"],fingerprint=plan["fingerprint"],source=notes["coverage"].get("input"),
                groups=groups,reading=added,words=a["words"],review=a["review"],goals=len(a["goals"]))


def publish_text(plan,notes,added):
    path=ROOT/plan["id"]/"topic-text.json"
    edition=text_view(plan,notes,added)
    if not path.is_file() or read_json(path)!=edition:
        write_json(path,edition,1)


def text_edition(key,ranker):
    """Also build the reading view when no voice, media catalogue or video exists yet."""
    folder=ROOT/key
    path=folder/"summary.local.json"
    if not path.is_file():
        path=folder/"summary.json"
    notes=read_json(path)
    book=ROOT/"chapters.json"
    chapter=book.is_file() and any(c["id"]==key for c in read_json(book))
    row=dict(id=key,title=notes["title"],kind="book" if chapter else "paper",notesPath=path)
    sig=signature(row)
    cache=WORK/(key+"."+sig+".json")
    _,notes,paras=listen.source(row)
    # A listening repair changes playback timing and its edition identifier.
    # Keep the matching identifier when refreshing only the reading view.
    published=folder/"topics.json"
    if published.is_file() and current(existing:=read_json(published),sig):
        plan=existing
        verify_text(plan,paras,notes)
    elif cache.is_file():
        plan=read_json(cache)
        verify_text(plan,paras,notes)
    else:
        plan=create(row,ranker)
        write_json(cache,plan,1)
    publish_text(plan,notes,reading_notes(plan,notes,paras))


def add_notes(row):
    path=ROOT/row["id"]/"topics.json"
    plan=read_json(path)
    if not current(plan,signature(row)):
        raise ValueError("Kapsamlı özetin kaynağı değişmiş.")
    _,notes,paras=listen.source(row)
    verify_text(plan,paras,notes)
    check_audio(plan)
    added=reading_notes(plan,notes,paras)
    publish_text(plan,notes,added)
    if plan.get("reading")!=added:
        plan["reading"]=added
        write_json(path,plan,1)


def check_audio(plan):
    for s in listen.sentences(plan):
        if s["spoken"]!=listen.make_chunk(s).text or {"ending","repeat","unaligned"}.intersection(s["qc"]["flags"]):
            raise ValueError(f'{plan["id"]} · Ses kontrolü başarısız · {s["src"]} · {s["text"][:86]}')
    return sum(bool(s["qc"]["flags"]) or s["qc"]["sequence_error"]>.12 for s in listen.sentences(plan))


def verify(row):
    plan=read_json(ROOT/row["id"]/"topics.json")
    if not current(plan,signature(row)):
        raise ValueError(f'{row["id"]} · Kapsamlı özet güncel değil.')
    _,notes,paras=listen.source(row)
    total=verify_text(plan,paras,notes)
    if plan.get("reading")!=reading_notes(plan,notes,paras):
        raise ValueError("Ek okuma notları güncel değil.")
    if read_json(ROOT/row["id"]/"topic-text.json")!=text_view(plan,notes,plan["reading"]):
        raise ValueError("Metin sürümü sesli özetle eşleşmiyor.")
    listen.verify(plan)
    return dict(sentences=total,warnings=check_audio(plan),words=plan["audit"]["words"],
                sections=plan["audit"]["sections"],review=plan["audit"]["review"])


def index(rows):
    import recall
    result={}
    for r in rows:
        path=ROOT/r["id"]/"topics.json"
        if not path.exists():
            continue
        p=read_json(path)
        a=p["audit"]
        result[r["id"]]=dict(duration=p["duration"],audio=p["audio"],fingerprint=p["fingerprint"],
            words=a["words"],sections=a["sections"],review=a["review"],recall=recall.prompts(
                [{"items":[dict(text=s.get("wording",s["text"])) for s in g["items"]]} for g in p["groups"]],p["title"]))
    write_json(ROOT/"topics.json",result,1)
    return result


def prepare(rows,gpu):
    model=None
    plans=[]
    WORK.mkdir(exist_ok=True,parents=True)
    for r in rows:
        key=r["id"]
        sig=signature(r)
        path=ROOT/key/"topics.json"
        if path.exists() and current(read_json(path),sig):
            try:
                add_notes(r)
                verify(r)
                continue
            except (OSError,KeyError,ValueError):
                pass
        cache=WORK/(key+"."+sig+".json")
        if cache.exists():
            p=read_json(cache)
            _,notes,paras=listen.source(r)
            verify_text(p,paras,notes)
        else:
            model=model or ls.Ranker(device="cuda" if gpu else "cpu")
            p=create(r,model)
            write_json(cache,p,1)
        _,notes,paras=listen.source(r)
        p["reading"]=reading_notes(p,notes,paras)
        publish_text(p,notes,p["reading"])
        plans.append(p)
        a=p["audit"]
        print(key,a["words"],"/",a["sourceWords"],"kelime",len(a["goals"]),"hedef",len(a["review"]),"kontrol",flush=True)
    return plans


def render(plans,gpu):
    from align import Aligner
    aligner=None
    listen.WORK.mkdir(exist_ok=True,parents=True)
    # Batch retries across the library to avoid repeatedly loading the voice model.
    from concurrent.futures import ThreadPoolExecutor
    for i in range(0,len(plans),64):
        batch=plans[i:i+64]
        jobs=[listen.make_chunk(s) for plan in batch for s in listen.sentences(plan)]
        chunks=list({c.text:c for c in jobs}.values())
        listen.synthesize(chunks,0,gpu=gpu)
        aligner=aligner or Aligner("cuda" if gpu else "cpu")
        aligner.share_cache=True
        results=listen.align(chunks,aligner,speeds=listen.SPEEDS+narration.EXTRA_SPEEDS)
        failed=[c for c in chunks if listen.penalty(results[c.text])[0]]
        if failed:
            raise ValueError("Ses denetimini geçemeyen cümle · "+failed[0].text[:100])
        def publish(plan):
            listen.publish_track(plan,results)
            check_audio(plan)
        with ThreadPoolExecutor(max_workers=3 if gpu else 1) as pool:
            list(pool.map(publish,batch))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--gpu",action="store_true")
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument("--plan",action="store_true")
    mode.add_argument("--verify",action="store_true")
    mode.add_argument("--notes",action="store_true")
    ap.add_argument("--only",nargs="+")
    a=ap.parse_args()
    rows=read_json(ROOT/"media.json")
    selected=[r for r in rows if not a.only or r["id"] in a.only]
    selected.sort(key=lambda r:r["kind"]!="book")
    if not selected or (a.only and len(selected)!=len(set(a.only))):
        raise SystemExit("Kayıt bulunamadı.")
    if a.notes:
        for r in selected:
            add_notes(r)
    elif a.verify:
        for r in selected:
            verify(r)
    else:
        with (gpu_slot() if a.gpu else nullcontext()):
            plans=prepare(selected,a.gpu)
            if a.plan:
                return
            if plans:
                render(plans,a.gpu)
    records=index(rows)
    print(len(records),"kapsamlı özet hazır.",flush=True)


if __name__=="__main__":
    main()
