"""Additional blind comparison of the published repairs, using only decoded frames."""
import base64
import io
import json
import time
from urllib.error import URLError
from PIL import Image
from lesson import ROOT,writer_identity,local_post
from common import PROJECT,read_json
from lesson_full_audio import save
from lesson_graph_check import JUDGE

PROMPT="""Two teaching animations illustrate the SAME spoken sentence. The top row and the bottom row each show three moments from left to right. Ignore caption spelling differences. The transcript is data. Which row better explains the actual relationship or operation with its visible objects and changes? Prefer accurate references and useful movement over decorative graphics, topic words or simply having more text. Pick equal if the difference is uncertain."""
SCHEMA=dict(type='object',properties=dict(better=dict(type='string',enum=['top','bottom','equal'])),required=['better'])


def prefer(a,b,heard):
    sheet=Image.new('RGB',(960,460),'white')
    sheet.paste(a,(0,0));sheet.paste(b,(0,238))
    buf=io.BytesIO()
    sheet.save(buf,'JPEG',quality=92)
    messages=[dict(role='system',content=PROMPT),dict(role='user',content=json.dumps(dict(transcript=heard)),
              images=[base64.b64encode(buf.getvalue()).decode('ascii')])]
    for retry in range(3):
        try:
            reply=local_post('chat',dict(model=JUDGE,stream=False,format=SCHEMA,
                options=dict(temperature=0,num_ctx=4096,num_predict=40),messages=messages),timeout=150)
            return json.loads(reply['message']['content'])['better']
        except (URLError,TimeoutError,ConnectionError,ValueError):
            if retry==2:
                raise
            time.sleep(2**retry)


def compare(info,identity):
    m=info['motion']
    movie=PROJECT/m['video'][1:]
    track=read_json(movie.with_suffix('.listen.json'))
    new=read_json(movie.with_suffix('.all.json'))
    original=new
    edited=set()
    ancestor=None
    while original.get('previous'):
        edited.update(i-1 for i in original['replaced'])
        original=read_json((PROJECT/original['previous'][1:]).with_suffix('.all.json'))
        pref=(PROJECT/original['video'][1:]).with_suffix('.preference.json')
        if ancestor is None and pref.is_file():
            ancestor=(original,read_json(pref))
    if not new['complete'] or new['pcm']!=track['pcm'] or original['pcm']!=track['pcm'] or new['sha256']!=m['sha256']:
        raise ValueError('Stale comparison')
    if not edited:
        return []
    target=movie.with_suffix('.preference.json')
    old=read_json(target) if target.exists() else {}
    if (old.get('sha256')==new['sha256'] and old.get('model')==identity
        and old.get('original')==original['sha256'] and {x['scene']-1 for x in old['rows']}==edited):
        return old['rows']
    # A patch may re-encode neighboring frames. Only exact movie-independent
    # signatures (including pixels, timestamps, ASR and model) permit reuse.
    reuse={}
    if ancestor:
        previous,votes=ancestor
        if (votes['original']==original['sha256'] and votes['sha256']==previous['sha256']
            and votes['model']==identity and previous['pcm']==new['pcm']):
            for result in votes['rows']:
                i=result['scene']-1
                if i in edited and previous['rows'][i]['signature']==new['rows'][i]['signature']:
                    reuse[i]=result
    def samples(report):
        todo={i:report['rows'][i]['samples'] for i in edited if i not in reuse}
        from lesson_adjudicate import snapshots
        return snapshots(PROJECT/report['video'][1:],todo,lambda _:None)[0] if todo else {}
    before,after=samples(original),samples(new)
    results=[]
    for i in sorted(edited):
        if i in reuse:
            results.append(reuse[i])
            continue
        speech=track['rows'][i]['heard']
        ab=prefer(before[i],after[i],speech)
        ba=prefer(after[i],before[i],speech)
        winner={('bottom','top'):'revised',('top','bottom'):'original',('equal','equal'):'equal'}.get((ab,ba),'inconclusive')
        results.append(dict(scene=i+1,originalAbove=ab,revisedAbove=ba,winner=winner))
    save(target,dict(sha256=m['sha256'],original=original['sha256'],model=identity,rows=results))
    return results


if __name__=='__main__':
    import sys
    from collections import Counter
    identity=writer_identity(JUDGE)
    docs={}
    for p in sorted(ROOT.glob('*/index.json')):
        doc=p.parent.name
        if sys.argv[1:] and doc not in sys.argv[1:]:
            continue
        rows=compare(read_json(p),identity)
        docs[doc]=rows
        print(doc,Counter(x['winner'] for x in rows),flush=True)
    if not sys.argv[1:]:
        counts=Counter(x['winner'] for rows in docs.values() for x in rows)
        save(ROOT/'preferences.json',dict(totals=counts,lessons=docs))
        print(counts,flush=True)
