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
  const p = { value: 0, calls: [], inputs: [] }
  for (const m of ['setValueAtTime', 'linearRampToValueAtTime', 'exponentialRampToValueAtTime']) {
    p[m] = (v, t) => { p.calls.push([m, v, t]); log.push([owner.kind, name, m, v, t]); return p }
  }
  return p
}

function fakeContext({ state = 'running', currentTime = 10, resumeDelay = 0, clock, sampleRate = 48000 } = {}) {
  const log = []
  const nodes = []
  function node(kind, extra = {}) {
    const n = { kind, connections: [], disconnected: false, ...extra }
    n.connect = target => { n.connections.push(target); if (target && target.inputs) target.inputs.push(n); return target }
    n.disconnect = () => { n.disconnected = true }
    nodes.push(n)
    return n
  }
  const ctx = {
    state, currentTime, sampleRate, log, nodes, resumeCalls: 0, buffers: [],
    destination: { kind: 'destination' },
    createGain() { const n = node('gain'); n.gain = param(log, n, 'gain'); return n },
    createBiquadFilter() { const n = node('filter', { type: 'lowpass' }); n.frequency = param(log, n, 'frequency'); return n },
    createStereoPanner() { const n = node('panner'); n.pan = param(log, n, 'pan'); return n },
    createConvolver() { return node('convolver', { buffer: null, normalize: false }) },
    createWaveShaper() { return node('shaper', { curve: null }) },
    createBuffer(channels, length, rate) {
      const data = Array.from({ length: channels }, () => new Float32Array(length))
      const b = { numberOfChannels: channels, length, sampleRate: rate, getChannelData: i => data[i] }
      ctx.buffers.push(b)
      return b
    },
    createOscillator() {
      const n = node('osc', { type: 'sine', started: null, stopped: null })
      n.frequency = param(log, n, 'frequency')
      n.detune = param(log, n, 'detune')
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

// Oscillators that carry a note (not the chorus LFO, not FM modulators).
const voices = ctx => ctx.nodes.filter(n => n.kind === 'osc' && n.detune.calls.length > 0)
const oscs = voices
const flush = () => new Promise(r => setImmediate(r))

// ── Sound design ─────────────────────────────────────────────────────────────

test('each sound fits its length: welcome 1.4–2.0 s, success 0.6–0.9 s, notify 0.4–0.6 s (tail included)', () => {
  const m = load('motif')
  const ranges = { welcome: [1.4, 2.0], success: [0.6, 0.9], notify: [0.4, 0.6] }
  for (const v of m.SOUND_VARIANTS) for (const s of m.SOUND_NAMES) {
    const d = m.soundSpec(v, s).duration
    assert.ok(d >= ranges[s][0] && d <= ranges[s][1], `${v}/${s} lasts ${d.toFixed(3)}s`)
    assert.ok(d <= m.MAX_DURATION[s])
  }
})

test('welcome is a rising arpeggio that blooms into a held pad chord', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) {
    const notes = m.soundSpec(v, 'welcome').notes
    const bells = notes.filter(n => n.layer === 'bell').sort((a, b) => a.start - b.start)
    const pads = notes.filter(n => n.layer === 'pad')
    assert.ok(bells.length >= 3, `${v}: arpeggio of at least three notes`)
    for (let i = 1; i < bells.length; i++) assert.ok(bells[i].freq > bells[i - 1].freq, `${v}: arpeggio rises`)
    assert.ok(pads.length >= 3, `${v}: the bloom is a chord`)
    for (const p of pads) {
      assert.ok(p.attack >= 0.2, `${v}: the pad swells in slowly`)
      assert.ok(p.hold > 0, `${v}: the chord is held`)
    }
  }
})

test('success is a two-note rising chime with a sparkle; notify is one or two soft pings', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) {
    const s = m.soundSpec(v, 'success').notes
    const bells = s.filter(n => n.layer === 'bell').sort((a, b) => a.start - b.start)
    assert.equal(bells.length, 2, `${v}/success`)
    assert.ok(bells[1].freq > bells[0].freq, `${v}/success rises`)
    assert.ok(s.some(n => n.layer === 'sparkle'), `${v}/success has a sparkle`)
    const pings = m.soundSpec(v, 'notify').notes.filter(n => n.layer === 'bell')
    assert.ok(pings.length >= 1 && pings.length <= 2, `${v}/notify`)
  }
})

test('the three variants differ in melody and voice', () => {
  const m = load('motif')
  const melodies = m.SOUND_VARIANTS.map(v => m.soundSpec(v, 'welcome').notes.map(n => n.freq).join(','))
  assert.equal(new Set(melodies).size, 3)
  const voices = m.SOUND_VARIANTS.map(v => JSON.stringify(m.DESIGNS[v].voice.bell))
  assert.equal(new Set(voices).size, 3)
})

test('timbres are layered and chorused within 4–7 cents; nothing harsh', () => {
  const m = load('motif')
  for (const v of m.SOUND_VARIANTS) {
    const voice = m.DESIGNS[v].voice
    assert.ok(voice.bell.partials.length >= 3, `${v}: bell is layered`)
    assert.ok(voice.bell.partials.some(p => !Number.isInteger(p.ratio)), `${v}: bell has an inharmonic shimmer`)
    for (const layer of ['bell', 'pad', 'sparkle']) {
      const t = voice[layer]
      assert.ok(t.chorusCents >= 4 && t.chorusCents <= 7, `${v}/${layer} chorus ${t.chorusCents}`)
      assert.equal(t.partials[0].ratio, 1)
    }
    for (const s of m.SOUND_NAMES) for (const n of m.soundSpec(v, s).notes) {
      assert.ok(n.freq >= 150 && n.freq <= 2700, `${v}/${s} ${n.freq} Hz`)
      assert.ok(n.gain > 0 && n.gain <= 1)
      assert.ok(n.pan >= -1 && n.pan <= 1)
    }
  }
  assert.ok(m.TONE_LOWPASS_HZ >= 7000 && m.TONE_LOWPASS_HZ <= 9000)
})

test('E is the brand sound: first in the picker, and what an unknown or retired style plays', () => {
  const m = load('motif')
  assert.equal(m.BRAND_VARIANT, 'E')
  assert.equal(m.SOUND_VARIANTS[0], 'E')
  assert.deepEqual([...m.SOUND_VARIANTS].sort(), ['D', 'E', 'F'], 'D and F stay selectable')
  assert.deepEqual(m.soundSpec('A', 'welcome').notes, m.soundSpec('E', 'welcome').notes)
})

test('the synthesized room is stereo, deterministic, decays to −60 dB and starts after a pre-delay', () => {
  const m = load('motif')
  const [l, r] = m.reverbImpulse(48000, 0.9, 4000)
  const [l2] = m.reverbImpulse(48000, 0.9, 4000)
  assert.equal(l.length, Math.round(0.9 * 48000))
  assert.deepEqual(Array.from(l.subarray(0, 2000)), Array.from(l2.subarray(0, 2000)), 'seeded')
  assert.notDeepEqual(Array.from(l.subarray(1000, 1100)), Array.from(r.subarray(1000, 1100)), 'channels differ')
  assert.equal(l[0], 0)
  const peak = (a, from, to) => { let p = 0; for (let i = from; i < to; i++) p = Math.max(p, Math.abs(a[i])); return p }
  const head = peak(l, 384, 4800)
  const tail = peak(l, l.length - 480, l.length)
  assert.ok(20 * Math.log10(tail / head) < -50, 'tail is far below the head')
})

// ── Scheduling ───────────────────────────────────────────────────────────────

test('scheduleSound: two chorus voices per partial, panned apart, sharing one envelope', () => {
  const m = load('motif')
  const p = load('player')
  const ctx = fakeContext()
  const at = 10.01
  const end = p.scheduleSound(ctx, 'D', 'notify', 'low', at)
  const spec = m.soundSpec('D', 'notify')
  const expected = spec.notes.reduce((a, n) => a + m.DESIGNS.D.voice[n.layer].partials.length * 2, 0)
  const list = voices(ctx)
  assert.equal(list.length, expected)

  const note = spec.notes[0]
  const timbre = m.DESIGNS.D.voice[note.layer]
  const t0 = at + note.start
  timbre.partials.forEach((pt, j) => {
    const [a, b] = [list[j * 2], list[j * 2 + 1]]
    assert.deepEqual(a.frequency.calls[0], ['setValueAtTime', note.freq * pt.ratio, t0])
    assert.deepEqual([a.detune.calls[0][1], b.detune.calls[0][1]], [timbre.chorusCents, -timbre.chorusCents])
    const panA = a.connections[0].connections[0]
    const panB = b.connections[0].connections[0]
    assert.equal(panA.kind, 'panner')
    assert.ok(panA.pan.calls[0][1] > panB.pan.calls[0][1], 'voices spread left/right')
    const env = panA.connections[0]
    assert.equal(env, panB.connections[0], 'one envelope per partial')
    const peak = note.gain * pt.gain
    const decayed = t0 + note.attack + note.hold + note.release * pt.decay
    const tEnd = decayed + m.RELEASE_FADE
    assert.deepEqual(env.gain.calls, [
      ['setValueAtTime', 0, t0],
      ['linearRampToValueAtTime', peak, t0 + note.attack],
      ['setValueAtTime', peak, t0 + note.attack + note.hold],
      ['exponentialRampToValueAtTime', peak * m.RELEASE_FLOOR, decayed],
      ['linearRampToValueAtTime', 0, tEnd],
    ])
    assert.ok(Math.abs(a.stopped - (tEnd + 0.02)) < 1e-9)
  })
  assert.ok(Math.abs(end - (at + spec.duration)) < 1e-9)
})

test('a slow LFO moves the two chorus voices in opposite directions', () => {
  const m = load('motif')
  const p = load('player')
  const ctx = fakeContext()
  p.scheduleSound(ctx, 'E', 'success', 'low', 1)
  const lfo = ctx.nodes.find(n => n.kind === 'osc' && n.frequency.calls[0][1] === m.CHORUS_LFO.rate)
  assert.ok(lfo, 'an LFO at the chorus rate')
  const depths = lfo.connections.map(g => g.gain.calls[0][1]).sort((a, b) => a - b)
  assert.deepEqual(depths, [-m.CHORUS_LFO.depth, m.CHORUS_LFO.depth])
  for (const g of lfo.connections) assert.ok(g.connections.length > 0 && g.connections.every(c => c.calls))
})

test('the bell attack is FM: a fading modulator drives the fundamental voices', () => {
  const m = load('motif')
  const p = load('player')
  const ctx = fakeContext()
  p.scheduleSound(ctx, 'D', 'notify', 'low', 2)
  const fm = m.DESIGNS.D.voice.bell.fm
  const note = m.soundSpec('D', 'notify').notes[0]
  const mod = ctx.nodes.find(n => n.kind === 'osc' && n.frequency.calls[0][1] === note.freq * fm.ratio && n.detune.calls.length === 0)
  assert.ok(mod, 'modulator at the FM ratio')
  const depth = mod.connections[0]
  assert.equal(depth.gain.calls[0][1], note.freq * fm.index)
  assert.equal(depth.gain.calls[1][0], 'exponentialRampToValueAtTime')
  assert.equal(depth.connections.length, 2, 'both chorus voices of the fundamental')
})

test('output chain: room via convolver, tone low-pass, master gain per volume, soft limiter', () => {
  const m = load('motif')
  const p = load('player')
  for (const volume of ['low', 'medium']) {
    const ctx = fakeContext({ sampleRate: 44100 })
    p.scheduleSound(ctx, 'F', 'welcome', volume, 5)
    const limiter = ctx.nodes.find(n => n.kind === 'shaper')
    assert.deepEqual(limiter.connections, [ctx.destination])
    const master = ctx.nodes.find(n => n.kind === 'gain' && n.connections.includes(limiter))
    assert.deepEqual(master.gain.calls, [['setValueAtTime', m.MASTER_GAIN[volume], 5]])
    const tone = ctx.nodes.find(n => n.kind === 'filter' && n.connections.includes(master))
    assert.equal(tone.frequency.calls[0][1], m.TONE_LOWPASS_HZ)
    const conv = ctx.nodes.find(n => n.kind === 'convolver')
    assert.equal(conv.buffer.numberOfChannels, 2)
    assert.equal(conv.buffer.length, Math.round(m.soundSpec('F', 'welcome').reverbSeconds * 44100))
    const wet = conv.connections[0]
    assert.equal(wet.gain.calls[0][1], m.DESIGNS.F.voice.reverbWet)
    assert.deepEqual(wet.connections, [tone])
  }
  assert.ok(m.MASTER_GAIN.low <= 0.16, 'default volume must stay quiet')
})

test('the limiter is transparent at normal levels and never exceeds full scale', () => {
  const p = load('player')
  const c = p.limiterCurve(2001)
  const at = x => c[Math.round((x + 1) / 2 * 2000)]
  assert.ok(Math.abs(at(0.3) - 0.3) < 1e-3)
  assert.ok(Math.abs(at(-0.5) + 0.5) < 1e-3)
  for (const v of c) assert.ok(Math.abs(v) <= 1)
  assert.ok(at(1) < 1 && at(1) > 0.85)
})

test('the room buffer is generated once per context and reused', () => {
  const p = load('player')
  const ctx = fakeContext()
  p.scheduleSound(ctx, 'D', 'notify', 'low', 1)
  p.scheduleSound(ctx, 'D', 'notify', 'low', 3)
  assert.equal(ctx.buffers.length, 1)
})

// ── Player rules ─────────────────────────────────────────────────────────────

function setup({ prefs = { enabled: true, variant: 'E', volume: 'low' }, activation = true, ctxOpts = {}, createContext } = {}) {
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
  const { player, contexts } = setup({ prefs: { enabled: false, variant: 'D', volume: 'low' } })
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
  const m = load('motif')
  const count = s => m.soundSpec('E', s).notes.reduce((a, n) => a + m.DESIGNS.E.voice[n.layer].partials.length * 2, 0)
  assert.equal(oscs(contexts[0]).length, count('success') + count('notify'))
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
    prefs: () => ({ enabled: true, variant: 'D', volume: 'low' }),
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
  assert.ok(oscs(contexts[0]).length > 0)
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
  const { player, contexts } = setup({ prefs: { enabled: false, variant: 'D', volume: 'low' } })
  assert.equal(player.preview('welcome', 'F', 'medium'), true)
  assert.equal(player.preview('welcome', 'E'), true)
  const ctx = contexts[0]
  const freqs = oscs(ctx).map(o => o.frequency.calls[0][1])
  assert.equal(freqs[0], m.soundSpec('F', 'welcome').notes[0].freq)
  assert.ok(freqs.includes(m.soundSpec('E', 'welcome').notes[0].freq))
  const limiters = ctx.nodes.filter(n => n.kind === 'shaper')
  const masterOf = l => ctx.nodes.find(n => n.kind === 'gain' && n.connections.includes(l))
  assert.equal(masterOf(limiters[0]).gain.calls[0][1], m.MASTER_GAIN.medium)
  assert.equal(masterOf(limiters[1]).gain.calls[0][1], m.MASTER_GAIN.low, 'falls back to the saved volume')
})

test('unlock creates and resumes the context on a gesture when sounds are on', () => {
  const { player, contexts } = setup({ ctxOpts: { state: 'suspended' } })
  player.unlock()
  assert.equal(contexts.length, 1)
  assert.equal(contexts[0].resumeCalls, 1)
})

test('a sound whose resume was refused or came too late does not use up the gap', async () => {
  const p = load('player')
  const clock = { t: 0 }
  let attempts = 0
  const ctx = fakeContext({ state: 'suspended' })
  ctx.resume = () => {
    attempts++
    if (attempts === 1) return Promise.reject(new Error('NotAllowedError'))
    if (attempts === 2) { clock.t += p.RESUME_GRACE_MS + 1; return Promise.resolve() } // still suspended, and late
    ctx.state = 'running'
    return Promise.resolve()
  }
  const player = p.createSoundPlayer({
    createContext: () => ctx, now: () => clock.t, hasUserActivation: () => true,
    prefs: () => ({ enabled: true, variant: 'E', volume: 'low' }),
  })
  assert.equal(player.play('success'), true)
  await flush()
  assert.equal(oscs(ctx).length, 0, 'refused: nothing played')
  assert.equal(player.play('success'), true, 'the refused one did not start the 1.5 s gap')
  await flush()
  assert.equal(oscs(ctx).length, 0, 'late: dropped')
  assert.equal(player.play('notify'), true, 'nor did the late one')
  await flush()
  assert.ok(oscs(ctx).length > 0)
  assert.equal(player.play('notify'), false, 'a sound that did play starts the gap')
})

test('while a resume is pending a second sound is refused, so it never doubles', async () => {
  const { player, contexts } = setup({ ctxOpts: { state: 'suspended' } })
  assert.equal(player.play('success'), true)
  assert.equal(player.play('notify'), false)
  await flush()
  const m = load('motif')
  const count = s => m.soundSpec('E', s).notes.reduce((a, n) => a + m.DESIGNS.E.voice[n.layer].partials.length * 2, 0)
  assert.equal(oscs(contexts[0]).length, count('success'))
})

// ── Welcome waits for the account's preference ───────────────────────────────

function fakeTimers() {
  const pending = new Map()
  let id = 0
  return {
    pending,
    set: (fn, ms) => { pending.set(++id, { fn, ms }); return id },
    clear: h => { pending.delete(h) },
    fire: () => { for (const [h, { fn }] of [...pending]) { pending.delete(h); fn() } },
  }
}

test('welcome gate: held until the account answers, dropped after the wait, re-armed by a new boot', () => {
  const w = load('welcome')
  const timers = fakeTimers()
  let played = 0
  const gate = w.createWelcomeGate(() => { played++ }, timers)
  assert.equal(w.WELCOME_WAIT_MS, 1500)

  gate.request()
  assert.equal(played, 0, 'held while the account is being read')
  assert.equal([...timers.pending.values()][0].ms, 1500)
  gate.settle()
  assert.equal(played, 1, 'played as soon as it answered')
  assert.equal(timers.pending.size, 0, 'the timeout is cancelled')

  gate.request()
  assert.equal(played, 2, 'already settled: plays at once')

  gate.reset()
  gate.request()
  timers.fire()                    // 1.5 s pass without an answer
  gate.settle()
  assert.equal(played, 2, 'too late: dropped, not played late')

  gate.reset()
  gate.settle()
  gate.settle()
  assert.equal(played, 2, 'settling without a request plays nothing')
})

function browserGlobals({ store = memoryStore(), contexts = [] } = {}) {
  return {
    contexts, store,
    globals: {
      window: { AudioContext: function () { const c = fakeContext(); contexts.push(c); return c } },
      navigator: { userActivation: { hasBeenActive: true } },
      performance: { now: () => 100000 },
      localStorage: store,
    },
  }
}

test('the account says off: the welcome asked for before it answered never plays', () => {
  const b = browserGlobals()
  const s = load('index', b.globals)
  const done = s.startSoundPrefsSync()      // SoundBoot mounts first…
  const asked = s.soundPrefsVersion()
  s.playWelcome()                          // …AppIntro asks for the welcome
  assert.equal(b.contexts.length, 0, 'nothing plays before the account answered')
  s.applyServerSoundPrefs({ sound_enabled: false, sound_variant: 'E', sound_variant_choice: null, sound_volume: 'low' }, asked)
  done()
  assert.equal(b.contexts.length, 0, 'the account said off: no welcome')
})

test('the account says on (or cannot be read): the welcome plays once it answers', () => {
  for (const answer of ['on', 'failed']) {
    const b = browserGlobals()
    const s = load('index', b.globals)
    const done = s.startSoundPrefsSync()
    const asked = s.soundPrefsVersion()
    s.playWelcome()
    if (answer === 'on') s.applyServerSoundPrefs({ sound_enabled: true, sound_variant_choice: 'F' }, asked)
    done()
    assert.equal(b.contexts.length, 1, answer)
    assert.ok(voices(b.contexts[0]).length > 0, answer)
  }
})

test('logout and a different person signing in remove this browser\'s sound copy', () => {
  const pr = load('prefs')
  const auth = readFileSync(path.join(here, '..', 'src', 'lib', 'auth.ts'), 'utf8')
  assert.ok(auth.includes(`const SOUND_KEY = '${pr.SOUND_STORAGE_KEY}'`), 'auth.ts names the same key')
  const clear = auth.slice(auth.indexOf('export function clearAuth'), auth.indexOf('\n}', auth.indexOf('export function clearAuth')))
  assert.match(clear, /removeItem\(SOUND_KEY\)/)
  const set = auth.slice(auth.indexOf('export function setAuth'), auth.indexOf('\n}', auth.indexOf('export function setAuth')))
  assert.match(set, /previous\.id !== user\.id[\s\S]*removeItem\(SOUND_KEY\)/)
})

// ── Direct-message poller (lib/dmUnread) ─────────────────────────────────────

/** Loads src/lib/dmUnread.ts with React, the API and the sound module stubbed. */
function loadDmUnread() {
  const calls = { notify: 0 }
  const answers = []
  const stubs = {
    react: {
      useState: init => [init, () => {}],
      useEffect: fn => { stubs.react.cleanup = fn() },
    },
    '@/lib/api': { getDmUnreadCount: () => new Promise(resolve => answers.push(resolve)) },
    '@/lib/sound': { playSound: name => { if (name === 'notify') calls.notify++; return true } },
  }
  const file = path.join(here, '..', 'src', 'lib', 'dmUnread.ts')
  const js = ts.transpileModule(readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText
  const mod = { exports: {} }
  const context = vm.createContext({ console, Promise, setInterval: () => 1, clearInterval: () => {} })
  vm.runInContext(`(function (exports, require, module) {${js}
})`, context)(mod.exports, n => stubs[n], mod)
  const mount = () => { mod.exports.useDmUnread(); return stubs.react.cleanup }
  return { dm: mod.exports, mount, answers, calls }
}

test('a direct-message poll that answers after the last unsubscribe is ignored', async () => {
  const { mount, answers, calls } = loadDmUnread()
  const unmount = mount()              // first poll goes out…
  unmount()                            // …and the screen is left before it answers
  answers.shift()({ unread: 2 })       // stale answer: must not prime the next session
  await flush()
  mount()                              // back: the next session's first poll
  answers.shift()({ unread: 5 })
  await flush()
  assert.equal(calls.notify, 0, 'messages already waiting are a number on the badge, not a sound')
})

test('a direct-message count that rises while the app is open plays notify', async () => {
  const { dm, mount, answers, calls } = loadDmUnread()
  mount()
  answers.shift()({ unread: 1 })
  await flush()
  dm.refreshDmUnread()
  answers.shift()({ unread: 2 })
  await flush()
  assert.equal(calls.notify, 1)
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

test('defaults: on, brand style E, low volume — also with corrupt, retired or blocked storage', () => {
  const pr = load('prefs')
  assert.deepEqual({ ...pr.SOUND_DEFAULTS }, { enabled: true, variant: 'E', volume: 'low' })
  pr._setSoundStore(() => memoryStore())
  assert.deepEqual({ ...pr.readSoundPrefs() }, { enabled: true, variant: 'E', volume: 'low' })
  pr._setSoundStore(() => memoryStore({ [pr.SOUND_STORAGE_KEY]: '{"enabled":false,"variant":"B","volume":"medium"}' }))
  assert.deepEqual({ ...pr.readSoundPrefs() }, { enabled: false, variant: 'E', volume: 'medium' }, 'a first-sketch style reads as E')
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
  pr.writeSoundPrefs({ variant: 'F' })
  pr.writeSoundPrefs({ volume: 'loud', enabled: false })
  off()
  pr.writeSoundPrefs({ volume: 'medium' })
  assert.deepEqual(JSON.parse(store.data[pr.SOUND_STORAGE_KEY]), { enabled: false, variant: 'F', volume: 'medium' })
  assert.deepEqual(seen, [
    { enabled: true, variant: 'F', volume: 'low' },
    { enabled: false, variant: 'F', volume: 'low' },
  ])
})

test('only what the person set is stored: toggling sounds does not freeze the style', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  pr.writeSoundPrefs({ enabled: false })
  assert.deepEqual(JSON.parse(store.data[pr.SOUND_STORAGE_KEY]), { enabled: false })
  assert.equal(pr.readSoundPrefs().variant, 'E', 'still follows the brand sound')
  pr.writeSoundPrefs({ variant: 'D' })
  pr.writeSoundPrefs({ volume: 'medium' })
  assert.deepEqual(JSON.parse(store.data[pr.SOUND_STORAGE_KEY]), { enabled: false, variant: 'D', volume: 'medium' })
})

test('the account copy applies at boot unless the person changed it here meanwhile', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  const v0 = pr.soundPrefsVersion()
  assert.equal(pr.applyServerSoundPrefs({ sound_enabled: false, sound_variant: 'D', sound_variant_choice: 'D', sound_volume: 'medium' }, v0), true)
  assert.deepEqual({ ...pr.readSoundPrefs() }, { enabled: false, variant: 'D', volume: 'medium' })

  const v1 = pr.soundPrefsVersion()
  pr.writeSoundPrefs({ enabled: true })            // toggled while the GET was in flight
  assert.equal(pr.applyServerSoundPrefs({ sound_enabled: false }, v1), false)
  assert.equal(pr.readSoundPrefs().enabled, true)
})

test('the account copy is stored only as far as it is explicit: the brand default is never frozen', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  const stored = () => JSON.parse(store.data[pr.SOUND_STORAGE_KEY] ?? '{}')
  // Never picked: the server resolves the style to E but says there is no choice.
  pr.applyServerSoundPrefs({ sound_enabled: true, sound_variant: 'E', sound_variant_choice: null, sound_volume: 'low' }, pr.soundPrefsVersion())
  assert.equal('variant' in stored(), false, 'E is not written down as a choice')
  assert.equal(pr.readSoundChoice(), null)
  // Picked F on another device.
  pr.applyServerSoundPrefs({ sound_variant: 'F', sound_variant_choice: 'F' }, pr.soundPrefsVersion())
  assert.equal(stored().variant, 'F')
  // Went back to the brand sound on another device.
  pr.applyServerSoundPrefs({ sound_variant: 'E', sound_variant_choice: null }, pr.soundPrefsVersion())
  assert.equal('variant' in stored(), false)
  // A server that does not say (no choice field) leaves this browser's style alone.
  pr.writeSoundPrefs({ variant: 'D' })
  assert.equal(pr.applyServerSoundPrefs({ sound_variant: 'E' }, pr.soundPrefsVersion()), false)
  assert.equal(pr.readSoundChoice(), 'D')
})

test('choosing "Sonido de la marca" again removes the stored style and tells the account', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  pr.writeSoundPrefs({ variant: 'D', volume: 'medium' })
  assert.equal(pr.readSoundChoice(), 'D')
  const next = pr.writeSoundPrefs({ variant: null })
  assert.deepEqual(JSON.parse(store.data[pr.SOUND_STORAGE_KEY]), { volume: 'medium' })
  assert.equal(pr.readSoundChoice(), null)
  assert.equal(next.variant, 'E', 'plays the brand sound')
  assert.deepEqual({ ...pr.toServerSoundPrefs({ variant: null }) }, { sound_variant: null })
})

test('an older backend without the fields, or junk values, changes nothing', () => {
  const pr = load('prefs')
  const store = memoryStore()
  pr._setSoundStore(() => store)
  pr.writeSoundPrefs({ variant: 'F' })
  const v = pr.soundPrefsVersion()
  assert.equal(pr.applyServerSoundPrefs({ language: 'es' }, v), false)
  assert.equal(pr.applyServerSoundPrefs({ sound_variant: 'A', sound_volume: 9 }, v), false)
  assert.equal(pr.applyServerSoundPrefs(null, v), false)
  assert.equal(pr.readSoundPrefs().variant, 'F')
})

test('toServerSoundPrefs names the fields the way /me/preferences does', () => {
  const pr = load('prefs')
  assert.deepEqual({ ...pr.toServerSoundPrefs({ enabled: false, variant: 'E', volume: 'medium' }) },
    { sound_enabled: false, sound_variant: 'E', sound_volume: 'medium' })
  assert.deepEqual({ ...pr.toServerSoundPrefs({ variant: 'D' }) }, { sound_variant: 'D' })
})
