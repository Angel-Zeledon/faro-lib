// Voice mode — the wake word ("stock"), the command window, who listens
// (the free browser recogniser vs the paid server transcription) and the
// daily AI ceiling. Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_wake.mjs
//
// The modules are TypeScript; a module hook transpiles them on import with
// the TypeScript compiler already in node_modules (same as voice_intent.mjs).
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
const { matchWakeWord, CommandGate, captureEngine, WINDOW_MS, WINDOW_HOLD_MS } = await import(`${lib}/wake.ts`)
const { readVoiceLimit, stillLimited, nextMidnight } = await import(`${lib}/voiceLimit.ts`)
const { resolveLocally } = await import(`${lib}/localIntent.ts`)

const CASES = []
const test = (name, fn) => CASES.push([name, fn])

// ── Wake word: what matches, and what is left to run ────────────────────────
const wakes = [
  ['stock', ''],
  ['Stock', ''],
  ['Stock.', ''],
  ['stock, ve a pedidos', 've a pedidos'],
  ['Stock, ve a pedidos.', 've a pedidos.'],
  ['STOCK ve a proveedores', 've a proveedores'],
  ['stok ve a pedidos', 've a pedidos'],
  ['stoc, baja', 'baja'],
  ['Estok, abre inventario', 'abre inventario'],
  ['estoc ve a pedidos', 've a pedidos'],
  ['Estock, busca arroz', 'busca arroz'],
  ['Stock AI, ve a pedidos', 've a pedidos'],
  ['stock IA ve a pedidos', 've a pedidos'],
  ['StockAI, abre compras', 'abre compras'],
  ['estocai ve a pedidos', 've a pedidos'],
  ['oye stock, ve a pedidos', 've a pedidos'],
  ['Oye, stock: baja', 'baja'],
  ['hey stock go to orders', 'go to orders'],
  ['Hey Stock AI, scroll down', 'scroll down'],
  ['ok stock, sí', 'sí'],
  ['Okay stock', ''],
  ['oi stock, vá para pedidos', 'vá para pedidos'],
  ['Stock, ¿qué tengo que pedir hoy?', '¿qué tengo que pedir hoy?'],
  ['¿Stock, qué tengo que pedir hoy?', '¿qué tengo que pedir hoy?'],
  ['  stock   ve a pedidos  ', 've a pedidos'],
  ['"Stock", ve a pedidos', 've a pedidos'],
  ['stock... ve a pedidos', 've a pedidos'],
]
for (const [said, rest] of wakes) {
  test(`wake: «${said}» → «${rest}»`, () => {
    const m = matchWakeWord(said)
    return m.matched === true && m.rest === rest
  })
}

const notWakes = [
  'stop',
  'Stop.',
  'para',
  'store',
  'esto ve a pedidos',
  'estoque do arroz',
  'stocks',
  'cuánto stock queda de arroz',
  've a pedidos stock',
  'how much stock do we have',
  'quanto estoque tem',
  'hey',
  'ok',
  'oye para',
  'el stock',
  'tock',
  '',
]
for (const said of notWakes) {
  test(`not a wake word: «${said}»`, () => {
    const m = matchWakeWord(said)
    return m.matched === false && m.rest === said.trim()
  })
}

// ── The gate: what is acted on ──────────────────────────────────────────────
// The provider classifies with resolveLocally and no screen in view.
const classify = lang => s => {
  const r = resolveLocally(s, lang, [], [])
  return r?.stop ? 'stop' : r?.hush ? 'hush' : r?.answer ?? null
}
const es = classify('es')
const en = classify('en')
const idle = (now, extra = {}) => ({ now, pendingConfirm: false, dialogOpen: false, speaking: false, ...extra })

test('gate: no wake word, nothing open → ignored', () => {
  const g = new CommandGate()
  return g.decide('ve a pedidos', idle(1000), es).kind === 'ignore'
})
test('gate: chatter in the room is ignored', () => {
  const g = new CommandGate()
  return ['hola cómo estás', 'cuánto stock queda', 'sí', 'no', 'ok'].every(s => g.decide(s, idle(0), es).kind === 'ignore')
})
test('gate: wake word + command runs the command, wake word stripped', () => {
  const g = new CommandGate()
  const d = g.decide('stock, ve a pedidos', idle(0), es)
  // The wake word starts a listening session: the next command needs no wake word.
  return d.kind === 'command' && d.text === 've a pedidos' && d.via === 'wake' && g.isOpen(0)
})
test('gate: wake word alone opens a window of WINDOW_MS', () => {
  const g = new CommandGate()
  const d = g.decide('Stock', idle(1000), es)
  return d.kind === 'open' && g.isOpen(1000) && g.remaining(1000) === WINDOW_MS && g.isOpen(1000 + WINDOW_MS - 1)
    && !g.isOpen(1000 + WINDOW_MS)
})
test('gate: the next utterance inside the window is the command', () => {
  const g = new CommandGate()
  g.decide('stock', idle(0), es)
  const d = g.decide('ve a proveedores', idle(3000), es)
  return d.kind === 'command' && d.text === 've a proveedores' && d.via === 'window'
})
// Owner (2026-11-10): "stock" starts listening and every command after it
// runs without the wake word; each command renews the session.
test('gate: a command renews the session, the next one needs no wake word', () => {
  const g = new CommandGate()
  g.decide('stock', idle(0), es)
  g.decide('ve a proveedores', idle(3000), es)
  const d = g.decide('baja', idle(3500), es)
  return g.isOpen(3000 + WINDOW_MS - 1) && d.kind === 'command' && d.text === 'baja'
})
test('gate: the session closes after WINDOW_MS with nothing said', () => {
  const g = new CommandGate()
  g.decide('stock, ve a pedidos', idle(0), es)
  return !g.isOpen(WINDOW_MS) && g.decide('baja', idle(WINDOW_MS + 1), es).kind === 'ignore'
})
test('gate: the window expires', () => {
  const g = new CommandGate()
  g.decide('stock', idle(0), es)
  return g.decide('ve a pedidos', idle(WINDOW_MS + 1), es).kind === 'ignore'
})
test('gate: the button opens a window (no wake word needed)', () => {
  const g = new CommandGate()
  g.open(500)
  const d = g.decide('¿qué tengo que pedir hoy?', idle(2000), es)
  return d.kind === 'command' && d.via === 'window' && d.text === '¿qué tengo que pedir hoy?'
})
test('gate: a wake word inside an open window is still stripped', () => {
  const g = new CommandGate()
  g.open(0)
  const d = g.decide('stock, baja', idle(100), es)
  return d.kind === 'command' && d.text === 'baja' && g.isOpen(101)
})
test('gate: speech inside the window holds it past WINDOW_MS', () => {
  const g = new CommandGate()
  g.open(0)
  g.hold(7000)
  const held = g.isOpen(WINDOW_MS + 5000) && g.isHeld(WINDOW_MS + 5000)
  const d = g.decide('ve a pedidos', idle(WINDOW_MS + 5000), es)
  return held && d.kind === 'command' && g.isOpen(WINDOW_MS + 5001)
})
test('gate: a hold is capped at WINDOW_HOLD_MS', () => {
  const g = new CommandGate()
  g.open(0); g.hold(1000)
  return g.isOpen(1000 + WINDOW_HOLD_MS - 1) && !g.isOpen(1000 + WINDOW_HOLD_MS)
})
test('gate: hold does nothing on a closed window', () => {
  const g = new CommandGate()
  g.hold(0)
  return !g.isOpen(0) && g.decide('ve a pedidos', idle(10), es).kind === 'ignore'
})
test('gate: "stock" again re-opens a fresh window', () => {
  const g = new CommandGate()
  g.decide('stock', idle(0), es)
  g.decide('stock', idle(7000), es)
  return g.isOpen(7000 + WINDOW_MS - 1)
})
test('gate: close() shuts the window', () => {
  const g = new CommandGate()
  g.open(0); g.close()
  return !g.isOpen(1) && g.remaining(1) === 0
})
test('gate: "para" turns off without the wake word', () => {
  const g = new CommandGate()
  return g.decide('para', idle(0), es).kind === 'stop'
})
test('gate: "stop" turns off without the wake word (en)', () => {
  const g = new CommandGate()
  return g.decide('stop', idle(0), en).kind === 'stop'
})
// Chrome's Spanish recogniser writes "stock" as "Stop" (owner, 2026-11-10):
// "stop" + a command is the wake word, "stop" + a stop/hush phrase is not.
test('gate: "Stop ve a pedidos" is the wake word plus a command', () => {
  const g = new CommandGate()
  const d = g.decide('Stop ve a pedidos', idle(0), es)
  return d.kind === 'command' && d.text === 've a pedidos'
})
test('gate: "stop listening" still turns voice mode off', () => {
  const g = new CommandGate()
  return g.decide('stop listening', idle(0), en).kind === 'stop'
})
test('gate: "stop talking" still only hushes', () => {
  const g = new CommandGate()
  const d = g.decide('stop talking', idle(0), en)
  return d.kind === 'command' && d.via === 'answer'
})
// Owner (2026-11-10): saying "stock" switched voice mode OFF — Chrome's
// Spanish recogniser wrote it "Stop". In es/pt a lone "stop" opens the session.
test('gate: a lone "Stop" in a Spanish app opens the session', () => {
  const g = new CommandGate()
  const d = g.decide('Stop.', idle(0, { lang: 'es' }), es)
  return d.kind === 'open' && g.isOpen(1)
})
test('gate: a lone "stop" in a Portuguese app opens the session', () => {
  const g = new CommandGate()
  return g.decide('stop', idle(0, { lang: 'pt' }), es).kind === 'open'
})
test('gate: a lone "stop" in an English app still turns off', () => {
  const g = new CommandGate()
  return g.decide('stop', idle(0, { lang: 'en' }), en).kind === 'stop'
})
test('gate: "para" still turns off a Spanish app', () => {
  const g = new CommandGate()
  return g.decide('para', idle(0, { lang: 'es' }), es).kind === 'stop'
})
test('gate: "stuck" and "estop" are the wake word too', () =>
  matchWakeWord('Stuck ve a pedidos').matched && matchWakeWord('estop, baja').rest === 'baja')
test('gate: "stop" in a Spanish session turns off too', () => {
  const g = new CommandGate()
  return g.decide('stop', idle(0), es).kind === 'stop' && !g.isOpen(0)
})
test('gate: "stock, para" turns off too', () => {
  const g = new CommandGate()
  return g.decide('stock, para', idle(0), es).kind === 'stop'
})
test('gate: stop inside a window closes it', () => {
  const g = new CommandGate()
  g.open(0)
  return g.decide('para', idle(100), es).kind === 'stop' && !g.isOpen(101)
})
test('gate: yes without wake word while a confirmation is pending', () => {
  const g = new CommandGate()
  const d = g.decide('sí', idle(0, { pendingConfirm: true }), es)
  return d.kind === 'command' && d.via === 'answer' && d.text === 'sí'
})
test('gate: no without wake word while a confirmation is pending', () => {
  const g = new CommandGate()
  const d = g.decide('no', idle(0, { pendingConfirm: true }), es)
  return d.kind === 'command' && d.via === 'answer'
})
test('gate: yes/no answer a ConfirmDialog without wake word', () => {
  const g = new CommandGate()
  return g.decide('confirmar', idle(0, { dialogOpen: true }), es).kind === 'command'
    && g.decide('cancelar', idle(0, { dialogOpen: true }), es).kind === 'command'
})
test('gate: other words while a confirmation is pending are ignored without wake word', () => {
  const g = new CommandGate()
  return g.decide('ve a pedidos', idle(0, { pendingConfirm: true }), es).kind === 'ignore'
})
test('gate: wake word while a confirmation is pending runs the new command', () => {
  const g = new CommandGate()
  const d = g.decide('stock, ve a pedidos', idle(0, { pendingConfirm: true }), es)
  return d.kind === 'command' && d.via === 'wake' && d.text === 've a pedidos'
})
test('gate: hush without wake word while an answer is spoken', () => {
  const g = new CommandGate()
  const d = g.decide('cállate', idle(0, { speaking: true }), es)
  return d.kind === 'command' && d.via === 'answer'
})
test('gate: yes with nothing pending needs the wake word', () => {
  const g = new CommandGate()
  return g.decide('sí', idle(0), es).kind === 'ignore'
})
test('gate: empty text is ignored and leaves the window alone', () => {
  const g = new CommandGate()
  g.open(0)
  return g.decide('   ', idle(10), es).kind === 'ignore' && g.isOpen(10)
})

// ── Who listens (every server clip costs) ───────────────────────────────────
const cap = (b, s, w, a) => captureEngine({ browserRecogniser: b, serverTranscription: s, windowOpen: w, awaitingAnswer: a })
test('capture: Chrome + OpenAI idle → the free browser recogniser spots the wake word', () => cap(true, true, false, false) === 'browser')
test('capture: Chrome + OpenAI in a window → the server captures the command', () => cap(true, true, true, false) === 'server')
test('capture: Chrome + OpenAI waiting for yes/no → the browser hears it (free)', () => cap(true, true, false, true) === 'browser')
test('capture: Firefox + OpenAI idle → nobody listens, no clip can be uploaded', () => cap(false, true, false, false) === null)
test('capture: Firefox + OpenAI in a window → server', () => cap(false, true, true, false) === 'server')
test('capture: Firefox + OpenAI waiting for yes/no → server', () => cap(false, true, false, true) === 'server')
test('capture: no OpenAI → the browser always', () =>
  cap(true, false, false, false) === 'browser' && cap(true, false, true, true) === 'browser')
test('capture: neither → nobody', () => cap(false, false, true, true) === null)

// ── Daily ceiling ───────────────────────────────────────────────────────────
const NOW = Date.UTC(2026, 10, 10, 15, 0, 0)
const RESET = '2026-11-11T06:00:00Z'
test('limit: voice_daily_limit_reached, kind ai', () => {
  const l = readVoiceLimit({ status: 429, code: 'voice_daily_limit_reached', params: { limit: 50, used: 50, kind: 'ai', resets_at: RESET } }, 'ai', NOW)
  return !!l && l.kind === 'ai' && l.limit === 50 && l.resetsAt === Date.parse(RESET)
})
test('limit: voice_daily_limit_reached, kind transcription from /voice/transcribe', () => {
  const l = readVoiceLimit({ status: 429, code: 'voice_daily_limit_reached', params: { limit: 200, used: 200, kind: 'transcription', resets_at: RESET } }, 'transcription', NOW)
  return !!l && l.kind === 'transcription' && l.limit === 200
})
test('limit: the kind in params wins over the endpoint', () => {
  const l = readVoiceLimit({ status: 429, code: 'voice_daily_limit_reached', params: { limit: 50, kind: 'ai' } }, 'transcription', NOW)
  return !!l && l.kind === 'ai'
})
test('limit: generic PLAN_LIMIT_REACHED reads max as the number', () => {
  const l = readVoiceLimit({ status: 403, code: 'PLAN_LIMIT_REACHED', params: { limit: 'voice_ai_daily', current: 50, max: 50 } }, 'ai', NOW)
  return !!l && l.kind === 'ai' && l.limit === 50 && l.resetsAt === nextMidnight(NOW)
})
test('limit: generic limit_reached naming transcription', () => {
  const l = readVoiceLimit({ status: 429, code: 'limit_reached', params: { limit: 'voice_transcription_daily', max: 100 } }, 'ai', NOW)
  return !!l && l.kind === 'transcription' && l.limit === 100
})
test('limit: no number → null limit; no resets_at → next local midnight', () => {
  const l = readVoiceLimit({ status: 429, code: 'voice_daily_limit_reached', params: {} }, 'ai', NOW)
  return !!l && l.limit === null && l.resetsAt === nextMidnight(NOW) && l.resetsAt > NOW
})
test('limit: a resets_at in the past is not trusted', () => {
  const l = readVoiceLimit({ code: 'voice_daily_limit_reached', params: { resets_at: '2020-01-01T00:00:00Z' } }, 'ai', NOW)
  return !!l && l.resetsAt === nextMidnight(NOW)
})
test('limit: other errors are not a ceiling', () =>
  readVoiceLimit({ status: 429, code: 'rate_limited', params: {} }, 'ai', NOW) === null
  && readVoiceLimit({ status: 502, code: 'voice_transcription_failed' }, 'transcription', NOW) === null
  && readVoiceLimit(null, 'ai', NOW) === null)
test('limit: stillLimited until it resets', () => {
  const l = readVoiceLimit({ code: 'voice_daily_limit_reached', params: { resets_at: RESET } }, 'ai', NOW)
  return stillLimited(l, NOW) && !stillLimited(l, Date.parse(RESET)) && !stillLimited(null, NOW)
})

// ── Run ─────────────────────────────────────────────────────────────────────
let passed = 0
const failures = []
for (const [name, fn] of CASES) {
  let ok = false
  try { ok = fn() === true } catch (e) { ok = false; console.log('  threw:', name, e?.message) }
  if (ok) passed++
  else failures.push(name)
}
for (const f of failures) console.log('FAIL', f)
console.log(`${passed}/${CASES.length} passed`)
process.exit(failures.length ? 1 : 0)
