"""Warm the CTC cache from synthesized chunks, optionally sharing CPU/GPU results."""
import argparse

from common import OUTPUT, CACHE, read_json, write_json
import build
import summarize
from textprep import make_chunks
from media import playable


def edition(key):
    f = OUTPUT / key / "summary.local.json"
    return f if f.is_file() else f.parent / "summary.json"


def plan(full, skip=()):
    keys = sorted(read_json(OUTPUT/"library.json"), key=lambda k: (not k.startswith("p"),k))
    for key in keys:
        if key in skip:
            continue
        data = read_json(edition(key))
        if data.get("audio") and playable(OUTPUT/key/data["audio"], data["duration"], decode=True):
            continue
        yield key, False, make_chunks(summarize.summary_words(data), key+"_sum")
    for key in full:
        data=read_json(OUTPUT/key/"extract.json")
        yield key, True, make_chunks(build.flat_words(data),key)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", nargs="*", default=[])
    parser.add_argument("--skip", nargs="*", default=[])
    parser.add_argument("--voice", default="af_heart")
    parser.add_argument("--cpu",action="store_true")
    args=parser.parse_args()
    from align import Aligner
    from engines.worker import run_at_full_speed
    import torch
    if not args.cpu:
        run_at_full_speed()
    device="cpu" if args.cpu else "cuda"
    model=Aligner(device)
    model.share_cache=True
    records={}
    retries=[]
    for key, full, chunks in plan(args.full, args.skip):
        label=key+("-full" if full else "-summary")
        count=0
        for c in chunks:
            if model.device == "cuda" and torch.cuda.mem_get_info()[0] < 2400 * 1024**2:
                print("GPU belleği ana üretime bırakıldı.",flush=True)
                return
            path=build.chunk_wav_path("kokoro",args.voice,c.text)
            if not path.exists():
                break
            result=build.align_chunk(path,c,model)
            if result["sequence_error"]>build.MAX_SEQUENCE_ERROR or "unaligned" in result["flags"]:
                retries.append(c)
            count+=1
            if count%100==0:
                print(label,count,len(chunks),flush=True)
        if count:
            print(label,count,"/",len(chunks),flush=True)
            records[label]=[count,len(chunks)]
            write_json(CACHE/"jobs"/("aligned_"+model.device+".json"),records)
    for attempt in range(1,build.RETRIES+1):
        if not retries:
            break
        print(f"Toplu kalite kontrolü · {len(retries)} parça · deneme {attempt}", flush=True)
        paths={build.chunk_wav_path("kokoro",args.voice,c.text,attempt):c for c in retries}
        jobs=[dict(out=str(p),text=c.text) for p,c in paths.items()]
        build.run_engine("kokoro",args.voice,jobs,seed=1234+101*attempt)
        retries=[]
        for p,c in paths.items():
            result=build.align_chunk(p,c,model)
            if result["sequence_error"]>build.MAX_SEQUENCE_ERROR or "unaligned" in result["flags"]:
                retries.append(c)
    print("Mevcut parçaların hizalama taraması bitti.",flush=True)


if __name__=="__main__":
    main()
