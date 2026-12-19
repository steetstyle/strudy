export type Media = {
  id:string; title:string; kind:'paper'|'book'; questions:number; manual:number;
  summaryAudio?:string; summarySeconds?:number; audio?:string; seconds?:number; video?:string; videoSeconds?:number
}
export type Track = {fingerprint?:string;duration:number;audio:string;words?:number;extra?:number}
export type Whole = Track & {title:string;id:string;chapters:{id:string;label:string;start:number;content:number}[]}
export type Library = {rows:Media[];whole?:Whole;topics:Record<string,Track>;listening:Record<string,Track>;deep:Record<string,Track>}
export type Choice = {key:string;group:'listen'|'read'|'video'|'studio';label:string;href:string;seconds?:number;inline?:boolean;download?:boolean}
export type Entry = {row:Media; track?:Track; url:string; actions:Choice[]; index:number; at:number; updated:number; saved:boolean}

export function duration(n=0){
  const minutes=Math.max(1,Math.floor(n/60))
  return n<60?Math.ceil(n)+' sn':(minutes>=60?Math.floor(minutes/60)+' sa ':'')+(minutes%60?minutes%60+' dk':'')
}
export function get<T>(key:string,fallback:T):T{
  try{return JSON.parse(localStorage.getItem(key)??'null')??fallback}catch{return fallback}
}
export function set(key:string,x:unknown){try{localStorage.setItem(key,JSON.stringify(x))}catch{}}
export function parts(title:string){
  const match=title.match(/^(.*) \((.+), (\d{4})\)$/)
  return match?[match[1],match[2]+' · '+match[3]]:[title,'']
}
export function entry(data:Library,r:Media,index:number,saved:string[]):Entry{
  const whole=r.id==='whole'?data.whole:undefined
  const id=encodeURIComponent(r.id)
  const base='listen.html?id='+id
  const read='./?local=1&id='+id
  const actions:Choice[]=[]
  const add=(key:string,group:Choice['group'],label:string,href:string,more:Partial<Choice>={})=>actions.push({key,group,label,href,...more})
  let track:Track|undefined
  let url=read,at=0,updated=0
  const register=(key:string,label:string,t:Track|undefined,link:string)=>{
    if(!t)return
    const fp=t.fingerprint
    const pos=fp?get('listen:pos:'+fp,0):0,time=fp?get('listen:time:pos:'+fp,0):0
    const valid=Number.isFinite(pos)&&pos>0&&pos<t.duration-1
    if(!track||(valid&&time>updated)){
      track=t;url=link;at=valid?pos:0;updated=valid?time:0
    }
    add(key,'listen',label+' · '+duration(t.duration),link,{seconds:t.duration})
  }
  if(whole){
    register('topics','Kapsamlı özet',whole,base)
    add('download','listen','Ses dosyasını indir','../../output/updated/'+whole.audio,{download:true})
    add('text','read','Özeti aç',base)
  }else{
    register('topics','Kapsamlı özet',data.topics[r.id],base+'&edition=topics')
    register('quick','Akıcı dinle',data.listening[r.id],base)
    if(data.deep[r.id]?.extra)register('deep','Derin dinle',data.deep[r.id],base+'&edition=deep')
    if(r.summaryAudio)add('brief','listen','Kısa ses · '+duration(r.summarySeconds),'../../output/'+r.summaryAudio,{inline:true,seconds:r.summarySeconds})
    if(r.audio)add('full','listen','Tam ses · '+duration(r.seconds),'../../output/'+r.audio,{inline:true,seconds:r.seconds})
    add('detail','read','Geniş özet',read+'&notes=detail')
    add('short','read','Kısa özet',read+'&notes=short')
    add('document','read','Tam metin ve PDF',read+'&full=1')
    if(data.topics[r.id]&&r.kind==='paper')add('lesson','video','Makaleyi görsel anlatımla izle','studio.html?id='+id+'&edition=topics&lesson=1')
    if(r.video)add('movie','video','Tam metin videosu · '+duration(r.videoSeconds),'../../output/'+r.video)
  }
  if(track){
    const chapter=whole?.chapters.filter(c=>c.start<=at).at(-1)
    const edition=whole||url.includes('edition=topics')?'topics':url.includes('edition=deep')?'deep':'listen'
    if(!whole||chapter?.id){
      const doc=chapter?.id?encodeURIComponent(chapter.id):id
      add('studio','studio','Görsel stüdyoyu aç','studio.html?id='+doc+'&edition='+edition+'&t='+Math.max(0,at-(chapter?.content??0)))
    }
  }
  return {row:r,index,track,url,at,updated,actions,saved:saved.includes(r.id)}
}

// Only the local catalogue supplies URLs. The graph selects an allowlisted action ID.
export function menu(entry:Entry){
  const {actions,at,url}=entry
  const current=actions.find(a=>a.href===url)?.key??''
  const groups=Array.from(new Set(actions.map(a=>a.group)))
  const labels={listen:'Dinle',read:'Oku',video:'Video',studio:'Üret'}
  const surfaceId='editions'
  const inputs:Record<string,object>={
    selection:{type:'list',source:'/selection'},
    progress:{type:'number',source:'/progress'},
    lastEdition:{type:'string',source:'/lastEdition'}
  }
  const decisions:Record<string,object>={}
  const model:Record<string,unknown>={selection:[groups[0]],progress:at,lastEdition:current}
  const components:Record<string,unknown>[]=[]
  const children=['rules','tabs']
  const decide=(name:string)=>({'@call':'decide',args:{name}})
  for(const group of groups){
    decisions[group+'Mode']={expression:'if count(selection) = 0 then '+String(group===groups[0])+' else selection[1] = "'+group+'"'}
  }
  const order=actions.filter(a=>a.group==='listen'&&!a.download)
  const fields=order.map(a=>'fits_'+a.key)
  inputs.shortOnly={type:'boolean',source:'/shortOnly',default:false}
  model.shortOnly=false
  order.forEach((a,i)=>{
    const field='seconds_'+a.key
    inputs[field]={type:'number',source:'/'+field}
    model[field]=a.seconds??-1
    decisions[fields[i]]={expression:'shortOnly = false or ('+field+' > 0 and '+field+' <= 600)'}
    decisions['offer_'+a.key]={expression:'listenMode and '+fields[i]}
  })
  if(order.length){
    const rules=order.flatMap((a,i)=>[
      {when:['> 0','"'+a.key+'"',...fields.map((_,j)=>i===j?'true':'-')],then:['"'+a.key+'"']}
    ])
    order.forEach((a,i)=>rules.push({when:['-','-',...fields.map((_,j)=>i===j?'true':'-')],then:['"'+a.key+'"']}))
    rules.push({when:['-','-',...fields.map(()=>'-')],then:['""']})
    decisions.suggested={table:{hitPolicy:'FIRST',inputs:['progress','lastEdition',...fields].map(expression=>({expression})),outputs:[{name:'format'}],rules}}
    decisions.canResume={expression:'listenMode and progress > 0 and suggested = lastEdition'}
    decisions.noMatch={expression:'listenMode and suggested = ""'}
    if(order.length>1){
      children.push('toggleIf','nothingIf')
      components.push({id:'toggleIf',component:'Show',when:decide('listenMode'),child:'toggle'},
        {id:'toggle',component:'Switch',label:'10 dakika veya daha kısa',value:{'@path':'/shortOnly'}},
        {id:'nothingIf',component:'Show',when:decide('noMatch'),child:'nothing'},
        {id:'nothing',component:'Text',text:'Bu süreye uyan kayıt yok. Tümünü görmek için süre filtresini kapat.'})
    }
    children.push('resumeIf')
    components.push({id:'resumeIf',component:'Show',when:decide('canResume'),child:'resume'},
      {id:'resume',component:'Button',variant:'primary',icon:'play',child:'resumeLabel',action:{event:{name:'open',context:{key:decide('suggested')}}}},
      {id:'resumeLabel',component:'Text',text:'Kaldığın yerden devam et'})
  }
  for(const a of actions){
    const id='link_'+a.key
    children.push(id+'If')
    const visible=a.group==='listen'&&!a.download?'offer_'+a.key:a.group+'Mode'
    components.push({id:id+'If',component:'Show',when:decide(visible),child:id},
      {id,component:'Button',variant:'secondary',icon:a.download?'download':a.group==='listen'?'play':a.group==='video'?'visibility':'arrowForward',
        child:id+'Label',action:{event:{name:'open',context:{key:a.key}}}},
      {id:id+'Label',component:'Text',text:a.label})
  }
  components.unshift({id:'root',component:'Column',gap:'sm',children},
    {id:'rules',component:'Decisions',graph:{inputs,decisions}},
    {id:'tabs',component:'ChoicePicker',displayStyle:'chips',variant:'singleSelection',
      label:'Seçenekler',options:groups.map(value=>({value,label:labels[value]})),value:{'@path':'/selection'}})
  return {version:'1.0',createSurface:{surfaceId,catalogId:'urn:kit:a2ui:catalog:v1',components,dataModel:model}}
}
