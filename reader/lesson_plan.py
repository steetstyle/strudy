"""Bind each visual cue to a spoken word. Never use model prose as evidence."""
import re
from lesson import batches, director

# Explanatory diagrams are activated by the concepts in the *current sentence*,
# never by document id, a page number, or a generated fact.
def illustration(text):
    s = text.lower()
    if (re.search(r'\b\d+(?:\.\d+)?%',s) and re.search('accuracy|score|proportion|percent|achieve|reported',s)
            and not re.search('outperform|better|worse|higher|lower|increase by|decrease by|off from|relative|difference|improvement of',s)):
        return 'percent'
    if 'dot products' in s and 'softmax' in s and 'square root' in s:
        return 'weights'
    if 'queries' in s and 'matrix q' in s:
        return 'queries'
    if 'keys and values' in s and 'matrices' in s:
        return 'memory'
    if 'query' in s and 'key-value' in s and 'output' in s:
        return 'attention'
    if 'queries and keys' in s and 'dimension' in s:
        return 'width'
    if 'decoder' in s and ('up to and including' in s or 'prevent leftward' in s):
        return 'mask'
    if 'encoder' in s and 'decoder' in s and ('attend' in s or 'attention' in s):
        if 'previous decoder' in s or 'output of the encoder' in s:
            return 'cross'
    if 'self-attention' in s and 'constant number' in s and 'recurrent' in s:
        return 'distance'
    if 'all positions' in s and 'attend' in s or 'different positions of a single sequence' in s:
        return 'all'
    if 'linearly project' in s and 'queries' in s or 'different representation subspaces' in s:
        return 'heads'
    if 'linear transformations' in s and 'relu' in s:
        return 'relu'
    if 'residual connection' in s and 'normalization' in s or 'layernorm(' in s:
        return 'residual'
    if 'positional encodings' in s and 'summed' in s:
        return 'position'
    if 'increasing the learning rate' in s and 'inverse square root' in s:
        return 'rate'
    if 'roots' in s and 'affixes' in s:
        return 'roots'
    if 'chain' in s and ('intermediate' in s or 'reasoning steps' in s):
        return 'reasoning'
    if 'retriev' in s and 'generat' in s and ('document' in s or 'passage' in s):
        return 'retrieve'
    if 'self-correction' in s and 'feedback' in s and 'without' in s:
        return 'revision'
    if 'hallucinat' in s and 'snowball' in s and not re.search('prevent|mitigat|reduce|avoid|correct|%',s):
        return 'snowball'
    if 'latency' in s and 'throughput' in s:
        return 'inference'
    return None


def normalize(w):
    return w.strip('.,;:()[]?!“”"').lower()


def spans(text, cue):
    """Align the longest exact run per suggestion, preserving source order."""
    words = text.split()
    norm = list(map(normalize,words))
    found = []
    for key in ('subject','detail'):
        target = list(map(normalize,cue[key].split()))
        options = []
        for i,w in enumerate(norm):
            if not w or any(a<=i<b for a,b in found):
                continue
            for j,v in enumerate(target):
                if w!=v:
                    continue
                n=1
                while (i+n<len(norm) and j+n<len(target) and norm[i+n]==target[j+n]
                       and not any(a<=i+n<b for a,b in found)):
                    n+=1
                if n>=2 or len(w)>=5 or any(c.isdigit() for c in w):
                    options.append((n,-i))
        if options:
            n,a=max(options)
            found.append((-a,-a+n))
    return sorted(found)


def split_rows(words):
    # Adjacent, exhaustive clauses. Prefer actual punctuation or connectives.
    cuts=[0]
    while len(words)-cuts[-1]>12:
        start=cuts[-1]
        def score(i):
            return (4*int(words[i-1].endswith((',',';',':','.')))+
                    2*int(words[i].lower() in ('but','and','which','where','with','because','that','while','to','as','on','for','in'))-
                    abs(i-start-9)*.26)
        cuts.append(max(range(start+5,min(start+14,len(words)-2)),key=score))
    return list(zip(cuts,cuts[1:]+[len(words)]))


def measurements(words):
    return [k for k,w in enumerate(words) if re.fullmatch(r'[\d,.]+(?:%|[mbkx])?',normalize(w))
            and re.search(r'\d',w) and not re.fullmatch(r'(19|20)\d\d',normalize(w))
            and (not k or normalize(words[k-1]) not in ('table','figure','section','appendix','fig'))]


def build(record,repairs=None):
    from lesson_english import MIXED,needs_translation
    from lesson_director import direct
    from lesson_storyboard import arrange
    decisions=iter(direct(record,repairs))
    sections=[]
    rows=[]
    for group_i,offset,title,quotes in batches(record):
        if not offset:
            question=''
            sections.append(dict(label=title,question=question,start=record['groups'][group_i]['items'][0]['s']))
        for i,(text,cue) in enumerate(zip(quotes,director(title,quotes),strict=True)):
            item=record['groups'][group_i]['items'][offset+i]
            words=text.split()
            times=item['times']
            if len(words)!=len(times) or not words:
                raise ValueError('Missing alignment')
            if needs_translation(text) or MIXED.search(title):raise ValueError('Language check failed')
            choice=next(decisions)
            emphasis=spans(text,choice)
            old=spans(text,cue)
            def quality(v):
                return (len(v),sum(min(b-a,5) for a,b in v))
            if quality(old)>quality(emphasis) and not (repairs and repairs[len(rows)]['flags'] and len(emphasis)==2):
                emphasis=old
            emphasis=[(a,min(b,a+7)) for a,b in emphasis]
            if not sections[-1]['question'] and emphasis:
                sections[-1]['question']=' '.join(words[slice(*emphasis[0])])
            metrics=measurements(words)
            rows.append(dict(text=text,start=item['s'],end=item['e'],times=times,src=item['src'],
                             section=group_i,emphasis=emphasis,metrics=metrics,role=cue['role'],
                             clauses=split_rows(words),page=record['contexts'][str(item['src'])]['parts'][0]['page']+1))
            arrange(rows[-1],choice)
    if len(rows)!=sum(len(g['items']) for g in record['groups']):
        raise ValueError('Incomplete lesson')
    return dict(title=record['title'],fingerprint=record['fingerprint'],sections=sections,rows=rows,
                duration=record['duration'],audio=record['audio'])
