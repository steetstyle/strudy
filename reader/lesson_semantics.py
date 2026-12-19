"""Offline, contrastive second opinion on scene types and source-bound icons."""
import re
from functools import lru_cache
from local_summary import Ranker,BI

# Class descriptions are embedding inputs only, never rendered as content.
LAYOUTS={
 'sequence':'a sequence of intermediate reasoning steps or a multi-stage process',
 'comparison':'comparison between two methods, differences, better or worse performance',
 'measurement':'quantitative measurements, size, accuracy score, percentage or benchmark results',
 'condition':'a necessary condition, exception, limitation, failure, uncertainty or negative result',
 'definition':'definition of a concept, introduction or description of a method',
 'cause':'explanation of a cause, a consequence or resulting effect',
 'matrix':'matrix operations, vectors, attention, linear projection',
 'network':'connections and relationships between components of a network',
 'range':'a numerical range between a lower and an upper bound',
 'cycle':'feedback loop, repeated iteration, checking, revision and self-correction'}
SYMBOLS={
 'net':'neural network language model architecture', 'fan':'distribution over many parallel alternatives',
 'pages':'documents passages corpus collection datasets retrieved articles',
 'lens':'search, verification and analysis of evidence','loop':'feedback, revision, iterative training',
 'question':'question prompt problem task','alert':'error mistake limitation failure hallucination',
 'path':'reasoning steps method algorithm process','blocks':'vectors layers representations tokens',
 'bubble':'answer generation completion output response','choice':'multiple choice evaluation correctness',
 'meter':'score measured accuracy performance efficiency','chips':'hardware devices processors memory computing',
 'split':'tokenization segmentation split','text':'language words input text and translation'}
REQUIRE={
 'measurement':r'\d|percent|score|accuracy|performance|metric|measure|benchmark',
 'range':r'between \d|from \d.*to \d',
 'matrix':r'\b(?:matri(?:x|ces)|attention|vectors?|tensors?|head[s]?|linear projection|embedding[s]?)\b',
 'cause':r'because|therefore|result[s]? in|due to|leads? to|caus|consequently|as a result',
 'cycle':r'iterati|correct|repeat|feedback|loop|revis',
 'condition':r'\b(?:if|unless|not|only|cannot|however|without|except|limit\w*|fail\w*|may|but)\b',
 'sequence':r'step|stage|chain|sequence|first|then|follow|process|algorithm|pipeline|transform|layer|procedure|generate',
}
@lru_cache(maxsize=1)
def encoder():
    model=Ranker()
    return model,model.encode(list(LAYOUTS.values())),model.encode(list(SYMBOLS.values()))

def classify(rows):
    model,types,icons=encoder()
    phrases=[]
    for row in rows:
        text=row['text']
        spans_=row['emphasis']
        for i in range(2):
            if i<len(spans_):
                a,b=spans_[i]
                phrases.append(' '.join(text.split()[max(a-1,0):b+1]))
            else:phrases.append(text)
    embeddings=model.encode([r['text'] for r in rows])
    picks=model.encode(phrases)@icons.T
    out=[]
    for i,r in enumerate(rows):
        logits=embeddings[i]@types.T
        scores={k:float(s) for k,s in zip(LAYOUTS,logits) if k not in REQUIRE or re.search(REQUIRE[k],r['text'],re.I)}
        best=max(scores,key=scores.get)
        original=r['design']
        prev=original['layout']
        reason=[]
        if prev not in scores or scores[best]-scores[prev]>.13:reason.append('layout')
        new=dict(original,layout=best)
        for j,side in enumerate(('left','right')):
            values=picks[2*i+j]
            chosen=list(SYMBOLS)[int(values.argmax())]
            if values.max()-values[list(SYMBOLS).index(original[side])]>.14:reason.append('symbol')
            new[side]=chosen
        if original['left']==original['right'] and new['left']!=new['right']:reason.append('symbol')
        if len(r['emphasis'])<2 and not (best=='measurement' and re.search(r'\d',r['text'])):reason.append('fragment')
        out.append(dict(issues=sorted(set(reason)),choice=new,model=BI))
    return out


NEGATION=re.compile(r'\b(?:without|no|not|never|cannot|unless|except)\b',re.I)

def refocus(row,required=None):
    """Use the encoder to find complementary source phrases in reading order."""
    import numpy as np
    model,_,_=encoder()
    words=row['text'].split()
    count=len(words)
    if count<4:return
    # Prefer syntactic breaks over splitting a quantity from its unit.
    def breaks(i):
        if not 0<i<count:return 2
        if re.search(r'[,;:.]$',words[i-1]):return 2
        if words[i].lower() in {'the','in','for','by','and','to','from','with','that','which','as','but','if','without'}:return 1
        return 0
    candidates=[]
    for i in range(count-1):
        for j in range(i+2,min(count,i+7)+1):
            if re.search(r'\d$',words[j-1]) and j<count and words[j][0].isalpha():continue
            if i and words[i-1].lower() in {'not','without','no','only','never','except','unless'}:continue
            candidates.append((i,j))
    if not candidates:return
    strings=[' '.join(words[i:j]) for i,j in candidates]
    vec=model.encode([row['text'],*strings])
    quality=vec[1:]@vec[0]+np.array([.065*(breaks(i)+breaks(j)) for i,j in candidates])
    if required is not None:
        quality+=np.array([2.0 if i<=required<j and j>=min(count,required+3) else 0.0 for i,j in candidates])
    order=np.argsort(-quality)[:32]
    options=[]
    for f in order:
        for g in order:
            i,j=candidates[f]
            l,r=candidates[g]
            if j>l:continue
            merit=quality[f]+quality[g]-.25*float(vec[f+1]@vec[g+1])+.14*(r-i)/count
            options.append((merit,i,j,l,r))
    if options:
        _,i,j,l,r=max(options)
        row['emphasis']=[(i,j),(l,r)]
        row['design'].update(subject=' '.join(words[i:j]),detail=' '.join(words[l:r]))


def refine(plan,prior):
    """Align symbols to the final words. Only revisit flagged scenes."""
    from lesson_storyboard import arrange
    selected=[]
    for row,old,status in zip(plan['rows'],prior['rows'],prior['review']['rows'],strict=True):
        if row['text']!=old['text']:raise ValueError('Narration changed')
        row['emphasis']=old['emphasis']
        arrange(row,dict(old['design']))
        if status['after']['flags']:
            refocus(row)
            selected.append(row)
    if selected:
        for row,result in zip(selected,classify(selected),strict=True):
            arrange(row,result['choice'])

def protect(plan,prior):
    """Constrain the encoder to keep a negative qualifier in the focal diagram."""
    from lesson_storyboard import arrange
    changed=[]
    for row,old in zip(plan['rows'],prior['rows'],strict=True):
        if row['text']!=old['text']:raise ValueError('Source changed')
        row['emphasis']=old['emphasis']
        arrange(row,dict(old['design']))
        words=row['text'].split()
        match=NEGATION.search(row['text'])
        if not match:continue
        pos=len(row['text'][:match.start()].split())
        if any(a<=pos<b for a,b in row['emphasis']) and row['pattern'] not in ('range','measurement'):continue
        refocus(row,pos)
        if not any(a<=pos<b for a,b in row['emphasis']):
            raise ValueError('Missing qualifier')
        changed.append(row)
    if changed:
        for row,advice in zip(changed,classify(changed),strict=True):
            arrange(row,advice['choice'])
    for row in plan['rows']:
        bind_numbered_claims(row)


def bind_numbered_claims(row):
    """Rank a source phrase for each explicit list item. Preserve order and scope."""
    words=row['text'].split()
    marks=[i for i,w in enumerate(words) if re.fullmatch(r'\(\d+\)',w)]
    if not 3<=len(marks)<=4 or any(words[i]!=f'({n})' for n,i in enumerate(marks,1)):return
    model,_,_=encoder()
    anchors=[]
    for l,r in zip(marks,marks[1:]+[len(words)]):
        if r-l<3:return
        length=min(8,r-l-1)
        scope=[i for i in range(l+1,r) if NEGATION.search(words[i]) or words[i].lower() in ('less','could','may','might','only')]
        runs=[(i,i+length) for i in range(l+1,r-length+1) if all(i<=x<i+length for x in scope)]
        if not runs:return
        embs=model.encode([' '.join(words[l+1:r])]+[' '.join(words[i:j]) for i,j in runs])
        anchors.append(runs[int((embs[1:]@embs[0]).argmax())])
    row.update(enumerated=marks,emphasis=anchors,kind='guide_list')
    row['design']['layout']='sequence'
    row['pattern']='sequence'
    row['signals']=marks[1:]
