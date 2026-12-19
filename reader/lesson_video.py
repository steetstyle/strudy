"""Offline paper-to-lesson exporter. Timebase, diagrams and captions follow one audio track."""
from __future__ import annotations
import argparse
from fractions import Fraction
import json
import os
from collections import Counter
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
import av
from lesson_guide import guide, GUARD
from PIL import ImageDraw
from common import PROJECT, read_json, write_json, ffmpeg
from lesson import MODEL, ROOT, BASE, writer_identity, record_for
from lesson_plan import build
from lesson_art import visual_times, W,H,MINT,DIM,PALE,font,centered,CheckedDraw

FPS=50
VERSION=4


def timecode(seconds):
    m,ms=divmod(round(seconds*1000),1000)
    return f'{m//3600:02}:{m//60%60:02}:{m%60:02}.{ms:03}'


def timing(row):
    values=[]
    for t in row['times']:
        values.append(max(values[-1] if values else row['start'],t if t is not None else row['start']))
    return values


def subtitles(plan):
    out=['WEBVTT','']
    for row in plan['rows']:
        times=timing(row)
        words=row['text'].split()
        start=row['start']
        pos=0
        for a,b in row['clauses']:
            end=times[b] if b<len(times) else row['end']
            if end-start<.45 and b<len(times):
                continue
            if end<=start:raise ValueError('Caption timing')
            out.extend([timecode(start)+' --> '+timecode(end),' '.join(words[pos:b]).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;'),''])
            pos=b
            start=end
        if pos!=len(words):raise ValueError('Caption omitted')
    return '\n'.join(out)


def events(row):
    times=timing(row)
    steps=[a for a,_ in row['beats']] if 'beats' in row else visual_times(row)
    # A duplicate cue cannot flash two frames at once. Keep the latest state.
    transitions={0:0}
    for i,k in enumerate(steps):
        transitions[k]=i
    for k in row.get('signals',[]):
        transitions[k]=next(i for i,(a,b) in enumerate(row['beats']) if a<=k<b)
    for a,b in row['clauses']:
        if row['kind']=='clauses':
            transitions.setdefault(a,0)
    state={}
    for k,i in sorted(transitions.items()):
        state[round((times[k] if k else row['start'])*FPS)]=(i,k)
    return state


def decorate(im,plan,row,k):
    d=CheckedDraw(im)
    a,b=next((a,b) for a,b in row['clauses'] if a<=k<b)
    if row.get('pattern')=='detail':
        a,b=next((a,b) for a,b in row['beats'] if a<=k<b)
        centered(d,' '.join(row['text'].split()[a:b]),360,899,647,114,30,MINT,'georgia')
    elif GUARD.search(row['text']):
        words=row['text'].split()
        start=len(row['text'][:GUARD.search(row['text']).start()].split())
        centered(d,' '.join(words[max(0,start-2):start+11]),360,896,635,105,25,MINT,'georgia')
    elif not row.get('pattern') and row['kind'] not in ('clauses','quantity','percent','pair'):
        centered(d,' '.join(row['text'].split()[a:b]),360,896,627,101,26,PALE,'georgia')
    else:
        centered(d,plan['title'],360,897,632,101,24,PALE,'georgia')
    d.rectangle((0,H-8,W,H),fill=DIM)
    d.rectangle((0,H-8,W*row['end']/plan['duration'],H),fill=MINT)
    im.info['repairs']+=d.repairs
    return im


def frames(record,plan):
    from lesson_storyboard import render
    for row in plan['rows']:
        if not row.get('design') or not row.get('pattern'):
            raise ValueError('Missing local model storyboard')
        for tick,(step,k) in events(row).items():
            im=render(plan,row,step,k)
            yield tick,decorate(im,plan,row,k)
    final=round(plan['duration']*FPS)-1
    if final>tick:
        yield final,im


def verify(record,plan):
    rows=plan['rows']
    original=[x for g in record['groups'] for x in g['items']]
    counts=Counter()
    for x,r in zip(original,rows,strict=True):
        if (r['text']!=(x.get('wording') or x['text']) or x['src']!=r['src'] or
            not 0<=r['start']<r['end']<=plan['duration']+.01 or
            r['start']!=x['s'] or r['end']!=x['e'] or r['times']!=x['times']):
            raise ValueError('Source mismatch')
        if not all(0<=a<b<=len(r['times']) for a,b in r['emphasis']):
            raise ValueError('Span mismatch')
        if any(t/FPS<r['start']-.011 or t/FPS>r['end']+.011 for t in events(r)):
            raise ValueError('Timing mismatch')
        counts[r['kind']]+=1
    if any(x['end']>y['start']+.001 for x,y in zip(rows,rows[1:])):
        raise ValueError('Overlapping speech')
    return dict(sentences=len(rows),sections=len(plan['sections']),cues=sum(len(events(x)) for x in rows),
                kinds=dict(counts),alignedSpans=sum(len(x['emphasis']) for x in rows))


def produce(doc,progress=print,*,repairs=None,prior=None,protect=False):
    from lesson_english import source
    record=source(doc)
    if record['kind']!='paper':
        raise ValueError('Only papers')
    dest=ROOT/doc
    dest.mkdir(exist_ok=True,parents=True)
    manifest=dest/'index.json'
    if repairs is None and prior is None and manifest.exists():
        cached=read_json(manifest)
        if (cached.get('version')==VERSION and cached.get('language')=='en' and cached['fingerprint']==record['fingerprint']
                and cached['model']==MODEL and all((PROJECT/cached[k].lstrip('/')).exists() for k in ('video','captions','poster'))):
            return cached
    if shutil.disk_usage(dest).free<550*1024**2:
        raise RuntimeError('Disk space')
    progress('Planning scenes')
    writer_identity(MODEL)
    plan=build(record,repairs)
    if protect:
        from lesson_semantics import protect as protect_scene
        protect_scene(plan,prior)
    elif prior is not None:
        from lesson_semantics import refine
        refine(plan,prior)
    checks=verify(record,plan)
    stamp=f"{plan['fingerprint']}-{VERSION}"
    if repairs is not None:stamp+='-edited'
    if prior is not None:stamp+='-checked' if protect else '-refined'
    if any(r.get('enumerated') for r in plan['rows']):stamp+='-ordered'
    
    path=dest/(stamp+'.mp4')
    captions=path.with_suffix('.vtt')
    poster=path.with_suffix('.png')
    with tempfile.TemporaryDirectory(dir=dest) as td:
        td=Path(td)
        temp=td/'picture.mp4'
        (td/'text.vtt').write_text(subtitles(plan),encoding='utf-8')
        with av.open(str(temp),'w') as container:
            stream=container.add_stream('libx264',rate=FPS)
            codec=stream.codec_context
            codec.width,codec.height,codec.pix_fmt=W,H,'yuv420p'
            stream.time_base=stream.codec_context.time_base=Fraction(1,FPS)
            stream.codec_context.max_b_frames=0
            stream.codec_context.gop_size=16
            stream.codec_context.options={'preset':'veryfast','crf':'18','threads':'4'}
            last=-1
            checks['layoutRepairs']=0
            for i,(tick,image) in enumerate(frames(record,plan)):
                checks['layoutRepairs']+=image.info['repairs']
                if tick<=last:raise ValueError('Frame order')
                last=tick
                if not i:image.save(td/'poster.png')
                if i%25==0:progress(f"Rendering frames · {round(100*tick/FPS/plan['duration'])}%")
                frame=av.VideoFrame.from_image(image).reformat(format='yuv420p')
                frame.pts=tick
                frame.time_base=Fraction(1,FPS)
                for packet in stream.encode(frame):container.mux(packet)
            for packet in stream.encode():container.mux(packet)
        progress('Checking audio and video')
        movie=td/'lesson.mp4'
        subprocess.run([ffmpeg(),'-v','error','-y','-i',str(temp),'-i',str(BASE/doc/record['audio']),
                        '-map','0:v:0','-map','1:a:0','-c','copy','-movflags','+faststart',str(movie)],check=True)
        with av.open(str(movie)) as result:
            checks['avError']=round(max(abs(float(s.duration*s.time_base)-plan['duration'])
                  for s in (result.streams.video[0],result.streams.audio[0])),4)
            if checks['avError']>.08:raise ValueError('Audio/video drift')
            decoded=[frame.time for frame in result.decode(video=0)]
            expected=[t/FPS for row in plan['rows'] for t in events(row)]
            if len(decoded)<len(expected) or any(abs(a-b)>.011 for a,b in zip(decoded,expected)):
                raise ValueError('Video cues shifted')
        if record_for(doc,'topics')['fingerprint']!=plan['fingerprint']:
            raise ValueError('Source changed')
        for a,b in [(movie,path),(td/'text.vtt',captions),(td/'poster.png',poster)]:
            os.replace(a,b)
    def link(p):return '/'+p.relative_to(PROJECT).as_posix()
    info=dict(version=VERSION,language="en",translated=record.get("translations",0),model=MODEL,title=plan['title'],duration=plan['duration'],fingerprint=plan['fingerprint'],
              video=link(path),captions=link(captions),poster=link(poster),sections=plan['sections'],audit=checks,
              rows=[{k:r[k] for k in ('start','end','text','section','page','src','kind','emphasis','design')} for r in plan['rows']])
    guide(info)
    target=dest/'refined.json' if prior is not None else (manifest if repairs is None else dest/'candidate.json')
    if protect:target=dest/'protected.json'
    write_json(target,info)
    return info


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    args=parser.parse_args()
    from lesson_repair import LocalReview
    with LocalReview() as reviewer:
        for name in args.docs or [d for d in read_json(BASE/'topics.json') if d.startswith('p')]:
            produce(name)
            info=reviewer.revise(name)
            from lesson_animate import animate
            animate(name)
            from lesson_motion_review import inspect
            inspect(name)
            from lesson_graph_refine import improve
            improve(name)
            print(name,info['audit'],info['review']['pending'],flush=True)
