import {build,transform} from 'esbuild'
import {mkdirSync,existsSync,readFileSync,writeFileSync,copyFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'
const dist='../player/assets/'
mkdirSync(dist,{recursive:true})
const read=path=>readFileSync(path,'utf8')
let fonts=''
for(const [slug,name] of [['dm-sans','DM Sans'],['source-serif-4','Source Serif 4']]){
  const folder='node_modules/@fontsource-variable/'+slug+'/'
  copyFileSync(folder+'LICENSE',dist+slug+'-license.txt')
  for(const ext of ['-ext','']){
    const file=slug+'-latin'+ext+'-wght-normal.woff2'
    copyFileSync(folder+'files/'+file,dist+file)
    fonts+='@font-face{font-family:"'+name+'";font-weight:200 900;font-display:swap;src:url('+file+') format("woff2");'+
      (ext?'unicode-range:U+0100-024F,U+1E00-1EFF;':'unicode-range:U+0000-00FF,U+2000-206F,U+20AC,U+2122;')+'}\n'
  }
}
const tokens=read('.kit/tokens/dist/kit.css').split('@theme inline')[0].replace(/@custom-variant.*;/,'')
const illustration=':root{'+Object.entries(JSON.parse(read('illustration.tokens.json')).roles).map(([k,v])=>'--'+k+':'+v).join(';')+'}'
const common=await transform(fonts+tokens+illustration+read('src/shared.css'),{loader:'css',minify:true})
writeFileSync(dist+'strudy.css',common.code)
copyFileSync('kit-license.txt',dist+'kit-license.txt')
await build({
 entryPoints:['src/library.tsx','src/studio.tsx'],bundle:true,minify:true,platform:'browser',format:'esm',target:'es2022',
 splitting:true,outdir:dist,entryNames:'[name]',chunkNames:'[name]-[hash]',legalComments:'linked',
 define:{'process.env.NODE_ENV':'"production"'},tsconfig:'tsconfig.json',logLevel:'info',
})
execFileSync(process.execPath,['node_modules/@tailwindcss/cli/dist/index.mjs','-i','src/library.css','-o',dist+'library.css','--minify'],{stdio:'inherit'})
