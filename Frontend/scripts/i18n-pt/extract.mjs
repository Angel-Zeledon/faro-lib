// Split the UI catalogue into chunks for translation into Portuguese.
//
//   node scripts/i18n-pt/extract.mjs [chunkCount]
//
// Loads translations.ts for real (TypeScript transpile + import), not with
// regexes, so multi-line and template values come out exactly as the app sees
// them. Writes work/chunk-NN.json: [{ key, es, en }] in catalogue order.
import fs from 'node:fs'
import path from 'node:path'
import { pathToFileURL, fileURLToPath } from 'node:url'
import ts from 'typescript'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const FRONTEND = path.resolve(HERE, '..', '..')
const WORK = path.join(HERE, 'work')

export async function loadCatalogue() {
  const src = fs.readFileSync(path.join(FRONTEND, 'src', 'i18n', 'translations.ts'), 'utf8')
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 } }).outputText
  fs.mkdirSync(WORK, { recursive: true })
  const tmp = path.join(WORK, '_translations.mjs')
  fs.writeFileSync(tmp, js)
  const mod = await import(pathToFileURL(tmp).href + `?t=${Date.now()}`)
  return mod.translations
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const n = Number(process.argv[2] || 24)
  const { es, en } = await loadCatalogue()
  const keys = Object.keys(es)
  const missing = keys.filter(k => !(k in en))
  if (missing.length) throw new Error(`es keys missing in en: ${missing.slice(0, 5)}`)
  const nonString = keys.filter(k => typeof es[k] !== 'string' || typeof en[k] !== 'string')
  if (nonString.length) throw new Error(`non-string values: ${nonString.slice(0, 5)}`)
  const size = Math.ceil(keys.length / n)
  for (let i = 0; i < n; i++) {
    const part = keys.slice(i * size, (i + 1) * size).map(key => ({ key, es: es[key], en: en[key] }))
    fs.writeFileSync(path.join(WORK, `chunk-${String(i + 1).padStart(2, '0')}.json`), JSON.stringify(part, null, 1))
  }
  console.log(`keys ${keys.length}, chunks ${n} of ~${size}`)
}
