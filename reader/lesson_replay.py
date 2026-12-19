"""Rejudge a complete repair cohort from actual decoded frames, keyed by frame contents."""
from __future__ import annotations
import argparse
import hashlib
from collections import Counter

from common import PROJECT, read_json, write_json
from lesson import ROOT,writer_identity
from lesson_graph_check import JUDGE,filmstrips,judge,reference
from lesson_graph_repair import status
from lesson_motion_report import changed_pixels


def confirmed(motion):
    """A replay file exists even after an unsuccessful attempt."""
    if not motion.get('audit'):
        return False
    path = (PROJECT/motion['video'][1:]).with_suffix('.replay.json')
    if not path.is_file():
        return False
    report = read_json(path)
    if report.get('sha256')!=motion['sha256'] or report.get('model')!=JUDGE:
        return False
    audit = read_json(PROJECT/motion['audit'][1:])
    results = report.get('results',{})
    return (bool(results) and audit['sha256']==motion['sha256']
            and set(results)=={str(r['scene']) for r in audit['rows']}
            and all(r['verdict']=='consistent' for r in results.values()))


def measure(info,identity,*,refresh=False):
    m = info['motion']
    movie = PROJECT/m['video'][1:]
    audit = read_json(PROJECT/m['audit'][1:])
    if audit['sha256'] != m['sha256'] or hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']:
        raise ValueError('Stale repair')
    scenes = read_json(PROJECT/m['plan'][1:])['scenes']
    lines = reference(info)
    times = {x['scene']-1:x['samples'] for x in audit['rows']}
    strips = filmstrips(movie,times)
    pixels = changed_pixels(movie,scenes)
    out = movie.with_suffix('.replay.json')
    cache = read_json(out) if out.exists() and not refresh else {}
    results = {}
    for i in sorted(times):
        signature = hashlib.sha256(str((identity,lines,i,times[i])).encode()+strips[i].tobytes()).hexdigest()
        entry = cache.get('results',{}).get(str(i+1),{})
        if entry.get('signature')!=signature:
            entry = dict(signature=signature,result=judge(strips[i],lines,i))
        entry.update(pixels=pixels[i],verdict=status(entry['result'],pixels[i]))
        results[str(i+1)] = entry
    report = dict(sha256=m['sha256'],identity=identity,model=JUDGE,results=results)
    write_json(out,report)
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--confirmed-only',action='store_true')
    args = parser.parse_args()
    identity = writer_identity(JUDGE)
    totals = Counter()
    for path in sorted(ROOT.glob('*/index.json')):
        info = read_json(path)
        if not info.get('motion',{}).get('audit'):
            continue
        entries = read_json(PROJECT/info['motion']['audit'][1:])['rows']
        if args.confirmed_only and any(x['verdict']!='consistent' for x in entries):
            continue
        data = measure(info,identity,refresh=args.refresh)
        results = data['results']
        totals.update(x['verdict'] for x in results.values())
        print(path.parent.name,len(results),[i for i,x in results.items() if x['verdict']!='consistent'],flush=True)
    print(totals)
