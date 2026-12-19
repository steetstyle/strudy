"""Create a local listening checklist with exact chunk times or matched legacy word times."""
from collections import Counter
from html import escape
import os

from common import read_json
from media import ROOT, REVISED
from textprep import make_chunks, align_tokens
from quality import review_flags


def old_spans(folder, requested):
    from build import flat_words
    words=flat_words(read_json(folder/"extract.json"))
    chunks=make_chunks(words,folder.name)
    book=read_json(folder/"book.json")
    positions={(page,word["x0"],word["y0"],word["t"]):word
               for page,pg in enumerate(book["pages"]) for word in pg["words"]}
    spans={}
    for i in requested:
        if i>=len(chunks) or chunks[i].text!=requested[i]["text"]:
            continue
        matches=[positions.get((w["page"],w["x0"],w["y0"],w["t"]))
                 for w in (words[j] for j in chunks[i].words)]
        matches=[w for w in matches if w]
        if matches:
            spans[i]=(min(w["s"] for w in matches),max(w["e"] for w in matches))
    return spans


def time_label(t):
    h,r=divmod(int(t),3600)
    return f"{h}:{r//60:02d}:{r%60:02d}" if h else f"{r//60}:{r%60:02d}"


LABELS={"units":"Birim", "numbers":"Sayı", "ending":"Cümle sonu", "repeat":"Tekrar",
        "check_language":"Dil", "unaligned":"Zaman eşleşmesi", "score":"Metin farkı"}


EDITIONS={"topics":"Kapsamlı özet","listen":"Akıcı dinleme","deep":"Derin dinleme"}


def entries(row,passages=False):
    fields=(("guide",EDITIONS[passages]),) if passages else (("summaryAudio","Özet"),("audio","Tam metin"))
    for field,label in fields:
        if not row.get(field):
            continue
        sound=ROOT/row[field]
        folder=sound.parent
        if field=="guide":
            guide=read_json(folder/(passages+".json"))
            qc=[dict(s["qc"],start=s["s"],end=s["e"],text=s["spoken"])
                for group in guide["groups"] for s in group["items"]]
        elif field=="summaryAudio":
            qc=read_json(sound.with_suffix(".json"))["qc"]
        elif (folder/"qc.json").exists():
            qc=read_json(folder/"qc.json")
        else:
            continue
        flagged={}
        for i,q in enumerate(qc):
            flags=review_flags(q.get("flags",[]), " ".join(align_tokens(q["text"])), q.get("heard",""))
            if q.get("sequence_error",q["cer"])>.12:
                flags.append("score")
            if flags:
                flagged[i]=dict(q,flags=flags)
        old={i:q for i,q in flagged.items() if "start" not in q}
        times=old_spans(folder,old) if old else {}
        for i,q in flagged.items():
            start,end=times.get(i,(q.get("start"),q.get("end")))
            severity=0 if {"score","repeat","ending","unaligned"}.intersection(q["flags"]) else 1
            tags=" · ".join(LABELS.get(f,f) for f in q["flags"])
            button=f"Parça {i+1}"
            if start is not None:
                src=escape("../"+row[field])
                button=(f'<button data-src="{src}" data-from="{start}" data-until="{end}">'
                        f'▶ {time_label(start)} – {time_label(end)}</button>')
            detail=(f'<article><div>{button} <b>{label}</b> · {escape(tags)}</div>'
                    f'<p lang="en">{escape(q["text"])}</p><details><summary>Ses tanımanın duyduğu</summary>'
                    f'<p lang="en">{escape(q.get("heard",""))}</p></details></article>')
            yield severity,detail


PAGE="""<!doctype html>
<html lang="tr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dinleme kontrolü · Strudy</title>
<style>
body{max-width:850px;margin:36px auto;padding:0 18px 130px;background:#fbfaf6;color:#192f2e;font:16px/1.5 Segoe UI,sans-serif}
h1{font:38px Georgia,serif;margin:26px 0 8px}a,summary{color:#176a57;cursor:pointer}
section{border-top:1px solid #d3dcd7;padding:12px 0}section>details>summary{font-weight:600}
article{border-left:3px solid #d3dcd7;padding:0 16px;margin:23px 0}
article.current{border-color:#d47c31}article p{margin:8px 0}article details{font-size:14px}
button{cursor:pointer;color:#fff;border-radius:6px;padding:9px 14px;background:#176a57;border:0;margin-right:10px}
footer{position:fixed;bottom:0;left:0;right:0;display:flex;justify-content:center;background:#f2f2f2}
audio{width:min(850px,100%)}small{color:#576965;font-size:14px}
</style>
<a href="../../reader/player/library.html">← Kütüphane</a>
<h1>Dinleme kontrolü</h1>
<p>Ses tanıma ile metin arasındaki farklar özel adlardan, kısaltmalardan veya telaffuzdan kaynaklanabilir.
Otomatik işaretler dinleyerek kontrol edilecek yerleri gösterir. Sayı ve birim taraması yalnızca yeni ses kayıtlarında bulunur.</p>
<small>Zaman düğmesi ilgili parçayı çalar. Eski kayıtlarda ilk ve son kelimenin eşleşen zamanı kullanılır.
Metin farkı, kayıtlı karakter dizisi karşılaştırmasında %12 eşiğinin aşıldığı parçaları gösterir.
“Percent” ve “per cent” gibi belirli yazım farkları sayı ve birim denetiminde eşdeğer kabul edilir.
Ham ses tanıma metni korunur. Ortak cümlelerin uyarıları iki dinleme sürümünde de görünebilir.</small>
"""
END="""<footer><audio controls></audio></footer>
<script>
const player=document.querySelector('audio');
if(location.hash==='#yeniden-dinle'){
 const details=document.getElementById('yeniden-dinle');
 if(details)details.open=true;
}
let end=null;
document.addEventListener('click',e=>{
 const b=e.target.closest('button[data-src]');if(!b)return;
 document.querySelector('article.current')?.classList.remove('current');
 b.closest('article').classList.add('current');
 const url=new URL(b.dataset.src,location.href).href;
 if(player.src!==url)player.src=url;
 end=Number(b.dataset.until);
 player.currentTime=Number(b.dataset.from);
 player.play();
});
player.ontimeupdate=()=>{if(end!==null&&player.currentTime>=end){player.pause();end=null}};
</script></html>"""


def final_review(rows):
    """Reports reference the delivered book file, including offsets introduced by chapter titles."""
    alerts=[]
    repairs=[]
    total=0
    for row in rows:
        folder=REVISED/row["id"]
        path=folder/"audio-review.json"
        if not path.is_file() or not (folder/"topics.json").is_file():
            continue
        report=read_json(path)
        plan=read_json(folder/"topics.json")
        if report["fingerprint"]!=plan["fingerprint"]:
            continue
        total+=report["counts"]["clips"]
        sound=(REVISED if report["offset"] else folder)/report["audio"]
        src=escape("../"+sound.relative_to(ROOT).as_posix())
        sentences=[s for g in plan["groups"] for s in g["items"]]
        for q in report.get("checked",[]):
            if q["flags"] or q["sequence_error"]>.12:
                continue
            start,end=q["s"]+report["offset"],q["e"]+report["offset"]
            s=sentences[q["index"]]
            repairs.append(f'<article><button data-src="{src}" data-from="{start}" data-until="{end}">'
                           f'▶ {time_label(start)} – {time_label(end)}</button> <b>{escape(row["title"])}</b>'
                           f'<p lang="en">{escape(s["spoken"])}</p><details><summary>Kaynak ve tanıma sonucu</summary>'
                           f'<p>Özgün alıntı</p><p lang="en">{escape(s["text"])}</p>'
                           f'<p>Son kayıttan tanınan</p><p lang="en">{escape(q["heard"])}</p></details></article>')
        for q in report["alerts"]:
            start,end=q["s"]+report["offset"],q["e"]+report["offset"]
            tags=" · ".join(LABELS.get(f,f) for f in q["flags"] or ["score"])
            alerts.append(f'<article><button data-src="{src}" data-from="{start}" data-until="{end}">'
                          f'▶ {time_label(start)} – {time_label(end)}</button> <b>{escape(row["title"])}</b> · {escape(tags)}'
                          f'<p lang="en">{escape(q["expected"])}</p><details><summary>Ses tanımanın duyduğu</summary>'
                          f'<p lang="en">{escape(q["heard"])}</p></details></article>')
    if not total:
        return ""
    fixed=(f'<details id="yeniden-dinle"><summary>Yeniden seslendirilen ve denetimi geçen {len(repairs)} parça</summary>'
           '<p>Okunuşu dinlemek için süreye tıkla. Sayı ve birimlerin açılımını özgün alıntıyla karşılaştırabilirsin.</p>'
           +"".join(repairs)+"</details>") if repairs else ""
    return (f'<section id="son-kayit"><details><summary>Son ses dosyaları · {total} parçada {len(alerts)} uyarı</summary>'
            '<p>Kitapta birleştirilmiş kaydı, makalelerde ve eklerde ilgili ses dosyasını dinleyebilirsin. '
            'Ses tanıma benzer söylenen sözcükleri karıştırabilir.</p>'+"".join(alerts)+"</details>"+fixed+"</section>")


def publish(rows):
    sections=[]
    listening={key:[] for key in EDITIONS}
    counts=Counter()
    for row in rows:
        folder=REVISED/row["id"]
        for edition,items in listening.items():
            path=folder/(edition+".json")
            if not path.is_file():
                continue
            track=read_json(path)
            sound=(folder/track["audio"]).relative_to(ROOT).as_posix()
            for _,item in entries(dict(row,guide=sound),passages=edition):
                items.append("<strong>"+escape(row["title"])+"</strong>"+item)
        checks=sorted(entries(row),key=lambda item:item[0])
        if not checks:
            continue
        counts.update(i for i,_ in checks)
        title=escape(row["title"])
        sections.append(f'<section><details><summary>{title} · {len(checks)} parça</summary>'+
                        "".join(body for _,body in checks)+"</details></section>")
    path=REVISED/"quality.html"
    tmp=path.with_suffix(f".{os.getpid()}.tmp")
    stats=(f"<p><b>{counts[0]} parçada</b> metin, tekrar veya zaman eşleşmesi uyarısı var. "
           f"Diğer {counts[1]} parçada sayı, birim veya dil işareti bulunuyor.</p>")
    guide_section="".join(f"<section><details><summary>{label} · {len(listening[key])} parça</summary>"
                   +"".join(listening[key])+"</details></section>"
                   for key,label in EDITIONS.items() if listening[key])
    tmp.write_text(PAGE+final_review(rows)+guide_section+"<h2>Tam metin ve kısa özet</h2>"+stats+"".join(sections)+END,encoding="utf-8")
    tmp.replace(path)
    print(f"Kontrol listesi · {counts[0]} öncelikli, {counts[1]} diğer parça · "
          +" · ".join(f"{label} {len(listening[key])}" for key,label in EDITIONS.items()))


if __name__=="__main__":
    publish(read_json(REVISED/"media.json"))
