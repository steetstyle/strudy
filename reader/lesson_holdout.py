"""Replay the original fixed probes and optionally test disjoint, unseen moments."""
from statistics import mean
from bisect import bisect_right
import av
import numpy as np
from common import PROJECT,read_json
from lesson import ROOT
from lesson_all import video
from lesson_adjudicate import snapshots,reversal_gap,windows,sample_times
from lesson_events import event_clock
from lesson_graph_repair import visual,restore
from lesson_graph_check import distractor
from lesson_video import timing
from lesson_motion import FPS
from lesson_full_audio import save


def packet_ticks(movie):
    with av.open(str(movie)) as stream:
        return sorted(round(p.pts*p.time_base*FPS) for p in stream.demux(stream.streams.video[0]) if p.pts is not None)


def extra_clock(row,exclude,fraction=.34,*,tracks=()):
    words=timing(row)+[row['end']]
    bounds=[words[round((len(words)-1)*k/4)] for k in range(5)]
    ticks=[]
    blocked=[{bisect_right(track,t) for t in exclude} for track in tracks]
    for a,b in zip(bounds,bounds[1:]):
        pool=range(round(a*FPS),round(b*FPS))
        def distance(t):
            # A different timestamp may still display the exact same held frame.
            reused=sum(bisect_right(track,t) in used for track,used in zip(tracks,blocked))
            return reused,abs(t-((1-fraction)*a+fraction*b)*FPS)
        nearest=min((t for t in pool if t not in exclude),key=distance,default=None)
        if nearest is None:
            return []
        ticks.append(nearest)
    return ticks


def probe(doc,cohort,*,fresh=False):
    info=read_json(ROOT/doc/'index.json')
    old=PROJECT/cohort['video'][1:]
    new=video(info['motion'])
    source=read_json(old.with_suffix('.all.json'))
    result=read_json(new.with_suffix('.all.json'))
    if source['sha256']!=cohort['incumbent'] or result['sha256']!=info['motion']['sha256'] or source['pcm']!=result['pcm']:
        raise ValueError('Inconsistent audio or video')
    frozen=ROOT/'reconsider-cohort.json'
    recent=read_json(frozen).get(doc,{}) if frozen.exists() else {}
    fixed=recent.get('clock',{})
    if fresh:
        old=PROJECT/recent['video'][1:]
        source=read_json(old.with_suffix('.all.json'))
        if source['sha256']!=recent['sha256'] or source['pcm']!=result['pcm']:
            raise ValueError('Changed pre-revision baseline')
    saved=new.with_suffix('.fresh.json' if fresh else '.holdout.json')
    if saved.exists() and not fixed:
        cached=read_json(saved)
        if (cached['sha256']==result['sha256'] and cached['original']==source['sha256']
                and [x['scene'] for x in cached['rows']]==cohort['scenes']):
            return cached
    rows=restore(doc,info,read_json(PROJECT/info['motion']['plan'][1:]))
    lines=[r['heard'] for r in read_json(new.with_suffix('.listen.json'))['rows']]
    clock={}
    tracks=[packet_ticks(p) for p in (old,new)] if fresh else []
    reused={}
    for n in cohort['scenes']:
        row=rows[n-1]
        prior=source['rows'][n-1]['samples']+result['rows'][n-1]['samples']
        used=set(prior+sample_times(row)+windows(row)[0]+event_clock(row)[0])
        if fixed:
            prior=fixed[str(n)]
            if prior['control']!=distractor(lines,n-1)+1:
                raise ValueError('Changed comparison sentence')
            used.update(prior['ticks'])
            times=extra_clock(row,used,.16,tracks=tracks) if fresh else prior['ticks']
            if fresh:
                reused[n]=[sum(bisect_right(track,t) in {bisect_right(track,u) for u in used}
                               for t in times) for track in tracks]
        else:
            times=extra_clock(row,used)
        if times:
            clock[n-1]=times
    clip=visual()
    targets=clip.text(lines)
    frames=[snapshots(p,clock,lambda _:None)[0] for p in (old,new)]
    results=[]
    for i,times in clock.items():
        j=distractor(lines,i)
        aligned=clip.text(windows(rows[i])[1])
        item=dict(scene=i+1,ticks=times,control=j+1)
        if fresh:
            item['reusedFrames']=reused[i+1]
        for name,images in zip(('before','after'),frames):
            features=np.stack([clip.picture(images[i].crop((k*320,0,k*320+320,222))) for k in range(4)])
            margins=features@(targets[i]-targets[j])
            item[name]=dict(margins=margins.tolist(),mean=float(margins.mean()),reverseGap=reversal_gap(features,aligned))
        results.append(item)
    if len(results)!=len(cohort['scenes']):
        raise ValueError('Incomplete visual coverage')
    output=dict(sha256=result['sha256'],original=source['sha256'],rows=results)
    save(saved,output)
    return output


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--exclude',nargs='*',default=[])
    parser.add_argument('--fresh',action='store_true')
    args=parser.parse_args()
    data={}
    for doc,c in read_json(ROOT/'conflict-cohort.json').items():
        if doc in args.exclude:
            continue
        data[doc]=probe(doc,c,fresh=args.fresh)
        print(doc,len(data[doc]['rows']),flush=True)
    items=[x for d in data.values() for x in d['rows']]
    totals={key:dict(scenes=len(items),positive=sum(x[key]['mean']>0 for x in items),
                     windows=sum(m>0 for x in items for m in x[key]['margins']),
                     mean=mean(x[key]['mean'] for x in items),orderSensitive=sum(x[key]['reverseGap']>0 for x in items),
                     reverseGap=mean(x[key]['reverseGap'] for x in items)) for key in ('before','after')}
    print(totals)
    if not args.exclude:
        save(ROOT/('conflict-fresh.json' if args.fresh else 'conflict-holdout.json'),dict(totals=totals,lessons=data))
