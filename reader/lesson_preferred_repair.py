"""Generate a challenger only for a cut that lost an independent comparison."""
from lesson_adjudicate import snapshots,sample_times,windows,assess_frames,decide
from lesson_vision import ocr
from lesson_all import evidence
from lesson_graph_check import judge,filmstrips
from lesson_graph_repair import visual,status,margin
from lesson_motion_report import changed_pixels
from lesson_splice import patch_scene
from lesson_full_audio import save
from common import read_json


def search_rounds(i,row,identity,lines,contrast,keys,parent,info,folder,log,progress,prior,judge_id):
    from lesson_full_repair import rank
    clip=visual()
    vectors=clip.text(lines)
    targets=vectors[[i,contrast['alternative']-1]]
    times=sample_times(row)
    timing=windows(row)
    cache_file=parent.parent/'pointwise-cache.json'
    cache=read_json(cache_file) if cache_file.exists() else {}
    finalists=[]
    with ocr() as recognize:
        for stage in ('sequence','grouped'):
            options=rank(row,identity,targets,contrast['margin'],reason=stage)
            progress(f"Scene {i+1} · {stage} · {len(options)} options")
            candidates=0
            for n,(score,pick) in enumerate(options):
                record=dict(stage=stage,geometry=pick['graph']['geometry'],group=pick['graph']['grouping'],
                            preview=score,accepted=False)
                log.append(record)
                try:
                    patch=patch_scene(parent,info,pick,keys,folder/f'{i}-{stage}-{n}',qp=4)
                    if times[0]<patch['start']:
                        record.update(reason='Late opening frame')
                        continue
                    strip=filmstrips(patch['file'],{i:evidence(pick)})[i]
                    pixels=changed_pixels(patch['file'],[pick])[0]
                    actual=margin(clip,strip,targets)
                    record.update(pixels=pixels,margin=actual)
                    if pixels<120 or actual<=0 or actual<contrast['margin']-.025:
                        continue
                    decision=judge(strip,lines,i)
                    record.update(result=decision)
                    if status(decision,pixels)!='consistent':
                        continue
                    strips,printed=snapshots(patch['file'],{i:times+timing[0]},recognize,hold_until=patch['stop'])
                    measured=assess_frames(strips[i],printed[i],lines,i,times,timing,judge_id,cache,clip,vectors)
                except ValueError as error:
                    record.update(reason=str(error))
                    continue
                save(cache_file,cache)
                against_old,votes=decide(prior['original'],measured)
                against_current,current_votes=decide(prior['revised'],measured)
                record.update(againstOriginal=against_old,againstCurrent=against_current,votes=votes,
                              currentVotes=current_votes,measured=measured)
                progress(f"{stage} {record['geometry']} · vs original {against_old} · vs incumbent {against_current} · {votes}")
                candidates+=1
                if against_current=='revised' and against_old=='revised':
                    record['accepted']=True
                    finalists.append((sum(votes.values()),sum(current_votes.values()),actual,patch,pick,record))
                    break
                if candidates>=4:
                    break
    if finalists:
        winner=max(finalists,key=lambda x:x[:3])
        winner[-1]['selected']=True
        return winner[3:5]
