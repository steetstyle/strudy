"""Independent source checks and narration of locally verified evidence.

A span always indexes unmodified PDF text. An alternative reading carries
the verified brief or comparison separately from its quoted evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import numpy as np

import local_summary as ls

BROKEN=re.compile(r"\b(?:[a-z]{1,3} B[im][a-z]{2,} [a-z]{1,3} [a-z] B[im][a-z]+|[a-z]{1,2} Bm[a-z]{6,} [a-z]+|[a-z]{3,}t oates|[a-z]{2,}\d+;[a-z]|"
                  r"[a-z]{3,}lli [a-z]{1,2}|[a-zA-Z]+ [a-z]\" [a-z]+)\b|�|□|https?://|"
                  r"\b(?:as in|compared to|from|similar to)\s*\.$|[\u0400-\u04ff]")
# A different query from the section-ranking pass. Prioritize testable claims
# and preserve the qualification even when the preceding sentence ranks higher.
DEFINE=re.compile(r"\b(?:is defined as|is known as|we (?:define|call|refer to|found|show|demonstrate|conclude)|"
                  r"the (?:central|key|main|important) (?:idea|lesson|finding|result|point)|"
                  r"(?:results?|evidence) (?:indicate|show|suggest)|in (?:conclusion|summary)|it follows that)\b",re.I)
BOUNDARY=re.compile(r"\b(?:unless|only (?:if|when)|cannot be|does not (?:imply|mean|apply)|"
                    r"limitation[s]? (?:is|of)|depends? on|restricted to|in contrast|contrary to|"
                    r"fails? to|not necessarily|did not find|no evidence|statistically significant)\b",re.I)
METRIC=re.compile(r"\d+(?:\.\d+)?(?:%|\s*(?:percent|times|participants|observations|samples|examples|"
                  r"million|billion|points|milliseconds|seconds|days|weeks|years|tokens)\b)",re.I)
CLAIM=re.compile(r"\b(?:increase[sd]?|decrease[sd]?|improv\w+|reduc\w+|achieve[sd]?|report\w*|"
                 r"compar\w+|higher|lower|better|worse|accuracy|difference|measured|probability|"
                 r"outperform\w+|average|rate|risk|loss|gain|effect|cost|than|found|estimate\w*)\b",re.I)


@dataclass(frozen=True)
class Evidence:
    block: int
    text: str
    wording: str
    kind: str
    refs: tuple


def span(s):
    return s.src,s.offset,len(s.text)


def usable(text):
    return (4<=len(text.split())<=75 and not BROKEN.search(text)
            and text.count('"')%2==0 and text.count("(")==text.count(")")
            and not re.search(r"[\[\]{}\\]|={2,}|\s=\s|\.{3}|(?:\w\s){5,}",text)
            and bool(re.search(r'[.!?]["”)]?$',text)))


def evidence_map(blocks,paras,paper,last,lines,dialogue):
    """Re-examine the written outline, including claims rejected by the first speech filter."""
    selected={}
    for n,b in enumerate(blocks):
        if b["kind"]!="body" or (not paper and dialogue.match(b["title"])):
            continue
        for p in b.get("points",[]):
            i=p.get("extract")
            if i is None or (not paper and i>last.src) or paras[i].get("table"):
                continue
            if p.get("comparison"):
                # Read divergent values together, never as a single uncontested fact.
                quote=next((x["quote"] for x in p["evidence"] if x["src"]==i),None)
                if not quote or not all(x["quote"] in paras[x["src"]]["text"] for x in p["evidence"]):
                    continue
                off=paras[i]["text"].find(quote)
                if off>=0 and usable(p["text"]) and (i!=last.src or off<last.offset):
                    selected[i,off,len(quote)]=Evidence(n,quote,p["text"],"comparison",tuple(p["src"]))
                continue
            if p.get("status")!="excerpt":
                continue
            raw=p["text"]
            off=p.get("offset",paras[i]["text"].find(raw))
            if off<0 or paras[i]["text"][off:off+len(raw)]!=raw:
                continue
            parts=list(lines(raw))
            brief=p.get("brief") if .90<=p.get("nli",0)<=1 else None
            alt=list(lines(brief)) if brief else []
            for j,(pos,t) in enumerate(parts):
                if i==last.src and off+pos>=last.offset:
                    continue
                # Only substitute a one-to-one revision. Multi-sentence paraphrases
                # with shifted boundaries stay in the written review.
                text=alt[j][1] if len(alt)==len(parts) else t
                if not usable(text) or (t!=text and not ls.keeps_conditions(t,text)):
                    text=t
                if not usable(text):
                    continue
                key=(i,off+pos,len(t))
                entry=Evidence(n,t,text,"brief" if t!=text else "excerpt",tuple(p["src"]))
                if text!=t or key not in selected:
                    selected[key]=entry
    return selected


def probes(pool,last,paper):
    """No short-summary points, reference answers or previous picks used as labels."""
    for j,s in enumerate(pool):
        if (j>last and (not paper or s.block==pool[last].block)) or not usable(s.text):
            continue
        if DEFINE.search(s.text):
            yield j,"definition"
        elif BOUNDARY.search(s.text):
            yield j,"qualification"
        elif METRIC.search(s.text) and CLAIM.search(s.text):
            yield j,"measurement"


def audit(pool,vec,chosen,blocks,last,paper,model):
    """Ask about uncovered paragraphs via retrieval, alongside obligatory source cues."""
    targets=dict(probes(pool,last,paper))
    # Find novel paragraphs, including those with no keyword signal. Compare to
    # the current selection within the same section, never just the chapter lead.
    passages={}
    by_block={}
    for j in sorted(chosen):
        by_block.setdefault(pool[j].block,[]).append(j)
    for j,s in enumerate(pool):
        if j>last and (not paper or s.block==pool[last].block):
            continue
        if j in targets or j in chosen or not usable(s.text) or len(s.text.split())<11:
            continue
        if s.text.endswith("?") or s.text.startswith(('"','“')):
            continue
        local=by_block.get(s.block,[])
        if local and float(np.max(vec[local]@vec[j]))>=.42:
            continue
        if s.src not in passages or pool[passages[s.src]].importance<s.importance:
            passages[s.src]=j
    ids=list(passages.values())
    queries=[("What conclusion, explanation or exception is important about "+blocks[pool[j].block]["title"]+"?",
              pool[j].text) for j in ids]
    scores=model.scores(queries) if ids else []
    # MS MARCO outputs logits, not probabilities. Calibrate to the document's
    # distribution, with an absolute floor to avoid accepting weak outliers.
    threshold=max(-6.0,float(np.mean(scores)+1.5*np.std(scores))) if len(scores) else 0.
    for j,score in zip(ids,scores,strict=True):
        if np.isfinite(score) and score>min(threshold,0.):
            targets[j]="retrieved"
    return targets


def overlaps(key,others):
    i,start,length=key
    return any(k==i and pos<start+length and start<pos+size for k,pos,size in others)


def contains(key,others):
    i,start,length=key
    return any(k==i and pos<=start and pos+size>=start+length for k,pos,size in others)


def expand(groups,raw,audit,pool,last,blocks,paras,paper,lines,dialogue,before):
    """Merge additional spans into their actual section, keeping the closing sentence last."""
    candidates=evidence_map(blocks,paras,paper,pool[last],lines,dialogue)
    items={(s["src"],s["offset"],len(s["text"])):s for g in groups for s in g["items"]}
    section={s["block"]:g for g in groups for s in g["items"]}
    starts=set(tuple(t["span"]) for t in audit["goals"])
    probes={span(pool[j]):reason for j,reason in raw.items()}
    for key,c in candidates.items():
        if key not in items and (c.block not in section or overlaps(key,items)):
            continue
        if key not in items:
            g=section[c.block]
            item=dict(src=key[0],offset=key[1],text=c.text,section=g["label"],block=c.block,
                      flow=True,expanded=True,reason="evidence")
            g["items"].append(item)
            items[key]=item
        if c.wording!=c.text:
            items[key].update(wording=c.wording,readingKind=c.kind,refs=list(c.refs))
    for g in groups:
        g["items"].sort(key=lambda x:(x["block"],x["src"],x["offset"]))
    for key in sorted(set(items)-starts):
        if key in candidates or key in probes:
            audit["goals"].append(dict(span=list(key),reason=probes.get(key,"evidence")))
    audit["words"]=sum(len(s.get("wording",s["text"]).split()) for s in items.values())
    audit["rescan"]=dict(probes=[dict(span=list(k),reason=v) for k,v in sorted(probes.items())],
                         checked=len(set(probes)|set(candidates)),added=len(set(items)-before),
                         unresolved=[list(k) for k in sorted((set(probes)|set(candidates))-set(items))
                                     if not contains(k,items)])
