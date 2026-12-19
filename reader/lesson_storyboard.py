"""Source-constrained, progressive alternatives to isolated keyword and PDF crops."""
import re
import math
from lesson_art import (CheckedDraw, INK, PAPER, MINT, PALE, AMBER, BLUE, DIM, LEAF, W, H,
                        arrow, box, font, centered)
from PIL import Image

def glyph(d,name,x,y,c):
    def line(points,width=4):
        d.line([(x+a,y+b) for a,b in points],c,width,joint='curve')
    def rect(a,b,u,v,r=7):
        d.rounded_rectangle((x+a,y+b,x+u,y+v),r,outline=c,width=4)
    def dot(a,b,r=6):
        d.ellipse((x+a-r,y+b-r,x+a+r,y+b+r),fill=c)
    if name in ('net','fan'):
        left=[-25,0,25] if name=='net' else [0]
        for a in left:
            for b in (-28,0,28):
                line([(-30,a),(30,b)],3)
                dot(30,b)
            dot(-30,a,8)
    elif name in ('bubble','text','pages'):
        if name=='pages':
            line([(-36,21),(-36,-34),(24,-34)])
        rect(-28,-25,32,24)
        line([(-16,-10),(20,-10)])
        line([(-16,1),(20,1)])
        line([(-16,12),(5,12)])
        if name=='bubble':line([(-10,24),(-16,36),(5,24)])
    elif name=='lens':
        d.ellipse((x-32,y-32,x+15,y+15),outline=c,width=6)
        line([(10,10),(32,32)],8)
        line([(-20,-7),(-12,1),(3,-15)],4)
    elif name=='loop':
        d.arc((x-30,y-30,x+30,y+30),-60,242,c,6)
        line([(-32,-22),(-13,-29),(-9,-11)])
        dot(0,0,8)
    elif name=='question':
        centered(d,'?',x,y-2,80,93,66,c,'georgiab')
    elif name=='alert':
        line([(-36,28),(0,-34),(36,28),(-36,28)],5)
        line([(0,-12),(0,5)],5)
        dot(0,16,3)
    elif name=='path':
        line([(-35,25),(-35,-23),(0,-23),(0,25),(34,25),(34,-23)])
        for a,b in [(-35,25),(0,-23),(34,-23)]:dot(a,b)
    elif name=='meter':
        d.arc((x-34,y-24,x+34,y+44),180,360,c,6)
        line([(0,10),(17,-10)],5)
        dot(0,10)
        line([(-25,24),(25,24)])
    elif name=='choice':
        line([(-30,-14),(-15,0),(13,-29)],6)
        line([(5,7),(30,32)],5)
        line([(5,32),(30,7)],5)
    elif name=='chips':
        for a,b in [(-23,14),(23,14),(0,-20)]:rect(a-14,b-12,a+14,b+12,4)
    else:
        for i in range(3):
            a=-36+26*i
            rect(a,-19,a+19,19,3)
            if name=='blocks':dot(a+10,0,4)


def strips(d,row,step,words):
    a,b=row['beats'][step]
    phrase=' '.join(words[a:b])
    box(d,(32,504,688,756),PAPER,28)
    centered(d,phrase,360,620,598,191,39,INK,'georgia')
    total=len(row['beats'])
    for n in range(total):
        x=360+(n-(total-1)/2)*34
        box(d,(x-12,722,x+12,729),LEAF if n==step else '#ced6c5',3)



def arrange(row,decision):
    row['design']=decision
    row['pattern']=decision['layout']
    row['kind']='guide_'+row['pattern']
    starts=[0]
    for a,b in row['clauses'][1:]:
        t=row['times'][a]
        if t and t-(row['times'][starts[-1]] or row['start'])>=.95 and row['end']-t>=.75:
            starts.append(a)
    row['beats']=list(zip(starts,starts[1:]+[len(row['times'])]))


def render(plan,row,step,k):
    from lesson_art import matrix
    im=Image.new('RGB',(W,H),INK)
    d=CheckedDraw(im)
    section=plan['sections'][row['section']]
    d.text((34,42),'Strudy',font=font(29,'georgiab'),fill=PAPER,anchor='lm')
    d.text((682,42),f"{row['section']+1:02} / {len(plan['sections']):02}",font=font(21),fill=MINT,anchor='rm')
    centered(d,section['label'],360,117,650,94,36,PAPER,'georgia')
    words=row['text'].split()
    style=row['pattern']
    design=row['design']
    a,b=row['beats'][step]
    spans=row['emphasis']
    centered(d,style.upper(),360,205,650,44,21,MINT)
    d.line((38,239,682,239),DIM,2)
    from lesson_semantics import NEGATION
    if row.get('enumerated'):
        current=max((i for i,m in enumerate(row['enumerated']) if m<=k),default=0)
        height=242/len(spans)
        for i,(l,r) in enumerate(spans):
            y=253+(i+.5)*height
            color=MINT if i==current else DIM
            box(d,(40,y-height/2+3,680,y+height/2-3),color,16)
            centered(d,words[row['enumerated'][i]],89,y,74,height-10,28,INK if i==current else AMBER)
            centered(d,' '.join(words[l:r]),394,y,534,height-11,28,INK if i==current else PALE)
    elif style in ('measurement','range') and row['metrics'] and not NEGATION.search(row['text']):
        ns=sorted(row['metrics'],key=lambda n:(not a<=n<b,abs(n-a)))[:2]
        scaled=all(re.fullmatch(r'\d+(?:\.\d+)?%',words[n].strip('.,;()')) for n in ns)
        scaled=scaled and not re.search(r'increase|decrease|gain|higher|lower|better|improv|relative|over|by ',row['text'],re.I)
        for i,n in enumerate(sorted(ns)):
            x=360 if len(ns)==1 else 192+i*336
            val=words[n].strip('.,;()')
            centered(d,val,x,341,304,129,70,MINT if a<=n<b else PALE,'georgiab')
            centered(d,' '.join(words[max(0,n-2):n+3]),x,428,306,86,24,PAPER)
            if scaled and float(val[:-1])<=100:
                d.line((x-130,484,x+130,484),DIM,9)
                d.line((x-130,484,x-130+2.6*float(val[:-1]),484),MINT if a<=n<b else BLUE,9)
    else:
        for i,(x,side) in enumerate(((181,'left'),(539,'right'))):
            if i>=len(spans):continue
            if len(spans)==1:x=360
            l,r=spans[i]
            active=l<b and r>a
            color=(BLUE,MINT)[i]
            if style=='matrix' and re.search(r'matri(?:x|ces)|attention',row['text'],re.I):
                mask=bool(re.search(r'mask|up to and including|prevent leftward',row['text'],re.I))
                matrix(d,x-50,258,4,4,color,3 if active else 0,26,mask)
            else:
                d.ellipse((x-49,256,x+49,354),fill=color if active else DIM)
                glyph(d,design[side],x,305,INK if active else PALE)
            centered(d,' '.join(words[l:r]),x,425,296 if len(spans)>1 else 580,116,31,color if active else PAPER)
        if not spans:
            glyph(d,design['left'],360,373,MINT)
        if len(spans)==2:
            if style in ('sequence','cause'):
                arrow(d,263,305,450,305,AMBER)
            elif style=='cycle':
                d.arc((210,261,510,355),210,330,AMBER,4)
                d.arc((210,261,510,355),30,150,AMBER,4)
            elif style=='comparison':
                d.line((360,275,360,467),DIM,3)
            else:
                d.line((254,305,466,305),DIM,4)
                d.ellipse((348,293,372,317),fill=AMBER)
    strips(d,row,step,words)
    d.text((678,797),'p. '+str(row['page']),fill=AMBER,font=font(25),anchor='rm')
    d.line((40,836,680,836),DIM,2)
    im.info['repairs']=d.repairs
    return im
