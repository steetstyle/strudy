import {useEffect,useMemo,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {A2uiSurface,MessageProcessor,DecisionFlow} from '@kit/a2ui/web'
import {ArrowLeft,ArrowUpRight,Download,Film,Image,LoaderCircle,AudioLines} from 'lucide-react'
import {clock,modes,storySurface,quizSurface,questions,type Mode,type Story} from './story'
import {get,set} from './actions'
import {InspectionPanel,type Inspection} from './review'

const params=new URLSearchParams(location.search)
const source={id:params.get('id'),edition:params.get('edition')||'topics'}
const listen='listen.html?'+new URLSearchParams({id:source.id??'',edition:source.edition})
type Part={label:string;start:number;end:number}
type Catalog={parts:Part[];fingerprint:string;title:string;model:string;kind:string}
async function request(action:string,details:object={}){
 const response=await fetch('/api/studio/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-Strudy':'studio'},
  body:JSON.stringify({...source,...details})})
 if(!response.headers.get('content-type')?.includes('application/json'))throw Error('Studio is unavailable. Restart reader/serve.py.')
 const result=await response.json()
 if(!response.ok)throw Error(result.error)
 return result
}

type Run=(action:string,mode:Mode,index:number)=>void
function Controls({story,selected,run}:{story?:Story;selected:Mode;run:Run}){
 const handler=useRef(run)
 handler.current=run
 const processor=useMemo(()=>{
  const engine=new MessageProcessor({locale:'en-US',onMessage:m=>{
    if('error' in m){console.error(m.error);return}
    if(!('action' in m))return
    const {name,context}=m.action
    const style=modes.find(mode=>mode===context.mode)
    if(style)handler.current(name,style,Number(context.index))
  }})
  engine.process(storySurface(story,selected))
  return engine
 },[story,selected])
 return <>
    <A2uiSurface processor={processor} surfaceId="story"/>
    {params.get('decisions')==='1'&&<details className="explain"><summary>Decision flow</summary>
     <DecisionFlow processor={processor} surfaceId="story" locale="en-US"/>
    </details>}
 </>
}

function Quiz({items,end}:{items:ReturnType<typeof questions>;end:()=>void}){
 const [step,advance]=useState(0)
 const question=items[step]
 const processor=useMemo(()=>{
   const last=step===items.length-1
   const engine=new MessageProcessor({locale:'en-US',onMessage:m=>{
     if(!('action' in m))return
     if(m.action.name==='guess'){
       engine.process({version:'1.0',updateDataModel:{surfaceId:'quiz',path:'/guess',value:m.action.context.index}})
     }else if(m.action.name==='next'&&engine.decisions('quiz')?.get('right')){
       if(last)end()
       else advance(step+1)
     }
   }})
   engine.process(quizSurface(question,last))
   return engine
 },[step,items,question,end])
 return <section className="quiz">
   <h2>Find the missing concept · {step+1}/{items.length}</h2>
   <blockquote lang="en">{question.prompt}</blockquote>
   <A2uiSurface key={step} processor={processor} surfaceId="quiz"/>
   <button className="exitQuiz" onClick={end}>Back to studio</button>
 </section>
}
const layoutKey=(catalog:Catalog,n:number)=>'strudy:layout:'+catalog.fingerprint+':'+n
function Studio(){
 const [catalog,load]=useState<Catalog>()
 const [part,choose]=useState(0)
 const [story,show]=useState<Story>()
 const [selected,setMode]=useState<Mode>('auto')
 const [video,watch]=useState(false)
 const [index,focus]=useState(0)
 const [busy,status]=useState('Loading passages…')
 const [error,fail]=useState('')
 const [quiz,practice]=useState(false)
 const items=useMemo(()=>story?questions(story):[],[story])
 const movie=useRef<HTMLVideoElement>(null)
 const stage=useRef<HTMLElement>(null)
 const pending=useRef<number|null>(null)
 const segment=catalog?.parts[part]
 function reveal(){
   if(stage.current)stage.current.scrollIntoView({block:matchMedia('(max-width:47.99rem)').matches?'start':'nearest'})
 }
 function jump(i:number){
   focus(i)
   if(!story?.video){reveal();return}
   const time=story.lines[i].start-story.lines[0].start
   if(!movie.current){pending.current=time;watch(true)}
   else{movie.current.currentTime=time;movie.current.play().catch(()=>{})}
   reveal()
 }
 async function selectItem(data:Catalog,n:number){
   const style=modes.find(m=>m===get<string>(layoutKey(data,n),''))??'auto'
   pending.current=null
   choose(n);show(undefined);focus(0);setMode(style);watch(false);fail('');status('Finding recording…')
   const url=new URL(location.href)
   url.searchParams.set('t',String(data.parts[n].start))
   history.replaceState(null,'',url)
   try{
     const existing=await request('inspect',{fingerprint:data.fingerprint,part:n,style})
     if(existing.image)show(existing)
   }catch(e){fail((e as Error).message)}finally{status('')}
 }
 useEffect(()=>{
  request('catalog').then((c:Catalog)=>{
    const t=Number(params.get('t'))||0
    const n=Math.max(0,c.parts.filter(p=>p.start<=t+.002).length-1)
    load(c)
    return selectItem(c,n)
  }).catch(e=>{fail(e.message);status('')})
 },[])
 const run:Run=async(action,mode,i)=>{
   if(busy||!catalog)return
   if(action==='seek'&&story?.scenes[i])return jump(i)
   if(action==='watch'&&story?.video)return jump(0)
   if(action!=='draw'&&action!=='video')return
   status(action==='draw'?'Drawing concepts…':'Syncing scenes to speech…')
   movie.current?.pause()
   fail('')
   try{
     const data=await request(action,{part,style:mode,fingerprint:catalog.fingerprint})
     set(layoutKey(catalog,part),mode)
     setMode(mode);show(data);watch(action==='video');focus(0)
     requestAnimationFrame(reveal)
   }catch(e){fail((e as Error).message)}finally{status('')}
 }
 const line=story?.lines[index]
 const download=video?story?.video:story?.image
 return <>
 <header className="mast"><div className="wrap">
  <a className="wordmark" href="library.html"><img src="brand.svg" alt=""/>Strudy</a>
  <a className="health" href={listen+'&t='+(line?.start??segment?.start??0)}><ArrowLeft/>Back to audio</a>
 </div></header>
 <main className="atelier wrap">
  {quiz?<Quiz items={items} end={()=>practice(false)}/>:<>
  <section className="setup">
   <h1>Visual studio</h1>
   {catalog&&segment&&<>
    <p lang="en">{catalog.title}</p>
    {catalog.kind==='paper'&&<a className="startQuiz" href={'studio.html?lesson=1&edition=topics&id='+encodeURIComponent(source.id??'')}><Film/>Watch the full lesson</a>}
    <label>Choose a passage
     <select disabled={!!busy} value={part} onChange={e=>selectItem(catalog,Number(e.target.value))}>
      {catalog.parts.map((p,i)=><option value={i} key={i}>{i+1}. {p.label} · {Math.ceil(p.end-p.start)} s</option>)}
     </select>
    </label>
    <div className="time"><AudioLines/>{clock(segment.start)} – {clock(segment.end)}<span>{catalog.model} · Local</span></div>
    {!story&&<p>Draw the concepts, then animate them to the narration.</p>}
    <fieldset disabled={!!busy} inert={!!busy} className="studioControls">
     <Controls run={run} selected={selected} story={story}/>
    </fieldset>
    {!!items.length&&<button className="startQuiz" disabled={!!busy} onClick={()=>{practice(true);window.scrollTo(0,0)}}>Quick quiz · {items.length} questions</button>}
   </>}
   {busy&&<p role="status"><LoaderCircle className="animate-spin"/>{busy}</p>}
   {error&&<p role="alert">{error}</p>}
  </section>
  <section className="canvas" ref={stage} aria-label="Generated media">
   {story&&segment&&line?<>
    <div className="formats">
     <button aria-pressed={!video} onClick={()=>watch(false)}><Image/>{story.layout==='orbit'?'Map':'Flow'}</button>
     {story.video&&<button aria-pressed={video} onClick={()=>watch(true)}><Film/>Video</button>}
     {download&&<a href={download} download={source.id+'-'+(part+1)+'-'+story.layout+(video?'.mp4':'.png')}><Download/>{video?'MP4':'PNG'}</a>}
    </div>
    {video&&story.video?<video controls playsInline preload="metadata" key={story.video} src={story.video} ref={movie}
      aria-label="Narrated concept video" onLoadedMetadata={e=>{
       const el=e.currentTarget
       if(pending.current!==null){el.currentTime=pending.current;pending.current=null;el.play().catch(()=>{})}
       reveal()
      }} onTimeUpdate={e=>focus(Math.max(0,story.lines.filter(row=>row.start<=segment.start+e.currentTarget.currentTime+.002).length-1))}/>
      :<img className="plate" alt={story.scenes.map(s=>s.phrase).join(', ')} src={story.image}/>}
    <div className="citation">
     <a href={listen+'&t='+line.start+'&play=1'}>{clock(line.start)} · Listen to source <ArrowUpRight/></a>
     <blockquote lang="en">{line.text}</blockquote>
     {story.scenes[index].fallback&&<small>The suggested label was missing from the source. Showing the recorded wording.</small>}
    </div>
   </>:<div className="blankPlate" aria-hidden="true">
     <svg viewBox="0 0 320 200">
      {[0,60,120,180,240,300].map((angle,i)=><g key={angle} transform={'rotate('+angle+' 160 100)'}>
        <ellipse cx="160" cy="100" rx="121" ry="43" stroke="currentColor" opacity=".4" fill="none" transform="rotate(25 160 100)"/>
        <path d="M160 100h84" stroke="currentColor"/><circle cx="244" cy="100" r={7+i*1.7} fill="currentColor"/>
      </g>)}<circle cx="160" cy="100" r="30" fill="var(--cover-ink)"/>
     </svg>
    </div>}
  </section>
  </>}
 </main></>
}
type Lesson={
 review?:Inspection
 motion?:{video:string;poster:string;frames:number}
 priorMotion?:{video:string;poster:string;frames:number;scenes:number[];initial:number;confirmed:number}
 motionReview?:{judge:string;rows:{scene:number;time:number;style:string;verdict:string}[]}
 title:string;video:string;poster:string;captions:string;duration:number;model:string;
 sections:{label:string;start:number;question:string;route:{index:number;label:string}[]}[];
 rows:{start:number;end:number;text:string;page:number;src:number;section:number;emphasis:[number,number][]}[];
 audit:{sentences:number;cues:number;avError:number}
}
function Route({lesson,part,seek}:{lesson:Lesson;part:number;seek:(t:number)=>void}){
 const move=useRef(seek)
 move.current=seek
 const engine=useMemo(()=>{
   const surfaceId='route'
   const route=lesson.sections[part].route
   const ui=new MessageProcessor({locale:'en-US',onMessage:message=>{
      if(!('action' in message)||message.action.name!=='jump')return
      const point=route.find(p=>p.index===message.action.context.index)
      if(point)move.current(lesson.rows[point.index].start)
   }})
   const components:Record<string,unknown>[]=[]
   const children:string[]=[]
   for(const {index,label} of route){
     const row=lesson.rows[index]
     const id='point'+index
     const span=row.emphasis[0]
     const words=row.text.split(/\s+/)
     const key=span?words.slice(span[0],Math.min(span[0]+6,span[1])).join(' '):words.slice(0,5).join(' ')+'…'
     children.push(id)
     components.push({id,component:'Button',child:id+'Text',icon:'play',variant:'secondary',
       action:{event:{name:'jump',context:{index}}}},
       {id:id+'Text',component:'Text',text:clock(row.start)+' · '+label+' · '+key})
   }
   components.unshift({id:'root',component:'Column',gap:'sm',children})
   ui.process({version:'1.0',createSurface:{surfaceId,catalogId:'urn:kit:a2ui:catalog:v1',components,dataModel:{}}})
   return ui
 },[part,lesson])
 return <details className="studioControls explain">
   <summary>Section guide · {lesson.sections[part].route.length} stops</summary>
   <p>{lesson.sections[part].question}</p>
   <A2uiSurface processor={engine} surfaceId="route" key={part}/>
 </details>
}
function Screening(){
 const [lesson,ready]=useState<Lesson>()
 const [progress,update]=useState('Opening lesson…')
 const [error,fail]=useState('')
 const [index,select]=useState(0)
 const [quiz,practice]=useState(false)
 const player=useRef<HTMLVideoElement>(null)
 const [inspecting,inspect]=useState(params.get('review')==='1')
 type Cut='animated'|'revised'|'original'|'prior'
 const [cut,compare]=useState<Cut>(()=>params.get('review')==='1'||window.matchMedia('(prefers-reduced-motion: reduce)').matches?'revised':'animated')
 const [hold,holdScene]=useState(false)
 const resumePlay=useRef(false)
 const stoppedAt=useRef(-1)
 const cinema=useRef<HTMLElement>(null)
 const timer=useRef<number|undefined>(undefined)
 const time=useRef(Math.max(0,Number(params.get('t'))||0))
 async function check(start=false){
   fail('')
   try{
    const result=await request(start?'produce':'lesson')
    if(result.lesson){ready(result.lesson);update('');if(result.failed)fail('Local review failed. Showing the previous version.');return}
    update(result.progress||'')
    if(result.failed)fail('Lesson generation failed. Check Ollama, the model, FFmpeg and free disk space.')
    if(result.progress)timer.current=window.setTimeout(()=>check(),2200)
   }catch(e){fail((e as Error).message);update('')}
 }
 useEffect(()=>{check();return ()=>clearTimeout(timer.current)},[])
 const row=lesson?.rows[index]
 const part=row?.section??0
 const section=lesson?.sections[part]
 const quizItems=useMemo(()=>{
    if(!lesson)return []
    const lines=lesson.rows.filter(r=>r.section===part&&r.emphasis.length)
    const scenes=lines.map(l=>{
      const [a,b]=l.emphasis[0]
      return {phrase:l.text.split(/\s+/).slice(a,b).join(' '),icon:'',fallback:false}
    })
    return questions({lines,scenes,layout:'',style:'',image:'',video:null})
 },[lesson,part])
 function tick(t:number){
    time.current=t
    select(Math.max(0,(lesson?.rows.filter(r=>r.start<=t+.002).length??1)-1))
 }
 function seek(t:number){
   if(!player.current)return
   stoppedAt.current=-1
   player.current.currentTime=t
   tick(t)
 }
 const review=lesson?.review
 const selected=cut==='animated'&&!lesson?.motion?'revised':cut
 const before=selected==='original'
 const comparing=selected==='prior'
 const animated=selected==='animated'||comparing
 const prior=lesson?.priorMotion
 const media=comparing?prior:selected==='animated'?lesson?.motion:lesson
 const movie=before&&review?review.original:media?.video
 const motionReport=animated?lesson?.motionReview:undefined
 const flagged=motionReport?.rows.filter(r=>r.verdict!=='consistent')??[]
 function switchCut(next:Cut){
   if(selected===next||!player.current)return
   time.current=player.current.currentTime
   resumePlay.current=!player.current.paused
   player.current.pause()
   compare(next)
 }
 function locateScene(i:number,cue?:number){
   if(!lesson||!player.current)return
   player.current.pause()
   seek(cue===undefined?lesson.rows[i].start+.035:Math.max(lesson.rows[i].start,cue+.01))
   cinema.current?.scrollIntoView({block:'nearest'})
 }
 function follow(el:HTMLVideoElement){
   if(el!==player.current)return
   if(hold&&row&&!el.seeking&&!el.paused&&el.currentTime>=row.end&&el.currentTime<row.end+.42){
     el.pause()
     seek(Math.max(row.start,row.end-.04))
     stoppedAt.current=index
   }else tick(el.currentTime)
 }
 const doc=encodeURIComponent(source.id??'')
 const detail='studio.html?id='+doc+'&edition=topics&t='+(row?.start??0)
 return <>
  <header className="mast"><div className="wrap">
    <a className="wordmark" href="library.html"><img src="brand.svg" alt=""/>Strudy</a>
    <a className="health" href={detail}><ArrowLeft/>Passage studio</a>
  </div></header>
  <main className="wrap screening">
    {!lesson||!row||!section?<section className="setup">
      <h1>Video lesson</h1>
      {progress?<p role="status"><LoaderCircle className="animate-spin"/>{progress}</p>:<>
       <p>The local model turns the extended summary into scenes. This can take several minutes.</p>
       {error&&<p role="alert">{error}</p>}
       <button className="startQuiz" onClick={()=>{update('Starting…');check(true)}}>Create video lesson</button>
      </>}
    </section>:quiz?<Quiz items={quizItems} end={()=>practice(false)}/>:<>
     <section className="cinema" ref={cinema}>
      {review&&<div className="cutBar">
       <div className="reviewTabs" aria-label="Video version">
        {lesson.motion&&<button aria-pressed={animated} onClick={()=>{inspect(false);switchCut('animated')}}>{comparing?'Earlier animation':'Animated'}</button>}
        <button aria-pressed={selected==='revised'} onClick={()=>switchCut('revised')}>Revised</button>
        <button aria-pressed={before} onClick={()=>switchCut('original')}>Original</button>
       </div>
       <button className="reviewLink" aria-pressed={inspecting} onClick={()=>{if(animated)switchCut('revised');inspect(!inspecting)}}>
         {inspecting?'Back to lesson':animated?'Still review':'Review'}{!inspecting&&review.pending>0&&<span>{review.pending}</span>}
       </button>
      </div>}
      <video key={selected} controls playsInline preload="metadata" poster={before?undefined:media?.poster} src={movie} ref={player}
       aria-label="Narrated paper" onTimeUpdate={e=>follow(e.currentTarget)}
       onPlay={()=>{if(hold&&stoppedAt.current===index&&lesson.rows[index+1])seek(lesson.rows[index+1].start)}}
       onLoadedMetadata={e=>{
         if(time.current>0&&time.current<lesson.duration)seek(time.current)
         if(resumePlay.current){resumePlay.current=false;e.currentTarget.play().catch(()=>{})}
       }}>
       <track kind="captions" label="English" srcLang="en" src={lesson.captions}/>
      </video>
      <div className="sceneRail" aria-label="Scene progress">
       <span>{index+1} / {lesson.rows.length}</span>
       <progress value={index+1} max={lesson.rows.length}/>
       <button aria-pressed={hold} onClick={()=>holdScene(!hold)}>Pause after sentence</button>
      </div>
      <div className="stepper">
       <button className="startQuiz" disabled={!index} onClick={()=>seek(lesson.rows[index-1].start+.035)}>← Previous</button>
       <button className="startQuiz" onClick={()=>{seek(row.start);player.current?.play().catch(()=>{})}}>Replay</button>
       <button className="startQuiz" disabled={index===lesson.rows.length-1} onClick={()=>seek(lesson.rows[index+1].start+.035)}>Next →</button>
      </div>
     </section>
     <section className="setup">
      {review&&inspecting?<InspectionPanel review={review} rows={lesson.rows} at={index} jump={locateScene} original={before}/>:<>
      <h1 lang="en">{lesson.title}</h1>
      {!review&&<button className="startQuiz" onClick={()=>{ready(undefined);update('Starting review…');check(true)}}>Review audio and visuals</button>}
      {error&&<p role="alert">{error}</p>}
      <div className="time"><Film/>{clock(lesson.duration)} · {lesson.sections.length} sections<span>Local</span></div>
      {motionReport&&<details className="motionReport">
       <summary>Motion review · {flagged.length} flagged in {motionReport.rows.length} checks</summary>
       {prior&&<>
         <p>{prior.scenes.length} animations revised · {prior.confirmed} confirmed on replay. The local model compared the speech with a different sentence in both orders.</p>
         <div className="reviewTabs" aria-label="Compare animations">
          <button aria-pressed={comparing} onClick={()=>switchCut('prior')}>Before repair</button>
          <button aria-pressed={!comparing} onClick={()=>switchCut('animated')}>After repair</button>
         </div>
         <label>Revised scenes<select value={prior.scenes.includes(index+1)?index+1:''} onChange={e=>{if(e.target.value)locateScene(Number(e.target.value)-1)}}>
           <option value="">Jump to a repair</option>
           {prior.scenes.map(n=><option key={n} value={n}>{clock(lesson.rows[n-1].start)} · Scene {n}</option>)}
         </select></label>
       </>}
       <p>{motionReport.judge} compared three frames with the speech in each sampled scene. Flags refer to the latest cut.</p>
       {flagged.map(r=><button className="startQuiz" key={r.scene} onClick={()=>locateScene(r.scene-1,Math.max(lesson.rows[r.scene-1].start,r.time-.55))}>
        {clock(r.time)} · Scene {r.scene} · {r.verdict}
       </button>)}
      </details>}
      <label>Jump to section<select value={part} onChange={e=>seek(lesson.sections[Number(e.target.value)].start)}>
       {lesson.sections.map((s,i)=><option value={i} key={i}>{clock(s.start)} · {s.label}</option>)}
      </select></label>
      <div className="citation">
        <a href={'./?local=1&full=1&id='+doc+'&src='+row.src}>Open source · p. {row.page}<ArrowUpRight/></a>
       <blockquote lang="en">{row.text.split(/\s+/).map((w,i)=><span key={i} data-focus={row.emphasis.some(([a,b])=>a<=i&&i<b)}>{w+' '}</span>)}</blockquote>
      </div>
      {section.route?.length>0&&<Route lesson={lesson} part={part} seek={t=>{
        seek(t);player.current?.scrollIntoView({block:'nearest'});player.current?.play().catch(()=>{})
      }}/>}
      {!!quizItems.length&&<button className="startQuiz" onClick={()=>{practice(true);window.scrollTo(0,0)}}>Practice this section · {quizItems.length} questions</button>}
      <a className="startQuiz" href={detail}>Map this passage <ArrowUpRight/></a>
      <div className="formats">
       <a href={movie} download><Download/> MP4</a>
       <a href={lesson.captions} download><Download/> Captions</a>
      </div>
      <details><summary>Production details</summary>
       <p>{lesson.model} · {lesson.rows.length} sentences from the extended summary and {animated?(comparing?prior?.frames:lesson.motion?.frames)+' frames':lesson.audit.cues+' visual cues'}. English narration with optional captions.</p>
      </details>
      </>}
     </section>
    </>}
  </main></>
}
createRoot(document.getElementById('root')!).render(params.get('lesson')==='1'?<Screening/>:<Studio/>)
