"use strict";
// Both narrations use the same media element. Keep marks separate by edition and audio file.
const Practice=(()=>{
  let spans=[],points=[],key="",active=null,mode="flow";
  const menu=$("places");
  function install(track){
    spans=[]; active=null;
    $("practiceTools").hidden=!track?.audio;
    if(!track?.audio)return;
    const variant=track.audio_fp || track.fp || [track.audio,track.engine,track.voice,track.duration].join("-");
    key="marks:"+chapterId+":"+variant;
    points=store.get(key,[]);
    menuFill();
    if(Summary.active){
      for(const s of Summary.sent)
        spans.push({s:s.start,e:s.e,text:s.text});
    }else{
      for(const {w} of all){
        const prev=spans.at(-1);
        if(prev && prev.id===w.sent){
          prev.e=Math.max(prev.e,w.e);
          if(prev.text.length<80)prev.text+=" "+w.t;
        }else spans.push({id:w.sent,s:w.s,e:w.e,text:w.t});
      }
    }
    // A sentence can begin in an unvoiced token with the same time as the next one.
    spans=spans.filter((span,i)=>span.s!=null && span.e>span.s && (!spans[i+1] || spans[i+1].s>span.s));
    for(let i=0;i<spans.length;i++){
      const prev=spans[i-1],s=spans[i],next=spans[i+1];
      s.from=i ? Math.min(s.s,Math.max(prev.e,s.s-.04)) : 0;
      s.stop=next ? Math.min(s.e+.09,(s.e+next.s)/2,next.s) : s.e+.06;
    }
  }
  function at(t){
    let lo=0,hi=spans.length;
    while(lo<hi){
      const mid=(lo+hi)>>1;
      if(spans[mid].from<=t+.001)lo=mid+1;else hi=mid;
    }
    return Math.max(0,lo-1);
  }
  function arm(){
    active=null;
    if(mode==="flow" || !spans.length || audio.paused || !audio.readyState)return;
    let i=at(audio.currentTime);
    if(audio.currentTime>=spans[i].stop && i+1<spans.length)i++;
    active=i;
  }
  function check(){
    if(active===null || audio.paused || audio.seeking || seeking || !spans.length)return;
    const i=active, s=spans[i];
    if(!s || audio.currentTime<s.stop)return;
    active=null;
    if(mode==="loop"){
      audio.currentTime=s.from;
    }else if(mode==="pause" && i+1<spans.length){
      audio.pause();
      audio.currentTime=spans[i+1].from;
      savePos();
    }
  }
  function run(){
    if(audio.paused || mode==="flow")return;
    check();
    frame=requestAnimationFrame(run);
  }
  let frame;
  function resume(){
    cancelAnimationFrame(frame);
    arm();
    if(!audio.paused && mode!=="flow")frame=requestAnimationFrame(run);
  }
  audio.addEventListener("play",resume);
  audio.addEventListener("pause",()=>{active=null;cancelAnimationFrame(frame);});
  audio.addEventListener("seeking",()=>{active=null;});
  audio.addEventListener("seeked",arm);
  audio.addEventListener("timeupdate",check,true);
  audio.addEventListener("timeupdate",()=>{
    if(menu.value && spans.length && at(audio.currentTime)!==at(Number(menu.value))){
      menu.value="";
      $("forget").disabled=true;
    }
  });
  audio.addEventListener("ended",event=>{
    if(mode==="flow" || !spans.length)return;
    event.stopImmediatePropagation();
    if(mode==="loop"){
      audio.currentTime=spans.at(-1).from;
      play();
    }
  },true);
  $("pace").value=mode=store.get("pace","flow");
  $("pace").onchange=()=>{
    mode=$("pace").value;
    store.set("pace",mode);
    resume();
  };
  $("quiet").onchange=()=>{audio.muted=$("quiet").checked};
  function menuFill(selected=""){
    menu.replaceChildren(new Option(points.length?"İşaretler · "+points.length:"İşaret yok",""));
    points.forEach(p=>menu.append(new Option(fmt(p.t)+" · "+p.label,String(p.t))));
    menu.value=String(selected);
    menu.disabled=!points.length;
    $("forget").disabled=menu.value==="";
  }
  menu.onchange=()=>{
    $("forget").disabled=menu.value==="";
    if(menu.value==="")return;
    audio.currentTime=Number(menu.value);
    $("followToggle").checked=true;
    updateView();
  };
  $("markTime").onclick=()=>{
    if(!audio.readyState || !spans.length)return;
    const span=spans[at(audio.currentTime)];
    const t=Math.round(span.from*1000)/1000;
    if(!points.some(p=>p.t===t)){
      points.push({t,label:span.text.slice(0,56)});
      points.sort((a,b)=>a.t-b.t);
      store.set(key,points);
    }
    menuFill(t);
  };
  $("forget").onclick=()=>{
    if(menu.value==="")return;
    points=points.filter(p=>p.t!==Number(menu.value));
    store.set(key,points);
    menuFill();
  };
  return {install};
})();
