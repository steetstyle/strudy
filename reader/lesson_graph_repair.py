"""Grounded local diagram revision, with immutable candidates and replay of the encoded MP4."""
from __future__ import annotations

import argparse
from collections import Counter
import copy
from functools import lru_cache
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import av
from common import read_json,write_json,PROJECT,ffmpeg
from lesson import ROOT,MODEL,writer_identity
from lesson_english import source
from lesson_animate import encode,verify,current
from lesson_diagrams import render
from lesson_graph import design
from lesson_graph_check import JUDGE,baseline,reference,filmstrips,judge,distractor
from lesson_motion import FPS,align
from lesson_motion_report import changed_pixels,holds
from lesson_motion_review import report_for

REVISION = 1


def restore(doc,info,plan):
    s = source(doc)
    if info['fingerprint']!=s['fingerprint'] or info['language']!='en':
        raise ValueError('Source changed')
    rows = align(info,s,(PROJECT/info['captions'][1:]).read_text(encoding='utf-8'))
    for r,saved in zip(rows,plan['scenes'],strict=True):
        r.update(saved)
        r['metrics'] = [k for t,k in saved.get('values',[])]
        if 'at' in saved:
            r['trigger'] = next(i for i,t in enumerate(r['times']) if round(t*FPS)==saved['at'])
        r.update(title=info['sections'][r['section']]['label'],total=len(info['sections']))
    return rows


def prepare(row):
    g = row['graph']
    if not g['core']:
        for k in ('at','term','trigger','values','connections'):
            row.pop(k,None)
        row['style'] = 'graph_'+g['structure']
    return row


def instants(row):
    parts = row['graph']['parts']
    if row['graph'].get('valueCues'):
        first,last=row['graph']['valueCues'][0],row['graph']['valueCues'][-1]
        stop=min(round(row['end']*FPS)-1,max(last,parts[-1]['tick'])+54)
        return [parts[0]['tick'],min(stop-1,first+27),stop]
    start = row.get('at',parts[0]['tick'])
    stop = min(round(row['end']*FPS)-1,row.get('at',parts[-1]['tick'])+54)
    middle = (start+stop)//2 if 'at' in row else min(stop,parts[-1]['tick']+21)
    if stop<=start:
        raise ValueError('No animation window')
    return [start,middle,stop]


def preview(row):
    from PIL import Image
    from lesson_diagrams import schedule
    strip = Image.new('RGB',(960,222))
    events = instants(row)
    ticks=schedule(row)
    # The displayed frame at a cue is the latest one already decoded.
    if row['graph'].get('revision')==8:
        events=[max((t for t in ticks if t<=cue),default=ticks[0]) for cue in events]
    pos = 0
    frames=render(row,samples=set(events)) if row['graph'].get('revision')==8 else render(row)
    for t,im in frames:
        if t>=events[pos]:
            while pos<3 and t>=events[pos]:
                strip.paste(im.crop((14,181,706,662)).resize((320,222)),(pos*320,0))
                pos+=1
            if pos==3:
                return strip
    raise ValueError('Missing preview')


@lru_cache(maxsize=1)
def visual():
    from lesson_vision import Clip
    return Clip()


def margin(clip,strip,targets):
    frame = strip.crop((640,0,960,222))
    own,other = targets@clip.picture(frame)
    return float(own-other)


def select(rows,indices,lines,identity):
    """Evaluate two independently laid-out programs, never include running captions."""
    primary = [copy.deepcopy(rows[i]) for i in indices]
    secondary = copy.deepcopy(primary)
    design(primary,identity)
    design(secondary,identity,True)
    clip = visual()
    for i,first,other in zip(indices,primary,secondary,strict=True):
        targets = clip.text([lines[i],lines[distractor(lines,i)]])
        options = [prepare(first),prepare(other)]
        scores = [margin(clip,preview(o),targets) for o in options]
        # Prefer a complete subject/relation over tiny similarity differences.
        winner = int(scores[1]>scores[0]+.007 and len(other['graph']['parts'])>=2)
        rows[i] = options[winner]
        rows[i]['graph']['scores'] = scores


def encode_checked(info,rows,td,progress,replay=None):
    try:
        ticks = encode(info,rows,td,progress,hardware=True,replay=replay)
    except (av.error.FFmpegError,ValueError):
        progress('CPU video encoder')
        ticks = encode(info,rows,td,progress,replay=replay)
    movie = td/'lesson.mp4'
    subprocess.run([ffmpeg(),'-v','error','-i',str(td/'picture.mp4'),'-i',str(PROJECT/info['video'][1:]),
                    '-map','0:v:0','-map','1:a:0','-c','copy','-movflags','+faststart',str(movie)],check=True)
    audit = verify(movie,info,ticks)
    audit['sha256'] = hashlib.sha256(movie.read_bytes()).hexdigest()
    return movie,audit


def verify_graph(row):
    previous = 0
    for node in row['graph']['parts']:
        a,b = node['span']
        if (not previous<=a<b<=len(row['words']) or
                node['label']!=' '.join(row['words'][a:b]).strip('.,:; ') or
                node['tick']!=round(row['times'][a]*FPS)):
            raise ValueError('Fabricated or mistimed concept')
        previous = b


def status(decision,pixels):
    if pixels<120:
        return 'static'
    if decision['verdict']!='consistent':
        return decision['verdict']
    return 'consistent' if decision['matched'] else 'unclear'


def publish(doc,info,plan,rows,td,audit,details,review,*,sidecars=None):
    from lesson_full_audio import replace
    dest = ROOT/doc
    manifest = dest/'index.json'
    if read_json(manifest)!=info or source(doc)['fingerprint']!=info['fingerprint']:
        raise ValueError('Lesson changed during revision')
    previous = info['motion']
    prefix = Path(info['video']).stem+'-graph-'+audit['sha256'][:12]
    meta = {**previous,**audit,'styles':dict(Counter(r['style'] for r in rows)),
            'intentCheck':True,'maskAware':True,'graphRevision':REVISION}
    keys = ('start','end','style','nodes','term','at','values','connections','graph','fullRepair')
    plan = {**plan,'scenes':[{k:r[k] for k in keys if k in r} for r in rows]}
    write_json(td/'plan.json',plan)
    write_json(td/'judge.json',review)
    write_json(td/'repair.json',dict(previous=previous,sha256=audit['sha256'],rows=details))
    for suffix,data in (sidecars or {}).items():
        write_json(td/suffix,data)
        os.replace(td/suffix,dest/(prefix+'.'+suffix))
    for key,file,suffix in [('video','lesson.mp4','.mp4'),('poster','poster.png','.png'),
                            ('plan','plan.json','.json'),('audit','repair.json','.repair.json'),
                            ('judge','judge.json','.judge.json')]:
        target = dest/(prefix+suffix)
        os.replace(td/file,target)
        meta[key] = '/'+target.relative_to(PROJECT).as_posix()
    write_json(td/'index.json',dict(info,motion=meta))
    replace(td/'index.json',manifest)


def revise(doc,progress=print):
    import statistics
    info = read_json(ROOT/doc/'index.json')
    m = info['motion']
    old = report_for(info)
    if not old or not current(info):
        raise ValueError('A reviewed motion cut is required')
    if m.get('graphRevision')==REVISION:
        return old
    parent = PROJECT/m['video'][1:]
    if hashlib.sha256(parent.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Review does not match parent')
    plan = read_json(PROJECT/m['plan'][1:])
    rows = restore(doc,info,plan)
    before = changed_pixels(parent,rows)
    flagged = {x['scene']-1 for x in old['rows'] if x['verdict']!='consistent'}
    low = {i for i,n in enumerate(before) if n<120}
    indices = sorted(low|flagged)
    if not indices:
        return old
    writer_identity(JUDGE)
    identity = writer_identity(MODEL)
    progress(f'{len(flagged)} motion flags and {len(low)} low-motion scenes')
    controls = baseline(info,indices,progress)
    lines = reference(info)
    select(rows,indices,lines,identity)
    for i in indices:
        verify_graph(rows[i])
    with tempfile.TemporaryDirectory(dir=ROOT/doc) as folder:
        td = Path(folder)
        movie,audit = encode_checked(info,rows,td,progress)
        after = changed_pixels(movie,rows)
        if any(after[i]<120 for i in range(len(rows))):
            raise ValueError('Insufficient visual change after repair')
        progress('Reading the new MP4 against recognized speech')
        samples = {i:instants(rows[i]) for i in indices}
        strips = filmstrips(movie,samples)
        kept = {v['scene']-1:v for v in old['rows'] if v['scene']-1 not in indices}
        evidence = []
        for i in indices:
            decision = judge(strips[i],lines,i)
            verdict = status(decision,after[i])
            kept[i] = dict(scene=i+1,style=rows[i]['style'],time=samples[i][0]/FPS,verdict=verdict)
            evidence.append(dict(scene=i+1,flagged=i in flagged,lowMotion=i in low,
                    before=controls[i],after=decision,beforePixels=before[i],afterPixels=after[i],
                    samples=samples[i],verdict=verdict))
        gaps = holds(movie)
        review = dict(sha256=audit['sha256'],judge=JUDGE,rows=[kept[i] for i in sorted(kept)],
                      longestHold=round(max(gaps),3),holdsOverSix=sum(v>=6 for v in gaps),
                      medianHold=round(statistics.median(gaps),3))
        publish(doc,info,plan,rows,td,audit,evidence,review)
    progress(f"Replayed {len(indices)} · {Counter(r['verdict'] for r in evidence)}")
    return review


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    args = parser.parse_args()
    for doc in args.docs or sorted(p.parent.name for p in ROOT.glob('*/index.json')):
        revise(doc,lambda msg:print(doc,msg,flush=True))
