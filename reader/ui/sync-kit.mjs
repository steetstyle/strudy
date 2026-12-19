import {execFileSync} from 'node:child_process'
import {cpSync, mkdtempSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs'
import {join, resolve} from 'node:path'
import {tmpdir} from 'node:os'

const commit='e6a22ee64a106fd4fb843d63003580b3bca45d99'
const url='https://github.com/steetstyle/kit.git'
const source=process.argv[2]?resolve(process.argv[2]):mkdtempSync(join(tmpdir(),'strudy-kit-'))
const git=(...args)=>execFileSync('git',['-C',source,...args],{encoding:'utf8'}).trim()
if(!process.argv[2]){
  git('init','-q')
  git('fetch','--depth=1',url,commit)
  git('checkout','--detach','-q','FETCH_HEAD')
}
if(git('rev-parse','HEAD')!==commit || git('status','--porcelain','--','packages'))throw Error('Kit checkout must match '+commit)
const dest=resolve('.kit')
mkdirSync(dest,{recursive:true})
for(const pkg of ['ui','a2ui','decisions','tokens']){
  const src=join(source,'packages',pkg)
  cpSync(src,join(dest,pkg),{recursive:true,filter:path=>!['node_modules','dist','.turbo'].includes(path.split(/[\\/]/).at(-1))})
}
const tools=join(dest,'tokens')
const run=(...args)=>execFileSync(process.execPath,args,{cwd:tools,stdio:'inherit'})
run('bin/kit-theme.mjs','add','strudy','--accent','#126348','--radius','11','--default')
const file=join(tools,'tokens/kit.tokens.json')
const tokens=JSON.parse(readFileSync(file,'utf8'))
const brand=tokens.themes.strudy
brand.overrides={
  light:{'surface-2':'#f8f9f6','surface-3':'#f1f3ed','neutral-subtle':'#eef2ec','selected':'#e2f1e8',
    'on-surface':'#172c25','on-surface-subtle':'#52645c','on-surface-subtlest':'#55675e',
    'line':'#dde4dd','line-input':'#76847c','line-control':'#76847c'},
  dark:{'surface-1':'#162822','surface-2':'#10201b','surface-3':'#1c2f27','neutral-subtle':'#21362d',
    'selected':'#244336','on-surface':'#f4f7ef','on-surface-subtle':'#b4c8bd','on-surface-subtlest':'#aec2b6','line':'#30473d',
    'on-surface-brand':'#9ee5c2','on-surface-brand-hover':'#ceefdc','brand-mark':'#9ee5c2','line-focus':'#9ee5c2'}
}
writeFileSync(file,JSON.stringify(tokens))
const {build}=await import('./.kit/tokens/scripts/build.mjs')
build()
writeFileSync('kit-license.txt',url+'\nchore/expo-sdk-58 @ '+commit+'\n\n'+readFileSync(join(source,'LICENSE'),'utf8'))
