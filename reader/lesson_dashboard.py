"""Generate a phone-friendly review index from measured, published results only."""
from html import escape
from urllib.parse import urlencode
from common import read_json, PROJECT
from lesson import ROOT


def dashboard(totals,docs):
    def stamp(t):
        m,s=divmod(int(t),60)
        return f'{m}:{s:02}'
    cards=[]
    movies={}
    for d in sorted(docs,key=lambda d:-d['pending']):
        entry=read_json(ROOT/d['document']/'index.json')
        if entry.get('motion'):
            movies[d['document']]=entry['motion']['video']
        if entry['review']['sha256']!=d['sha256']:raise ValueError('Report changed')
        href='/reader/player/studio.html?'+urlencode(dict(id=d['document'],edition='topics',lesson=1))
        links=[]
        for item in d['flagged']:
            i=item['scene']-1
            cue=entry['review']['rows'][i]['after']['cue']+.01
            reasons=' · '.join(k.replace('_',' ') for k in item['flags'])
            links.append(f"""<a class="issue" href="{escape(href)}&amp;review=1&amp;t={cue:.3f}">
            <time>{stamp(cue)}</time><span><b>Scene {i+1} · {escape(reasons)}</b>
            {escape(entry['rows'][i]['text'])}</span><span aria-hidden="true">↗</span></a>""")
        count=d['pending']
        motion=''
        if entry.get('motion'):
            from lesson_motion_review import report_for
            review=report_for(entry)
            scenes=read_json(PROJECT/entry['motion']['plan'][1:])['scenes']
            flagged={r['scene'] for r in review['rows'] if r['verdict']!='consistent'} if review else set()
            jumps=[]
            for n,s in enumerate(scenes,1):
                graph=s.get('graph',{})
                if 'at' not in s and n not in flagged and graph.get('revision')!=7:
                    continue
                row=entry['rows'][n-1]
                start=row['start']
                term=s.get('term',s['nodes'][0]['label'])
                if graph.get('revision')==7:
                    term=' · '.join(part['label'] for part in graph['parts'])
                marker=' · Check motion' if n in flagged else ''
                jumps.append(f"""<a class="issue" href="{escape(href)}&amp;t={start:.3f}">
                <time>{stamp(start)}</time><span><b>{escape(term)}{marker}</b>
                {escape(row['text'])}</span><span aria-hidden="true">▶</span></a>""")
            if jumps:
                status=f"{len(flagged)} flagged in {len(review['rows'])} checks" if review else 'Review pending'
                motion=f"""<details><summary class="review"><span>Explore motion ▾</span>
                <span>{status}</span></summary>{''.join(jumps)}</details>"""
        cards.append(f"""<article><a class="paper" href="{escape(href)}">
          <img loading="lazy" src="{escape(entry.get('motion',entry)['poster'])}" alt="">
          <div><small>{stamp(d['seconds'])} · {d['scenes']} scenes · {d['changed']} redrawn</small>
          <h2>{escape(entry['title'])}</h2></div><span aria-hidden="true">▶</span></a>
          {motion}<a class="review" href="{escape(href)}&amp;review=1">
          <span>Still version</span>
          <span>{d['before']} → {d['firstEdit']} → {count} flags</span></a>
          {''.join(links)}</article>""")
    page="""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Lesson review · Strudy</title>
    <style>
    *{box-sizing:border-box}body{background:#10201d;color:#f7f2e8;font:16px/1.46 system-ui;margin:auto;max-width:780px;padding:24px 16px 60px}
    a{color:inherit;text-decoration:none}header,.paper,.issue,.review{display:flex;align-items:center;justify-content:space-between;gap:14px}
    header{border-bottom:1px solid #324942;padding-bottom:16px}header b{font: bold 24px Georgia}header a,small,.review{font-size:.83rem;color:#aad7c6}
    h1,h2{font:2.2rem/1.16 Georgia;margin:25px 0 12px}h2{font-size:1.22rem;margin:.28rem 0 0}
    article,details{background:#182e29;margin:16px 0;border:1px solid #304c43;border-radius:18px;overflow:hidden}
    .paper,.review,.issue,details{padding:16px}.paper div{flex:1}.review,.issue{border-top:1px solid #324942}.review{font-weight:650}
    .issue{font-size:.9rem;align-items:start}.issue b{display:block;margin-bottom:4px}time,.issue b{color:#f3cb8a}
    img{width:62px;aspect-ratio:2/3;border-radius:8px}summary{cursor:pointer}
    a:focus-visible{outline:3px solid #ffcf7d;outline-offset:-4px}a:hover{background:#20423a}
    p{color:#c8d9cf;font-size:.95rem}strong{color:#a5ebc7}time{font-variant-numeric:tabular-nums}
    @media(max-width:415px){h2{font-size:1.06rem}small,.review{font-size:.74rem}.paper,.review,.issue{padding:13px;gap:10px}img{width:48px}}
    </style><header><b>Strudy</b><a href="/reader/player/library.html">Library ↗</a></header>"""
    t=totals
    result=''
    if (ROOT/'motion-report.json').is_file():
        motion=read_json(ROOT/'motion-report.json')
        stats=motion['totals']['repair']
        if (movies and movies=={x['document']:x['video'] for x in motion['lessons']}
                and stats['replayed'] and stats.get('rechecked')==stats['replayed']):
            result=f"""<p><strong>{stats['confirmed']} / {stats['replayed']} repaired scenes passed replay</strong><br>
            The diagram must move, agree with the narration and match the correct transcript in both orders.
            <a href="motion-report.json">View motion checks ↗</a></p>"""
    page+=f"""<main><h1>Lesson review</h1>
    <p><a href="/reader/player/replay.html">Check every scene ↗</a></p>
    <p><strong>{t['videos']} English lessons · {t['scenes']} scenes</strong><br>
    {t['pending']} still scenes flagged for review · {t['audioFlags']} audio flags</p>
    {result}<p>Explore motion opens specific animations and possible mismatches. The local model samples three frames per check against the spoken words.</p>
    <details><summary>How to read the results</summary>
    <p>Counts show flagged scenes in the original, first edit and published cut. Select a timestamp to inspect the frame, or a title to play the lesson.</p>
    <p>With the running transcript hidden, CLIP matched {t['vsNext']} of {t['scenes']} diagrams more closely to the spoken sentence than to the next one. Diagram labels remain visible. This measures alignment, not comprehension.</p>
    <a href="review-report.json">Open the data ↗</a></details>{''.join(cards)}</main></html>"""
    file=ROOT/'review.html'
    tmp=file.with_suffix('.html.tmp')
    tmp.write_text(page,encoding='utf-8')
    tmp.replace(file)
