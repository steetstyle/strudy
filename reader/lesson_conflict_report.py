"""Report actual edit attempts, earlier outcomes and the final MP4 verdicts."""
from collections import Counter
import hashlib
from common import PROJECT,read_json
from lesson import ROOT
from lesson_all import video
from lesson_full_audio import save


def index(rows):
    return {r['scene']:r for r in rows}


def chain(movie,first):
    versions=[]
    seen=set()
    while movie!=first:
        if movie in seen:
            raise ValueError('Circular edit history')
        seen.add(movie)
        info=read_json(movie.with_suffix('.all.json'))
        if not info.get('previous'):
            raise ValueError('Missing frozen cut in edit history')
        versions.append((movie,info.get('replaced',[])))
        movie=PROJECT/info['previous'][1:]
    return [(first,[])]+versions[::-1]


def attempts(versions,n):
    output=[]
    for path,_ in versions:
        for suffix in ('.conflicts.json','.retry-conflicts.json','.comparisons.json','.reconsider.json','.boards.json',
                       '.context.json','.examples.json'):
            log=path.with_suffix(suffix)
            if not log.exists():
                continue
            ledger=read_json(log)
            if ledger['source']!=read_json(path.with_suffix('.all.json'))['sha256']:
                raise ValueError('Invalid edit log')
            for s in ledger['attempts'].get(str(n),[]):
                if not s['previews']:
                    continue
                steps=s['attempts']
                item=dict(stage=s['stage'],diagnosis=s['direction']['problem'],quarter=s['direction']['quarter'],
                          previews=len(s['previews']),encoded=sum('pixels' in x for x in steps),
                          selected=any(x.get('selected') for x in steps),
                          compared=sum('verdicts' in x for x in steps),directions=s['direction']['diagnosisKey'])
                item['candidates']=[dict(layout=t['geometry'],reason=t.get('reason'),scores=t.get('verdicts'),
                                        nominated=t['accepted']) for t in steps]
                output.append(item)
    return output


def audit(doc,cohort,before,after):
    from lesson_conflicts import challenges
    first=PROJECT/cohort['video'][1:]
    m=read_json(ROOT/doc/'index.json')['motion']
    current=video(m)
    versions=chain(current,first)
    original=read_json(first.with_suffix('.events.json'))
    prior=index(read_json(first.with_suffix('.adjudicated.json'))['rows'])
    final=read_json(current.with_suffix('.events.json'))
    revised=index(read_json(current.with_suffix('.adjudicated.json'))['rows'])
    verify=read_json(current.with_suffix('.certified.json'))
    for path,expected in ((current,m['sha256']),(first,cohort['incumbent'])):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError('Changed MP4')
    if (before['sha256']!=cohort['incumbent'] or after['sha256']!=m['sha256'] or before['rows']!=after['rows']
            or before['pcm']!=after['pcm'] or verify['sha256']!=m['sha256'] or after['pcm']!=verify['pcm']
            or original['sha256']!=cohort['incumbent'] or final['sha256']!=m['sha256']
            or final['original']!=original['original'] or final['model']!=original['model']):
        raise ValueError('Mismatched media or evidence')
    base=index(original['rows'])
    published=index(final['rows'])
    if set(index(after['rows']))!=set(cohort['scenes']):
        raise ValueError('Missing speech replay')
    results=[]
    for n in cohort['scenes']:
        old=base[n]
        latest=published[n]
        if old['winner']!='inconclusive' or old['ticks']!=latest['ticks'] or old['alternative']!=latest['alternative']:
            raise ValueError('Changed scene selection, timing or hard negative')
        checks=challenges(prior[n],old,revised[n]['revised'],latest['revised'])
        if checks['original']['winner']!=latest['winner']:
            raise ValueError('Recomputed verdict mismatch')
        edited=any(n in ids for _,ids in versions)
        changed=edited and all(x['winner']=='revised' for x in checks.values())
        rounds=attempts(versions,n)
        if len(rounds)<2 or not any(x['encoded'] for x in rounds):
            raise ValueError(f'Incomplete attempts for {doc} scene {n}')
        flags=old['votes'].values()
        results.append(dict(scene=n,rounds=rounds,changed=edited,verified=changed,
            initial='conflict' if min(flags)<0<max(flags) else 'insufficient',
            beforeVotes=old['votes'],afterVotes=latest['votes'],comparisons=checks,
            priorCut=cohort['video'],finalCut=m['video'],audioReplayed=True))
    return dict(sha256=m['sha256'],rows=results)


def summarize():
    before=read_json(ROOT/'conflict-before.json')
    after=read_json(ROOT/'conflict-after.json')
    docs={doc:audit(doc,c,before[doc],after[doc]) for doc,c in read_json(ROOT/'conflict-cohort.json').items()}
    rows=[r for d in docs.values() for r in d['rows']]
    rounds=[s for r in rows for s in r['rounds']]
    counts=dict(targets=len(rows),changed=sum(r['changed'] for r in rows),verified=sum(r['verified'] for r in rows),
                heard=sum(r['audioReplayed'] for r in rows),initial=Counter(r['initial'] for r in rows),
                previews=sum(s['previews'] for s in rounds),encoded=sum(s['encoded'] for s in rounds),
                compared=sum(s['compared'] for s in rounds),attemptedByRound=Counter(s['stage'] for s in rounds),
                improvedByRound=Counter(s['stage'] for r in rows if r['verified'] for s in r['rounds'] if s['selected']),
                retained=[(doc,r['scene']) for doc,d in docs.items() for r in d['rows'] if not r['changed']])
    save(ROOT/'conflict-report.json',dict(totals=counts,lessons=docs))
    return counts


if __name__=='__main__':
    print(summarize())
