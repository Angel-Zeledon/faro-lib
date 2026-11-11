// Voice mode — conversational follow-ups ("ok, vamos ahí a verlo", "take me
// there", "vamos lá"), the conversation memory behind them (lib/voice/
// followUp.ts) and the screen text a spoken question carries (lib/voice/
// screenText.ts). Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_followup.mjs
//
// Same module hook as voice_intent.mjs: the TypeScript compiler already in
// node_modules transpiles each .ts on import (no build, no bundler).
import { registerHooks, createRequire } from 'node:module'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)
const ts = require('typescript')

registerHooks({
  resolve(specifier, context, next) {
    if (specifier.startsWith('.') && context.parentURL?.endsWith('.ts') && !/\.[cm]?[jt]s$/.test(specifier)) {
      const file = resolve(dirname(fileURLToPath(context.parentURL)), specifier + '.ts')
      if (existsSync(file)) return { url: pathToFileURL(file).href, shortCircuit: true }
    }
    return next(specifier, context)
  },
  load(url, context, next) {
    if (url.endsWith('.ts')) {
      const source = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false },
      }).outputText
      return { format: 'module', source, shortCircuit: true }
    }
    return next(url, context)
  },
})

const lib = pathToFileURL(resolve(here, '../src/lib/voice')).href
const { resolveLocally, splitCommand } = await import(`${lib}/localIntent.ts`)
const {
  ConversationMemory, validLink, linkChip, subjectFromText, subjectFromLink, bestSubjectMatch,
} = await import(`${lib}/followUp.ts`)
const { extractScreen, buildScreenText, selectedFromElements, redactSecrets } = await import(`${lib}/screenText.ts`)
const {
  MAX_CONTEXT_ANSWER_CHARS, MAX_LINK_LABEL_CHARS, MAX_SUBJECT_CHARS, MAX_HISTORY_TURNS, MAX_SCREEN_CHARS,
} = await import(`${lib}/contract.ts`)

const failures = []
let passed = 0
let total = 0
function check(name, fn) {
  total++
  let ok = false
  let why = ''
  try { ok = fn() === true } catch (e) { why = ` (${e?.message ?? e})` }
  if (ok) passed++
  else failures.push(`${name}${why}`)
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

const SCREENS = [
  { p: '/compras', n: 'Compras' }, { p: '/pedidos', n: 'Pedidos' }, { p: '/pronosticos', n: 'Pronósticos' },
  { p: '/proveedores', n: 'Proveedores' }, { p: '/inventario', n: 'Inventario' },
]

// ── 1. Which utterances are follow-ups (zero tokens) ────────────────────────
// [lang, utterance, expected]: 'follow' = a follow-up; 'follow+yes' = one that
// opened with a yes word (a yes only while a confirmation is pending); 'yes' =
// a plain yes; 'not' = anything else (a command, a question, or the LLM's).
const PHRASES = [
  ['es', 'ok, vamos ahí a verlo', 'follow+yes'],
  ['es', 'Ok, vamos ahí a verlo.', 'follow+yes'],
  ['es', 'muéstramelo', 'follow'],
  ['es', 'vamos ahí', 'follow'],
  ['es', 'llévame ahí', 'follow'],
  ['es', 'llévame', 'follow'],
  ['es', 'ábrelo', 'follow'],
  ['es', 'abre eso', 'follow'],
  ['es', 've ahí', 'follow'],
  ['es', 've al mismo', 'follow'],
  ['es', 'a ver', 'follow'],
  ['es', 'vamos a ver', 'follow'],
  ['es', '¿me lo muestras?', 'follow'],
  ['es', 'muéstrame eso por favor', 'follow'],
  ['es', 'dale, vamos', 'follow+yes'],
  ['es', 'bueno, muéstramelo', 'follow'],
  ['es', 'dale', 'yes'],
  ['es', 'vamos a pedidos', 'not'],
  ['es', 've a pedidos', 'not'],
  ['es', 'muéstrame el stock', 'not'],
  ['es', 'abre', 'not'],
  ['es', 'el mismo', 'not'],
  ['es', 'baja', 'not'],
  ['es', '¿cuánto aceite tengo?', 'not'],
  ['en', 'take me there', 'follow'],
  ['en', 'show me', 'follow'],
  ['en', 'ok, show me', 'follow+yes'],
  ['en', "let's go there", 'follow'],
  ['en', "let's go", 'follow'],
  ['en', 'go there', 'follow'],
  ['en', 'open it', 'follow'],
  ['en', 'show it to me', 'follow'],
  ['en', 'take me to it', 'follow'],
  ['en', 'yes', 'yes'],
  ['en', 'go', 'not'],
  ['en', 'open', 'not'],
  ['en', 'show me the orders', 'not'],
  ['en', 'scroll down', 'not'],
  ['pt', 'vamos lá', 'follow'],
  ['pt', 'me mostra', 'follow'],
  ['pt', 'me leva lá', 'follow'],
  ['pt', 'leva eu lá', 'follow'],
  ['pt', 'vai lá', 'follow'],
  ['pt', 'abre isso', 'follow'],
  ['pt', 'bora', 'follow'],
  ['pt', 'quero ver', 'follow'],
  ['pt', 'beleza, vamos', 'follow+yes'],
  ['pt', 'sim', 'yes'],
  ['pt', 'abre', 'not'],
  ['pt', 'vamos para pedidos', 'not'],
  ['pt', 'mostra o estoque', 'not'],
]
for (const [lang, u, want] of PHRASES) {
  check(`phrase ${lang} "${u}" → ${want}`, () => {
    const r = resolveLocally(u, lang, [], SCREENS)
    const got = !r ? 'not'
      : r.followUp ? (r.answer === 'yes' ? 'follow+yes' : 'follow')
      : r.answer === 'yes' && !r.steps.length ? 'yes'
      : 'not'
    if (got !== want) throw new Error(`got ${got}: ${JSON.stringify(r)}`)
    // A follow-up never carries steps of its own: the provider decides where.
    return !r?.followUp || r.steps.length === 0
  })
}

// A follow-up survives the consecutive-command splitter whole, and one
// chained to another command is its own part.
for (const [lang, u, want] of [
  ['es', 'ok, vamos ahí a verlo', ['ok, vamos ahí a verlo']],
  ['es', 'muéstramelo y ve a pedidos', ['muéstramelo', 've a pedidos']],
  ['en', 'ok, take me there', ['ok, take me there']],
  ['pt', 'beleza, vamos lá', ['beleza, vamos lá']],
]) check(`split ${lang} "${u}"`, () => same(splitCommand(u, lang), want))

// ── 2. Links ─────────────────────────────────────────────────────────────────
check('validLink: a path on a visible screen, with its query', () =>
  same(validLink({ path: '/pronosticos?sku=SKU-024', label: 'Pronósticos' }, SCREENS),
    { path: '/pronosticos?sku=SKU-024', label: 'Pronósticos' }))
check('validLink: no label → the screen name', () =>
  same(validLink({ path: '/pedidos' }, SCREENS), { path: '/pedidos', label: 'Pedidos' }))
check('validLink: a label is capped', () =>
  validLink({ path: '/pedidos', label: 'x'.repeat(200) }, SCREENS).label.length <= MAX_LINK_LABEL_CHARS)
for (const bad of ['//evil.example/x', 'https://evil.example/', '/usuarios', 'pedidos', '/pedidos ahora',
  '/a\\b', '', 42, null]) {
  check(`validLink refuses ${JSON.stringify(bad)}`, () => validLink({ path: bad, label: 'X' }, SCREENS) === null)
}
check('validLink refuses a non-object', () => validLink('/pedidos', SCREENS) === null)
check('linkChip: the chip opens the link', () =>
  same(linkChip({ path: '/pedidos', label: 'Pedidos' }, SCREENS), { href: '/pedidos', label: 'Pedidos' }))

// ── 3. Subjects ──────────────────────────────────────────────────────────────
check('subjectFromText: one SKU code', () =>
  same(subjectFromText('Pide 40 unidades de SKU-024 hoy.'), { kind: 'sku', id: 'SKU-024' }))
check('subjectFromText: "sku 24" as a recogniser writes it', () =>
  same(subjectFromText('cuánto queda del sku 24'), { kind: 'sku', id: 'SKU-24' }))
check('subjectFromText: one order number', () =>
  same(subjectFromText('La orden OC-000123 llega el martes.'), { kind: 'order', id: 'OC-000123' }))
check('subjectFromText: two codes are ambiguous → none', () =>
  subjectFromText('Pide SKU-024 y SKU-031.') === null)
check('subjectFromText: "SKUs" names nothing', () =>
  subjectFromText('Tienes 12 SKUs en rojo y el SKU que más vendió') === null)
check('subjectFromLink: ?sku= names the product', () =>
  same(subjectFromLink({ path: '/pronosticos?sku=SKU-024', label: 'x' }), { kind: 'sku', id: 'SKU-024' }))
check('subjectFromLink: /proveedores?focus= names the supplier', () =>
  same(subjectFromLink({ path: '/proveedores?focus=Acme', label: 'x' }), { kind: 'supplier', id: 'Acme' }))
check('subjectFromLink: a bare screen', () =>
  same(subjectFromLink({ path: '/pedidos', label: 'x' }), { kind: 'screen', id: '/pedidos' }))

// ── 4. The memory: where "vamos ahí" goes ────────────────────────────────────
check('memory: nothing said yet → no target, no context', () => {
  const m = new ConversationMemory()
  return m.target(SCREENS) === null && m.context() === undefined && m.history().length === 0
})
check('memory: an answer with a link → the link, with its SKU to bring into view', () => {
  const m = new ConversationMemory()
  m.noteAnswer('¿qué pido hoy?', 'Pide 40 de SKU-024.', { path: '/pronosticos?sku=SKU-024', label: 'Pronósticos' })
  return same(m.target(SCREENS),
    { path: '/pronosticos?sku=SKU-024', label: 'Pronósticos', focus: 'SKU-024', via: 'link' })
})
check('memory: a newer answer without a link drops the old link; its code is the subject', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q1', 'a1', { path: '/pedidos', label: 'Pedidos' })
  m.noteAnswer('¿y el aceite?', 'El SKU-031 tiene 12 días de cobertura.', null)
  const t = m.target(SCREENS)
  return m.lastLink() === null && t.via === 'subject' && t.focus === 'SKU-031'
    && t.path === '/pronosticos?sku=SKU-031'
})
check('memory: an answer that names nothing keeps the previous subject', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'La OC-000123 llega mañana.', null)
  m.noteAnswer('q2', 'Sí, a tiempo.', null)
  return same(m.lastSubject(), { kind: 'order', id: 'OC-000123' }) && m.target(SCREENS).path === '/pedidos'
})
check('memory: a command that opened a screen after the answer wins', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'Pide 40 de SKU-024.', { path: '/pronosticos?sku=SKU-024', label: 'Pronósticos' })
  m.noteCommand('ve a proveedores', [{ op: 'navigate', path: '/proveedores' }], [], '/compras')
  const t = m.target(SCREENS)
  return t.via === 'subject' && t.path === '/proveedores' && t.focus === undefined
})
check('memory: a click on a supplier row makes that supplier the subject', () => {
  const m = new ConversationMemory()
  const els = [{ r: 'e4', k: 'button', n: 'Ver detalle', c: 'Distribuidora Sur' }]
  m.noteCommand('ver el detalle de distribuidora sur', [{ op: 'click', ref: 'e4' }], els, '/proveedores')
  return same(m.lastSubject(), { kind: 'supplier', id: 'Distribuidora Sur' })
})
check('memory: "baja" changes nothing', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'La OC-000123 llega mañana.', null)
  m.noteCommand('baja', [{ op: 'scroll', to: 'down' }], [], '/pedidos')
  return same(m.lastSubject(), { kind: 'order', id: 'OC-000123' })
})
check('memory: a link to a screen this role cannot see is ignored', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'a', { path: '/usuarios', label: 'Usuarios' })
  return m.target(SCREENS) === null && m.linkTarget(SCREENS) === null
})
check('memory: history keeps the last MAX_HISTORY_TURNS turns, oldest first', () => {
  const m = new ConversationMemory()
  for (let i = 0; i < MAX_HISTORY_TURNS + 3; i++) m.noteAnswer(`q${i}`, `a${i}`, null)
  const h = m.history()
  return h.length === 2 * MAX_HISTORY_TURNS && h[0].content === 'q3' && h[h.length - 1].content === `a${MAX_HISTORY_TURNS + 2}`
})
check('memory: context() is capped to the contract', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'x'.repeat(5000), { path: '/pedidos', label: 'L'.repeat(500) })
  m.noteCommand('', [{ op: 'click', ref: 'e1' }], [{ r: 'e1', k: 'button', n: 'Ver', c: 'S'.repeat(300) }], '/proveedores')
  const c = m.context()
  return c.answer.length <= MAX_CONTEXT_ANSWER_CHARS && c.link.label.length <= MAX_LINK_LABEL_CHARS
    && c.subject.id.length <= MAX_SUBJECT_CHARS && c.link.path === '/pedidos'
})
check('memory: clear() forgets everything', () => {
  const m = new ConversationMemory()
  m.noteAnswer('q', 'Pide SKU-024.', { path: '/pedidos', label: 'Pedidos' })
  m.clear()
  return m.target(SCREENS) === null && m.context() === undefined && m.history().length === 0
})

// ── 5. Finding the subject's row ─────────────────────────────────────────────
const ROWS = [
  { r: 'e1', k: 'button', n: 'Ver', c: 'Distribuidora Sur' },
  { r: 'e2', k: 'button', n: 'Ver', c: 'Distribuidora Norte Ltda' },
  { r: 'e3', k: 'link', n: 'SKU-024 Aceite Vegetal 900ml' },
]
check('bestSubjectMatch: the exact row', () => bestSubjectMatch(ROWS, 'Distribuidora Sur')?.r === 'e1')
check('bestSubjectMatch: a code inside a name', () => bestSubjectMatch(ROWS, 'SKU-024')?.r === 'e3')
check('bestSubjectMatch: a near miss is no match', () => bestSubjectMatch(ROWS, 'Distribuidora Oeste') === null)

// ── 6. Screen text ───────────────────────────────────────────────────────────
// A fake DOM: `h(tag, attrs, ...children)`; a string child is a text node, so
// textContent is mixed content as a browser computes it, `children` holds the
// elements only and `childNodes` both, in order — like a real Element.
// `bare(...)` builds the same tree WITHOUT childNodes, for the fallback path.
function build(withNodes, tag, attrs = {}, ...content) {
  const children = content.filter(c => typeof c !== 'string')
  const node = {
    tagName: tag.toUpperCase(),
    nodeType: 1,
    nodeValue: null,
    getAttribute: name => (name in attrs ? String(attrs[name]) : null),
    children,
    get textContent() { return content.map(c => (typeof c === 'string' ? c : c.textContent)).join('') },
  }
  if (withNodes) node.childNodes = content.map(c => (typeof c === 'string' ? { nodeType: 3, nodeValue: c } : c))
  return node
}
const h = (...a) => build(true, ...a)
const bare = (...a) => build(false, ...a)
const screenOf = root => buildScreenText(extractScreen(root), MAX_SCREEN_CHARS)

const PAGE = h('div', {},
  h('h1', {}, 'Pronósticos'),
  h('ul', { role: 'listbox' },
    h('li', { role: 'option', 'aria-selected': 'true' }, 'SKU-024 Aceite Vegetal 900ml'),
    h('li', { role: 'option' }, 'SKU-031 Arroz 1kg')),
  h('section', {},
    h('h2', {}, 'Inventario'),
    h('div', {}, h('span', {}, 'Stock'), h('span', {}, '120 u')),
    h('p', {}, 'Cobertura ', h('b', {}, '12'), ' días'),
    h('button', {}, 'Recalcular')),
  h('nav', {}, h('a', { href: '/x' }, 'Menú lateral')),
  h('table', {},
    h('tr', {}, h('th', {}, 'SKU'), h('th', {}, 'Señal')),
    h('tr', {}, h('td', {}, 'SKU-024'), h('td', {}, 'Pedir ya')),
    h('tr', {}, h('td', {}, 'SKU-031'), h('td', {}, 'OK'))),
)
const pageText = screenOf(PAGE)
check('screen: title, selection, a label with its figure, mixed content, a table', () =>
  pageText.includes('Title: Pronósticos')
  && pageText.includes('Selected: SKU-024 Aceite Vegetal 900ml')
  && pageText.includes('# Inventario')
  && pageText.includes('Stock: 120 u')
  && pageText.includes('Cobertura 12 días')
  && pageText.includes('Table: SKU | Señal')
  && pageText.includes('SKU-024 | Pedir ya'))
check('screen: buttons and navigation are left out', () =>
  !pageText.includes('Recalcular') && !pageText.includes('Menú lateral'))

const FORM = h('div', {},
  h('h2', {}, 'Mi cuenta'),
  h('label', {}, 'Contraseña', h('input', { type: 'password', value: 'hunter2-secret' })),
  // React renders a textarea's initial value as its text child: textContent
  // would read it.
  h('div', {}, h('p', {}, 'Nota: ', h('span', {}, h('textarea', {}, 'texto-escrito-privado')), ' fin')),
  h('div', { contenteditable: 'true' }, 'borrador-en-editor'),
  h('div', { 'aria-hidden': 'true' }, 'oculto-aria'),
  h('div', { hidden: '' }, 'oculto-hidden'),
  h('div', { role: 'textbox' }, 'caja-de-texto'),
  h('p', {}, 'Tu llave: sk_live_abcdef1234567890 (cópiala ahora)'),
  h('p', {}, 'Token eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTYifQ.abcdefghijk usado'),
)
const formText = screenOf(FORM)
for (const secret of ['hunter2-secret', 'texto-escrito-privado', 'borrador-en-editor', 'oculto-aria',
  'oculto-hidden', 'caja-de-texto', 'abcdef1234567890', 'eyJhbGciOiJIUzI1NiJ9']) {
  check(`screen: "${secret}" never leaves the browser`, () => !formText.includes(secret))
}
check('screen: text next to a skipped field is still read', () => formText.includes('Nota:') && formText.includes('fin'))
// Without childNodes, mixed content is read from textContent — which would
// carry a textarea's text from any depth. Then only the elements are read.
// A table cell and a heading are read with textOf as a whole — where the
// fallback would bite.
const bareText = screenOf(bare('div', {},
  bare('div', {}, bare('p', {}, 'Nota: ', bare('span', {}, bare('textarea', {}, 'texto-escrito-privado')), ' fin')),
  bare('h2', {}, 'Resumen ', bare('div', {}, bare('input', {}, 'valor-de-input-privado'))),
  bare('table', {}, bare('tr', {},
    bare('td', {}, 'Nota ', bare('div', {}, bare('textarea', {}, 'celda-privada'))),
    bare('td', {}, 'SKU-024'))),
  bare('p', {}, 'Cobertura ', bare('b', {}, '12'), ' días')))
for (const secret of ['texto-escrito-privado', 'valor-de-input-privado', 'celda-privada']) {
  check(`screen (no childNodes): "${secret}" never leaks through textContent`, () => !bareText.includes(secret))
}
check('screen: a table cell next to a field reads its own words only', () => {
  const t = screenOf(h('div', {}, h('table', {}, h('tr', {},
    h('td', {}, 'Nota ', h('div', {}, h('textarea', {}, 'celda-privada'))), h('td', {}, 'SKU-024')))))
  return t.includes('Nota | SKU-024') && !t.includes('celda-privada')
})
check('screen (no childNodes): a nested field\'s text never leaks through textContent', () =>
  !bareText.includes('texto-escrito-privado'))
check('screen (no childNodes): mixed content with nothing skipped is read whole', () =>
  bareText.includes('Cobertura 12 días'))
check('screen: a selected tab is selected even though tabs are not text', () =>
  screenOf(h('div', {}, h('div', { role: 'tablist' },
    h('div', { role: 'tab', 'aria-selected': 'true' }, 'Semanal'),
    h('div', { role: 'tab' }, 'Mensual')), h('p', {}, 'Total 120'))).includes('Selected: Semanal'))
check('screen: a hidden selected option is not selected', () =>
  !screenOf(h('div', {}, h('ul', { role: 'listbox' },
    h('li', { role: 'option', 'aria-selected': 'true', 'aria-hidden': 'true' }, 'Oculta'),
    h('li', { role: 'option' }, 'Otra')))).includes('Oculta'))
check('screen: a redacted key keeps its prefix', () => formText.includes('sk_live_…'))
check('redactSecrets leaves ordinary text alone', () =>
  redactSecrets('SKU-024: 120 u, sk_live_ docs') === 'SKU-024: 120 u, sk_live_ docs')

// Budget: many sections, long tables — never over the cap, and every section's
// heading with its first line before any second line.
const BIG = h('div', {}, h('h1', {}, 'Panel'),
  ...Array.from({ length: 12 }, (_, i) => h('section', {},
    h('h2', {}, `Tarjeta ${i}`),
    ...Array.from({ length: 30 }, (_, j) => h('p', {}, `Tarjeta ${i} línea ${j}: ${'x'.repeat(40)} ${j}`)))))
const bigText = screenOf(BIG)
check('screen: never over MAX_SCREEN_CHARS', () => bigText.length <= MAX_SCREEN_CHARS && bigText.length > 1000)
check('screen: breadth first — every card heading before any card\'s third line', () => {
  const allHeadings = Array.from({ length: 12 }, (_, i) => `# Tarjeta ${i}`).every(x => bigText.includes(x))
  return allHeadings && !bigText.includes('línea 2:')
})
check('screen: a tiny budget still never exceeds it', () => buildScreenText(extractScreen(PAGE), 40).length <= 40)
check('screen: nothing to read → empty', () => screenOf(h('div', {}, h('button', {}, 'OK'))) === '')

check('selectedFromElements: active tab and select values, never a typed input', () =>
  same(selectedFromElements([
    { r: 'e1', k: 'tab', n: 'Pendientes', v: 'on' },
    { r: 'e2', k: 'tab', n: 'Aprobadas' },
    { r: 'e3', k: 'select', n: 'Periodo', v: 'Mensual' },
    { r: 'e4', k: 'input', n: 'Cantidad', v: '120' },
    { r: 'e5', k: 'search', n: 'Buscar', v: 'texto buscado' },
    { r: 'e6', k: 'select', n: 'Bodega', v: 'Norte', h: 1 },
  ]), ['Pendientes', 'Periodo: Mensual']))

for (const f of failures) console.log('FAIL', f)
console.log(`${passed}/${total} passed`)
process.exit(failures.length ? 1 : 0)
