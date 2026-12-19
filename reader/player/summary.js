// Summary mode ("Özet"): plays output/<id>/summary.m4a, written by reader/summarize.py. The current
// summary sentence is shown in a panel with its words highlighted as they are spoken, and the page
// shows where that sentence comes from: the source paragraphs are tinted. From any sentence the
// listener can jump into the full text at that place ("Metinde dinle").
//
// summary.json: { audio, duration, intro_words: [{t,s,e}],
//                 sections: [{ title, s, sentences: [{ text, s, e, src: [para], words: [{t,s,e}] }] }],
//                 paras: [[{ page, boxes: [[x0,y0,x1,y1]] }]], para_t0: [seconds in the text audio] }
//
// Loaded after the main player script; it relies on its globals (audio, book, chapterId, chapters,
// loadChapter, showPage, buildToc, savePos, store, fmt, rate, $, BASE, overlay, wordEls, pageIdx).
"use strict";
const Summary = (() => {
  const S = { active: false, data: null, id: null, words: [], sent: [], cur: -1, tinted: null, textPos: null };

  // ------------------------------------------------------------ UI
  const css = document.createElement("style");
  css.textContent = `
    #sumBtn.on { background: var(--accent); color: #fff; border-color: var(--accent); }
    #sumPanel { position: fixed; left: 50%; bottom: 52px; transform: translateX(-50%); z-index: 9;
      width: min(860px, calc(100% - 24px)); background: var(--panel); border: 1px solid var(--border);
      border-radius: 12px; box-shadow: 0 4px 24px rgba(0,0,0,.25); padding: 12px 16px 10px;
      font-size: 17px; line-height: 1.55; }
    #sumHead { display: flex; align-items: center; gap: 10px; font-size: 12px; color: var(--muted);
      margin-bottom: 6px; }
    #sumHead b { color: var(--accent); font-weight: 600; letter-spacing: .02em; }
    #sumHead .sp { flex: 1; }
    #sumHead button { font: inherit; font-size: 12px; color: var(--ink); background: var(--bg);
      border: 1px solid var(--border); border-radius: 6px; padding: 3px 8px; cursor: pointer; }
    #sumHead button:hover { border-color: var(--accent); }
    #sumText .sw { border-radius: 3px; }
    #sumText .sw.cur { background: var(--word); }
    #sumText .next { color: var(--muted); }
    .srcHL { position: absolute; background: rgba(56, 132, 255, .13); box-shadow: inset 3px 0 0 rgba(56,132,255,.55);
      pointer-events: none; border-radius: 2px; }
    @media (prefers-color-scheme: dark) { .srcHL { background: rgba(96, 165, 250, .16); } }
    body.summary main { padding-bottom: var(--sumPad, 240px); }
    body.summary #help { display: none; }
  `;
  document.head.appendChild(css);
  const btn = $("sumBtn");
  const panel = node("div","");
  panel.id = "sumPanel"; panel.hidden = true;
  panel.innerHTML = `<div id="sumHead"><b>ÖZET</b><span id="sumSec"></span><span class="sp"></span>
      <button id="sumToText" title="Tam metinden dinle (Enter)">Metinde dinle ↗</button>
      <button id="sumExit" title="Tam metne dön (O)">Metne dön</button></div>
    <div id="sumText"></div>
    <div class="group" id="sumEvidence"><select id="refSelect" aria-label="Kaynak seç"></select>
      <small id="refStatus"></small></div>`;
  document.body.appendChild(panel);
  const baseOf = id => editions[id]?.summary ? REVISED : ROOT;
  const localVariant = id => editions[id]?.localSummary && params.get("local")==="1";
  S.fetch = id => getData(id+(localVariant(id)?"/summary.local.json":"/summary.json"),baseOf(id));
  const positionKey = () => (localVariant(chapterId)?"sumpos-local:":"sumpos:")+chapterId;
  S.reset = function(id,d) {
    const keep = S.active || (S.id === null && store.get("summaryMode", false));
    S.active = false;
    document.body.classList.remove("summary");
    btn.classList.remove("on");
    btn.textContent = "Kısa özeti dinle";
    panel.hidden = true;
    clearTint();
    S.data=d;
    S.id=id;
    $("notes").hidden=!d;
    $("study").hidden=!(d?.questions?.length || d?.coverage?.blocks.some(b=>b.points?.some(p=>p.question)));
    btn.hidden=!d?.audio;
    if(d) index(d);
    return keep;
  };


  function index(d) {
    S.words = []; S.sent = [];
    (d.intro_words || []).forEach(w => S.words.push({ w, si: -1 }));
    d.sections.forEach((sec, k) => sec.sentences.forEach((x, j) => {
      const si = S.sent.length;
      // A section's first sentence starts where the section's name is read, so the panel already
      // shows the new section while its name is spoken.
      S.sent.push({ ...x, sec: k, start: j === 0 && sec.s != null ? Math.min(sec.s, x.s) : x.s });
      (x.words || []).forEach((w, n) => S.words.push({ w, si, n }));
    }));
    S.words.sort((a, b) => a.w.s - b.w.s);
  }
  function wordIdx(t) {
    let lo = 0, hi = S.words.length - 1, ans = -1;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (S.words[m].w.s <= t) { ans = m; lo = m + 1; } else hi = m - 1; }
    return ans;
  }
  function sentAt(t) {
    let i = -1;
    for (let k = 0; k < S.sent.length && S.sent[k].start <= t + 0.05; k++) i = k;
    return i;
  }

  // ------------------------------------------------------------ mode switching
  function enter(time = null, autoplay = null, textTime = audio.currentTime) {
    if (!S.data?.audio || S.active) return;
    const wasPlaying = autoplay ?? !audio.paused;
    S.textPos = { chapter: chapterId, time: textTime || 0 };
    S.active = true;
    document.body.classList.add("summary");
    btn.classList.add("on"); panel.hidden = false;
    btn.textContent = "Metne dön";
    $("asideNow").hidden = true;
    const t = time ?? store.get(positionKey(), 0);
    S.cur = -2; S.tinted = null;
    $("transport").hidden=false;
    $("silent").hidden=true;
    updateView();
    setTrack(S.data,baseOf(chapterId),t,wasPlaying);
    tocShown = -1;
    buildSumToc();
    store.set("summaryMode", true);
  }
  function exit(textTime = null, autoplay = null) {
    if (!S.active) return;
    const wasPlaying = autoplay ?? !audio.paused;
    store.set(positionKey(), audio.currentTime || 0);
    S.active = false;
    document.body.classList.remove("summary");
    btn.classList.remove("on"); panel.hidden = true;
    btn.textContent="Kısa özeti dinle";
    clearTint();
    const t = textTime ?? S.textPos?.time ?? 0;
    if(book.audio) setTrack(book,BASE,t,wasPlaying);
    else {
      audio.pause();
      audio.removeAttribute("src");
      audio.load();
      $("transport").hidden=true;
      $("silent").hidden=false;
    }
    prevT = t; deferred = null; allowed = null;
    if (book.audio && $("followToggle").checked) showPage(pageOfTime(t));
    updateView();
    buildToc();
    tocSec = -2;
    store.set("summaryMode", false);
  }
  S.enter=enter; S.exit=exit;
  btn.onclick = () => { S.active ? exit() : enter(null,true); btn.blur(); };
  $("sumExit").onclick = () => exit();
  $("sumToText").onclick = toText;
  function toText() {
    const t = S.selected && paraStart(S.selected.id,S.selected.page);
    if (t != null && !$("sumToText").disabled) {
      $("followToggle").checked = true;
      exit(t, true);
    }
  }


  // When a source paragraph starts in the text's audio: the first timed word of the loaded text
  // inside the paragraph's line boxes. Worked out here rather than stored, so it stays right when
  // the text is narrated again; summary.json's para_t0 is the fallback.
  S.start=paraStart;
  function paraStart(p,page) {
    if (!book?.audio) return null;
    for (const part of S.data.paras?.[p] || []) {
      if (page != null && page !== part.page) continue;
      const pg = book && book.pages[part.page];
      if (!pg) continue;
      for (const [x0, y0, x1, y1] of part.boxes) {
        let t = Infinity;
        for (const w of pg.words)
          if (x0 - 0.002 <= w.x0 && w.x1 <= x1 + 0.002 && y0 - 0.003 <= w.y0 && w.y1 <= y1 + 0.003 && w.s < t) t = w.s;
        if (t < Infinity) return t;
      }
    }
    if (page != null && page !== S.data.paras?.[p]?.[0]?.page) return null;
    return book.fp && S.data.book_fp === book.fp ? S.data.para_t0?.[p] ?? null : null;
  }

  // ------------------------------------------------------------ every frame
  function tick() {
    if (S.active && S.data) {
      const t = audio.currentTime;
      const wi = wordIdx(t);
      const si = sentAt(t);
      if (si !== S.cur) { S.cur = si; renderSentence(si); }
      const spans = $("sumText").querySelectorAll(".sw.now");
      spans.forEach(el => el.classList.remove("cur"));
      if (wi >= 0 && S.words[wi].si === si && S.words[wi].w.e + 0.25 >= t) {
        const el = $("sumText").querySelector(`.sw.now[data-n="${S.words[wi].n}"]`);
        if (el) el.classList.add("cur");
      }
      const d = audio.duration || S.data.duration;
      $("tCur").textContent = fmt(t / rate);
      $("tDur").textContent = fmt(d / rate);
      if (!seeking) $("seek").value = d ? (t / d) * 1000 : 0;
      syncSumToc(si);
    }
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  function renderSentence(si) {
    const box = $("sumText");
    box.textContent = "";
    const s = S.sent[si];
    $("sumSec").textContent = s ? (S.data.sections[s.sec].title || "") : (S.data.title || "");
    if (!s) {
      $("sumEvidence").hidden=true;
      $("sumToText").disabled=true;
      box.textContent = (S.data.intro_words || []).map(w => w.t).join(" ");
      clearTint(); return;
    }
    (s.words || s.text.split(" ").map(t => ({ t }))).forEach((w, n) => {
      const sp = document.createElement("span");
      sp.className = "sw now"; sp.dataset.n = n; sp.textContent = w.t;
      box.append(sp, " ");
    });
    const nx = S.sent[si + 1];
    if (nx && nx.sec === s.sec) box.append(Object.assign(document.createElement("span"), { className: "next", textContent: nx.text }));
    document.body.style.setProperty("--sumPad", panel.offsetHeight + 60 + "px");   // room to scroll the page's foot above the panel
    tint(s);
  }

  function clearTint() {
    overlay.querySelectorAll(".srcHL").forEach(el => el.remove());
    S.selected = null;
  }
  function selectPart(manual) {
    S.selected = S.parts[+$("refSelect").value];
    const s = S.sent[S.cur];
    $("sumToText").disabled = !S.selected || s?.status === "review" ||
      paraStart(S.selected.id,S.selected.page) == null;
    if (S.selected && (manual || $("followToggle").checked)) {
      if (manual && $("view").value!=="pdf") {
        $("view").value="pdf";
        updateView();
      }
      if ($("view").value!=="audio") showEvidence(S.selected);
    }
  }
  $("refSelect").onchange = () => selectPart(true);
  S.refresh = () => { if (S.active && S.selected) selectPart(false); };
  function tint(s) {
    clearTint();
    S.parts=partsOf(s);
    $("sumEvidence").hidden = !S.parts.length;
    $("refSelect").replaceChildren(...S.parts.map((part,i)=>new Option(
      "Kaynak "+(i+1)+"/"+S.parts.length+" · s. "+(part.page+1),i)));
    $("refStatus").textContent=statusLine(s);
    $("refStatus").className=["conflict","review"].includes(s.status)?"warning":"muted";
    selectPart(false);
  }


  // ------------------------------------------------------------ contents: the summary's sections
  function buildSumToc() {
    const sel = $("toc"); sel.textContent = "";
    S.data.sections.forEach((sec, k) => {
      const label = sec.title || `Kısım ${k + 1}: ${sec.sentences[0].text.split(" ").slice(0, 6).join(" ")}…`;
      sel.appendChild(Object.assign(document.createElement("option"), { value: "m:" + k, textContent: label }));
    });
  }
  let tocShown = -1;
  function syncSumToc(si) {
    const s = S.sent[si];
    const k = s ? s.sec : 0;
    if (k !== tocShown && document.activeElement !== $("toc")) { tocShown = k; $("toc").value = "m:" + k; }
  }
  $("toc").addEventListener("change", (e) => {
    if (!S.active || !e.target.value.startsWith("m:")) return;
    e.stopImmediatePropagation();
    const sec = S.data.sections[+e.target.value.slice(2)];
    if (sec) audio.currentTime = (sec.s ?? sec.sentences[0].s) + 0.001;
    e.target.blur();
  }, true);

  // ------------------------------------------------------------ sentence keys and buttons
  function jump(dir) {
    const t = audio.currentTime, si = sentAt(t);
    let k = si + dir;
    if (dir < 0 && si >= 0 && t - S.sent[si].start > 1.0) k = si;
    k = Math.max(0, Math.min(S.sent.length - 1, k));
    if (S.sent[k]) audio.currentTime = S.sent[k].start + 0.001;
  }
  for (const [id, dir] of [["prevSent", -1], ["nextSent", 1]]) {
    $(id).addEventListener("click", (e) => { if (S.active) { e.stopImmediatePropagation(); jump(dir); } }, true);
  }
  document.addEventListener("keydown", (e) => {
    if (sheet.open || e.target.matches("select,input,button")) return;
    if ((e.key === "o" || e.key === "O") && S.data?.audio) { e.preventDefault(); e.stopImmediatePropagation(); S.active ? exit() : enter(null,true); return; }
    if (!S.active) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault(); e.stopImmediatePropagation(); jump(e.key === "ArrowLeft" ? -1 : 1);
    } else if (e.key === "Enter") { e.preventDefault(); e.stopImmediatePropagation(); toText(); }
    else if (e.key === "PageDown" || e.key === "PageUp" || e.key === "s" || e.key === "S") e.stopImmediatePropagation();
  }, true);
  // A click on a word of the page: leave the summary and read the text from there.
  overlay.addEventListener("click", (e) => {
    if (!S.active) return;
    if (!book.audio) return;
    const k = wordEls.indexOf(e.target);
    if (k < 0) return;
    e.stopImmediatePropagation();
    exit(book.pages[pageIdx].words[k].s + 0.001, true);
  }, true);

  // ------------------------------------------------------------ hooks into the main player
  // While the summary plays, the text's own highlighting, asides, contents and page buttons rest.
  const idle = (f, alt) => function (...a) { return S.active ? (alt ? alt(...a) : undefined) : f(...a); };
  highlight = idle(highlight);
  scheduleAsides = idle(scheduleAsides);
  showAside = idle(showAside);
  syncToc = idle(syncToc);
  gotoPage = idle(gotoPage, (p) => { if (book && p >= 0 && p < book.pages.length) showPage(p); });
  // Positions: the summary keeps its own place per chapter.
  const _savePos = savePos;
  savePos = function () {
    if (S.active) { if (chapterId && audio.readyState) store.set(positionKey(), audio.currentTime || 0); return; }
    _savePos();
  };
  audio.addEventListener("ended", async (e) => {
    if (!S.active) return;
    e.stopImmediatePropagation();
    store.set(positionKey(), 0);
    if (practiceAtEnd()) return;
    const ci = chapters.findIndex(c => c.id === chapterId), token=generation;
    const nxt = chapters[ci + 1];
    if (ci >= 0 && nxt && !nxt.textOnly && (nxt.group || "") === (chapters[ci].group || "")
        && (await S.fetch(nxt.id))?.audio && token===generation && S.active) loadChapter(nxt.id, 0, true);
  }, true);


  return S;
})();
