"""Independent media checks. Positive VLM opinions cannot overrule missing evidence."""
import re
from collections import Counter
from math import log

TEXT_ONLY={'clauses','quantity','pair'}
WORDS=set("the an a was is been can are this we were by it as for with from on or to at than then that into do its our and in of their has have not be all they which some may model models".split())


def tokens(text):
    return set(re.findall(r"[a-z]{3,}",text.lower()))-WORDS


def score(rows,sound,vision,critic):
    if not (len(rows)==len(vision['rows'])==len(sound['rows'])==len(critic)):
        raise ValueError('Incomplete review')
    utterances=[tokens(r['heard']) for r in sound['rows']]
    freq=Counter(w for s in utterances for w in s)
    def weight(words):
        return sum(1+log((len(rows)+1)/(freq[w]+1)) for w in words)
    checks=[]
    for i,(r,asr,frames,vlm) in enumerate(zip(rows,sound['rows'],vision['rows'],critic,strict=True)):
        if not frames:raise ValueError('Missing decoded scene')
        observed=tokens(' '.join(f['label'] for f in frames))
        def recall(j):
            return weight(observed&utterances[j])/max(1,weight(utterances[j]))
        own=recall(i)
        alt=max((recall(j) for j in range(max(0,i-2),min(len(rows),i+3)) if i!=j),default=0)
        clip=max(f['clip'] for f in frames)
        margin=max(f['margin'] for f in frames)
        flags=[]
        if asr['flags']:flags.append('audio')
        if min(f['contrast'] for f in frames)<10:flags.append('blank')
        if abs(r['start']-frames[0]['t'])>.031 or any(f['t']>r['end']+.15 for f in frames):
            flags.append('timing')
        if vlm['verdict']!='explains':
            flags.append(vlm['verdict'])
        # A diagram may communicate a relation without copying the spoken words.
        if own<.18 and margin<-.012 and clip<.26:
            flags.append('weak_link')
        if own+.20<alt and margin<0:
            flags.append('neighbor')
        if r['kind'] in TEXT_ONLY:
            flags.append('excerpt')
        # A guarded statement cannot be rephrased by dropping the negation.
        if r.get('kind','').startswith('guide_') and r['kind']!='guide_detail' and len(utterances[i])>=5 and own<.3:
            flags.append('missing_words')
        checks.append(dict(flags=flags,frames=len(frames),cue=vlm['at'],verdict=vlm['verdict'],
                           visual=vlm['visual'],recall=round(own,3),neighbor=round(alt,3),
                           similarity=clip,margin=margin,cer=asr['cer']))
    return checks
