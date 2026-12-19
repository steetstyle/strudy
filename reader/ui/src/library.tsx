import {lazy,Suspense,useEffect,useMemo,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Button} from '@kit/ui/components/button'
import {Input} from '@kit/ui/components/input'
import {Sheet,SheetContent,SheetDescription,SheetHeader,SheetTitle} from '@kit/ui/components/sheet'
import {ArrowDownToLine,AudioLines,Bookmark,BookOpen,ChevronRight,Ellipsis,Headphones,History,LibraryBig,ListFilter,Moon,Play,Search,Sun,X} from 'lucide-react'
import {duration,entry,get,parts,set,type Choice,type Entry,type Library,type Media} from './actions'
import {Cover} from './cover'
const Editions=lazy(()=>import('./editions'))
const output='../../output/updated/'
const pages=[['all','Kütüphane',LibraryBig],['recent','Geçmiş',History],['saved','Kaydedilenler',Bookmark]] as const
type Page=typeof pages[number][0]
function page():Page{return pages.find(p=>'#'+p[0]===location.hash)?.[0]??'all'}
const fold=(t:string)=>t.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replaceAll('ı','i')
async function load(name:string,required=false){
 const res=await fetch(output+name+'.json',{cache:'no-store'})
 if(!res.ok){if(required)throw Error('Kayıtlar yüklenemedi');return null}
 return res.json()
}
function useCatalogue(){
 const [data,update]=useState<Library>()
 const [status,queue]=useState('Yerel arşiv')
 const [error,fail]=useState(false)
 useEffect(()=>{
  let alive=true,busy=false,snapshot=''
  async function poll(){
   if((snapshot&&document.hidden)||busy)return
   busy=true
   try{
    const [rows,topics,listening,deep,whole,q]=await Promise.all(['media','topics','listening','deep','whole','local_status'].map(k=>load(k,k==='media')))
    if(!alive)return
    const signature=JSON.stringify([rows,topics,listening,deep,whole])
    if(snapshot!==signature){snapshot=signature; update({rows,topics:topics??{},listening:listening??{},deep:deep??{},whole})}
    const errors=Object.keys(q?.errors??{}).length
    queue(errors?errors+' dosya bekliyor':q?.phase==='Üretiliyor'?'Üretiliyor · '+q.current:
     q?.phase==='İzleniyor'&&Date.now()/1000-q.updated<150?'Yerel üretim açık':'Yerel arşiv')
    fail(false)
   }catch{if(alive)fail(true)}finally{busy=false}
  }
  poll()
  const timer=setInterval(poll,15000)
  document.addEventListener('visibilitychange',poll)
  return ()=>{alive=false;clearInterval(timer);document.removeEventListener('visibilitychange',poll)}
 },[])
 return {data,status,error}
}

function App(){
 const {data,status,error}=useCatalogue()
 const [tab,go]=useState<Page>(page)
 const [kind,filter]=useState('all')
 const [query,search]=useState('')
 const [sort,order]=useState('default')
 const [saved,save]=useState(()=>get<string[]>('strudy:saved',[]))
 const [selected,show]=useState<Entry>()
 const [clip,play]=useState<{name:string;src:string}>()
 const [notice,warn]=useState('')
 const [mode,theme]=useState(document.documentElement.dataset.mode)
 const [revision,refresh]=useState(0)
 const player=useRef<HTMLAudioElement>(null)
 const field=useRef<HTMLInputElement>(null)
 useEffect(()=>{
   const navigate=()=>{go(page());search('');filter('all');scrollTo(0,0)}
   const sync=()=>{theme(document.documentElement.dataset.mode);save(get('strudy:saved',[]));refresh(x=>x+1)}
   window.addEventListener('hashchange',navigate)
   window.addEventListener('pageshow',sync)
   window.addEventListener('storage',sync)
   return ()=>{window.removeEventListener('hashchange',navigate);window.removeEventListener('pageshow',sync);window.removeEventListener('storage',sync)}
 },[])
 const items=useMemo(()=>{
   if(!data)return []
   const rows=data.rows.map((r,i)=>entry(data,r,i,saved))
   if(data.whole){
     const row:Media={id:'whole',kind:'book',title:data.whole.title,questions:0,manual:0}
     rows.unshift(entry(data,row,0,saved))
   }
   return rows
 },[data,saved,revision])
 const recent=items.filter(e=>e.at>0).sort((a,b)=>b.updated-a.updated)
 const group=tab==='recent'?recent:tab==='saved'?items.filter(i=>i.saved):items
 const q=fold(query.trim())
 const entries=group.filter(e=>(kind==='all'||e.row.kind===kind)&&fold(e.row.title+' '+e.row.id).includes(q))
 const hero=tab==='all'&&!q&&kind==='all'?(recent.at(0)??entries.find(i=>i.row.id==='whole')):undefined
 const list=entries.filter(i=>i!==hero)
 if(sort==='short')list.sort((a,b)=>(a.track?.duration??Infinity)-(b.track?.duration??Infinity))
 if(sort==='title')list.sort((a,b)=>a.row.title.localeCompare(b.row.title,'tr',{numeric:true}))
 function bookmark(e:Entry){
   const ids=saved.includes(e.row.id)?saved.filter(k=>k!==e.row.id):[...saved,e.row.id]
   save(ids);set('strudy:saved',ids)
 }
 function star(e:Entry){
   return <Button variant="ghost" size="icon" className="favorite" onClick={()=>bookmark(e)} aria-label={(e.saved?'Kaydı kaldır · ':'Kaydet · ')+e.row.title} aria-pressed={e.saved}>
    <Bookmark fill={e.saved?'currentColor':'none'}/>
   </Button>
 }
 function open(action:Choice){
   if(!selected)return
   if(action.inline){
    const el=player.current!
    warn('');play({name:selected.row.title,src:action.href})
    if(el.getAttribute('src')!==action.href)el.src=action.href
    el.play().catch(e=>{if(e.name!=='AbortError')warn('Ses yüklenemedi')})
   }else if(action.download){
    const a=document.createElement('a');a.href=action.href;a.download='';a.click()
   }else location.href=action.href+(action.group==='listen'?'&play=1':'')
   show(undefined)
 }
 const playing=hero&&hero.at>0
 const nav=<nav aria-label="Kütüphane menüsü">{pages.map(([key,label,Icon])=>
   <a key={key} href={'#'+key} aria-current={tab===key?'page':undefined}><Icon/>{label}</a>)}</nav>
 return <>
  <header className="mast"><div className="wrap">
   <a href="library.html" className="wordmark"><img src="brand.svg" alt=""/>Strudy</a>{nav}
   <div className="headActions">
    <a className="health" href={output+'quality.html'} title={status+' · Dinleme kontrolü'} aria-label={status+' · Dinleme kontrolü'}><AudioLines/><span>{status}</span></a>
    <Button size="icon" variant="ghost" aria-label={mode==='dark'?'Açık tema':'Koyu tema'} onClick={()=>{
     const v=mode==='dark'?'light':'dark';document.documentElement.dataset.mode=v;theme(v);set('strudy:mode',v)
    }}>{mode==='dark'?<Sun/>:<Moon/>}</Button>
   </div>
  </div></header>
  <main className="wrap" data-playing={!!clip}>
   <div className="intro">
    <h1>{tab==='all'?'Kütüphanem':tab==='recent'?'Dinleme geçmişi':'Kaydedilenler'}</h1>
    <div className="searchbox"><Search/><Input ref={field} type="search" aria-label="Başlık veya yazar ara" placeholder="Başlık veya yazar ara" value={query} onChange={e=>search(e.target.value)}/>
    {query&&<button aria-label="Aramayı temizle" onClick={()=>{search('');field.current?.focus()}}><X/></button>}</div>
   </div>
   {error&&<p role="alert">Kütüphane güncellenemedi. <button onClick={()=>location.reload()}>Tekrar dene</button></p>}
   {hero&&<section className="hero" aria-label={playing?'Son dinleme':'Kitap özeti'}>
     <div className="heroTag"><Headphones/>{playing?'Kaldığın yerden':hero.row.id==='whole'?'Kapsamlı kitap özeti':'Kapsamlı özet'}</div>
     <h2 lang="en"><a href={hero.url}>{parts(hero.row.title)[0]}</a></h2>
     <div className="heroMeta">{hero.row.id==='whole'?data?.whole?.chapters.length+' bölüm':parts(hero.row.title)[1]||'Kitap bölümü'} <span>·</span> {duration((hero.track?.duration??0)-hero.at)}{playing?' kaldı':''}</div>
     {playing&&<progress aria-label="Dinleme ilerlemesi" value={hero.at} max={hero.track?.duration}/>}
     <div className="heroActions">
      <Button asChild><a href={hero.url+(hero.track?'&play=1':'')}><Play fill="currentColor"/>{playing?'Devam et':'Dinle'}</a></Button>
      <Button className="heroRead" asChild variant="ghost"><a href={hero.url}><BookOpen/>Oku</a></Button>
      {star(hero)}
      {hero.row.id!=='whole'&&<Button className="favorite" variant="ghost" size="icon" aria-label={'Seçenekler · '+parts(hero.row.title)[0]} onClick={()=>show(hero)}><Ellipsis/></Button>}
      {hero.row.id==='whole'&&<a className="heroDownload" href={output+data?.whole?.audio} download aria-label="Kitap özetini indir"><ArrowDownToLine/></a>}
     </div>
   </section>}
   <div className="filters">
    <div role="group" aria-label="Kaynak türü">{[['all','Tümü'],['paper','Makaleler'],['book','Kitap bölümleri']].map(([id,label])=>
     <Button key={id} variant="ghost" aria-pressed={kind===id} onClick={()=>filter(id)}>{label}</Button>)}</div>
    <label className="sort"><ListFilter/><span>{sort==='title'?'Başlık':sort==='short'?'Süre':'Sırala'}</span>
    <select aria-label="Kayıtları sırala" value={sort} onChange={e=>order(e.target.value)}><option value="default">Varsayılan sıra</option><option value="short">En kısa süre</option><option value="title">Başlık A–Z</option></select></label>
   </div>
   {data&&<p className="sr-only" role="status">{entries.length} kayıt</p>}
   {data&&list.length===0&&!hero&&<div className="empty"><Bookmark/><h2>{q?'Eşleşen kayıt yok':tab==='saved'?'Henüz bir kayıt eklemedin':tab==='recent'?'Dinlemeye başladığında burada görünecek':'Kayıt bulunamadı'}</h2>
     <Button variant="secondary" onClick={()=>{search('');filter('all');location.hash='all'}}>Kütüphaneyi göster</Button></div>}
   {!data&&!error&&<p role="status">Kütüphane açılıyor…</p>}
   <ul className="books">
    {list.map(e=>{
      const [title,author]=parts(e.row.title),book=e.row.kind==='book'
      return <li key={e.row.id}>
       <a className="record" href={e.url}>
        <Cover index={e.index} book={book}/>
        <div><h2 lang="en">{title}</h2>
         <p>{author||(e.row.id==='whole'?'Kitap özeti':'Kitap bölümü')}</p>
         <div className="meta">
          {e.track&&<span><Headphones/>{duration(e.track.duration-e.at)}{e.at?' kaldı':''}</span>}
          {e.row.questions>0&&<span><BookOpen/>{e.row.questions} soru</span>}
         </div>
         {e.at>0&&<progress aria-label="Dinleme ilerlemesi" value={e.at} max={e.track?.duration}/>}
        </div>
       </a>
       <div className="itemActions">{star(e)}
        <Button size="icon" variant="ghost" aria-label={'Seçenekler · '+title} onClick={()=>show(e)}><Ellipsis/></Button>
       </div>
      </li>
    })}
   </ul>
   <div className="footlinks"><a href={output+'quality.html'}><AudioLines/>Dinleme kontrolü</a><a href="./?local=1">Tam metin oynatıcı<ChevronRight/></a></div>
  </main>
  <Sheet open={!!selected} onOpenChange={v=>{if(!v)show(undefined)}}>
   <SheetContent side="bottom" className="choices">
    <SheetHeader><SheetTitle>{selected&&parts(selected.row.title)[0]}</SheetTitle>
    <SheetDescription>{selected?.row.kind==='book'?'Kitap':'Makale'}{selected?.row.manual?' · '+selected.row.manual+' bölümde PDF kontrolü':''}</SheetDescription></SheetHeader>
    {selected&&<Suspense fallback={<p role="status">Seçenekler açılıyor…</p>}><Editions item={selected} open={open}/></Suspense>}
   </SheetContent>
  </Sheet>
  <footer hidden={!clip} className="mini">
   <div>{notice||clip?.name}</div>
   <audio controls ref={player} preload="none" />
   <Button variant="ghost" size="icon" aria-label="Dinlemeyi kapat" onClick={()=>{const audio=player.current!;audio.pause();audio.removeAttribute('src');audio.load();play(undefined)}}><X/></Button>
  </footer>
 </>
}
createRoot(document.getElementById('root')!).render(<App/>)
