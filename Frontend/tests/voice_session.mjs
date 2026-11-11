// Voice mode — the listening session (no wake word since 2026-11-11: the
// microphone button starts it, everything said is a command until it is
// turned off), the off phrases in every language, who listens (the free
// browser recogniser vs the paid server transcription) and the daily AI
// ceiling. Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_session.mjs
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
const { IdleClock, captureEngine, IDLE_MS, HOLD_MS } = await import(`${lib}/session.ts`)
const { readVoiceLimit, stillLimited, nextMidnight } = await import(`${lib}/voiceLimit.ts`)
const { resolveLocally } = await import(`${lib}/localIntent.ts`)

const CASES = []
const test = (name, fn) => CASES.push([name, fn])

// ── The idle deadline ───────────────────────────────────────────────────────
test('idle: a new clock is not running and never expires', () => {
  const c = new IdleClock()
  return !c.running() && !c.expired(1e12) && c.remaining(0) === 0
})
test('idle: renew runs IDLE_MS from now', () => {
  const c = new IdleClock()
  c.renew(1000)
  return c.running() && c.remaining(1000) === IDLE_MS && !c.expired(1000 + IDLE_MS - 1) && c.expired(1000 + IDLE_MS)
})
test('idle: IDLE_MS is the 30 s the command window had', () => IDLE_MS === 30_000)
test('idle: every utterance renews it (a command at 20 s pushes the deadline)', () => {
  const c = new IdleClock()
  c.renew(0)
  c.renew(20_000)
  return !c.expired(IDLE_MS + 5_000) && c.expired(20_000 + IDLE_MS)
})
test('idle: speech holds it past IDLE_MS until the words land', () => {
  const c = new IdleClock()
  c.renew(0)
  c.hold(7_000)
  return !c.expired(IDLE_MS + 5_000) && c.remaining(IDLE_MS + 5_000) > 0
})
test('idle: a hold is capped at HOLD_MS and is longer than IDLE_MS', () => {
  const c = new IdleClock()
  c.renew(0); c.hold(1_000)
  return HOLD_MS > IDLE_MS && !c.expired(1_000 + HOLD_MS - 1) && c.expired(1_000 + HOLD_MS)
})
test('idle: one hold per renewal (a second partial does not push it again)', () => {
  const c = new IdleClock()
  c.renew(0); c.hold(1_000); c.hold(40_000)
  return c.expired(1_000 + HOLD_MS)
})
test('idle: a renewal allows a new hold', () => {
  const c = new IdleClock()
  c.renew(0); c.hold(1_000); c.renew(10_000); c.hold(20_000)
  return !c.expired(20_000 + HOLD_MS - 1) && c.expired(20_000 + HOLD_MS)
})
test('idle: hold does nothing when not running or already expired', () => {
  const a = new IdleClock()
  a.hold(0)
  const b = new IdleClock()
  b.renew(0); b.hold(IDLE_MS + 1)
  return !a.running() && b.expired(IDLE_MS + 1)
})
test('idle: stop() ends it', () => {
  const c = new IdleClock()
  c.renew(0); c.stop()
  return !c.running() && !c.expired(1e9) && c.remaining(1) === 0
})

// ── What turns voice mode off, in every language ────────────────────────────
// The provider reads each final utterance with resolveLocally and no screen in
// view: `stop` switches voice mode off, `hush` only stops the spoken answer.
// The off and hush lists are matched in every language, so a lone "stop" (how
// Chrome's Spanish recogniser also writes "stock") switches voice OFF in es,
// en and pt alike — there is no wake word for it to be mistaken for.
const kind = (s, lang) => {
  const r = resolveLocally(s, lang, [], [])
  return r?.stop ? 'stop' : r?.hush ? 'hush' : r?.answer ?? null
}
for (const lang of ['es', 'en', 'pt']) {
  for (const said of ['stop', 'Stop.', 'para', 'apaga la voz', 'stop listening', 'turn off voice', 'pare', 'desliga a voz']) {
    test(`off: «${said}» turns voice mode off (${lang})`, () => kind(said, lang) === 'stop')
  }
  for (const said of ['cállate', 'stop talking', 'silencio', 'cala a boca']) {
    test(`hush: «${said}» only stops the answer (${lang})`, () => kind(said, lang) === 'hush')
  }
}
// Commands are not mistaken for an off phrase: everything said while voice
// mode is on is a command, so these must go on to the resolver.
for (const [said, lang] of [
  ['ve a pedidos', 'es'], ['¿qué tengo que pedir hoy?', 'es'], ['cuánto stock queda de arroz', 'es'],
  ['go to orders', 'en'], ['stock', 'es'], ['stock', 'en'], ['vá para pedidos', 'pt'],
]) {
  test(`not an off phrase: «${said}» (${lang})`, () => kind(said, lang) !== 'stop' && kind(said, lang) !== 'hush')
}

// ── Who listens (every server clip costs) ───────────────────────────────────
const cap = (b, s) => captureEngine({ browserRecogniser: b, serverTranscription: s })
test('capture: Chrome + OpenAI → the server (clips only while the user speaks)', () => cap(true, true) === 'server')
test('capture: Firefox + OpenAI → the server', () => cap(false, true) === 'server')
test('capture: Chrome, no OpenAI (or over its day) → the free browser recogniser', () => cap(true, false) === 'browser')
test('capture: neither → nobody', () => cap(false, false) === null)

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
