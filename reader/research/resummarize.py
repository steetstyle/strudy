"""Replay summaries on a clean directory of extractions. Read evaluation inputs only after generation."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile

READER=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(READER))
from common import CACHE,PROJECT,OUTPUT,read_json


def generate():
    import local_summary as ls
    import refine
    import summarize
    ranker=ls.Ranker()
    for path in sorted(OUTPUT.glob("*/extract.json")):
        data=read_json(path)
        assert not (path.parent/"summary.json").exists()
        doc=ls.generate(path.parent.name,ranker)
        assert doc["method"]=="local-excerpts" and doc["coverage"]["writer_id"]
        _,paras=summarize.document_text(data["title"],summarize.source_paragraphs(data))
        refine.verify(doc["coverage"],paras)


def main():
    root=PROJECT/"output"/"updated"
    rows=read_json(root/"media.json")
    chapters=[r for r in rows if r["kind"]!="paper" and r["id"].startswith("ch")]
    sources=[r["id"] for r in rows if r["kind"]=="paper"]+[r["id"] for r in chapters[:1]]
    with tempfile.TemporaryDirectory(prefix="strudy-replay-",dir=CACHE) as temp:
        output=Path(temp)/"output"/"updated"
        for name in sources:
            folder=output/name
            folder.mkdir(parents=True)
            shutil.copyfile(root/name/"extract.json",folder/"extract.json")
        env=dict(os.environ,STRUDY_PROJECT=temp,STRUDY_OUTPUT=str(output),HF_HUB_OFFLINE="1")
        subprocess.run([sys.executable,"-u",str(Path(__file__).resolve()),"--generate"],env=env,check=True)
        # The unchanged evaluator also reports the original score. Supply old rows now.
        for name in sources:
            prior=root/name/"summary.baseline.json"
            shutil.copyfile(prior if prior.exists() else root/name/"summary.json",
                            output/name/"summary.baseline.json")
        subprocess.run([sys.executable,str(READER/"research"/"coverage_experiment.py"),"--root",str(output)],
                       check=True)


if __name__=="__main__":
    generate() if sys.argv[1:]==["--generate"] else main()
