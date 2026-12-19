"""Replay the frozen scenes with fresh local speech recognition and uncached blind matching."""
from collections import Counter
from common import read_json
from lesson import ROOT,writer_identity
from lesson_all import video,signature
from lesson_graph_check import JUDGE,judge
from lesson_adjudicate import snapshots
from lesson_graph_repair import status
from lesson_retry_listen import listen_targets,load_asr
from lesson_full_audio import save


def replay():
    identity=writer_identity(JUDGE)
    asr=load_asr()
    baseline=read_json(ROOT/'conflict-before.json')
    movies={}
    audio={}
    counts=Counter()
    for doc,c in read_json(ROOT/'conflict-cohort.json').items():
        m=read_json(ROOT/doc/'index.json')['motion']
        movie=video(m)
        data=read_json(movie.with_suffix('.all.json'))
        if data['sha256']!=m['sha256'] or data['identity']!=identity:
            raise ValueError('Stale visual evidence')
        sound=listen_targets(doc,movie,c['scenes'],asr)
        if (sound['rows']!=baseline[doc]['rows'] or sound['pcm']!=baseline[doc]['pcm']
                or sound['sha256']!=m['sha256']):
            raise ValueError('Narration mismatch')
        audio[doc]=sound
        lines=[x['heard'] for x in read_json(movie.with_suffix('.listen.json'))['rows']]
        ticks={n-1:data['rows'][n-1]['samples'] for n in c['scenes']}
        frames=snapshots(movie,ticks,lambda _:None)[0]
        results=[]
        for i,strip in frames.items():
            entry=data['rows'][i]
            if signature(identity,lines,i,ticks[i],strip)!=entry['signature']:
                raise ValueError(f'Changed decoded frames in {doc} scene {i+1}')
            decision=judge(strip,lines,i)
            verdict=status(decision,entry['pixels'])
            results.append(dict(scene=i+1,ticks=ticks[i],decision=decision,verdict=verdict,
                                sameAsEarlier=decision==entry['result']))
            counts.update([verdict])
        movies[doc]=dict(sha256=m['sha256'],rows=results)
        print(doc,dict(counts),flush=True)
    save(ROOT/'conflict-after.json',audio)
    save(ROOT/'reconsider-replay.json',dict(model=identity,totals=counts,lessons=movies))


if __name__=='__main__':
    replay()
