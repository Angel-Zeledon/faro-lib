// Fails when a help page shows an image that is not there, reserves the wrong
// box for it, or when a capture sits in public/docs-img with no page using it.
// Run: npm run check:docs-images
//
// Why: an `img` block names a file (public/docs-img/<lang>/<src>.png) and its
// pixel `size` as plain data, and a docs-shots script writes the file. Nothing
// ties the two: a re-capture changes a selector capture's height, a deleted
// section leaves its PNG behind, and a renamed capture leaves the page with a
// broken image that only shows in a browser (or in the PDF manual).
//
//   1. every `img` block's file exists, in the page's own language folder;
//   2. its `size` is the file's real pixel size (read from the PNG header);
//   3. every `shot` block's file (public/shot-<key>[-en].png) exists;
//   4. no PNG in public/docs-img/<lang>/ is left that no page of that language
//      shows.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const DOCS = path.join(HERE, '..', 'src', 'i18n', 'docs')
const PUBLIC = path.join(HERE, '..', 'public')
const ts = (await import(pathToFileURL(path.join(HERE, '..', 'node_modules', 'typescript', 'lib', 'typescript.js')).href)).default

function load(file) {
  const src = fs.readFileSync(path.join(DOCS, file), 'utf8')
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText
  const mod = { exports: {} }
  new Function('module', 'exports', 'require', js)(mod, mod.exports, () => ({}))
  return mod.exports
}

const pages = { es: {}, en: {} }
for (const f of fs.readdirSync(DOCS)) {
  if (!f.endsWith('.ts') || ['tree.ts', 'types.ts', 'index.ts', 'chrome.ts'].includes(f)) continue
  for (const v of Object.values(load(f))) {
    if (!v || !v.es || !v.en) continue
    for (const lang of ['es', 'en']) Object.assign(pages[lang], v[lang])
  }
}

function pngSize(file) {
  const buf = Buffer.alloc(24)
  const fd = fs.openSync(file, 'r')
  try { fs.readSync(fd, buf, 0, 24, 0) } finally { fs.closeSync(fd) }
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)]
}

const problems = []
let imgCount = 0
for (const lang of ['es', 'en']) {
  const used = new Set()
  for (const [id, page] of Object.entries(pages[lang])) {
    for (const b of page.blocks) {
      if (b.t === 'img') {
        imgCount++
        used.add(b.src)
        const file = path.join(PUBLIC, 'docs-img', lang, `${b.src}.png`)
        if (!fs.existsSync(file)) { problems.push(`${id} (${lang}): image ${b.src}.png does not exist`); continue }
        const [w, h] = pngSize(file)
        if (!Array.isArray(b.size) || b.size[0] !== w || b.size[1] !== h) {
          problems.push(`${id} (${lang}): ${b.src} declares size ${JSON.stringify(b.size)}, the file is [${w}, ${h}]`)
        }
      } else if (b.t === 'shot') {
        const file = path.join(PUBLIC, `shot-${b.key}${lang === 'en' ? '-en' : ''}.png`)
        if (!fs.existsSync(file)) problems.push(`${id} (${lang}): screenshot shot-${b.key} does not exist`)
      }
    }
  }
  const dir = path.join(PUBLIC, 'docs-img', lang)
  for (const f of fs.existsSync(dir) ? fs.readdirSync(dir) : []) {
    if (f.endsWith('.png') && !used.has(f.slice(0, -4))) problems.push(`docs-img/${lang}/${f}: no ${lang} page shows it`)
  }
}

if (problems.length) {
  console.error(`\n${problems.length} problem(s):`)
  for (const p of problems) console.error(`  - ${p}`)
  process.exit(1)
}
console.log(`${imgCount} tutorial images: every file exists at its declared size, and no capture is orphaned`)
