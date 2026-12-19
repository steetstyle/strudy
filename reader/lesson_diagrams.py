"""Compositional motion graphics driven by the local director's word clock."""
from bisect import bisect_right
import math
from PIL import Image, ImageDraw
from lesson_art import centered, font
from lesson_storyboard import glyph
from lesson_motion import FPS, clean

INK, SURFACE, LINE, TEXT = '#0c2029','#15333e','#30505a','#fff8ec'
MINT, GOLD, BLUE = '#78edc2','#ffbf7f','#90caff'
MUTED = '#b1cbd0'
COLORS = MINT, GOLD, BLUE
X = 158,360,562


def dot(d,x,y,r,c):
    d.ellipse((x-r,y-r,x+r,y+r),c)


def box(d,x,y,w,h,c,r=14,edge=None):
    d.rounded_rectangle((x-w/2,y-h/2,x+w/2,y+h/2),r,c,edge,3)


def line(d,a,b,p,color,width=5):
    u,v = (a[i]+p*(b[i]-a[i]) for i in (0,1))
    d.line((*a,*b),LINE,width)
    if p:
        d.line((*a,u,v),color,width)
        dot(d,u,v,width+2,color)


def symbol(d,x,y,node,c):
    kind = node['frame']
    if kind == 'ring':
        d.ellipse((x-62,y-62,x+62,y+62),SURFACE,c,3)
    elif kind in ('hexagon','diamond'):
        pts = ([(x-77,y),(x,y-71),(x+77,y),(x,y+71)] if kind=='diamond' else
               [(x+i,y+j) for i,j in ((-72,0),(-40,-61),(40,-61),(72,0),(40,61),(-40,61))])
        d.polygon(pts,SURFACE,c,3)
    elif kind == 'cylinder':
        box(d,x,y,124,124,SURFACE,23,c)
        d.arc((x-59,y-76,x+59,y-39),0,180,c,3)
        d.arc((x-59,y+25,x+59,y+52),0,180,c,3)
    else:
        if kind == 'chip':
            for i in range(-40,41,20):
                d.line((x+i,y-70,x+i,y+70),c,5)
                d.line((x-70,y+i,x+70,y+i),c,5)
        if kind == 'stack':
            for a in [14,7]:
                box(d,x+a,y-a,112,109,SURFACE,15,c)
        box(d,x,y,106 if kind=='page' else 116,132 if kind=='page' else 114,SURFACE,13,c)
    glyph(d,node['icon'],x,y,c)


def gesture(d,mode,p,x,y):
    # The verb describes the highlighted phrase. No inference of causality
    # between two neighbouring excerpts is needed to draw it.
    if mode in ('join','split'):
        t = p if mode=='split' else 1-p
        for i,c in zip((-1,0,1),COLORS):
            box(d,x+i*(33+53*t),y,29,37,c,6)
    elif mode=='loop':
        d.arc((x-50,y-24,x+50,y+24),-90,270,LINE,5)
        d.arc((x-50,y-24,x+50,y+24),-90,360*p-90,MINT,5)
        dot(d,x+50*math.sin(2*math.pi*p),y-24*math.cos(2*math.pi*p),8,GOLD)
    elif mode=='flow':
        line(d,(x-90,y),(x+90,y),p,MINT)
        d.polygon([(x+92,y-10),(x+108,y),(x+92,y+10)],MINT)
    elif mode=='group':
        box(d,x,y,124+70*p,53,INK,17,MINT)
        for i,c in zip((-1,0,1),COLORS):
            dot(d,x+i*(28+30*p),y,12,c)
    elif mode=='block':
        line(d,(x-89,y),(x-14,y),p,GOLD)
        d.line((x,y-21,x,y+21),GOLD,7)
    elif mode=='contrast':
        for i,c in ((-1,BLUE),(1,GOLD)):
            line(d,(x+i*9,y),(x+i*104,y),p,c,9)
    else:
        line(d,(x-64,y),(x+64,y),p,MINT,4)


def collective(d,scatter,p):
    # Every input has a persistent source. For scatter, columns reduce
    # independently and each output owns a different partition.
    for i,x in enumerate(X):
        for y in (264,524):
            box(d,x,y,176,86,SURFACE,16,LINE)
        if scatter:
            for j,c in enumerate(COLORS):
                box(d,x+48*(j-1),264,38,41,c,7)
        else:
            box(d,x,264,44,44,COLORS[i],7)
    for i,x in enumerate(X):
        for j,u in enumerate(X):
            c = COLORS[j if scatter else i]
            a = x+48*(j-1) if scatter else x
            b = u if scatter else u+48*(i-1)
            d.line((a,307,b,481),LINE,3)
    for i,x in enumerate(X):
        for j,u in enumerate(X):
            c = COLORS[j if scatter else i]
            a = x+48*(j-1) if scatter else x
            b = u if scatter else u+48*(i-1)
            if 0 < p < 1:
                box(d,a+(b-a)*p,307+174*p,23,23,c,5)
            elif p==1:
                box(d,b,524,42,42,c,7)
        if scatter:
            dot(d,x,454,21,INK)
            d.text((x,451),'Σ',font=font(28),anchor='mm',fill=COLORS[i])


def edges(kind,connections):
    for i,x in enumerate(X):
        for j,u in enumerate((268,452) if kind=='shared' else X):
            if connections=='causal' and j>i:
                continue
            if connections=='local' and abs(i-j)>1:
                continue
            yield i,x,u


def mechanism(d,kind,p,connections='full'):
    if kind in ('scatter','gather'):
        collective(d,kind=='scatter',p)
    elif kind in ('shared','attention'):
        for i,x,u in edges(kind,connections):
            line(d,(x,295),(u,469),p,COLORS[i],4)
        for i,x in enumerate(X):
            box(d,x,255,104,76,COLORS[i])
            d.text((x,252),'Q',font=font(36),anchor='mm',fill=INK)
        for u,label in ([(268,'K'),(452,'V')] if kind=='shared' else [(v,'K · V') for v in X]):
            box(d,u,512,136,82,SURFACE,14,MINT if p==1 else LINE)
            d.text((u,510),label,font=font(35),anchor='mm',fill=TEXT)
    elif kind=='pack':
        for i,c in enumerate(COLORS):
            x,y = 190+(360-190)*p,265+i*(124-60*p)
            for k in range(-2,3):
                box(d,x+55*k,y+60*p,47,45,c,8)
        if p==1:
            d.text((562,385),'Q',font=font(65,'georgiab'),anchor='mm',fill=TEXT)
            for x,s in [(196,1),(524,-1)]:
                d.line([(x+s*14,284),(x,284),(x,492),(x+s*14,492)],MUTED,5)
    elif kind in ('per_sequence','per_token'):
        for i,x in enumerate(X):
            start = 360 if kind=='per_sequence' else x
            c = MINT if kind=='per_sequence' else COLORS[i]
            t = min(1,max(0,3*p-i))
            line(d,(start,321),(x,461),t,c)
            box(d,x,505,106,78,c if t==1 else SURFACE,16,LINE)
            if start==x:
                box(d,x,265,112,112,SURFACE,16,c)
                glyph(d,'text',x,265,c)
    elif kind=='retrieve':
        glyph(d,'lens',96,387,MINT)
        for i in range(3):
            y = 269+118*i
            line(d,(146,387),(272,y),min(1,2*p),MINT,4)
            x = 334+(213*max(0,2*p-1) if i==1 else 0)
            box(d,x,y,108,101,SURFACE,16,GOLD if i==1 and p>.5 else LINE)
            glyph(d,'text',x,y,GOLD if i==1 and p>.5 else MUTED)
    elif kind=='feedback':
        for i,x in enumerate(X):
            if i<2:
                line(d,(x+60,326),(x+142,326),min(1,p*2),MINT)
            symbol(d,x,326,dict(frame='ring',icon=('bubble','lens','loop')[i]),COLORS[i])
        pts=[(562,403),(562,490),(158,490),(158,403)]
        for i in range(3):
            line(d,pts[i],pts[i+1],min(1,max(0,p*6-3-i)),GOLD)
    elif kind=='segment':
        for i,c in enumerate(COLORS):
            x = 360+(i-1)*(135+74*p)
            box(d,x,382,133,101,c,12)
            for k in (-1,0,1):
                box(d,x+34*k,382,23,40,INK,5)
    else:
        for i in range(5):
            x,y = 112+124*i,382
            t = min(1,max(0,p*4-i+1))
            if i:
                line(d,(x-84,y),(x-40,y),t,MINT)
            if kind=='generate':
                box(d,x,y,87,110,MINT if i==0 or t==1 else SURFACE,12,LINE)
            else:
                r = 19+6*i if kind=='cascade' else 35
                dot(d,x,y,r,LINE)
                if i==0 or t:
                    dot(d,x,y,r*(t if i else 1),GOLD if kind=='cascade' else MINT)


def caption(d,row,a,b):
    """Keep a stable typeset line while marking the actual spoken word."""
    words = row['words']
    for size in range(39,11,-1):
        f = font(size,'georgia')
        lines = []
        for k in range(a,b):
            if lines and f.getlength(' '.join(words[lines[-1][0]:k+1])) <= 594:
                lines[-1].append(k)
            else:
                lines.append([k])
        if len(lines)*size*1.32 <= 221 and all(f.getlength(words[k])<=594 for k in range(a,b)):
            break
    else:
        raise ValueError('Caption cannot fit')
    marks = []
    for j,group in enumerate(lines):
        label = ' '.join(words[k] for k in group)
        y = 816+(j-(len(lines)-1)/2)*size*1.32
        left = 360-f.getlength(label)/2
        d.text((360,y),label,font=f,anchor='mm',fill=INK)
        for k in group:
            right = left+f.getlength(' '.join(words[group[0]:k+1]))
            marks.append((round(row['times'][k]*FPS),right-f.getlength(words[k]),right,y+size*.6))
    return marks


def stage(row,beat):
    im = Image.new('RGB',(720,1080),INK)
    d = ImageDraw.Draw(im)
    d.text((39,44),'Strudy',font=font(31,'georgiab'),fill=MINT,anchor='lm')
    d.text((677,44),f"{row['section']+1:02}    /    {row['total']:02}",font=font(23),fill=MUTED,anchor='rm')
    centered(d,row['title'],360,118,645,91,35,TEXT,'georgia')
    d.line((40,178,680,178),LINE,2)
    d.line((40,662,680,662),LINE,2)
    a,b,_ = row['beats'][beat]
    box(d,360,822,650,262,TEXT,28)
    marks = caption(d,row,a,b)
    d.text((42,994),f"p. {row['page']}",font=font(21),fill=MUTED,anchor='lm')
    for i in range(len(row['nodes'])):
        box(d,675-35*(len(row['nodes'])-i-1),994,26,8,MINT if i<=beat else LINE,4)
    return im, marks


def concepts(d,row,i):
    nodes = row['nodes']
    n = min(3,len(nodes))
    offset = min(max(i-1,0),len(nodes)-n)
    for j,node in enumerate(nodes[offset:offset+n]):
        k = j+offset
        x = 360 + (j-(n-1)/2)*(325 if n==2 else 220)
        c = GOLD if k==i else MUTED if k<i else '#75939d'
        symbol(d,x,316,node,c)
        centered(d,node['label'],x,480, (520,296,208)[n-1],151,32 if n<3 else 26,c)
        if k==i:
            row['focusX'] = x


def schedule(row):
    """Word onset -> distinct event. Never interpolate across a sentence boundary."""
    end = round(row['end']*FPS)
    cues = {t for a,b,t in row['beats']}
    signals = {min(end-1,n['tick']) for n in row['nodes']}
    if 'graph' in row:
        signals.update(min(end-1,n['tick']) for n in row['graph']['parts'])
        signals.update(row['graph'].get('valueCues',[]))
    if 'trigger' in row:
        row['at'] = min(end-1,round(row['times'][row['trigger']]*FPS))
        signals.add(row['at'])
    if row['style'] in ('measurement','range'):
        row['values'] = [(min(end-1,round(row['times'][k]*FPS)),k) for k in row['metrics']]
        signals.update(t for t,_ in row['values'])
    ticks = cues.union(round(t*FPS) for t in row['times'] if min(cues)<=round(t*FPS)<end)
    for t in signals:
        last = min(end-1,t+54)
        ticks.update(range(t,last,3))
        ticks.add(last)
    return sorted(ticks)


def ease(tick,start):
    p = min(1,max(0,(tick-start)/54))
    return p*p*(3-2*p)


def graph_layer(row):
    """Compile an arbitrary sequence of quoted concepts into local vector layers."""
    graph = row['graph']
    parts = graph['parts']
    n = len(parts)
    pair = n==2 and graph['revision']==1
    colors = [MINT,BLUE,GOLD,'#dbbefa']
    if graph['structure']=='comparison':
        colors[1] = GOLD
    if graph['structure']=='qualification':
        colors[n-1] = GOLD
    layers = []
    for i,part in enumerate(parts):
        c = colors[i]
        if graph['core']:
            w,h = 652//n,80
            x,y = 34+i*w,576
        elif graph['revision']==6:
            x,y,w,h = 52,[197,341,507][i],616,[125,155,130][i]
        elif graph['revision']==5:
            w,h = 604,438//n
            x,y = 76,203+i*h
        elif graph['revision']==4:
            if i==0:
                x,y,w,h = 49,195,622,133
            else:
                w,h = 646//(n-1),234
                x,y = 37+(i-1)*w,410
        elif graph['revision']==3:
            w,h = 648//n,327
            x,y = 36+w*i,282
        elif pair:
            x,y,w,h = 38+i*350,235,294,355
        else:
            h = min(144,444//n)
            x,y,w = 58,420-(n*h)//2+i*h,604
        tile = Image.new('RGBA',(w,h))
        d = ImageDraw.Draw(tile)
        if graph['core']:
            box(d,w/2,h/2,w-10,h-7,SURFACE,14,c)
            centered(d,part['label'],w/2,h/2,w-22,h-11,24,TEXT)
        elif graph['revision']==6:
            if i==0:
                glyph(d,part['icon'],76,h//2,c)
                centered(d,part['label'],360,h//2,466,111,39,TEXT)
            elif i==1:
                box(d,308,h//2,580,144,SURFACE,29,GOLD)
                centered(d,part['label'],308,h//2,535,122,65 if graph['mode']=='quantity' else 42,GOLD,'georgiab')
            else:
                centered(d,part['label'],308,h//2,563,111,43,MINT)
        elif graph['revision']==5:
            math_mode = graph['mode']=='expression'
            label = part['label']
            if graph['mode']=='product' and i==n-1:
                label = '× '+' '.join(label.split()[1:])
            if not math_mode:
                glyph(d,part['icon'],63,h//2,c)
            centered(d,label,302 if math_mode else 359,h/2,
                     568 if math_mode else 474,h-28,62 if math_mode else 39,c,
                     'georgiab' if math_mode else 'segoeuib')
        elif graph['revision']==4:
            if i==0:
                box(d,w/2,h/2,w-4,h-8,SURFACE,23,c)
                glyph(d,part['icon'],76,66,c)
                centered(d,part['label'],366,65,464,102,38,TEXT)
            else:
                dot(d,w//2,59,54,SURFACE)
                glyph(d,part['icon'],w//2,59,c)
                centered(d,part['label'],w//2,167,w-27,104,34,c)
        elif graph['revision']==3:
            symbol(d,w//2,81,part,c)
            centered(d,part['label'],w/2,230,w-12,141,33 if n<3 else 26,TEXT)
        elif pair:
            box(d,w/2,h/2,w-6,h-6,SURFACE,30,c)
            symbol(d,w//2,110,part,c)
            centered(d,part['label'],w/2,259,w-31,145,33,TEXT)
        else:
            box(d,w/2,h/2,w-4,h-12,SURFACE,23,c)
            glyph(d,part['icon'],73,h//2,c)
            d.line((139,25,139,h-25),LINE,3)
            centered(d,part['label'],367,h/2,418,h-26,33,TEXT)
        layers.append((tile,x,y,c))
    return layers


def graph_frame(im,row,layers,t):
    g = row['graph']
    parts = g['parts']
    d = ImageDraw.Draw(im)
    if g['core']:
        mechanism(d,row['style'],ease(t,row['at']),row.get('connections','full'))
    elif g['revision']==6:
        for i in range(1,len(parts)):
            y0 = layers[i-1][2]+layers[i-1][0].height-4
            line(d,(360,y0),(360,layers[i][2]+8),ease(t,parts[i]['tick']),GOLD)
    elif g['revision']==4:
        for part,(tile,x,y,c) in zip(parts[1:],layers[1:]):
            p = ease(t,part['tick'])
            dest = x+tile.width//2
            for k,(a,b) in enumerate([((360,325),(360,365)),((360,365),(dest,365)),((dest,365),(dest,412))]):
                line(d,a,b,min(1,max(0,p*3-k)),c,4)
    elif g['revision']==3:
        # Arbitrary node count. Branches grow from a shared source phrase.
        rel = g['relation']
        if rel:
            centered(d,' '.join(row['words'][slice(*rel)]),360,214,624,56,30,GOLD)
        xs = [x+tile.width//2 for tile,x,_,_ in layers]
        for i,(x,node) in enumerate(zip(xs,parts)):
            p = ease(t,node['tick'])
            c = layers[i][-1]
            if g['structure']=='transformation' and i:
                line(d,(xs[i-1]+78,363),(x-78,363),p,c)
            else:
                line(d,(360,251),(x,251),min(1,p*2),c,4)
                line(d,(x,251),(x,284),max(0,p*2-1),c,4)
        dot(d,360,251,7,GOLD)
    elif len(parts)==2 and g['revision']==1:
        mode = g['structure']
        p = ease(t,parts[1]['tick'])
        if mode=='comparison':
            d.line((360,282,360,542),LINE,4)
            dot(d,360,282+260*p,6,GOLD)
        elif mode=='qualification':
            d.line((360,375,360,451),GOLD,6)
        else:
            line(d,(333,411),(380,411),p,MINT)
            if mode=='transformation' and p==1:
                d.polygon([(372,399),(386,411),(372,423)],MINT)
    elif len(parts)>1:
        x = 36
        h = layers[0][0].height
        for i,(_,_,y,c) in enumerate(layers):
            if i:
                line(d,(x,y-h//2),(x,y+h//2),ease(t,parts[i]['tick']),c,4)
            d.line((x,y+h//2,58,y+h//2),c,3)
            dot(d,x,y+h//2,6,c)
    for node,(tile,x,y,c) in zip(parts,layers):
        # Stable overview before speech, then illuminate the named component.
        p = ease(t,node['tick'])
        mask = tile.getchannel('A')
        if p<1:
            mask = mask.point(lambda a:round(a*(.44+.56*p)))
        if not g['core'] and g['revision']==3:
            y += round(32*(1-p))
        im.paste(tile,(x,y),mask)
        if p and not g['core'] and g['revision'] not in (5,6):
            width = tile.width-84
            yy = y+tile.height-17
            d.line((x+42,yy,x+42+width*p,yy),c,4)


def render(row,*,samples=None):
    previous = None
    relation = row.get('graph',{}).get('revision')==7
    sequence = row.get('graph',{}).get('revision')==8
    graph = graph_layer(row) if 'graph' in row and not (relation or sequence) else None
    for tick in schedule(row):
        if samples is not None and tick not in samples:
            continue
        i = max(j for j,n in enumerate(row['nodes']) if n['cue']<=tick)
        node = row['nodes'][i]
        special = 'at' in row
        active = [v for v in row.get('values',[]) if v[0]<=tick]
        key = (i,len(active))
        if previous != key:
            previous = key
            base,marks = stage(row,i)
            d = ImageDraw.Draw(base)
            if graph or relation or sequence:
                pass
            elif special:
                centered(d,row['term'],360,610,620,69,34,GOLD)
            elif active:
                for j,(_,k) in enumerate(active[-2:]):
                    x = 360 if len(active)==1 else 193+334*j
                    w = row['words']
                    c = GOLD if k==active[-1][1] else MUTED
                    centered(d,clean(w[k]),x,333,299,134,77,c,'georgiab')
                    centered(d,' '.join(w[max(0,k-2):k+3]),x,485,302,145,28,TEXT)
            else:
                concepts(d,row,i)
        im = base.copy()
        d = ImageDraw.Draw(im)
        _,left,right,y = marks[max(0,bisect_right(marks,(tick+1,))-1)]
        d.rounded_rectangle((left,y,right,y+4),2,'#2b9478')
        if sequence:
            from lesson_sequence import draw
            draw(im,row,tick)
        elif relation:
            from lesson_relations import draw
            draw(d,row,tick)
        elif graph:
            graph_frame(im,row,graph,tick)
        elif special:
            mechanism(d,row['style'],ease(tick,row['at']),row.get('connections','full'))
        else:
            if node['action']!='focus':
                gesture(d,node['action'],ease(tick,node['tick']),360,607)
            if not active:
                box(d,row['focusX'],214,12+108*ease(tick,node['tick']),6,GOLD,3)
            if active:
                t,k = active[-1]
                x = 360 if len(active)==1 else 527
                box(d,x,243,8+135*ease(tick,t),6,GOLD,3)
        yield tick,im
