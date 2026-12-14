// Unit tests for the brand sounds in src/lib/sound/.
//
//   npm run test:sound        (node --test scripts/test-sound.mjs)
//
// Same approach as test-auth-multitab.mjs: the frontend has no test runner, so
// each TypeScript module is transpiled with the TypeScript already in
// node_modules and evaluated in a vm context with a tiny CommonJS loader. The
// AudioContext is a fake that records every node and every automation call, so
// the tests read back exactly what would have been scheduled.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import vm from 'node:vm'
import ts from 'typescript'

const here = path.dirname(fileURLToPath(import.meta.url))
const SRC = path.join(here, '..', 'src', 'lib', 'sound')

/** Loads src/lib/sound/<entry>.ts and its relative imports into a fresh vm. */
function load(entry, globals = {}) {
  const cache = new Map()
  const context = vm.createContext({ console, setTimeout, clearTimeout, Promise, JSON, Math, ...globals })
  function req(name) {
    const file = path.join(SRC, name.replace(/^\.\//, '') + '.ts')
    if (cache.has(file)) return cache.get(file).exports
    const js = ts.transpileModule(readFileSync(file, 'utf8'), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
    }).outputText
    const mod = { exports: {} }
    cache.set(file, mod)
    vm.runInContext(`(function (exports, require, module) {${js}\n})`, context)(mod.exports, req, mod)
    return mod.exports
  }
  return req(`./${entry}`)
}

// ── Fake Web Audio ───────────────────────────────────────────────────────────

function param(log, owner, name) {
  const p = { value: 0, calls: [] }
  for (const m of ['setValueAtTime', 'linearRampToValueAtTime', 'exponentialRampToValueAtTime']) {
    p[m] = (v, t) => { p.calls.push([m, v, t]); log.push([owner.kind, name, m, v, t]); return p }
  }
  return p
}

function fakeContext({ state = 'running', currentTime = 10, resumeDelay = 0, clock } = {}) {
  const log = []
  const nodes = []
  function node(kind, extra = {}) {
    const n = { kind, connections: [], disconnected: false, ...extra }
    n.connect = target => { n.connections.push(target); return target }
    n.disconnect = () => { n.disconnected = true }
    nodes.push(n)
    return n
  }
  const ctx = {
    state, currentTime, log, nodes, resumeCalls: 0,
    destination: { kind: 'destination' },
    createGain() { const n = node('gain'); n.gain = param(log, n, 'gain'); return n },
    createDelay(max) { const n = node('delay', { max }); n.delayTime = param(log, n, 'delayTime'); return n },
    createBiquadFilter() { const n = node('filter', { type: 'lowpass' }); n.frequency = param(log, n, 'frequency'); return n },
    createOscillator() {
      const n = node('osc', { type: 'sine', started: null, stopped: null })
      n.frequency = param(log, n, 'frequency')
      n.start = t => { n.started = t }
      n.stop = t => { n.stopped = t }
      return n
    },
    resume() {
      ctx.resumeCalls++
      return new Promise(resolve => {
        if (clock) clock.t += resumeDelay
        ctx.state = 'running'
        resolve()
      })
    },
  }
  return ctx
}

const oscs = ctx => ctx.nodes.filter(n => n.kind === 'osc')
const flush = () => new Promise(r => setImmediate(r))

// ── Motif ────────────────────────────────────────────────────────────────────

test('every sound of every variant ends within 700 ms, echo included', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) {
    for (const s of m.SOUND_NAMES) {
      const spec = m.soundSpec(v, s)
      assert.ok(spec.duration <= m.MAX_DURATION, `${v}/${s} lasts ${spec.duration}s`)
      assert.ok(spec.duration > 0.3, `${v}/${s} is too short to read as a motif`)
    }
  }
})

test('welcome is the whole three-note motif; success and notify are two-note fragments of it', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) {
    const motif = m.MOTIFS[v].notes
    assert.deepEqual(m.soundSpec(v, 'welcome').notes.map(n => n.freq), motif)
    for (const s of ['success', 'notify']) {
      const notes = m.soundSpec(v, s).notes
      assert.equal(notes.length, 2, `${v}/${s}`)
      for (const n of notes) assert.ok(motif.includes(n.freq), `${v}/${s} plays ${n.freq} outside its motif`)
    }
  }
})

test('the three variants are different melodies, and success differs from notify within each', () => {
  const m = load('motif')
  const melodies = m.SOUND_VARIANTS.map(v => m.MOTIFS[v].notes.join(','))
  assert.equal(new Set(melodies).size, 3)
  for (const v of m.SOUND_VARIANTS) {
    const s = m.soundSpec(v, 'success').notes.map(n => n.freq).join(',')
    const n = m.soundSpec(v, 'notify').notes.map(n => n.freq).join(',')
    assert.notEqual(s, n, v)
  }
})

test('notes stay in a comfortable register with a quick attack', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) for (const s of m.SOUND_NAMES) {
    for (const n of m.soundSpec(v, s).notes) {
      assert.ok(n.freq >= 400 && n.freq <= 1600, `${v}/${s} ${n.freq} Hz`)
      assert.ok(n.attack > 0 && n.attack <= 0.02)
      assert.ok(n.gain > 0 && n.gain <= 1)
    }
  }
})

test('an unknown variant falls back to A instead of throwing', () => {
  const m = load('motif')
  assert.deepEqual(m.soundSpec('Z', 'welcome').notes, m.soundSpec('A', 'welcome').notes)
})

// ── Scheduling ───────────────────────────────────────────────────────────────

test('scheduleSound builds one oscillator per note and partial, each with its envelope', () => {
  const m = load('motif')
  const p = load('player')
  const ctx = fakeContext()
  const at = 10.01
  const end = p.scheduleSound(ctx, 'A', 'welcome', 'low', at)
  const spec = m.soundSpec('A', 'welcome')
  const partials = spec.voice.partials
  const list = oscs(ctx)
  assert.equal(list.length, spec.notes.length * partials.length)
  spec.notes.forEach((note, i) => {
    partials.forEach((pt, j) => {
      const osc = list[i * partials.length + j]
      const t0 = at + note.start
      const tEnd = t0 + note.attack + note.release * pt.decay
      assert.equal(osc.type, pt.type)
      assert.deepEqual(osc.frequency.calls[0], ['setValueAtTime', note.freq * pt.ratio, t0])
      assert.equal(osc.started, t0)
      assert.ok(Math.abs(osc.stopped - (tEnd + 0.02)) < 1e-9)
      const env = osc.connections[0]
      assert.deepEqual(env.gain.calls, [
        ['setValueAtTime', 0, t0],
        ['linearRampToValueAtTime', note.gain * pt.gain, t0 + note.attack],
        ['exponentialRampToValueAtTime', m.SILENCE, tEnd],
      ])
    })
  })
  assert.ok(Math.abs(end - (at + spec.duration)) < 1e-9)
})

test('master gain follows the volume step, and the echo is one low-passed delay', () => {
  const m = load('motif')
  const p = load('player')
  for (const volume of ['low', 'medium']) {
    const ctx = fakeContext()
    p.scheduleSound(ctx, 'B', 'success', volume, 5)
    const master = ctx.nodes.find(n => n.connections.includes(ctx.destination))
    assert.deepEqual(master.gain.calls, [['setValueAtTime', m.MASTER_GAIN[volume], 5]])
    const delays = ctx.nodes.filter(n => n.kind === 'delay')
    assert.equal(delays.length, 1)
    assert.deepEqual(delays[0].delayTime.calls, [['setValueAtTime', m.MOTIFS.B.voice.echo.delay, 5]])
    const filter = delays[0].connections[0]
    assert.equal(filter.kind, 'filter')
    assert.equal(filter.type, 'lowpass')
  }
  assert.ok(m.MASTER_GAIN.low <= 0.16, 'default volume must stay quiet')
  assert.ok(m.MASTER_GAIN.medium < 0.3)
})

test('the worst-case summed amplitude at the default volume stays near −18 dBFS', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) for (const s of m.SOUND_NAMES) {
    const spec = m.soundSpec(v, s)
    const partialSum = spec.voice.partials.reduce((a, p) => a + p.gain, 0)
    const loudest = Math.max(...spec.notes.map(n => n.gain)) * partialSum
    // Bound: one note at full level plus the echo of another on top of it.
    const bound = loudest * (1 + spec.voice.echo.gain) * m.MASTER_GAIN.low
    const dbfs = 20 * Math.log10(bound)
    assert.ok(dbfs < -15, `${v}/${s} could reach ${dbfs.toFixed(1)} dBFS`)
  }
})

// ── Player rules ─────────────────────────────────────────────────────────────

function setup({ prefs = { enabled: true, variant: 'A', volume: 'low' }, activation = true, ctxOpts = {}, createContext } = {}) {
  const p = load('player')
  const clock = { t: 100000 }
  const contexts = []
  const player = p.createSoundPlayer({
    createContext: createContext ?? (() => { const c = fakeContext({ ...ctxOpts, clock }); contexts.push(c); return c }),
    now: () => clock.t,
    hasUserActivation: () => activation,
    prefs: () => prefs,
  })
  return { player, clock, contexts, p }
}

test('nothing plays while the preference is off, and no context is even created', () => {
  const { player, contexts } = setup({ prefs: { enabled: false, variant: 'A', volume: 'low' } })
  assert.equal(player.play('success'), false)
  player.unlock()
  assert.equal(contexts.length, 0)
})

test('at most one sound per 1.5 s', () => {
  const { player, clock, contexts, p } = setup()
  assert.equal(player.play('success'), true)
  clock.t += 600
  assert.equal(player.play('notify'), false)
  clock.t += p.MIN_GAP_MS - 600 - 1
  assert.equal(player.play('notify'), false)
  clock.t += 1
  assert.equal(player.play('notify'), true)
  assert.equal(contexts.length, 1, 'the context is reused')
  assert.equal(oscs(contexts[0]).length, 2 * 2 + 2 * 2)
})

test('no AudioContext before a user gesture; the refused sound does not use up the gap', () => {
  const env = { activation: false }
  const p = load('player')
  const clock = { t: 0 }
  let created = 0
  const player = p.createSoundPlayer({
    createContext: () => { created++; return fakeContext() },
    now: () => clock.t,
    hasUserActivation: () => env.activation,
    prefs: () => ({ enabled: true, variant: 'A', volume: 'low' }),
  })
  assert.equal(player.play('welcome'), false)
  assert.equal(created, 0)
  env.activation = true
  assert.equal(player.play('welcome'), true)
  assert.equal(created, 1)
})

test('a suspended context is resumed and the sound plays once it runs', async () => {
  const { player, contexts } = setup({ ctxOpts: { state: 'suspended' } })
  assert.equal(player.play('success'), true)
  assert.equal(contexts[0].resumeCalls, 1)
  assert.equal(oscs(contexts[0]).length, 0, 'nothing scheduled on a suspended context')
  await flush()
  assert.equal(oscs(contexts[0]).length, 4)
})

test('a sound that could not start within the grace period is dropped, not played late', async () => {
  const p = load('player')
  const { player, contexts } = setup({ ctxOpts: { state: 'suspended', resumeDelay: p.RESUME_GRACE_MS + 1 } })
  assert.equal(player.play('welcome'), true)
  await flush()
  assert.equal(contexts[0].resumeCalls, 1)
  assert.equal(oscs(contexts[0]).length, 0)
})

test('a refused resume drops the sound without an unhandled rejection', async () => {
  const { player } = setup({
    createContext: () => {
      const c = fakeContext({ state: 'suspended' })
      c.resume = () => Promise.reject(new Error('NotAllowedError'))
      return c
    },
  })
  assert.equal(player.play('notify'), true)
  await flush()
})

test('no Web Audio, or a constructor that throws: false, never an exception', () => {
  const a = setup({ createContext: () => null })
  assert.equal(a.player.play('success'), false)
  assert.equal(a.player.preview('success'), false)
  const b = setup({ createContext: () => { throw new Error('boom') } })
  assert.equal(b.player.play('success'), false)
  assert.doesNotThrow(() => b.player.unlock())
  const c = load('player').createSoundPlayer({
    createContext: () => fakeContext(), now: () => 0, hasUserActivation: () => true,
    prefs: () => { throw new Error('storage exploded') },
  })
  assert.equal(c.play('success'), false)
})

test('a closed context is replaced by a new one', () => {
  const { player, clock, contexts } = setup()
  player.play('success')
  contexts[0].state = 'closed'
  clock.t += 2000
  assert.equal(player.play('success'), true)
  assert.equal(contexts.length, 2)
})

test('preview plays with sounds off, ignores the gap, and uses the variant asked for', () => {
  const m = load('motif')
  const { player, contexts } = setup({ prefs: { enabled: false, variant: 'A', volume: 'low' } })
  assert.equal(player.preview('welcome', 'C', 'medium'), true)
  assert.equal(player.preview('welcome', 'B'), true)
  const ctx = contexts[0]
  const freqs = oscs(ctx).map(o => o.frequency.calls[0][1])
  const cRoot = m.MOTIFS.C.notes[0]
  const bRoot = m.MOTIFS.B.notes[0]
  assert.equal(freqs[0], cRoot)
  assert.ok(freqs.includes(bRoot))
  const masters = ctx.nodes.filter(n => n.connections.includes(ctx.destination))
  assert.equal(masters[0].gain.calls[0][1], m.MASTER_GAIN.medium)
  assert.equal(masters[1].gain.calls[0][1], m.MASTER_GAIN.low, 'falls back to the saved volume')
})

test('unlock creates and resumes the context on a gesture when sounds are on', () => {
  const { player, contexts } = setup({ ctxOpts: { state: 'suspended' } })
  player.unlock()
  assert.equal(contexts.length, 1)
  assert.equal(contexts[0].resumeCalls, 1)
})

// ── Browser entry points ─────────────────────────────────────────────────────

test('on the server (no window) every entry point is a silent no-op', () => {
  const s = load('index')
  assert.equal(s.playSound('welcome'), false)
  assert.equal(s.previewSound('success'), false)
  assert.doesNotThrow(() => s.installSoundUnlock()())
})

// ── Preferences ──────────────────────────────────────────────────────────────

function memoryStore(initial = {}) {
  const data = { ...initial }
  return { data, getItem: k => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v) } }
}

test('defaults: on, variant A, low volume — also with corrupt or blocked storage', () => {
  const pr = load('prefs')
  assert.deepEqual({ ...pr.SOUND_DEFAULTS }, { enabled: true, variant: 'A', volume: 'low' })
  pr._setSoundStore(() => memoryStore())
  assert.deepEqual({ ...pr.readSoundPrefs() }, { enabled: true, variant: 'A', volume: 'low' })
  pr._setSoundStore(() => memoryStore({ [pr.SOUND_STORAGE_KEY]: '{not json' }))
  assert.deepEqual({ ...pr.readSoundPrefs() }, { ...pr.SOUND_DEFAULTS })
  pr._setSoundStore(() => { throw new Error('SecurityError') })
  assert.deepEqual({ ...pr.readSoundPrefs() }, { ...pr.SOUND_DEFAULTS })
  assert.doesNotThrow(() => pr.writeSoundPrefs({ enabled: false }))
})

test('a write merges, persists and notifies; invalid values are refused', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  const seen = []
  const off = pr.subscribeSoundPrefs(p => seen.push({ ...p }))
  pr.writeSoundPrefs({ variant: 'C' })
  pr.writeSoundPrefs({ volume: 'loud', enabled: false })
  off()
  pr.writeSoundPrefs({ volume: 'medium' })
  assert.deepEqual(JSON.parse(store.data[pr.SOUND_STORAGE_KEY]), { enabled: false, variant: 'C', volume: 'medium' })
  assert.deepEqual(seen, [
    { enabled: true, variant: 'C', volume: 'low' },
    { enabled: false, variant: 'C', volume: 'low' },
  ])
})

test('the account copy applies at boot unless the person changed it here meanwhile', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  const v0 = pr.soundPrefsVersion()
  assert.equal(pr.applyServerSoundPrefs({ sound_enabled: false, sound_variant: 'B', sound_volume: 'medium' }, v0), true)
  assert.deepEqual({ ...pr.readSoundPrefs() }, { enabled: false, variant: 'B', volume: 'medium' })

  const v1 = pr.soundPrefsVersion()
  pr.writeSoundPrefs({ enabled: true })            // toggled while the GET was in flight
  assert.equal(pr.applyServerSoundPrefs({ sound_enabled: false }, v1), false)
  assert.equal(pr.readSoundPrefs().enabled, true)
})

test('an older backend without the fields, or junk values, changes nothing', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  pr.writeSoundPrefs({ variant: 'C' })
  const v = pr.soundPrefsVersion()
  assert.equal(pr.applyServerSoundPrefs({ language: 'es' }, v), false)
  assert.equal(pr.applyServerSoundPrefs({ sound_variant: 'Z', sound_volume: 9 }, v), false)
  assert.equal(pr.applyServerSoundPrefs(null, v), false)
  assert.equal(pr.readSoundPrefs().variant, 'C')
})

test('toServerSoundPrefs names the fields the way /me/preferences does', () => {
  const pr = load('prefs')
  assert.deepEqual({ ...pr.toServerSoundPrefs({ enabled: false, variant: 'B', volume: 'medium' }) },
    { sound_enabled: false, sound_variant: 'B', sound_volume: 'medium' })
  assert.deepEqual({ ...pr.toServerSoundPrefs({ variant: 'A' }) }, { sound_variant: 'A' })
})
