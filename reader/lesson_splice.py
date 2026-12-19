"""Patch an H.264 interval and resume copying at the next random-access point.

Only the replacement and predictive tail through the next keyframe are encoded.
A new segment always starts with its own keyframe. Restrict this fast path to
the project's no-B-frame, matching AVC configurations.
"""
from __future__ import annotations
from bisect import bisect_right
from contextlib import ExitStack
from fractions import Fraction
import hashlib
import subprocess

import av
from common import ffmpeg
from lesson_animate import encode,verify
from lesson_diagrams import render
from lesson_motion import FPS


def tick(packet):
    if packet.pts!=packet.dts:
        raise ValueError('Reordered video requires a full encode')
    return round(packet.pts*packet.time_base*FPS)


def intervals(parent,info):
    with av.open(str(parent)) as v:
        keys=[tick(p) for p in v.demux(video=0) if p.pts is not None and p.is_keyframe]
        end=round(info['duration']*FPS)
        if not keys or keys[0]!=0 or end<=keys[-1]:
            raise ValueError('Unsupported video timeline')
        return keys+[end]


def patch_scene(parent,info,row,keys,td,*,qp=18,following=None):
    start,end=round(row['start']*FPS),round(row['end']*FPS)
    stop=keys[bisect_right(keys,end-1)]
    def replacement():
        last=-1
        for t,im in render(row):
            if t>=end:
                raise ValueError('Candidate spills outside its sentence')
            yield t,im
            last=t
        if stop>end:
            # A predictive GOP can extend into an approved neighbor. When
            # available, render that exact layout from its original plan to
            # avoid compounding compression. Keep all original timestamps.
            clean={}
            if following is not None and round(following['start']*FPS)<stop:
                from lesson_diagrams import schedule
                window={t for t in schedule(following) if end<=t<stop}
                clean=dict(render(following,samples=window))
            with av.open(str(parent)) as v:
                s=v.streams.video[0]
                v.seek(int(Fraction(end,FPS)/s.time_base),stream=s)
                for f in v.decode(s):
                    t=round(f.time*FPS)
                    if t>=stop:
                        break
                    if t>=end:
                        if qp<18 and last<end:
                            # Start the original tail with an independent reference.
                            f.pict_type=av.video.frame.PictureType.I
                        yield t,clean.get(t,f)
                        last=t
        if stop==keys[-1] and last<stop-1:
            yield stop-1,im
    td.mkdir(parents=True,exist_ok=True)
    # Keep absolute timestamps. The document-level closing frame is handled above.
    ticks=encode(dict(duration=0),[],td,None,hardware=True,replay=replacement,qp=qp)
    # Millisecond VTT and the source floating-point boundary can round a
    # half-tick differently. The rendered first cue is the real splice point.
    if abs(ticks[0]-start)>1 or ticks[0]!=row['beats'][0][2] or ticks[-1]>=stop:
        raise ValueError('Invalid patch timing')
    return dict(start=ticks[0],end=end,stop=stop,file=td/'picture.mp4')


def packets(container,stream):
    for p in container.demux(stream):
        if p.pts is not None:
            yield tick(p),p


def combine(parent,patches,td,info):
    patches=sorted(patches,key=lambda p:p['start'])
    ticks=[]
    picture=td/'picture.mp4'
    with ExitStack() as stack:
        original=stack.enter_context(av.open(str(parent)))
        src=original.streams.video[0]
        out=stack.enter_context(av.open(str(picture),'w'))
        dst=out.add_stream_from_template(src)
        dst.time_base=src.time_base
        source=packets(original,src)
        pending=next(source,None)
        def send(t,p):
            if ticks and t<=ticks[-1]:
                raise ValueError('Duplicate patch frame')
            p.stream=dst
            ticks.append(t)
            out.mux(p)
        for j,patch in enumerate(patches):
            a,b=patch['start'],patch['stop']
            if j+1<len(patches):
                b=min(b,patches[j+1]['start'])
            if b<patch['end']:
                raise ValueError('Overlapping scenes')
            while pending and pending[0]<a:
                send(*pending)
                pending=next(source,None)
            clip=stack.enter_context(av.open(str(patch['file'])))
            stream=clip.streams.video[0]
            if stream.codec_context.extradata!=src.codec_context.extradata or stream.time_base!=src.time_base:
                raise ValueError('Incompatible video parameters')
            for index,(t,p) in enumerate(packets(clip,stream)):
                if index==0 and (not p.is_keyframe or t!=a):
                    raise ValueError('Patch does not begin at a keyframe')
                if t>=b:
                    break
                send(t,p)
            while pending and pending[0]<b:
                pending=next(source,None)
            if pending and pending[0]==patch['stop'] and not pending[1].is_keyframe:
                raise ValueError('Missing random access point')
        while pending:
            send(*pending)
            pending=next(source,None)
    movie=td/'lesson.mp4'
    subprocess.run([ffmpeg(),'-v','error','-i',str(picture),'-i',str(parent),'-map','0:v:0','-map','1:a:0',
                    '-c','copy','-movflags','+faststart',str(movie)],check=True)
    checks=verify(movie,info,ticks)
    checks['sha256']=hashlib.sha256(movie.read_bytes()).hexdigest()
    with av.open(str(movie)) as v:
        next(v.decode(video=0)).to_image().save(td/'poster.png')
    return movie,checks
