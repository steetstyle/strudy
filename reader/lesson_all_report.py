"""Create a linked, auditable before / after index from the current MP4 manifests."""
from __future__ import annotations
import argparse
import hashlib
import time

from common import read_json,PROJECT
from lesson import ROOT
from lesson_full_audio import save


def load_movie(movie,sha):
    path=movie.with_suffix('.all.json')
    if not path.exists():
        return None
    data=read_json(path)
    if data['sha256']!=sha:
        raise ValueError('Incorrect review edition')
    return data


def summarize(path,verify=False):
    info=read_json(path)
    m=info['motion']
    movie=PROJECT/m['video'][1:]
    audio=movie.with_suffix('.listen.json')
    sound=read_json(audio) if audio.is_file() else None
    if sound and (sound['pcm']!=m['pcm'] or sound['sha256']!=m['sha256']):
        raise ValueError('Wrong audio')
    total=len(info['rows'])
    data=load_movie(movie,m['sha256'])
    report=dict(document=path.parent.name,title=info['title'],video=m['video'],sha256=m['sha256'],
                total=total,heard=len(sound['rows']) if sound else 0,
                audioFlags=sum(bool(r['flags']) for r in sound['rows']) if sound else 0,
                checked=0,confirmed=0,before=0,replaced=0,rejudged=0,
                clipBefore=0,clipAfter=0,combined=0,combinedBefore=0,edits=[],unresolved=[])
    contrast=movie.with_suffix('.contrast.json')
    if not data or not contrast.exists():
        if verify:
            raise ValueError('Review missing')
        return report
    if verify:
        if (not data['complete'] or len(data['rows'])!=total or report['heard']!=total
                or hashlib.sha256(movie.read_bytes()).hexdigest()!=m['sha256']):
            raise ValueError('Incomplete review or stale movie')
    now=read_json(contrast)
    first=data
    old=now
    changed=set()
    judged=set()
    predecessors={}
    seen=set()
    while first.get('previous'):
        if first['sha256'] in seen:
            raise ValueError('Loop in revision history')
        seen.add(first['sha256'])
        changed.update(first.get('replaced',[]))
        judged.update(r['scene'] for r in first['rows'] if r.get('rejudged'))
        prev=PROJECT/first['previous'][1:]
        if prev.with_suffix('.challengers.json').is_file():
            for n in first.get('replaced',[]):
                predecessors.setdefault(n,first['previous'])
        old=read_json(prev.with_suffix('.contrast.json'))
        first=load_movie(prev,old['sha256'])
    if now['sha256']!=m['sha256'] or len(now['rows'])!=total:
        raise ValueError('Invalid CLIP data')
    preference=movie.with_suffix('.preference.json')
    prefs=read_json(preference) if preference.exists() else {}
    choices={r['scene']:r['winner'] for r in prefs.get('rows',[])} if prefs.get('sha256')==m['sha256'] else {}
    second=movie.with_suffix('.adjudicated.json')
    review=read_json(second) if second.exists() else {}
    decisions={}
    if (review.get('sha256')==m['sha256'] and review.get('original')==first['sha256']
            and review.get('protocol')=='pointwise-reversal-v1' and review.get('model')==data['identity']):
        decisions={r['scene']:r for r in review['rows']}
    events_path=movie.with_suffix('.events.json')
    events=read_json(events_path) if events_path.exists() else {}
    followup={}
    if (events.get('protocol')=='event-review-v2' and events.get('model')==data['identity']
            and events.get('sha256')==m['sha256'] and events.get('original')==first['sha256']):
        followup={r['scene']:r for r in events['rows']}
    report.update(checked=len(data['rows']),replaced=len(changed),rejudged=len(judged),original=first['video'],
                  judge=data['judge'],asr=data['asr'],protocol=data['protocol'])
    for k,item in enumerate(data['rows']):
        a=first['rows'][k]
        b=old['rows'][k]
        c=now['rows'][k]
        n=k+1
        if any(x['scene']!=n for x in (a,b,c,item)):
            raise ValueError('Out of order')
        if verify and item['signature']!=a['signature'] and n not in judged:
            raise ValueError('Missing replay')
        passed=item['verdict']=='consistent'
        was=a['verdict']=='consistent'
        report['before']+=was
        report['confirmed']+=passed
        report['clipBefore']+=b['margin']>0
        report['clipAfter']+=c['margin']>0
        report['combinedBefore']+=was and b['margin']>0
        report['combined']+=passed and c['margin']>0
        details=dict(scene=n,time=item['start'],before=a['verdict'],after=item['verdict'],
                     beforeMargin=round(b['margin'],5),margin=round(c['margin'],5),style=item['style'])
        if n in changed:
            details['preference']=choices.get(n,'pending')
            if n in decisions:
                second=decisions[n]
                details.update(secondOpinion=second['winner'],votes=second['votes'],
                               previouslyUnstable=second['previouslyUnstable'])
                if n in followup and followup[n]['prior']==second['winner']:
                    event=followup[n]
                    details.update(eventVerdict=event['winner'],eventVotes=event['votes'],
                                   eventCohort=event['cohort'],eventAlternative=event.get('alternative'))
                    if event.get('cohort') and n in predecessors:
                        details['previousVideo']=predecessors[n]
            report['edits'].append(details)
        if not passed or c['margin']<=0:
            details['reason']=item['verdict'] if not passed else 'similarity'
            report['unresolved'].append(details)
    return report


def update(verify=False):
    entries=[summarize(path,verify) for path in sorted(ROOT.glob('*/index.json')) if read_json(path).get('motion')]
    keys=('total','heard','audioFlags','checked','confirmed','before','replaced','rejudged',
          'clipBefore','clipAfter','combined','combinedBefore')
    totals={key:sum(x[key] for x in entries) for key in keys}
    totals.update(videos=len(entries),pending=totals['checked']-totals['combined'])
    totals['preference']={key:sum(edit['preference']==key for entry in entries for edit in entry['edits'])
                          for key in ('revised','original','inconclusive','equal','pending')}
    earlier=[edit for entry in entries for edit in entry['edits'] if edit.get('previouslyUnstable')]
    totals['reassessment']={key:sum(x['secondOpinion']==key for x in earlier)
                            for key in ('revised','original','inconclusive','equal')}
    totals['eventCohorts']={cohort:{key:sum(x.get('eventCohort')==cohort and x.get('eventVerdict')==key for x in earlier)
                            for key in ('revised','original','inconclusive')} for cohort in ('inconclusive','original')}
    path=ROOT/'conflict-report.json'
    if path.exists():
        audit=read_json(path)
        valid=[]
        for lesson in entries:
            doc=audit['lessons'].get(lesson['document'],{})
            if doc.get('sha256')!=lesson['sha256']:
                continue
            lookup={r['scene']:r for r in doc['rows']}
            for item in lesson['edits']:
                result=lookup.get(item['scene'])
                if not result:
                    continue
                item.update(repairRounds=len(result['rounds']),improved=result['verified'],
                            earlierIssue=result['initial'],diagnosis=result['rounds'][0]['diagnosis'],
                            quarter=result['rounds'][0]['quarter'])
                if result['changed']:
                    item['previousVideo']=result['priorCut']
                valid.append(item)
        if len(valid)==audit['totals']['targets']:
            totals['conflicts']=audit['totals']
            holdout=ROOT/'conflict-holdout.json'
            if holdout.is_file():
                control=read_json(holdout)
                checked=0
                for lesson in entries:
                    source=control['lessons'].get(lesson['document'],{})
                    if source.get('sha256')!=lesson['sha256']:
                        continue
                    by_id={r['scene']:r for r in source['rows']}
                    for item in lesson['edits']:
                        if 'repairRounds' not in item or item['scene'] not in by_id:
                            continue
                        check=by_id[item['scene']]
                        item.update(holdoutMargin=check['after']['mean'],priorHoldoutMargin=check['before']['mean'],
                                    orderGap=check['after']['reverseGap'])
                        checked+=1
                if checked==len(valid):
                    totals['holdout']=control['totals']
                    fresh=ROOT/'conflict-fresh.json'
                    if fresh.is_file():
                        extra=read_json(fresh)
                        if (extra['lessons'].keys()==control['lessons'].keys() and
                                all(v['sha256']==control['lessons'][doc]['sha256']
                                    for doc,v in extra['lessons'].items())):
                            totals['fresh']=extra['totals']
    data=dict(totals=totals,lessons=entries,verified=verify,updated=int(time.time()))
    save(ROOT/'all-scenes.json',data)
    return totals


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--follow',action='store_true')
    args=parser.parse_args()
    for _ in range(240):
        counts=update(args.verify)
        print(counts,flush=True)
        if not args.follow or counts['checked']==counts['total']:
            break
        time.sleep(20)
