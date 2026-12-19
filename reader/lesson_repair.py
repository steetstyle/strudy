"""Rebuild weak scenes in a separate file, then re-read the media before switching editions."""
from __future__ import annotations
import hashlib
from contextlib import ExitStack
from pathlib import Path
from common import PROJECT,read_json,write_json
from lesson import ROOT,record_for
from lesson_video import produce
from lesson_checks import score
from lesson_audio import listen,load_asr
from lesson_critic import inspect,JUDGE
from lesson_vision import Clip,watch,ocr


class LocalReview:
    def __enter__(self):
        self.resources=ExitStack()
        self.asr=None
        self.clip=None
        return self

    def __exit__(self,*exc):
        self.resources.close()

    def media(self,doc,info,progress=print):
        movie=PROJECT/info['video'].lstrip('/')
        digest=hashlib.sha256(movie.read_bytes()).hexdigest()
        afile=movie.with_suffix('.asr.json')
        vfile=movie.with_suffix('.vision.json')
        audio=read_json(afile) if afile.exists() else None
        vision=read_json(vfile) if vfile.exists() else None
        if not vision or not audio or vision['sha256']!=digest or audio['pcm']!=vision['pcm']:
            progress('Transcribing the audio track')
            if self.asr is None:self.asr=load_asr()
            from lesson_english import source
            audio=listen(movie,source(doc),self.asr)
            write_json(afile,audio)
            progress('Examining decoded frames')
            if self.clip is None:
                self.clip=Clip()
                self.read=self.resources.enter_context(ocr())
            vision=watch(movie,info,audio,self.clip,self.read)
            write_json(vfile,vision)
        return movie,audio,vision

    def check(self,doc,info,progress=print):
        movie,audio,vision=self.media(doc,info,progress)
        labels=inspect(movie,info,audio,vision,lambda n:progress('Checking explanations · '+n))
        from lesson_semantics import classify
        checks=score(info['rows'],audio,vision,labels)
        for item,advice in zip(checks,classify(info['rows']),strict=True):
            item['flags']=sorted(set(item['flags']+advice['issues']))
            item.update(proposal=advice['choice'],selector=advice['model'])
        return checks,audio,vision

    def revise(self,doc,progress=print,stage='all'):
        manifest=ROOT/doc/'index.json'
        base=read_json(manifest)
        if base.get('review',{}).get('selector'):
            if stage=='all':return self.finalize(doc,base,progress)
            return base
        published=base['video']
        if base.get('review'):
            if base.get('version')!=4:raise ValueError('Rebuild the English edition first')
            base={**base,'video':base['review']['original']}
            base.pop('review')
        before,original,first=self.check(doc,base,progress)
        target=manifest.with_name('candidate.json')
        if stage in ('all','render'):
            progress('Redrawing flagged scenes')
            new=produce(doc,progress,repairs=before)
            if stage=='render':return new
        else:new=read_json(target)
        if stage=='media':
            self.media(doc,new,progress)
            return new
        after,updated,last=self.check(doc,new,progress)
        if original['pcm']!=updated['pcm'] or new['fingerprint']!=base['fingerprint']:
            raise ValueError('Changed audio or source')
        if len(before)!=len(after):raise ValueError('Missing scenes')
        details=[]
        for oldrow,row,a,b in zip(base['rows'],new['rows'],before,after,strict=True):
            if any(oldrow[k]!=row[k] for k in ('text','section','start','end','src','page')):
                raise ValueError('Changed narration')
            if set(b['flags'])&{'blank','timing','audio'}:
                raise ValueError('Unsafe candidate')
            changed=(any(oldrow['design'][k]!=row['design'][k] for k in ('layout','left','right'))
                     or list(map(tuple,oldrow['emphasis']))!=list(map(tuple,row['emphasis'])))
            details.append(dict(changed=changed,before=a,after=b))
        new['review']=dict(model=JUDGE,selector=after[0]['selector'],speech=updated['model'],vision=last['model'],
            original=base['video'],initialFrames=first['frames'],frames=last['frames'],
            changed=sum(r['changed'] for r in details),pending=sum(bool(c['flags']) for c in after),
            audioErrors=sum(bool(r['flags']) for r in updated['rows']),rows=details,
            pcm=updated['pcm'],sha256=last['sha256'])
        if read_json(manifest)['video']!=published or record_for(doc,'topics')['fingerprint']!=base['fingerprint']:
            raise ValueError('Source changed while rendering')
        write_json(manifest,new)
        if stage=='all':return self.finalize(doc,new,progress)
        return new

    def finalize(self,doc,prior,progress):
        if prior['review'].get('languageCheck'):return prior
        from lesson_finalize import certify
        selected=self.finish(doc,prior,progress)
        progress('Checking units and qualifiers')
        candidate=produce(doc,progress,prior=selected,protect=True)
        return certify(self,doc,selected,candidate,progress)

    def finish(self,doc,prior,progress=print,candidate=None):
        rev=prior['review']
        if not rev['pending'] or 'secondPass' in rev:return prior
        manifest=ROOT/doc/'index.json'
        if candidate is None:
            progress('Rechecking uncertain diagrams')
            candidate=produce(doc,progress,prior=prior)
        checks,audio,vision=self.check(doc,candidate,progress)
        if audio['pcm']!=rev['pcm'] or prior['fingerprint']!=candidate['fingerprint']:
            raise ValueError('Audio or source changed')
        previous=[r['after'] for r in rev['rows']]
        for old,row in zip(prior['rows'],candidate['rows'],strict=True):
            if any(old[k]!=row[k] for k in ('text','section','start','end','src','page')):
                raise ValueError('Narration changed')
        def count(items):return sum(bool(r['flags']) for r in items)
        def severe(items):
            return sum(bool({'off_topic','missing_relation','unreadable'}&set(r['flags'])) for r in items)
        accept=(count(checks)<count(previous) and severe(checks)<=severe(previous)
                and not any(set(r['flags'])&{'blank','timing','audio'} for r in checks))
        meta=dict(accepted=accept,priorPending=count(previous),candidatePending=count(checks),
                  frames=vision['frames'],previous=prior['video'],candidate=candidate['video'])
        if accept:
            details=[]
            for d,c in zip(rev['rows'],checks,strict=True):
                details.append({**d,'after':c,'intermediate':d['after'],
                                'changed':d['changed'] or bool(d['after']['flags'])})
            candidate['review']={**rev,'rows':details,'pending':count(checks),'frames':vision['frames'],
                 'changed':sum(r['changed'] for r in details),'sha256':vision['sha256']}
            output=candidate
        else:output=prior
        output['review']['secondPass']=meta
        if read_json(manifest)['video']!=prior['video'] or record_for(doc,'topics')['fingerprint']!=prior['fingerprint']:
            raise ValueError('Lesson changed during refinement')
        write_json(manifest,output)
        return output


if __name__=='__main__':
    import sys
    with LocalReview() as reviewer:
        for path in sorted(ROOT.glob('*/index.json')):
            doc=path.parent.name
            if sys.argv[2:] and doc not in sys.argv[2:]:continue
            info=reviewer.revise(doc,lambda _:None,sys.argv[1] if sys.argv[1:] else 'all')
            print(doc,info['audit']['cues'],info.get('review',{}).get('pending'),flush=True)
