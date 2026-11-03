// Check the translated chunks and splice a `pt` block into translations.ts.
//
//   node scripts/i18n-pt/assemble.mjs          # check only
//   node scripts/i18n-pt/assemble.mjs --write  # check, then write
//
// Refuses to write when ANY chunk is missing, a key is missing or extra, a
// value is empty or not a string, or the placeholders ({name}, <b>, %s, `x`)
// differ from the Spanish. A key in the wrong place is how a catalogue drifts.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { loadCatalogue } from './extract.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const WORK = path.join(HERE, 'work')
const FILE = path.resolve(HERE, '..', '..', 'src', 'i18n', 'translations.ts')

const tokens = s => [
  ...(s.match(/\{\{?[a-zA-Z0-9_]+\}?\}/g) || []),
  ...(s.match(/%[sd]/g) || []),
  ...(s.match(/<\/?[a-z]+\s*\/?>/gi) || []),
].sort().join('|')

const chunks = fs.readdirSync(WORK).filter(f => /^chunk-\d+\.json$/.test(f)).sort()
const pt = {}
const problems = []
for (const c of chunks) {
  const n = c.match(/\d+/)[0]
  const outFile = path.join(WORK, `out-${n}.json`)
  if (!fs.existsSync(outFile)) { problems.push(`chunk ${n}: no output`); continue }
  let out
  try { out = JSON.parse(fs.readFileSync(outFile, 'utf8')) } catch (e) { problems.push(`chunk ${n}: invalid JSON (${e.message})`); continue }
  const input = JSON.parse(fs.readFileSync(path.join(WORK, c), 'utf8'))
  const want = new Set(input.map(r => r.key))
  for (const k of Object.keys(out)) if (!want.has(k)) problems.push(`chunk ${n}: extra key ${k}`)
  for (const r of input) {
    const v = out[r.key]
    if (typeof v !== 'string' || !v.trim()) { problems.push(`chunk ${n}: missing/empty ${r.key}`); continue }
    if (tokens(v) !== tokens(r.es)) problems.push(`chunk ${n}: placeholders differ in ${r.key}: es[${tokens(r.es)}] pt[${tokens(v)}]`)
    pt[r.key] = v
  }
}

const { es } = await loadCatalogue()
const missing = Object.keys(es).filter(k => !(k in pt))
console.log(`translated ${Object.keys(pt).length} of ${Object.keys(es).length}; problems ${problems.length}; missing ${missing.length}`)
for (const p of problems.slice(0, 60)) console.log('  ' + p)
fs.writeFileSync(path.join(WORK, 'problems.json'), JSON.stringify(problems, null, 1))

if (process.argv.includes('--write')) {
  if (problems.length || missing.length) { console.error('refusing to write: fix the problems first'); process.exit(1) }
  const src = fs.readFileSync(FILE, 'utf8')
  if (/\n  pt: \{/.test(src)) { console.error('refusing: a pt block already exists'); process.exit(1) }
  const EOL = src.includes('\r\n') ? '\r\n' : '\n'
  const marker = `${EOL}} as const${EOL}`
  const at = src.lastIndexOf(marker)
  if (at < 0) { console.error('refusing: end of the translations object not found'); process.exit(1) }
  const head = src.slice(0, at)
  if (!head.endsWith(`${EOL}  },`)) { console.error('refusing: the en block does not end with "  },"'); process.exit(1) }
  const body = Object.keys(es).map(k => `    ${JSON.stringify(k)}: ${JSON.stringify(pt[k])},`).join(EOL)
  fs.writeFileSync(FILE, [
    head,
    '  // Brazilian Portuguese. Generated from es (with en for meaning) by',
    '  // scripts/i18n-pt; edit here like any other block.',
    '  pt: {',
    body,
    '  },',
  ].join(EOL) + src.slice(at))
  console.log('pt block written')
}
