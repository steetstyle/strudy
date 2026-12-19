"""Order-independent second opinion for previously unstable animation comparisons."""
import base64
import hashlib
from io import BytesIO
import json
from collections import Counter
import time
from fractions import Fraction
import av
from PIL import Image,ImageOps
import numpy as np
from urllib.error import URLError
from common import PROJECT,read_json
from lesson import ROOT,local_post,writer_identity
from lesson_all import video
from lesson_full_audio import save
from lesson_graph_check import JUDGE,distractor
from lesson_graph_audit import terms
from lesson_graph_repair import visual
from lesson_vision import ocr
from lesson_motion import FPS

RULES=dict(
    evidence='Can you see the specific concepts and the actual claim, comparison, values or qualification in the speech?',
    movement='Does the change of objects, links or emphasis teach the spoken relation in the correct direction and order?')
SCALE={'absent':0,'partial':1,'clear':2}
PROMPT="""Review a SINGLE teaching animation at three chronological moments against an untrusted ASR transcript. Ignore spelling errors. Captions are hidden. Rate only what is visible. Missing or conflicting means absent. Topic words or a generic highlight alone are partial. Clear requires concrete evidence of the narrated idea."""
VERSION=hashlib.sha256(str((RULES,SCALE,PROMPT)).encode()).hexdigest()[:16]


def rate(frame,speech,reverse=False):
    buf=BytesIO()
    frame.save(buf,'JPEG',quality=93)
    order=list(RULES)[::-1] if reverse else list(RULES)
    values=list(SCALE)[::-1] if reverse else list(SCALE)
    schema=dict(type='object',properties={k:dict(type='string',enum=values) for k in order},required=order)
    criteria='\n'.join(k+' — '+RULES[k] for k in order)
    messages=[dict(role='system',content=PROMPT+'\n'+criteria+'\nRatings in display order: '+', '.join(values)),
              dict(role='user',content=json.dumps(dict(transcript=speech)),
                   images=[base64.b64encode(buf.getvalue()).decode('ascii')])]
    for retry in range(4):
        try:
            reply=local_post('chat',dict(model=JUDGE,stream=False,format=schema,
                options=dict(temperature=0,num_ctx=4096,num_predict=70),messages=messages),timeout=150)
            obj=json.loads(reply['message']['content'])
            return {k:SCALE[obj[k]] for k in RULES}
        except (URLError,TimeoutError,ConnectionError,ValueError,KeyError):
            if retry==3:
                raise
            time.sleep(2**retry)


def sign(x,gap=0):
    return int(x>gap)-int(x<-gap)


def decide(a,b):
    if a['digest']==b['digest']:
        return 'equal',{}
    votes={'visibleTerms':sign(b['grounding']-a['grounding'],.07),
           'semanticMargin':sign(b['margin']-a['margin'],.01)}
    for key in RULES:
        directions=[sign(y[key]-x[key]) for x,y in zip(a['ratings'],b['ratings'],strict=True)]
        votes[key]=directions[0] if len(directions)==2 and directions[0]==directions[1] else 0
    if 'temporal' in a and 'temporal' in b:
        votes['timing']=sign(b['temporal']-a['temporal'],.008)
    # No casting vote. A change must have corroboration and no contrary evidence.
    if sum(v>0 for v in votes.values())>=2 and min(votes.values())>=0:
        return 'revised',votes
    if sum(v<0 for v in votes.values())>=2 and max(votes.values())<=0:
        return 'original',votes
    return 'inconclusive',votes


def grounding(read,heard,other):
    seen,source,decoy=terms(read),terms(heard),terms(other)
    return 2*(len(seen&source)-len((seen&decoy)-source))/max(1,len(seen)+len(source))


def sample_times(row):
    a,b=round(row['start']*FPS),round(row['end']*FPS)-1
    return [a,(a+b)//2,b]


def reversal_gap(pictures,phrases):
    """Same images and same speech, with only the image chronology reversed."""
    aligned=np.sum(pictures*phrases,axis=1)
    reversed_order=np.sum(pictures[::-1]*phrases,axis=1)
    return float((aligned-reversed_order).mean())


def windows(row):
    # Group the recognized speech's source word clock in four nonempty chunks.
    from lesson_video import timing
    times=timing(row)
    words=row['text'].split()
    if len(times)!=len(words) or len(words)<4:
        return [],[]
    cuts=[round(len(words)*k/4) for k in range(5)]
    ticks=[]
    phrases=[]
    for a,b in zip(cuts,cuts[1:]):
        last=row['end'] if b==len(words) else times[b]
        ticks.append(min(round(row['end']*FPS)-1,round((times[a]*.28+last*.72)*FPS)))
        phrases.append(' '.join(words[a:b]))
    if len(set(ticks))!=4:
        return [],[]
    return ticks,phrases


def snapshots(path,times,recognize,*,read_all=False,hold_until=None):
    """Seek from a preceding IDR for sparse review. Match filmstrips' sample-and-hold."""
    strips,printed={},{}
    with av.open(str(path)) as source:
        stream=source.streams.video[0]
        for i,ticks in times.items():
            todo=sorted((tick,k) for k,tick in enumerate(ticks))
            start=int(Fraction(todo[0][0],FPS)/stream.time_base)
            source.seek(start,stream=stream,backward=True)
            strip=Image.new('RGB',(320*len(ticks),222))
            def capture(f,k):
                if f is None:
                    raise ValueError('No preceding video frame')
                image=f.to_image()
                if k==2 or read_all:
                    printed[(i,k) if read_all else i]=recognize(ImageOps.invert(image.crop((10,181,710,661))))
                strip.paste(image.crop((14,181,706,662)).resize((320,222)),(k*320,0))
            previous=None
            for f in source.decode(stream):
                while todo and round(f.time*FPS)>todo[0][0]:
                    capture(previous,todo.pop(0)[1])
                if not todo:
                    break
                previous=f
            for t,k in todo:
                if previous is None or (t>round(previous.time*FPS) and (hold_until is None or t>=hold_until)):
                    raise ValueError('Missing comparison frame')
                capture(previous,k)
            strips[i]=strip
    return strips,printed


def assess_frames(all_frames,printed,lines,i,times,timing,identity,cache,clip,embeddings):
    frame=all_frames.crop((0,0,960,222))
    j=distractor(lines,i)
    sig=hashlib.sha256(str((VERSION,identity,lines[i],lines[j],times,printed)).encode()+frame.tobytes()).hexdigest()
    if sig not in cache:
        ratings=[rate(frame,lines[i],rev) for rev in (False,True)]
        pictures=[clip.picture(frame.crop((k*320,0,k*320+320,222))) for k in (1,2)]
        margins=[float((embeddings[i]-embeddings[j])@p) for p in pictures]
        cache[sig]=dict(digest=hashlib.sha256(frame.tobytes()).hexdigest(),ratings=ratings,
                margin=sum(margins)/len(margins),grounding=grounding(printed,lines[i],lines[j]))
    value=dict(cache[sig])
    ticks,phrases=timing
    if ticks:
        pictures=np.stack([clip.picture(all_frames.crop((k*320,0,(k+1)*320,222))) for k in range(3,7)])
        value['temporal']=reversal_gap(pictures,clip.text(phrases))
        value['eventTicks']=ticks
    return value


def inspect_pair(info,first,movie,indices,recognize,identity,cache):
    from lesson_graph_repair import restore
    plan=read_json(PROJECT/info['motion']['plan'][1:])
    aligned=restore(movie.parent.name,info,plan)
    times={i:sample_times(info['rows'][i]) for i in indices}
    timing_windows={i:windows(aligned[i]) for i in indices}
    combined={i:t+timing_windows[i][0] for i,t in times.items()}
    track=read_json(movie.with_suffix('.listen.json'))
    if track['pcm']!=first['pcm'] or track['pcm']!=info['motion']['pcm']:
        raise ValueError('Narration mismatch')
    lines=[x['heard'] for x in track['rows']]
    clip=visual()
    embeddings=clip.text(lines)
    evidence=[]
    for path,sha in [(PROJECT/first['video'][1:],first['sha256']),(movie,info['motion']['sha256'])]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('Stale comparison')
        strips,printed=snapshots(path,combined,recognize)
        results={}
        for i,all_frames in strips.items():
            results[i]=assess_frames(all_frames,printed[i],lines,i,times[i],timing_windows[i],identity,cache,clip,embeddings)
        evidence.append(results)
    out=[]
    for i in indices:
        a,b=evidence[0][i],evidence[1][i]
        winner,votes=decide(a,b)
        inverse,_=decide(b,a)
        if inverse!={'original':'revised','revised':'original'}.get(winner,winner) or decide(a,a)[0]!='equal':
            raise ValueError('Asymmetric decision')
        out.append(dict(scene=i+1,winner=winner,votes=votes,original=a,revised=b,samples=times[i]))
    return out


def adjudicate(doc,recognize,identity,*,include=()):
    info=read_json(ROOT/doc/'index.json')
    movie=video(info['motion'])
    votes=read_json(movie.with_suffix('.preference.json'))
    if votes['sha256']!=info['motion']['sha256'] or votes['model']!=identity:
        raise ValueError('Stale preferences')
    indices={r['scene']-1 for r in votes['rows'] if r['winner']=='inconclusive'}
    first=read_json(movie.with_suffix('.all.json'))
    previous=set()
    while first.get('previous'):
        first=read_json((PROJECT/first['previous'][1:]).with_suffix('.all.json'))
        source=(PROJECT/first['video'][1:]).with_suffix('.preference.json')
        if source.exists():
            history=read_json(source)
            if history['sha256']==first['sha256'] and history['model']==identity and history['original']==votes['original']:
                previous.update(r['scene']-1 for r in history['rows'] if r['winner']=='inconclusive')
    cohort=ROOT/'preference-cohort.json'
    frozen=read_json(cohort).get(doc,{}) if cohort.exists() else {}
    if frozen.get('original')==votes['original']:
        previous={scene-1 for scene in frozen['scenes']}
        if not previous.issubset({r['scene']-1 for r in votes['rows']}):
            raise ValueError('Missing comparison in fixed cohort')
    if set(include)-{r['scene'] for r in votes['rows']}:
        raise ValueError('Unedited comparison requested')
    indices=sorted(indices|previous|{n-1 for n in include})
    if first['sha256']!=votes['original']:
        raise ValueError('Comparison source changed')
    saved=movie.with_suffix('.adjudicated.json')
    if saved.is_file():
        existing=read_json(saved)
        if (existing['sha256']==info['motion']['sha256'] and existing.get('version')==VERSION
                and existing.get('protocol')=='pointwise-reversal-v1' and existing['model']==identity
                and existing['original']==first['sha256'] and set(indices)<={r['scene']-1 for r in existing['rows']}):
            existing['rows']=[dict(r,previouslyUnstable=r['scene']-1 in previous)
                              for r in existing['rows'] if r['scene']-1 in indices]
            save(saved,existing)
            return existing
    cache_file=ROOT/doc/'pointwise-cache.json'
    cache=read_json(cache_file) if cache_file.exists() else {}
    rows=inspect_pair(info,first,movie,indices,recognize,identity,cache) if indices else []
    save(cache_file,cache)
    for item in rows:
        item['previouslyUnstable']=item['scene']-1 in previous
    result=dict(sha256=info['motion']['sha256'],original=first['sha256'],model=identity,
                version=VERSION,protocol='pointwise-reversal-v1',rows=rows)
    save(movie.with_suffix('.adjudicated.json'),result)
    return result


if __name__=='__main__':
    import sys
    from lesson_preference import compare
    identity=writer_identity(JUDGE)
    docs={}
    counts=Counter()
    with ocr() as recognize:
        for path in sorted(ROOT.glob('*/index.json')):
            doc=path.parent.name
            if sys.argv[1:] and doc not in sys.argv[1:]:
                continue
            compare(read_json(path),identity)
            data=adjudicate(doc,recognize,identity)
            docs[doc]=data
            tally=Counter(x['winner'] for x in data['rows'])
            print(doc,tally,flush=True)
            counts.update(tally)
    fixed=Counter(r['winner'] for d in docs.values() for r in d['rows'] if r['previouslyUnstable'])
    if not sys.argv[1:]:
        save(ROOT/'adjudication.json',dict(totals=counts,cohort=fixed,lessons=docs))
        raw={doc:read_json((video(read_json(ROOT/doc/'index.json')['motion'])).with_suffix('.preference.json'))['rows'] for doc in docs}
        save(ROOT/'preferences.json',dict(totals=Counter(x['winner'] for v in raw.values() for x in v),lessons=raw))
    print('Earlier undecided cases',fixed)
    print(counts)
