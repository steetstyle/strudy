"""Independent local visual similarity. A negative margin triggers candidate search."""
from __future__ import annotations
import hashlib
from common import PROJECT,read_json
from lesson import ROOT
from lesson_graph_repair import visual
from lesson_graph_check import filmstrips,distractor
from lesson_full_audio import save
from lesson_all import video,evidence


def scores(movie,plan,lines):
    clip=visual()
    targets=clip.text(lines)
    times={i:evidence(row) for i,row in enumerate(plan)}
    result=[]
    for i,strip in filmstrips(movie,times).items():
        j=distractor(lines,i)
        # Headers and captions are outside the crop. Diagram labels remain visible.
        im=strip.crop((640,0,960,222))
        own,other=targets[[i,j]]@clip.picture(im)
        result.append(dict(scene=i+1,alternative=j+1,own=float(own),other=float(other),margin=float(own-other)))
    return result


def inspect(info):
    m=info['motion']
    movie=video(m)
    audio=read_json(movie.with_suffix('.listen.json'))
    if audio['sha256']!=m['sha256'] or hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Unverified movie')
    lines=[x['heard'] for x in audio['rows']]
    plan=read_json(PROJECT/m['plan'][1:])['scenes']
    data=dict(sha256=m['sha256'],rows=scores(movie,plan,lines))
    save(movie.with_suffix('.contrast.json'),data)
    return data


if __name__=='__main__':
    for p in sorted(ROOT.glob('*/index.json')):
        data=inspect(read_json(p))
        print(p.parent.name,len(data['rows']),sum(x['margin']<=0 for x in data['rows']),flush=True)
