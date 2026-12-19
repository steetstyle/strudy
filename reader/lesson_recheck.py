"""Validate published cuts and retry unresolved local edits in a bounded final pass."""
from common import read_json
from lesson import ROOT,writer_identity
from lesson_all import video
from lesson_graph_check import JUDGE
from lesson_preference import compare
from lesson_adjudicate import adjudicate
from lesson_events import review,collect
from lesson_quantity_map import shape
from lesson_vision import ocr
from lesson_full_repair import repair_pass
from lesson_certify import certify_all
from lesson_all_report import update


def measure(doc,identity,recognize):
    info=read_json(ROOT/doc/'index.json')
    compare(info,identity)
    adjudicate(doc,recognize,identity)
    return review(doc,recognize,identity)


def finish(doc,*,retry=False,comparisons=False,progress=print):
    """Always compare the assembled movie using the same independent controls."""
    identity=writer_identity(JUDGE)
    fixed=read_json(ROOT/'conflict-cohort.json')[doc]
    with ocr() as recognize:
        info=read_json(ROOT/doc/'index.json')
        latest=video(info['motion']).with_suffix('.events.json')
        if info['motion']['sha256']==fixed['incumbent'] or (comparisons and latest.exists()):
            result=read_json(latest)
        else:
            result=measure(doc,identity,recognize)
        open_ids=[x['scene'] for x in result['rows'] if x['scene'] in fixed['scenes'] and x['winner']=='inconclusive']
        if retry and open_ids:
            current=repair_pass(doc,progress,third='retry-conflicts')
            if current['sha256']!=result['sha256']:
                result=measure(doc,identity,recognize)
        if comparisons:
            remaining={x['scene'] for x in result['rows'] if x['scene'] in open_ids
                       and x['winner']=='inconclusive' and shape(info['rows'][x['scene']-1]['text'].split())}
            if remaining:
                current=repair_pass(doc,progress,third='comparisons',only=remaining)
                if current['sha256']!=result['sha256']:
                    result=measure(doc,identity,recognize)
        winners={x['scene']:x['winner'] for x in result['rows'] if x['scene'] in fixed['scenes']}
        if set(winners)!=set(fixed['scenes']):
            raise ValueError('Missing post-publication comparisons')
        progress(f'{doc} · final comparisons {winners}')
    if result['sha256']!=fixed['incumbent']:
        certify_all([doc])
    collect()
    update()
    return winners


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('docs',nargs='+')
    parser.add_argument('--retry',action='store_true')
    parser.add_argument('--comparisons',action='store_true')
    options=parser.parse_args()
    for name in options.docs:
        finish(name,retry=options.retry,comparisons=options.comparisons)
