"""Render the existing player layout at the exact instants it changes, on a 25 Hz clock."""
from __future__ import annotations

import argparse
from fractions import Fraction
import os
from pathlib import Path
import subprocess
import tempfile

import av
import numpy as np
from PIL import Image, ImageDraw

from common import OUTPUT, CACHE, ffmpeg, read_json
from video import Layout, cuts_of, shift, cut_audio, highlight, W,H,FPS,WORD,WORD_EDGE,LINE,ACCENT


def frames(book, layout, cuts, duration):
    events=[]
    for p, page in enumerate(book["pages"]):
        lines={}
        for w in page["words"]:
            b=lines.setdefault(w["line"],[1,1,0,0])
            b[0],b[1]=min(b[0],w["x0"]),min(b[1],w["y0"])
            b[2],b[3]=max(b[2],w["x1"]),max(b[3],w["y1"])
        for w in page["words"]:
            start=shift(w["s"],cuts)
            if start is not None:
                end=shift(w["e"],cuts)
                events.append((start,p,w,lines[w["line"]],start if end is None else end))
    events.sort(key=lambda e:e[0])
    prev=None
    cam=0
    page=None
    i=-1
    last=int(duration*FPS)
    for f in range(last+1):
        t=f/FPS
        while i+1<len(events) and events[i+1][0]<=t:
            i+=1
        p,w,line=(events[0][1] if events else 0),None,None
        if i>=0:
            _,p,w,line,end=events[i]
            if t>end+.25:
                w=None
        target=layout.cam_for(line) if line else cam
        cam=target if p!=page else cam+(target-cam)*.16
        if abs(target-cam)<1:
            cam=target
        page=p
        top=2*int(cam//2)
        key=(p,id(w),id(line),int(t),top)
        if key!=prev or f==last:
            yield f,p,w,line,top
            prev=key


def planes(frame):
    return [np.frombuffer(plane,dtype=np.uint8).reshape(plane.height,plane.line_size)[:,:plane.width]
            for plane in frame.planes]


def yuv(image):
    vf=av.VideoFrame.from_image(image.convert("RGB")).reformat(format="yuv420p")
    return [p.copy() for p in planes(vf)]


class Canvas(Layout):
    """Convert static pages once. Composite only the highlighted area on each word change."""
    def __init__(self,book,folder):
        super().__init__(book,folder)
        self.pw+=self.pw%2
        self.ph+=self.ph%2
        self.px-=self.px%2
        self._prev=None

    def make(self,p,w,line,cam,progress):
        if self._p!=p:
            self._load(p)
            self.paper=yuv(self._page)
            self.base=yuv(self._panel)
            self._prev=None
        if self._prev!=(id(w),id(line)):
            self._prev=(id(w),id(line))
            self.patch=None
            if line:
                x0,y0,x1,y1=self.box(line,pad=10)
                x0,y0=max(0,2*int((x0-self.px)//2)),max(0,2*int((y0-self.py)//2))
                x1,y1=min(self.pw,2*int((x1-self.px)//2)+2),min(self.ph,2*int((y1-self.py)//2)+2)
                if x1>x0 and y1>y0:
                    roi=self._page.crop((x0,y0,x1,y1)).convert("RGBA")
                    overlay=Image.new("RGBA",roi.size)
                    draw=ImageDraw.Draw(overlay)
                    def local(b,pad):
                        a,c,d,e=self.box(b,pad=pad)
                        return a-self.px-x0,c-self.py-y0,d-self.px-x0,e-self.py-y0
                    highlight(draw,local(line,8),radius=4,fill=LINE)
                    if w:
                        highlight(draw,local((w["x0"],w["y0"],w["x1"],w["y1"]),3),
                                  radius=3,fill=WORD,outline=WORD_EDGE,width=2)
                    self.patch=(self.px+x0,self.py+y0,yuv(Image.alpha_composite(roi,overlay)))
        bar=Image.new("RGB",(self.px-80,10),(28,28,32))
        d=ImageDraw.Draw(bar)
        d.rounded_rectangle((0,0,bar.width-1,8),radius=4,fill=(60,60,66))
        d.rounded_rectangle((0,0,max(8,int(bar.width*progress)),8),radius=4,fill=ACCENT)
        stripe=yuv(bar)
        frame=av.VideoFrame(W,H,"yuv420p")
        for j,dst in enumerate(planes(frame)):
            scale=1 if j==0 else 2
            dst[:]=self.base[j]
            for x,y,src in [(self.px,self.py-cam,self.paper), (40,H-60,stripe)] + (
                    [(self.patch[0],self.patch[1]-cam,self.patch[2])] if self.patch else []):
                x,y=x//scale,y//scale
                lo,hi=max(0,y),min(dst.shape[0],y+src[j].shape[0])
                if hi>lo:
                    dst[lo:hi,x:x+src[j].shape[1]]=src[j][lo-y:hi-y]
        return frame


def render(doc, folder=None, seconds=None, out=None, *, software=False):
    folder=Path(folder) if folder else OUTPUT/doc
    book=read_json(folder/"book.json")
    cuts=cuts_of(book)
    duration=book["duration"]-sum(e-s for s,e in cuts)
    duration=min(seconds or duration,duration)
    layout=Canvas(book,folder)
    path=Path(out) if out else folder/(doc+".mp4")
    work=CACHE/"chapters"
    work.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as temp:
        temp=Path(temp)
        video=temp/"picture.mp4"
        audio=folder/book["audio"]
        from acceleration import video_encoder
        encoder = video_encoder(not software)
        with av.open(str(video),"w") as container:
            stream=container.add_stream(encoder,rate=FPS)
            codec=stream.codec_context
            codec.width,codec.height,codec.pix_fmt=W,H,"yuv420p"
            stream.time_base=Fraction(1,FPS)
            stream.codec_context.time_base=Fraction(1,FPS)
            stream.codec_context.max_b_frames=0
            stream.codec_context.gop_size=60
            codec.options=({"b":"10000000"} if encoder == "h264_videotoolbox" else
                           {"preset":"p4","cq":"21","b":"0"} if encoder == "h264_nvenc" else
                            {"preset":"veryfast","crf":"19","threads":"5"})
            next_log=0
            for f,p,w,line,top in frames(book,layout,cuts,duration):
                frame=layout.make(p,w,line,top,f/(duration*FPS))
                frame.pts=f
                frame.time_base=Fraction(1,FPS)
                for packet in stream.encode(frame):
                    container.mux(packet)
                if f>=next_log:
                    print(f"{doc} · {f/FPS/60:.1f}/{duration/60:.1f} dk",flush=True)
                    next_log+=FPS*60*5
            for packet in stream.encode():
                container.mux(packet)
        if cuts:
            cut_audio(audio,cuts,temp/"cut.wav")
            audio=temp/"cut.wav"
        target=path.with_name(f".{path.stem}.{os.getpid()}.mp4")
        try:
            subprocess.run([ffmpeg(),"-hide_banner","-loglevel","error","-y","-i",str(video),"-i",str(audio),
                            "-map","0:v","-map","1:a","-t",str(duration),"-c:v","copy",
                            "-c:a","aac" if cuts else "copy","-b:a","160k","-movflags","+faststart",
                            str(target)],check=True)
            with av.open(str(target)) as result:
                for s in (result.streams.video[0],result.streams.audio[0]):
                    if abs(float(s.duration*s.time_base)-duration)>.25:
                        raise ValueError(f"{doc}: ses ve görüntü süreleri farklı")
            target.replace(path)
        finally:
            target.unlink(missing_ok=True)
    return path


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("chapters",nargs="+")
    args=ap.parse_args()
    for key in args.chapters:
        print(render(key),flush=True)
