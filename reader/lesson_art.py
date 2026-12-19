"""Diagram primitives for timed lessons. The same cues drive stills and MP4 frames."""
import math
import re
from functools import lru_cache
from PIL import Image, ImageDraw, ImageOps, ImageChops
from common import read_json
from studio_art import font,centered,INK,PAPER,MINT,AMBER,BLUE,LEAF
from lesson import BASE

W,H=720,1080
PALE='#d5e6dc'
DIM='#31584d'


class CheckedDraw(ImageDraw.ImageDraw):
    """Measure actual glyph bounds before painting. Shrink a conflicting label locally."""
    def __init__(self,image):
        super().__init__(image)
        self.bounds=[]
        self.repairs=0

    def text(self,xy,text,**kwargs):
        face=kwargs['font']
        for size in range(face.size,11,-1):
            if size!=face.size:
                kwargs['font']=face.font_variant(size=size)
            x,y,u,v=self.textbbox(xy,text,font=kwargs['font'],anchor=kwargs['anchor'])
            if x<0 or y<0 or u>W or v>H:continue
            if any(min(r,u)>max(l,x) and min(b,v)>max(t,y) for l,t,r,b in self.bounds):
                continue
            self.bounds.append((x,y,u,v))
            self.repairs+=int(size!=face.size)
            return super().text(xy,text,**kwargs)
        raise ValueError('Unreadable lesson label: '+str(text)[:40])


def box(d,xy,color,r=20):
    d.rounded_rectangle(xy,r,fill=color)


def arrow(d,x,y,u,v,color=PALE):
    a=math.atan2(v-y,u-x)
    d.line((x,y,u,v),color,4)
    d.polygon([(u,v)]+[(u-15*math.cos(a+off),v-15*math.sin(a+off)) for off in (-.52,.52)],color)


def at(words,pattern,default=0):
    return next((i for i,w in enumerate(words) if re.search(pattern,w,re.I)),default)


def stamp(d,x,y,title,width=180,on=True):
    box(d,(x-width/2,y-37,x+width/2,y+37),MINT if on else DIM)
    centered(d,title,x,y,width-18,64,29,INK if on else PALE)


def matrix(d,x,y,n,m,color,active=99,size=29,mask=False):
    for i in range(n):
        for j in range(m):
            a,b=x+j*size,y+i*size
            c=color if i<=active and (not mask or j<=i) else DIM
            box(d,(a,b,a+size-5,b+size-5),c,5)


# Labels are a teaching aid, not additional paper measurements.
STEPS={
 'weights':[('dot','Q × Kᵀ','Sorgu ve anahtarların benzerliği'),('divide','÷ √dₖ','Skorları anahtar boyutuyla ölçekle'),
            ('softmax','softmax','Skorları ağırlıklara dönüştür'),('values','× V','Değerleri ağırlıklarıyla birleştir')],
 'attention':[('query','Q','Sorgu'),('key','K · V','Anahtar ve değer çiftleri'),('output','Çıktı','Ağırlıklı değerlerin toplamı')],
 'relu':[('linear','Doğrusal','İlk dönüşüm'),('relu','ReLU','Negatif değerler sıfırlanır'),('between','Doğrusal','İkinci dönüşüm')],
 'residual':[('sub','F(x)','Alt katman'),('residual|\\+','x + F(x)','Girdiyi sonuca ekle'),('norm','Norm','Toplamı normalleştir')],
 'cross':[('decoder','Çözücü','Sorgu'),('encoder','Kodlayıcı','Anahtarlar ve değerler'),('output','Dikkat','Girdiden bilgi seçimi')],
 'roots':[('roots','Kök','ev'),('affixes','Ekler','ler · imiz · den'),('affixes','Sözcük','evlerimizden')],
 'reasoning':[('chain','Soru','Verilenler'),('intermediate|steps','Ara adımlar','Çözüm yolu'),('reasoning|answer','Yanıt','Sonuç')],
 'retrieve':[('retriev','Sorgu','Sorulan bilgi'),('document|passage','Getirme','İlgili belgeleri bul'),('generat','Üretim','Belgelerle yanıtla')],
 'snowball':[('hallucinat','İlk hata','Yanlış bir ifade'),('snowball','Bağlam','İfade sonraki girdiye girer'),('snowball','Yeni hata','Yanlış bilgi büyüyebilir')],
 'revision':[('self','İlk yanıt','Modelin önerisi'),('correct','İnceleme','Dış geri bildirim yok'),('feedback','Yeni yanıt','Doğruluk garanti edilmez')],
 'inference':[('latency','Gecikme','Bir yanıt için geçen süre'),('throughput','İş hacmi','Birim zamandaki işlem sayısı')],
 'width':[('queries','Q','Sorgu boyutu  dₖ'),('keys','K','Anahtar boyutu  dₖ'),('values','V','Değer boyutu  dᵥ')],
}
TABULAR={'inference','cross','width'}
SPECIAL={'mask','all','distance','queries','memory','heads','position','rate'}


def visual_times(row):
    words=row['text'].split()
    kind=row['kind']
    total=len(words)
    if kind=='percent':
        return [0]+[i for i,w in enumerate(words) if re.search(r'\d%',w) and i>0]
    if kind in STEPS:
        return [at(words,pat,i*total//len(STEPS[kind])) if i else 0 for i,(pat,*_) in enumerate(STEPS[kind])]
    if kind in ('mask','all','queries','memory','heads'):
        return [0,total//4,total//2,3*total//4]
    if kind in SPECIAL:
        return [0,total//3,2*total//3]
    if kind=='quantity':
        return sorted({0,*row['metrics']})
    return sorted({0,*[a for a,b in row['emphasis']]}) if row['emphasis'] else [0]


def diagram(d,kind,step):
    if kind in STEPS:
        steps=STEPS[kind]
        for i,(_,label,note) in enumerate(steps):
            y=483+(i-(len(steps)-1)/2)*119
            if i and kind not in TABULAR:
                arrow(d,166,y-78,166,y-44,MINT if step>=i else DIM)
            stamp(d,166,y,label,218,i==step)
            centered(d,note,474,y,352,93,29,PAPER if i==step else PALE)
        return
    if kind in ('mask','all'):
        mask=kind=='mask'
        centered(d,'Önceki konumlar ve kendisi' if mask else 'Tüm konumlara erişim',360,273,630,64,34,PAPER)
        for i in range(4):
            d.text((260+i*75,337),str(i+1),anchor='mm',fill=PALE,font=font(25))
            d.text((184,395+i*75),str(i+1),anchor='mm',fill=AMBER if i==step else PALE,font=font(25))
        matrix(d,225,360,4,4,MINT,step,75,mask)
        arrow(d,85,395+75*step,152,395+75*step,AMBER)
        centered(d,'Satır sorguyu, sütun erişilebilen konumu gösterir.',360,703,644,70,24,PALE)
    elif kind in ('queries','memory'):
        many=kind=='memory'
        centered(d,'Anahtarlar ve değerler' if many else 'Sorgular tek matriste',360,301,622,80,38,PAPER)
        for i in range(4):
            centered(d,('k' if many else 'q')+str(i+1),116,398+66*i,100,56,30,AMBER if i==step else PAPER)
            arrow(d,162,398+66*i,223,398+66*i)
        for x,c,name in ([(253,MINT,'K'),(473,BLUE,'V')] if many else [(250,MINT,'Q')]):
            matrix(d,x,367,4,3 if many else 6,c,step,65)
            centered(d,name,x+(96 if many else 192),681,210,60,37,PAPER)
    elif kind=='distance':
        for j,label in enumerate(['Tekrarlayan katman  ·  O(n)','Öz dikkat  ·  O(1)']):
            y=385+j*225
            centered(d,label,360,y-79,624,62,32,PAPER)
            for i in range(5):
                x=110+125*i
                d.ellipse((x-28,y-28,x+28,y+28),fill=MINT if j<=step else DIM)
                if i and j==0:arrow(d,x-90,y,x-36,y)
            if j and step: d.arc((109,y-53,610,y+56),0,180,AMBER,5)
        centered(d,'Ardışık işlem sayısı',360,712,600,55,26,PALE)
    elif kind=='heads':
        centered(d,'Paralel dikkat başlıkları',360,281,626,80,36,PAPER)
        stamp(d,115,490,'Q K V',145)
        for i in range(3):
            y=360+130*i
            arrow(d,195,490,282,y)
            stamp(d,364,y,'Başlık '+str(i+1),146,i<=step)
            arrow(d,447,y,510,490)
        stamp(d,608,490,'Birleştir',165,step>=3)
        centered(d,'Her başlık farklı bir gösterime bakabilir.',360,708,635,83,26,PALE)
    elif kind=='position':
        for i,(name,c) in enumerate([('Sözcük vektörü',MINT),('Konum vektörü',BLUE),('Toplam',AMBER)]):
            y=335+i*155
            centered(d,name,186,y,268,92,29,PAPER)
            matrix(d,341,y-24,1,6,c,0 if i<=step else -1,48)
            if i<2:centered(d,'+' if i==0 else '=',480,y+77,76,51,35,PALE)
    elif kind=='rate':
        centered(d,'Öğrenme oranı',360,298,622,80,37,PAPER)
        arrow(d,98,633,642,633)
        arrow(d,98,633,98,358)
        d.line((98,633,234,372),MINT,7)
        if step>=1:
            d.line([(234+i,633-261/math.sqrt(1+i/50)) for i in range(389)],AMBER,7)
        centered(d,'Isınma',170,681,200,52,26,MINT)
        centered(d,'Adım arttıkça azalma',460,681,369,52,26,AMBER)


@lru_cache(maxsize=4)
def page(doc,n):
    with Image.open(BASE/doc/'pages'/f'p{n+1:03}.png') as image:
        return image.convert('RGB')


@lru_cache(maxsize=1)
def pages(doc):
    return read_json(BASE/doc/'extract.json')['pages']


def evidence(doc,ctx,phrase):
    part=ctx['parts'][0]
    p=page(doc,part['page'])
    boxes=part['boxes']
    l,t=min(x[0] for x in boxes),min(x[1] for x in boxes)
    r,b=max(x[2] for x in boxes),max(x[3] for x in boxes)
    if not r>l or not b>t:
        raise ValueError('Empty source crop')
    def norm(s):
        return re.sub(r'[^\w%]','',s.casefold())
    words=[w for w in pages(doc)[part['page']]['words']
           if l<=(w['x0']+w['x1'])/2<=r and t<=(w['y0']+w['y1'])/2<=b]
    wanted=[norm(w) for w in phrase.split()]
    candidates=[norm(w['t']) for w in words]
    best=[]
    for i,w in enumerate(candidates):
        if not w or w not in wanted:continue
        for j,v in enumerate(wanted):
            if w!=v:continue
            n=1
            while i+n<len(words) and j+n<len(wanted) and candidates[i+n]==wanted[j+n]:
                n+=1
            if n>len(best) and (n>=2 or len(w)>=5 or any(c.isdigit() for c in w)):
                best=words[i:i+n]
    if best:
        line=[w for w in best if w['line']==best[0]['line']]
        mid=(line[0]['y0']+line[0]['y1'])/2
        height=max(.009,line[0]['y1']-line[0]['y0'])
        left,right=l,r
        x0,y0=int((left-.005)*p.width),int(max(0,mid-height*1.92)*p.height)
        crop=p.crop((x0,y0,int((right+.005)*p.width),int((mid+height*1.92)*p.height)))
        overlay=Image.new('RGB',crop.size,'white')
        ImageDraw.Draw(overlay).rectangle((min(w['x0'] for w in line)*p.width-x0, line[0]['y0']*p.height-y0-2,
                       max(w['x1'] for w in line)*p.width-x0,line[0]['y1']*p.height-y0+2), fill='#fae394')
        return ImageOps.contain(ImageChops.multiply(crop,overlay),(598,184),Image.Resampling.LANCZOS),True
    im=p.crop((int(max(0,l-.007)*p.width),int(max(0,t-.007)*p.height),
               int(min(1,r+.007)*p.width),int(min(1,b+.007)*p.height)))
    return ImageOps.contain(im,(598,184),Image.Resampling.LANCZOS),False


def label(row,k):
    words=row['text'].split()
    focus=next(((a,b) for a,b in row['emphasis'] if a<=k<b),None)
    if row['kind']=='quantity' and k in row['metrics']:
        return ' '.join(words[max(0,k-1):min(k+3,len(words))]).strip(' ,;')
    if row['kind']=='quantity' and k==0:
        return ' '.join(words[:min(8,row['metrics'][0]+2)])
    if focus:
        a,b=focus
        if b-a==1 and len(words[a])<5:
            b+=2
        return ' '.join(words[a:min(b,a+9)])
    a,b=next((a,b) for a,b in row['clauses'] if a<=k<b)
    return ' '.join(words[a:b])


def plate(doc,plan,row,step,k,ctx):
    im=Image.new('RGB',(W,H),INK)
    d=CheckedDraw(im)
    j=row['section']
    section=plan['sections'][j]
    d.text((32,42),'Strudy',font=font(29,'georgiab'),fill=PAPER,anchor='lm')
    d.text((682,42),f"BÖLÜM   {j+1:02} / {len(plan['sections']):02}",font=font(21),fill=MINT,anchor='rm')
    centered(d,section['label'],360,107,650,78,30,PALE)
    centered(d,section['question'],360,184,660,90,36,PAPER,'georgia')
    d.line((38,239,682,239),DIM,2)
    if row['kind']=='pair':
        words=row['text'].split()
        active=int(k>=row['emphasis'][1][0])
        d.line((77,322,77,476),PALE,4)
        for i,(a,b) in enumerate(row['emphasis']):
            y=322+i*154
            color=MINT if i==active else PALE
            d.ellipse((54,y-23,100,y+23),fill=color)
            centered(d,str(i+1),77,y,40,38,24,INK)
            box(d,(127,y-64,676,y+64),color if active==i else DIM,24)
            phrase=' '.join(words[a:b])
            centered(d,phrase,401,y,510,114,36,INK if i==active else PAPER)
            if active==i:text=phrase
        crop,matched=evidence(doc,ctx,text)
        box(d,(38,570,682,770),PAPER)
        im.paste(crop,((720-crop.width)//2,670-crop.height//2))
        foot='Kaynakta işaretli' if matched else 'Kaynak paragrafı'
    elif row['kind']=='percent':
        words=row['text'].split()
        indices=[i for i,w in enumerate(words) if re.search(r'\d%',w)]
        current=max(0,sum(i<=k for i in indices)-1)
        start=(current//3)*3
        for idx,n in enumerate(indices[start:start+3],start):
            if n>k:
                if idx==0:
                    centered(d,' '.join(words[:min(n,10)]),360,500,610,220,40,PAPER,'georgia')
                break
            val=re.search(r'\d+(?:\.\d+)?%',words[n])[0]
            y=344+(idx-start)*158
            if len(indices)==1:y=474
            context=' '.join(words[max(n-6,0):n+3])
            centered(d,context,360,y-22,611,87,31,PAPER)
            box(d,(54,y+43,666,y+70),DIM,10)
            length=min(100,float(val[:-1]))*6.12
            if length>0:box(d,(54,y+43,54+length,y+70),MINT if idx==current else PALE,8)
        foot='Yüzde ölçeği  ·  0 – 100'
    elif row['kind'] in SPECIAL or row['kind'] in STEPS:
        diagram(d,row['kind'],step)
        foot='Şematik gösterim'
    else:
        text=label(row,k)
        box(d,(38,278,682,490),DIM,26)
        centered(d,text,360,383,590,183,52,MINT,'georgiab')
        crop,matched=evidence(doc,ctx,text)
        box(d,(38,524,682,744),PAPER)
        im.paste(crop,((720-crop.width)//2,634-crop.height//2))
        foot='Kaynakta işaretli' if matched else 'Kaynak paragrafı'
    d.text((41,793),foot,fill=PALE,font=font(23),anchor='lm')
    d.text((678,793),'s. '+str(row['page']),fill=AMBER,font=font(25),anchor='rm')
    d.line((40,836,680,836),DIM,2)
    im.info['repairs']=d.repairs
    return im
