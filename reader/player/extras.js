"use strict";
// Pure selection logic, also run against all local editions by the offline audit.
const Extras=(()=>{
  const contrast=/\b(?:if|unless|without|only|when|except|however|while|although|but|whereas|compared|limitations?|cannot|may not|does not|do not)\b/i;
  const numeric=/\d/;
  function missing(plan,summary){
    if(plan.id!==summary.id)throw Error("Belge değişmiş");
    const spoken=new Map();
    for(const {items} of plan.groups)for(const item of items){
      const {src,offset,text}=item;
      const source=plan.contexts[src].text;
      const spans=spoken.get(src)||[];
      const prev=spans.at(-1);
      if(prev && offset>=prev.end && !source.slice(prev.end,offset).trim())prev.end=offset+text.length;
      else spans.push({start:offset,end:offset+text.length});
      spoken.set(src,spans);
    }
    const result=[];
    for(const block of summary.coverage.blocks){
      if(block.kind!=="body")continue;
      for(const point of block.points||[]){
        if(point.comparison)continue; // Cross-source notes are not verbatim quotes.
        const {extract:src,text,offset}=point;
        if(!summary.paras[src]?.length)continue;
        const source=plan.contexts[src]?.text;
        const start=offset??source?.indexOf(text);
        if(start>=0 && source?.slice(start,start+text.length)===text &&
            spoken.get(src)?.some(span=>span.start<=start && span.end>=start+text.length))continue;
        const t=summary.para_t0?.[src],end=summary.para_t0?.[src+1];
        const safe=point.status==="excerpt" && !point.contextOnly && Number.isFinite(t) &&
          Number.isFinite(end) && t>=0 && end>t+1 && end-t<=180;
        result.push({block,point,src,t:safe?t:null,end:safe?end:null,
          number:numeric.test(text),condition:contrast.test(text)});
      }
    }
    return result;
  }
  return {missing};
})();
if(typeof module!=="undefined")module.exports=Extras;
