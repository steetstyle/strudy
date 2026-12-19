"""Keep only encoded improvements that preserve every previously accepted scene."""
from __future__ import annotations
from functools import partial
from pathlib import Path
import argparse
import hashlib
import statistics
import tempfile

from common import PROJECT,read_json,write_json
from lesson import ROOT,MODEL,writer_identity
from lesson_motion import FPS
from lesson_relations import programs
from lesson_graph_refine import splice
from lesson_graph_repair import (restore,instants,verify_graph,preview,visual,margin,
                                  prepare,publish,encode_checked,status)
from lesson_graph_check import JUDGE,reference,judge,distractor,filmstrips
from lesson_motion_review import report_for
from lesson_motion_report import changed_pixels,holds
from lesson_replay import measure


def choose(row,identity,lines,i,original,progress):
    if row['graph'].get('core'):
        return [],[]
    candidates = programs(row,identity)
    clip = visual()
    targets = clip.text([lines[i],lines[distractor(lines,i)]])
    base = margin(clip,original,targets)
    log,accepted = [],[]
    def alternatives():
        yield from candidates
        if not accepted and not any(r['graph']['structure']=='context' for r in candidates):
            yield from programs(row,identity,context=True)
    for candidate in alternatives():
        prepare(candidate)
        verify_graph(candidate)
        if candidate['graph']['parts'][0]['tick']>=round(candidate['end']*FPS)-1:
            continue
        strip = preview(candidate)
        score = margin(clip,strip,targets)
        decision = judge(strip,lines,i)
        g = candidate['graph']
        ok = decision['matched'] and decision['verdict']=='consistent' and score>=base-.025
        progress(f"Scene {i+1} · {g['structure']} / {g['geometry']} · {decision['forward']}{decision['reverse']} · {score:.3f} · {ok}")
        log.append(dict(graph=g,decision=decision,originalMargin=base,margin=score,accepted=ok))
        if ok:
            accepted.append((score,candidate))
    return [r for _,r in sorted(accepted,key=lambda x:-x[0])],log


def repair(doc,progress=print,*,preview_only=False):
    info = read_json(ROOT/doc/'index.json')
    m = info.get('motion',{})
    if not m.get('audit'):
        return
    parent = PROJECT/m['video'][1:]
    identity = writer_identity(JUDGE)
    original = measure(info,identity)
    pending = [int(k)-1 for k,v in original['results'].items() if v['verdict']!='consistent']
    if not pending:
        progress('All scenes confirmed')
        return
    plan = read_json(PROJECT/m['plan'][1:])
    audit = read_json(PROJECT/m['audit'][1:])
    details = {r['scene']-1:r for r in audit['rows']}
    review = report_for(info)
    rows = restore(doc,info,plan)
    lines = reference(info)
    old = filmstrips(parent,{i:details[i]['samples'] for i in pending})
    model = writer_identity(MODEL)
    choices,log = {},{}
    for i in pending:
        options,log[i+1] = choose(rows[i],model,lines,i,old[i],progress)
        if options:
            choices[i] = options
    record = dict(source=m['sha256'],model=model,judge=identity,scenes=log,encodings=[])
    path = parent.with_suffix('.layouts.json')
    write_json(path,record)
    if preview_only or not choices:
        return
    # The local judge must pass the original blind test on the encoded frames.
    # A different layout is tried only if the candidate fails after compression.
    previous_pass = {int(k)-1 for k,v in original['results'].items() if v['verdict']=='consistent'}
    for n in range(max(map(len,choices.values()))):
        for i,options in choices.items():
            rows[i] = options[min(n,len(options)-1)]
        times = {i:instants(rows[i]) if i in choices else r['samples'] for i,r in details.items()}
        with tempfile.TemporaryDirectory(dir=ROOT/doc) as folder:
            td = Path(folder)
            movie,checks = encode_checked(info,rows,td,progress,partial(splice,parent,rows,choices))
            pixels = changed_pixels(movie,rows)
            frames = filmstrips(movie,times)
            judged = {i:judge(frames[i],lines,i) for i in choices}
            def passed(i):
                return status(judged[i],pixels[i])=='consistent'
            if all(passed(i) for i in choices):
                for i in sorted(set(details)-set(choices)):
                    judged[i] = judge(frames[i],lines,i)
            good = {i for i in judged if passed(i)}
            record['encodings'].append(dict(sha256=checks['sha256'],results=judged,
                    lowMotion=[i+1 for i,k in enumerate(pixels) if k<120]))
            write_json(path,record)
            if min(pixels)<120 or not previous_pass<good or not set(choices)<=good:
                progress(f"Rejected cut · unconfirmed scenes {sorted(i+1 for i in judged if i not in good)}")
                continue
            by_scene = {r['scene']-1:r for r in review['rows']}
            results = {}
            for i,r in details.items():
                r.setdefault('replayBefore',original['results'][str(i+1)]['result'])
                r.setdefault('layoutPass',r['after'])
                r.update(after=judged[i],verdict=status(judged[i],pixels[i]),afterPixels=pixels[i],samples=times[i])
                by_scene[i].update(style=rows[i]['style'],time=times[i][0]/FPS,verdict=r['verdict'])
                sig = hashlib.sha256(str((identity,lines,i,times[i])).encode()+frames[i].tobytes()).hexdigest()
                results[str(i+1)] = dict(signature=sig,result=judged[i],pixels=pixels[i],verdict=r['verdict'])
            gaps = holds(movie)
            review.update(sha256=checks['sha256'],rows=[by_scene[k] for k in sorted(by_scene)],
                          longestHold=round(max(gaps),3),holdsOverSix=sum(x>=6 for x in gaps),
                          medianHold=round(statistics.median(gaps),3))
            publish(doc,info,plan,rows,td,checks,list(details.values()),review)
            new = read_json(ROOT/doc/'index.json')['motion']
            write_json((PROJECT/new['video'][1:]).with_suffix('.replay.json'),
                       dict(sha256=checks['sha256'],identity=identity,model=JUDGE,results=results))
            progress(f'Replayed and confirmed {len(good)}/{len(details)}')
            return


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    parser.add_argument('--preview',action='store_true')
    args = parser.parse_args()
    for name in args.docs or sorted(p.parent.name for p in ROOT.glob('*/index.json')):
        repair(name,lambda msg:print(name,msg,flush=True),preview_only=args.preview)
