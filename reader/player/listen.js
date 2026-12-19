"use strict";
const $ = id => document.getElementById(id);
const audio = $("sound");
const base = new URL("../../output/updated/", location.href);
const read = (key,fallback) => {
  try { return JSON.parse(localStorage.getItem("listen:"+key)) ?? fallback; }
  catch { return fallback; }
};
const save = (key,value) => {
  try { localStorage.setItem("listen:"+key,JSON.stringify(value)); } catch {}
};
const el = (tag,text,cls="") => Object.assign(document.createElement(tag),{textContent:text,className:cls});
const clock = val => (val>=3600?Math.floor(val/3600)+":":"")+String(Math.floor(val/60)%60).padStart(val>=3600?2:1,"0")+":"+String(Math.floor(val%60)).padStart(2,"0");
const visible = (id,on) => $(id).hidden=!on;
const safe = index => Math.max(0,Math.min(index,rows.length-1));
let data,rows=[],marks,active=-1,currentWord=null,nextId=null,docs=[],positionKey,frame,turn=0;
let lastWrite=0,stopAt=null,brief={},longer={},extended=false,touched=false;
let topics={},whole=null,byTopic=false;
let pausedAt=0,extras=[],notes=null,fullAudio=null,stopPreview=null;
async function get(relative) {
  const response=await fetch(new URL(relative,base),{cache:"no-cache"});
  if (!response.ok) throw Error(response.status);
  return response.json();
}
function docUrl(id,edition=byTopic?"topics":extended?"deep":"") {
  const suffix=edition==="topics"&&topics[id]?"&edition=topics":edition==="deep"&&longer[id]?.extra?"&edition=deep":"";
  return "listen.html?id="+encodeURIComponent(id)+suffix;
}
function sourceLinks(id){
  const url="./?id="+encodeURIComponent(id)+"&local=1";
  $("full").href=url+"&full=1";
  $("more").href=url+"&notes=detail";
  $("readDetail").href=$("more").href;
}
function sameTitle(group){
  return group.chapter?.label.replace(/^\d+\.\s*/,"").toLowerCase()===group.label.toLowerCase();
}
function persist(){
  if(!touched || !data || !positionKey || audio.readyState===0) return;
  save(positionKey,audio.ended ? 0 : audio.currentTime);
  save("time:"+positionKey,audio.paused && pausedAt ? pausedAt : Date.now());
}
function rate(){
  audio.playbackRate=Number($("speed").value);
  audio.preservesPitch=true;
}
function play(){
  if (!data || !rows.length || $("recall").open) return;
  if (audio.ended || audio.currentTime>=data.duration-.01) seek(0);
  arm();
  audio.play().catch(e=>{
    if(e.name!=="AbortError"){
      $("status").textContent="Oynatmak için oynat düğmesine bas.";
      visible("status",true);
    }
  });
}
function toggle(){
  if(!audio.paused)return audio.pause();
  if($("smart").checked && pausedAt && Date.now()-pausedAt>=30000 && rows.length
      && !audio.ended && audio.currentTime<rows[locate(audio.currentTime)].e){
    seek(rows[locate(audio.currentTime)].s);
  }
  play();
}
function seek(time,restore=false){
  if(!restore)touched=true;
  visible("finished",false);
  pausedAt=0;
  audio.currentTime=Math.min(data.duration,Math.max(0,time));
  update(true);
  arm();
}
function jump(index,start=true){
  seek(rows[safe(index)].s);
  if(start) play();
}
function locate(t) {
  return Collection.location(rows,t);
}
function arm(){
  stopAt=null;
  if (!rows.length) return;
  const current=locate(audio.currentTime);
  const mode=$("mode").value;
  if(mode==="flow")return;
  let last=current;
  if(mode==="section" || mode==="recall")
    while(last+1<rows.length && rows[last+1].group===rows[current].group)last++;
  stopAt={end:rows[last].e, resume: mode==="loop"?current:last+1, loop:mode==="loop",
    recall:mode==="recall"};
}
function ask(last){
  if($("recall").open)return;
  const group=rows[last].group;
  const number=data.groups.indexOf(group);
  const prompt=group.chapter?topics[group.chapter.id]?.recall?.[group.index]:
    (byTopic?topics:extended?longer:brief)[data.id]?.recall?.[number];
  const first=last+1-group.items.length;
  const final=last===rows.length-1;
  const sentence=group.items[prompt?.[0]??0];
  const chars=Array.from(sentence.wording??sentence.text);
  const valid=prompt && prompt[1]>=0 && prompt[2]>prompt[1] && prompt[2]<=chars.length;
  const show=answer=>{
    if(valid){
      const [,a,b]=prompt;
      $("prompt").replaceChildren(chars.slice(0,a).join(""),
        el("mark",answer?chars.slice(a,b).join(""):"_____"),chars.slice(b).join(""));
    }else $("prompt").textContent=answer?group.items.map(s=>s.wording??s.text).join(" "):"";
    $("task").textContent=answer?"Dinlediğin metin":valid?"Boşluğa ne geliyor?":"Bu pasajın ana fikrini hatırla.";
    visible("reveal",!answer);
  };
  $("recallTitle").textContent=group.label+" · "+(number+1)+" / "+data.groups.length;
  $("reveal").onclick=()=>{show(true);$("resume").focus();};
  $("again").onclick=()=>{$("recall").close();jump(first);};
  $("resume").textContent=final?"Bitir":"Sonraki pasaj";
  $("resume").onclick=()=>{
    $("recall").close();
    if(final){jump(0,false);persist();scrollTo(0,0);}
    else jump(last+1);
  };
  show(false);
  $("recall").showModal();
  $("reveal").focus();
}
function checkStop(){
  if(!stopAt || audio.paused || audio.seeking || audio.currentTime<stopAt.end)return;
  const target=stopAt;
  stopAt=null;
  if(target.recall){
    audio.pause();
    if(target.resume<rows.length)jump(target.resume,false);
    persist();
    ask(target.resume-1);
  }
  else if(target.loop) jump(target.resume,false);
  else if(target.resume<rows.length){
    audio.pause();
    jump(target.resume,false);
    persist();
  }
}
function update(force=false){
  if(!data || !rows.length)return;
  const t=audio.currentTime;
  $("elapsed").textContent=clock(t);
  $("seek").value=t;
  $("seek").style.setProperty("--played",Math.min(100,t/data.duration*100)+"%");
  const n=locate(t), item=rows[n];
  if(n!==active || force){
    rows[active]?.line.classList.remove("active");
    active=n;
    if(!item.words){
      item.words=item.text.split(/\s+/).map(w=>el("span",w));
      item.element.replaceChildren();
      item.words.forEach((w,index)=>{if(index)item.element.append(" ");item.element.append(w);});
    }
    item.line.classList.add("active");
    const chapter=item.group.chapter;
    const studioParams=new URLSearchParams({id:chapter?.id??data.id,edition:byTopic?'topics':extended?'deep':'listen',
      t:String(Math.max(0,item.s-(chapter?.content??0)))});
    $("studio").href="studio.html?"+studioParams;
    visible("studio",true);
    $("where").textContent=(chapter?chapter.label:(n+1)+" / "+rows.length)+(sameTitle(item.group)?"":" · "+item.group.label);
    $("where").title=$("where").textContent;
    if(chapter){
      sourceLinks(chapter.id);
      $("chooseChapter").value=chapter.id;
    }
    $("prev").disabled=n===0;
    $("next").disabled=n===rows.length-1;
    $("save").setAttribute("aria-pressed",String(marks.has(active)));
    for(const btn of $("sections").children){
      if(btn===item.group.btn)btn.setAttribute("aria-current","true");
      else btn.removeAttribute("aria-current");
    }
    if($("follow").checked && !audio.paused && !$("source").open){
      const rect=item.line.getBoundingClientRect();
      if(rect.top<document.querySelector("header").offsetHeight+12 || rect.bottom>innerHeight-document.querySelector("footer").offsetHeight-16)
        item.line.scrollIntoView({block:"center",behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth"});
    }
  }
  let word=null;
  if ($("words").checked && t>=item.s && t<item.e)
    item.times.forEach((v,i)=>{if(v!==null && v<=t) word=item.words[i];});
  if(word!==currentWord){
    currentWord?.classList.remove("current");
    currentWord=word;
    word?.classList.add("current");
  }
}
function tick(){
  checkStop();
  update();
  if(!audio.paused)frame=requestAnimationFrame(tick);
}
function state(){
  const on=!audio.paused;
  pausedAt=on?0:Date.now();
  $("play").setAttribute("aria-label",on?"Duraklat":"Oynat");
  $("play").querySelector("path").setAttribute("d",on?"M6 5h4v14H6zM14 5h4v14h-4z":"M7 4v16l13-8Z");
  cancelAnimationFrame(frame);
  if(on){touched=true;visible("status",false);update(true);tick();}
  else persist();
}
function source(s){
  audio.pause();
  const p=data.contexts[s.src];
  $("sourceTitle").textContent=s.section+" · s. "+(p.parts[0].page+1);
  const quote=s.quote??s.text;
  $("context").replaceChildren(p.text.slice(0,s.offset),el("mark",quote),p.text.slice(s.offset+quote.length));
  const id=s.group?.chapter?.id||data.id;
  $("original").href="./?id="+encodeURIComponent(id)+"&local=1&full=1&src="+(s.original??s.src);
  $("flag").textContent=(s.qc.flags.length || s.qc.sequence_error>.12)
    ?"Bu cümlede ses tanıma ile metin arasında fark bulundu. Özellikle adları, sayıları ve birimleri kaynaktan kontrol edebilirsin.":"";
    if(s.delivery){
      const label=s.delivery.support?"Kaynakla karşılaştırılan okunuş":"Seslendirmede kullanılan okunuş";
      $("flag").append(el("strong",label),el("p",s.spoken));
      for(const src of s.delivery.support?.refs||[]){
        const link=el("a","Dayanak paragrafı "+(src+1)+" ↗ ");
        link.href="./?id="+encodeURIComponent(id)+"&local=1&full=1&src="+src;
        $("flag").append(link);
      }
    }
    if(s.wording){
    $("flag").prepend(el("p",s.readingKind==="comparison"?"Kaynakta farklı sonuçlar bildirildi. Ses kaydı bunları karşılaştırıyor.":
      s.readingKind==="restored"?"PDF’de bozulmuş sözcükler kitabın başka yerlerindeki yazımla karşılaştırılarak düzeltildi.":
      "Ses kaydında yerel modelin doğrulanan açıklaması kullanıldı. İşaretli metin özgün alıntıdır."));
    for(const src of s.refs||[]){
      if(src===(s.original??s.src))continue;
      const other=el("a","İlgili paragraf "+(src+1)+" ↗ ");
      other.href="./?id="+encodeURIComponent(id)+"&local=1&full=1&src="+src;
      $("flag").append(other);
    }
  }
  $("source").showModal();
  $("context").querySelector("mark").scrollIntoView({block:"nearest"});
}
const preview=$("preview");
function endPreview(){
  preview.pause();
  preview.onloadedmetadata=null;
  preview.removeAttribute("src");
  preview.load();
  stopPreview=null;
  visible("previewBox",false);
}
function sample(row){
  endPreview();
  visible("previewBox",true);
  const {t,end}=row;
  $("previewLabel").textContent="Tam kayıt · "+clock(t)+" – "+clock(end)+" · "+row.block.title;
  stopPreview={t,end};
  preview.muted=audio.muted;
  preview.onloadedmetadata=()=>{
    preview.currentTime=t;
    preview.playbackRate=audio.playbackRate;
    preview.play().catch(()=>{});
  };
  preview.src=fullAudio;
  preview.load();
}
preview.ontimeupdate=()=>{
  if(stopPreview && !preview.seeking && preview.currentTime>=stopPreview.end){
    preview.pause();preview.currentTime=stopPreview.t;
  }
};
function showExtras(){
  const q=$("findQuote").value.toLowerCase().trim(),type=$("quoteType").value;
  const results=$("results");
  results.replaceChildren();
  let prior=null,n=0;
  for(const row of extras){
    const {point:p,block,src}=row;
    if(type!=="all" && !row[type])continue;
    if(q && !(block.title+" "+p.text).toLowerCase().includes(q))continue;
    if(block!==prior){
      const h=el("h2",block.title);h.lang="en";results.append(h);prior=block;
    }
    n++;
    const card=el("div","","quote"),text=el("p",p.text),links=el("div","","cluster");
    text.lang="en";
    if(p.status==="conflict")card.append(el("strong","Kaynakta farklı değerler var. İki konumu da kontrol et."));
    if(p.contextOnly)card.append(el("strong","Denklemi PDF üzerinden incele."));
    card.append(text,links);
    for(const i of new Set([src,...p.src])){
      const page=notes.paras[i]?.[0]?.page;
      if(page==null)continue;
      const a=el("a","PDF · s. "+(page+1)+" ↗");
      a.href=$("full").href+"&src="+i;
      links.append(a);
    }
    if(row.t!==null && fullAudio){
      const b=el("button","Tam seste dinle · "+clock(row.t));
      b.onclick=()=>sample(row);
      links.append(b);
    }
    results.append(card);
  }
  $("resultCount").textContent=n?n+" alıntı":"Bu filtreye uyan alıntı yok.";
  $("evidence").scrollTop=0;
}
async function loadExtras(id,ticket){
  const row=docs.find(r=>r.id===id);
  if(!row?.summaryAudio)return;
  const loaded=await get("../"+row.summaryAudio.replace(/\.m4a$/,".json"));
  if(turn!==ticket)return;
  notes=loaded;
  fullAudio=row.audio?new URL("../"+row.audio,base).href:null;
  extras=Extras.missing(data,notes);
  $("outside").textContent="Kayıt dışındaki alıntılar · "+extras.length;
  visible("outside",extras.length>0);
}
$("outside").onclick=()=>{
  audio.pause();
  $("findQuote").value="";
  $("quoteType").value="all";
  showExtras();
  $("evidence").showModal();
  $("evidence").scrollTop=0;
};
$("evidence").onclose=endPreview;
$("findQuote").oninput=$("quoteType").onchange=()=>{endPreview();showExtras();};
function bookmarkList(){
  visible("saved",marks.size>0);
  $("marks").replaceChildren();
  for(const i of [...marks].sort((a,b)=>a-b)){
    const row=rows[i], btn=el("button","");
    btn.append(el("span",row.text.split(" ").slice(0,4).join(" ")+"…"),el("span",clock(row.s)));
    btn.onclick=()=>jump(i);
    $("marks").append(btn);
  }
}
function bookmark(){
  if(active<0)return;
  if(marks.has(active))marks.delete(active);else marks.add(active);
  rows[active].line.classList.toggle("marked",marks.has(active));
  save("marks:"+data.fingerprint,[...marks]);
  bookmarkList();update(true);
}
function appendNotes(section,group,index){
  const notes=group.reading??data.reading?.filter(n=>n.group===index);
  if(!notes?.length)return;
  const box=el("div","","readingNotes");
  box.append(el("small","Ek okuma notları · Ses kaydına dahil değil"));
  for(const note of notes){
    const row=el("p","");
    if(note.kind==="conflict")row.append(el("strong","Kaynakta farklı sonuçlar var. "));
    const excerpt=el("span",note.text);
    excerpt.lang="en";
    row.append(excerpt);
    const pages=new Set();
    note.src.forEach((src,i)=>{
      if(pages.has(note.pages[i]))return;
      pages.add(note.pages[i]);
      const cite=el("a","s. "+note.pages[i],"cite");
      cite.href="./?local=1&full=1&id="+encodeURIComponent(group.chapter?.id??data.id)+"&src="+src;
      row.append(cite);
    });
    box.append(row);
  }
  section.append(box);
}
function render(){
  $("passages").replaceChildren();
  $("sections").replaceChildren();
  let chapterTab=null;
  for(const [groupIndex,group] of data.groups.entries()){
    const start=rows.length;
    const section=el("section","");
    const head=el("div","","heading"), choose=el("button","Buradan dinle");
    const label=group.label;
    if(group.extra)section.classList.add("extra");
    const tab=el("button","");
    tab.append(el("span",label),el("span",clock(group.s)));
    choose.onclick=tab.onclick=()=>jump(start);
    if(group.chapter){
      const chapter=group.chapter;
      if(group.index===0){
        const title=el("h2","","chapterTitle");
        title.lang="en";
        title.append(el("small",clock(chapter.start)+" · "+chapter.words.toLocaleString("tr-TR")+" kelime"),document.createTextNode(chapter.label));
        chapter.heading=title;
        $("passages").append(title);
        chapterTab=el("button","");
        chapterTab.append(el("span",chapter.label),el("span",clock(chapter.start)));
        chapterTab.onclick=()=>goChapter(chapter);
        $("sections").append(chapterTab);
      }
      group.btn=chapterTab;
    }else{
      group.btn=tab;
      $("sections").append(tab);
    }
    const heading=el("div","");
    if(!sameTitle(group))heading.append(el("h2",label));
    if(group.extra){
      const sectionName=el("small",group.items[0].section);
      sectionName.lang="en";
      heading.append(sectionName);
    }
    if(sameTitle(group) && group.index===0){
      group.chapter.heading.append(choose);
      choose.onclick=()=>{goChapter(group.chapter);play();};
    }else{
      head.append(heading,choose);
      section.append(head);
    }
    const lastGroup=group===data.groups.at(-1) || (group.chapter && data.groups[groupIndex+1]?.chapter!==group.chapter);
    if(lastGroup)appendNotes(section,group,groupIndex);
    for(const s of group.items){
      const i=rows.length;
      const line=el("div","","line");
      const text=el("button","","text");
      text.lang="en";
      text.title="Bu cümleden dinle";
      text.textContent=s.wording??s.text;
      text.onclick=()=>jump(i);
      const cite=el("button","s. "+(data.contexts[s.src].parts[0].page+1),"cite");
      cite.title="Kaynak paragrafını göster";
      cite.setAttribute("aria-label","Kaynak paragrafı · "+cite.textContent);
      cite.onclick=()=>source(rows[i]);
      const cue=group.chapter && group.index===0 && i===start?group.chapter.start:s.s;
      if(s.delivery){
        cite.textContent="Okunuş · "+cite.textContent;
        cite.setAttribute("aria-label","Okunuş ve kaynak · "+cite.textContent);
      }else if(s.wording){
        cite.textContent=(s.readingKind==="comparison"?"Karşılaştırma":s.readingKind==="restored"?"Düzeltme":"Açıklama")+" · "+cite.textContent;
        cite.setAttribute("aria-label",cite.textContent);
        line.classList.add("explained");
      }
      rows.push({...s,quote:s.text,text:s.wording??s.text,line,element:text,group,cue});
      line.append(text,cite);
      section.append(line);
    }
    if(!lastGroup)appendNotes(section,group,groupIndex);
    $("passages").append(section);
  }
  restorePrevious();
  marks=new Set(read("marks:"+data.fingerprint,[]).filter(i=>rows[i]));
  for(const i of marks)rows[i].line.classList.add("marked");
  bookmarkList();
}
function goChapter(chapter){
  if(!chapter)return;
  const start=()=>{seek(chapter.start);persist();chapter.heading.scrollIntoView({block:"start"});};
  if(audio.readyState)start();
  else audio.addEventListener("loadedmetadata",start,{once:true});
}
$("chooseChapter").onchange=()=>goChapter(data.chapters.find(c=>c.id===$("chooseChapter").value));
$("fromStart").onclick=()=>{goChapter(data.chapters[0]);play();};
function describeRecord(record){
  const collection=record.kind==="collection";
  document.body.classList.toggle("collection",collection);
  $("tocLabel").textContent=collection?"Kitabın bölümleri":"Pasajlar";
  visible("bookNav",collection);
  $("chooseChapter").replaceChildren();
  $("appendices").replaceChildren();
  visible("appendices",collection && record.extras?.length>0);
  const part=whole?.chapters.find(c=>c.id===record.id);
  visible("whole",!!part);
  if(part)$("whole").href="listen.html?id=whole&chapter="+encodeURIComponent(record.id);
  const audits=collection?record.links.map(x=>x.audit):record.audit?[record.audit]:[];
  visible("audit",audits.length>0);
  if(audits.length){
    const missing=audits.flatMap(a=>a.review);
    const initial=audits.reduce((n,a)=>n+a.uncovered[0],0);
    const final=audits.reduce((n,a)=>n+a.uncovered.at(-1),0);
    const goals=audits.reduce((n,a)=>n+a.goals.length,0);
    const added=audits.reduce((n,a)=>n+(a.rescan?.added||0),0);
    const remaining=audits.reduce((n,a)=>n+(a.rescan?.unresolved?.length||0),0);
    const written=record.reading?.length??record.groups.reduce((n,g)=>n+(g.reading?.length||0),0);
    $("evidenceCount").textContent="Yerel modeller toplam "+goals.toLocaleString("tr-TR")+" kaynak ifadesini denetledi. İlk turda "+initial.toLocaleString("tr-TR")+
      " ifade eksikti. Eklemelerden sonra bu sayı "+final+" oldu. "+
      (added?"İkinci taramada "+added+" cümle daha eklendi. ":"")+
      (remaining?remaining+" ifade için kaynak kontrolü gerekiyor. ":"")+
      (written?written+" ek not yalnızca yazılı olarak sunuluyor. ":"")+
      "Denetim seçili ifadelerle sınırlıdır."+
      (missing.length?" PDF üzerinden kontrol edilecek bölümler arasında "+missing.join(", ")+" var.":"");
  }
  const type=collection?"Kitap özeti":record.kind==="paper"?"Makale":"Kitap bölümü";
  const units=collection?record.chapters.length+" bölüm":record.groups.length+" pasaj";
  const total=record.words??record.audit?.words;
  $("meta").textContent=type+" · "+clock(record.duration)+" · "+units+(total?" · "+total.toLocaleString("tr-TR")+" kelime":"");
  if(collection){
    for(const c of record.chapters)$("chooseChapter").append(new Option(c.label,c.id));
    $("info").textContent="Bir cümleye dokunarak dinle, sayfa numarasından kaynağı aç.";
    $("appendices").append(el("h2","Ekler"));
    for(const entry of record.extras){
      const link=el("a",entry.label+" ↗");
      link.href=docUrl(entry.id,"topics");
      $("appendices").append(link);
    }
  }else{
    $("info").textContent=(record.audit?"Bu özetin uzunluğunu bölümdeki konular, örnekler ve sonuçlar belirler. ":
      record.summarySentences?record.summarySentences+" cümlelik kısa özetin tamamı, kaynaktan ek pasajlarla birlikte okunur. ":"")+
      (extended?"Akıcı kayda "+longer[record.id].extra+" pasaj eklendi. ":"")+
      "Dinlemek için cümleye, kaynağı görmek için sayfa numarasına dokun.";
  }
}
function restorePrevious(){
  const prev=data.previous;
  if (!prev || prev.fingerprint===data.fingerprint) return;
  const key="marks:"+data.fingerprint;
  if(read(key,null)===null){
    const moved=read("marks:"+prev.fingerprint,[]).map(i=>prev.items[i]?.[1]).filter(i=>rows[i]);
    if(moved.length)save(key,[...new Set(moved)]);
  }
  if(read(positionKey,null)!==null)return;
  const old=read("pos:"+prev.fingerprint,0);
  if(old>0){
    const idx=prev.items.filter(([s])=>s<=old).at(-1)?.[1];
    if(rows[idx])save(positionKey,rows[idx].s);
  }
}
async function load(id,autoplay=false,at=null,startPlaying=false){
  const ticket=++turn;
  audio.pause();persist();
  const collection=id==="whole";
  const useTopic=!collection && byTopic && !!topics[id];
  const useDeep=!useTopic && extended && !!longer[id]?.extra;
  if(collection){
    $("status").textContent="Kitap bölümleri birleştiriliyor…";
    visible("status",true);
  }
  const record=collection?await Collection.join(whole,get):
    await get(encodeURIComponent(id)+(useTopic?"/topics.json":useDeep?"/deep.json":"/listen.json"));
  if(ticket!==turn)return;
  extended=useDeep;
  byTopic=useTopic || collection;
  visible("editions",!collection && (!!longer[id]?.extra||!!topics[id]));
  visible("deep",!!longer[id]?.extra);
  visible("topics",!!topics[id]);
  for(const [link,name,entry,edition] of [["topics","Kapsamlı özet",topics[id],"topics"],["quick","Akıcı dinle",brief[id],""],["deep","Derin dinle",longer[id],"deep"]]){
    $(link).href=docUrl(id,edition);
    $(link).replaceChildren(el("span",name),el("small",clock(entry?.duration||0)));
    if(edition===(useTopic?"topics":extended?"deep":""))$(link).setAttribute("aria-current","page");
    else $(link).removeAttribute("aria-current");
  }
  data=record;rows=[];active=-1;currentWord=null;stopAt=null;
  visible("finished",false);
  visible("outside",false);
  loadExtras(id,ticket).catch(()=>visible("outside",false));
  positionKey="pos:"+data.fingerprint;
  touched=false;
  const current=docs.findIndex(d=>d.id===id);
  const next=collection?null:docs[current+1];
  nextId=next?.id||null;
  sourceLinks(collection?record.chapters[0].id:id);
  $("docs").value=id;
  $("title").textContent=data.title;
  document.title=data.title+" · Strudy";
  describeRecord(record);
  visible("nextDoc",!!nextId);
  if(next){$("nextDoc").href=docUrl(next.id);$("nextDoc").textContent="Sıradaki · "+next.title+" →";}
  render();
  const resume=autoplay?0:Math.min(at??read(positionKey,0),data.duration-.1);
  const savedTime=read("time:"+positionKey,0);
  $("total").textContent=clock(data.duration);
  $("seek").max=data.duration;
  $("download").href=new URL((collection?"":encodeURIComponent(id)+"/")+data.audio,base);
  $("download").download=id+(byTopic?"-kapsamli-ozet":extended?"-derin":"-pasajlar")+".m4a";
  history.replaceState(null,"",docUrl(id));
  audio.onloadedmetadata=()=>{
    if(ticket!==turn)return;
    rate();
    seek(resume,at===null);
    if(resume>0)pausedAt=savedTime;
    if(resume>0)rows[active]?.line.scrollIntoView({block:"center"});
    if(autoplay||startPlaying)play();
  };
  audio.src=$("download").href;
  audio.load();
  visible("status",false);
  document.querySelector("main").hidden=false;
  document.querySelector("footer").hidden=false;
  update(true);
  if(autoplay)scrollTo(0,0);
}
function fail(){
  $("status").textContent="Dinleme kaydı açılamadı. Kütüphaneden hazır bir kayıt seçebilirsin.";
  visible("status",true);
}
async function start(){
  const [index,catalogue,extra,topicsIndex,book]=await Promise.all([get("listening.json"),get("media.json"),
    get("deep.json").catch(()=>({})),get("topics.json").catch(()=>({})),get("whole.json").catch(()=>null)]);
  brief=index;longer=extra;topics=topicsIndex;whole=book;
  const query=new URLSearchParams(location.search);
  extended=query.get("edition")==="deep";
  byTopic=query.get("edition")==="topics";
  docs=catalogue.filter(r=>brief[r.id]);
  if(whole)docs.unshift({id:"whole",title:whole.title+" · Kitabın tüm özeti"});
  if(!docs.length)return fail();
  for(const row of docs)$("docs").append(new Option(row.title,row.id));
  const id=new URLSearchParams(location.search).get("id")||docs[0].id;
  if(!docs.some(r=>r.id===id))return fail();
  const at=query.get("t");
  const chapter=id==="whole"?whole.chapters.find(c=>c.id===query.get("chapter")):null;
  await load(id,false,at!==null && Number.isFinite(+at) && +at>=0?+at:chapter?.start??null,query.get("play")==="1");
}
for(const id of ["follow","words","continuous","smart","font","speed","mode"]){
  const input=$(id),field=input.type==="checkbox"?"checked":"value";
  if(id==="speed")for(const n of [.65,.75,.85,.9,1,1.1,1.2,1.25,1.4,1.5,1.75,2])input.append(new Option(n+"×",n));
  input[field]=read(id,id==="speed"?"1":input[field]);
  input.onchange=()=>{
    save(id,input[field]);
    if(id==="speed")rate();
    if(id==="mode")arm();
    update(true);
  };
}
$("settings").onclick=()=>{
  $("options").showModal();
  $("settings").setAttribute("aria-expanded","true");
};
$("options").onclose=()=>$("settings").setAttribute("aria-expanded","false");
const side=document.querySelector("aside"),narrow=matchMedia("(max-width:850px)");
function placeOutline(){
  if($("outline").open)$("outline").close();
  if(narrow.matches)$("outline").append(side);
  else document.querySelector("main").prepend(side);
}
narrow.addEventListener("change",placeOutline);
placeOutline();
$("contents").onclick=()=>{
  $("outline").showModal();
  $("outline").scrollTop=0;
};
side.addEventListener("click",event=>{
  if($("outline").open&&event.target.closest("button,a"))$("outline").close();
},true);
$("where").onclick=()=>rows[active]?.line.scrollIntoView({block:"center"});
$("docs").addEventListener("change",()=>{if($("outline").open)$("outline").close()});
new ResizeObserver(entries=>document.documentElement.style.setProperty("--dock",entries[0].target.offsetHeight+"px")).observe(document.querySelector("footer"));
$("muted").onchange=()=>{audio.muted=$("muted").checked;};
$("font").oninput=()=>document.documentElement.style.setProperty("--size",$("font").value+"px");
$("font").oninput();
$("play").onclick=toggle;
$("restart").onclick=()=>{seek(0);play();};
$("prev").onclick=()=>jump(active-1);
$("next").onclick=()=>jump(active+1);
$("save").onclick=bookmark;
$("docs").onchange=()=>load($("docs").value).catch(fail);
$("seek").oninput=()=>{seek(+$("seek").value);persist();};
audio.onplay=audio.onpause=state;
audio.ontimeupdate=()=>{
  checkStop();update();
  if(Date.now()-lastWrite>2000){persist();lastWrite=Date.now();}
};
audio.onerror=fail;
audio.onended=()=>{
  persist();
  if($("mode").value==="recall"){
    stopAt=null;
    if(!$("source").open)ask(rows.length-1);
    return;
  }
  if($("mode").value==="loop")return jump(active);
  if(nextId && $("continuous").checked && $("mode").value==="flow")return load(nextId,true).catch(fail);
  const message=data.kind==="collection"?"Kitap özeti tamamlandı · "+data.chapters.length+" bölüm":
    data.audit?"Bölüm özeti tamamlandı":data.summarySentences?"Kısa özetin sonu · "+data.summarySentences+" cümle":"Kaydın sonu";
  $("where").textContent=$("completion").textContent=message;
  visible("finished",true);
  if($("follow").checked)$("finished").scrollIntoView({block:"center"});
};
addEventListener("pagehide",persist);
document.addEventListener("keydown",e=>{
  if(!data || document.querySelector("dialog[open]") || e.altKey || e.ctrlKey || e.metaKey ||
      e.target.matches("input,select,textarea") || (e.key===" " && e.target.matches("button")))return;
  const action={" ":toggle,ArrowLeft:()=>jump(active-1),ArrowRight:()=>jump(active+1),
    b:bookmark,r:()=>jump(active)}[e.key];
  if(action){e.preventDefault();action();}
});
start().catch(fail);
