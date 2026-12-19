"""Second pass over the source. The development questions and edited summaries are never inputs."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import math
import re

import evidence
from passages import usable, DEPENDENT
from reading_context import DAMAGE

VERSION = sha256(Path(__file__).read_bytes()).hexdigest()[:16]
MIN_SUPPORT = .90
MEASURE = re.compile(r"\d+(?:\.\d+)?(?:%|×|\s(?:hours?|trials?|participants?|examples?|days?|samples?|points?|times|seconds?)\b)", re.I)
CONDITION = re.compile(r"\b(?:whereas|even (?:when|if)|only (?:when|if)|compared (?:with|to)|despite|"
                       r"unlike|in contrast|without|unless|underperform\w*|outperform\w*|cannot|fails? to|"
                       r"less likely|more likely|at least|at most|we (?:found|observed|find)|limitations?)\b", re.I)
VAGUE = re.compile(r"^(?:In this|That|Sometimes it|(?:While|Although|Despite|Even if|As) (?:it|this|these|he|she|they))\b",re.I)
CHOICE = re.compile(r'["“]([a-z]+/[a-z]+)["”]', re.I)
TURN = re.compile(r"^(?:But|Yet|However|In contrast|By contrast|Nevertheless|Instead)\b",re.I)


def plain(text,previous=""):
    """Constrained expansions only. Preserve the scope, numbers, qualifiers and original passage."""
    def expand(m):
        symbol=m[1]
        owner=re.search(r"\b([a-z]{2,})s of dimension "+re.escape(symbol)+r"\b",text[:m.start()])
        if not owner or owner[1].endswith(("ie","s")):
            return m[0]
        return f"the square root of {symbol} (the {owner[1]} dimension)"
    result=re.sub(r"√\s*([a-zA-Z]\w{0,3})(?=[,.;]| and )",expand,text)
    # Do not treat a physically equivalent dose or value as an equal sample count.
    result=re.sub(r"\ban equivalent number of\b","an equal number of",result)
    result=re.sub(r"\b(performance|accuracy|quality) (even |sometimes |also )?degrades\b",
                  r"\1 \2gets worse",result)
    result=re.sub(r"\b(performance|accuracy|quality) (even |sometimes |also )?deteriorated\b",
                  r"\1 \2got worse",result)
    # Do not recast an abstention, a negation or a hypothetical as an incorrect response.
    if re.search(r"\b(?:cases|instances|examples) (?:where|in which)\b",result) and not re.search(
            r"\b(?:abstain\w*|refus\w*|unanswered|not|never|might|could|may|without)\b",result,re.I):
        result=re.sub(r"\b(fails|failed) to answer correctly\b",
                      lambda m: ("gives" if m[1]=="fails" else "gave")+" a wrong answer",result)
    result=re.sub(r"\bselfcorrect\b","self-correct",result)
    result=re.sub(r"\bknowthat\b","know that",result)
    # Resolve short labels only when a nearby explanation disambiguates the axis.
    if CHOICE.search(result):
        context=(previous+" "+text).lower()
        def label(m):
            choices=frozenset(m[1].lower().split("/"))
            for pair,term,required in [
                (("upper","lower"),"letter case",r"\b(?:upper|lower)case\b"),
                (("left","right"),"position",r"\bposition of\b"),
                (("yes","no"),"binary response",r"\b(?:binary|two (?:options|choices))\b"),
                (("true","false"),"truth value",r"\b(?:truth|boolean)\b"),
            ]:
                if choices==set(pair) and re.search(required,context):
                    return f"{m[0]} ({term})"
            return m[0]
        result=CHOICE.sub(label,result)
    return result


def comparison_notes(paras,blocks):
    """Join reported scores and table rows without picking a winner or guessing a column."""
    body={i for b in blocks if b["kind"]=="body" for i in b["ids"]}
    for (dataset,task,metric),values in evidence.comparison_index(paras).items():
        if len(set(values.values()))<2 or not set(values.values())<=body:
            continue
        scope=f"{dataset} · {task} · {metric}"
        refs=[]
        for value,i in values.items():
            quote=next((s for s in evidence.sentences(paras[i]["text"])
                        if value in evidence.numbers(s) and task in s.lower() and dataset in s
                        and (metric,value) in [(m.upper(),n) for m,n in evidence.SCORE.findall(s)]),None)
            if not quote:
                break
            refs.append(dict(src=i,quote=quote))
        if len(refs)!=len(values):
            continue
        reported=[f"{v} (¶{i+1})" for v,i in values.items()]
        text=scope+" — the paper reports different values, "+", ".join(reported)+"."
        for j,row in enumerate(paras):
            number=row.get("table")
            if not number:
                continue
            body=row["text"].partition("|")[2]
            hits=evidence.numbers(body).intersection(values)
            if len(hits)!=1 or not any(x.get("table")==number and metric in x["text"].upper() for x in paras):
                continue
            text+=f" Table {number} also contains {next(iter(hits))} (¶{j+1})."
            refs.append(dict(src=j,quote=row["text"]))
            break
        yield dict(text=text,src=list(dict.fromkeys(e["src"] for e in refs)),extract=max(values.values()),
                   status="conflict",conflicts=[dict(scope=scope,values=values)],evidence=refs,
                   supplement=True,comparison=True,match="missing",primary=False)


def paired(lines):
    """Keep the task and its outcome together in demonstrations with multiple alternatives."""
    for j,line in enumerate(lines):
        if len(CHOICE.findall(line))<2:
            continue
        for k in range(j+1,min(j+4,len(lines))):
            if TURN.match(lines[k]):
                span=" ".join(lines[j:k+1])
                if len(span.split())<=115 and not DAMAGE.search(span):
                    yield span
                break


def candidates(blocks,paras,selector):
    index=evidence.comparison_index(paras)
    for n,b in enumerate(blocks):
        if b["kind"]!="body" or not b.get("points"):
            continue
        for i in b["ids"]:
            raw=paras[i]["text"]
            if paras[i].get("table"):
                continue
            for text in paired(evidence.sentences(raw)):
                if text in raw and not evidence.conflicts(text,index):
                    yield n,i,text,"example"
            for text in selector(raw):
                if (text not in raw or VAGUE.match(text) or DEPENDENT.match(text) or DAMAGE.search(text)
                        or not usable(text)
                        or evidence.conflicts(text,index)):
                    continue
                if MEASURE.search(text):
                    yield n,i,text,"measurement"
                elif CONDITION.search(text):
                    yield n,i,text,"condition"


def displayed(point):
    if point["status"] in ("conflict","review"):
        return point["text"]
    around=point.get("around",{})
    value=point.get("brief") or point["text"]
    after=around.get("after","")
    if after and not point.get("revision",{}).get("quote","").endswith(after):
        value+=" "+after
    return (around.get("before","")+" "+value).strip()


def retrieve(blocks,paras,model,selector):
    """Re-rank independent source candidates against each heading. Group by local evidence."""
    pool=list(candidates(blocks,paras,selector))
    if not pool:
        return [],0
    queries=[(blocks[n]["title"]+" — what is the result, condition or example?",t) for n,i,t,k in pool]
    ranks=model.scores(queries)
    chosen=[]
    for n in sorted({row[0] for row in pool}):
        rows=[j for j,r in enumerate(pool) if r[0]==n]
        rows.sort(key=lambda j:-ranks[j])
        for kind in ("example","measurement","condition"):
            options=[x for x in rows if pool[x][3]==kind]
            chosen.extend(pool[j] for j in options[:2])
    return chosen,len(pool)


def unsupported(probes,blocks,model):
    """Can a reader recover this fact from a visible point in this section? Check direction."""
    if not probes:
        return []
    texts=[]
    indices={}
    for n,_,_,_ in probes:
        if n not in indices:
            start=len(texts)
            texts.extend(displayed(p) for p in blocks[n]["points"] if not p.get("comparison"))
            indices[n]=range(start,len(texts))
    vec=model.encode(texts+[row[2] for row in probes])
    possible=[]
    absent=set(range(len(probes)))
    for j,(n,i,text,kind) in enumerate(probes):
        group=indices[n]
        if any(text in texts[k] or plain(text) in texts[k] for k in group):
            absent.discard(j)
            continue
        nums=evidence.numbers(text)
        ranked=sorted(group,key=lambda k:-float(vec[k]@vec[len(texts)+j]))
        for k in ranked[:2]:
            if nums<=evidence.numbers(texts[k]) and float(vec[k]@vec[len(texts)+j])>=.48:
                possible.append((j,(texts[k],text)))
    scores=model.entailment([pair for _,pair in possible])
    for (j,_),score in zip(possible,scores):
        if score>=MIN_SUPPORT:
            absent.discard(j)
    return [probes[j] for j in sorted(absent)]


def revision(p,paras):
    i=p["extract"]
    text=p["text"]
    after=p.get("around",{}).get("after","")
    # Present an observation and its contrast as one unit, preserving the entire span.
    if after and any(TURN.match(t) for t in evidence.sentences(after)) and len((text+" "+after).split())<=70:
        full=text+" "+after
        if full in paras[i]["text"]:
            text=full
    return text,plain(text,paras[i-1]["text"] if i else "")


def verify(report,paras):
    """Reconstruct every change from source, even for cached outputs."""
    info=report.get("refinement",{})
    if info.get("version")!=VERSION:
        raise ValueError("Geniş özet için yerel denetim eksik veya eski.")
    expected=list(comparison_notes(paras,report["blocks"]))
    changes=[]
    for block in report["blocks"]:
        for p in block.get("points",[]):
            if p.get("comparison"):
                if p not in expected:
                    raise ValueError("Farklı değerlerin kaynağı doğrulanamadı.")
                expected.remove(p)
                changes.append(p)
                continue
            if not (p.get("supplement") or p.get("revision") or p.get("restored")):
                continue
            i=p["extract"]
            if i not in block["ids"] or not 0<=i<len(paras):
                raise ValueError("Ek bilgi kaynak bölümüne bağlı değil.")
            quote=paras[i]["text"]
            refs=[dict(src=i,quote=p["text"])]
            if p.get("revision",{}).get("usesPrevious") and i>0:
                refs.append(dict(src=i-1,quote=paras[i-1]["text"]))
            if (p["text"] not in quote or quote.find(p["text"])!=p.get("offset") or
                    p["src"]!=[r["src"] for r in refs] or p.get("evidence")!=refs
                    or (p.get("restored") and p.get("brief"))):
                raise ValueError("Ek bilgi kaynakta bulunamadı.")
            if p.get("revision"):
                claim,answer=revision(p,paras)
                if (answer!=p.get("brief") or claim!=p["revision"]["quote"] or claim not in quote
                    or evidence.numbers(claim)!=evidence.numbers(answer) or not math.isfinite(p["nli"])
                    or not MIN_SUPPORT<=p["nli"]<=1):
                    raise ValueError("Açıklamanın kaynak desteği doğrulanamadı.")
            changes.append(p)
    for entry in info.get("pending",[]):
        idx=entry["src"]
        if idx not in report["blocks"][entry["block"]]["ids"] or entry["quote"] not in paras[idx]["text"]:
            raise ValueError("Kalan adayın kaynağı değişmiş.")
    if (expected or info["remaining"]!=len(info["pending"])
            or info.get("digest")!=digest([changes,info["pending"]])):
        raise ValueError("Yeniden doğrulanan ek bilgiler değişmiş.")


def digest(changes):
    return sha256(json.dumps(changes,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def reset(report):
    """Remove only our edits before re-running on a different revision."""
    for b in report["blocks"]:
        if "points" not in b:
            continue
        b["points"]=[p for p in b["points"] if not p.get("supplement")]
        for p in b["points"]:
            if "revision" in p:
                revision=p.pop("revision")
                prev=revision["previous"]
                if revision.get("usesPrevious"):
                    p["src"]=p["src"][:1]
                    p["evidence"]=p["evidence"][:1]
                p.pop("brief",None)
                p.pop("nli",None)
                p.update(prev)
            if "restored" in p:
                p.update(p.pop("restored"))
    report.pop("refinement",None)


def complete(report,paras,model,selector,verifier):
    reset(report)
    blocks=report["blocks"]
    probes,pool=retrieve(blocks,paras,model,selector)
    gaps=unsupported(probes,blocks,model)
    added=Counter()
    seen=set()
    # Reverse the entailment test: a supported compression can still omit a condition.
    # If the shorter wording is the only obstacle, show the original in its place.
    restored=0
    for n,i,text,kind in gaps:
        for p in blocks[n]["points"]:
            if p.get("brief") and p.get("extract")==i and text in p["text"]:
                p["restored"]={key:p.pop(key) for key in ("brief","nli") if key in p}
                restored+=1
    # One addition per section per pass. Each pass must make progress.
    # A measurement can sometimes resolve a comparison, so check again before adding it.
    pending=gaps
    rounds=[]
    for step in range(4):
        started=len(seen)
        for n,i,text,kind in pending:
            if added[n]>step or text in seen:
                continue
            pts=blocks[n]["points"]
            if any(text in p["text"] or text in displayed(p) or p["text"] in text for p in pts):
                continue
            pts.append(dict(text=text,offset=paras[i]["text"].find(text),src=[i],extract=i,
                            primary=False,match="missing",status="excerpt",supplement=True,
                            reason=kind,evidence=[dict(src=i,quote=text)]))
            added[n]+=1
            seen.add(text)
        if len(seen)==started:
            break
        pending=unsupported(pending,blocks,model)
        rounds.append(len(pending))
    proposed=[]
    for b in blocks:
        if b["kind"]!="body":
            continue
        for p in b.get("points",[]):
            if p["status"]!="excerpt" or p.get("restored"):
                continue
            quote,answer=revision(p,paras)
            if answer!=p["text"] and evidence.numbers(quote)==evidence.numbers(answer):
                proposed.append((p,quote,answer))
    support=model.entailment([(q,a) for p,q,a in proposed])
    accepted=0
    for (p,q,a),score in zip(proposed,support):
        if not MIN_SUPPORT<=score<=1:
            continue
        prev={k:p[k] for k in ("brief","nli") if k in p}
        uses_previous=a!=plain(q)
        if uses_previous:
            i=p["extract"]-1
            p["src"].append(i)
            p["evidence"].append(dict(src=i,quote=paras[i]["text"]))
        p.update(brief=a,nli=round(score,5),revision=dict(quote=q,previous=prev,usesPrevious=uses_previous))
        accepted+=1
    comparisons=list(comparison_notes(paras,blocks))
    for p in comparisons:
        block=next(b for b in blocks if p["extract"] in b["ids"])
        block.setdefault("points",[]).append(p)
    changes=[p for b in blocks for p in b.get("points",[])
             if p.get("revision") or p.get("supplement") or p.get("restored")]
    left=unsupported(probes,blocks,model)
    pending=[dict(block=n,src=i,quote=t,reason=kind) for n,i,t,kind in left]
    report["matches"]=dict(Counter(p["match"] for b in blocks for p in b.get("points",[])))
    report["refinement"]=dict(version=VERSION,verifier=verifier,candidates=pool,checked=len(probes),
        before=len(gaps),rounds=rounds,remaining=len(left),pending=pending,added=len(seen),
        restored=restored,clarified=accepted,
        rejected=len(proposed)-accepted,comparisons=len(comparisons),digest=digest([changes,pending]))
    verify(report,paras)
