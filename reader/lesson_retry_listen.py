"""Replay the frozen cohort directly from the soundtracks of the selected cuts."""
import hashlib
import numpy as np
from common import read_json,PROJECT
from lesson import ROOT
from lesson_audio import pcm,load_asr
from lesson_english import source
from lesson_all import video
from lesson_full_audio import save


def listen_targets(doc,movie,selection,asr):
    track=read_json(movie.with_suffix('.listen.json'))
    raw=pcm(movie)
    if hashlib.sha256(raw).hexdigest()!=track['pcm'] or hashlib.sha256(movie.read_bytes()).hexdigest()!=track['sha256']:
        raise ValueError('Incorrect edition')
    samples=np.frombuffer(raw,dtype='<i2')
    utterances=[x for group in source(doc)['groups'] for x in group['items']]
    results=[]
    for scene in selection:
        x=utterances[scene-1]
        chunk=samples[round(x['s']*16000):round(x['e']*16000)]
        heard=asr.greedy(asr.logprobs(chunk.astype(np.float32)/32768))
        row=track['rows'][scene-1]
        if not heard or heard!=row['heard'] or row['flags']:
            raise ValueError(f'Unexpected speech in {doc} scene {scene}')
        results.append(dict(scene=scene,heard=heard,pcm=hashlib.sha256(chunk.tobytes()).hexdigest()))
    return dict(sha256=track['sha256'],pcm=track['pcm'],model=track['model'],rows=results)


if __name__=='__main__':
    import sys
    baseline='--before' in sys.argv
    asr=load_asr()
    results={}
    for doc,c in read_json(ROOT/'conflict-cohort.json').items():
        movie=PROJECT/c['video'][1:] if baseline else video(read_json(ROOT/doc/'index.json')['motion'])
        result=listen_targets(doc,movie,c['scenes'],asr)
        if baseline and result['sha256']!=c['incumbent']:
            raise ValueError('Stale baseline')
        results[doc]=result
        print(doc,len(result['rows']),flush=True)
    if not baseline:
        prior=read_json(ROOT/'conflict-before.json')
        assert prior.keys()==results.keys()
        for doc,item in results.items():
            if item['pcm']!=prior[doc]['pcm'] or item['rows']!=prior[doc]['rows']:
                raise ValueError('Narration changed')
    save(ROOT/('conflict-before.json' if baseline else 'conflict-after.json'),results)
