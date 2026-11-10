// Voice mode — the zero-token resolver and the LLM pre-ranker, against real
// utterances in es/en/pt. Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_intent.mjs
//
// The modules are TypeScript; a module hook transpiles them on import with
// the TypeScript compiler already in node_modules (no build, no bundler).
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
const { resolveLocally } = await import(`${lib}/localIntent.ts`)
const { rankForLlm } = await import(`${lib}/rank.ts`)
const { LOCAL_CONFIDENCE } = await import(`${lib}/contract.ts`)

// ── Fixture: a /compras-like screen ─────────────────────────────────────────
const E = [
  { r: 'e1', k: 'link', n: 'Panel de compras' },
  { r: 'e2', k: 'link', n: 'Pedidos' },
  { r: 'e3', k: 'link', n: 'Proveedores' },
  { r: 'e4', k: 'heading', n: 'Panel de compras' },
  { r: 'e5', k: 'search', n: 'Buscar producto o SKU' },
  { r: 'e6', k: 'tab', n: 'Pendientes', v: 'on' },
  { r: 'e7', k: 'tab', n: 'Aprobadas' },
  { r: 'e8', k: 'tab', n: 'Rechazadas' },
  { r: 'e9', k: 'select', n: 'Periodo', v: 'Semanal', o: ['Diario', 'Semanal', 'Mensual'] },
  { r: 'e10', k: 'select', n: 'Bodega', v: 'Central', o: ['Central', 'Norte', 'Sur'] },
  { r: 'e11', k: 'button', n: 'Aprobar todo' },
  { r: 'e12', k: 'heading', n: 'Pedir ya' },
  { r: 'e13', k: 'button', n: 'Aprobar', c: 'Aceite Vegetal 1L' },
  { r: 'e14', k: 'button', n: 'Rechazar', c: 'Aceite Vegetal 1L' },
  { r: 'e15', k: 'button', n: 'Aprobar', c: 'Arroz Diana 500g' },
  { r: 'e16', k: 'button', n: 'Rechazar', c: 'Arroz Diana 500g' },
  { r: 'e17', k: 'button', n: 'Aprobar', c: 'Azúcar Manuelita 1kg', h: 1 },
  { r: 'e18', k: 'button', n: 'Rechazar', c: 'Azúcar Manuelita 1kg', h: 1 },
  { r: 'e19', k: 'heading', n: 'Pedir pronto', h: 1 },
  { r: 'e20', k: 'input', n: 'Cantidad a pedir', c: 'Arroz Diana 500g', v: '120' },
  { r: 'e21', k: 'button', n: 'Generar orden de compra', d: 1 },
  { r: 'e22', k: 'checkbox', n: 'Solo urgentes', v: 'off' },
  { r: 'e23', k: 'button', n: 'Exportar CSV' },
  { r: 'e24', k: 'heading', n: 'Picos de demanda', h: 1 },
  { r: 'e25', k: 'button', n: 'Calcular plan' },
  { r: 'e26', k: 'switch', n: 'Mostrar costos', v: 'off' },
]
const SCREENS_ES = [
  { p: '/compras', n: 'Panel de compras' }, { p: '/asistente', n: 'Asistente IA' },
  { p: '/pronosticos', n: 'Pronósticos' }, { p: '/pedidos', n: 'Pedidos' },
  { p: '/inventario', n: 'Inventario' }, { p: '/proveedores', n: 'Proveedores' },
  { p: '/configuracion', n: 'Configuración' }, { p: '/configurar-inventario', n: 'Configurar inventario' },
  { p: '/historial', n: 'Historial' }, { p: '/escenarios', n: 'Escenarios' }, { p: '/mi-cuenta', n: 'Mi cuenta' },
  { p: '/usuarios', n: 'Usuarios' }, { p: '/ventas', n: 'Mis ventas' },
]
const SCREENS_EN = [
  { p: '/compras', n: 'Purchasing Panel' }, { p: '/pedidos', n: 'Orders' }, { p: '/inventario', n: 'Inventory' },
  { p: '/proveedores', n: 'Suppliers' }, { p: '/pronosticos', n: 'Forecasts' }, { p: '/configuracion', n: 'Settings' },
  { p: '/historial', n: 'History' }, { p: '/usuarios', n: 'Users' }, { p: '/mi-cuenta', n: 'My account' },
]
const SCREENS_PT = [
  { p: '/compras', n: 'Painel de compras' }, { p: '/pedidos', n: 'Pedidos' }, { p: '/inventario', n: 'Estoque' },
  { p: '/proveedores', n: 'Fornecedores' }, { p: '/pronosticos', n: 'Previsões' }, { p: '/configuracion', n: 'Configurações' },
  { p: '/historial', n: 'Histórico' },
]
const EN_ELEMENTS = [
  { r: 'e1', k: 'search', n: 'Search product or SKU' },
  { r: 'e2', k: 'tab', n: 'Pending', v: 'on' },
  { r: 'e3', k: 'tab', n: 'Approved' },
  { r: 'e4', k: 'select', n: 'Period', o: ['Daily', 'Weekly', 'Monthly'] },
  { r: 'e5', k: 'button', n: 'Approve', c: 'Vegetable Oil 1L' },
  { r: 'e6', k: 'button', n: 'Reject', c: 'Vegetable Oil 1L' },
  { r: 'e7', k: 'button', n: 'Approve', c: 'Rice 500g' },
  { r: 'e8', k: 'button', n: 'Reject', c: 'Rice 500g' },
  { r: 'e9', k: 'heading', n: 'Order now' },
  { r: 'e10', k: 'button', n: 'Generate purchase order', d: 1 },
  { r: 'e11', k: 'input', n: 'Order quantity', c: 'Rice 500g' },
]
const PT_ELEMENTS = [
  { r: 'e1', k: 'search', n: 'Pesquisar produto ou SKU' },
  { r: 'e2', k: 'tab', n: 'Pendentes', v: 'on' },
  { r: 'e3', k: 'tab', n: 'Aprovadas' },
  { r: 'e4', k: 'select', n: 'Período', o: ['Diário', 'Semanal', 'Mensal'] },
  { r: 'e5', k: 'button', n: 'Aprovar', c: 'Óleo Vegetal 1L' },
  { r: 'e6', k: 'button', n: 'Rejeitar', c: 'Óleo Vegetal 1L' },
  { r: 'e7', k: 'button', n: 'Aprovar', c: 'Arroz Tio João 1kg' },
  { r: 'e8', k: 'button', n: 'Rejeitar', c: 'Arroz Tio João 1kg' },
  { r: 'e9', k: 'heading', n: 'Pedir agora' },
  { r: 'e10', k: 'input', n: 'Quantidade', c: 'Arroz Tio João 1kg' },
]

const FIX = {
  es: { els: E, screens: SCREENS_ES },
  en: { els: EN_ELEMENTS, screens: SCREENS_EN },
  pt: { els: PT_ELEMENTS, screens: SCREENS_PT },
}

// expect:
//   { step }          → confident (>= LOCAL_CONFIDENCE) and exactly this one step
//   { stop: true }    / { answer: 'yes'|'no' }
//   { low: true }     → not confident (null or < LOCAL_CONFIDENCE): the LLM decides
//   notRef: 'eN'      → whatever comes back never targets this (disabled) ref
const CASES = [
  // stop / answers
  ['es', 'para', { stop: true }],
  ['es', 'Detente.', { stop: true }],
  ['es', 'apaga la voz', { stop: true }],
  ['en', 'stop', { stop: true }],
  ['pt', 'pare', { stop: true }],
  ['es', 'Sí', { answer: 'yes' }],
  ['es', 'sí, hazlo', { answer: 'yes' }],
  ['es', 'dale', { answer: 'yes' }],
  ['es', 'confirma por favor', { answer: 'yes' }],
  ['en', 'yes please', { answer: 'yes' }],
  ['pt', 'sim', { answer: 'yes' }],
  ['es', 'no', { answer: 'no' }],
  ['es', 'Cancela', { answer: 'no' }],
  ['en', 'nope', { answer: 'no' }],
  ['pt', 'não', { answer: 'no' }],
  // navigation
  ['es', 've a proveedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['es', 'Abre Pronósticos', { step: { op: 'navigate', path: '/pronosticos' } }],
  ['es', 'muéstrame el historial', { step: { op: 'navigate', path: '/historial' } }],
  ['es', 'proveedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['es', 'llévame a configuración de inventario', { step: { op: 'navigate', path: '/configurar-inventario' } }],
  ['es', 'ir a mis ventas por favor', { step: { op: 'navigate', path: '/ventas' } }],
  ['es', 've a provedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['en', 'go to suppliers', { step: { op: 'navigate', path: '/proveedores' } }],
  ['en', 'open my account', { step: { op: 'navigate', path: '/mi-cuenta' } }],
  ['en', 'show me the forecasts', { step: { op: 'navigate', path: '/pronosticos' } }],
  ['pt', 'vá para fornecedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['pt', 'abra o estoque', { step: { op: 'navigate', path: '/inventario' } }],
  // back
  ['es', 'atrás', { step: { op: 'back' } }],
  ['es', 'regresa', { step: { op: 'back' } }],
  ['en', 'go back', { step: { op: 'back' } }],
  ['pt', 'voltar', { step: { op: 'back' } }],
  // scroll
  ['es', 'baja', { step: { op: 'scroll', to: 'down' } }],
  ['es', 'más abajo', { step: { op: 'scroll', to: 'down' } }],
  ['es', 'sube un poco', { step: { op: 'scroll', to: 'up' } }],
  ['es', 've al inicio', { step: { op: 'scroll', to: 'top' } }],
  ['es', 'baja hasta abajo', { step: { op: 'scroll', to: 'bottom' } }],
  ['es', 'al final de la página', { step: { op: 'scroll', to: 'bottom' } }],
  ['en', 'scroll down', { step: { op: 'scroll', to: 'down' } }],
  ['en', 'go to the top', { step: { op: 'scroll', to: 'top' } }],
  ['pt', 'desce', { step: { op: 'scroll', to: 'down' } }],
  ['pt', 'rola para cima', { step: { op: 'scroll', to: 'up' } }],
  ['es', 'baja hasta picos de demanda', { step: { op: 'scroll', ref: 'e24' } }],
  ['es', 've a la sección pedir pronto', { step: { op: 'scroll', ref: 'e19' } }],
  ['es', 'sube hasta pedir ya', { step: { op: 'scroll', ref: 'e12' } }],
  ['es', 'oye, ve a inventario por favor', { step: { op: 'navigate', path: '/inventario' } }],
  ['es', 'rechazar azúcar', { step: { op: 'click', ref: 'e18' } }],
  ['en', 'orders', { step: { op: 'navigate', path: '/pedidos' } }],
  ['en', 'scroll to order now', { step: { op: 'scroll', ref: 'e9' } }],
  // click with context
  ['es', 'aprueba el aceite vegetal', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'aprobar aceite vegetal', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'rechaza el arroz', { step: { op: 'click', ref: 'e16' } }],
  ['es', 'haz clic en aprobar del azúcar', { step: { op: 'click', ref: 'e17' } }],
  ['es', 'pulsa aprobar todo', { step: { op: 'click', ref: 'e11' } }],
  ['es', 'calcular plan', { step: { op: 'click', ref: 'e25' } }],
  ['es', 'exportar csv', { step: { op: 'click', ref: 'e23' } }],
  ['es', 'abre la pestaña aprobadas', { step: { op: 'click', ref: 'e7' } }],
  ['es', 'marca solo urgentes', { step: { op: 'click', ref: 'e22' } }],
  ['es', 'aprueba el primero', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'aprueba el último', { step: { op: 'click', ref: 'e17' } }],
  ['en', 'approve the vegetable oil', { step: { op: 'click', ref: 'e5' } }],
  ['en', 'click reject on rice', { step: { op: 'click', ref: 'e8' } }],
  ['pt', 'aprove o óleo vegetal', { step: { op: 'click', ref: 'e5' } }],
  ['pt', 'clique em rejeitar do arroz', { step: { op: 'click', ref: 'e8' } }],
  // ambiguity: several equal "Aprobar" buttons and no product named
  ['es', 'aprobar', { low: true }],
  ['es', 'pulsa rechazar', { low: true }],
  ['en', 'approve', { low: true }],
  // disabled: never targeted, never confident
  ['es', 'genera la orden de compra', { low: true, notRef: 'e21' }],
  ['es', 'pulsa generar orden de compra', { low: true, notRef: 'e21' }],
  ['en', 'click generate purchase order', { low: true, notRef: 'e10' }],
  // fill / search
  ['es', 'busca aceite', { step: { op: 'fill', ref: 'e5', text: 'aceite' } }],
  ['es', 'busca el Arroz Diana', { step: { op: 'fill', ref: 'e5', text: 'Arroz Diana' } }],
  ['es', 'escribe diez en cantidad a pedir', { step: { op: 'fill', ref: 'e20', text: '10' } }],
  ['es', 'pon 250 en la cantidad', { step: { op: 'fill', ref: 'e20', text: '250' } }],
  ['es', 'cambia la cantidad a veinte y cinco', { step: { op: 'fill', ref: 'e20', text: '25' } }],
  ['en', 'search for rice', { step: { op: 'fill', ref: 'e1', text: 'rice' } }],
  ['en', 'type 40 in order quantity', { step: { op: 'fill', ref: 'e11', text: '40' } }],
  ['pt', 'pesquise óleo', { step: { op: 'fill', ref: 'e1', text: 'óleo' } }],
  ['pt', 'digite trinta na quantidade', { step: { op: 'fill', ref: 'e10', text: '30' } }],
  // select
  ['es', 'selecciona mensual en periodo', { step: { op: 'select', ref: 'e9', option: 'Mensual' } }],
  ['es', 'elige la bodega norte', { step: { op: 'select', ref: 'e10', option: 'Norte' } }],
  ['es', 'elige diario', { step: { op: 'select', ref: 'e9', option: 'Diario' } }],
  ['es', 'cambia el periodo a mensual', { step: { op: 'select', ref: 'e9', option: 'Mensual' } }],
  ['en', 'set period to monthly', { step: { op: 'select', ref: 'e4', option: 'Monthly' } }],
  ['en', 'choose weekly', { step: { op: 'select', ref: 'e4', option: 'Weekly' } }],
  ['pt', 'selecione mensal', { step: { op: 'select', ref: 'e4', option: 'Mensal' } }],
  // nothing to do with the screen
  ['es', 'qué tiempo hace en Bogotá', { low: true }],
  ['en', 'tell me a joke', { low: true }],
]

let passed = 0
const failures = []
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

for (const [lang, utterance, expect] of CASES) {
  const { els, screens } = FIX[lang]
  const res = resolveLocally(utterance, lang, els, screens)
  let ok = true
  let why = ''
  if (expect.stop) { ok = !!res?.stop; why = 'expected stop' }
  else if (expect.answer) { ok = res?.answer === expect.answer; why = `expected answer ${expect.answer}` }
  else if (expect.low) {
    ok = !res || res.confidence < LOCAL_CONFIDENCE
    why = 'expected low confidence or null'
  } else {
    ok = !!res && res.confidence >= LOCAL_CONFIDENCE && res.steps.length === 1 && same(res.steps[0], expect.step)
    why = `expected ${JSON.stringify(expect.step)} with confidence >= ${LOCAL_CONFIDENCE}`
  }
  if (ok && expect.notRef && res) {
    ok = !res.steps.some(s => s.ref === expect.notRef)
    why = `disabled ${expect.notRef} must never be targeted`
  }
  // Never a disabled ref, whatever the case expects.
  if (ok && res) {
    const disabled = new Set(els.filter(e => e.d === 1).map(e => e.r))
    if (res.steps.some(s => s.ref && disabled.has(s.ref))) { ok = false; why = 'returned a disabled ref' }
  }
  if (ok) passed++
  else failures.push(`[${lang}] "${utterance}": ${why}; got ${JSON.stringify(res)}`)
}

// ── rankForLlm ──────────────────────────────────────────────────────────────
const RANK = []
const many = Array.from({ length: 200 }, (_, i) => ({ r: `x${i + 1}`, k: 'button', n: `Acción ${i + 1}`, ...(i % 3 ? { h: 1 } : {}) }))
const withTarget = [...many.slice(0, 150), { r: 'tgt', k: 'button', n: 'Aprobar', c: 'Aceite Vegetal 1L', h: 1 }, ...many.slice(150)]
RANK.push(['the match comes first', () => rankForLlm('aprueba el aceite vegetal', withTarget, 60)[0].r === 'tgt'])
RANK.push(['at most max', () => rankForLlm('aprueba', withTarget, 60).length === 60])
RANK.push(['default max is MAX_LLM_ELEMENTS', () => rankForLlm('hola', withTarget).length === 60])
RANK.push(['visible before hidden in the filler', () => {
  const out = rankForLlm('zzz', withTarget, 100)
  const firstHidden = out.findIndex(e => e.h === 1)
  return firstHidden > 0 && out.slice(firstHidden).every(e => e.h === 1)
}])
RANK.push(['stable: same input, same output', () => same(rankForLlm('aprobar arroz', E, 10), rankForLlm('aprobar arroz', E, 10))])
RANK.push(['the named product outranks its siblings', () => {
  const out = rankForLlm('rechaza el arroz', E, 5).map(e => e.r)
  return out[0] === 'e16'
}])
RANK.push(['nothing lost when everything fits', () => rankForLlm('x', E, 100).length === E.length])
RANK.push(['an option word ranks its select', () => rankForLlm('mensual', E, 3).some(e => e.r === 'e9')])

for (const [name, fn] of RANK) {
  let ok = false
  try { ok = fn() } catch (e) { ok = false }
  if (ok) passed++
  else failures.push(`rank: ${name}`)
}

const total = CASES.length + RANK.length
for (const f of failures) console.log('FAIL', f)
console.log(`${passed}/${total} passed`)
process.exit(failures.length ? 1 : 0)
