import {test} from 'node:test'
import assert from 'node:assert/strict'
import {build} from 'esbuild'

const packed=await build({
  stdin:{contents:"export {entry,menu} from './src/actions';export * from './src/story';export {MessageProcessor} from '@kit/a2ui/core'",resolveDir:process.cwd()},
  tsconfig:'tsconfig.json',bundle:true,platform:'node',format:'esm',write:false
})
const {entry,menu,MessageProcessor,storySurface,questions,quizSurface}=await import('data:text/javascript;base64,'+Buffer.from(packed.outputFiles[0].contents).toString('base64'))
const mock=new Map()
const story={image:'a',style:'sequence',layout:'sequence',scenes:[{phrase:'One'},{phrase:'Two'}],lines:[{start:1,text:'One word.'},{start:3,text:'Two words.'}]}
function decisions(message){
  const errors=[]
  const processor=new MessageProcessor({onMessage:m=>errors.push(m)})
  processor.process(message)
  const surfaceId=message.createSurface.surfaceId
  assert.deepEqual(errors,[])
  const engine=processor.decisions(surfaceId)
  return {get:key=>engine.get(key),set:(path,value)=>processor.process({version:'1.0',updateDataModel:{surfaceId,path,value}})}
}
test('the studio offers the next available action for each layout',()=>{
  assert.equal(decisions(storySurface()).get('draw'),true)
  const graph=decisions(storySurface(story))
  assert.equal(graph.get('animate'),true)
  graph.set('/choice',['orbit'])
  assert.equal(graph.get('animate'),false)
  assert.equal(graph.get('draw'),true)
  assert.equal(decisions(storySurface({...story,video:'clip'})).get('preview'),true)
})
test('source cloze questions and retry state are driven by the same scenes',()=>{
  const [q]=questions(story)
  assert.equal(q.prompt,'_____ word.')
  assert.equal(questions({...story,scenes:story.scenes.slice(0,1)}).length,0)
  const graph=decisions(quizSurface(q,true))
  assert.equal(graph.get('retry'),false)
  graph.set('/guess',1-q.correct)
  assert.equal(graph.get('retry'),true)
  graph.set('/guess',q.correct)
  assert.equal(graph.get('right'),true)
})
test('whole-book progress opens the corresponding local chapter',()=>{
  mock.set('listen:pos:all','62')
  const whole={duration:150,fingerprint:'all',chapters:[{start:0,id:'ch01',content:2},{start:50,id:'ch02',content:51}]}
  const e=entry({whole},{id:'whole'},0,[])
  assert.equal(e.actions.find(a=>a.key==='studio').href,'studio.html?id=ch02&edition=topics&t=11')
  mock.clear()
})
globalThis.localStorage={getItem:key=>mock.get(key)??null}
const row={id:'a',title:'Title',kind:'paper'}
const make=(r=row)=>entry({
  topics:{a:{duration:1050,fingerprint:'long'}},listening:{a:{duration:600,fingerprint:'short'}},
  deep:{a:{duration:602,fingerprint:'deep',extra:1}}
},r,0,[])
function surface(item){
  const messages=[]
  const processor=new MessageProcessor({onMessage:m=>messages.push(m)})
  const surfaceId='editions'
  processor.process(menu(item))
  assert.deepEqual(messages,[])
  const engine=processor.decisions(surfaceId)
  assert.ok(engine)
  const update=(path,value)=>processor.process({version:'1.0',updateDataModel:{surfaceId,path,value}})
  return {get:name=>engine.get(name),update,messages,processor}
}
test('duration boundaries and tab changes update the A2UI graph',()=>{
  const {get,update,messages}=surface(make())
  assert.equal(get('suggested'),'topics')
  assert.equal(get('canResume'),false)
  update('/shortOnly',true)
  assert.equal(get('offer_quick'),true)
  assert.equal(get('offer_deep'),false)
  assert.equal(get('suggested'),'quick')
  update('/selection',['read'])
  assert.equal(get('offer_quick'),false)
  assert.equal(get('readMode'),true)
  update('/selection',[])
  assert.equal(get('listenMode'),true)
  assert.deepEqual(messages,[])
})
test('resume targets the last valid edition and emits only an action ID',()=>{
  mock.set('listen:pos:deep','77')
  mock.set('listen:time:pos:deep','2')
  mock.set('listen:pos:short','42')
  mock.set('listen:time:pos:short','1')
  const e=make()
  assert.equal(e.at,77)
  assert.ok(e.url.endsWith('edition=deep'))
  const {processor,get,messages,update}=surface(e)
  assert.equal(get('canResume'),true)
  const view=processor.getSurface('editions')
  processor.dispatch('editions','resume',view.components.get('resume').action)
  assert.deepEqual(messages[0].action.context,{key:'deep'})
  update('/shortOnly',true)
  assert.equal(get('canResume'),false)
  mock.clear()
})
test('an empty catalogue of narrations offers reading without phantom recordings',()=>{
  const e=entry({topics:{},listening:{},deep:{}},row,0,[])
  assert.ok(e.actions.every(a=>a.group==='read'))
  assert.equal(surface(e).get('readMode'),true)
})
test('no match and unavailable video do not produce unusable links',()=>{
  const e=entry({topics:{a:{duration:890}},listening:{},deep:{}},{...row,audio:'file',seconds:1100},0,[])
  const {get,update}=surface(e)
  assert.ok(!e.actions.some(a=>a.key==='movie'))
  assert.ok(e.actions.some(a=>a.key==='lesson'))
  update('/shortOnly',true)
  assert.equal(get('noMatch'),true)
  assert.equal(get('suggested'),'')
})
