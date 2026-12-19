"""Separate coverage of narrated paragraphs and all visible text on the existing development set."""
from collections import Counter,defaultdict
from pathlib import Path
import sys

READER=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(READER))
from common import read_json
import book_summary as book
import listen
import topics


def match(plan,cases,paras):
    # Each row refers to one PDF paragraph. Do not pool terms across different paragraphs.
    speech=defaultdict(list)
    for s in listen.sentences(plan):
        if listen.make_chunk(s).text!=s["spoken"] or s["e"]<=s["s"]:
            raise ValueError("Seslendirilen metinle eşleşmeyen cümle.")
        speech[s["src"]].append(s.get("wording",s["text"]))
    written=plan["reading"]
    scores=Counter()
    for n,anchor,question,_,terms,*extra in cases:
        for index,key in [(n,anchor),*(extra[0] if extra else [])]:
            if key not in paras[index-1]["text"]:
                raise ValueError(f"Kaynak değişti · {plan['id']} P{index}")
        def hit(text):
            return all(term in text.lower() for term in terms.split("|"))
        voice=hit(" ".join(speech[n-1]))
        page=voice or any(n-1 in note["src"] and hit(note["text"]) for note in written)
        if not page:
            print(plan["id"],question)
        scores.update(total=1,narrated=int(voice),visible=int(page))
    return scores


def main():
    tests=read_json(READER/"tests"/"coverage_reference.json")
    rows={r["id"]:r for r in read_json(topics.ROOT/"media.json")}
    totals=Counter()
    for k,cases in tests.items():
        _,notes,paras=listen.source(rows[k])
        plan=read_json(topics.ROOT/k/"topics.json")
        topics.verify_text(plan,paras,notes)
        if plan["reading"]!=topics.reading_notes(plan,notes,paras):
            raise ValueError(k+" · ek notlar değişti")
        totals.update(match(plan,cases,paras))
    print(f'Seslendirilen paragraflar {totals["narrated"]}/{totals["total"]} · '
          f'Okuma notları dahil {totals["visible"]}/{totals["total"]}')
    print("Bu kontrol yalnızca seçili ifadelerin ve kaynak konumlarının eşleşmesini ölçer.")
    book.build(verify=True)
    record=read_json(book.MANIFEST)
    print(record["title"],len(record["chapters"]),"bölüm",record["duration"],"saniye")
    counts=Counter()
    for c in record["chapters"]:
        k=c["id"]
        p=read_json(topics.ROOT/k/"topics.json")
        _,notes,paras=listen.source(rows[k])
        a=p["audit"]
        topics.verify_text(p,paras,notes)
        counts.update(short=notes["words"],words=a["words"],source=a["sourceWords"],initial=a["uncovered"][0],
                      remaining=a["uncovered"][-1],goals=len(a["goals"]),sections=a["sections"],
                      sentences=len(list(listen.sentences(p))),warnings=topics.check_audio(p),
                      reading=len(p["reading"]),review=len(a["review"]),added=a["rescan"]["added"],
                      unresolved=len(a["rescan"]["unresolved"]),rescanned=a["rescan"]["checked"])
    print(dict(counts))


if __name__=="__main__":
    main()
