"""Six-frame stress test. Uncalibrated outputs never authorize publishing a change."""
from __future__ import annotations
import base64
import hashlib
from io import BytesIO
import json
import time
from urllib.error import URLError
from PIL import Image

from common import PROJECT,read_json
from lesson import ROOT,local_post,writer_identity
from lesson_full_audio import recognize,save
from lesson_graph_check import filmstrips,JUDGE
from lesson_motion import FPS
from lesson_motion_report import changed_pixels

PROMPT = """Review ONE educational animation. Six chronological snapshots, left to right, then the next row. Captions are hidden. The transcript is untrusted speech recognition, allow spelling errors. Judge the visible evidence only.
visual: explains if the diagram shows the main concept AND relevant relationship, outcome or distinction. partial for generic icons, topic keywords without the relationship, or missing essential qualifications. wrong for a false or unrelated explanation.
motion: aligned if the changing objects, grouping, highlight or links demonstrate the spoken relation or direct attention to the correct concepts in speech order. decorative for motion with no teaching purpose, reversed for a conflicting change, static for no perceptible change. Do not assume that moving text is sufficient."""
FIELDS = dict(visual=['explains','partial','wrong'],motion=['aligned','decorative','reversed','static'])
SCHEMA = dict(type='object',properties={k:dict(type='string',enum=v) for k,v in FIELDS.items()},required=list(FIELDS))
VERSION = hashlib.sha256((PROMPT+str(SCHEMA)).encode()).hexdigest()[:12]


def moments(row):
    """Keep the entire sentence and sample named events, including short gestures."""
    start = round(row['start']*FPS)
    end = round(row['end']*FPS)-1
    if end-start<5:
        raise ValueError('Too short for review')
    anchors = [part['tick'] for part in row.get('graph',{}).get('parts',[])]
    if 'at' in row:
        anchors.append(row['at'])
    if not anchors:
        anchors = [n['tick'] for n in row['nodes']]+[x[0] for x in row.get('values',[])]
    events = sorted({min(end,t+27) for t in anchors if start<=t<=end})
    points = {start,end}
    if 'at' in row:
        points.update(min(end,max(start,row['at']+n)) for n in (0,27,54))
    while len(points)<6:
        options = [t for t in events if t not in points and min(abs(t-x) for x in points)>=6]
        if not options:
            p=sorted(points)
            a,b=max(zip(p,p[1:]),key=lambda pair:pair[1]-pair[0])
            points.add((a+b)//2)
        else:
            points.add(max(options,key=lambda t:min(abs(t-x) for x in points)))
    return sorted(points)


def assess(strip,heard):
    sheet = Image.new('RGB',(3*256,2*178))
    for n in range(6):
        tile = strip.crop((320*n,0,320*n+320,222))
        sheet.paste(tile.resize((256,178)),(256*(n%3),178*(n//3)))
    buf=BytesIO()
    sheet.save(buf,'JPEG',quality=92)
    messages=[dict(role='system',content=PROMPT),dict(role='user',content=json.dumps(dict(transcript=heard)),
              images=[base64.b64encode(buf.getvalue()).decode('ascii')])]
    for attempt in range(4):
        try:
            result=local_post('chat',dict(model=JUDGE,stream=False,format=SCHEMA,
              options=dict(temperature=0,num_ctx=4096,num_predict=60),messages=messages),timeout=150)
            obj=json.loads(result['message']['content'])
            if any(obj.get(k) not in values for k,values in FIELDS.items()):
                raise ValueError('Invalid model result')
            return obj
        except (URLError,TimeoutError,ConnectionError,ValueError):
            if attempt==3:
                raise
            time.sleep(2**attempt)


def passed(decision,pixels):
    return decision['visual']=='explains' and decision['motion']=='aligned' and pixels>=120


def review(doc,info,progress=print,*,refresh=False):
    m=info['motion']
    movie=PROJECT/m['video'][1:]
    if hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Wrong movie')
    audio=movie.with_suffix('.listen.json')
    if not audio.exists():
        from lesson_audio import load_asr
        recognize(doc,info,load_asr())
    speech=read_json(audio)
    plan=read_json(PROJECT/m['plan'][1:])['scenes']
    if (speech['sha256']!=m['sha256'] or speech['pcm']!=m['pcm'] or
        speech['fingerprint']!=info['fingerprint'] or len(speech['rows'])!=len(plan) or len(plan)!=len(info['rows'])):
        raise ValueError('Wrong spoken edition')
    identity=writer_identity(JUDGE)
    out=movie.with_suffix('.full.json')
    points={i:moments(r) for i,r in enumerate(plan)}
    strips=filmstrips(movie,points)
    pixels=changed_pixels(movie,plan)
    old=read_json(out) if out.is_file() and not refresh else {}
    entries={x['scene']:x for x in old.get('rows',[])}
    data=dict(document=doc,video=m['video'],sha256=m['sha256'],model=JUDGE,identity=identity,
              pcm=m['pcm'],asr=speech['model'],version=VERSION,total=len(plan),rows=[],complete=False)
    for i,s in enumerate(speech['rows']):
        sig=hashlib.sha256(str((VERSION,identity,s['heard'],points[i])).encode()+strips[i].tobytes()).hexdigest()
        prev=entries.get(i+1,{})
        answer=prev['decision'] if sig==prev.get('signature') else assess(strips[i],s['heard'])
        data['rows'].append(dict(scene=i+1,start=plan[i]['start'],samples=points[i],signature=sig,
                  decision=answer,pixels=pixels[i],audioFlags=s['flags'],passed=passed(answer,pixels[i])))
        if (i+1)%10==0 or i+1==len(plan):
            data['complete']=i+1==len(plan)
            data['passed']=sum(x['passed'] for x in data['rows'])
            save(out,data)
            progress(f"{doc} {i+1}/{len(plan)} · {data['passed']} passed")
    return data


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    parser.add_argument('--refresh',action='store_true')
    args=parser.parse_args()
    for p in sorted(ROOT.glob('*/index.json')):
        name=p.parent.name
        if args.docs and name not in args.docs:
            continue
        review(name,read_json(p),lambda x:print(x,flush=True),refresh=args.refresh)
