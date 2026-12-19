"""Recheck motion cuts against the published narration, source times and local reviews."""
from collections import Counter
import hashlib
import statistics
from bisect import bisect_right
import av
import numpy as np
from common import PROJECT,read_json,write_json
from lesson import ROOT
from lesson_animate import current
from lesson_motion import FPS,align
from lesson_motion_review import report_for
from lesson_english import source


def holds(path):
    with av.open(str(path)) as movie:
        video = movie.streams.video[0]
        times = sorted(float(p.pts*p.time_base) for p in movie.demux(video) if p.pts is not None)
    return [b-a for a,b in zip(times,times[1:])]


def changed_pixels(movie, scenes):
    """Maximum changed samples vs. a scene's first image, excluding all captions and headers."""
    starts = [s['start'] for s in scenes]
    changes = [0]*len(starts)
    previous = None
    with av.open(str(movie)) as stream:
        for frame in stream.decode(video=0):
            i = bisect_right(starts,frame.time+.011)-1
            if i<0 or frame.time>scenes[i]['end']+.011:
                continue
            y = frame.planes[0]
            sample = np.ndarray((frame.height,y.line_size),np.uint8,buffer=y)[184:660:4,:720:4].astype(np.int16)
            if i!=previous:
                first,previous = sample,i
            else:
                changes[i] = max(changes[i],int(np.count_nonzero(np.abs(sample-first)>32)))
    return changes


def summarize(paths):
    old,new = [],[]
    documents = []
    styles,results,shapes,actions = (Counter() for _ in range(4))
    for path in paths:
        doc = path.parent.name
        data = read_json(path)
        if not current(data):
            raise ValueError('Pending animation '+doc)
        review = report_for(data)
        if not review:
            raise ValueError('Missing model review '+doc)
        m = data['motion']
        video = PROJECT/m['video'][1:]
        if (hashlib.sha256(video.read_bytes()).hexdigest()!=m['sha256']
                or m['pcm']!=data['review']['pcm']):
            raise ValueError('Stale media '+doc)
        movie_holds = holds(video)
        if len(movie_holds)+1!=m['frames']:
            raise ValueError('Frame loss')
        new.extend(movie_holds)
        old.extend(holds(PROJECT/data['video'][1:]))
        cues = (PROJECT/data['captions'][1:]).read_text(encoding='utf-8')
        scenes = read_json(PROJECT/m['plan'][1:])['scenes']
        changes = changed_pixels(video,scenes)
        mechanisms = []
        repairs = []
        replay_count = 0
        if m.get('audit'):
            report = read_json(PROJECT/m['audit'].lstrip('/'))
            if report['sha256']!=m['sha256']:
                raise ValueError('Stale motion repair report')
            repairs = report['rows']
            replay_file = video.with_suffix('.replay.json')
            if replay_file.exists():
                replay = read_json(replay_file)
                entries = replay['results']
                if replay['sha256']!=m['sha256'] or set(entries)!={str(r['scene']) for r in repairs}:
                    raise ValueError('Replay is for another cut or cohort')
                for r in repairs:
                    fresh = entries[str(r['scene'])]
                    if fresh['pixels']!=changes[r['scene']-1]:
                        raise ValueError('Replay motion measurement changed')
                    r.setdefault('layoutPass',r['after'])
                    r.setdefault('replayBefore',fresh['result'])
                    r.update(after=fresh['result'],verdict=fresh['verdict'],afterPixels=fresh['pixels'])
                for item in review['rows']:
                    if str(item['scene']) in entries:
                        item['verdict'] = entries[str(item['scene'])]['verdict']
                replay_count = len(entries)
            if {j+1 for j,s in enumerate(scenes) if s.get('graph') and not s.get('fullRepair')}!={r['scene'] for r in repairs}:
                raise ValueError('Missing repaired scene')
            if any(s.get('fullRepair') for s in scenes):
                from lesson_all import current as full_current
                full = read_json(video.with_suffix('.all.json'))
                if not full_current(data,full):
                    raise ValueError('Missing full review')
        for i,(r,s) in enumerate(zip(align(data,source(doc),cues),scenes,strict=True)):
            if (r['start'],r['end'])!=(s['start'],s['end']):
                raise ValueError('Mismatched timeline')
            if 'graph' in s:
                from lesson_graph_repair import verify_graph
                verify_graph(dict(r,graph=s['graph']))
            if 'at' in s:
                mechanisms.append(dict(scene=i+1,time=s['at']/FPS,style=s['style']))
                if not any(round(t*FPS)==s['at'] for t in r['times']):
                    raise ValueError('Untimed mechanism')
            for node in s['nodes']:
                a,b = node['span']
                if not (0<=a<b<=len(r['words'])
                        and ' '.join(r['words'][a:b]).strip('.,:; ')==node['label']
                        and node['tick']==max(node['cue'],round(r['times'][node['anchor']]*FPS))):
                    raise ValueError('Invalid source alignment')
                shapes[node['frame']+'/'+node['icon']]+=1
                actions[node['action']]+=1
        verdicts = Counter(v['verdict'] for v in review['rows'])
        results.update(verdicts)
        styles.update(m['styles'])
        documents.append(dict(document=doc,video=m['video'],seconds=data['duration'],scenes=len(scenes),
            repairs=repairs,rechecked=replay_count,
            lowMotion=[i+1 for i,n in enumerate(changes) if n<120],
            frames=m['frames'],drift=m['avError'],diagnostics=verdicts,mechanisms=mechanisms,
            flagged=[x for x in review['rows'] if x['verdict']!='consistent']))
    def stats(gaps):
        return dict(median=round(statistics.median(gaps),3),maximum=round(max(gaps),3),
                    atLeastSix=sum(v>=6 for v in gaps))
    total = dict(videos=len(documents),scenes=sum(styles.values()),styles=styles,
                 lowMotionScenes=sum(len(d['lowMotion']) for d in documents),
                 seconds=round(sum(d['seconds'] for d in documents),2),
                 frames=sum(d['frames'] for d in documents),maxDrift=max(d['drift'] for d in documents),
                 specialistScenes=sum(len(d['mechanisms']) for d in documents),
                 checks=sum(results.values()),verdicts=results,
                 distinctShapePairs=len(shapes),actions=actions,
                 frameIntervals=dict(revised=stats(old),animated=stats(new)))
    fixed = [r for d in documents for r in d['repairs']]
    def pass_count(order):
        def accepted(item):
            decision = next((item[k] for k in order if k in item),item['after'])
            return decision['matched'] and decision['verdict']=='consistent'
        return sum(accepted(r) for r in fixed)
    total['repair'] = dict(replayed=len(fixed),rechecked=sum(d['rechecked'] for d in documents),
        originalFlags=sum(r['flagged'] for r in fixed),
        rounds=[pass_count(keys) for keys in (
            ['before'],['firstPass','evidencePass','relationPass','labelPass','focusPass','layoutPass'],
            ['evidencePass','relationPass','labelPass','focusPass','layoutPass'],
            ['relationPass','labelPass','focusPass','layoutPass'],
            ['labelPass','focusPass','layoutPass'],['focusPass','layoutPass'],['layoutPass'],
            ['replayBefore'],[])],
        originalLow=sum(r['lowMotion'] for r in fixed),matchedBefore=sum(r['before']['matched'] for r in fixed),
        matchedAfter=sum(r['after']['matched'] for r in fixed),
        confirmed=sum(r['verdict']=='consistent' for r in fixed),
        originalFlagsConfirmed=sum(r['verdict']=='consistent' and r['flagged'] for r in fixed),
        originalLowConfirmed=sum(r['verdict']=='consistent' and r['lowMotion'] for r in fixed))
    return dict(totals=total,lessons=documents)


if __name__=='__main__':
    report = summarize(sorted(ROOT.glob('*/index.json')))
    write_json(ROOT/'motion-report.json',report,indent=2)
    if (ROOT/'review-report.json').is_file():
        from lesson_dashboard import dashboard
        still = read_json(ROOT/'review-report.json')
        dashboard(still['totals'],still['lessons'])
    print(report['totals'])
