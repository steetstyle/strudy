"""Local source spans become timed evidence cards with a stable, shared scale when applicable."""
from functools import lru_cache
from PIL import ImageDraw
from lesson_diagrams import TEXT,MINT,GOLD,BLUE,LINE,MUTED,INK,SURFACE,box,font
from lesson_relations import progress
from lesson_motion import FPS
from lesson_quantity_map import VALUE


@lru_cache(maxsize=2048)
def spoken(label):
    from textprep import _number
    return VALUE.sub(lambda m:_number(m[0]).replace(' percent',' per cent'),label)


def measured_label(label,design,recap):
    """Keep reference years in digits while a comparison is being explained."""
    style=design.get('notation')
    if style:
        if recap and style in ('recap','dual'):
            return spoken(label)
        if style in ('dates','dual'):
            return VALUE.sub(lambda m:spoken(m[0]) if m[0].endswith('%') else m[0],label)
        return label
    return spoken(label) if design['reading'] else label


@lru_cache(maxsize=4096)
def fit(label,width,height,large):
    for size in range(large,17,-1):
        f=font(size)
        rows=[]
        for word in label.split():
            if rows and f.getlength(rows[-1]+' '+word)<=width:
                rows[-1]+=' '+word
            else:
                rows.append(word)
        if len(rows)*size*1.28>height:
            continue
        bounds=[f.getbbox(s,anchor='mm') for s in rows]
        if all(max(-a,c)<=width/2 and max(-b,d)<=size*.64 for a,b,c,d in bounds):
            return size,rows
    raise ValueError('Evidence would exceed its readable area')


def label(d,s,x,y,w,h,c,size):
    size,rows=fit(s,w,h,size)
    for j,line in enumerate(rows):
        d.text((x,y+(j-(len(rows)-1)/2)*size*1.28),line,font=font(size),fill=c,anchor='mm')


def opening(im,row,t):
    """Introduce the model's subject before the original scene builds its argument."""
    d=ImageDraw.Draw(im)
    intro=row['graph']['opening']
    head=intro['head']
    fg,bg=(INK,TEXT) if intro['light'] else (TEXT,SURFACE)
    stem=intro['stem']
    start=round(row['start']*FPS)
    p=min(1,max(0,(t-start)/max(1,intro['until']-start)))
    if head:
        label(d,head,360,258,620,125,MINT,48)
    cy,h=(488,282) if head else (420,416)
    box(d,360,cy,638,h,bg,24)
    label(d,stem,360,cy-12,580,h-76,fg,50)
    d.line((70,cy+h/2-28,70+580*p,cy+h/2-28),INK if intro['light'] else GOLD,7)


def context_windows(words,spans,anchors,model):
    """Rank nearby source spans. Avoid breaking an entity identified by the local writer."""
    options=[]
    for i,(a,b) in enumerate(spans):
        phrase=' '.join(words[a:b])
        for l in range(max(a-4,0),a+1):
            for r in range(b,min(b+5,len(words))+1):
                if any(x<l<y or x<r<y for x,y in [item['span'] for item in anchors]):
                    continue
                options.append((i,l,r,phrase,' '.join(words[l:r]).strip('.,:; ')))
    scores=model.scores([(p,s) for _,_,_,p,s in options]) if options else []
    selected=[]
    for i,(a,b) in enumerate(spans):
        candidates=[(v-.06*(r-l),l,r) for v,(j,l,r,p,s) in zip(scores,options,strict=True) if i==j]
        _,l,r=max(candidates,default=(0,a,b))
        selected.append([l,r])
    return selected


def detail(im,row,t):
    from lesson_diagrams import glyph
    d=ImageDraw.Draw(im)
    g=row['graph']
    parts=g['parts']
    mode=g['geometry']
    bright=mode in ('detail_paper','detail_gallery')
    palette=(MINT,GOLD,BLUE,MINT)
    index=max((j for j,p in enumerate(parts) if p['tick']<=t),default=0)
    recap=index==len(parts)-1 and t>=min(parts[-1]['tick']+42,round(row['end']*FPS)-36)
    if g.get('examples'):
        return examples(d,row,t,index,mode)
    if recap:
        for j,p in enumerate(parts):
            y=248+114*j
            box(d,360,y,648,106,TEXT if bright else SURFACE,13)
            glyph(d,p['icon'],87,y,INK if bright else palette[j])
            label(d,p['label'],400,y,530,97,INK if bright else TEXT,35)
        return
    for j,p in enumerate(parts):
        x=120+160*j
        if j:
            d.line((x-102,282,x-58,282),palette[j] if j<=index else LINE,6)
        fill=palette[j] if j==index else SURFACE
        d.ellipse((x-54,228,x+54,336),fill=fill)
        glyph(d,p['icon'],x,282,INK if j==index else palette[j] if j<index else MUTED)
    a,b=g['context'][index]
    if mode in ('detail_strip','detail_gallery'):
        a,b=parts[index]['span']
    text=' '.join(row['words'][a:b]).strip('.,:; ')
    box(d,360,498,638,262,TEXT if bright else SURFACE,20)
    label(d,text,360,487,584,204,INK if bright else TEXT,51)
    fraction=progress(row,t,parts[index])
    d.line((69,600,69+582*fraction,600),INK if bright else palette[index],7)


def examples(d,row,t,index,mode):
    """Present peers at the same level and connect them to their shared purpose."""
    g=row['graph']
    words=row['words']
    cuts=g['examples']
    paper=mode.endswith('_paper')
    fg,bg=(INK,TEXT) if paper else (TEXT,SURFACE)
    onset=round(row['times'][cuts[0]]*FPS)
    active=g['parts'][index]
    if t<onset:
        a,b=g['context'][index]
        line=' '.join(words[a:b]).strip('.,:; ')
        box(d,360,410,646,332,bg,24)
        label(d,line,360,398,595,262,fg,51 if 'column' not in mode else 39)
        w=603/len(g['parts'])
        for j,p in enumerate(g['parts']):
            box(d,58+(j+.5)*w,610,w-10,9,MINT if j<=index else LINE,4)
        d.line((69,549,69+582*progress(row,t,active),549),fg,6)
        return
    # The example marker has already been spoken. Keep the full parent clause
    # beneath the peers, without a trailing introductory fragment.
    end=cuts[0]-1
    if end and words[end-1].lower()=='for':
        end-=1
    parent=' '.join(words[:end]).strip('.,:; ')
    title=' '.join(words[cuts[0]:])
    count=len(cuts)-1
    if 'stack' in mode:
        box(d,360,285,646,174,bg,20)
        label(d,title,360,285,600,155,fg,48)
        d.line((360,372,360,372+48*progress(row,t,dict(tick=onset))),MINT,6)
    else:
        w=648/count
        for j,(a,b) in enumerate(zip(cuts,cuts[1:])):
            x=36+(j+.5)*w
            cue=round(row['times'][a]*FPS)
            color=(MINT,GOLD,BLUE)[j]
            part=' '.join(words[a:b]).strip('.,:; ')
            if part.lower().startswith('and '):
                part=part[4:]
            box(d,x,286,w-12,174,bg,18,color if t>=cue else LINE)
            label(d,part,x,286,w-32,151,fg,35)
            q=progress(row,t,dict(tick=cue))
            d.line((x,373,x+(360-x)*q,373+47*q),color,5)
    box(d,360,535,646,226,bg,20)
    label(d,parent,360,535,596,192,fg,38)


def draw(im,row,t):
    g=row['graph']
    d=ImageDraw.Draw(im)
    design=g['board']
    parts=g['parts']
    spec=g.get('comparison',{})
    palette=(MINT,GOLD,BLUE)
    active=max((j for j,p in enumerate(parts) if t>=p['tick']),default=0)
    end=round(row['end']*FPS)
    recap=t>=min(end-1,parts[-1]['tick']+45)
    focus=design['focus'] and not recap
    light=design['light']
    top=192
    if design['heading']:
        label(d,design['heading'],360,232,633,74,MINT,41)
        top=279
    if focus:
        # A separate rail keeps the current source span anchored to the full argument.
        width=622/len(parts)
        for j,p in enumerate(parts):
            box(d,49+(j+.5)*width,top+8,width-8,9,palette[j%3] if j<=active else LINE,4)
        top+=26
    fractions=spec.get('fractions',[])
    bars=fractions and spec['unit'] in ('percent','token count','three percentages')
    heights=[max(1,len(p['label']))**.55 for p in parts]
    y=top
    for j,p in enumerate(parts):
        if focus and j!=active:
            continue
        h=650-top if focus else (650-top)*(0.5/len(parts)+0.5*heights[j]/sum(heights))
        mid=y+h/2
        y+=h
        color=palette[j%3]
        revealed=j<=active or design['overview']
        if not revealed:
            box(d,360,mid,638,h-12,SURFACE,17)
            continue
        paper=light and (j==active or recap or design['overview'])
        fg=INK if paper else TEXT if j<=active else MUTED
        box(d,360,mid,642,h-10,TEXT if paper else SURFACE,17,color if j==active else None)
        pct=bool(bars and j<len(fractions))
        q=progress(row,t,p)
        if pct:
            cue=g['valueCues'][j]
            q=progress(row,t,dict(tick=cue))
        x=360
        width=593
        if pct and h>=124:
            x=277
            width=427
            if t>=cue:
                label(d,spec['labels'][j],577,mid-7,163,h-39,INK if paper else color,46)
        s=measured_label(p['label'],design,recap) if pct and h>=124 else p['label']
        label(d,s,x,mid-7,width,h-39,fg,48 if focus else 39)
        track=mid+h/2-19
        if pct:
            d.line((65,track,655,track),MUTED if paper else LINE,8)
            if q>0:
                d.line((65,track,65+590*fractions[j]*q,track),INK if paper else color,8)
        elif j<=active:
            # No quantitative encoding for examples, qualifications or bounds.
            d.line((54,mid-h*.31,54,mid-h*.31+h*.62*q),INK if paper else color,5)
