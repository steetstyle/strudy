"""Out-of-domain preview benchmark. Select the cohort before planning any scenes."""
from __future__ import annotations
import re
from lesson import BASE,ROOT,MODEL,record_for,read_json,write_json,writer_identity
from lesson_video import timing
from lesson_motion import FPS
from lesson_graph_check import JUDGE,judge
from lesson_graph_repair import prepare,preview,verify_graph,visual
from lesson_relations import programs,QUALIFIER,BOUNDS,NAMES

STRATA = dict(definition=NAMES,bound=BOUNDS,qualification=QUALIFIER,
              contrast=re.compile(r'\b(?:either|compared|unlike|whereas|versus)\b',re.I),
              components=re.compile(r'\b(?:include\w*|contain\w*|consist\w*|compris\w*)\b',re.I),
              other=re.compile('.'))


def select(per_group=2,exclude=()):
    docs = sorted(k for k in read_json(BASE/'topics.json') if re.fullmatch(r'ch\d+',k))
    used = set(exclude)
    cohort = []
    for name,pattern in STRATA.items():
        count = 0
        for doc in docs:
            if doc in used:
                continue
            record = record_for(doc,'topics')
            items = (x for g in record['groups'] for x in g['items'])
            for x in items:
                words = x['text'].split()
                if not (8<=len(words)<=22 and 3<=x['e']-x['s']<=12
                        and len(x.get('times',[]))==len(words)
                        and x.get('qc',{}).get('heard') and pattern.search(x['text'])):
                    continue
                if name=='other' and any(p.search(x['text']) for k,p in STRATA.items() if k!=name):
                    continue
                cue = round(x['s']*FPS)
                row = dict(start=x['s'],end=x['e'],times=timing(dict(start=x['s'],times=x['times'])),
                           graph=dict(core=False),text=x['text'],words=words,nodes=[dict(cue=cue,tick=cue)],
                           title=record['title'],section=0,total=1,page=x['src'],beats=[(0,len(words),cue)])
                cohort.append((dict(group=name,document=doc,src=x['src'],start=x['s'],
                                    fingerprint=record['fingerprint']),row,x['qc']['heard']))
                used.add(doc)
                count+=1
                break
            if count==per_group:
                break
    return cohort


def assess(holdout=False,repair=False):
    exclude = [entry['document'] for entry,_,_ in select()] if holdout else []
    cohort = select(exclude=exclude)
    if len(cohort)<2:
        raise ValueError('At least two independent transcripts required')
    lines = [x[2] for x in cohort]
    identity = writer_identity(MODEL)
    clip = visual()
    name = 'transfer-holdout' if holdout else 'transfer-report'
    baseline = read_json(ROOT/(name+'.json')) if repair else None
    report = dict(model=identity,judge=writer_identity(JUDGE),total=len(lines),passed=0,
                  protocol='Unpublished diagram previews vs existing chapter ASR, both orders',rows=[])
    if repair:
        if (baseline['model']!=identity or baseline['judge']!=report['judge'] or len(lines)!=baseline['total']
            or any(any(b.get(k)!=v for k,v in e.items()) for (e,_,_),b in zip(cohort,baseline['rows']))):
            raise ValueError('The original comparison cohort has changed')
        report['firstPass']=baseline['passed']
    for i,(entry,row,heard) in enumerate(cohort):
        if repair and baseline['rows'][i]['passed']:
            report['rows'].append(baseline['rows'][i])
            report['passed']+=1
            continue
        options = []
        target = clip.text([row['text']])[0]
        for candidate in programs(row,identity,context=repair):
            try:
                verify_graph(candidate)
                strip = preview(prepare(candidate))
            except ValueError:
                continue
            score = float(target@clip.picture(strip.crop((640,0,960,222))))
            options.append((score,strip,candidate['graph']))
        entry.update(passed=False,options=len(options))
        for score,strip,graph in sorted(options,key=lambda opt:-opt[0]):
            result = judge(strip,lines,i)
            entry.update(graph=graph,decision=result,score=score,
                         passed=result['matched'] and result['verdict']=='consistent')
            if entry['passed'] or not repair:
                break
        report['rows'].append(entry)
        report['passed']+=entry['passed']
        print(entry['document'],entry['group'],len(options),entry['passed'],flush=True)
    write_json(ROOT/(name+('-repair' if repair else '')+'.json'),report,indent=2)
    print(report['passed'], '/', report['total'])


if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--holdout',action='store_true')
    parser.add_argument('--repair',action='store_true')
    args=parser.parse_args()
    assess(args.holdout,args.repair)
