"""Full-cohort blind speech identification plus motion and relation review."""
from __future__ import annotations
import argparse
import hashlib
from common import PROJECT,read_json
from lesson import ROOT,writer_identity
from lesson_full_audio import save,recognize
from lesson_graph_check import JUDGE,judge,filmstrips
from lesson_graph_repair import instants,status
from lesson_motion import FPS
from lesson_motion_report import changed_pixels

PROTOCOL='all-scenes-v1'


def evidence(row):
    if 'graph' in row:
        return instants(row)
    start=round(row['start']*FPS)
    end=round(row['end']*FPS)-1
    if 'at' in row:
        a=row['at']
        b=min(a+54,end)
        return [a,(a+b)//2,b]
    events=sorted({n['tick'] for n in row['nodes']}|{t for t,_ in row.get('values',[])})
    return [start,min(end,events[len(events)//2]+24),end]


def video(m):
    return PROJECT/m['video'].lstrip('/')


def signature(identity,lines,i,times,frame):
    return hashlib.sha256(str((identity,lines,i,times)).encode()+frame.tobytes()).hexdigest()


def record(i,answer,sig,times,pixels,style,start):
    return dict(scene=i+1,signature=sig,result=answer,samples=times,pixels=pixels,
                style=style,start=start,verdict=status(answer,pixels))


def current(info,report):
    m=info['motion']
    return (report.get('protocol')==PROTOCOL and report.get('sha256')==m['sha256'] and
            report.get('pcm')==m['pcm'] and report.get('judge')==JUDGE and report.get('complete')
            and [r['scene'] for r in report['rows']]==list(range(1,len(info['rows'])+1)))


def full_check(doc,info,progress=print,*,refresh=False):
    m=info['motion']
    movie=video(m)
    if hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Unknown video')
    out=movie.with_suffix('.all.json')
    sound=movie.with_suffix('.listen.json')
    if not sound.is_file():
        from lesson_audio import load_asr
        recognize(doc,info,load_asr())
    heard=read_json(sound)
    if (heard['sha256']!=m['sha256'] or heard['pcm']!=m['pcm'] or
            heard['fingerprint']!=info['fingerprint'] or len(heard['rows'])!=len(info['rows'])):
        raise ValueError('Audio mismatch')
    lines=[r['heard'] for r in heard['rows']]
    plan=read_json(PROJECT/m['plan'][1:])['scenes']
    if len(plan)!=len(lines):
        raise ValueError('Missing scene')
    fixed={x['scene']-1:x['samples'] for x in read_json(PROJECT/m['audit'][1:])['rows']} if m.get('audit') else {}
    times={i:fixed[i] if i in fixed else evidence(r) for i,r in enumerate(plan)}
    frames=filmstrips(movie,times)
    pixels=changed_pixels(movie,plan)
    identity=writer_identity(JUDGE)
    report=dict(sha256=m['sha256'],video=m['video'],document=doc,identity=identity,judge=JUDGE,
                protocol=PROTOCOL,pcm=m['pcm'],total=len(lines),asr=heard['model'],
                audioFlags=sum(bool(x['flags']) for x in heard['rows']),complete=False,rows=[])
    old=read_json(out) if out.exists() and not refresh else {}
    entries={r['scene']:r for r in old.get('rows',[])} if old.get('protocol')==PROTOCOL else {}
    for i,row in enumerate(plan):
        sig=signature(identity,lines,i,times[i],frames[i])
        entry=entries.get(i+1,{})
        result=entry['result'] if entry.get('signature')==sig else judge(frames[i],lines,i)
        report['rows'].append(record(i,result,sig,times[i],pixels[i],row['style'],row['start']))
        if (i+1)%5==0 or i+1==len(lines):
            report['complete']=i+1==len(lines)
            report['confirmed']=sum(x['verdict']=='consistent' for x in report['rows'])
            save(out,report)
            progress(f"{doc} {i+1}/{len(lines)} · {report['confirmed']} confirmed")
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='*')
    parser.add_argument('--refresh',action='store_true')
    args=parser.parse_args()
    for p in sorted(ROOT.glob('*/index.json')):
        if not args.docs or p.parent.name in args.docs:
            full_check(p.parent.name,read_json(p),lambda x:print(x,flush=True),refresh=args.refresh)
