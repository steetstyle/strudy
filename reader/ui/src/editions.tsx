import {useMemo,useRef} from 'react'
import {A2uiSurface,MessageProcessor,DecisionFlow} from '@kit/a2ui/web'
import {menu,type Entry,type Choice} from './actions'

export default function Editions({item,open}:{item:Entry;open:(action:Choice)=>void}){
  const onOpen=useRef(open)
  onOpen.current=open
  const processor=useMemo(()=>{
    const engine=new MessageProcessor({locale:'tr-TR',onMessage:message=>{
      if('error' in message){console.error(message.error);return}
      if(!('action' in message)||message.action.name!=='open')return
      const action=item.actions.find(a=>a.key===message.action.context.key)
      if(action)onOpen.current(action)
    }})
    engine.process(menu(item))
    return engine
  },[item])
  return <>
    <A2uiSurface processor={processor} surfaceId="editions"/>
    {new URLSearchParams(location.search).get('decisions')==='1'&&
      <details className="explain"><summary>Karar akışı</summary>
        <DecisionFlow processor={processor} surfaceId="editions" locale="tr-TR"/>
      </details>}
  </>
}
