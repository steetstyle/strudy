"""Independent verification of visible evidence on the final published MP4s."""
from __future__ import annotations
import hashlib
import re
import av
from PIL import ImageOps
from common import PROJECT,read_json,write_json
from lesson import ROOT
from lesson_motion import FPS
from lesson_motion_review import comparison
from lesson_graph_check import reference
from lesson_vision import ocr
from lesson_audio import pcm


def terms(text):
    return set(re.findall(r'[a-z0-9]{3,}',text.casefold()))-{'and','the','for','our','with','this','from','are'}


def observed(movie,at,recognize):
    todo = sorted((tick,i) for i,tick in at.items())
    last = None
    with av.open(str(movie)) as video:
        for frame in video.decode(video=0):
            while todo and round(frame.time*FPS)>todo[0][0]:
                t,i = todo.pop(0)
                if last is None:
                    raise ValueError('Missing frame')
                yield i,recognize(ImageOps.invert(last.to_image().crop((10,181,710,661))))
            last = frame
            if not todo:
                return
        for t,i in todo:
            if not last or round(last.time*FPS)<t:
                raise ValueError('Video ends before the last evidence frame')
            yield i,recognize(ImageOps.invert(last.to_image().crop((10,181,710,661))))


def audit(info,recognize):
    m = info['motion']
    movie = PROJECT/m['video'][1:]
    if hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Stale video')
    if hashlib.sha256(pcm(movie)).hexdigest()!=m['pcm'] or m['pcm']!=info['review']['pcm']:
        raise ValueError('Audio track changed')
    history = read_json(PROJECT/m['audit'][1:])['rows']
    prior = comparison(m)
    if prior is None:
        raise ValueError('No comparison available')
    speech = reference(info)
    plan = read_json(PROJECT/m['plan'][1:])['scenes']
    # Keep captions, headers and the page indicator outside the OCR crop.
    times = {r['scene']-1:round(info['rows'][r['scene']-1]['end']*FPS)-1 for r in history}
    visible = dict(observed(movie,times,recognize))
    results = []
    for r in history:
        i = r['scene']-1
        j = r['after']['alternative']-1
        read = terms(visible[i])
        labels = terms(' '.join(x['label'] for x in plan[i]['graph']['parts']))
        anchor = read & labels
        results.append(dict(scene=i+1,read=visible[i],matches=len(anchor),expected=len(labels),
                            speechOverlap=len(read & terms(speech[i])),
                            otherOverlap=len(read & terms(speech[j]))))
    return dict(sha256=m['sha256'],pcm=m['pcm'],results=results)


if __name__=='__main__':
    docs = {}
    with ocr() as recognize:
        for path in sorted(ROOT.glob('*/index.json')):
            info = read_json(path)
            if info.get('motion',{}).get('audit'):
                docs[path.parent.name] = audit(info,recognize)
                print(path.parent.name,flush=True)
    results = [row for doc in docs.values() for row in doc['results']]
    summary = dict(videos=len(docs),scenes=len(results),readableAnchor=sum(r['matches']>0 for r in results),
                   closerToSpeech=sum(r['speechOverlap']>r['otherOverlap'] for r in results))
    write_json(ROOT/'graph-audit.json',dict(totals=summary,lessons=docs),indent=2)
    print(summary)
