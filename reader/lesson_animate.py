"""Render, verify and publish an optional animated cut beside the reviewed still edition."""
from __future__ import annotations
import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import av
from common import PROJECT, read_json, write_json, ffmpeg
from lesson import ROOT
from lesson_audio import pcm
from lesson_diagrams import render
from lesson_motion import FPS, VERSION, plan


def current(info):
    m = info.get('motion',{})
    if m and not m.get('intentCheck'):
        from lesson_motion import is_mechanism
        changed = {'segment','reason','feedback','cascade','generate','retrieve'}
        if changed.intersection(m.get('styles',{})):
            path = PROJECT/m['plan'].lstrip('/')
            if not path.is_file():
                return False
            if any(s['style'] in changed and (not is_mechanism(r['text'],r['design']['layout'])
                    or 'each target token' in r['text'].lower())
                    for s,r in zip(read_json(path)['scenes'],info['rows'],strict=True)):
                return False
    if m.get('styles',{}).get('attention') and not m.get('maskAware'):
        return False
    return (m.get('version')==VERSION and m.get('source')==info.get('review',{}).get('sha256')
            and all((PROJECT/m[k].lstrip('/')).is_file() for k in ('video','poster','plan')))


def encode(info,rows,td,progress,*,hardware=False,replay=None,qp=18):
    ticks = []
    with av.open(str(td/'picture.mp4'),'w') as output:
        from acceleration import video_encoder
        encoder = video_encoder(hardware)
        stream = output.add_stream(encoder,rate=FPS)
        codec = stream.codec_context
        codec.width,codec.height,codec.pix_fmt = 720,1080,'yuv420p'
        stream.time_base = codec.time_base = Fraction(1,FPS)
        codec.max_b_frames = 0
        codec.gop_size = 45
        codec.options = ({'b':'8000000'} if encoder == 'h264_videotoolbox' else
                         {'preset':'p3','rc':'constqp','qp':str(qp)} if encoder == 'h264_nvenc' else
                         {'preset':'superfast','crf':'19','threads':'3'})
        def send(tick,im):
            if ticks and tick<=ticks[-1]:
                raise ValueError('Motion clock out of order')
            ticks.append(tick)
            frame = im if isinstance(im,av.VideoFrame) else av.VideoFrame.from_image(im).reformat(format='yuv420p')
            frame.pts,frame.time_base = tick,Fraction(1,FPS)
            for packet in stream.encode(frame):
                output.mux(packet)
        def all_frames():
            for i,r in enumerate(rows):
                r.update(title=info['sections'][r['section']]['label'],total=len(info['sections']))
                if i%20==0:
                    progress(f'Animating · {i+1}/{len(rows)}')
                yield from render(r)
        for t,im in (all_frames() if replay is None else replay()):
            if not ticks:
                (im.to_image() if isinstance(im,av.VideoFrame) else im).save(td/'poster.png')
            send(t,im)
        last = round(info['duration']*FPS)-1
        if last>ticks[-1]:
            send(last,im)
        for packet in stream.encode():
            output.mux(packet)
    return ticks


def verify(movie,info,ticks):
    with av.open(str(movie)) as media:
        drift = max(abs(float(s.duration*s.time_base)-info['duration'])
                    for s in (media.streams.video[0],media.streams.audio[0]))
        if drift>.08:
            raise ValueError('A/V drift')
        for f,t in zip(media.decode(video=0),ticks,strict=True):
            if abs(f.time-t/FPS)>.011 or (f.width,f.height)!=(720,1080):
                raise ValueError('Frame timing changed')
    signature = hashlib.sha256(pcm(movie)).hexdigest()
    if signature!=info['review']['pcm']:
        raise ValueError('Changed speech')
    return dict(pcm=signature,avError=round(drift,4),frames=len(ticks))


def animate(doc,progress=print):
    dest = ROOT/doc
    manifest = dest/'index.json'
    info = read_json(manifest)
    if current(info):
        return info['motion']
    src = PROJECT/info['video'].lstrip('/')
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    if sha!=info['review']['sha256']:
        raise ValueError('Source video changed')
    progress('Local model · directing diagrams')
    rows = plan(doc,info)
    with tempfile.TemporaryDirectory(dir=dest) as work:
        td = Path(work)
        ticks = encode(info,rows,td,progress)
        progress('Verifying motion and speech')
        video = td/'lesson.mp4'
        subprocess.run([ffmpeg(),'-v','error','-i',str(td/'picture.mp4'),'-i',str(src),
                        '-map','0:v:0','-map','1:a:0','-c','copy','-movflags','+faststart',str(video)],check=True)
        audit = verify(video,info,ticks)
        audit['sha256'] = hashlib.sha256(video.read_bytes()).hexdigest()
        name = f"{src.stem}-motion-{VERSION}-{audit['sha256'][:10]}"
        from lesson_semantics import BI
        write_json(td/'plan.json',dict(model=BI,storyboard=info['model'],source=sha,scenes=[
            {k:r[k] for k in ('start','end','style','nodes','term','at','values','connections') if k in r} for r in rows]))
        meta = dict(version=VERSION,source=sha,maskAware=True,intentCheck=True,styles=dict(Counter(r['style'] for r in rows)),**audit)
        if read_json(manifest)!=info:
            raise ValueError('Lesson changed during export')
        for field,file in [('video',video),('poster',td/'poster.png'),('plan',td/'plan.json')]:
            target = dest/(name+file.suffix)
            os.replace(file,target)
            meta[field] = '/'+target.relative_to(PROJECT).as_posix()
        write_json(td/'index.json',dict(info,motion=meta))
        os.replace(td/'index.json',manifest)
    return meta


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    args = parser.parse_args()
    for doc in args.docs or sorted(p.parent.name for p in ROOT.glob('*/index.json')):
        print(doc,animate(doc,lambda m:print(doc,m,flush=True)),flush=True)
