"""Reread a published cut without trusting the planner's predicted output."""
from __future__ import annotations
import hashlib
import argparse
from collections import Counter
from common import read_json
from lesson import ROOT,writer_identity
from lesson_all import current,signature,video
from lesson_audio import load_asr,listen
from lesson_english import source
from lesson_full_audio import save
from lesson_graph_audit import observed,terms
from lesson_graph_check import filmstrips,JUDGE
from lesson_motion_report import changed_pixels
from lesson_vision import ocr


def certify(info,doc,asr,recognize,identity):
    m=info['motion']
    movie=video(m)
    report=read_json(movie.with_suffix('.all.json'))
    if not current(info,report) or report['identity']!=identity or hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Wrong edition or vision model')
    sound=listen(movie,source(doc),asr)
    if sound['pcm']!=m['pcm'] or m['pcm']!=info['review']['pcm']:
        raise ValueError('Changed speech')
    lines=[r['heard'] for r in sound['rows']]
    audio=read_json(movie.with_suffix('.listen.json'))
    if lines!=[x['heard'] for x in audio['rows']]:
        raise ValueError('Audio recognition changed')
    times={i:r['samples'] for i,r in enumerate(report['rows'])}
    frames=filmstrips(movie,times)
    pixels=changed_pixels(movie,info['rows'])
    # Read the last evaluated moment from each diagram without captions.
    text=dict(observed(movie,{i:t[-1] for i,t in times.items()},recognize))
    checks=[]
    for i,item in enumerate(report['rows']):
        if signature(identity,lines,i,times[i],frames[i])!=item['signature'] or pixels[i]!=item['pixels']:
            raise ValueError(f'Changed picture or review evidence in {doc} scene {i+1}')
        words=terms(text[i])
        other=item['result']['alternative']-1
        checks.append(dict(scene=i+1,heardOverlap=len(words&terms(lines[i])),
                  distractorOverlap=len(words&terms(lines[other])),motionPixels=pixels[i],audioFlags=sound['rows'][i]['flags']))
    data=dict(document=doc,sha256=m['sha256'],pcm=sound['pcm'],identity=identity,rows=checks)
    save(movie.with_suffix('.certified.json'),data)
    return data


def certify_all(docs=()):
    summaries={}
    identity=writer_identity(JUDGE)
    asr=None
    with ocr() as recognize:
        for path in sorted(ROOT.glob('*/index.json')):
            info=read_json(path)
            if 'motion' not in info:
                continue
            doc=path.parent.name
            if docs and doc not in docs:
                continue
            m=info['motion']
            last=video(m).with_suffix('.certified.json')
            result=read_json(last) if last.exists() else {}
            if result.get('sha256')!=m['sha256'] or result.get('identity')!=identity:
                if asr is None:
                    asr=load_asr()
                result=certify(info,doc,asr,recognize,identity)
            rows=result['rows']
            counts=dict(replayed=len(rows),audioFlags=sum(bool(r['audioFlags']) for r in rows),
                        moving=sum(r['motionPixels']>=120 for r in rows),
                        overlap=sum(r['heardOverlap']>0 for r in rows),
                        closer=sum(r['heardOverlap']>r['distractorOverlap'] for r in rows))
            summaries[doc]=dict(sha256=m['sha256'],counts=counts)
            print(doc,counts,flush=True)
    if not docs:
        totals=sum((Counter(v['counts']) for v in summaries.values()),Counter())
        data=dict(totals=dict(totals,audioFlags=totals['audioFlags']),lessons=summaries)
        save(ROOT/'all-replay.json',data)
        print(data['totals'],flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    certify_all(parser.parse_args().docs)
