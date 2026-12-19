"""Source-grounded short listening passages. No hand-picked document ids or reference answers."""
from __future__ import annotations

from dataclasses import dataclass
import re

import numpy as np

import evidence
from local_summary import SKIP

# These are editorial filters for speech. A rejected sentence stays in the full document.
BROKEN = re.compile(
    r"(?:\b(?:from|as|with|between|like|in|of|for|by|to|than|see|following|and|or|the|al)\s*[.!]$|"
    r"\b(?:from with|to by|of by|in by|in in|as in \.)\b|\bet al\.|\s+[.,]$|[§→]|"
    r"^\w+(?: \w+){0,3} (?:We|Our) (?:use|create|develop|consider|show)\b|"
    r"\b(?:figures?|tables?|sections?|appendices|figs?\.) [0-9]|"
    r"[\[\]{}|\\_=√∑^<>�□]|https?://|www\.|\.{2,}|\b(?:fig(?:ure)?|appendix|table|section|eq(?:uation)?)\.? +[0-9A-Z]\b|"
    r"\d\s+(?:\d+\s+){2,}\d|[a-z]{2,}\d+;[a-z]|[a-z]{2,}\d{3,}[a-z]|\b\d+[a-z]{4,}\b|\(\s*\)|\b(?:keywords?|footnote|prompt|question|answer|example)\s*:)", re.I)
DEPENDENT = re.compile(
    r"^(?:This|These|Those|They|He|She|It|Its|Their|Such|Here|Thereby|So|But|Then|Moreover|"
    r"However|Meanwhile|Nevertheless|Furthermore|Finally|Thus|Consequently|In contrast|For (?:example|instance)|"
    r"In addition|Likewise|Similarly|As (?:a result|noted|mentioned|described)|On the other hand|"
    r"We (?:also|further)|The (?:latter|former|second|above|same)|By doing so|"
    r"Now that|As such|And|Yet|In particular|Building upon this|Regarding this)\b", re.I)
STUDY = re.compile(r"\b(?:we (?:evaluate|conduct|construct|test|train|collect|compare|use|ask|experiment|sample|perform|"
                   r"recruit|design|create|compute|implement|develop)|our (?:approach|method|dataset)|"
                   r"experiments? (?:use|include)|consists? of)\b",re.I)
OUTCOME = re.compile(r"\b(?:we (?:achieve|find|found|show|observe|report|demonstrate)|"
                     r"(?:results?|experiments?|analysis) (?:reveal|show|indicate|demonstrate)|"
                     r"outperform\w*|improve[sd]?|achieve[sd]?|accuracy|degrade[sd]?|score of)\b|\d%",re.I)
BOUND = re.compile(r"\b(?:our limitations?|for limitations|a limitation|we (?:only|do not|did not|cannot|restrict|focus only)|"
                   r"limited (?:to|by)|may not|does not (?:imply|necessarily|generalize)|"
                   r"remains? (?:an )?open|future work|we leave|cannot (?:be|generalize)|"
                   r"further (?:work|research)|beyond the scope|less effective)\b",re.I)
MAIN = re.compile(r"\b(?:we (?:propose|introduce|present|study|explore|investigate|evaluate|develop|examine|"
                  r"construct|hypothesize)|this (?:paper|work|study) (?:investigates|examines|presents|proposes))\b",re.I)
ROLES = {"focus":"Konu", "method":"Yöntem", "result":"Bulgular", "scope":"Kapsam ve sınırlar",
         "detail":"Ayrıntı", "idea":"Ana fikir", "example":"Örnek", "close":"Devamı"}


@dataclass(frozen=True)
class Span:
    source: int
    start: int
    text: str
    block: int
    section: str
    abstract: bool

    @property
    def words(self):
        return len(self.text.split())


def usable(text):
    return (6 <= len(text.split()) <= 68 and len(text) < 460
            and re.match(r'^[A-Z]', text) and re.search(r'[.!?][”"]?$', text)
            and not (SKIP.search(text) or BROKEN.search(text))
            and text.count("(")==text.count(")") and text.count('"')%2==0
            and text.count("“")==text.count("”")
            and re.search(r'\b[a-z]{4,}\b', text))


def spans(paras, blocks):
    conflicts = evidence.comparison_index(paras)
    for n, block in enumerate(blocks):
        if block["kind"]!="body" or re.search(r"related work|acknowledg|references|bibliography", block["title"], re.I):
            continue
        previous = None
        for i in block["ids"]:
            p=paras[i]
            if p.get("table"):
                continue
            offset=0
            for t in evidence.sentences(p["text"]):
                start=p["text"].index(t,offset)
                offset=start+len(t)
                continuation=(not start and previous and not re.search(r'[.!?]["”)]?$',previous))
                if (not continuation and usable(t) and not evidence.conflicts(t,conflicts)
                        and not re.search(r'^[A-Z]{3,}[-A-Z]+ (?:their|and|or|of|in|that)\b',t)):
                    yield Span(i,start,t,n,block["title"],block["title"].lower()=="abstract")
            previous=p["text"]


def follows(a,b,paras):
    return a.source==b.source and a.start+len(a.text)<b.start and not paras[a.source]["text"][a.start+len(a.text):b.start].strip()


def passages(title, paras, blocks, paper, model):
    """Keep the authors' narrative in the opening. Retrieve independent passages from the body."""
    pool=list(spans(paras, blocks))
    if not pool:
        return []
    # Rank separate sentences, but keep adjacent material together when it supplies context.
    questions = (["What problem is addressed and what is proposed?", "How was the study conducted?",
                  "What did the authors find?", "What are the study's limitations and scope?"] if paper else
                 ["What is the main idea?", "What is an example?", "What are the implications?"])
    vec=model.encode([p.text for p in pool]+[title]+questions)
    base=vec[:len(pool)]
    centre=base.mean(0)
    centre/=max(float(np.linalg.norm(centre)),1e-7)
    central=.58*(base@centre)+.42*(base@vec[len(pool)])
    relevance=base@vec[len(pool)+1:].T
    chosen,groups=[],[]
    def add(role, indices):
        if not indices:
            return
        label=ROLES[role]
        if role=="scope" and re.search(r"\bfuture (research|work)\b",pool[indices[0]].text,re.I):
            label="Gelecek çalışmalar"
        groups.append(dict(role=role, label=label, items=[
            dict(src=pool[i].source,offset=pool[i].start,section=pool[i].section,text=pool[i].text)
            for i in indices]))
        chosen.extend(indices)

    if paper:
        # Keep adjacent sentences including the antecedent of a dependent sentence.
        intro=[i for i,p in enumerate(pool) if p.abstract]
        opening,findings=[],[]
        for i in intro:
            p=pool[i]
            prev=(findings or opening)
            joined=bool(prev and (follows(pool[prev[-1]],p,paras) or
                      (pool[prev[-1]].source+1==p.source and not p.start
                       and paras[p.source-1]["text"].endswith(pool[prev[-1]].text))))
            if not joined and DEPENDENT.search(p.text):
                continue
            if sum(pool[j].words for j in opening+findings)+p.words>275:
                continue
            if findings or (opening and OUTCOME.search(p.text) and not MAIN.search(p.text)
                            and not DEPENDENT.search(p.text) and not STUDY.search(p.text)):
                findings.append(i)
            else:
                opening.append(i)
        add("focus",opening)
        if findings:
            add("result" if any(OUTCOME.search(pool[i].text) for i in findings) else "detail",findings)

    def retrieve(role, col, pattern=None):
        occupied={pool[i].source for i in chosen}
        used_sections={pool[i].block for i in chosen}
        choices=[]
        for i,p in enumerate(pool):
            if p.abstract or p.source in occupied or DEPENDENT.search(p.text):
                continue
            if pattern and not pattern.search(p.text):
                continue
            if role=="scope" and (p.words<14 or re.search(r"\b(?:these two|these three|this approach)\b",p.text,re.I)):
                continue
            if role=="method" and (re.search(r"\b(?:the above|these|this approach|this model|this method|would|could|future)\b",p.text,re.I)
                                   or re.search("limitations?|future work|discussion",p.section,re.I)
                                   or OUTCOME.search(p.text)):
                continue
            if chosen and (max(base[chosen]@base[i])>.79 or any(
                    len(evidence.terms(p.text)&evidence.terms(pool[k].text))>.55*len(evidence.terms(p.text)|evidence.terms(pool[k].text))
                    for k in chosen)):
                continue
            score=(float(central[i])+.42*float(relevance[i,col])+.1*(p.start==0)
                   +.12*(p.block not in used_sections)+.07*(14<=p.words<=35))
            if role=="scope" and re.search(r"limitations?|discussion",p.section,re.I):
                score+=.35
            if role in ("method","result") and re.search(r"experiment|method|result|evaluation|dataset|analysis",p.section,re.I):
                score+=.2
            if role=="result" and evidence.numbers(p.text):
                score+=.14
            if not paper and i+1<len(pool) and follows(p,pool[i+1],paras):
                score+=.17
            if role=="example" and re.search(r"\b(?:example|imagine|suppose|experiment|study|participants)\b",p.text,re.I):
                score+=.35
            choices.append((score,i))
        if not choices:
            return
        top=sorted(choices,reverse=True)[:7]
        ranks=model.scores([(title+" "+questions[col],pool[i].text) for _,i in top])
        k=max(zip(top,ranks),key=lambda pair:pair[0][0]+.25*np.tanh(pair[1]/5))[0][1]
        indices=[k]
        limit=63 if paper else 82
        for j in range(k+1,min(k+3,len(pool))):
            if (not follows(pool[j-1],pool[j],paras) or
                    sum(pool[i].words for i in indices)+pool[j].words>limit):
                break
            if paper and not (DEPENDENT.search(pool[j].text) or pool[k].words<20):
                break
            indices.append(j)
        add(role,indices)

    if paper:
        if not groups:
            retrieve("focus",0,MAIN)
        if not groups:
            retrieve("focus",0)
        retrieve("method",1,STUDY)
        if not any(OUTCOME.search(pool[i].text) for i in chosen):
            retrieve("result",2,OUTCOME)
        retrieve("scope",3,BOUND)
        if len(groups)<3:
            retrieve("detail",2)
    else:
        for role,col in (("idea",0),("example",1),("detail",0),("close",2)):
            retrieve(role,col)
        groups.sort(key=lambda g:g["items"][0]["src"])
        for j,g in enumerate(groups):
            g["label"]=f"Pasaj {j+1}"
    return groups

