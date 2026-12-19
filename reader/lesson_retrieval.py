"""Measure whether decoded events single out their speech among all lesson sentences."""
import hashlib
from lesson_graph_repair import visual
from lesson_adjudicate import snapshots
from common import read_json
from lesson_full_audio import save


def rank_frames(strip,targets,i):
    clip=visual()
    values=[]
    for k in range(8):
        v=clip.picture(strip.crop((320*k,0,320*k+320,222)))
        scores=targets@v
        values.append(float((scores<scores[i]).sum())/max(1,len(scores)-1))
    return values


def ranks(movie,ref,clock,lines):
    if not clock:
        return {}
    cache_file=movie.parent/'retrieval-cache.json'
    cache=read_json(cache_file) if cache_file.is_file() else {}
    targets=visual().text(lines)
    results={i:[] for i in clock}
    for path in (ref,movie):
        frames,_=snapshots(path,clock,lambda _:None)
        for i,strip in frames.items():
            key=hashlib.sha256(str((lines,i,clock[i])).encode()+strip.tobytes()+targets.tobytes()).hexdigest()
            if key not in cache:
                cache[key]=rank_frames(strip,targets,i)
            results[i].append(cache[key])
        save(cache_file,cache)
    return results
