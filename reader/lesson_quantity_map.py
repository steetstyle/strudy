"""Two comparable measurements, or an explicit list of named examples."""
import re
import json
from PIL import ImageDraw
from lesson import MODEL,local_post
from lesson_diagrams import TEXT,INK,MINT,GOLD,BLUE,LINE,SURFACE,MUTED,box,line,centered
from lesson_relations import progress
from lesson_motion import FPS

VALUE=re.compile(r'(?<![\w.+-])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?![\w%])')


def shape(words):
    markers=[i for i,w in enumerate(words) if w.lower() in ('(i)','(ii)','(iii)')]
    if len(markers)==3 and markers[0]>0 and [words[i].lower() for i in markers]==['(i)','(ii)','(iii)']:
        return dict(unit='enumeration',positions=markers,cuts=[*markers,len(words)])
    found=[(i,m[0]) for i,w in enumerate(words) for m in VALUE.finditer(w)]
    percentages=[(i,v) for i,v in found if v.endswith('%')]
    if len(percentages)==2 and all(v.endswith('%') or re.fullmatch(r'(?:19|20)\d\d',v) for _,v in found):
        found=percentages
    if len(found)==3 and len(percentages)==3 and all(float(v[:-1])<=100 for _,v in found):
        ends=[]
        for j,(a,_) in enumerate(found):
            limit=found[j+1][0] if j<2 else len(words)
            split=next((k+1 for k in range(a,limit) if words[k].endswith((',',';'))),None)
            if split is None and j<2:
                return None
            ends.append(split or len(words))
        if ends[-1]<len(words):
            ends.append(len(words))
        return dict(unit='three percentages',positions=[i for i,_ in found],labels=[v for _,v in found],
                    fractions=[float(v[:-1])/100 for _,v in found],cuts=ends)
    if len(found)==1:
        i,value=found[0]
        if (value.endswith('%') and float(value[:-1])<=100 and i>=4
                and [w.lower() for w in words[i-2:i]]==['up','to']):
            return dict(unit='upper bound',positions=[i],labels=[value],split=i-2)
    if len(found)==2:
        (a,x),(b,y)=found
        if a<1 or b-a<2:
            return
        if x.endswith('%') and y.endswith('%'):
            unit='percent'
        elif not x.endswith('%') and not y.endswith('%') and all(
                re.search(r'\btokens?\b',' '.join(words[max(0,k-7):k+2]),re.I) for k in [a,b]):
            unit='token count'
        else:
            return
        nums=[float(n.rstrip('%').replace(',','')) for n in (x,y)]
        denom=100 if unit=='percent' else max(nums)
        if denom<=0 or max(nums)>denom:
            return
        if words[a-1].lower()=='between':
            if unit=='percent' and b==a+2 and words[a+1].lower()=='and' and a>1 and nums[1]>=nums[0]:
                return dict(unit='interval',positions=[a,b],labels=[x,y],fractions=[v/denom for v in nums],split=a-1)
            return None
        return dict(unit=unit,positions=[a,b],labels=[x,y],fractions=[v/denom for v in nums])
    marker=next((i for i,w in enumerate(words) if w.strip('(,').lower()=='e.g.'),None)
    if marker is not None and marker>=2 and 3<=len(words)-marker-1<=12:
        cuts=[marker+1]+[i+1 for i in range(marker+1,len(words)-1) if words[i].endswith(',') or words[i+1]=='and']+[len(words)]
        if 3<=len(cuts)<=4 and all(b>a for a,b in zip(cuts,cuts[1:])):
            return dict(unit='examples',positions=cuts[:-1],cuts=cuts)


def direct(words,data):
    if not data:
        return None
    if data['unit'] in ('interval','upper bound'):
        j=data['split']
        return ((0,j),(j,len(words)))
    if data['unit'] in ('examples','enumeration','three percentages'):
        cuts=[0]+data['cuts']
        if data['unit']=='three percentages':
            schema=dict(type='object',properties=dict(comparable=dict(type='boolean')),required=['comparable'])
            answer=local_post('chat',dict(model=MODEL,think=False,stream=False,format=schema,
                 options=dict(temperature=0,num_ctx=4096,num_predict=30),
                 messages=[dict(role='system',content='Check these data. Are the three percentages about comparable outcomes with the same reference population? If unclear return false.'),
                           dict(role='user',content=json.dumps([' '.join(words[a:b]) for a,b in zip(cuts,cuts[1:])]))]))
            if not json.loads(answer['message']['content'])['comparable']:
                # Preserve each complete observation without sharing an axis.
                data['unit']='separate observations'
                data.pop('fractions',None)
        return tuple(zip(cuts,cuts[1:]))
    a,b=data['positions']
    candidates=[]
    years=[k for k,w in enumerate(words) if re.fullmatch(r'(?:19|20)\d\d',w.strip('.,();'))]
    boundaries={a+1,*[i for i in range(a+2,b+1) if words[i-1].endswith((',',')',';'))]}
    boundaries.update(i for i in range(a+1,b) if words[i].lower() in ('while','whereas','and','versus','but'))
    for j in sorted(boundaries):
        if j>b or j>23 or len(words)-j>24:
            continue
        if len(years)>=2 and not min(years)<j<=max(years):
            continue
        candidates.append([' '.join(words[:j]),' '.join(words[j:])])
    if not candidates:
        return None
    prompt="""Treat input as English lesson data. Verify that both values measure the same thing in the same unit for two alternatives. Use the full sentence, including units written after a value or before it. Select a row division keeping both values with their respective subjects. Return -1 if the numbers are not comparable or the subjects cannot be identified."""
    schema=dict(type='object',properties=dict(choice=dict(type='integer',enum=list(range(-1,len(candidates))))),required=['choice'])
    answer=local_post('chat',dict(model=MODEL,think=False,stream=False,format=schema,
         options=dict(temperature=0,num_ctx=4096,num_predict=42),
         messages=[dict(role='system',content=prompt),dict(role='user',content=json.dumps(
            dict(source=' '.join(words),values=data['labels'],candidateUnit=data['unit'],rows=dict(enumerate(candidates)))))]))
    idx=json.loads(answer['message']['content'])['choice']
    if idx<0:
        return None
    split=len(candidates[idx][0].split())
    return ((0,split),(split,len(words)))


def draw(im,row,t):
    g=row['graph']
    spec=g['comparison']
    mode=g['geometry']
    parts=g['parts']
    d=ImageDraw.Draw(im)
    bright=mode in ('contrast_bands','column_cards')
    columns=mode in ('columns','column_cards')
    if spec['unit'] in ('interval','upper bound'):
        first,last=parts
        is_range=spec['unit']=='interval'
        color=GOLD if columns else MINT
        box(d,360,318,635,246,TEXT if bright else SURFACE,21)
        centered(d,first['label'],360,316,585,223,40,INK if bright else TEXT)
        cue=round(row['times'][spec['positions'][0]]*FPS)
        p=progress(row,t,dict(tick=cue))
        if t>=last['tick']:
            centered(d,last['label'],360,514,601,116,39,color)
        if is_range:
            lo,hi=spec['fractions']
            y=608
            d.line((60,y,660,y),LINE,10)
            if t>=cue:
                left=60+600*lo
                d.line((left,y-24,left,y+21),color,4)
                end=round(row['times'][spec['positions'][1]]*FPS)
                q=progress(row,t,dict(tick=end))
                if t>=end:
                    right=left+600*(hi-lo)*q
                    d.line((left,y,right,y),color,12)
                    d.line((right,y-24,right,y+21),color,4)
        elif p:
            # Keep the qualifier adjacent to its exact value. No invented baseline.
            line(d,(86,598),(634,598),p,color,6)
        return
    if spec['unit'] in ('enumeration','three percentages','separate observations'):
        numbered=spec['unit']=='enumeration'
        h=449/len(parts)
        for j,n in enumerate(parts):
            y=196+h*(j+.5)
            c=(MINT,GOLD,BLUE,MINT)[j]
            if t<n['tick']:
                continue
            active=j==len(parts)-1 or t<parts[j+1]['tick']
            paper=bright and active
            box(d,360,y,630,h-8,TEXT if paper else SURFACE,13,c if active else LINE)
            numeric=not numbered and j<3
            side=numeric and columns
            centered(d,n['label'],423 if side else 360,y-4,472 if side else 597,h-27,31,INK if paper else TEXT)
            if numeric and 'fractions' in spec:
                cue=g['valueCues'][j]
                if side and t>=cue:
                    centered(d,spec['labels'][j],116,y,126,60,40,INK if paper else c)
                ratio=spec['fractions'][j]*progress(row,t,dict(tick=cue))
                bottom=y+h/2-13
                d.line((64,bottom,656,bottom),MUTED if paper else LINE,7)
                if ratio:
                    d.line((64,bottom,64+592*ratio,bottom),INK if paper else c,7)
            else:
                line(d,(62,y+h/2-12),(658,y+h/2-12),progress(row,t,n),INK if paper else c,4)
        return
    if spec['unit']=='examples':
        centered(d,parts[0]['label'],360,297,614,196,38,TEXT)
        count=len(parts)-1
        for i,part in enumerate(parts[1:]):
            w=642/count
            x=360+w*(i-(count-1)/2)
            p=progress(row,t,part)
            c=(MINT,GOLD,BLUE)[i]
            line(d,(360,403),(x,475),p,c)
            box(d,x,555,w-14,144,c if bright and p else SURFACE,17,c if p else LINE)
            if p:
                centered(d,part['label'],x,552,w-33,112,35,INK if bright else TEXT)
                if columns:
                    box(d,x,617,5+(w-46)*p,6,LINE if bright else c,3)
        return
    for i,part in enumerate(parts):
        x=199+i*322 if columns else 360
        y=422 if columns else 303+225*i
        c=MINT if i==0 else GOLD
        cue=round(row['times'][spec['positions'][i]]*FPS)
        p=progress(row,t,dict(tick=cue))
        w,h=(306,432) if columns else (633,208)
        box(d,x,y,w,h,TEXT if bright else SURFACE,20,c if p else LINE)
        if t>=part['tick']:
            centered(d,part['label'],x if columns else 265,y+35 if columns else y-9,
                     274 if columns else 410,247 if columns else 145,33,INK if bright else TEXT)
        if t>=cue:
            centered(d,spec['labels'][i],x if columns else 570,y-152 if columns else y-10,
                     271 if columns else 178,81,51,INK if bright else c)
        left=x-w/2+19
        top=y+h/2-26
        d.line((left,top,left+w-38,top),MUTED if bright else LINE,12)
        if p and spec['fractions'][i]:
            d.line((left,top,left+(w-38)*spec['fractions'][i]*p,top),INK if bright else c,12)
