"""Local-only candidate generation, independent testing and reversible publishing."""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import statistics
import tempfile
import time
from pathlib import Path

from common import read_json,PROJECT
from lesson import MODEL,ROOT,writer_identity
from lesson_all import current,evidence,full_check,record,signature,video
from lesson_contrast import inspect
from lesson_full_audio import save
from lesson_graph import design
from lesson_graph_check import JUDGE,filmstrips,judge
from lesson_graph_repair import prepare,publish,restore,verify_graph,visual,status,margin,preview
from lesson_motion import FPS
from lesson_motion_report import changed_pixels,holds
from lesson_relations import programs
from lesson_splice import combine,intervals,patch_scene


def candidates(row,identity):
    # The local planner extracts the content. Do not replace a specialized
    # algorithm with a generic text diagram.
    base=deepcopy(row)
    if not base.get('graph') or base['graph'].get('core'):
        design([base],identity)
    if base['graph'].get('core'):
        yield prepare(base)
        return
    seen=set()
    for mode in (False,True):
        for option in programs(base,identity,context=mode):
            graph=option['graph']
            key=(graph['geometry'],tuple(p['label'] for p in graph['parts']))
            if key not in seen and graph!=row.get('graph'):
                seen.add(key)
                yield prepare(option)
    if base['graph']!=row.get('graph'):
        yield prepare(base)


def critiqued(row,identity,strip):
    from lesson_graph_refine import critique
    from lesson_graph import polish,evidence_map,relation_program,focus_program
    obj=critique(strip,row['text'])
    fresh=deepcopy(row)
    design([fresh],identity,corrections=[obj])
    yield prepare(fresh)
    if fresh['graph']['core']:
        return
    alt=deepcopy(row)
    design([alt],identity,alternate=True,corrections=[obj])
    yield prepare(alt)
    for build in (polish,evidence_map,relation_program,focus_program):
        proposal=build(deepcopy(fresh))
        if proposal and not (proposal['graph']['revision']==4 and len(proposal['graph']['parts'])<2):
            yield prepare(proposal)


def rank(row,identity,targets,base,strip=None,reason=None):
    clip=visual()
    options=[]
    proposals=candidates(row,identity) if strip is None else critiqued(row,identity,strip)
    if reason in ('sequence','grouped'):
        from lesson_sequence import plans
        proposals=(prepare(x) for x in plans(row,identity,grouped=reason=='grouped'))
    elif reason:
        from lesson_director import direct
        proposals=(prepare(x) for x in direct(row,reason))
    seen=set()
    for pick in proposals:
        key=str(pick['graph'])
        if key in seen or pick['graph']==row.get('graph'):
            continue
        seen.add(key)
        verify_graph(pick)
        try:
            sample=preview(pick)
        except ValueError:
            continue
        score=margin(clip,sample,targets)
        if score<base-.025 or score<=0:
            continue
        options.append((score,pick))
    return sorted(options,key=lambda pair:-pair[0])


def search(i,row,identity,lines,original,contrast,keys,parent,info,folder,log,progress,strip=None,third=False,following=None):
    base=contrast['margin']
    # Dynamic quantization depends on the rest of a batch. Use the same
    # document and order as the initial and final CLIP measurements.
    targets=visual().text(lines)[[i,contrast['alternative']-1]]
    reason=(original['verdict'] if original['verdict']!='consistent' else 'low visual similarity') if third else None
    if third in ('sequence','precision','restore'):
        reason='sequence'
    elif third in ('grouped','joint'):
        reason='grouped'
    options=rank(row,identity,targets,base,strip,reason)
    progress(f"Scene {i+1} · {original['verdict']} · {len(options)} candidates")
    for n,(score,pick) in enumerate(options):
        points=evidence(pick)
        try:
            quality=4 if third in ('precision','grouped','joint') else 18
            if pick['graph'].get('geometry','').startswith('percent_'):
                quality=1  # Preserve small numeric labels and thin percentage tracks.
            patch=patch_scene(parent,info,pick,keys,folder/f'{i}-{n}',qp=quality,
                              following=following if third=='restore' else None)
        except ValueError as exc:
            log.append(dict(accepted=False,reason=str(exc)))
            continue
        if points[0]<patch['start']:
            log.append(dict(accepted=False,reason='Evidence precedes the first cue'))
            continue
        strip=filmstrips(patch['file'],{i:points})[i]
        pixels=changed_pixels(patch['file'],[pick])[0]
        actual=margin(visual(),strip,targets)
        entry=dict(geometry=pick['graph'].get('geometry',pick['graph']['structure']),margin=actual,grouping=pick['graph'].get('grouping'),
                   frames=hashlib.sha256(strip.tobytes()).hexdigest(),
                   preview=score,pixels=pixels,accepted=False)
        log.append(entry)
        if pixels<120 or actual<base-.025 or actual<=0:
            continue
        decision=judge(strip,lines,i)
        entry.update(result=decision,accepted=status(decision,pixels)=='consistent')
        if entry['accepted']:
            progress(f"Scene {i+1} · replacement verified")
            return patch,pick
    return None


def replay(movie,plan,lines,report,replaced,cache):
    """Decode the entire new movie. Reuse a vote only for identical sampled pixels,
    transcript, alternatives, clock and model. Rejudge edited scenes after assembly."""
    rows=report['rows']
    times={i:evidence(r) if i in replaced else rows[i]['samples'] for i,r in enumerate(plan)}
    strips=filmstrips(movie,times)
    pixels=changed_pixels(movie,plan)
    fresh=[]
    clip=visual()
    targets=clip.text(lines)
    margins=[]
    for i,r in enumerate(plan):
        strip=strips[i]
        sig=signature(report['identity'],lines,i,times[i],strip)
        if sig not in cache:
            cache[sig]=judge(strip,lines,i)
        answer=cache[sig]
        item=record(i,answer,sig,times[i],pixels[i],r['style'],r['start'])
        item['rejudged']=sig!=rows[i]['signature']
        fresh.append(item)
        j=answer['alternative']-1
        if not item['rejudged']:
            margins.append(None)
        else:
            own,other=targets[[i,j]]@clip.picture(strip.crop((640,0,960,222)))
            margins.append(dict(scene=i+1,alternative=j+1,own=float(own),other=float(other),margin=float(own-other)))
    return fresh,margins


def regressions(before,after,old_scores,scores,edited):
    failed=set()
    for i,(a,b,s,t) in enumerate(zip(before,after,old_scores,scores,strict=True)):
        if b['pixels']<120 or ((i in edited or a['verdict']=='consistent') and b['verdict']!='consistent'):
            failed.add(i)
        if s['margin']>0 and t['margin']<=0:
            failed.add(i)
        if i in edited and (t['margin']<=0 and s['margin']<=0 or t['margin']<s['margin']-.025):
            failed.add(i)
    return failed


def controls(rows):
    return [dict(scene=r['scene'],time=r['samples'][0]/FPS,style=r['style'],verdict=r['verdict']) for r in rows]


def commit(doc,info,plan,rows,td,checks,full,sound,contrast):
    old=info['motion']
    audit=read_json(PROJECT/old['audit'][1:])['rows'] if old.get('audit') else []
    subset={}
    for r in audit:
        item=full['rows'][r['scene']-1]
        r.setdefault('layoutPass',r['after'])
        r.setdefault('replayBefore',r['after'])
        r.update(after=item['result'],verdict=item['verdict'],afterPixels=item['pixels'],samples=item['samples'])
        subset[str(r['scene'])]={k:item[k] for k in ('signature','result','pixels','verdict')}
    history=dict(sha256=checks['sha256'],identity=full['identity'],model=JUDGE,results=subset)
    gaps=holds(td/'lesson.mp4')
    review=dict(sha256=checks['sha256'],judge=JUDGE,rows=controls(full['rows']),
        longestHold=round(max(gaps),3),holdsOverSix=sum(x>=6 for x in gaps),medianHold=round(statistics.median(gaps),3))
    prefix=Path(info['video']).stem+'-graph-'+checks['sha256'][:12]
    movie=ROOT/doc/(prefix+'.mp4')
    full.update(video='/'+movie.relative_to(PROJECT).as_posix(),sha256=checks['sha256'])
    if checks['pcm']!=sound['pcm']:
        raise ValueError('Refuse changed sound')
    listen=dict(sound,source=movie.name,sha256=checks['sha256'],recognizedFrom=sound['sha256'])
    publish(doc,info,plan,rows,td,checks,audit,review,sidecars={
        'all.json':full,'listen.json':listen,'replay.json':history,
        'contrast.json':dict(sha256=checks['sha256'],rows=contrast)})


def repair(doc,progress=print):
    """Production entry point shared by Studio and the command-line producer."""
    from lesson_all_report import update
    from lesson_certify import certify_all
    from lesson_preference import compare
    for stage,mode in enumerate((False,False,True,'sequence','precision','restore','grouped','joint')):
        if stage:
            progress('Revisiting the unresolved scenes with local models')
        result=repair_pass(doc,progress,second=stage==1,third=mode)
        info=read_json(ROOT/doc/'index.json')
        checked=read_json(video(info['motion']).with_suffix('.contrast.json'))
        if result['confirmed']==result['total'] and all(r['margin']>0 for r in checked['rows']):
            break
    progress('Replaying the published audio and checking the visible evidence')
    certify_all([doc])
    progress('Comparing the edits in both presentation orders')
    identity=writer_identity(JUDGE)
    if compare(info,identity):
        from lesson_adjudicate import adjudicate
        from lesson_events import review as review_events,collect
        from lesson_vision import ocr
        with ocr() as recognize:
            review=adjudicate(doc,recognize,identity)
            if any(row['winner']=='original' for row in review['rows']):
                progress('Testing two local revisions against both prior editions')
                result=repair_pass(doc,progress,third='preference')
                info=read_json(ROOT/doc/'index.json')
                if review['sha256']!=info['motion']['sha256']:
                    certify_all([doc])
                    compare(info,identity)
                    adjudicate(doc,recognize,identity)
            progress('Checking timed speech events and blind descriptions')
            events=review_events(doc,recognize,identity)
            if any(r['prior']=='inconclusive' and r['winner']=='original' for r in events['rows']):
                progress('Retesting revisions flagged by the event review')
                result=repair_pass(doc,progress,third='event-loss')
                info=read_json(ROOT/doc/'index.json')
                if events['sha256']!=info['motion']['sha256']:
                    certify_all([doc])
                    compare(info,identity)
                    adjudicate(doc,recognize,identity)
                    events=review_events(doc,recognize,identity)
            # Bound the automatic pass for low-confidence comparisons. The
            # original lesson and the immediately preceding cut must both lose.
            if any(r['winner']=='inconclusive' for r in events['rows']):
                from lesson_conflicts import selection
                parent=video(info['motion'])
                initial=selection(doc,parent,read_json(parent.with_suffix('.adjudicated.json')))
                for mode in ('conflicts','retry-conflicts','comparisons','boards'):
                    pending={r['scene'] for r in events['rows'] if r['winner']=='inconclusive' and r['scene']-1 in initial}
                    if not pending:
                        break
                    if mode=='comparisons':
                        from lesson_quantity_map import shape
                        pending={n for n in pending if shape(info['rows'][n-1]['text'].split())}
                        if not pending:
                            continue
                    progress(f'Resolving conflicting evidence in {len(pending)} scenes')
                    result=repair_pass(doc,progress,third=mode,only=pending)
                    info=read_json(ROOT/doc/'index.json')
                    if events['sha256']!=info['motion']['sha256']:
                        certify_all([doc])
                        compare(info,identity)
                        adjudicate(doc,recognize,identity,include=pending)
                        events=review_events(doc,recognize,identity,include=pending)
        collect()
    update()
    return result


def repair_pass(doc,progress=print,*,second=False,third=False,only=None):
    info=read_json(ROOT/doc/'index.json')
    m=info['motion']
    parent=video(m)
    path=parent.with_suffix('.all.json')
    before=read_json(path) if path.is_file() else {}
    if not current(info,before):
        before=full_check(doc,info,progress)
    if before['identity']!=writer_identity(JUDGE) or hashlib.sha256(parent.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Changed model or movie')
    if before['audioFlags']:
        raise ValueError('Speech needs review before revising diagrams')
    cpath=parent.with_suffix('.contrast.json')
    contrast=read_json(cpath) if cpath.exists() else inspect(info)
    if contrast['sha256']!=m['sha256']:
        raise ValueError('Stale semantic evidence')
    old=contrast['rows']
    sound=read_json(parent.with_suffix('.listen.json'))
    if sound['sha256']!=m['sha256'] or sound['pcm']!=m['pcm']:
        raise ValueError('Stale ASR')
    lines=[x['heard'] for x in sound['rows']]
    plan=read_json(PROJECT/m['plan'][1:])
    rows=restore(doc,info,plan)
    issues=[i for i,(r,s) in enumerate(zip(before['rows'],old,strict=True))
            if r['verdict']!='consistent' or s['margin']<=0]
    identity=writer_identity(MODEL)
    ledger=dict(source=m['sha256'],model=identity,judge=before['identity'],attempts={},cuts=[])
    resolving=third in ('conflicts','retry-conflicts','comparisons','boards','reconsider','context','examples')
    challenge=third in ('preference','event-loss') or resolving
    if challenge:
        from lesson_preferred_repair import search_rounds
        comparison=read_json(parent.with_suffix('.adjudicated.json'))
        if comparison['sha256']!=m['sha256'] or comparison['model']!=before['identity']:
            raise ValueError('Outdated comparison')
        losses={r['scene']-1:r for r in comparison['rows'] if r['winner']=='original'}
        if resolving:
            import lesson_conflicts
            unresolved=lesson_conflicts.selection(doc,parent,comparison)
            if third in ('reconsider','context','examples'):
                unresolved=lesson_conflicts.reconsider(doc,parent)
            losses={r['scene']-1:r for r in comparison['rows'] if r['scene']-1 in unresolved}
        if third=='event-loss':
            from lesson_events import PROTOCOL
            events=read_json(parent.with_suffix('.events.json'))
            if (events['protocol']!=PROTOCOL or any(events[k]!=comparison[k] for k in ('sha256','model','original'))):
                raise ValueError('Stale event comparison')
            lost={r['scene'] for r in events['rows'] if r['winner']=='original' and r['prior']=='inconclusive'}
            losses={r['scene']-1:r for r in comparison['rows'] if r['scene'] in lost and r['winner']=='inconclusive'}
        issues=sorted(losses)
        if only is not None:
            issues=[i for i in issues if i+1 in only]
    if third=='joint':
        # Only extend the edit to neighbors that actually lost approval in
        # the assembled movie. Keep the same gates for both replacements.
        rejected=parent.with_suffix('.grouped.json')
        prior=read_json(rejected) if rejected.exists() else {}
        if prior.get('source')!=m['sha256'] or prior.get('judge')!=before['identity']:
            return before
        links={i:i+1 for cut in prior['cuts'] for i in issues
               if i+1 in cut['replaced'] and i+2 in cut['failures'] and i+1<len(rows)}
        if not links:
            return before
        issues=sorted(set(links)|set(links.values()))
    suffix={'joint':'.joint.json','sequence':'.sequence.json','precision':'.precision.json','restore':'.clean-tail.json','grouped':'.grouped.json'}.get(third,
        '.directed.json' if third else '.critique.json' if second else '.attempts.json')
    ledger_path=parent.with_suffix('.challengers.json' if challenge else suffix)
    if resolving:
        ledger_path=parent.with_suffix('.'+third+'.json')
    images=filmstrips(parent,{i:before['rows'][i]['samples'] for i in issues}) if second and issues else {}
    progress(f"{doc} · {len(issues)} flagged for local revision")
    keys=intervals(parent,info)
    cache={r['signature']:r['result'] for r in before['rows']}
    fixed={r['scene']-1 for r in read_json(PROJECT/m['audit'][1:])['rows']} if m.get('audit') else set()
    accepted={}
    with tempfile.TemporaryDirectory(dir=ROOT/doc) as work:
        root=Path(work)
        for i in issues:
            log=ledger['attempts'][str(i+1)]=[]
            following=deepcopy(rows[i+1]) if i+1<len(rows) and third=='restore' else None
            if resolving:
                rounds={'conflicts':(1,2,3),'retry-conflicts':(4,),'comparisons':(5,),
                        'boards':(6,7,8,12,10,11),'reconsider':(6,7,8),'context':(12,9,10),'examples':(11,)}[third]
                choice=lesson_conflicts.search(i,rows[i],identity,lines,old[i],keys,parent,info,root,log,progress,
                                               losses[i],before['identity'],unresolved[i],rounds)
            elif challenge:
                choice=search_rounds(i,rows[i],identity,lines,old[i],keys,parent,info,root,log,progress,losses[i],before['identity'])
            else:
                choice=search(i,rows[i],identity,lines,before['rows'][i],old[i],keys,parent,info,root,log,progress,images.get(i),third,following)
            if choice:
                accepted[i]=choice
            save(ledger_path,ledger)
        while accepted:
            if third=='joint':
                paired={j for i,k in links.items() if i in accepted and k in accepted for j in (i,k)}
                accepted={i:choice for i,choice in accepted.items() if i in paired}
                if not accepted:
                    break
            td=root/f"cut-{len(ledger['cuts'])}"
            td.mkdir()
            updated=list(rows)
            for i,(_,pick) in accepted.items():
                updated[i]=pick
                if i not in fixed:
                    pick['fullRepair']=True
            movie,checks=combine(parent,[p for p,_ in accepted.values()],td,info)
            fresh,changed=replay(movie,updated,lines,before,accepted,cache)
            scores=[x or y for x,y in zip(changed,old,strict=True)]
            problems=regressions(before['rows'],fresh,old,scores,accepted)
            ledger['cuts'].append(dict(sha256=checks['sha256'],replaced=[i+1 for i in accepted],
                                       evidence={str(j+1):dict(result=fresh[j],margin=scores[j]['margin']) for j in problems},
                                       failures=[i+1 for i in sorted(problems)]))
            save(ledger_path,ledger)
            if problems:
                rejected={i for i,(patch,_) in accepted.items() if any(i==j or
                          patch['start']<=round(rows[j]['start']*FPS)<patch['stop'] for j in problems)}
                if not rejected:
                    raise ValueError('Unexpected change outside patch')
                for i in rejected:
                    del accepted[i]
                progress(f'Removing {len(rejected)} patches after replay')
                continue
            full=dict(before,rows=fresh,confirmed=sum(r['verdict']=='consistent' for r in fresh),
                      previous=before['video'],replaced=[i+1 for i in accepted])
            commit(doc,info,plan,updated,td,checks,full,sound,scores)
            progress(f"{doc} · published {len(accepted)} · {full['confirmed']}/{len(fresh)} confirmed")
            return full
    review=read_json(parent.with_suffix('.judge.json'))
    review.update(rows=controls(before['rows']))
    save(parent.with_suffix('.judge.json'),review)
    save(ledger_path,ledger)
    return before


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    parser.add_argument('--follow',action='store_true')
    parser.add_argument('--second',action='store_true')
    parser.add_argument('--third',action='store_true')
    parser.add_argument('--sequence',action='store_true')
    parser.add_argument('--precision',action='store_true')
    parser.add_argument('--clean-tail',action='store_true')
    parser.add_argument('--grouped',action='store_true')
    parser.add_argument('--joint',action='store_true')
    parser.add_argument('--preference',action='store_true')
    parser.add_argument('--event-loss',action='store_true')
    parser.add_argument('--conflicts',action='store_true')
    parser.add_argument('--retry-conflicts',action='store_true')
    args=parser.parse_args()
    for path in sorted(ROOT.glob('*/index.json')):
        name=path.parent.name
        if args.docs and name not in args.docs:
            continue
        if args.follow:
            for _ in range(720):
                info=read_json(path)
                target=video(info['motion']).with_suffix('.all.json')
                if target.exists() and current(info,read_json(target)):
                    result=read_json(target)
                    if not args.second or result.get('previous') or video(info['motion']).with_suffix('.attempts.json').exists() and len(read_json(video(info['motion']).with_suffix('.judge.json'))['rows'])==result['total']:
                        break
                time.sleep(5)
            else:
                raise TimeoutError('Missing baseline')
        mode='restore' if args.clean_tail else 'precision' if args.precision else 'sequence' if args.sequence else args.third
        advanced=next((value for active,value in ((args.event_loss,'event-loss'),(args.preference,'preference'),
                      (args.joint,'joint'),(args.grouped,'grouped')) if active),mode)
        repair_pass(name,lambda s:print(s,flush=True),second=args.second,
                    third='retry-conflicts' if args.retry_conflicts else 'conflicts' if args.conflicts else advanced)
