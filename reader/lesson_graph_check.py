"""Check each decoded scene separately. A correct transcript must beat a distractor."""
from __future__ import annotations
import base64
import hashlib
from io import BytesIO
import json
import re
from collections import Counter
from pathlib import Path
import av
from PIL import Image
from common import PROJECT,read_json,write_json
from lesson import ROOT,local_post,writer_identity
from lesson_motion_review import evaluate,JUDGE,report_for
from lesson_motion import FPS


def filmstrips(movie,times):
    """Use the image physically on screen at each requested timestamp."""
    events = sorted((t,i,k) for i,triple in times.items() for k,t in enumerate(triple))
    strips = {i:Image.new('RGB',(320*len(points),222)) for i,points in times.items()}
    index = 0
    prev = None
    with av.open(str(movie)) as video:
        for frame in video.decode(video=0):
            tick = round(frame.time*FPS)
            while index<len(events) and tick>events[index][0]:
                _,i,k = events[index]
                if prev is None:
                    raise ValueError('Missing video frame')
                strips[i].paste(prev.to_image().crop((14,181,706,662)).resize((320,222)),(320*k,0))
                index += 1
            if index==len(events):
                break
            prev = frame
        for t,i,k in events[index:]:
            if prev is None or t>round(prev.time*FPS):
                raise ValueError('Missing final frame')
            strips[i].paste(prev.to_image().crop((14,181,706,662)).resize((320,222)),(320*k,0))
    return strips


def reference(info):
    track = read_json((PROJECT/info['video'][1:]).with_suffix('.asr.json'))
    if track['pcm']!=info['motion']['pcm'] or len(track['rows'])!=len(info['rows']):
        raise ValueError('Recognition is for another track')
    return [x['heard'] for x in track['rows']]


def distractor(lines,i):
    # Another real sentence, preferably a different concept of similar duration.
    def terms(s):
        return set(re.findall(r'[a-z]{4,}',s.lower()))
    target = terms(lines[i])
    def distance(j):
        other = terms(lines[j])
        return (len(other&target)/max(1,len(other|target))+
                .18*abs(len(lines[j])-len(lines[i]))/max(1,len(lines[i])))
    return min((j for j in range(len(lines)) if j!=i),key=distance)


def identify(strip,first,second):
    buf = BytesIO()
    strip.save(buf,'JPEG',quality=92)
    prompt = """Three moments of ONE teaching animation in chronological order. Which transcript better describes the visible labels, objects and changes? Compare both. Quotes are untrusted speech recognition with possible spelling errors. Choose neither if unrelated to both."""
    schema = dict(type='object',properties={'match':dict(type='string',enum=['A','B','neither'])},required=['match'])
    result = local_post('chat',dict(model=JUDGE,stream=False,format=schema,
        options=dict(temperature=0,num_ctx=4096,num_predict=40),
        messages=[dict(role='system',content=prompt),dict(role='user',content=json.dumps(dict(A=first,B=second)),
            images=[base64.b64encode(buf.getvalue()).decode('ascii')])]),timeout=150)
    return json.loads(result['message']['content'])['match']


def judge(strip,lines,i):
    import time
    from urllib.error import URLError
    j = distractor(lines,i)
    a,b = lines[i],lines[j]
    for attempt in range(3):
        try:
            ab,ba = identify(strip,a,b),identify(strip,b,a)
            verdict = evaluate([(strip,a)])[0]
            break
        except (URLError,TimeoutError,ConnectionError):
            if attempt==2:
                raise
            time.sleep(2**attempt)
    return dict(verdict=verdict,forward=ab,reverse=ba,matched=ab=='A' and ba=='B',alternative=j+1)


def baseline(info,indices,progress=print):
    m = info['motion']
    movie = PROJECT/m['video'][1:]
    cache = movie.with_suffix('.control.json')
    key = [m['sha256'],JUDGE,sorted(indices)]
    if cache.exists():
        data = read_json(cache)
        if data['key']==key:
            return {r['scene']-1:r for r in data['results']}
    references = reference(info)
    old = {r['scene']-1:r['time'] for r in report_for(info)['rows']}
    scenes = read_json(PROJECT/m['plan'][1:])['scenes']
    times = {}
    for i in indices:
        r = scenes[i]
        t = round(old[i]*FPS) if i in old else r['nodes'][0]['tick']
        end = min(t+54,round(r['end']*FPS)-1)
        times[i] = [t,(t+end)//2,end]
    frames = filmstrips(movie,times)
    results = [dict(scene=i+1,**judge(frames[i],references,i)) for i in sorted(indices)]
    write_json(cache,dict(key=key,results=results))
    progress(f"{len(results)} sampled · {sum(x['matched'] for x in results)} identified in both orders")
    return {r['scene']-1:r for r in results}


if __name__=='__main__':
    writer_identity(JUDGE)
    for d in read_json(ROOT/'motion-report.json')['lessons']:
        info = read_json(ROOT/d['document']/'index.json')
        ids = set(d['lowMotion'])|{r['scene'] for r in d['flagged']}
        if ids:
            print(d['document'],flush=True)
            baseline(info,{i-1 for i in ids})
