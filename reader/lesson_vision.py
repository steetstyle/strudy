"""Inspect decoded frames with CLIP + native OCR. Do not read expected slide labels as observations."""
from __future__ import annotations
import base64
from contextlib import contextmanager
import hashlib
import io
import subprocess
import sys
from pathlib import Path
from bisect import bisect_right

import av
import numpy as np
from PIL import Image
from common import read_json,write_json,PROJECT
from lesson import ROOT
from setup_lesson_review import FOLDER


class Clip:
    def __init__(self):
        import onnxruntime as ort
        from tokenizers import Tokenizer
        cfg=ort.SessionOptions()
        cfg.intra_op_num_threads=4
        cfg.inter_op_num_threads=1
        def model(name):
            return ort.InferenceSession(str(FOLDER/(name+'_model_quantized.onnx')),cfg,
                                        providers=['CPUExecutionProvider'])
        self.visual=model('vision')
        self.language=model('text')
        self.tokens=Tokenizer.from_file(str(FOLDER/'tokenizer.json'))
        self.tokens.enable_truncation(max_length=77)
        self.tokens.enable_padding(pad_id=49407,pad_token='<|endoftext|>',length=77)
    @staticmethod
    def unit(x):
        return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-8)
    def text(self,lines):
        ids=np.array([t.ids for t in self.tokens.encode_batch(lines)],np.int64)
        return self.unit(np.vstack([self.language.run(None,{'input_ids':ids[i:i+8]})[0]
                                    for i in range(0,len(ids),8)]))
    def picture(self,image):
        x=np.array(image.resize((224,224),Image.Resampling.BICUBIC),np.float32)/255
        x=((x-[.48145466,.4578275,.40821073])/[.26862954,.26130258,.27577711]).astype(np.float32)
        return self.unit(self.visual.run(None,{'pixel_values':x.transpose(2,0,1)[None]})[0])[0]


@contextmanager
def ocr():
    if sys.platform == 'darwin':
        cmd = ['swift', str(Path(__file__).resolve().parents[1]/'scripts'/'lesson-ocr.swift')]
    else:
        cmd=['powershell.exe','-NoProfile','-NonInteractive','-File',str(Path(__file__).resolve().parent.parent/'scripts'/'lesson-ocr.ps1')]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        def read(image):
            buf=io.BytesIO()
            image.save(buf,format='PNG',compress_level=1)
            proc.stdin.write(base64.b64encode(buf.getvalue())+b'\n')
            proc.stdin.flush()
            text=proc.stdout.readline()
            if not text:
                raise RuntimeError('OCR worker stopped')
            return text.decode('utf-8').strip()
        try:
            yield read
        finally:
            proc.stdin.close()


def watch(movie,manifest,sound,clip,recognize,limit=None):
    rows=manifest['rows']
    starts=[r['start'] for r in rows]
    utterances=[s['heard'].lower() for s in sound['rows']]
    if len(rows)!=len(utterances) or manifest['fingerprint']!=sound['fingerprint']:
        raise ValueError('Wrong audio')
    text=clip.text(utterances)
    scans=[[] for r in rows]
    with av.open(str(movie)) as video:
        for i,frame in enumerate(video.decode(video=0)):
            if limit and i>=limit:break
            at=round(frame.time,4)
            n=bisect_right(starts,at+.011)-1
            if n<0:raise ValueError('Unexpected frame')
            im=frame.to_image().convert('RGB')
            if im.size!=(720,1080):raise ValueError('Unexpected frame size')
            canvas=im.crop((16,240,704,778))
            # The title and caption track are excluded. The central aid can contain
            # the current clause, so lexical overlap is not a teaching score.
            emb=clip.picture(canvas)
            similarity=text@emb
            other=[j for j in [n-2,n-1,n+1,n+2] if 0<=j<len(text)]
            margin=float(similarity[n]-max((similarity[j] for j in other),default=0))
            scan=dict(t=at,label=recognize(canvas),clip=round(float(similarity[n]),4),
                      margin=round(margin,4),contrast=round(float(np.asarray(canvas.convert('L')).std()),2))
            scans[n].append(scan)
    if not limit and any(not s for s in scans):raise ValueError('Scene missing')
    return dict(source=movie.name,sha256=hashlib.sha256(movie.read_bytes()).hexdigest(),
                pcm=sound['pcm'],frames=sum(map(len,scans)),model='CLIP ViT-B/32 int8 + ' + ('Apple Vision' if sys.platform == 'darwin' else 'Windows OCR'),rows=scans)


if __name__=='__main__':
    import sys
    clip=Clip()
    with ocr() as recognize:
        for p in sorted(ROOT.glob('*/index.json')):
            if sys.argv[1:] and p.parent.name not in sys.argv[1:]:continue
            info=read_json(p)
            movie=PROJECT/info['video'].lstrip('/')
            sound=read_json(movie.with_suffix('.asr.json'))
            report=watch(movie,info,sound,clip,recognize)
            write_json(movie.with_suffix('.vision.json'),report)
            print(p.parent.name,report['frames'],report['rows'][0][0]['label'][:100],flush=True)
