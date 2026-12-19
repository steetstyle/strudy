"""Check the English publication cut independently of the repair loop."""
from common import read_json,write_json
from lesson import ROOT,record_for
from lesson_english import needs_translation
from lesson_semantics import NEGATION


def certify(reviewer,doc,prior,candidate,progress=print):
    rev=prior['review']
    if rev.get('languageCheck'):return prior
    path=ROOT/doc/'index.json'
    checks,audio,vision=reviewer.check(doc,candidate,progress)
    if audio['pcm']!=rev['pcm'] or candidate['fingerprint']!=prior['fingerprint']:
        raise ValueError('Changed source or audio')
    details=[]
    for prev,now,history,check in zip(prior['rows'],candidate['rows'],rev['rows'],checks,strict=True):
        if any(prev[k]!=now[k] for k in ('text','src','start','end','page','section')):
            raise ValueError('Changed source or timing')
        if needs_translation(now['text']):raise ValueError('Language check')
        match=NEGATION.search(now['text'])
        if match:
            pos=len(now['text'][:match.start()].split())
            if not any(a<=pos<b for a,b in now['emphasis']):raise ValueError('Missing qualifier')
        if set(check['flags'])&{'blank','audio','timing'}:raise ValueError('Media check')
        changed=history['changed'] or prev['emphasis']!=now['emphasis'] or prev['kind']!=now['kind']
        details.append({**history,'changed':changed,'after':check,'preflight':history['after']})
    candidate['review']={**rev,'rows':details,'languageCheck':True,'sha256':vision['sha256'],
        'frames':vision['frames'],'priorVideo':prior['video'],
        'pending':sum(bool(x['flags']) for x in checks),'changed':sum(x['changed'] for x in details)}
    if read_json(path)['video']!=prior['video'] or record_for(doc,'topics')['fingerprint']!=prior['fingerprint']:
        raise ValueError('Stale publication')
    write_json(path,candidate)
    return candidate
