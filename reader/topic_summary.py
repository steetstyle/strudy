"""Source-first, variable-length chapter summaries. No word or sentence target."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re

import numpy as np

import evidence
import flow
import local_summary as ls
import passages
import refine
import second_pass


# End-of-chapter exercises and dialogue are useful in the full text, but their
# last isolated line is not a reliable closing argument.
DIALOGUE=re.compile(r"^(?:Speaking (?:of|about)|Review Questions|Questions for Discussion)\b",re.I)
CLOSING=re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?(?:conclusions?|concluding remarks|conclusions? and discussion|discussion and conclusions?|summary)(?:\s+·.*)?$",re.I)
FOLLOW=re.compile(r"^(?:But|Yet|However|Rather|Instead|Therefore|Consequently|In contrast|On the other hand|"
                  r"This (?:means|shows|suggests|is why|is because)|The (?:second|result|reason)|In other words|By contrast)\b",re.I)
SIGNAL=re.compile(r"\b(?:is (?:defined|known|called)|we (?:call|define|found|conclude|show|demonstrate)|"
                  r"the (?:main|central|important|key) (?:lesson|idea|point|result|finding|difference)|"
                  r"the results? (?:show|suggest|indicate)|in (?:sum|short|conclusion)|ultimately|"
                  r"the lesson|therefore|because|whereas|unless|in contrast|only if|depends on)\b",re.I)
DIRTY=re.compile(r"\b(?:[a-z]{2,}[A-Z][a-z]{2,}[A-Z]|[a-z]{2,}\d+;|[a-z]{2,}\d{3,}[a-z])|"
                 r"\b[A-Za-z] [a-z]{1,2} (?:pof|c[lh]i)|[�□•†‡]|\b(?:https?|www)\b|\.{3}|\s[,;:]\s")
INCOMPLETE=re.compile(r"^(?:It|They|He|She|These|Those|Thereby|His|Her|Its|Their|Such|That|This (?:is|was|will|has|can|would))\b",re.I)
LABEL=re.compile(r" · \d+/\d+$")


@dataclass
class Sentence:
    block: int
    src: int
    offset: int
    text: str
    prior: bool
    key: bool
    importance: float=0


def eligible(text):
    """Only continuous speech-safe quotes. Never split an open quotation or a formula."""
    if DIRTY.search(text) or second_pass.BROKEN.search(text) or text.count('"')%2 or text.count("(")!=text.count(")"):
        return False
    if re.search(r"\b(?:code (?:we used|is available)|image (?:above|below)|following (?:figure|image)|"
                 r"at [\w.-]+/[\w-]+|[a-zA-Z]{1,3} pof)\b",text,re.I):
        return False
    if flow.DIVISOR.search(text) or re.search(r"√ 1 [a-zA-Z]{1,4} \.$",text):
        return bool(passages.usable(re.sub("√ (1 )?","",text).replace(" .",".")))
    if re.search(r"\b[a-z]+_[a-z]+\b",text):
        spoken=text.replace("_"," ").replace(" = "," equals ")
        return bool(passages.usable(spoken))
    return flow.safe(text) or (
        len(text.split())>=4 and not passages.BROKEN.search(text)
        and bool(re.match(r"^[A-Z].+[.!?]$",text)) and len(text.split())<8)


def lines(raw):
    """Resolve punctuation inside quotes and spaced periods without changing PDF offsets."""
    start=0
    for cut in list(re.finditer(r'(?<=[.?!])\s+(?=[A-Z0-9"“])',raw))+[None]:
        end=cut.start() if cut else len(raw)
        t=raw[start:end]
        if cut and (t.count('"')%2 or t.count("(")>t.count(")") or
                    flow.complete_version(t,raw[cut.end():])!=t):
            continue
        yield start,t
        start=cut.end() if cut else end


def inventory(blocks,paras,paper):
    """A new inventory from the whole source, including paragraphs absent from the first outline."""
    table=evidence.comparison_index(paras)
    end=len(paras)
    if not paper:
        # Restrict the test to the tail: a chapter can also *discuss* an earlier exercise.
        end=next((i for i,p in enumerate(paras) if i>=len(paras)*.65 and DIALOGUE.match(p["text"])),end)
    pool=[]
    for n,b in enumerate(blocks):
        if b["kind"]!="body" or (not paper and DIALOGUE.match(b["title"])):
            continue
        pts=[p for p in b.get("points",[]) if p.get("status")=="excerpt"]
        for i in b["ids"]:
            if i>=end or paras[i].get("table"):
                continue
            raw=paras[i]["text"]
            for off,text in lines(raw):
                if not eligible(text) or evidence.conflicts(text,table):
                    continue
                linked=[p for p in pts if p["extract"]==i and (text in p["text"] or p["text"] in text)]
                if not paper and len(raw.split())<11 and not linked:
                    continue
                key=any(p.get("primary") or p.get("contextOnly") for p in linked)
                key|=any(text in p["revision"]["quote"] for p in pts if "revision" in p and p["extract"]==i)
                key|=bool(flow.MATRIX.search(text) or flow.DIVISOR.search(text))
                pool.append(Sentence(n,i,off,text,bool(linked),key))
    return pool,end


def group(values,key):
    result=defaultdict(list)
    for i,x in enumerate(values):
        result[key(x)].append(i)
    return result


def score(pool,blocks,model,title):
    """Score centrality in *local* sections, so the middle need not compete with the introduction."""
    section=group(pool,lambda x:x.block)
    vec=model.encode([s.text for s in pool]+[blocks[n]["title"] for n in section])
    for k,(n,ids) in enumerate(section.items()):
        centre=vec[ids].mean(0)
        centre/=max(float(np.linalg.norm(centre)),1e-6)
        for j in ids:
            s=pool[j]
            t=s.text
            s.importance=float(.6*(vec[j]@centre)+.4*(vec[j]@vec[len(pool)+k]))
            s.importance+=.16*s.prior+.12*s.key+.10*bool(SIGNAL.search(t))
            s.importance+=.09*bool(ls.CAVEAT.search(t) or refine.MEASURE.search(t) or ls.RESULT.search(t))
            s.importance-=.16*bool(passages.DEPENDENT.match(t))+.21*(len(t.split())<10)
            s.importance-=.20*bool(t.endswith("?"))+.18*bool(t.startswith(('"','“')))
            s.importance+=.08*(s.offset==0)
    # Re-rank paragraph representatives with the document and section as the query.
    representatives=[max(ids,key=lambda j:pool[j].importance) for ids in group(pool,lambda x:x.src).values()]
    scores=model.scores([(title+" — "+blocks[pool[j].block]["title"],pool[j].text) for j in representatives])
    for j,r in zip(representatives,scores):
        pool[j].importance+=.12*float(np.tanh(r/5))
    return vec[:len(pool)]


def goals(pool,vec,blocks):
    """Make source obligations before consulting any selected excerpts or their length."""
    targets={}
    for n,ids in group(pool,lambda x:x.block).items():
        best=max(ids,key=lambda j:pool[j].importance)
        targets[best]="section"
        # Treat semantically novel paragraph centres separately from repeated examples.
        importance=np.array([pool[j].importance for j in ids])
        floor=float(importance.mean()-.20*importance.std())
        for local in group([pool[j] for j in ids],lambda x:x.src).values():
            para=[ids[j] for j in local]
            lead=max(para,key=lambda j:pool[j].importance)
            s=pool[lead]
            if (s.prior or (s.importance>=floor and len(s.text.split())>=10) or
                    (len(para)>1 and s.importance>=floor-.09 and float(vec[lead]@vec[best])<.48)):
                targets.setdefault(lead,"topic")
            for j in para:
                s=pool[j]
                if s.key or (s.prior and (SIGNAL.search(s.text) or ls.CAVEAT.search(s.text)
                                         or refine.MEASURE.search(s.text) or ls.RESULT.search(s.text))):
                    targets.setdefault(j,"evidence")
                elif (SIGNAL.search(s.text) and s.importance>=floor and
                      float(vec[j]@vec[lead])<.50 and len(s.text.split())>=12):
                    targets.setdefault(j,"qualification")
    return targets


def ending(pool,blocks,paper):
    """Find the end of the argument, before quotes, exercises, references or supplementary matter."""
    ids=list(range(len(pool)))
    if paper:
        closing=[j for j in ids if CLOSING.match(blocks[pool[j].block]["title"])]
        ids=closing or ids
    prose=[j for j in ids if not pool[j].text.endswith("?") and not pool[j].text.startswith(('"',"“"))
           and len(pool[j].text.split())>=5]
    return (prose or ids)[-1]


def adjacent(a,b,paras):
    if a.src!=b.src:
        return False
    stop=a.offset+len(a.text)
    return stop<b.offset and not paras[a.src]["text"][stop:b.offset].strip()


def context(pool,j,paras,close=False):
    """Preserve the premise of a dependent claim and its immediate qualifications."""
    start=end=j
    while start and adjacent(pool[start-1],pool[start],paras):
        prev,here=pool[start-1],pool[start]
        if not (passages.DEPENDENT.search(here.text) or INCOMPLETE.match(here.text) or
                FOLLOW.match(here.text) or prev.text.endswith("?") or close):
            break
        start-=1
    while not close and end+1<len(pool) and adjacent(pool[end],pool[end+1],paras):
        here,nxt=pool[end],pool[end+1]
        if not (here.text.endswith("?") or FOLLOW.match(nxt.text) or
                (flow.MATRIX.search(here.text) and flow.PAIR.search(nxt.text))):
            break
        end+=1
    return set(range(start,end+1))


def supported_pairs(targets,pool,vec,model):
    """Similarity proposes a substitute. Only directed entailment can accept it."""
    keys=sorted(targets)
    pairs=[]
    matches={}
    for pos,j in enumerate(keys):
        for k in keys[:pos]:
            a,b=pool[k],pool[j]
            if a.block!=b.block or targets[j] in ("section","closing"):
                continue
            if a.text==b.text:
                matches.setdefault(j,{})[k]=1.
            elif (float(vec[j]@vec[k])>=.70 and evidence.numbers(a.text)==evidence.numbers(b.text)
                  and ls.keeps_conditions(a.text,b.text)):
                pairs.append((k,j))
    scores=model.entailment([(pool[k].text,pool[j].text) for k,j in pairs])
    for (k,j),value in zip(pairs,scores):
        if value>=.93:
            matches.setdefault(j,{})[k]=float(value)
    return matches


def select(pool,targets,support,paras,last):
    """Close all still-unrepresented source obligations. Stop when none remain, not at a quota."""
    chosen=set()
    def include(j):
        chosen.update(context(pool,j,paras,j==last))
    for j,kind in targets.items():
        if kind=="section":
            include(j)
    def missing():
        return [j for j in sorted(targets) if j not in chosen and not chosen.intersection(support.get(j,{}))]
    trace=[len(missing())]
    while trace[-1]:
        before=len(chosen)
        visited=set()
        for j in sorted(missing(),key=lambda k:-pool[k].importance):
            if pool[j].block in visited:
                continue
            if j not in chosen and not chosen.intersection(support.get(j,{})):
                include(j)
                visited.add(pool[j].block)
        if len(chosen)==before:
            raise ValueError("Kaynakta karşılanmayan konular var.")
        trace.append(len(missing()))
    chosen.update(context(pool,last,paras,True))
    # A skipped middle sentence can break the logic of an example or its contrast.
    for j in sorted(chosen):
        if j+2 in chosen and adjacent(pool[j],pool[j+1],paras) and adjacent(pool[j+1],pool[j+2],paras):
            chosen.add(j+1)
    return chosen,trace


def summarize(title,blocks,paras,paper,model):
    pool,limit=inventory(blocks,paras,paper)
    if not pool:
        raise ValueError("Konuları değerlendirecek güvenilir metin bulunamadı.")
    vec=score(pool,blocks,model,title)
    targets=goals(pool,vec,blocks)
    for j,s in enumerate(pool):
        if s.key:
            targets.setdefault(j,"evidence")
    last=ending(pool,blocks,paper)
    targets[last]="closing"
    # Exercises and closing examples cannot displace the actual conclusion.
    if not paper:
        targets={j:v for j,v in targets.items() if j<=last}
    else:
        targets={j:v for j,v in targets.items() if j<=last or pool[j].block!=pool[last].block}
    equivalent=supported_pairs(targets,pool,vec,model)
    chosen,trace=select(pool,targets,equivalent,paras,last)
    before={second_pass.span(pool[j]) for j in chosen}
    probes=second_pass.audit(pool,vec,chosen,blocks,last,paper,model)
    for j in probes:
        if j not in chosen:
            chosen.update(context(pool,j,paras,j==last))
    chosen={j for j in chosen if j<=last or (paper and pool[j].block!=pool[last].block)}
    groups=[]
    for j in sorted(chosen):
        s=pool[j]
        label=LABEL.sub("",blocks[s.block]["title"])
        if label.isupper() and len(label)>5:
            label=title if " " not in label else label.capitalize()
        if not groups or label!=groups[-1]["label"]:
            groups.append(dict(label=label,role="topic",items=[]))
        groups[-1]["items"].append(dict(src=s.src,offset=s.offset,text=s.text,section=label,block=s.block,
                                       flow=True,expanded=True,reason=targets.get(j,"context")))
    if paper:
        groups.sort(key=lambda g:g["items"][-1]["block"]==pool[last].block)
    flow.readings(groups,paras)
    for g in groups:
        for s in g["items"]:
            for w in s["text"].split():
                if re.fullmatch(r"[a-z]+_[a-z]+[,.]?",w):
                    s.setdefault("repairs",{})[w]=w.replace("_"," ")
                if w=="=":
                    s.setdefault("repairs",{})[w]="equals"
    def span(j):
        s=pool[j]
        return [s.src,s.offset,len(s.text)]
    claims=[]
    for j,reason in sorted(targets.items()):
        claim=dict(span=span(j),reason=reason)
        if j not in chosen:
            k=next(k for k in equivalent[j] if k in chosen)
            claim.update(by=span(k),support=round(equivalent[j][k],5))
        claims.append(claim)
    checked={pool[j].block for j in chosen}
    review=[b["title"] for n,b in enumerate(blocks) if n not in checked and b["kind"]=="body" and
            not DIALOGUE.match(b["title"]) and any(i<limit for i in b["ids"])]
    report=dict(eligible=len(pool),goals=claims,uncovered=trace,closing=span(last),
                sections=len(checked),review=review,sourceWords=sum(len(paras[i]["text"].split()) for b in blocks
                    if b["kind"]=="body" for i in b["ids"] if not paras[i].get("table")),
                words=sum(len(pool[j].text.split()) for j in chosen))
    second_pass.expand(groups,probes,report,pool,last,blocks,paras,paper,lines,DIALOGUE,before)
    return groups,report
