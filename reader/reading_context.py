"""Restore the immediate context of an extract without rewriting any narration."""
from collections import Counter
import re

import evidence
from passages import DEPENDENT, usable

VERSION = 1
CONTRAST = re.compile(r"^(?:But|Yet|However|In contrast|By contrast|Nevertheless|Although|"
                      r"Despite|Unless|On the other hand|Instead|Still|When|Only if|Except|If)\b", re.I)
DAMAGE = re.compile(r"[•†‡]|\b(\w+(?: [\w-]+){3,})\b.*\b\1\b",re.I)


def root_explanation(block,paras):
    """Only display a simple radical when the adjacent sentence defines its variable."""
    for i in block["ids"]:
        if paras[i].get("table"):
            continue
        text=paras[i]["text"]
        if "√" not in text:
            continue
        lines=evidence.sentences(text)
        for definition,formula in zip(lines,lines[1:]):
            symbol=re.search(r"√\s*([a-zA-Z]{1,3})\b",formula)
            quote=definition+" "+formula
            if (not symbol or not re.search(r"\b"+symbol[1]+r"\b",definition)
                    or len(quote.split())>70 or quote not in text or not usable(definition)
                    or not usable(formula.replace(symbol[0],"a value"))
                    or not re.search(r"\b(?:divide|multiply|scale|normalize|divided|multiplied)\b",formula,re.I)
                    or any(p.get("extract")==i and formula in p["text"] for p in block.get("points",[]))):
                continue
            return dict(text=quote,extract=i,src=[i],status="excerpt",contextOnly=True,
                        primary=False,evidence=[dict(src=i,quote=quote)],match="missing")


def attach(report,paras):
    """Attach before/after quotes to visible points, respecting the original paragraph boundary."""
    counts=Counter()
    disputes=evidence.comparison_index(paras)
    for block in report["blocks"]:
        if block["kind"]!="body":
            continue
        points=block.get("points",[])
        if not points:
            continue
        if not any(p.get("contextOnly") for p in points):
            formula=root_explanation(block,paras)
            if formula:
                points.append(formula)
                report["matches"]["missing"]=report["matches"].get("missing",0)+1
        used=set()
        for p in points:
            p.pop("around",None)
            i=p["extract"]
            text=paras[i]["text"]
            pos=text.find(p["text"])
            if pos<0:
                continue
            p["offset"]=pos
            if p.get("contextOnly") or p.get("status")!="excerpt":
                continue
            def eligible(line):
                return ((i,line) not in used and 6<=len(line.split())<=40 and usable(line)
                    and not DAMAGE.search(line) and not evidence.conflicts(line,disputes)
                    and not any(other.get("extract")==i and line in other["text"] for other in points))
            prefix=text[:pos].rstrip()
            suffix=text[pos+len(p["text"]):].lstrip()
            before=evidence.sentences(prefix)
            after=evidence.sentences(suffix)
            around={}
            if before and DEPENDENT.search(p["text"]):
                counts["dependent"]+=1
                last=before[-1]
                if eligible(last) and not DEPENDENT.search(last) and prefix.endswith(last):
                    around["before"]=last
                    used.add((i,last))
                    counts["before"]+=1
            if after and CONTRAST.search(after[0]) and eligible(after[0]):
                lines=[after[0]]
                # A short conditional can itself be qualified by a contrast.
                if (len(after)>1 and len(after[0].split())<=14 and CONTRAST.search(after[1])
                        and eligible(after[1]) and len(after[1].split())<=24):
                    lines.append(after[1])
                continuation=" ".join(lines)
                if suffix.startswith(continuation):
                    around["after"]=continuation
                    used.update((i,t) for t in lines)
                    counts["after"]+=len(lines)
            if around:
                p["around"]=around
                counts["points"]+=1
    report["readingContext"]=dict(counts,version=VERSION)
