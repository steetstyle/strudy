// reader/ui/src/story.ts ile aynı: model yalnızca etiket önerir, bileşen veya bağlantı üretmez.
export type Scene={phrase:string;icon:string;fallback:boolean}
export type Story={image:string;video:string|null;scenes:Scene[];layout:string;style:string;lines:{start:number;text:string;src:number}[]}
export const modes=['auto','orbit','sequence'] as const
export type Mode=typeof modes[number]
export const clock=(t:number)=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0')

// Cloze questions use only verified spans, with no generated "facts" as distractors.
export function questions(story:Story){
  const phrases=story.scenes.map(s=>s.phrase)
  return phrases.flatMap((answer,i)=>{
    const text=story.lines[i].text
    const others=phrases.filter(label=>!text.toLowerCase().includes(label.toLowerCase()))
    if(!others.length||!text.includes(answer)||text===answer)return []
    const options=[answer,...new Set(others)].slice(0,3).sort((a,b)=>a.localeCompare(b))
    return [{prompt:text.replaceAll(answer,'_____'),options,correct:options.indexOf(answer),i}]
  })
}
export function quizSurface(q:ReturnType<typeof questions>[number],last:boolean){
  const components:Record<string,unknown>[]=[]
  const children=['rules']
  const choose=(id:string,label:string,name:string,index:number)=>{
    components.push({id,component:'Button',variant:name==='next'?'primary':'secondary',
      child:id+'Label',action:{event:{name,context:{index}}}},
      {id:id+'Label',component:'Text',text:label})
  }
  q.options.forEach((text,i)=>{children.push('opt'+i);choose('opt'+i,text,'guess',i)})
  const decisions={right:{expression:'guess = '+q.correct},retry:{expression:'guess >= 0 and guess != '+q.correct}}
  for(const [id,when] of [['hint','retry'],['success','right'],['continue','right']]){
    children.push(id+'If')
    components.push({id:id+'If',component:'Show',when:{'@call':'decide',args:{name:when}},child:id})
  }
  components.push({id:'hint',component:'Text',text:'That concept belongs to a different sentence. Try again.'},
    {id:'success',component:'Text',text:'Correct · '+q.options[q.correct]})
  choose('continue',last?'Finish practice':'Next sentence','next',q.i)
  components.unshift({id:'root',component:'Column',gap:'sm',children},
    {id:'rules',component:'Decisions',graph:{inputs:{guess:{type:'number',source:'/guess'}},decisions}})
  return {version:'1.0',createSurface:{surfaceId:'quiz',catalogId:'urn:kit:a2ui:catalog:v1',components,dataModel:{guess:-1}}}
}

// The model supplies labels, never executable components or destination URLs.
export function storySurface(story?:Story,selected:Mode='auto'){
  const components:Record<string,unknown>[]=[]
  const children=['rules','options']
  const decide=(name:string)=>({'@call':'decide',args:{name}})
  const inputs={choice:{type:'list',source:'/choice'},hasPoster:{type:'boolean',source:'/hasPoster'},
    hasVideo:{type:'boolean',source:'/hasVideo'},rendered:{type:'string',source:'/rendered'},preferred:{type:'string',source:'/preferred'}}
  const decisions={
    mode:{expression:'if count(choice) = 0 then "auto" else choice[1]'},
    layout:{expression:'if mode = "auto" then preferred else mode'},
    matching:{expression:'hasPoster and layout = rendered'},
    draw:{expression:'not(matching)'},
    animate:{expression:'matching and not(hasVideo)'},
    preview:{expression:'matching and hasVideo'}
  }
  const button=(id:string,label:string,when:string,name:string,index=-1)=>{
    children.push(id+'If')
    components.push({id:id+'If',component:'Show',when:decide(when),child:id},
      {id,component:'Button',variant:name==='seek'?'secondary':'primary',icon:name==='draw'?'visibility':'play',
        child:id+'Label',action:{event:{name,context:{mode:decide('mode'),index}}}},
      {id:id+'Label',component:'Text',text:label})
  }
  button('paint','Draw diagram','draw','draw')
  button('movie','Create narrated video','animate','video')
  button('watch','Videoyu izle','preview','watch')
  if(story){
    children.push('linksIf')
    components.push({id:'linksIf',component:'Show',when:decide('matching'),child:'links'},
     {id:'links',component:'Text',text:story.video?'Jump to concept':'Show source sentence'})
    story.scenes.forEach((s,i)=>button('term'+i,clock(story.lines[i].start-story.lines[0].start)+'  ·  '+s.phrase,'matching','seek',i))
  }
  components.unshift({id:'root',component:'Column',gap:'sm',children},
    {id:'rules',component:'Decisions',graph:{inputs,decisions}},
    {id:'options',component:'ChoicePicker',displayStyle:'chips',variant:'singleSelection',
      label:'Diagram layout',options:modes.map((value,i)=>({value,label:['Auto','Map','Flow'][i]})),value:{'@path':'/choice'}})
  return {version:'1.0',createSurface:{surfaceId:'story',catalogId:'urn:kit:a2ui:catalog:v1',components,
    dataModel:{choice:[selected],hasPoster:!!story,hasVideo:!!story?.video,rendered:story?.layout??'',preferred:story?.style??''}}}
}
