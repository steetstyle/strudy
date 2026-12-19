"""Render source-anchored concept maps or expressions with a spoken word clock."""
import re
from PIL import ImageDraw
from lesson_diagrams import centered,box,line,glyph,TEXT,MINT,GOLD,BLUE,LINE,MUTED,INK,SURFACE
from lesson_graph import locate,proposal
from lesson_relations import progress
from lesson_motion import FPS
from lesson_semantics import SYMBOLS,encoder


def mathematical(words):
    # Keep the complete expression on one board instead of splitting at operators.
    op=next((k for k,w in enumerate(words) if w in ('=','≈','≥','≤','≠','∝','·','×') or
             re.match(r'^[A-ZΘΩ]\(',w)),None)
    if not op or op+1>=len(words):
        return None
    boundary=op if words[op] not in ('·','×') else op-1
    if not boundary or len(' '.join(words[boundary:]))>78:
        return None
    return ((0,boundary),(boundary,len(words)))


def concepts(row,identity):
    words=row['words']
    candidates=proposal(row['text'],identity).get('entities',[])
    ranges=[]
    for phrase in candidates:
        span=locate(words,phrase) if isinstance(phrase,str) else None
        if span and len(' '.join(words[slice(*span)]))<=38 and not any(
                a<span[1] and b>span[0] for a,b in ranges):
            ranges.append(span)
    if not ranges:
        return []
    chosen=sorted(ranges)[:3]
    labels=[' '.join(words[a:b]).strip('.,:; ') for a,b in chosen]
    model,_,icons=encoder()
    return [dict(label=label,tick=round(row['times'][a]*FPS),span=[a,b],
                 icon=list(SYMBOLS)[int((icons@v).argmax())])
            for label,(a,b),v in zip(labels,chosen,model.encode(labels),strict=True)]


def draw(im,row,tick):
    d=ImageDraw.Draw(im)
    g=row['graph']
    nodes=g['anchors']
    mode=g['geometry']
    parts=g['parts']
    if mode.startswith('formula'):
        first,last=parts
        p=progress(row,tick,last)
        light=mode in ('formula_card','formula_paper')
        stack=mode in ('formula_paper','formula_flow')
        if stack:
            box(d,360,418,642,419,TEXT if light else SURFACE,25)
        fg=INK if stack and light else TEXT
        centered(d,first['label'],360,306,590,150,44,fg)
        line(d,(360,390),(360,449),p,BLUE)
        if not stack:
            box(d,360,526,638,152,TEXT if light else SURFACE,22)
        if p:
            centered(d,last['label'],360,518,600,120,57,INK if light else GOLD)
        if nodes and len(nodes)<=3 and not stack:
            w=620/len(nodes)
            for j,node in enumerate(nodes):
                x=50+w*(j+.5)
                if tick>=node['tick']:
                    glyph(d,node['icon'],x,413,MINT)
        if p:
            line(d,(74,593),(646,593),p,MINT)
        return
    # Keep anchor positions stable. The active concept changes at its own cue.
    left=mode in ('rail','cards')
    paper=mode in ('cards','strip')
    active=max((j for j,n in enumerate(nodes) if n['tick']<=tick),default=-1)
    for j,n in enumerate(nodes):
        w,h=(202,440/len(nodes)) if left else (648/len(nodes),126)
        x,y=(141,419+(j-(len(nodes)-1)/2)*h) if left else (360+(j-(len(nodes)-1)/2)*w,266)
        p=progress(row,tick,n)
        color=(MINT,GOLD,BLUE)[j]
        if paper:
            box(d,x,y,w-10,h-12,color if j==active else SURFACE,15)
        if j<=active:
            fg=INK if j==active and paper else color
            if h>=117:
                glyph(d,n['icon'],x,y-h*.24,fg)
            centered(d,n['label'],x,y+h*.15,w-23,h*.52,31,fg)
            if p:
                line(d,(x-w/2+16,y+h/2-10),(x+w/2-16,y+h/2-10),p,LINE if paper else color,5)
    w,x,upper,lower=(418,461,193,650) if left else (635,360,338,650)
    h=(lower-upper)/len(parts)
    for j,n in enumerate(parts):
        if tick<n['tick']:
            continue
        y=upper+(j+.5)*h
        active=j+1==len(parts) or tick<parts[j+1]['tick']
        color=GOLD if j==g['focus'] else MINT
        if active:
            box(d,x,y,w,h-5,SURFACE,13)
        centered(d,n['label'],x,y,w-21,h-13,34,TEXT if active else MUTED)
        line(d,(x-w/2+11,y+h/2-5),(x+w/2-11,y+h/2-5),progress(row,tick,n),color,3)
