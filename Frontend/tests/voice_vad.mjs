// Voice mode — server transcription's pure parts: the voice-activity
// detector (fed synthetic loudness sequences), the hints builder and the
// recording-format choice. Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_vad.mjs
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
const vad = await import(`${lib}/vad.ts`)
const { buildHints, HINT_MAX_CHARS, looksLikeHintEcho } = await import(`${lib}/hints.ts`)
const { MAX_HINTS, MAX_CLIP_SECONDS } = await import(`${lib}/contract.ts`)
const {
  createVad, rmsOf, pickMimeType, clipFileName,
  VAD_TICK_MS: TICK, CALIBRATION_MS, START_MS, PRE_ROLL_MS, END_SILENCE_MS, MIN_SPEECH_MS, MAX_SPEECH_MS,
} = vad

// ── Synthetic loudness ──────────────────────────────────────────────────────
// A sequence is a list of [durationMs, rms] segments, sampled every TICK.
const QUIET = 0.004
const VOICE = 0.08

function run(segments, options) {
  const v = createVad(options)
  const events = []
  let t = 0
  for (const [ms, level] of segments) {
    const end = t + ms
    for (; t < end; t += TICK) {
      const rms = typeof level === 'function' ? level(t) : level
      for (const e of v.push(rms, t)) events.push(e)
    }
  }
  return { v, events, starts: events.filter(e => e.type === 'start'), ends: events.filter(e => e.type === 'end') }
}

/** Calibration (quiet) and a little idle time first. */
const CAL = [[CALIBRATION_MS + 100, QUIET]]
const near = (a, b, tol = TICK) => Math.abs(a - b) <= tol

const CASES = []
const test = (name, fn) => CASES.push([name, fn])

test('one utterance: one start, one end, kept', () => {
  const { starts, ends } = run([...CAL, [1200, VOICE], [1500, QUIET]])
  return starts.length === 1 && ends.length === 1 && ends[0].keep && ends[0].reason === 'silence'
})

test('start fires START_MS after the onset', () => {
  const { starts } = run([...CAL, [1200, VOICE], [1500, QUIET]])
  const s = starts[0]
  return s.at - s.onsetAt >= START_MS && s.at - s.onsetAt < START_MS + TICK && near(s.onsetAt, CALIBRATION_MS + 100)
})

test('pre-roll: the clip starts PRE_ROLL_MS before the onset', () => {
  const { starts } = run([...CAL, [1200, VOICE], [1500, QUIET]])
  return starts[0].clipStartAt === starts[0].onsetAt - PRE_ROLL_MS
})

test('end fires END_SILENCE_MS after the last voice', () => {
  const { starts, ends } = run([...CAL, [1200, VOICE], [1500, QUIET]])
  const lastVoice = starts[0].onsetAt + 1200 - TICK
  return near(ends[0].at, lastVoice + END_SILENCE_MS) && near(ends[0].speechMs, 1200 - TICK)
})

test('nothing during calibration, however loud', () => {
  const { events } = run([[CALIBRATION_MS - TICK, VOICE]])
  return events.length === 0
})

test('silence only: no event at all', () => {
  const { events } = run([...CAL, [5000, QUIET]])
  return events.length === 0
})

test('a click shorter than START_MS never starts', () => {
  const { events } = run([...CAL, [90, VOICE], [1500, QUIET]])
  return events.length === 0
})

test('a burst under MIN_SPEECH_MS starts but is not kept', () => {
  const { starts, ends } = run([...CAL, [210, VOICE], [1500, QUIET]])
  return starts.length === 1 && ends.length === 1 && ends[0].keep === false && ends[0].speechMs < MIN_SPEECH_MS
})

test('just over MIN_SPEECH_MS is kept', () => {
  const { ends } = run([...CAL, [MIN_SPEECH_MS + 2 * TICK, VOICE], [1500, QUIET]])
  return ends.length === 1 && ends[0].keep
})

test('a pause shorter than END_SILENCE_MS does not split the utterance', () => {
  const { starts, ends } = run([...CAL, [500, VOICE], [END_SILENCE_MS - 200, QUIET], [500, VOICE], [1500, QUIET]])
  return starts.length === 1 && ends.length === 1 && ends[0].speechMs > 1000
})

test('a pause longer than END_SILENCE_MS makes two utterances', () => {
  const { starts, ends } = run([...CAL, [500, VOICE], [END_SILENCE_MS + 300, QUIET], [500, VOICE], [1500, QUIET]])
  return starts.length === 2 && ends.length === 2 && ends.every(e => e.keep)
})

test('a softer tail above the release threshold keeps the utterance going', () => {
  // Above threshold × release, below the threshold itself: still speech.
  const { ends } = run([...CAL, [400, VOICE], [600, 0.01], [1500, QUIET]])
  return ends.length === 1 && ends[0].speechMs >= 900
})

test('a one-tick dip during the onset does not cancel it', () => {
  const { starts } = run([...CAL, [90, VOICE], [TICK, QUIET], [600, VOICE], [1500, QUIET]])
  return starts.length === 1 && near(starts[0].onsetAt, CALIBRATION_MS + 100)
})

// Speech with short pauses between words, never 700 ms of silence.
const talking = t => (Math.floor(t / 300) % 3 === 2 ? QUIET : VOICE)

test('max length: cut at MAX_SPEECH_MS, reason max', () => {
  const { starts, ends } = run([...CAL, [MAX_SPEECH_MS + 2000, talking], [1500, QUIET]])
  const first = ends[0]
  return first.reason === 'max' && near(first.at - starts[0].onsetAt, MAX_SPEECH_MS) && first.keep
})

test('max length fits the clip limit with the pre-roll and the silence tail', () =>
  MAX_SPEECH_MS + PRE_ROLL_MS + END_SILENCE_MS <= MAX_CLIP_SECONDS * 1000)

test('speech that goes on after a max cut is heard again', () => {
  const { starts, ends } = run([...CAL, [MAX_SPEECH_MS + 3000, talking], [1500, QUIET]])
  return starts.length === 2 && ends.length === 2 && ends[1].reason === 'silence'
})

test('steady noise: one max-length clip, then it stops counting as speech', () => {
  const { starts, ends, v } = run([...CAL, [MAX_SPEECH_MS * 2 + 5000, 0.05]])
  return starts.length === 1 && ends.length === 1 && ends[0].reason === 'max' && v.threshold > 0.05
})

test('the floor follows the room down (calibrated while someone talked)', () => {
  const { starts } = run([[CALIBRATION_MS + 100, 0.06], [2000, 0.003], [800, 0.05], [1500, 0.003]])
  return starts.length === 1
})

test('the floor follows slow noise up without starting', () => {
  const { starts, v } = run([...CAL, [6000, 0.009]])
  return starts.length === 0 && v.floor > 0.006
})

test('speech over a raised floor is still heard', () => {
  const { starts } = run([...CAL, [6000, 0.009], [800, 0.12], [1500, 0.009]])
  return starts.length === 1
})

test('forceEnd ends speech with reason forced; idle it does nothing', () => {
  const v = createVad()
  let t = 0
  for (; t < CALIBRATION_MS + 100; t += TICK) v.push(QUIET, t)
  const idle = v.forceEnd(t)
  for (const stop = t + 600; t < stop; t += TICK) v.push(VOICE, t)
  const ended = v.forceEnd(t)
  return idle.length === 0 && ended.length === 1 && ended[0].reason === 'forced' && ended[0].keep && v.state === 'idle'
})

test('reset drops an utterance without an event', () => {
  const v = createVad()
  let t = 0
  for (; t < CALIBRATION_MS + 100; t += TICK) v.push(QUIET, t)
  for (const stop = t + 600; t < stop; t += TICK) v.push(VOICE, t)
  v.reset()
  const out = []
  for (const stop = t + 1500; t < stop; t += TICK) out.push(...v.push(QUIET, t))
  return out.length === 0 && v.state === 'idle'
})

test('garbage readings count as silence', () => {
  const { events } = run([...CAL, [600, NaN], [600, -1], [600, Infinity]])
  return events.length === 0
})

test('rmsOf', () => near(rmsOf([0.5, -0.5, 0.5, -0.5]), 0.5, 1e-9) && rmsOf([]) === 0)

// ── Hints ───────────────────────────────────────────────────────────────────
const E = [
  { r: 'e1', k: 'link', n: 'Pedidos' },
  { r: 'e2', k: 'button', n: 'Aprobar', c: 'Aceite Vegetal 1L' },
  { r: 'e3', k: 'button', n: 'Aprobar', c: 'Azúcar Manuelita 1kg' },
  { r: 'e4', k: 'button', n: 'Rechazar', c: 'azucar manuelita 1KG' },
  { r: 'e5', k: 'input', n: '12' },
  { r: 'e6', k: 'heading', n: '—' },
  { r: 'e7', k: 'button', n: '$ 1.200,00' },
  { r: 'e8', k: 'heading', n: 'Distribuidora Centroamericana de Abarrotes y Productos' },
]
const S = [{ p: '/pedidos', n: 'pedidos' }, { p: '/pronosticos', n: 'Pronósticos' }]

test('hints: contexts first, then headings, then screens — never control labels', () => {
  const h = buildHints(E, S)
  return h[0] === 'Aceite Vegetal 1L' && h[1] === 'Azúcar Manuelita 1kg' && h[h.length - 1] === 'Pronósticos'
    && !h.includes('Aprobar') && !h.includes('Rechazar')
})
test('hints: duplicates dropped ignoring case and accents', () => {
  const h = buildHints(E, S)
  const fold = s => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
  return new Set(h.map(fold)).size === h.length && h.filter(x => fold(x) === 'pedidos').length === 1
})
// Owner's report (2026-11-10): a clip with no speech came back as the whole
// menu — "Navegación principal, USD, Panel de compras, …, Política de cookies".
const MENU = ['Panel de compras', 'Asistente IA', 'Pronósticos', 'Pedidos', 'Inventario', 'Proveedores']
test('hints: the hint list read back is recognised as an echo', () =>
  looksLikeHintEcho('Navegación principal, USD, Panel de compras, Asistente IA, Pronósticos, Pedidos 2, Inventario.', MENU))
test('hints: a real command naming one hint is not an echo', () =>
  !looksLikeHintEcho('ve a pedidos', MENU) && !looksLikeHintEcho('abre inventario y luego proveedores', MENU))
test('hints: two hints said as the whole command are an echo, two inside a sentence are not', () =>
  looksLikeHintEcho('Pedidos, Inventario.', MENU) && !looksLikeHintEcho('compara pedidos con inventario, por favor, y dime qué falta', MENU))
test('hints: numbers and symbols are not hints', () => {
  const h = buildHints(E, S)
  return !h.includes('12') && !h.includes('—') && !h.includes('$ 1.200,00')
})
test('hints: each at most 40 chars, cut at a word', () => {
  const h = buildHints(E, S)
  const long = h.find(x => x.startsWith('Distribuidora'))
  return HINT_MAX_CHARS === 40 && h.every(x => x.length <= 40) && long === 'Distribuidora Centroamericana de'
})
test('hints: never more than MAX_HINTS', () => {
  const many = Array.from({ length: 300 }, (_, i) => ({ r: `e${i}`, k: 'button', n: `Producto número ${i}`, c: `Proveedor ${i} ltda` }))
  const h = buildHints(many, S)
  return MAX_HINTS === 80 && h.length === MAX_HINTS && h[0] === 'Proveedor 0 ltda'
})
test('hints: the cap can be lowered', () => buildHints(E, S, 2).length === 2)
test('hints: nothing on screen still gives the screens', () => {
  const h = buildHints([], S)
  return h.length === 2 && h[0] === 'pedidos'
})

// ── Recording format ────────────────────────────────────────────────────────
const supports = list => type => list.includes(type)
test('mime: Chrome records WebM/Opus', () =>
  pickMimeType(supports(['audio/webm;codecs=opus', 'audio/webm'])) === 'audio/webm;codecs=opus')
test('mime: Firefox prefers WebM over Ogg', () =>
  pickMimeType(supports(['audio/ogg;codecs=opus', 'audio/webm;codecs=opus'])) === 'audio/webm;codecs=opus')
test('mime: Ogg when there is no WebM', () =>
  pickMimeType(supports(['audio/ogg;codecs=opus'])) === 'audio/ogg;codecs=opus')
test('mime: Safari records MP4', () => pickMimeType(supports(['audio/mp4'])) === 'audio/mp4')
test('mime: nothing known lets the browser choose', () => pickMimeType(() => false) === '')
test('mime: a throwing check is skipped', () =>
  pickMimeType(t => { if (t.startsWith('audio/webm')) throw new Error('x'); return t === 'audio/mp4' }) === 'audio/mp4')
test('file name follows the container', () =>
  clipFileName('audio/webm;codecs=opus') === 'clip.webm' && clipFileName('audio/ogg') === 'clip.ogg' &&
  clipFileName('audio/mp4') === 'clip.m4a' && clipFileName('') === 'clip.webm')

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
