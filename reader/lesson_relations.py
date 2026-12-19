"""Compile spoken relations into animations with persistent objects and timed roles.

The local model proposes entity and predicate spans. Geometry is independent of
the topic. No coordinates, source identifiers or prose are requested from the model.
"""
from __future__ import annotations
from copy import deepcopy
from itertools import combinations
import math
import re
from lesson_motion import FPS
from lesson_graph import locate,proposal
from lesson_shapes import DENIAL,FRAMES
from lesson_semantics import SYMBOLS,encoder
from lesson_diagrams import (MINT,GOLD,BLUE,LINE,SURFACE,MUTED,
                             centered,line,box,dot,symbol,glyph)

# Relation titles are embedding prompts only. A numerical bound is not an equality.
INTENTS = {
    'bound':'a specified tolerance or difference relative to a reference value',
    'alias':'one process or concept is known by alternative names or equivalent terms',
    'membership':'a whole contains components or includes examples',
    'alternatives':'two choices or methods compared side by side',
    'condition':'a condition or limitation applies to a statement',
    'association':'related concepts in one observation'
}
BOUNDS = re.compile(r'\b(?:within|up to|at most|at least|less than|more than|under|over|below|above)\s+[+-]?\d+(?:\.\d+)?(?:%|×|[a-z]+)?(?!\w)',re.I)
NAMES = re.compile(r'\b(?:known as|called|named|referred to as|denoted by|defined as|also termed)\b',re.I)
CYCLE = re.compile(r'\b(?:loop|cycle|cyclic|recurring|repeated|iteration|iterative|feedback)\b',re.I)
QUALIFIER = re.compile(r'\b(?:if|when|only|provided|despite|although|unless|however|but|even though)\b',re.I)
SHAPES = ('orbit','bridge','spine','focus')
QUESTION = re.compile(r'\?|\b(?:more or less|greater or less|whether|how many|how much)\b',re.I)
OPEN_RANGE = re.compile(r'\b(?:more or less|greater or less|higher or lower|above or below|less or more|lower or higher)(?: than)?\b',re.I)


def phrasing(words,obj):
    """Group complete speech by local-model spans. Never infer the answer to a question."""
    n = len(words)
    if n<4 or n>32:
        return
    spans = set()
    phrases = list(obj.get('entities',[]))+[obj.get('relation','')]
    for quote in phrases:
        if not isinstance(quote,str):
            continue
        # Longer quotes can guide boundaries, but are never copied into a label.
        terms = quote.split()
        if len(terms)>6:
            start = locate(words,' '.join(terms[:5]))
            if start and start[0]+len(terms)<=n:
                spans.add((start[0],start[0]+len(terms)))
        elif pair:=locate(words,quote):
            spans.add(pair)
    if not spans:
        return
    protected = [scope(words,m) for m in re.finditer(
        r'\b(?:(?:more or less|greater or less|more|less) than \S+|at (?:most|least) \S+|(?:not|no|only|without) \S+)', ' '.join(words),re.I)]
    def score(k):
        prev = words[k-1].lower()
        reward = 2*any(k==a or k==b for a,b in spans)
        reward += 3*prev.endswith((',',':',';'))
        reward += 2*bool(re.match(r'^(?:that\b|when\b|which\b|who\b|if\b|but\b|whereas\b|although\b|however\b|and\b|or\b|\()',words[k],re.I))
        reward -= 6*(prev in ('the','a','an','and','or','to','of','in','as','at','for','is','was'))
        reward -= 3*any(a<k<b and b-a<=8 for a,b in spans)
        return reward
    eligible = [k for k in range(2,n-1) if not any(a<k<b for a,b in protected)]
    costs = {k:score(k) for k in eligible}
    choices = []
    for count in range(2,5):
        for split in combinations(eligible,count-1):
            indices = (0,*split,n)
            pairs = list(zip(indices,indices[1:]))
            if all(2<=b-a<=9 for a,b in pairs):
                value = sum(costs[k]-2 for k in split)-sum(abs(b-a-5)*.45 for a,b in pairs)
                choices.append((value,pairs))
    if choices:
        return 'context',[('clause',a,b) for a,b in max(choices)[1]]


def scope(words,match):
    text = ' '.join(words)
    return len(text[:match.start()].split()),len(text[:match.end()].split())


def paired(words,slots):
    """Only align two pairs when an explicit contrast separates complete clauses."""
    if len(slots)!=4 or not all(role=='clause' for role,_,_ in slots):
        return False
    middle = slots[2][1]
    return (words[middle-1].endswith((',', ';')) and
            bool(re.match(r'^(?:unlike|compared with|in contrast to|whereas)\b',' '.join(words),re.I)
                 or re.match(r'^(?:whereas|but|while|however)\b',words[middle],re.I)))


def roles(row,obj):
    """Return the complete relation, including the reference and qualifiers."""
    words = row['words']
    text = ' '.join(words)
    stop = next((i for i,w in enumerate(words) if re.match(r'^\((?:appendix|fig\.?|table|section)$',w,re.I)),len(words))
    raw = sorted({p for q in obj.get('entities',[]) if isinstance(q,str) and (p:=locate(words,q))})
    relation = locate(words,obj.get('relation',''))
    bound = BOUNDS.search(text)
    named = NAMES.search(text)
    comparison = OPEN_RANGE.search(text)
    if comparison and QUESTION.search(text) and not DENIAL.search(text):
        a,b = scope(words,comparison)
        ends = [y for x,y in raw if x==b]
        if 0<a and ends and max(ends)<=stop:
            c = max(ends)
            parts = [('subject',0,a),('predicate',a,b),('reference',b,c)]
            if c<stop:
                parts.append(('clause',c,stop))
            return 'open_range',parts
    if QUESTION.search(text) or (bound and bound.start()==0):
        return phrasing(words,obj)
    if named and (re.search(r'\bnamed\b',text,re.I) or ',' in text[named.end():]):
        return phrasing(words,obj)
    active = re.search(r'\b(?:we|they|I)\s+(?:call|name|refer to)\b',text,re.I)
    if active and not DENIAL.search(text) and len(raw)>=2:
        l,h = scope(words,active)
        a,b = raw[-2]
        if h<=a<b<=raw[-1][0]<stop:
            return 'definition',[('predicate',l,h),('subject',h,b),('name',b,stop)]
    if bound and not DENIAL.search(text):
        l,h = scope(words,bound)
        if not 0<l<h<=stop:
            return
        anchor = relation[0] if relation and relation[0]<l and relation[1]>=h else l
        subjects = [p for p in raw if p[1]<=anchor]
        if not subjects:
            return
        start = subjects[0][0]
        # Keep the last complete subject, including adjacent modifiers.
        if subjects[-1][1]-start>6:
            start = next((i+1 for i in reversed(range(start,subjects[-1][0]))
                          if words[i].endswith((',',':',';'))),subjects[-1][0])
        slots = [('subject',start,subjects[-1][1]),('predicate',l,h)]
        if h<stop:
            slots.append(('reference',h,stop))
        return 'bound',slots
    if named and not DENIAL.search(text):
        l,h = scope(words,named)
        subjects = [p for p in raw if p[1]<=l]
        if not subjects or h>=stop:
            return
        # An embedded relative clause can change the referent of "called".
        gap = ' '.join(words[subjects[-1][1]:l])
        if re.search(r'\b(?:what|which|whom|who|where|that|why)\b',gap,re.I):
            return phrasing(words,obj)
        slots = [('subject',*subjects[-1]),('predicate',l,h),('name',h,stop)]
        return 'alias',slots
    if not raw:
        return
    allowed = ['association']
    if re.search(r'\b(?:include\w*|compris\w*|consist\w*|contains?)\b',text,re.I):
        allowed.append('membership')
    if re.search(r'\b(?:whereas|compared|unlike|versus|alternatives?|either)\b',text,re.I):
        allowed.append('alternatives')
    if DENIAL.search(text) or QUALIFIER.search(text):
        allowed = ['condition']
    model,_,_ = encoder()
    v = model.encode([text]+[INTENTS[k] for k in allowed])
    role = allowed[int((v[1:]@v[0]).argmax())]
    slots = []
    for a,b in raw:
        if (not slots or a>=slots[-1][2]) and b<=stop:
            slots.append(('subject' if not slots else 'member',a,b))
    if len(slots)<2:
        return
    # A qualification needs both clauses, including the limiting words. Use
    # entity starts as breakpoints unless punctuation already separates them.
    if role=='condition':
        cuts = [0]+[i+1 for i,w in enumerate(words[:stop-1]) if w.endswith((',', ';'))]+[stop]
        if len(cuts)==2:
            cuts.insert(1,slots[1][1])
        if 3<=len(cuts)<=5 and max(b-a for a,b in zip(cuts,cuts[1:]))<=9:
            return role,[('clause',a,b) for a,b in zip(cuts,cuts[1:])]
        cuts = [0]+[s[1] for s in slots[1:4]]+[stop]
        return role,[('clause',a,b) for a,b in zip(cuts,cuts[1:])]
    if relation and len(slots)<4:
        a,b = relation
        if slots[0][2]<=a<b<=slots[-1][1] and all(b<=x or a>=y for _,x,y in slots):
            slots.append(('predicate',a,b))
            slots.sort(key=lambda s:s[1])
    return role,slots[:4]


def programs(row,identity,*,context=False):
    if row['graph'].get('core'):
        return []
    obj = proposal(row['text'],identity)
    spec = phrasing(row['words'],obj) if context else roles(row,obj)
    if not spec or any(b-a>9 for _,a,b in spec[1]):
        spec = phrasing(row['words'],obj)
        if not spec:
            return []
    intent,slots = spec
    if intent in ('association','membership') and not locate(row['words'],obj.get('relation','')):
        intent,slots = phrasing(row['words'],obj) or spec
    names = [' '.join(row['words'][a:b]).strip('.,:; ') for _,a,b in slots]
    if not all(names):
        return []
    model,_,icons = encoder()
    embeddings = model.encode(names)
    forms = model.encode(list(FRAMES.values()))
    parts = []
    for i,(role,a,b) in enumerate(slots):
        v = embeddings[i]
        parts.append(dict(role=role,span=[a,b],tick=round(row['times'][a]*FPS),label=names[i],
                          frame=list(FRAMES)[int((forms@v).argmax())],
                          icon=list(SYMBOLS)[int((icons@v).argmax())]))
    cyclic = bool(CYCLE.search(names[0])) and intent=='alias'
    choices = []
    shapes = ('scale','spine') if intent=='open_range' else SHAPES
    if paired(row['words'],slots):
        shapes = ('columns','rows')
    for shape in shapes:
        if intent not in ('bound','alias','definition') and shape in ('orbit','focus'):
            continue
        if intent not in ('bound','alias','definition') and shape=='bridge':
            shape = 'bands' if intent=='context' else 'branches'
        candidate = deepcopy(row)
        candidate['graph'] = dict(parts=deepcopy(parts),structure=intent,revision=7,core=False,
                                  geometry=shape,cyclic=cyclic,relation=locate(row['words'],obj.get('relation','')))
        choices.append(candidate)
    return choices


def progress(row,t,part):
    # Short final phrases still need a visible settled frame before the cut.
    left = part['tick']
    length = max(1,min(54,round(row['end']*FPS)-1-left))
    p = max(0,min(1,(t-left)/length))
    return p*p*(3-2*p)


def trace(d,x,y,r,p,c):
    d.ellipse((x-r,y-r,x+r,y+r),outline=LINE,width=7)
    if p<=0:
        return
    angle = -90+350*p
    d.arc((x-r,y-r,x+r,y+r),-90,angle,c,8)
    a = math.radians(angle)
    u,v = x+r*math.cos(a),y+r*math.sin(a)
    d.polygon([(u-10*math.sin(a),v+10*math.cos(a)),
               (u+12*math.cos(a)+10*math.sin(a),v+12*math.sin(a)-10*math.cos(a)),
               (u-12*math.cos(a)+10*math.sin(a),v-12*math.sin(a)-10*math.cos(a))],c)


def bracket(d,x,y,w,h,p,c):
    # A pair of bounds, without a quantitative axis or an implied measured score.
    for side in (-1,1):
        u=x+side*(w/2+35*(1-p))
        d.line([(u-side*24,y-h/2),(u,y-h/2),(u,y+h/2),(u-side*24,y+h/2)],c,6)


def draw(d,row,t):
    g = row['graph']
    kind,mode = g['structure'],g['geometry']
    nodes = g['parts']
    colors = (MINT,GOLD,BLUE,MINT)
    def label(i,x,y,w,h,size):
        c = colors[i] if t>=nodes[i]['tick'] else MUTED
        centered(d,nodes[i]['label'],x,y,w,h,size,c)
    def p(i):
        return progress(row,t,nodes[i])
    midpoint = kind=='bound'
    if mode.startswith('panel_'):
        # Quoted evidence panels. Accent length encodes elapsed speech only.
        pair = mode=='panel_pair'
        count = len(nodes)
        width = 308 if pair else 622
        height = 450/(count//2 if pair else count)
        for i,n in enumerate(nodes):
            x = 197+326*(i//(count//2)) if pair else 360
            y = 195+height*((i%(count//2) if pair else i)+.5)
            c = colors[i] if t>=n['tick'] else MUTED
            box(d,x,y,width,height-13,SURFACE,20,c if t>=n['tick'] else LINE)
            if mode=='panel_stack':
                glyph(d,n['icon'],112,y,c)
                label(i,409,y-4,482,height-37,40)
            else:
                label(i,x,y-4,width-30,height-40,49 if not pair else 36)
            box(d,x,y+height/2-14,8+(width-72)*p(i),8,c,4)
        return
    if mode in ('columns','rows'):
        # Both alternatives remain visible while the local word clock
        # highlights the subject and its own evidence as a unit.
        for side,color in enumerate((MINT,BLUE)):
            i = 2*side
            if mode=='columns':
                x,y,w,h = 196+328*side,420,312,428
                top,base = y-128,y+74
                heights = (126,226)
            else:
                x,y,w,h = 360,305+230*side,636,211
                top,base = y-53,y+43
                heights = (75,96)
            box(d,x,y,w,h,SURFACE,18,LINE)
            for j,(cy,room) in enumerate(zip((top,base),heights)):
                node = nodes[i+j]
                centered(d,node['label'],x,cy,w-32,room,36 if not j else 32,
                         color if t>=node['tick'] else MUTED)
            bar = top+heights[0]/2+10
            line(d,(x-w/2+24,bar),(x+w/2-24,bar),p(i),color)
            box(d,x,y+h/2-8,8+(w-54)*p(i+1),6,color,3)
        return
    if mode=='scale':
        # Illuminate both directions equally. No point on the scale is an answer.
        label(0,360,243,600,93,43)
        label(1,360,340,610,86,38)
        for sign in (-1,1):
            line(d,(360,415),(360+sign*260,415),p(1),GOLD,6)
        dot(d,360,415,7+10*p(2),BLUE)
        label(2,360,503,615,105,54)
        if len(nodes)>3:
            label(3,360,606,610,84,34)
        return
    if mode=='bands':
        height = 453/len(nodes)
        for i,n in enumerate(nodes):
            y = 420+(i-(len(nodes)-1)/2)*height
            c = colors[i] if t>=n['tick'] else MUTED
            box(d,360,y,620,height-12,SURFACE,18)
            box(d,68,y,6,8+(height-40)*p(i),c,3)
            glyph(d,n['icon'],128,y,c)
            label(i,411,y,460,height-28,36)
        return
    if mode=='branches':
        # Branches denote a common context, never a causal chain. The
        # predicate, when supplied, stays on the shared part of the path.
        root = 1 if nodes[1]['role']=='predicate' else 0
        label(0,360,249,608,110,42)
        if root:
            label(1,360,348,606,67,32)
        count = len(nodes)-1-root
        start = 386 if root else 320
        for j in range(count):
            i = j+1+root
            x = 360+(j-(count-1)/2)*(628/count)
            c = colors[i] if t>=nodes[i]['tick'] else MUTED
            if kind=='condition':
                bracket(d,x,529,582/count,202,p(i),c)
            else:
                line(d,(360,start),(x,399),p(i),c)
                dot(d,x,399,8,c)
            label(i,x,529,531/count,182,39)
        return
    if mode=='spine' or kind not in ('bound','alias','definition'):
        height = 426/len(nodes)
        for i,n in enumerate(nodes):
            y = 419+(i-(len(nodes)-1)/2)*height
            if i:
                line(d,(120,y-height+47),(120,y-47),p(i),colors[i])
            if g['cyclic'] and not i:
                trace(d,120,y,42,p(i),MINT)
            elif midpoint and i==1:
                bracket(d,120,y,57,64,p(i),GOLD)
            else:
                glyph(d,n['icon'],120,y,colors[i] if p(i) else MUTED)
            label(i,418,y,470,height-14,43 if i==1 else 35)
            if kind=='definition' or n['role']=='clause':
                box(d,418,y+height/2-6,8+420*p(i),6,colors[i],3)
        return
    if mode=='bridge':
        label(0,360,245,620,101,40)
        line(d,(360,306),(360,354),p(1),MINT)
        if g['cyclic']:
            trace(d,360,417,65,p(0),MINT)
        if midpoint:
            bracket(d,360,417,485,122,p(1),GOLD)
        label(1,360,417,112 if g['cyclic'] else 440,104,28 if g['cyclic'] else 56)
        if len(nodes)>2:
            line(d,(360,484),(360,525),p(2),BLUE)
            label(2,360,586,616,111,49)
            if kind=='definition':
                box(d,360,651,10+480*p(2),8,BLUE,3)
        return
    if mode=='orbit':
        if midpoint:
            label(0,360,252,610,109,37)
            bracket(d,360,416,522,154,p(1),GOLD)
            label(1,360,416,470,131,69)
        else:
            if g['cyclic']:
                trace(d,360,353,126,p(0),MINT)
            else:
                symbol(d,360,288,nodes[0],MINT)
            label(0,360,358 if g['cyclic'] else 402,211 if g['cyclic'] else 600,80,49)
            label(1,360,531,571,58,30)
        if len(nodes)>2:
            label(2,360,586 if midpoint else 606,621,107 if midpoint else 86,47)
            box(d,360,651,10+380*p(2),5,BLUE,2)
        return
    if g['cyclic']:
        trace(d,166,415,112,p(0),MINT)
        label(0,166,415,190,128,49)
    else:
        label(0,358,265,607,128,39)
    if g['cyclic']:
        label(1,476,315,319,75,32)
        line(d,(289,414),(614,414),p(1),GOLD)
        label(2,472,518,334,160,46)
    else:
        box(d,360,408,596,123,SURFACE,26,LINE)
        label(1,360,405,552,112,61)
        box(d,360,468,10+511*p(1),7,GOLD,3)
        if len(nodes)>2:
            label(2,360,562,590,145,40)
