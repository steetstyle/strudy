"""Audit spoken sentences from the AAC track in each actual MP4, with local CTC."""
import os
import hashlib
import subprocess
from pathlib import Path
import numpy as np
from common import read_json,write_json,PROJECT,ffmpeg
from lesson import ROOT,record_for
from quality import recognition
from textprep import align_tokens


def pcm(movie):
    return subprocess.check_output([ffmpeg(),'-v','error','-xerror','-i',str(movie),
        '-map','0:a:0','-ar','16000','-ac','1','-f','s16le','-'])


def listen(movie,record,model):
    raw=pcm(movie)
    track=np.frombuffer(raw,dtype='<i2')
    if abs(len(track)/16000-record['duration'])>.12:
        raise ValueError('Audio duration mismatch')
    results=[]
    for g in record['groups']:
        for x in g['items']:
            wave=track[round(x['s']*16000):round(x['e']*16000)].astype(np.float32)/32768
            heard=model.greedy(model.logprobs(wave))
            result=recognition(' '.join(align_tokens(x['spoken'])),heard)
            if result['sequence_error']>.16 or result['cer']>.20:
                result['flags'].append('transcript')
            result['level']=round(float(10*np.log10(np.mean(wave**2)+1e-10)),2)
            if result['level']< -50:
                result['flags'].append('silent')
            results.append(result)
    return dict(pcm=hashlib.sha256(raw).hexdigest(),source=movie.name,
                fingerprint=record['fingerprint'],model='wav2vec2-large-960h-lv60-self',rows=results)


def load_asr():
    os.environ['HF_HUB_OFFLINE']='1'
    from align import Aligner
    return Aligner(local_files_only=True)


if __name__=='__main__':
    import sys
    model=load_asr()
    for path in sorted(ROOT.glob('*/index.json')):
        doc=path.parent.name
        if sys.argv[1:] and doc not in sys.argv[1:]:
            continue
        manifest=read_json(path)
        movie=PROJECT/manifest['video'].lstrip('/')
        from lesson_english import source
        report=listen(movie,source(doc),model)
        write_json(movie.with_suffix('.asr.json'),report)
        print(doc,len(report['rows']),sum(bool(x['flags']) for x in report['rows']),flush=True)
