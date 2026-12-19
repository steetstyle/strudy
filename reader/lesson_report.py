"""Reproducible audit of the selected editions, including a held-out alignment check."""
from collections import Counter
import hashlib
from html import unescape
import av
from common import PROJECT,read_json,write_json
from lesson import ROOT
from lesson_english import MIXED,needs_translation
from lesson_vision import Clip
from lesson_checks import score


def mismatched_control(rows,audio,vision):
    """Test the OCR gate with rotated ASR, without reusing true-match CLIP scores."""
    spoken=audio['rows']
    swapped={'rows':spoken[1:]+spoken[:1]}
    neutral={'rows':[[{**f,'margin':0,'clip':0} for f in stack] for stack in vision['rows']]}
    labels=[dict(verdict='explains',visual='concept',at=r['start']) for r in rows]
    wrong=score(rows,swapped,neutral,labels)
    return sum('missing_words' in item['flags'] for item in wrong)


def control(movie,vision,audio,clip):
    """Hide the moving transcript, section heading and subtitles from the image encoder."""
    path=movie.with_suffix('.control.json')
    if path.exists():
        cached=read_json(path)
        if cached['sha256']==vision['sha256']:return cached
    utterances=[r['heard'] for r in audio['rows']]
    text=clip.text(utterances)
    wanted={round(stack[-1]['t'],3):n for n,stack in enumerate(vision['rows'])}
    results=[]
    with av.open(str(movie)) as video:
        for frame in video.decode(video=0):
            n=wanted.pop(round(frame.time,3),None)
            if n is None:continue
            img=frame.to_image().crop((20,245,700,497))
            cos=text@clip.picture(img)
            other=(n+len(cos)//2)%len(cos)
            adjacent=(n+1)%len(cos)
            results.append(dict(id=n,own=float(cos[n]),shifted=float(cos[other]),next=float(cos[adjacent])))
    if wanted or len(results)!=len(utterances):raise ValueError('Missing control scene')
    output=dict(sha256=vision['sha256'],rows=results)
    write_json(path,output)
    return output


def validate(f,clip):
    info=read_json(f)
    rev=info['review']
    movie=PROJECT/info['video'].lstrip('/')
    digest=hashlib.sha256(movie.read_bytes()).hexdigest()
    audio,vision,critic=[read_json(movie.with_suffix('.'+key+'.json')) for key in ('asr','vision','critic')]
    if not (digest==rev['sha256']==vision['sha256']==critic['signature'][2]
            and audio['pcm']==vision['pcm']==rev['pcm']==critic['signature'][3]):
        raise ValueError('Stale evidence')
    original=PROJECT/rev['original'].lstrip('/')
    if read_json(original.with_suffix('.asr.json'))['pcm']!=audio['pcm']:raise ValueError('Changed narration')
    rows=info['rows']
    n=len(rows)
    if not all(len(r['rows'])==n for r in (audio,vision,critic,rev)):raise ValueError('Missing review')
    captions=movie.with_suffix('.vtt').read_text('utf-8')
    spoken=' '.join(r['text'] for r in rows)
    recovered=' '.join(unescape(line) for line in captions.splitlines()[1:] if line and '-->' not in line)
    if recovered.split()!=spoken.split():raise ValueError('Captions differ from transcript')
    if info.get('language')!='en' or MIXED.search(spoken+' '+' '.join(s['label'] for s in info['sections'])) or any(needs_translation(r['text']) for r in rows):
        raise ValueError('Language check')
    for r,crit,frames in zip(rows,critic['rows'],vision['rows'],strict=True):
        if not any(abs(crit['at']-x['t'])<.001 for x in frames):raise ValueError('Cue mismatch')
        if not r.get('design') or any(not (0<=a<b<=len(r['text'].split())) for a,b in r['emphasis']):
            raise ValueError('Invalid model decision')
    controls=control(movie,vision,audio,clip)['rows']
    checked=rev['rows']
    flags=Counter(k for x in checked for k in x['after']['flags'])
    if rev['audioErrors'] or any(flags[k] for k in ('audio','timing','blank')):raise ValueError('Unsafe selection')
    return dict(document=f.parent.name,sha256=digest,scenes=n,seconds=info['duration'],frames=vision['frames'],
        translated=info.get('translated',0),before=sum(bool(x['before']['flags']) for x in checked),
        changed=rev['changed'],pending=rev['pending'],firstEdit=rev.get('secondPass',{}).get('priorPending',rev['pending']),
        secondAccepted=rev.get('secondPass',{}).get('accepted'),flags=flags,
        audioFlags=rev['audioErrors'],maxDriftSeconds=info['audit']['avError'],
        characterErrorSum=sum(x['cer'] for x in audio['rows']),
        lexicalWin=sum(x['after']['recall']>x['after']['neighbor'] for x in checked),
        shiftedTranscriptFlags=mismatched_control(rows,audio,vision),
        vsShifted=sum(r['own']>r['shifted'] for r in controls),vsNext=sum(r['own']>r['next'] for r in controls),
        reviewLink='http://127.0.0.1:8766/reader/player/studio.html?id='+f.parent.name+'&edition=topics&lesson=1&review=1',
        flagged=[dict(scene=i+1,time=row['start'],flags=assessment['after']['flags']) for i,(row,assessment)
                 in enumerate(zip(rows,checked,strict=True)) if assessment['after']['flags']])


def report(files):
    clip=Clip()
    docs=[validate(f,clip) for f in files]
    totals={k:sum(d[k] for d in docs) for k in ('scenes','seconds','frames','translated','before','changed','pending',
          'firstEdit','audioFlags','lexicalWin','vsShifted','vsNext','shiftedTranscriptFlags')}
    totals.update(videos=len(docs),maxDriftSeconds=max(x['maxDriftSeconds'] for x in docs),
          meanCharacterError=sum(x['characterErrorSum'] for x in docs)/totals['scenes'],
          accepted=sum(bool(x['secondAccepted']) for x in docs),flags=sum((x['flags'] for x in docs),Counter()))
    output=dict(totals=totals,lessons=docs)
    write_json(ROOT/'review-report.json',output)
    from lesson_dashboard import dashboard
    dashboard(totals,docs)
    print(totals)


if __name__=='__main__':
    report(sorted(ROOT.glob('*/index.json')))
