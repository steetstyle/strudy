"""Extend a short listening plan with contiguous, source-anchored evidence from the body."""
import re
from dataclasses import replace
import numpy as np

import evidence
from passages import spans, follows, DEPENDENT, OUTCOME, STUDY, BOUND

COMPARE = re.compile(r"\b(?:compar\w*|contrast\w*|baseline\w*|outperform\w*|underperform\w*|"
                     r"whereas|better than|worse than|as well as|relative to|difference between)\b", re.I)
CONDITION = re.compile(r"\b(?:same|equivalent|matched|equal|without|only|unless|when|if|despite|"
                       r"restricted|under|instead|although|except|while|even|but|however)\b", re.I)
LIMIT = re.compile(r"\b(?:limitations?|limited|fails? to|failure|drawbacks?|unlikely|not necessarily|"
                   r"may not|unclear|cannot|do not|does not|did not|inconsistent|drawback|caution)\b", re.I)
EXAMPLE = re.compile(r"\b(?:example|instance|experiment\w*|stud(?:y|ies)|participants|imagine|"
                     r"suppose|consider|asked|observed|demonstrated|measured|researchers)\b", re.I)
UNRESOLVED = re.compile(r"^(?:Indeed|Instead|In other words|Of course|For this|Another|Again|"
                        r"As we|As a consequence|More specifically|First,|Second,|Finally,|"
                        r"On the contrary|By contrast|The reason|In both|One of these|Therefore|In fact|"
                        r"That is|The only distinction|Besides|Despite these|After all|At the same time|"
                        r"Because of this|Despite this|As discussed|The figure|All three|Discussion We|"
                        r"For other|In line with these|Other intuitions|As in the|In the second)\b", re.I)
LOOKBACK = re.compile(r"\b(?:these two|the above|of this(?=,)|these cases|this variant|"
                      r"this (?:example|description|study|finding|result|experiment|section|situation))\b",re.I)
DEBRIS = re.compile(r"\b(?:Fig|Tab|Sec|Eq|i\.e|e\.g)\.|(?<!et al\. )\([12]\d{3}[a-z]?\)|"
                    r"\b(?:table|figure|appendix|section)\s+(?:[a-z]\b|\d)|"
                    r"\b(?:in this (?:paper|section) we will|as discussed|as mentioned|as described above)\b|"
                    r"\b[a-z]{4,}\d+\b|[†‡∈≈↔∗∥≥≤±∝∇·]|(?:\w\s+){2}\d\s+\d\s+\d", re.I)
HEADING = re.compile(r"^(?:[A-Z]{2,}:|[A-Z][\w–-]*(?: [\w–-]+){0,5} (?:This dataset|Models are|We |Our ))")
CORRUPT = re.compile(r"[•*ˆ\u0400-\u04ff]|[A-Za-z]+-\d[\d-]*\s+\d|\b[A-Z]{2} [A-Z]{5,}\b")
CITATION = re.compile(r"\bet al\.(?= \((?:19|20)\d\d[a-z]?\))")
EXPANSIONS = {
    "withAmos":"with Amos", "weightstationary":"weight stationary",
    "NisbettBorgida":"Nisbett Borgida", "TurkishTokenizer":"Turkish Tokenizer",
    "FasterTransformer":"Faster Transformer", "PaLM-540B":"palm five hundred forty billion",
    "selfcorrection":"self-correction", "TR-MTEB":"T R M T E B", "TR-MMLU":"T R M M L U",
    "MGSM":"M G S M", "CSQA":"C S Q A", "GSM8K":"G S M, eight K", "CoT":"C O T",
    "GPQA":"G P Q A", "LLM":"L L M", "LLMs":"L L Ms", "WMT":"W M T",
    "PoT":"P O T", "NLP":"N L P", "NLG":"N L G", "MSMARCO":"M S Marco",
    "EN-COT":"E N, C O T", "NATIVE-COT":"native C O T", "XLM-R":"X L M R",
    "APIs":"A P Is", "IQA":"I Q A", "MFU":"M F U", "TPU":"T P U",
    "GRE":"G R E", "QA":"Q A", "HotpotQA":"Hotpot Q A", "StrategyQA":"Strategy Q A",
    "onesided":"one-sided", "RoBERTa":"Roberta", "2D":"two dimensional",
}


def pronunciation(word):
    from textprep import spoken_form
    interval=re.fullmatch(r"(\d+(?:\.\d+)?)[–-](\d+(?:\.\d+)?)%([.,;:]?)",word)
    if interval:
        return spoken_form(interval[1])+" to "+spoken_form(interval[2])+" percent"+interval[3]
    model=re.fullmatch(r"([(\"]?)LLaVA-LLaMA-(\d+)-(\d+)B([.,;:)\"]*)",word)
    if model:
        return (model[1]+"L L A V A, llama "+spoken_form(model[2])+", "+
                spoken_form(model[3])+" billion"+model[4])
    match = re.fullmatch(r'([("“]*)([\w-]+)([.,:;!?")”]*)',word)
    if match and match[2] in EXPANSIONS:
        return match[1]+EXPANSIONS[match[2]]+match[3]
    return None


PAPER = [
    ("design","Uygulama","How did the authors test their hypothesis?"),
    ("comparison","Karşılaştırma","Compared to which baseline, under what conditions and with what result?"),
    ("finding","Ek bulgular","What specific evidence supports the main result?"),
    ("limit","Koşullar","What are the limitations, failures or exceptions?")
]
BOOK = [
    ("case","Örnek","What example or observation illustrates this idea?"),
    ("contrast","Ayrım","What is the explanation, consequence or surprising contrast?")
]


def windows(pool, paras, occupied):
    """A window must read verbatim in one paragraph, including all intervening sentences."""
    for i, first in enumerate(pool):
        if (first.abstract or first.source in occupied or DEPENDENT.match(first.text)
                or UNRESOLVED.match(first.text) or HEADING.match(first.text) or LOOKBACK.search(first.text)):
            continue
        words = citations = 0
        for j in range(i, min(i+4, len(pool))):
            p = pool[j]
            words += p.words
            citations += len(CITATION.findall(p.text))
            if (words > 110 or citations>1 or CORRUPT.search(p.text) or HEADING.match(p.text)
                    or DEBRIS.search(p.text) or
                    (j > i and not follows(pool[j-1], p, paras))):
                break
            if j > i and words >= 27:
                yield list(range(i, j+1))


def weight(role, text, section):
    outcome = bool(OUTCOME.search(text))
    comparison = bool(COMPARE.search(text))
    condition = bool(CONDITION.search(text))
    number = bool(re.search(r"\d+(?:[.,]\d+)?(?:%|×|[BM]\b| (?:participants|samples|examples|"
                            r"tasks|hours|datasets|models|questions|tokens|responses|BLEU)\b)",text,re.I))
    if role=="design":
        if STUDY.search(text) and not re.search(r"future|limit|conclusion|discussion",section,re.I) and re.search(
                r"\b(?:we|consists? of|experiments? (?:use|include))\b",text,re.I):
            return .18*number + .20*bool(re.search(r"experim|method|data|evaluat|setup",section,re.I))
    elif role=="comparison":
        if comparison and (condition or outcome):
            return .32*condition + .17*number + .18*outcome + .23*bool(re.search(
                r"\b(?:matched|same number|equivalent|baseline|equal|underperform\w*)\b",text,re.I))
    elif role=="finding":
        if outcome and not re.search(r"training data|related work",section,re.I):
            return .32*number + .15*condition + .22*bool(re.search(r"result|experim|analys|evaluat",section,re.I))
    elif role=="limit":
        if LIMIT.search(text) and not re.search(r"\b(?:future work|future research)\b",text,re.I) and not re.search("introduction",section,re.I):
            return .34*bool(re.search(r"limitation|discussion",section,re.I)) + .16*bool(BOUND.search(text))
    elif role=="case":
        if EXAMPLE.search(text):
            return .12*condition + .08*number
    elif role=="contrast":
        if condition or comparison or LIMIT.search(text):
            return .14*comparison + .12*bool(LIMIT.search(text))
    return None


def body_spans(paras, blocks):
    # Keep a complete author/year citation inside a sentence. Offsets stay
    # identical and every selected character is restored from the raw paragraph.
    masked = [dict(p,text=CITATION.sub("et al,",p["text"])) for p in paras]
    for p in spans(masked,blocks):
        text = paras[p.source]["text"][p.start:p.start+len(p.text)]
        yield replace(p,text=text)


def extend(title, paras, blocks, paper, model, original):
    base = [dict(role=g["role"], label=g["label"], items=[
        {key:s[key] for key in ("src","offset","text","section","flow","expanded","repairs","reciprocal")
         if key in s} for s in g["items"]])
        for g in original]
    used = [s for g in base for s in g["items"]]
    pool = list(body_spans(paras,blocks))
    candidates = list(windows(pool,paras,{s["src"] for s in used}))
    if not candidates:
        return base
    roles = PAPER if paper else BOOK
    vec = model.encode([p.text for p in pool]+[s["text"] for s in used]+[title]+[r[2] for r in roles])
    selected = list(range(len(pool),len(pool)+len(used)))
    title_vec = vec[len(pool)+len(used)]
    centre = vec[:len(pool)].mean(0)
    centre /= max(float(np.linalg.norm(centre)),1e-6)
    central = vec[:len(pool)] @ (.65*centre+.35*title_vec)
    similarity = vec[:len(pool)] @ vec[selected].T
    pending = []
    for n,(role,label,query) in enumerate(roles):
        options = {}
        relevance = vec[:len(pool)] @ vec[n-len(roles)]
        for ids in candidates:
            p = pool[ids[0]]
            if similarity[ids].max() > .85:
                continue
            text = " ".join(pool[i].text for i in ids)
            bonus = weight(role,text,p.section)
            if bonus is None:
                continue
            score = (bonus + float(central[ids].mean()) + .4*float(relevance[ids].mean())
                     + .16*(p.start==0) + .07*(len(ids)>=3) + .06*paras[p.source]["text"].endswith(text)
                     - .32*bool(re.search(r"\b(?:introduction|conclusions?)\b",p.section,re.I))
                     - .002*max(0,len(text.split())-85))
            if p.source not in options or score > options[p.source][0]:
                options[p.source] = score,ids,text
        for score,ids,text in sorted(options.values(), reverse=True)[:8]:
            pending.append((role, label, query, score, ids, text))
    ranks = model.scores([(title+" "+q,text) for _,_,q,_,_,text in pending]) if pending else []
    extra = []
    taken = set()
    added = []
    # Prefer the narrower comparison and caveat slots before general results.
    for role in (["comparison","limit","design","finding"] if paper else ["case","contrast"]):
        choices = []
        for (tag,label,q,score,ids,text),cross in zip(pending,ranks):
            p = pool[ids[0]]
            if (tag!=role or p.block in taken or
                    (added and (vec[ids] @ vec[added].T).max()>.80)):
                continue
            choices.append((score+.28*np.tanh(cross/5),ids,label))
        if not choices:
            continue
        _,ids,label = max(choices)
        taken.add(pool[ids[0]].block)
        added.extend(ids)
        extra.append(dict(role=role,label=label,extra=True,items=[
            dict(src=pool[i].source,offset=pool[i].start,section=pool[i].section,text=pool[i].text,expanded=True)
            for i in ids]))
    if paper:
        return sorted(base+extra,key=lambda g:(g["role"]=="closing",g["items"][0]["src"]))
    result = sorted(base+extra,key=lambda g:g["items"][0]["src"])
    for n,g in enumerate(result,1):
        g["label"] = f"Pasaj {n}" + (" · "+g["label"] if g.get("extra") else "")
    return result


def validate(plan,short):
    """Require identical base passages and contiguous new quotes from different paragraphs."""
    def key(g):
        return tuple((s["src"],s["offset"],s["text"]) for s in g["items"])
    original = sorted(key(g) for g in short["groups"])
    reused = sorted(key(g) for g in plan["groups"] if not g.get("extra"))
    if plan["base"] != short["fingerprint"] or original != reused:
        raise ValueError("Kısa ve ayrıntılı dinleme sürümleri eşleşmiyor.")
    used = {i for group in original for i,_,_ in group}
    for group in plan["groups"]:
        if not group.get("extra"):
            continue
        items = group["items"]
        src = items[0]["src"]
        if src in used or len(items)<2 or any(s["src"]!=src for s in items):
            raise ValueError("Ek pasajın kaynağı geçersiz.")
        used.add(src)
        text = plan["contexts"][str(src)]["text"]
        if any(a["offset"]+len(a["text"])>=b["offset"] or
               text[a["offset"]+len(a["text"]):b["offset"]].strip()
               for a,b in zip(items,items[1:])):
            raise ValueError("Ek pasajda atlanan metin var.")
