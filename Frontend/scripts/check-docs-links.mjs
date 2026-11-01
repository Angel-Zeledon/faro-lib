// Fails when the help center links somewhere that is not there, or explains
// the same thing twice. Run: npm run check:docs-links
//
// Why: a help page is plain data (src/i18n/docs/), and its links are text
// inside it — `[Pedidos](/docs/compras/pedidos#receive)`. Nothing checks text.
// Rename a page or a heading id and every link to it quietly becomes a 404 or
// a jump to the top of the page. And the help center once grew two parallel
// structures with ~20 screens explained twice; the sidebar showed the same
// title in two places and "Next" walked the reader through both. So:
//
//   1. every /docs/<id> link, in both languages, names a page of DOC_TREE;
//   2. every /docs/<id>#<anchor> names a heading id that page really has;
//   3. no two pages show the same sidebar label in the same language;
//   4. es and en of a page have the same heading ids (a link is written once
//      for both languages, so an anchor that exists in one only breaks the
//      other);
//   5. the chrome's page ids (footer, "most visited") are pages too.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const DOCS = path.join(HERE, '..', 'src', 'i18n', 'docs')
const ts = (await import(pathToFileURL(path.join(HERE, '..', 'node_modules', 'typescript', 'lib', 'typescript.js')).href)).default

function load(file) {
  const src = fs.readFileSync(path.join(DOCS, file), 'utf8')
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText
  const mod = { exports: {} }
  // Type-only imports are gone after transpiling; a value import would be a
  // content file reaching into another, which they do not.
  new Function('module', 'exports', 'require', js)(mod, mod.exports, () => ({}))
  return mod.exports
}

const { DOC_TREE } = load('tree.ts')
const ids = DOC_TREE.flatMap(s => (s.pages.length === 0 ? [s.slug] : s.pages.map(p => `${s.slug}/${p}`)))
const idSet = new Set(ids)

const pages = { es: {}, en: {} }
for (const f of fs.readdirSync(DOCS)) {
  if (!f.endsWith('.ts') || ['tree.ts', 'types.ts', 'index.ts', 'chrome.ts'].includes(f)) continue
  for (const v of Object.values(load(f))) {
    if (!v || !v.es || !v.en) continue
    for (const lang of ['es', 'en']) Object.assign(pages[lang], v[lang])
  }
}

const problems = []
const headingIds = page => new Set(page.blocks.flatMap(b =>
  b.t === 'h2' || b.t === 'h3' ? [b.id] : b.t === 'release' ? [`rel-${b.date}`] : []))
const texts = b => {
  switch (b.t) {
    case 'p': case 'note': case 'code': return [b.text, b.title ?? '']
    case 'ul': case 'steps': return b.items
    case 'dl': return b.items.flat()
    case 'table': return [...b.head, ...b.rows.flat()]
    case 'signals': return b.items.map(i => i.text)
    case 'release': return b.items
    case 'shot': case 'img': return [b.caption ?? '']
    default: return [b.text ?? '']
  }
}

for (const id of ids) for (const lang of ['es', 'en']) if (!pages[lang][id]) problems.push(`${id}: no ${lang} page`)

const LINK = /\]\((\/docs\/[^)\s]*)\)/g
for (const lang of ['es', 'en']) {
  for (const [id, page] of Object.entries(pages[lang])) {
    if (!idSet.has(id)) { problems.push(`${id} (${lang}): a page that is not in DOC_TREE`); continue }
    for (const block of page.blocks) {
      for (const t of texts(block)) {
        for (const [, href] of String(t).matchAll(LINK)) {
          const [pathPart, anchor] = href.slice('/docs/'.length).split('#')
          const target = pathPart.replace(/\/$/, '')
          if (target === '') continue
          if (!idSet.has(target)) { problems.push(`${id} (${lang}): links to /docs/${target}, which is not a page`); continue }
          if (anchor && !headingIds(pages[lang][target]).has(anchor)) problems.push(`${id} (${lang}): links to /docs/${target}#${anchor}, which has no heading with that id`)
        }
      }
    }
  }
  // 3. One label per page in the sidebar.
  const byLabel = new Map()
  for (const id of ids) {
    const p = pages[lang][id]
    if (!p) continue
    const label = (p.nav ?? p.title).trim().toLowerCase()
    if (byLabel.has(label)) problems.push(`"${p.nav ?? p.title}" (${lang}) is the sidebar label of both ${byLabel.get(label)} and ${id}`)
    else byLabel.set(label, id)
  }
}

// 4. Same anchors in both languages.
for (const id of ids) {
  const es = pages.es[id], en = pages.en[id]
  if (!es || !en) continue
  const a = [...headingIds(es)].sort().join(','), b = [...headingIds(en)].sort().join(',')
  if (a !== b) problems.push(`${id}: heading ids differ between es and en`)
}

// 5. The chrome.
const chrome = fs.readFileSync(path.join(DOCS, 'chrome.ts'), 'utf8')
for (const [, href] of chrome.matchAll(/'(\/docs\/[a-z0-9/-]+)'/g)) {
  if (!idSet.has(href.slice('/docs/'.length))) problems.push(`chrome.ts: links to ${href}, which is not a page`)
}
for (const m of chrome.matchAll(/popularPages: \[([^\]]*)\]/g)) {
  for (const [, id] of m[1].matchAll(/'([a-z0-9/-]+)'/g)) if (!idSet.has(id)) problems.push(`chrome.ts: popular page ${id} is not a page`)
}

// 6. The redirects of moved pages (moved.json, read by next.config.mjs): every
// target is a page that exists in its language, and no source is still a
// page — a redirect from a live page would hide it.
const enIds = new Set([...fs.readFileSync(path.join(HERE, '..', 'src', 'components', 'landing', 'sitePaths.ts'), 'utf8')
  .split('export const DOC_IDS_EN')[1].split('\n}')[0]
  .matchAll(/: '([a-z0-9/-]+)',/g)].map(m => m[1]))
const moved = JSON.parse(fs.readFileSync(path.join(DOCS, 'moved.json'), 'utf8'))
const liveOf = p => p.startsWith('/en/docs/') ? enIds.has(p.slice('/en/docs/'.length)) : idSet.has(p.slice('/docs/'.length))
for (const [from, to] of moved) {
  if (!liveOf(to)) problems.push(`moved.json: ${from} redirects to ${to}, which is not a page`)
  if (liveOf(from)) problems.push(`moved.json: ${from} is still a page and must not redirect`)
}

if (problems.length) {
  console.error(`\n${problems.length} problem(s):`)
  for (const p of problems) console.error(`  - ${p}`)
  process.exit(1)
}
console.log(`${ids.length} help pages, every link and anchor resolves, no label is used twice, ${moved.length} redirects land on pages`)
