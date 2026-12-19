"""Offline direction of source-bound diagrams. No generated prose or document overrides."""
from __future__ import annotations

from html import unescape
import re
from common import PROJECT, read_json
from lesson import ROOT
from lesson_video import timing
from lesson_shapes import FRAMES, ACTIONS, action, DENIAL

VERSION = 1
FPS = 50


def connectivity(text):
    """Compile a locally selected attention diagram into an explicit edge set."""
    if re.search(r'up to and including|previous positions|causal mask|subsequent positions',text,re.I):
        return 'causal'
    if re.search(r'neighbou?rhood|sliding window|local attention',text,re.I):
        return 'local'
    return 'full'


def is_mechanism(text,layout):
    # Mentions of a method in a result, comparison or dataset list are not
    # instructions to demonstrate it. Prefer grounded source phrases there.
    if layout in ('measurement','comparison','range','condition'):
        return False
    return not re.search(r'\b(?:accuracy|performance|benchmarks?|baselines?|datasets?|'
                         r'outperform\w*|participants?|experiments?|higher|lower|better|worse)\b',text,re.I)

# Eligibility is deliberately narrower than similarity. The local ranker chooses
# between applicable operations and scores excerpt candidates against each cue.
OPERATIONS = {
    'per_token': (r'\bdifferent (?:latent )?document\b(?=.*\beach (?:target )?token\b)', 'each target token can use a different document'),
    'per_sequence': (r'\bsame document\b(?=.*\beach (?:target )?token\b)', 'each target token uses the same retrieved document'),
    'pack': (r'\bmatri(?:x|ces)\b(?=.*\bqueries\b)|\bqueries\b(?=.*\bmatrix Q\b)', 'pack query vectors together into a query matrix Q'),
    'segment': (r'\b(?:tokeniz\w*|segment\w*|affixes|morphemes?)\b','segment words into subword tokens or morphemes'),
    'cascade': (r'\bsnowball\w*','a hallucination or error propagates through later steps'),
    'gather': (r'\ball[- ]gather\b', 'all-gather distributes copies of each shard to all devices'),
    'scatter': (r'\breduce[- ]scatter\b', 'reduce-scatter reduces partial results and partitions the output'),
    'shared': (r'\bmulti[- ]?query\b', 'multiple query heads share a single set of keys and values'),
    'attention': (r'\b(?:self[- ]attention|scaled dot[- ]product attention|attention weights|attention function)\b',
                  'attention connects queries to keys and values across positions'),
    'retrieve': (r'\bretriev\w*|\bRAG(?:-Token|-Sequence)?\b', 'retrieval selects relevant documents from a collection'),
    'reason': (r'\bchain[- ]of[- ]thought\b|\breasoning steps\b|\bCoT\b', 'chain of thought reasoning through intermediate steps'),
    'feedback': (r'\bself[- ]correct\w*|\bself[- ]refin\w*|\bfeedback\b', 'iterative feedback and self-correction'),
    'generate': (r'\bauto[- ]?regressive\w*|\bnext[- ]token\b|\btoken[- ]by[- ]token\b',
                 'autoregressive decoding generates the next token from the prefix'),
}
NUMBER = re.compile(r'(?:[<>≈~±+-]?\d+(?:[.,]\d+)*(?:%|[×x]|ms|[KMGTB]+|[KMGT]B|s|[-‑]\w+)?)')
BOUNDARY = set('the a an our their its we this that these those it in on at of to by and or with is are be as for from which than into such where while when'.split())


def clock(value):
    h, m, s = value.split(':')
    return 3600*int(h) + 60*int(m) + float(s)


def align(info, source, vtt):
    """Reject stale captions, translations and word clocks before spending GPU/CPU time."""
    items = [x for group in source['groups'] for x in group['items']]
    cues = iter(vtt.strip().split('\n\n')[1:])
    out = []
    for r, x in zip(info['rows'], items, strict=True):
        words = r['text'].split()
        if (r['text'] != (x.get('wording') or x['text']) or len(words) != len(x['times'])
                or r['src'] != x['src'] or (r['start'], r['end']) != (x['s'], x['e'])):
            raise ValueError('Narration changed')
        times = timing(dict(r, times=x['times']))
        beats, i, last = [], 0, r['start']
        while i < len(words):
            stamp, line = next(cues, '\n').split('\n', 1)
            start, end = map(clock, stamp.split(' --> '))
            phrase = unescape(line).split()
            j = i + len(phrase)
            if (not phrase or words[i:j] != phrase or abs(last-start) > .002 or end <= start
                    or abs((times[i] if i else r['start'])-start) > .002):
                raise ValueError('Caption or timing mismatch')
            beats.append((i, j, round(start*FPS)))
            i, last = j, end
        if abs(last-r['end']) > .002:
            raise ValueError('Missing final cue')
        out.append(dict(r, words=words, times=times, beats=beats))
    if next(cues, None):
        raise ValueError('Unexpected cues')
    return out


def clean(w):
    return w.strip('.,:;()[]“”"')


def candidates(row, a, b):
    words = row['words']
    spans = {(l, h) for l, h in row['emphasis'] if a <= l < h <= b and clean(words[l]).lower() not in BOUNDARY}
    for i in range(a, b):
        if clean(words[i]).lower() in BOUNDARY:
            continue
        for j in (min(i+3,b), min(i+5,b)):
            if (j-i >= 2 and clean(words[j-1]).lower() not in BOUNDARY
                    and not any(w.endswith((',',':',';')) for w in words[i:j-1])):
                spans.add((i,j))
    return sorted(spans) or [(a,b)]


def metrics(words):
    for i,w in enumerate(words):
        v = clean(w)
        if (NUMBER.fullmatch(v) and not re.fullmatch(r'(?:19|20)\d\d',v)
                and not w.startswith(('(', '[')) and not (i and clean(words[i-1]).lower()
                in {'fig','figure','section','table','equation','appendix','algorithm','page'})):
            yield i


def direct(rows):
    from lesson_semantics import encoder, SYMBOLS
    model, _, icons = encoder()
    labels = list(SYMBOLS)
    containers = model.encode(list(FRAMES.values()))
    actions = model.encode(list(ACTIONS.values()))
    scores = model.encode([r['text'] for r in rows]) @ model.encode([x[1] for x in OPERATIONS.values()]).T
    options, phrases = [], {}
    for row, logits in zip(rows, scores):
        text, words = row['text'], row['words']
        allowed = {k:float(v) for (k,(pattern,_)),v in zip(OPERATIONS.items(), logits)
                   if re.search(pattern,text,re.I)}
        style = row['design']['layout']
        row['metrics'] = list(metrics(words))
        row['style'] = style
        if not is_mechanism(text,style):
            for key in ('retrieve','segment','reason','feedback','cascade','generate'):
                allowed.pop(key,None)
        if 'per_token' in allowed or 'per_sequence' in allowed:
            allowed.pop('retrieve',None)
        if 'pack' in allowed and re.search(r'packed|matrix Q\b',text,re.I):
            allowed = {'pack':1.0}
        else:
            allowed.pop('pack',None)
        if 'scatter' in allowed and 'gather' in allowed:
            allowed = {}
        if 'shared' in allowed and not re.search(r'\b(?:shar\w*|single|keys?|values?)\b',text,re.I):
            del allowed['shared']
        if row['metrics'] and style in ('measurement','range'):
            allowed = {}
        if DENIAL.search(text):
            allowed = {k:v for k,v in allowed.items() if k in ('scatter','gather') and re.search(r'sum|replicat',text,re.I)}
        if allowed:
            best = max(allowed,key=allowed.get)
            if allowed[best] > .22:
                row['style'] = best
                hit = re.search(OPERATIONS[best][0],text,re.I)
                row['term'] = hit.group()
                if best=='attention':
                    row['connections'] = connectivity(text)
                row['trigger'] = len(text[:hit.start()].split())
                if best == 'pack':
                    row['trigger'] = next((i for i,w in enumerate(words) if 'pack' in w.lower()),row['trigger'])
        if row['style'] in ('measurement','range') and not row['metrics']:
            row['style'] = 'definition'
        row['nodes'] = []
        for a,b,t in row['beats']:
            spans = candidates(row,a,b)
            for l,h in spans+[(a,b)]:
                phrase = ' '.join(words[l:h])
                phrases.setdefault(phrase,len(phrases))
            options.append((row, a,b,t,spans))
    vectors = model.encode(list(phrases))
    for row,a,b,t,spans in options:
        words = row['words']
        def embedding(span):
            return vectors[phrases[' '.join(words[slice(*span)])]]
        cue = embedding((a,b))
        def rank(p):
            return float(embedding(p) @ cue) + .13*(list(p) in row['emphasis']) - .035*abs(p[1]-p[0]-4)
        l,h = max(spans,key=rank)
        label = ' '.join(words[l:h]).strip('.,:; ')
        concept = embedding((l,h))
        mode, verb = action(' '.join(words[a:b]),actions @ cue)
        if DENIAL.search(row['text']) and mode not in ('block','contrast'):
            mode,verb = 'focus',None
        anchor = a+len(' '.join(words[a:b])[:verb.start()].split()) if verb else l
        form = list(FRAMES)[int((containers @ concept).argmax())]
        row['nodes'].append(dict(span=[l,h],label=label,icon=labels[int((icons @ concept).argmax())],
                                 frame=form,action=mode,anchor=anchor,cue=t,
                                 tick=max(t,round(row['times'][anchor]*FPS))))
    return rows


def plan(doc,info):
    from lesson_english import source
    s = source(doc)
    if s['fingerprint'] != info['fingerprint'] or info['language'] != 'en':
        raise ValueError('Stale lesson or non-English narration')
    vtt = (PROJECT/info['captions'].lstrip('/')).read_text(encoding='utf-8')
    return direct(align(info,s,vtt))
