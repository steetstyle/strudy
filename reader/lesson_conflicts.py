"""Resolve competing visual signals without changing the existing judges or speech."""
from functools import lru_cache
from contextlib import ExitStack
import atexit
from common import read_json,PROJECT
from lesson_all import evidence
from lesson_full_audio import save
from lesson_vision import ocr
from lesson_graph_check import judge,filmstrips
from lesson_graph_repair import preview,margin,status,visual
from lesson_motion_report import changed_pixels
from lesson_splice import patch_scene
from lesson_replan import diagnose,proposals
from lesson_adjudicate import assess_frames,decide,snapshots,sample_times,windows
from lesson_events import event_clock,observe,refine,nearest,PROTOCOL
from lesson_retrieval import rank_frames
from lesson_semantics import encoder
from lesson import ROOT

workers=ExitStack()
atexit.register(workers.close)


@lru_cache(maxsize=1)
def reader():
    return workers.enter_context(ocr())


def selection(doc,parent,comparison):
    path=parent.with_suffix('.events.json')
    data=read_json(path)
    if data['protocol']!=PROTOCOL or any(data[k]!=comparison[k] for k in ('sha256','model','original')):
        raise ValueError('Stale event review')
    fixed=ROOT/'conflict-cohort.json'
    cohort=read_json(fixed).get(doc,{}) if fixed.exists() else {}
    chosen=cohort.get('scenes') if cohort.get('original')==data['original'] else None
    return {r['scene']-1:r for r in data['rows'] if r['winner']=='inconclusive' and
            (chosen is None or r['scene'] in chosen) and 'ticks' in r}


def challenges(previous,current,measured,event):
    out={}
    for side in ('original','revised'):
        _,base=decide(previous[side],measured)
        verdict=refine(base,current[side],event)
        out[side]=dict(winner=verdict['winner'],votes=verdict['votes'])
    return out


def accepted(verdicts):
    return all(verdicts[k]['winner']=='revised' for k in ('original','revised'))


def reconsider(doc,parent):
    fixed=read_json(ROOT/'reconsider-cohort.json')[doc]
    old=read_json(ROOT/'conflict-cohort.json')[doc]
    baseline=PROJECT/old['video'][1:]
    events=read_json(parent.with_suffix('.events.json'))
    if events['original']!=old['original']:
        raise ValueError('Review no longer matches the frozen input')
    if events['sha256']!=fixed['sha256']:
        from lesson_conflict_report import chain
        chain(parent,PROJECT/fixed['video'][1:])
    def rows(suffix):
        data=read_json(baseline.with_suffix(suffix))
        if data['sha256']!=old['incumbent'] or data['model']!=events['model']:
            raise ValueError('Changed judge or comparison')
        return {r['scene']:r for r in data['rows']}
    prior,original=rows('.adjudicated.json'),rows('.events.json')
    out={r['scene']-1:dict(r,probe=fixed['clock'][str(r['scene'])],
                           reference=(prior[r['scene']],original[r['scene']]))
         for r in events['rows'] if r['scene'] in fixed['scenes']}
    if len(out)!=len(fixed['scenes']):
        raise ValueError('Incomplete cohort')
    return out


def probe_score(strip,clip,delta):
    return [float(clip.picture(strip.crop((k*320,0,(k+1)*320,222)))@delta) for k in range(4)]


def preview_probes(row,ticks,clip,delta):
    from lesson_diagrams import schedule,render
    from PIL import Image
    clock=schedule(row)
    times=[max((t for t in clock if t<=cue),default=clock[0]) for cue in ticks]
    images=dict(render(row,samples=set(times)))
    strip=Image.new('RGB',(1280,222))
    for k,t in enumerate(times):
        strip.paste(images[t].crop((14,181,706,662)).resize((320,222)),(320*k,0))
    return probe_score(strip,clip,delta)


def score(preview_score,strip,targets,clip):
    # Select layouts with useful evidence even before the last cue.
    mid=targets@clip.picture(strip.crop((320,0,640,222)))
    return min(preview_score, float(mid[0]-mid[1]))+.35*preview_score


def search(i,row,identity,lines,contrast,keys,parent,info,folder,log,progress,prior,judge_id,event,rounds):
    clip=visual()
    model=encoder()[0]
    vectors=clip.text(lines)
    texts=model.encode(lines)
    hard=nearest(lines,texts,i)
    if hard!=event['alternative']-1:
        raise ValueError('Changed transcript controls')
    targets=vectors[[i,contrast['alternative']-1]]
    times=sample_times(row)
    timing=windows(row)
    clock=event_clock(row)
    if clock[0]!=event['ticks']:
        raise ValueError('Changed timing')
    point=parent.parent/'pointwise-cache.json'
    extra=parent.parent/'event-cache.json'
    points=read_json(point)
    cache=read_json(extra)
    recognize=reader()
    finalists=[]
    failed=[]
    probe=event.get('probe')
    if probe:
        if probe['control']!=contrast['alternative'] or len(probe['ticks'])!=4:
            raise ValueError('Changed visual control')
        delta=targets[0]-targets[1]
        if min(rounds)>8:
            history=read_json(ROOT/'reconsider-cohort.json')[parent.parent.name]
            attempts=read_json((PROJECT/history['video'][1:]).with_suffix('.reconsider.json'))['attempts']
            for step in attempts[str(i+1)]:
                if step['attempts']:
                    last=step['attempts'][-1]
                    failed.append(dict(geometry=last['geometry'],outcome=last.get('reason') or last.get('verdicts')))
    if any(stage>=4 for stage in rounds):
        fixed=read_json(ROOT/'conflict-cohort.json').get(parent.parent.name,{})
        base=(PROJECT/fixed['video'][1:]) if fixed else parent
        ledger=base.with_suffix('.conflicts.json')
        if ledger.exists():
            for step in read_json(ledger)['attempts'].get(str(i+1),[]):
                if step['attempts']:
                    last=step['attempts'][-1]
                    issue=dict(geometry=last['geometry'],outcome=last.get('reason') or last.get('verdicts'))
                    if min(rounds)>8:
                        failed.insert(0,issue)
                    else:
                        failed.append(issue)
    for stage in rounds:
        hints=[dict(quarterMargins=probe['after']['margins'])] if probe else []
        groups,direction=diagnose(row,event,identity,failed+hints)
        step=dict(stage=stage,direction=direction,previews=[],attempts=[])
        log.append(step)
        shortlist=[]
        for pick in proposals(row,identity,groups,direction,stage):
            g=pick['graph']
            try:
                sample=preview(pick)
            except ValueError:
                continue
            own=margin(clip,sample,targets)
            record=dict(geometry=g['geometry'],group=g['grouping'],margin=own)
            step['previews'].append(record)
            value=own
            if own>0 and own>=contrast['margin']-.025:
                value=score(own,sample,targets,clip)
                if probe:
                    try:
                        margins=preview_probes(pick,probe['ticks'],clip,delta)
                    except ValueError:
                        continue
                    record['quarters']=margins
                    value+=sum(margins)/4+min(margins)*.35
            shortlist.append((own>0 and own>=contrast['margin']-.025,value,pick))
        progress(f"Scene {i+1} · round {stage} · {direction['problem']} · {len(shortlist)} previews")
        if not shortlist:
            continue
        limit={9:3,11:6,12:6}.get(stage,2)
        for n,(eligible,_,pick) in enumerate(sorted(shortlist,key=lambda x:x[:2],reverse=True)[:limit]):
            if n and not eligible:
                break
            g=pick['graph']
            attempt=dict(geometry=g['geometry'],group=g['grouping'],accepted=False)
            step['attempts'].append(attempt)
            try:
                patch=patch_scene(parent,info,pick,keys,folder/f'{i}-replan-{stage}-{n}',qp=4)
                if times[0]<patch['start']:
                    attempt['reason']='Late frame'
                    continue
                strip=filmstrips(patch['file'],{i:evidence(pick)})[i]
                pixels=changed_pixels(patch['file'],[pick])[0]
                actual=margin(clip,strip,targets)
                attempt.update(pixels=pixels,margin=actual)
                if pixels<120 or actual<=0 or actual<contrast['margin']-.025:
                    attempt['reason']='Motion or similarity regression'
                    continue
                answer=judge(strip,lines,i)
                attempt['identification']=answer
                if status(answer,pixels)!='consistent':
                    attempt['reason']='Narration or movement unclear'
                    continue
                strips,printed=snapshots(patch['file'],{i:times+timing[0]+clock[0]+(probe['ticks'] if probe else [])},recognize,hold_until=patch['stop'])
                if probe:
                    marks=probe_score(strips[i].crop((15*320,0,19*320,222)),clip,delta)
                    attempt['quarters']=marks
                    if sum(marks)<=0:
                        attempt['reason']='Weak contextual match'
                        continue
                measured=assess_frames(strips[i],printed[i],lines,i,times,timing,judge_id,points,clip,vectors)
                save(point,points)
                new=observe(patch['file'],{i:clock},recognize,model,lines,{i:hard},judge_id,cache,texts,
                            hold_until=patch['stop'])[i]
                save(extra,cache)
                new['ranks']=rank_frames(strips[i].crop((7*320,0,15*320,222)),vectors,i)
            except ValueError as exc:
                attempt.update(reason=str(exc))
                continue
            refs=event.get('reference',(prior,event))
            verdicts=challenges(*refs,measured,new)
            passed=accepted(verdicts)
            if probe:
                latest=challenges(prior,event,measured,new)['revised']
                attempt['vsCurrent']=latest
                passed=passed and min(latest['votes'].values(),default=0)>=0
            attempt.update(verdicts=verdicts,accepted=passed,measured=measured,events=new)
            progress(f"Scene {i+1} · {g['geometry']} · "+' / '.join(v['winner'] for v in verdicts.values()))
            if passed:
                support=[sum(v['votes'].values()) for v in verdicts.values()]
                finalists.append(((min(support),sum(support),actual),patch,pick,attempt))
            # A full measurement drives the next independently planned layout.
            if stage<4 or passed:
                break
        if step['attempts']:
            last=step['attempts'][-1]
            failed.append(dict(geometry=last['geometry'],outcome=last.get('reason') or last.get('verdicts')))
        if finalists and stage>=2:
            break
    if finalists:
        _,patch,pick,record=max(finalists,key=lambda x:x[0])
        record.update(selected=True)
        return patch,pick
