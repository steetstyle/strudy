"""Revisit a frozen set of inconclusive decisions or failed visual probes locally."""
import sys
import time
from common import read_json,PROJECT
from lesson import ROOT
from lesson_all import video
from lesson_full_repair import repair_pass
from lesson_full_audio import save


def freeze():
    target=ROOT/'reconsider-cohort.json'
    if target.exists():
        raise FileExistsError('The reference cuts are already frozen')
    measurements=read_json(ROOT/'conflict-holdout.json')['lessons']
    results=read_json(ROOT/'conflict-report.json')['lessons']
    cohort={}
    for doc,result in results.items():
        m=read_json(ROOT/doc/'index.json')['motion']
        checks=measurements[doc]
        if result['sha256']!=m['sha256'] or checks['sha256']!=m['sha256']:
            raise ValueError('Stale report')
        times={str(h['scene']):h for h in checks['rows']}
        if sorted(map(int,times))!=sorted(r['scene'] for r in result['rows']):
            raise ValueError('Different cohorts')
        warnings=[h['scene'] for h in checks['rows'] if h['after']['mean']<=0]
        scenes=[r['scene'] for r in result['rows'] if not r['verified'] or r['scene'] in warnings]
        cohort[doc]=dict(sha256=m['sha256'],video=m['video'],scenes=scenes,clock=times,warnings=warnings)
    save(target,cohort)


def verify_ready(docs=(),timeout=2400):
    from lesson import writer_identity
    from lesson_recheck import measure
    from lesson_graph_check import JUDGE
    from lesson_vision import ocr
    from lesson_audio import load_asr
    from lesson_certify import certify
    identity=writer_identity(JUDGE)
    asr=None
    pending={d:c for d,c in read_json(ROOT/'reconsider-cohort.json').items() if c['scenes'] and (not docs or d in docs)}
    if docs:
        pending={d:pending[d] for d in docs}
    deadline=time.monotonic()+timeout
    with ocr() as recognize:
        while pending:
            for doc,spec in list(pending.items()):
                log=(PROJECT/spec['video'][1:]).with_suffix('.reconsider.json')
                if not log.exists() or not read_json(log).get('complete'):
                    continue
                info=read_json(ROOT/doc/'index.json')
                if info['motion']['sha256']!=spec['sha256']:
                    print(doc,'checking assembled movie',flush=True)
                    review=measure(doc,identity,recognize)
                    if asr is None:
                        asr=load_asr()
                    cert=certify(info,doc,asr,recognize,identity)
                    if cert['sha256']!=review['sha256']:
                        raise ValueError('Cut changed during review')
                    print(doc,{r['scene']:r['winner'] for r in review['rows'] if r['scene'] in spec['scenes']},flush=True)
                del pending[doc]
            if pending:
                if time.monotonic()>deadline:
                    raise TimeoutError(list(pending))
                time.sleep(5)


def extend(docs,mode='context'):
    from lesson_conflict_report import chain
    cohort=read_json(ROOT/'reconsider-cohort.json')
    for doc in docs or cohort:
        spec=cohort[doc]
        if not spec['scenes']:
            continue
        start=PROJECT/spec['video'][1:]
        if not read_json(start.with_suffix('.reconsider.json')).get('complete'):
            raise ValueError('First pass still active')
        parent=video(read_json(ROOT/doc/'index.json')['motion'])
        replaced={n for _,ids in chain(parent,start) for n in ids}
        remaining=set(spec['scenes'])-replaced
        if mode=='examples':
            from lesson_quantity_map import shape
            rows=read_json(ROOT/doc/'index.json')['rows']
            remaining={n for n in remaining if (shape(rows[n-1]['text'].split()) or {}).get('unit')=='examples'}
        if not remaining or parent.with_suffix('.'+mode+'.json').exists():
            continue
        repair_pass(doc,lambda msg:print(msg,flush=True),third=mode,only=remaining)


def run(docs):
    cohort=read_json(ROOT/'reconsider-cohort.json')
    for doc in docs or cohort:
        spec=cohort[doc]
        if not spec['scenes']:
            continue
        m=read_json(ROOT/doc/'index.json')['motion']
        if m['sha256']!=spec['sha256']:
            print(doc,'already edited',flush=True)
            continue
        log=video(m).with_suffix('.reconsider.json')
        if log.exists() and read_json(log).get('complete'):
            continue
        repair_pass(doc,lambda msg:print(msg,flush=True),third='reconsider',only=set(spec['scenes']))
        save(log,dict(read_json(log),complete=True))


if __name__=='__main__':
    if sys.argv[1:2]==['--verify-ready']:
        verify_ready(sys.argv[2:])
    elif sys.argv[1:]==['--freeze']:
        freeze()
    elif sys.argv[1:2]==['--extend']:
        extend(sys.argv[2:])
    elif sys.argv[1:2]==['--examples']:
        extend(sys.argv[2:],'examples')
    else:
        run(sys.argv[1:])
