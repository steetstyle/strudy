"use strict";
// Retain local PDF coordinates. Only playback times move into the book timeline.
const Collection=(()=>{
  async function join(record,fetchPlan){
    const tracks=[];
    // Bound loopback requests even with many chapters.
    for(let i=0;i<record.chapters.length;i+=4){
      const batch=record.chapters.slice(i,i+4);
      tracks.push(...await Promise.all(batch.map(c=>fetchPlan(encodeURIComponent(c.id)+"/topics.json"))));
    }
    const groups=[],contexts={},links=[];
    let end=0;
    for(const [i,p] of tracks.entries()){
      const chapter=record.chapters[i];
      if(!p.groups?.length || p.id!==chapter.id || p.fingerprint!==chapter.fingerprint ||
          p.audio!==chapter.audio || chapter.start<end || chapter.content<=chapter.start ||
          Math.abs(chapter.content+p.duration-chapter.end)>.005)throw Error("Kitap bölümü değişti");
      end=chapter.end;
      for(const [src,ctx] of Object.entries(p.contexts))contexts[chapter.id+":"+src]=ctx;
      const at=t=>t===null?null:t+chapter.content;
      links.push({chapter,audit:p.audit});
      for(const [index,g] of p.groups.entries()){
        const items=g.items.map(s=>({...s,original:s.src,src:chapter.id+":"+s.src,
          s:at(s.s),e:at(s.e),times:s.times.map(at)}));
        if(!items.length)throw Error("Boş pasaj");
        groups.push({...g,items,s:at(g.s),e:at(g.e),chapter,index,reading:(p.reading||[]).filter(n=>n.group===index)});
      }
    }
    if(!groups.length || Math.abs(groups.at(-1).e-record.duration)>.005)throw Error("Kapanış eksik");
    return {...record,contexts,groups,links};
  }
  const location=(items,t)=>{
    let low=0,high=items.length;
    while(low<high){
      const mid=(low+high)>>1;
      if((items[mid].cue??items[mid].s)<=t+.002)low=mid+1;
      else high=mid;
    }
    return Math.max(0,low-1);
  };
  return {join,location};
})();
if(typeof module!=="undefined")module.exports=Collection;
