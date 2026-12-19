"use strict";
const node = (tag, text, cls="") => Object.assign(document.createElement(tag), {textContent:text, className:cls});
function action(label, fn, cls="") {
  const b = node("button",label,cls);
  b.onclick = fn;
  return b;
}

function setTrack(track, base, time, autoplay) {
  Practice.install(track);
  audio.onloadedmetadata = () => {
    audio.onloadedmetadata = null;
    audio.currentTime = Math.max(0,Math.min(time || 0, audio.duration - 0.1));
    audio.playbackRate = rate;
    savePos();
    if (autoplay) play();
  };
  const url = new URL(chapterId + "/" + track.audio, base);
  const fp = track.audio_fp || track.fp;
  if (fp) url.searchParams.set("v",fp);
  audio.src = url;
  setLevel();
}

function setLevel() {
  const track = Summary.active ? Summary.data : book;
  if (!track?.audio) return;
  const prior = editions[chapterId]?.[Summary.active ? "originalSummary" : "original"];
  const fp = track.audio_fp || track.fp || [track.engine,track.voice,track.duration];
  const stats = track.loudness || (JSON.stringify(prior?.fp) === JSON.stringify(fp) && prior);
  // Only attenuate. Never clip or amplify an old master to reach the common listening level.
  audio.volume = $("level").checked && Number.isFinite(stats?.LUFS) ? Math.min(1,10**((-24-stats.LUFS)/20)) : 1;
}

let textWords = [];
function readFrom(w) {
  if (!book.audio || !Number.isFinite(w.s)) return;
  if (Summary.active) return Summary.exit(w.s+0.001, true);
  audio.currentTime = w.s+0.001;
  play();
}
function renderText(pg,source) {
  textWords = [];
  const host = $("textView");
  host.replaceChildren();
  let para, last;
  const key = w => [w.x0,w.y0,w.x1,w.y1].join(",");
  const timed = new Map(pg.words.map((w,i) => [key(w),i]));
  for (const w of source.words) {
    const index = timed.get(key(w));
    const stamp = book.audio && pg.words[index];
    if (!stamp && w.speak===false && !w.table_id && !w.remark && !w.ref && !w.tab) continue;
    const newLine = last && w.line !== last.line;
    if (!last || w.table_id !== last.table_id || (w.table_id && newLine) || (w.para != null ? w.para !== last.para :
      newLine && (w.y0 < last.y0 || w.y0-last.y0 > (last.y1-last.y0)*2.1))) {
      para = node("p","",w.table_id?"tableRow":"");
      host.append(para);
    }
    const el = node("span",w.before_remark ?? w.t);
    if (stamp) {
      el.onclick = () => { if (getSelection().isCollapsed) readFrom(stamp); };
      el.className="timed";
      textWords[index]=el;
    }
    if (newLine && /[a-z]-$/i.test(last.t) && /^[a-z]/.test(w.t) && para.lastChild) {
      para.lastChild.textContent = last.t.slice(0,-1);
    } else if (para.lastChild) para.append(" ");
    para.append(el);
    last = w;
  }
  if (!textWords.length) host.append(node("p","Bu sayfada okunabilir metin yok. PDF görünümünü açabilirsin."));
}

function updateView() {
  const view = $("view").value;
  $("pageWrap").hidden = view !== "pdf";
  $("textView").hidden = view !== "text";
  $("listen").hidden = view !== "audio";
  $("followToggle").parentElement.hidden = !book.audio || view === "audio";
  $("returnTo").hidden = !book.audio || view === "audio" || $("followToggle").checked;
  $("listen").replaceChildren(node("small", Summary.active ? "SESLİ ÖZET" : "YALNIZ SES"),node("h1",book.title));
  if (cur >= 0) {
    wordEls[all[cur].k]?.classList.remove("cur");
    $("textView").querySelector(".cur")?.classList.remove("cur");
    const l = lineEls[all[cur].k]; if (l) l.hidden = true;
    cur = -1;
  }
  if (Summary.active) Summary.refresh();
}
function returnToAudio() {
  $("followToggle").checked = true;
  if (!Summary.active) overlay.querySelectorAll(".srcHL").forEach(el=>el.remove());
  updateView();
  if (!Summary.active) {
    showPage(pageOfTime(audio.currentTime));
    highlight(wordAt(audio.currentTime));
  }
}
$("followToggle").onchange = () => $("followToggle").checked ? returnToAudio() : updateView();
$("returnTo").onclick = returnToAudio;
$("view").onchange = () => { store.set("view",$("view").value); updateView(); };
const panelToggle=$("showTools");
function expandTools(open){
  panelToggle.setAttribute("aria-expanded",String(open));
  $("readerTools").classList.toggle("expanded",open);
  if(!open){
    $("prefs").hidden=true;
    $("options").setAttribute("aria-expanded","false");
  }
}
panelToggle.onclick=()=>expandTools(panelToggle.getAttribute("aria-expanded")!=="true");
document.addEventListener("keydown",event=>{
  if(event.key==="Escape"&&!sheet.open&&panelToggle.getAttribute("aria-expanded")==="true"){
    expandTools(false);
    panelToggle.focus();
  }
});
$("options").onclick = () => {
  $("prefs").hidden = !$("prefs").hidden;
  $("options").setAttribute("aria-expanded",String(!$("prefs").hidden));
};
for (const id of ["level","autoStudy","lineToggle"]) {
  $(id).checked = store.get(id,$(id).checked);
  $(id).addEventListener("change",() => { store.set(id,$(id).checked); if (id === "level") setLevel(); });
}
$("size").value = store.get("size",21);
$("size").oninput = () => {
  document.documentElement.style.setProperty("--size",$("size").value+"px");
  store.set("size",+$("size").value);
};
$("size").oninput();

function statusLine(s) {
  if (s.status === "conflict")
    return "Kaynakta farklı değerler var · " + s.conflicts.map(c => Object.keys(c.values).join(" / ")).join(" · ");
  if (s.missing_numbers?.length) return "Kaynakta bulunamayan sayı · " + s.missing_numbers.join(", ");
  if (s.status === "review") return "Bağlantı belirsiz · Kontrol et";
  return s.status === "excerpt" ? "Doğrudan alıntı" : "Kaynak eşleşmesi";
}
function partsOf(s) {
  return [...(s?.parts || []).map(part=>({...part,id:-1})),
    ...(s?.src || []).flatMap(id => (Summary.data.paras?.[id] || []).map(part => ({...part,id})))];
}
function showEvidence(part, scroll=true) {
  showPage(part.page);
  overlay.querySelectorAll(".srcHL").forEach(el => el.remove());
  for (const [x0,y0,x1,y1] of part.boxes) {
    const d = node("div","","srcHL");
    place(d,x0-.006,y0-.002,x1+.006,y1+.002);
    overlay.append(d);
  }
  const focus = () => {
    const el = overlay.querySelector(".srcHL");
    if (el && scroll && pageIdx === part.page && !$("pageWrap").hidden)
      window.scrollBy(0,el.getBoundingClientRect().top - document.querySelector("header").offsetHeight - 24);
  };
  if (img.complete) requestAnimationFrame(focus);
  else img.addEventListener("load",focus,{once:true});
}
function inspectPart(part) {
  $("sheet").close();
  if (Summary.active) Summary.exit(null,false);
  $("view").value = "pdf";
  $("followToggle").checked = false;
  updateView();
  showEvidence(part);
  if (!part.boxes.length) window.scrollTo(0,0);
}
function sourceButtons(s, host) {
  const parts = partsOf(s);
  const seen = new Set();
  parts.forEach((part, i) => {
    if (!seen.has(part.id)) {
        const quote = part.id===s.extract && s.revision ? s.revision.quote : s.evidence?.find(e => e.src === part.id)?.quote;
      if (quote && quote !== s.text) host.append(node("blockquote",quote));
      seen.add(part.id);
    }
    const row = node("div","","group refs");
    row.append(action("Kaynak "+(i+1)+"/"+parts.length+" · s. "+(part.page+1),()=>inspectPart(part)));
    const time = part.id<0 ? null : Summary.start(part.id,part.page);
    if (time != null && s.status !== "review") row.append(action("Metinde dinle",()=>{
      $("sheet").close();
      $("followToggle").checked = true;
      if (Summary.active) Summary.exit(time,true);
      else { updateView(); audio.currentTime=time; play(); }
    }));
    host.append(row);
  });
}

const sheet = $("sheet"), body = $("sheetBody");
$("closeSheet").onclick = () => sheet.close();
function openSheet(title) {
  expandTools(false);
  audio.pause();
  $("sheetTitle").textContent = title;
  body.replaceChildren();
  if (!sheet.open) sheet.showModal();
  sheet.scrollTop=0;
}

let notesKey, notesY=0, notesMode="short";
function noteCard(s, extra=false) {
  const card=node("div","","note");
  if(s.status==="comparison")card.append(node("strong","Kaynakta farklı sonuçlar var.","warning"));
  if(s.status==="brief")card.append(node("small","Yerel modelin açıklaması","questionCue"));
  if(s.status==="restored")card.append(node("small","PDF metninde düzeltilen sözcük","questionCue"));
  const alert=["review","conflict"].includes(s.status);
  const links=node("details","");
  const shown=extra && !alert && s.brief ? s.brief : s.text;
  if(s.contextOnly)card.append(node("div","Denklemin açıklaması · Formül için kaynak sayfasını aç.","questionCue"));
  if(!s.contextOnly && /(?:[√∑]|\b(?:similar to|compared (?:to|with)|from|as in)\s*\.$|\bfrom with\b)/i.test(shown)){
    card.append(node("div","Formül veya atıf eksik görünebilir. Kaynak sayfasından kontrol et.","warning"));
  }
  if (s.question) card.append(node("div",s.question,"questionCue"));
  if (extra && s.supplement && !alert)
    card.append(node("small",({condition:"Ek koşul veya karşılaştırma",measurement:"Ek ölçüm",example:"Örneğin bağlamı"})[s.reason] || "Kaynakta bulunan ek bilgi","questionCue"));
  if (alert) card.append(node("strong",statusLine(s),"warning"));
  if (extra && s.around?.before) card.append(node("p",s.around.before,"surround"));
  card.append(node("p",shown));
  const after=s.around?.after && !(shown===s.brief && s.revision?.quote.endsWith(s.around.after));
  if (extra && after) card.append(node("p",s.around.after,"surround"));
  if (extra && (s.around?.before || after)) card.append(node("small","Sol çizgili bölüm aynı paragraftan alınmıştır.","quoteHint"));
  const label=alert?"Kaynakları incele":s.revision?"Açıklama · Kaynakla karşılaştır":shown!==s.text?"Yerel model · Alıntıyla karşılaştır":statusLine(s);
  links.append(node("summary",label+" · "+partsOf(s).length+" bağlantı",alert?"warning":""));
  // Build evidence lazily, especially on long papers with many source pages.
  links.ontoggle=()=>{
    if (!links.open || links.childElementCount>1) return;
    if (s.parts && s.brief) links.append(node("blockquote",s.text));
    sourceButtons({...s,text:shown},links);
  };
  card.append(links);
  if (Summary.data.audio && Number.isFinite(s.s)) card.append(action("Buradan dinle",()=>{
    sheet.close();
    if (Summary.active) {audio.currentTime=s.s;play();}
    else Summary.enter(s.s,true);
  },"link"));
  return card;
}

function jumpToNote(id) {
  const target=$(id);
  if (target) target.scrollIntoView({block:"start"});
}
function pageRange(b) {
  const first=b.pages[0]+1, last=b.pages[b.pages.length-1]+1;
  return "s. "+first+(first===last?"":"–"+last);
}
function browseBlock(b) {
  inspectPart({page:b.pages[0],boxes:[]});
  window.scrollTo(0,0);
}
function detailView(report,rows) {
  const used=new Set();
  let inAppendix=false;
  for (const [i,b] of report.blocks.entries()) {
    if (!inAppendix && b.kind==="appendix") {
      inAppendix=true;
      body.append(node("h2","Ekler"));
    }
    const h=node("h3",b.title,"sectionAnchor");
    h.id="block-"+i;
    h.append(action(pageRange(b),()=>browseBlock(b),"link"));
    body.append(h);
    const cards=[];
    for (const j of b.short) {
      if (used.has(j)) continue;
      used.add(j);
      const p=b.points?.find(p=>p.match==="exact" && p.sentence===j);
      cards.push({...rows[j],question:p?.question,brief:p?.brief,around:p?.around,offset:p?.offset,revision:p?.revision});
    }
    const additions=(b.points||[]).filter(p=>p.match!=="exact");
    cards.push(...additions);
    const pos=p=>p.extract??p.src?.[0]??Infinity;
    cards.sort((a,b)=>pos(a)-pos(b) || (a.offset??0)-(b.offset??0));
    for (const p of cards) body.append(noteCard(p,true));
    if (!cards.length) {
      if (b.short.length) body.append(node("p","Bu parçanın bağlantısı önceki başlıkta yer alıyor.","muted"));
      else body.append(action("Bu bölüm PDF üzerinden incelenmeli",()=>browseBlock(b),"warning"));
    }
  }
  const other=rows.filter((s,i)=>!used.has(i));
  if (other.length) {
    body.append(node("h3","Diğer özet cümleleri"));
    for (const s of other) body.append(noteCard(s));
  }
}

function coverageView(report) {
  const matches=report.matches;
  body.append(node("p","Her satır PDF’te bir başlık veya uzun bir bölümün parçası. Bir kaynağa en az bir bağlantı olması o bölümdeki her iddianın aktarıldığı anlamına gelmez.","muted"));
  const stats=node("div","","coverageStats");
  for (const [name,stat] of [["Ana metin",report.stats.body],["Ekler",report.stats.appendix]]) {
    if (!stat.total) continue;
    const box=node("div","");
    box.append(node("strong",name), node("div","Kısa özet · "+stat.short+"/"+stat.total),
      node("div","Geniş özet · "+stat.expanded+"/"+stat.total));
    stats.append(box);
  }
  body.append(stats);
    const review=report.refinement;
    if (review?.checked) {
      body.append(node("p","Yerel modeller geniş özeti kaynakla yeniden karşılaştırdı. "+
        review.checked+" aday içinden ilk taramada "+review.before+", son taramada "+review.remaining+
        " aday için yeterli eşleşme bulunamadı. "+review.added+" alıntı eklendi, "+review.clarified+" ifade açıklığa kavuşturuldu."+
        (review.restored?" "+review.restored+" kısaltmada bağlam kaybolduğu için özgün cümle gösteriliyor.":"")));
      if (review.pending.length) {
        const rest=node("details","");
        rest.append(node("summary","Gözden geçirilecek kaynak cümleleri · "+review.pending.length));
        for(const entry of review.pending){
          rest.append(node("h3",report.blocks[entry.block].title),
            noteCard({text:entry.quote,src:[entry.src],status:"excerpt"}));
        }
        body.append(rest);
      }
    }
  const total=(matches.exact||0)+(matches.related||0)+(matches.missing||0);
    body.append(node("p","Geniş özetteki "+total+" maddeden "+(matches.exact||0)+" tanesi kısa özette aynen geçiyor. "+
    (matches.related||0)+" cümle için benzer ifade bulundu. "+(matches.missing||0)+" cümlede güvenilir eşleşme yok. Benzerlik doğruluk kanıtı değildir."));
  const actions=node("div","","group filters");
  const list=node("div","");
  const groups=[["all","Tümü"],["detail","Kısa özette eksik"],["manual","PDF kontrolü"]];
  for (const [value,label] of groups) {
    const btn=action(label,()=>{
      for(const button of actions.children) button.setAttribute("aria-pressed",String(btn===button));
      list.replaceChildren();
      for (const [i,b] of report.blocks.entries()) {
        const n=(b.points||[]).filter(p=>p.match!=="exact").length;
        const manual=!b.short.length && !n;
        if (value==="manual" && !manual || value==="detail" && !manual && !n) continue;
        const row=node("div","","scopeRow");
        const title=node("div","");
        title.append(node("strong",b.title),node("small",(b.kind==="appendix"?"Ek · ":"")+pageRange(b)+" · "+
          (manual?"PDF kontrolü gerekli":!b.short.length?"Yalnız geniş özette":n?n+" ek kaynak cümlesi":"Kısa özette bağlantılı"),
          manual?"warning":"muted"));
        row.append(title,action(manual?"PDF’i aç":"İncele",()=>{
          if(manual) return browseBlock(b);
          renderNotes("detail");
          jumpToNote("block-"+i);
        }));
        list.append(row);
      }
      if (!list.children.length) list.append(node("p","Bu filtrede kayıt yok.","muted"));
    });
    actions.append(btn);
  }
  body.append(actions,list);
  actions.firstChild.click();
  const footer=node("div","","muted methodology");
  footer.append(node("p","Seçim ve eşleştirme · MiniLM + MS MARCO"+
    (report.writer?" · "+report.writer+" · Anlam kontrolü · DeBERTa":" · Yerel alıntılar")));
  if (report.excluded.length) footer.append(node("p","Dışarıda bırakılan içerik · "+report.excluded.join(" · ")));
  footer.append(node("p","Tablolar ve denklemler tek tek doğrulanmaz. Bir sayı uyuşmazlığında kaynakları karşılaştır."));
  body.append(footer);
}

function renderNotes(mode) {
  const d=Summary.data, report=d.coverage;
  const rows=d.sections.flatMap(s=>s.sentences);
  notesMode=report?mode:"short";
  body.replaceChildren();
  sheet.scrollTop=0;
  body.append(node("h2",d.title));
  if (topicIndex[d.id]) {
    const scope=node("div","","scopeIntro");
    const add=(label,href)=>{
      const a=node("a",label,"link");
      a.href=href;
      scope.append(a);
    };
    if(inBook(d.id)){
      add("Kitabın tüm özeti · "+bookIndex.words.toLocaleString("tr-TR")+" kelime","listen.html?id=whole");
      add("Bu bölümden devam et","listen.html?id=whole&chapter="+encodeURIComponent(d.id));
    }
    add((inBook(d.id)?"Kapsamlı bölüm özeti":"Kapsamlı özet")+" · "+topicIndex[d.id].words.toLocaleString("tr-TR")+" kelime",
      "listen.html?id="+encodeURIComponent(d.id)+"&edition=topics");
    body.append(scope);
  }
  if (editions[d.id]?.localSummary) {
    const local = params.get("local")==="1";
    const group=node("div","","scopeIntro");
    group.append(node("span",local?"Yerel modellerle üretildi":"Düzenlenmiş sürüm"));
    group.append(action(local?"Düzenlenmiş sürümü aç":"Yerel sürümü aç",()=>{
      const url=new URL(location.href);
      url.searchParams.set("id",d.id);
      if (local) url.searchParams.delete("local");
      else url.searchParams.set("local","1");
      url.searchParams.set("notes",notesMode);
      location.assign(url);
    },"link"));
    body.append(group);
  }
  if (report) {
    const tabs=node("div","","noteTabs");
    const modes=[["short","Kısa özet"],["detail","Geniş özet"],["audit","Kapsam"]];
    if(topicText)modes.unshift(["topics","Kapsamlı özet"]);
    for (const [value,label] of modes) {
      const tab=action(label,()=>renderNotes(value));
      tab.setAttribute("aria-pressed",String(notesMode===value));
      tabs.append(tab);
    }
    body.append(tabs);
  }
  if (notesMode==="audit") return coverageView(report);
  if (notesMode==="topics" && topicText) {
    body.append(node("p",topicText.words.toLocaleString("tr-TR")+" kelime · "+topicText.goals+
      " kaynak ifadesi denetlendi. Ek okuma notları kelime sayısına dahil değil.","muted"));
    if(topicText.review.length)body.append(node("p","PDF’de gözden geçirilecek bölümler · "+topicText.review.join(", "),"warning"));
    for(const [index,g] of topicText.groups.entries()){
      body.append(node("h3",g.label));
      const extra=topicText.reading.filter(n=>n.group===index);
      const appendExtra=()=>{
        if(!extra.length)return;
        body.append(node("h4","Ek okuma notları"));
        for(const n of extra){
          const card=noteCard({text:n.text,src:n.src});
          if(n.kind==="conflict")card.prepend(node("strong","Kaynakta farklı sonuçlar var.","warning"));
          body.append(card);
        }
      };
      const last=g===topicText.groups.at(-1);
      if(last)appendExtra();
      for(const item of g.items)body.append(noteCard(item));
      if(!last)appendExtra();
    }
    return;
  }
  if (notesMode==="detail") {
    body.append(node("p","Kısa özet ile yerel modellerin eklediği bilgiler kaynak sırasına göre düzenlendi. Her paragrafın altından asıl metne gidebilirsin.","muted"));
    return detailView(report,rows);
  }
  const excerpts=d.method?.includes("excerpts");
  body.append(node("p",d.words+" kelime · "+(excerpts?"Kaynak metinden seçilen cümleler":"Kaynak bağlantılı özet"),"muted"));
  if (report) {
    const st=report.stats.body;
    const box=node("div","","scopeIntro");
    box.append(node("span","Ana metnin "+st.total+" bölümünden "+st.short+" tanesine bağlantı var."),
      action("Kapsamı incele",()=>renderNotes("audit"),"link"));
    body.append(box);
  }
  let warning;
  const bar=node("div","");
  body.append(bar);
  d.sections.forEach((sec,i)=>{
    body.append(node("h3",sec.title || "Kısım "+(i+1)));
    for (const s of sec.sentences) {
      const card=noteCard(s);
      if (!warning && ["review","conflict"].includes(s.status)) warning=card;
      body.append(card);
    }
  });
  if (warning) bar.append(action("Kontrol gereken ilk cümleye git",()=>{
    warning.querySelector("details").open=true;
    warning.scrollIntoView({block:"center"});
  },"warning"));
}

function openNotes() {
  const d=Summary.data;
  if (!d) return;
  const keep=notesKey===d.id;
  notesKey=d.id;
  openSheet("Kaynaklı özet");
  renderNotes(keep && (notesMode!=="topics"||topicText)?notesMode:topicText?"topics":"detail");
  sheet.onclose=()=>{notesY=sheet.scrollTop;};
  if (keep) sheet.scrollTop=notesY;
}
$("notes").onclick=openNotes;


function practice(limit=Infinity) {
  const data=Summary.data, key="review:"+chapterId+":"+data.source_fp;
  const seen = store.get(key,{});
  const probes = (data.coverage?.blocks || []).flatMap(b => (b.points || [])
    .filter(p=>p.question && p.status==="excerpt").map(p=>({
      prompt:p.question,answer:p.text,title:b.title,point:p,i:"probe:"+p.question
    })));
  const queue = [...probes,...(data.questions || []).map((q,i) => ({...q,i}))].sort((a,b)=>
    (seen[a.i]?.due || 0) - (seen[b.i]?.due || 0)).slice(0,limit);
  let at=0, correct=0;
  sheet.onclose=null;
  function draw() {
    const q=queue[at];
    openSheet("Hatırlama · "+Math.min(queue.length,at+1)+" / "+queue.length);
    if (!q) {
      body.append(node("h2","Tur tamamlandı"),node("p",correct+" hatırladın · "+(at-correct)+" tekrar"));
      if (correct < at) body.append(node("p","Tekrar işaretlediklerin sonraki turda önce gelir."));
      body.append(action("Özeti aç",openNotes),action("Bitir",()=>sheet.close(),"primary"));
      return;
    }
    body.append(node("small",q.title || book.title),node("h2",q.point?"Bu bilgiyi hatırlıyor musun?":"Boşluğu nasıl tamamlarsın?"),node("p",q.prompt,"prompt"));
    const reveal=action("Yanıtı göster",()=>{
      reveal.remove();
      body.append(node(q.point?"blockquote":"h2",q.answer,q.point?"":"answer"));
      const buttons=node("div","","group");
      for (const [label,ok] of [["Tekrar et",false],["Hatırladım",true]]) {
        buttons.append(action(label,()=>{
          seen[q.i]={due:ok ? Date.now()+86400000 : -1};
          store.set(key,seen);
          if(ok) correct++;
          at++;
          draw();
        },ok?"primary":""));
      }
      const sent=data.sections.flatMap(sec=>sec.sentences).find(s=>s.evidence.some(e=>e.src===q.src &&
        e.quote.includes(q.prompt.replace("____",q.answer))));
      body.append(buttons);
      if(q.point) sourceButtons(q.point,body);
      else if(sent) sourceButtons({...sent,src:[q.src],text:""},body);
      buttons.firstChild.focus();
    },"primary");
    body.append(reveal);
    reveal.focus();
  }
  draw();
}
$("study").onclick=()=>practice();
function practiceAtEnd() {
  if (!$("autoStudy").checked || $("study").hidden) return false;
  practice(1);
  return true;
}
