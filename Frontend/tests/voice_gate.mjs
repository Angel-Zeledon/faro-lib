// Voice mode — which clicks run at once and which ask first (owner,
// 2026-11-11: "Conéctate a una base de datos" asked "Voy a: …" before pressing
// «Nueva fuente de datos» and again before «Base de datos», though neither
// changes anything). Dependency-free:
//
//   node Frontend/tests/voice_gate.mjs
//
// Exercises gateFor() from components/voice/executor.ts against a small fake
// DOM: a button that declares it only opens something (`data-voice-opens`,
// `aria-haspopup`) runs at once; an unmarked button asks; a danger confirm and
// a disabled control stay blocked even when marked; the marker is read on the
// element itself, never inherited from a container.
import { registerHooks, createRequire } from 'node:module'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const src = resolve(here, '../src')
const require = createRequire(import.meta.url)
const ts = require('typescript')

const asTs = file => ['.ts', '.tsx', '/index.ts'].map(ext => file + ext).find(existsSync)

registerHooks({
  resolve(specifier, context, next) {
    let file = null
    if (specifier.startsWith('@/')) file = asTs(resolve(src, specifier.slice(2)))
    else if (specifier.startsWith('.') && /\.tsx?$/.test(context.parentURL ?? '') && !/\.[cm]?[jt]sx?$/.test(specifier)) {
      file = asTs(resolve(dirname(fileURLToPath(context.parentURL)), specifier))
    }
    if (file) return { url: pathToFileURL(file).href, shortCircuit: true }
    return next(specifier, context)
  },
  load(url, context, next) {
    if (url.endsWith('.ts') || url.endsWith('.tsx')) {
      const source = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false },
      }).outputText
      return { format: 'module', source, shortCircuit: true }
    }
    return next(url, context)
  },
})

const { gateFor } = await import(pathToFileURL(resolve(src, 'components/voice/executor.ts')).href)

// ── A fake DOM: just what gateFor reads ─────────────────────────────────────

/** `tag`, `[attr]`, `[attr="value"]` and comma lists — the selectors the gate uses. */
function matchesOne(el, sel) {
  const m = sel.match(/^([a-zA-Z]*)((?:\[[^\]]+\])*)$/)
  if (!m) throw new Error(`fake DOM cannot match ${sel}`)
  if (m[1] && el.tagName !== m[1].toUpperCase()) return false
  for (const [, name, value] of m[2].matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)) {
    if (!el.hasAttribute(name)) return false
    if (value !== undefined && el.getAttribute(name) !== value) return false
  }
  return true
}

class El {
  constructor(tag, attrs = {}, parent = null) {
    this.tagName = tag.toUpperCase()
    this.attrs = { ...attrs }
    this.parentElement = parent
    this.disabled = 'disabled' in attrs
  }
  getAttribute(n) { return n in this.attrs ? String(this.attrs[n]) : null }
  hasAttribute(n) { return n in this.attrs }
  matches(sel) { return sel.split(',').some(s => matchesOne(this, s.trim())) }
  closest(sel) {
    for (let e = this; e; e = e.parentElement) if (e.matches(sel)) return e
    return null
  }
}

const page = new El('div', { class: 'page-content' })
const button = (attrs = {}, parent = page) => new El('button', attrs, parent)
const click = { op: 'click', ref: 'e1' }

// ── Cases ────────────────────────────────────────────────────────────────────

let failures = 0
function expect(name, el, want) {
  const got = gateFor(click, el)
  const ok = got.gate === want.gate && (want.reason === undefined || got.reason === want.reason)
  if (!ok) failures++
  console.log(`${ok ? 'ok  ' : 'FAIL'} ${name}: ${JSON.stringify(got)}${ok ? '' : ` (want ${JSON.stringify(want)})`}`)
}

const NOW = { gate: 'now' }
const CONFIRM = { gate: 'confirm' }

// The owner's case: open the new-source panel, then pick «Base de datos».
expect('«Nueva fuente de datos» (data-voice-opens)', button({ 'data-voice-opens': 'true' }), NOW)
expect('«Base de datos» type chooser (data-voice-opens)', button({ 'data-voice-opens': '' }), NOW)
expect('opens a dialog (aria-haspopup="dialog")', button({ 'aria-haspopup': 'dialog' }), NOW)
expect('opens a menu (aria-haspopup="menu")', button({ 'aria-haspopup': 'menu' }), NOW)
expect('aria-haspopup="false" declares nothing', button({ 'aria-haspopup': 'false' }), CONFIRM)

// Anything that does not say it only opens still asks.
expect('«Crear conexión» (unmarked)', button(), CONFIRM)
const marked = new El('div', { 'data-voice-opens': 'true' })
expect('a save button inside a marked container', button({}, marked), CONFIRM)

// Danger and disabled are checked before the marker.
expect('marked, but a danger confirm', button({ 'data-voice-opens': 'true', 'data-danger': 'true' }),
  { gate: 'blocked', reason: 'danger' })
expect('marked, inside a danger zone', button({ 'aria-haspopup': 'dialog' }, new El('div', { 'data-danger': 'true' })),
  { gate: 'blocked', reason: 'danger' })
expect('marked, but disabled', button({ 'data-voice-opens': 'true', disabled: '' }),
  { gate: 'blocked', reason: 'disabled' })
expect('marked, but aria-disabled', button({ 'aria-haspopup': 'dialog', 'aria-disabled': 'true' }),
  { gate: 'blocked', reason: 'disabled' })
expect('marked, inside the voice panel', button({ 'data-voice-opens': 'true' }, new El('div', { 'data-voice-ui': '' })),
  { gate: 'blocked', reason: 'unsupported' })

// The rules that were already there.
expect('a tab', button({ role: 'tab' }), NOW)
expect('a disclosure', button({ 'aria-expanded': 'false' }), NOW)
expect('a link', new El('a', { href: '/proveedores' }, page), NOW)
expect('a download link', new El('a', { href: '/x.csv', download: '' }, page), CONFIRM)

if (failures) {
  console.error(`\n${failures} gate case(s) failed`)
  process.exit(1)
}
console.log('\nall gate cases pass')
