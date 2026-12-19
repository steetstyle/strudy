// Kit UI kaynak paketlerini sabit bir committen .kit/ altına kopyalar ve Strudy temasını üretir.
//   node sync-kit.mjs            -> GitHub'dan çeker
//   node sync-kit.mjs <kit-dizini> -> var olan bir checkout'u doğrular ve kullanır
import {execFileSync} from 'node:child_process'
import {cpSync, mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync} from 'node:fs'
import {join, resolve} from 'node:path'
import {tmpdir} from 'node:os'

const commit = '9e6436727770cf6c56a5cd8b2bdf139319ff339e'
const branch = 'main'
const url = 'https://github.com/steetstyle/kit.git'
const packages = ['tokens', 'ui-native', 'a2ui', 'decisions', 'tsconfig']
const source = process.argv[2] ? resolve(process.argv[2]) : mkdtempSync(join(tmpdir(), 'strudy-kit-'))
const git = (...args) => execFileSync('git', ['-C', source, ...args], {encoding: 'utf8'}).trim()
if (!process.argv[2]) {
  git('init', '-q')
  git('fetch', '--depth=1', url, commit)
  git('checkout', '--detach', '-q', 'FETCH_HEAD')
}
if (git('rev-parse', 'HEAD') !== commit || git('status', '--porcelain', '--', 'packages'))
  throw Error('Kit checkout must match ' + commit)

const dest = resolve('.kit')
rmSync(dest, {recursive: true, force: true})
mkdirSync(dest, {recursive: true})
const skip = new Set(['node_modules', 'dist', '.turbo'])
for (const pkg of packages) {
  cpSync(join(source, 'packages', pkg), join(dest, pkg), {recursive: true, filter: p => !skip.has(p.split(/[\\/]/).at(-1))})
  // Yalnızca native yüzey kullanılır. Kit'in kendi geliştirme bağımlılıkları (web @kit/ui, ikinci bir
  // react-native kopyası) uygulamaya kurulmasın diye kopyadaki package.json sadeleştirilir.
  const file = join(dest, pkg, 'package.json')
  const manifest = JSON.parse(readFileSync(file, 'utf8'))
  delete manifest.devDependencies
  for (const web of ['@kit/ui', 'lucide-react']) {
    delete manifest.peerDependencies?.[web]
    delete manifest.peerDependenciesMeta?.[web]
  }
  writeFileSync(file, JSON.stringify(manifest, null, 2) + '\n')
}

const tools = join(dest, 'tokens')
execFileSync(process.execPath, ['bin/kit-theme.mjs', 'add', 'strudy', '--accent', '#126348', '--radius', '11', '--default'], {cwd: tools, stdio: 'inherit'})
const file = join(tools, 'tokens/kit.tokens.json')
const tokens = JSON.parse(readFileSync(file, 'utf8'))
const brand = tokens.themes.strudy
// Eski web arayüzüyle (reader/ui/sync-kit.mjs) aynı renk düzeltmeleri.
brand.overrides = {
  light: {'surface-2': '#f8f9f6', 'surface-3': '#f1f3ed', 'neutral-subtle': '#eef2ec', 'selected': '#e2f1e8',
    'on-surface': '#172c25', 'on-surface-subtle': '#52645c', 'on-surface-subtlest': '#55675e',
    'line': '#dde4dd', 'line-input': '#76847c', 'line-control': '#76847c'},
  dark: {'surface-1': '#162822', 'surface-2': '#10201b', 'surface-3': '#1c2f27', 'neutral-subtle': '#21362d',
    'selected': '#244336', 'on-surface': '#f4f7ef', 'on-surface-subtle': '#b4c8bd', 'on-surface-subtlest': '#aec2b6', 'line': '#30473d',
    'on-surface-brand': '#9ee5c2', 'on-surface-brand-hover': '#ceefdc', 'brand-mark': '#9ee5c2', 'line-focus': '#9ee5c2'}
}
brand.fonts = {...brand.fonts, sans: 'DMSans_400Regular, system-ui', heading: 'DMSans_600SemiBold, system-ui', reading: 'SourceSerif4_400Regular, Georgia, serif'}
writeFileSync(file, JSON.stringify(tokens, null, 2))
const {build} = await import(new URL('./.kit/tokens/scripts/build.mjs', import.meta.url).href)
build()
writeFileSync('kit-license.txt', url + '\n' + branch + ' @ ' + commit + '\n\n' + readFileSync(join(source, 'LICENSE'), 'utf8'))
console.log('Kit ' + commit.slice(0, 7) + ' -> .kit/ (' + packages.join(', ') + ')')
