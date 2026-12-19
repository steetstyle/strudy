import {useState} from 'react'
import {ScanEye, ChevronRight, CircleAlert, Layers} from 'lucide-react'
import {clock} from './story'

export type Rating={flags:string[];frames:number;verdict:string;recall:number;cue:number}
export type Inspection={model:string;original:string;frames:number;changed:number;pending:number;initialFrames:number;
  secondPass?:{accepted:boolean;priorPending:number;candidatePending:number}
  rows:{changed:boolean;before:Rating;intermediate?:Rating;after:Rating}[]}
const labels:Record<string,string>={
 layout:'Layout may not fit the claim',symbol:'Visual cue may not match the concept',
 excerpt:'Disconnected labels',weak_link:'Weak link to narration',
 neighbor:'Closer to another sentence',fragment:'Fragmented explanation',
 off_topic:'Possible topic mismatch',unreadable:'Unreadable visual',missing_relation:'Unclear relationship',
 missing_words:'Missing key terms',timing:'Timing mismatch',audio:'Check audio',blank:'Low contrast'
}
const reason=(codes:string[])=>codes.map(c=>labels[c]||c).join(' · ')
type Line={start:number;text:string;page:number}
export function InspectionPanel({review,rows,at,jump,original}:{review:Inspection;rows:Line[];at:number;jump:(i:number,time?:number)=>void;original:boolean}){
 const [mode,filter]=useState(review.pending?'pending':'changed')
 const line=review.rows[at]
 const selected=original?line.before:line.after
 const items=review.rows.map((r,i)=>({...r,i})).filter(r=>mode==='all'||(mode==='changed'?r.changed:r.after.flags.length>0))
 return <section className="inspection">
   <div className="reviewStats">
    <div><ScanEye/><b>{rows.length}</b><span>Scenes</span></div>
    <div><Layers/><b>{review.changed}</b><span>Redrawn</span></div>
    <div><CircleAlert/><b>{review.pending}</b><span>Flagged</span></div>
   </div>
   <div className="reviewNote" aria-live="polite">
    <b>{clock(rows[at].start)} · Scene {at+1} · {line.changed?'Redrawn':'Original retained'}</b>
    {!!line.before.flags.length&&<p>Original · {reason(line.before.flags)}</p>}
    {!!line.intermediate?.flags.length&&<p>First edit · {reason(line.intermediate.flags)}</p>}
    <p>Revised · {line.after.flags.length?reason(line.after.flags):'No flags in the latest review.'}</p>
    <button className="frameJump" onClick={()=>jump(at,selected.cue)}>
      <ScanEye/>Inspect {original?'original':'revised'} frame at {clock(selected.cue)}
    </button>
    <p lang="en">{rows[at].text}</p>
   </div>
   <div className="reviewTabs" aria-label="Review filter">
    {([['pending','Flagged'],['changed','Redrawn'],['all','All']] as const).map(([id,title])=>
     <button key={id} aria-pressed={mode===id} onClick={()=>filter(id)}>{title}</button>)}
   </div>
   <div className="sceneList">
    {!items.length&&<p>No scenes match this filter.</p>}
    {items.map(r=><button key={r.i} aria-current={r.i===at} onClick={()=>jump(r.i)}>
     <time>{clock(rows[r.i].start)}</time>
     <span><b>{r.after.flags.length?reason(r.after.flags):r.changed?'Redrawn':'Reviewed'}</b>
      <small lang="en">{rows[r.i].text}</small></span>
     <ChevronRight/>
    </button>)}
   </div>
   <details><summary>How was this checked?</summary>
    {review.secondPass&&<p>The first edit left {review.secondPass.priorPending} flagged scenes.
     The second left {review.secondPass.candidatePending}. {review.secondPass.accepted?'The second edit was selected.':'The first edit was retained.'} A final check covered units and negative statements.</p>}
    <p>Wav2Vec2 transcribed the audio. CLIP and Windows OCR examined {review.frames} frames. {review.model} compared one key frame per scene with its transcript.</p>
    <p>MiniLM checked the layout and symbols against the wording. Flags guide human review. A matching transcript cannot prove that a diagram explains the claim.</p>
   </details>
 </section>
}
