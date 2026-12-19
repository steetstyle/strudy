"""Cross-check ambiguous edits at speech events and against a related transcript."""
from collections import Counter
import hashlib
from urllib.error import URLError
import time

from common import read_json,PROJECT
from lesson import ROOT,writer_identity
from lesson_all import video
from lesson_adjudicate import snapshots,sign,windows
from lesson_blind import retrieve,retrieval_vote
from lesson_graph_check import JUDGE,identify,distractor
from lesson_graph_repair import restore
from lesson_semantics import encoder
from lesson_full_audio import save
from lesson_vision import ocr
from lesson_motion import FPS
from local_summary import BI,CROSS

PROTOCOL='event-review-v2'
def nearest(lines,vectors,i):
    # Pick once from audio alone. Both versions see the same alternatives.
    easy=distractor(lines,i)
    choices=[j for j in range(len(lines)) if j not in (easy,i) and lines[j]!=lines[i]]
    return max(choices,key=lambda j:float(vectors[i]@vectors[j]),default=None)


def recognize_pair(frame,a,b):
    for attempt in range(3):
        try:
            return [identify(frame,a,b),identify(frame,b,a)]
        except (TimeoutError,URLError,ConnectionError):
            if attempt==2:
                raise
            time.sleep(2**attempt)


def event_clock(row):
    from lesson_video import timing
    ticks,phrases=windows(row)
    if not ticks:
        return [],[]
    times=timing(row)+[row['end']]
    bounds=[times[round((len(times)-1)*k/4)] for k in range(5)]
    probes=[min(round(row['end']*FPS)-1,round(FPS*(a*(1-p)+b*p)))
            for p in (.52,.92) for a,b in zip(bounds,bounds[1:])]
    return (probes,phrases) if len(set(probes))==8 else ([],[])


def support(model,phrases,labels):
    # Compare every visible observation with all four parts of the same speech.
    # Keep both on-time relevance and the gain over shuffled timing.
    pairs=[(p,label) for label in labels for p in phrases]
    scores=model.scores(pairs)
    relevant=[]
    alignment=[]
    for k,label in enumerate(labels):
        values=scores[4*k:4*k+4] if label.strip() else [-12.]*4
        own=values[k%4]
        relevant.append(own)
        alignment.append(own-(sum(values)-own)/3)
    return dict(relevance=relevant,alignment=alignment)


def stable_delta(a,b,threshold):
    diff=[y-x for x,y in zip(a,b,strict=True)]
    if len(diff)!=8:
        return 0
    votes=[]
    for phase in (diff[:4],diff[4:]):
        # A single especially readable frame must never carry the verdict.
        direction=sign(sum(phase)/4,threshold)
        votes.append(direction if sum(x*direction>0 for x in phase)>=3 else 0)
    return votes[0] if votes[0]==votes[1] else 0


def match(pair):
    return {('A','B'):1,('B','A'):-1,('neither','neither'):-1}.get(tuple(pair))


def contrast(a,b):
    x,y=match(a['answers']),match(b['answers'])
    return 0 if x is None or y is None else sign(y-x)


def resolve(votes):
    # Repeated tests of the same channel do not count as independent evidence.
    groups=[('visibleTerms','eventSupport'),('semanticMargin','timing','lessonRank'),
            ('evidence','movement','hardMatch','blindRetrieval')]
    positive=sum(any(votes.get(k)==1 for k in keys) for keys in groups)
    negative=sum(any(votes.get(k)==-1 for k in keys) for keys in groups)
    if positive>=2 and negative==0:
        return 'revised'
    if negative>=2 and positive==0:
        return 'original'
    return 'inconclusive'


def refine(base,a,b):
    votes=dict(base,hardMatch=contrast(a,b))
    first=resolve(votes)
    relevance=stable_delta(a['relevance'],b['relevance'],1.)
    sync=stable_delta(a['alignment'],b['alignment'],.7)
    if any(sum(bool(s.strip()) for s in item['labels'][k:k+4])<3
           for item in (a,b) if 'labels' in item for k in (0,4)):
        relevance=0
    votes['eventSupport']=relevance if relevance and sync in (0,relevance) else 0
    second=resolve(votes)
    votes['blindRetrieval']=retrieval_vote(a.get('blind',[]),b.get('blind',[]))
    third=resolve(votes)
    votes['lessonRank']=stable_delta(a.get('ranks',[]),b.get('ranks',[]),.10)
    return dict(contrastRound=first,supportRound=second,blindRound=third,winner=resolve(votes),votes=votes)


def observe(path,times,recognize,model,lines,indices,identity,cache,vectors,*,hold_until=None):
    frames,printed=snapshots(path,{i:x[0] for i,x in times.items()},recognize,read_all=True,hold_until=hold_until)
    out={}
    for i,(ticks,phrases) in times.items():
        j=indices[i]
        # Early, central and final events. No headers or running captions.
        frame=frames[i].crop((0,0,960,222))
        for k,col in enumerate((4,6,7)):
            frame.paste(frames[i].crop((320*col,0,320*(col+1),222)),(320*k,0))
        labels=[printed[i,k] for k in range(len(ticks))]
        key=hashlib.sha256(str((PROTOCOL,BI,CROSS,identity,lines[i],lines[j],ticks,phrases,labels)).encode()+frame.tobytes()).hexdigest()
        if key not in cache:
            cache[key]=dict(answers=recognize_pair(frame,lines[i],lines[j]),labels=labels,
                            **support(model,phrases,labels))
        out[i]=dict(cache[key],signature=key)
        out[i]['blind']=retrieve(frames[i],labels,model,vectors,i,j,identity,cache)
    return out


def review(doc,recognize,identity,*,include=()):
    info=read_json(ROOT/doc/'index.json')
    m=info['motion']
    movie=video(m)
    previous=read_json(movie.with_suffix('.adjudicated.json'))
    if previous['model']!=identity or previous['sha256']!=m['sha256']:
        raise ValueError('Stale adjudication')
    ref=read_json(movie.with_suffix('.all.json'))
    while ref.get('previous'):
        ref=read_json((PROJECT/ref['previous'][1:]).with_suffix('.all.json'))
    source=PROJECT/ref['video'][1:]
    track=read_json(movie.with_suffix('.listen.json'))
    if ref['sha256']!=previous['original'] or ref['pcm']!=track['pcm'] or track['pcm']!=m['pcm'] or track['sha256']!=m['sha256']:
        raise ValueError('Edition mismatch')
    fixed=ROOT/'event-cohort.json'
    cohort=read_json(fixed).get(doc,{}) if fixed.exists() else {}
    membership=cohort['scenes'] if cohort.get('original')==ref['sha256'] else {}
    if not set(membership)<={str(r['scene']) for r in previous['rows']}:
        raise ValueError('Missing frozen event comparisons')
    rows=[r for r in previous['rows'] if r['winner'] in ('inconclusive','original') or
          str(r['scene']) in membership or r['scene'] in include]
    lines=[x['heard'] for x in track['rows']]
    aligned=restore(doc,info,read_json(PROJECT/m['plan'][1:]))
    # Reuse measurements only for the same decoded editions, model, audio,
    # alternatives, event clock, rubric votes and frozen cohort membership.
    for path,sha in ((source,ref['sha256']),(movie,m['sha256'])):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('Changed media')
    key=hashlib.sha256(str((PROTOCOL,identity,BI,CROSS,ref['sha256'],m['sha256'],lines,rows,
                            membership,[event_clock(aligned[r['scene']-1]) for r in rows])).encode()).hexdigest()
    target=movie.with_suffix('.events.json')
    if target.exists():
        saved=read_json(target)
        if saved.get('key')==key and [r['scene'] for r in saved['rows']]==[r['scene'] for r in rows]:
            return saved
    model=encoder()[0]
    vectors=model.encode(lines)
    hard={r['scene']-1:nearest(lines,vectors,r['scene']-1) for r in rows}
    clock={i:event_clock(aligned[i]) for i,j in hard.items() if j is not None}
    clock={i:p for i,p in clock.items() if p[0]}
    store=ROOT/doc/'event-cache.json'
    cache=read_json(store) if store.exists() else {}
    from lesson_retrieval import ranks
    rankings=ranks(movie,source,{i:c[0] for i,c in clock.items()},lines)
    evidence=[]
    for path in (source,movie):
        evidence.append(observe(path,clock,recognize,model,lines,hard,identity,cache,vectors))
        save(store,cache)
    results=[]
    for row in rows:
        i=row['scene']-1
        entry=dict(scene=i+1,prior=row['winner'],previouslyUnstable=row['previouslyUnstable'])
        entry['cohort']=membership.get(str(i+1))
        if i in clock:
            a,b=[x[i] for x in evidence]
            a['ranks'],b['ranks']=rankings[i]
            decision=refine(row['votes'],a,b)
            inverse=refine({k:-v for k,v in row['votes'].items()},b,a)
            if inverse['winner']!={'revised':'original','original':'revised'}.get(decision['winner'],decision['winner']):
                raise ValueError('Order-dependent decision')
            entry.update(**decision,original=a,revised=b,alternative=hard[i]+1,ticks=clock[i][0],phrases=clock[i][1])
        else:
            entry.update(winner='inconclusive',contrastRound='inconclusive',supportRound='inconclusive',
                         blindRound='inconclusive',votes=row['votes'],reason='Insufficient timing or speech')
        results.append(entry)
    result=dict(protocol=PROTOCOL,model=identity,original=ref['sha256'],sha256=m['sha256'],key=key,rows=results)
    save(target,result)
    return result


def collect():
    """Refresh the global index from published, edition-matched sidecars."""
    docs={}
    for path in sorted(ROOT.glob('*/index.json')):
        info=read_json(path)
        if not info.get('motion'):
            continue
        movie=video(info['motion'])
        target=movie.with_suffix('.events.json')
        if not target.exists():
            continue
        result=read_json(target)
        data=read_json(movie.with_suffix('.adjudicated.json'))
        if result.get('protocol')!=PROTOCOL or result['sha256']!=info['motion']['sha256'] or any(
                data[k]!=result[k] for k in ('sha256','original','model')):
            raise ValueError('Stale event index')
        docs[path.parent.name]=result
    totals={}
    for cohort in ('inconclusive','original'):
        totals[cohort]={}
        for key in ('prior','contrastRound','supportRound','blindRound','winner'):
            counts=Counter(r[key] for d in docs.values() for r in d['rows'] if r['cohort']==cohort)
            totals[cohort][key]=counts
    save(ROOT/'events.json',dict(protocol=PROTOCOL,totals=totals,lessons=docs))
    return totals


if __name__=='__main__':
    import sys
    from lesson_adjudicate import adjudicate
    from lesson_preference import compare
    identity=writer_identity(JUDGE)
    docs={}
    with ocr() as recognize:
        paths=sorted(ROOT.glob('*/index.json'))
        if sys.argv[1:]:
            paths=[ROOT/doc/'index.json' for doc in sys.argv[1:]]
        for path in paths:
            doc=path.parent.name
            if not compare(read_json(path),identity):
                continue
            adjudicate(doc,recognize,identity)
            result=review(doc,recognize,identity)
            docs[doc]=result
            print(doc,Counter(r['winner'] for r in result['rows']),flush=True)
    print(collect())
