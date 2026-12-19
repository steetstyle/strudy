"""A complete reading of the automatic short summary with contiguous source context."""
from collections import defaultdict
import re

import evidence
from passages import DEPENDENT, usable

# Technical prose sometimes puts a separate full stop after a variable in PDF extraction.
MATRIX=re.compile(r"\b(?:matrix|vector|tensor) [A-Z]\s*\.$",re.I)
PAIR=re.compile(r"\b(?:matrices|vectors|tensors)\b.*\b[A-Z] and [A-Z]\s*\.$")
DIVISOR=re.compile(r"\bdivid(?:e|ed|ing)\b[^.]{0,40}\bby √\s*([a-zA-Z]{1,4})\b",re.I)
REFS=re.compile(r"\((?:[^()]*?\bet al\.,? [12]\d{3}[a-z]?[^()]*)\)")
END=re.compile(r"(?:conclusions?|concluding remarks|summary|discussion and conclusions?|conclusions? and discussion|^discussion)\s*$",re.I)
VERSION_END=re.compile(r"\b[A-Za-z]+-\d+\s+\.$")
VERSION_REST=re.compile(r"^\d+(?:-[a-zA-Z0-9]+)+\b")


def complete_version(line,tail):
    """Some PDF extractors separate the decimal point of a hyphenated model identifier."""
    if VERSION_END.search(line) and VERSION_REST.match(tail):
        rest=evidence.sentences(tail)[0]
        if len(rest.split())<=35 and rest.endswith((".","!","?")) and not re.search(r"[{}|=<>]",rest):
            return line+" "+rest
    return line


def safe(text):
    return not re.search(r"[\u0400-\u04ff]",text) and bool(
        usable(text) or (PAIR.search(text) and usable(text.replace(" .","."))))


def add_context(picks,i,text):
    """Only use complete, adjacent source sentences. Never consume the lead-in to an equation."""
    lines=evidence.sentences(text)
    for picked in list(picks[i]):
        tail=text[text.index(picked)+len(picked):].lstrip()
        merged=complete_version(picked,tail)
        if merged!=picked and merged in text:
            picks[i].remove(picked)
            picks[i].add(merged)
    for j,t in enumerate(lines):
        if not any(t in line for line in picks[i]):
            continue
        if j and DEPENDENT.match(t) and safe(lines[j-1]) and not DEPENDENT.match(lines[j-1]):
            picks[i].add(lines[j-1])
        if j+1<len(lines):
            nxt=lines[j+1]
            if (safe(nxt) and ((MATRIX.search(t) and PAIR.search(nxt)) or
                    re.match(r"^(?:However,|But |Yet |In contrast,|This means |The second )",nxt))):
                picks[i].add(nxt)


def compose(notes,paras,original,paper):
    blocks=[b for b in notes["coverage"]["blocks"] if b["kind"]=="body"]
    picks=defaultdict(set)
    required=set()
    for section in notes["sections"]:
        for s in section["sentences"]:
            i,t=s["extract"],s["text"]
            if t not in paras[i]["text"]:
                raise ValueError("Özet alıntısı kaynakla eşleşmiyor.")
            picks[i].add(t)
            required.add((i,t))
    # Preserve the narrative opening and the strongest body passages from retrieval.
    for g in original:
        for s in g["items"]:
            picks[s["src"]].add(s["text"])
    for b in blocks:
        if not paper:
            continue
        for i in b["ids"]:
            text=paras[i]["text"]
            lines=evidence.sentences(text)
            if any(DIVISOR.search(t) for t in lines):
                for j,t in enumerate(lines):
                    hit=DIVISOR.search(t)
                    if (hit and j and hit[1] in re.findall(r"\w+",lines[j-1])
                            and safe(lines[j-1]) and usable(t.replace("√",""))):
                        picks[i].update([lines[j-1],t])
            for j,t in enumerate(lines[:-1]):
                if MATRIX.search(t) and PAIR.search(lines[j+1]) and safe(t) and safe(lines[j+1]):
                    picks[i].update([t,lines[j+1]])
        if END.search(b["title"]) and not any(picks[i] for i in b["ids"]):
            first=next(((i,t) for i in b["ids"] for t in evidence.sentences(paras[i]["text"])
                        if safe(t) and not DEPENDENT.match(t)),None)
            if first:
                picks[first[0]].add(first[1])
    for i in list(picks):
        add_context(picks,i,paras[i]["text"])
    # Longer verbatim excerpts may already contain one or more of the short selections.
    groups=[]
    covered=set()
    names={i:b["title"] for b in blocks for i in b["ids"]}
    for i in sorted(picks):
        raw=paras[i]["text"]
        for text in sorted(picks[i],key=lambda t:(raw.index(t),-len(t))):
            if any(text in other and text!=other for other in picks[i]):
                continue
            title=names.get(i,notes["title"])
            role="summary"
            if title.lower()=="abstract":
                role="focus"
            elif END.search(title):
                role="closing"
            if not groups or groups[-1]["title"]!=title or (
                    sum(len(s["text"].split()) for s in groups[-1]["items"])+len(text.split())>125):
                label=title if paper else "Pasaj "+str(len(groups)+1)
                if role=="focus":
                    label="Konu" if not groups else "Bulgular"
                elif role=="closing":
                    label="Sonuç"
                elif paper:
                    label=re.sub(r"^\d+(?:\.\d+)*\.?\s+","",label)
                    if label.isupper():
                        label=label.capitalize()
                groups.append(dict(title=title,role=role,label=label,items=[]))
            item=dict(text=text,src=i,offset=raw.index(text),section=title,flow=True,expanded=True)
            covered.update((j,t) for j,t in required if j==i and t in text)
            groups[-1]["items"].append(item)
    if covered!=required:
        raise ValueError("Özetin bir bölümü seslendirme planında eksik.")
    if paper:
        groups.sort(key=lambda g:g["role"]=="closing")
    return groups


def check(plan,notes):
    rows=[s for g in plan["groups"] for s in g["items"]]
    expected=[s for group in notes["sections"] for s in group["sentences"]]
    if not expected or any(not any(s["src"]==ref["extract"] and ref["text"] in s["text"] for s in rows)
                           for ref in expected):
        raise ValueError("Özetin tüm cümleleri seslendirilmemiş.")
    for a,b in zip(rows,rows[1:]+[None]):
        if not (MATRIX.search(a["text"]) or VERSION_END.search(a["text"])):
            continue
        raw=plan["contexts"][str(a["src"])]["text"]
        tail=raw[a["offset"]+len(a["text"]):].strip()
        if complete_version(a["text"],tail)!=a["text"]:
            raise ValueError("Model sürümü ondalık işaretinde kesildi.")
        follow=next(iter(evidence.sentences(tail)),None)
        if follow and PAIR.search(follow) and (not b or a["src"]!=b["src"] or follow not in b["text"]):
            raise ValueError("Matris açıklamasının devamı eksik.")
    return len(expected)


def speech(parts,words,item):
    """Map pronunciation changes back to original display words, retaining every source quote."""
    text=item["text"]
    from textprep import spoken_form
    for i,w in enumerate(words):
        count=re.fullmatch(r"(\d+(?:\.\d+)?)(M|K)([.,]?)",w)
        if count and i+1<len(words) and re.match(r"^(?:documents|sentences|parameters|tokens|examples|questions|pairs)\b",words[i+1],re.I):
            parts[i]=spoken_form(count[1])+(" million" if count[2]=="M" else " thousand")+count[3]
        if w=="√" and i+1<len(words):
            parts[i]="the square root of"
            if words[i+1]=="1" and i+2<len(words) and item.get("reciprocal"):
                parts[i]="one over the square root of"
                parts[i+1]=""
        if ((i and words[i-1]=="√" and w!="1") or (i>=2 and words[i-2:i]==["√","1"]) or
                (i and words[i-1]=="dimension" and re.fullmatch("[a-z]{2}[.,]?",w))):
            parts[i]=" ".join(w.strip(".,").upper())+w[len(w.rstrip(".,")):]
        if re.fullmatch(r"[A-Z][.,]?",w) and re.search(r"\b(?:matrix|matrices|vector|vectors|tensor|tensors)\b",text):
            parts[i]={"Q":"cue","K":"kay","V":"vee"}.get(w[0],w[0])+w[1:]
        if w=="." and i and i+1<len(words) and VERSION_END.search(words[i-1]+" .") and VERSION_REST.match(words[i+1]):
            name,major=words[i-1].rsplit("-",1)
            parts[i-1]=" ".join(name.upper())+" "+spoken_form(major)
            parts[i]="point"
            suffix=words[i+1].split("-")
            parts[i+1]=" ".join(" ".join(spoken_form(d) for d in t) if t.isdigit() else t for t in suffix)
            if i+2<len(words) and suffix[-1].isdigit() and re.fullmatch(r"\d{3},?",words[i+2]):
                parts[i+2]=" ".join(spoken_form(d) for d in words[i+2].strip(","))+("," if words[i+2].endswith(",") else "")
        elif w=="." and i:
            parts[i-1]=parts[i-1].rstrip(".")+"."
            parts[i]=""
        if w=="from" and words[i+1:i+2]==["with"]:
            parts[i]=""
        if w=="similar" and words[i+1:]==["to."] and i and words[i-1].endswith(","):
            parts[i-1]=parts[i-1].rstrip(",")+"."
            parts[i:]=["",""]
        if w.startswith("§") and not parts[i].lower().startswith("section "):
            parts[i]="section "+parts[i].lstrip("§")
        if words[i:i+3]==["This","means","is"]:
            parts[i+1]="means it"
        if i==1 and re.match(r"^[A-Z][a-z]+ [a-z-]+ The [a-z]",text):
            parts[i]+="."
        if w in item.get("repairs",{}):
            parts[i]=item.get("repairs",{}).get(w,parts[i])
        if "→" in w:
            parts[i]=" to ".join(spoken_form(t) for t in w.split("→"))
    if len(words)>6 and words[0:2]==words[4:6] and words[2:4]==["We","create"] and ") is " in text:
        parts[:4]=[""]*4
    # Skip parenthetical bibliographies, never numerical study conditions.
    for citation in REFS.finditer(text):
        if re.search(r"(?:^|\s)[\d.]+%|(?:result|test|compared|experiment|score|using)\b",citation[0],re.I):
            continue
        if not re.match(r"\([A-Z][\w'-]+ et al\.",citation[0]) or not text[:citation.start()].endswith(" "):
            continue
        first=len(text[:citation.start()].split())
        last=first+len(citation[0].split())-1
        if first==0 or last>=len(words):
            continue
        parts[first-1]+=words[last].partition(")")[2]
        for j in range(first,last+1):
            parts[j]=""
    return parts


def readings(groups,paras):
    vocabulary=set(re.findall(r"\b[a-z]{6,}\b"," ".join(p["text"] for p in paras).lower()))
    divisors={m[1] for p in paras for m in DIVISOR.finditer(p["text"])}
    for g in groups:
        for s in g["items"]:
            m=re.search(r"√ 1 ([a-zA-Z]{1,4})\b",s["text"])
            if m and m[1] in divisors:
                s["reciprocal"]=True
            words=s["text"].split()
            for j,word in enumerate(words):
                if re.fullmatch("[a-z]{3,}lli",word) and j+1<len(words):
                    other=words[j+1]
                    combined=word[:-3]+other
                    if (re.fullmatch("[a-z]{1,3}",other)
                            and combined in vocabulary and words.count(other)==1):
                        s.setdefault("repairs",{}).update({word:combined,other:""})
                bad=re.fullmatch(r"([a-z]{3,})\d+;([a-z]+)",word)
                if bad:
                    options=[bad[1]+bad[2][j:] for j in range(len(bad[2])-4) if bad[1]+bad[2][j:] in vocabulary]
                    if len(options)==1:
                        s.setdefault("repairs",{})[word]=options[0]
