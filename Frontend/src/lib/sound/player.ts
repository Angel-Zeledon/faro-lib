import {
  CHORUS_LFO, MASTER_GAIN, RELEASE_FADE, RELEASE_FLOOR, TONE_LOWPASS_HZ, reverbImpulse, soundSpec, timbreOf,
  type SoundName, type SoundVariant, type SoundVolume,
} from './motif'
import type { SoundPrefs } from './prefs'

/**
 * Web Audio side of the brand sounds: synthesis at runtime, no audio files.
 *
 * `createSoundPlayer` takes everything it touches from the outside (how to
 * build a context, the clock, whether the page has had a user gesture, the
 * preference) so the scheduling and the rules can be unit-tested with a fake
 * AudioContext. `index.ts` wires the browser in. The audition WAVs are
 * rendered by running `scheduleSound` itself in an OfflineAudioContext.
 *
 * The rules, all enforced here rather than at each call site:
 *   - nothing plays while the preference is off;
 *   - at most one sound per MIN_GAP_MS — a burst of successes is one sound;
 *   - no AudioContext exists before the page has had a user gesture (the
 *     browser's autoplay policy would refuse it and log a warning anyway);
 *   - a suspended context is resumed, and a sound that could not start within
 *     RESUME_GRACE_MS is dropped, never played late out of context;
 *   - nothing here throws: a sound is decoration, never a reason for a screen
 *     to fail.
 */

export const MIN_GAP_MS = 1500
export const RESUME_GRACE_MS = 250
/** Scheduling lead, so the first attack is never clipped by a late callback. */
const LEAD_S = 0.01

export type AudioContextLike = Pick<AudioContext,
  'state' | 'currentTime' | 'destination' | 'sampleRate' | 'resume'
  | 'createGain' | 'createOscillator' | 'createBiquadFilter' | 'createStereoPanner'
  | 'createConvolver' | 'createWaveShaper' | 'createBuffer'>

export interface SoundEnv {
  createContext: () => AudioContextLike | null
  /** Milliseconds, monotonic enough for a debounce. */
  now: () => number
  /** Whether the page has had a user gesture (navigator.userActivation). */
  hasUserActivation: () => boolean
  prefs: () => SoundPrefs
}

/**
 * Soft limiter curve: transparent below 0.6, then a tanh knee that can never
 * exceed full scale. At the master levels used it only ever guards peaks.
 */
export function limiterCurve(size = 2049) {
  const curve = new Float32Array(size)
  for (let i = 0; i < size; i++) {
    const x = (i / (size - 1)) * 2 - 1
    const ax = Math.abs(x)
    const y = ax < 0.6 ? ax : 0.6 + 0.4 * Math.tanh((ax - 0.6) / 0.4)
    curve[i] = Math.sign(x) * y
  }
  return curve
}

// One room per (context, length, colour): generating it is cheap but not free.
const rooms = new WeakMap<object, Map<string, AudioBuffer>>()

function room(ctx: AudioContextLike, seconds: number, lowpass: number): AudioBuffer {
  let perCtx = rooms.get(ctx)
  if (!perCtx) { perCtx = new Map(); rooms.set(ctx, perCtx) }
  const key = `${seconds}:${lowpass}`
  let buf = perCtx.get(key)
  if (!buf) {
    const [l, r] = reverbImpulse(ctx.sampleRate, seconds, lowpass)
    buf = ctx.createBuffer(2, l.length, ctx.sampleRate)
    buf.getChannelData(0).set(l)
    buf.getChannelData(1).set(r)
    perCtx.set(key, buf)
  }
  return buf
}

/**
 * Schedules one sound on `ctx` starting at `at` (context seconds) and returns
 * the time its last sample ends. The graph:
 *
 *   per note, per partial: two chorus oscillators (±cents, slow LFO on their
 *   detune, an optional FM modulator for the bell attack) → stereo panners →
 *   envelope gain → dry bus
 *   dry bus → tone low-pass;  dry bus → convolver (synthesized room) → wet
 *   gain → tone low-pass;  tone low-pass → master gain → soft limiter → out
 *
 * Disconnects itself when done.
 */
export function scheduleSound(
  ctx: AudioContextLike, variant: SoundVariant, name: SoundName, volume: SoundVolume, at: number,
): number {
  const spec = soundSpec(variant, name)
  const { voice } = spec
  const endsAt = at + spec.duration

  const limiter = ctx.createWaveShaper()
  limiter.curve = limiterCurve()
  limiter.connect(ctx.destination)
  const master = ctx.createGain()
  master.gain.setValueAtTime(MASTER_GAIN[volume] ?? MASTER_GAIN.low, at)
  master.connect(limiter)
  const tone = ctx.createBiquadFilter()
  tone.type = 'lowpass'
  tone.frequency.setValueAtTime(TONE_LOWPASS_HZ, at)
  tone.connect(master)

  const bus = ctx.createGain()
  bus.connect(tone)
  const convolver = ctx.createConvolver()
  convolver.normalize = true
  convolver.buffer = room(ctx, spec.reverbSeconds, voice.reverbLowpass)
  const wet = ctx.createGain()
  wet.gain.setValueAtTime(voice.reverbWet, at)
  bus.connect(convolver)
  convolver.connect(wet)
  wet.connect(tone)

  // One slow LFO for the whole sound; voice B gets it inverted so the two
  // chorus voices drift apart and back together.
  const lfo = ctx.createOscillator()
  lfo.type = 'sine'
  lfo.frequency.setValueAtTime(CHORUS_LFO.rate, at)
  const lfoUp = ctx.createGain()
  lfoUp.gain.setValueAtTime(CHORUS_LFO.depth, at)
  const lfoDown = ctx.createGain()
  lfoDown.gain.setValueAtTime(-CHORUS_LFO.depth, at)
  lfo.connect(lfoUp)
  lfo.connect(lfoDown)
  lfo.start(at)
  lfo.stop(endsAt)

  let lastStop = at
  let last: OscillatorNode | null = null
  for (const note of spec.notes) {
    const timbre = timbreOf(voice, note.layer)
    const t0 = at + note.start
    const peakAt = t0 + note.attack
    const holdEnd = peakAt + note.hold
    const carriers: OscillatorNode[] = []

    for (const p of timbre.partials) {
      const peak = note.gain * p.gain
      const decayed = holdEnd + note.release * p.decay
      const end = decayed + RELEASE_FADE
      const env = ctx.createGain()
      env.gain.setValueAtTime(0, t0)
      env.gain.linearRampToValueAtTime(peak, peakAt)
      env.gain.setValueAtTime(peak, holdEnd)
      env.gain.exponentialRampToValueAtTime(peak * RELEASE_FLOOR, decayed)
      env.gain.linearRampToValueAtTime(0, end)
      env.connect(bus)
      for (const side of [1, -1]) {
        const osc = ctx.createOscillator()
        osc.type = 'sine'
        osc.frequency.setValueAtTime(note.freq * p.ratio, t0)
        osc.detune.setValueAtTime(side * timbre.chorusCents, t0)
        ;(side > 0 ? lfoUp : lfoDown).connect(osc.detune)
        const pan = ctx.createStereoPanner()
        pan.pan.setValueAtTime(Math.max(-1, Math.min(1, note.pan + side * timbre.width)), t0)
        const half = ctx.createGain()
        half.gain.setValueAtTime(0.5, t0)
        osc.connect(half)
        half.connect(pan)
        pan.connect(env)
        osc.start(t0)
        osc.stop(end + 0.02)
        if (p.ratio === 1) carriers.push(osc)
        if (end >= lastStop) { lastStop = end; last = osc }
      }
    }

    // FM bell attack on the fundamental: a bright, glassy strike that melts
    // into the plain partials within `decay` seconds.
    if (timbre.fm && carriers.length) {
      const mod = ctx.createOscillator()
      mod.type = 'sine'
      mod.frequency.setValueAtTime(note.freq * timbre.fm.ratio, t0)
      const depth = ctx.createGain()
      depth.gain.setValueAtTime(note.freq * timbre.fm.index, t0)
      depth.gain.exponentialRampToValueAtTime(0.01, t0 + timbre.fm.decay)
      mod.connect(depth)
      for (const c of carriers) depth.connect(c.frequency)
      mod.start(t0)
      mod.stop(t0 + timbre.fm.decay + 0.02)
    }
  }

  // Let the room ring out, then free the graph.
  if (last) {
    last.onended = () => {
      setTimeout(() => {
        try { limiter.disconnect() } catch { /* already gone */ }
      }, Math.ceil(spec.reverbSeconds * 1000) + 50)
    }
  }
  return endsAt
}

export interface SoundPlayer {
  /** Plays a brand sound if the rules allow it. Returns whether it was started
   *  (on a suspended context it still depends on resume()). */
  play: (name: SoundName) => boolean
  /** "Probar" in Mi cuenta: plays even when sounds are off and ignores the gap. */
  preview: (name: SoundName, variant?: SoundVariant, volume?: SoundVolume) => boolean
  /** Call from a user gesture: creates/resumes the context while it is allowed. */
  unlock: () => void
}

export function createSoundPlayer(env: SoundEnv): SoundPlayer {
  let ctx: AudioContextLike | null = null
  // When the last sound was actually scheduled. Set only then: a sound that
  // was refused, or whose resume failed or came too late, must not silence
  // the next one for 1.5 s.
  let lastPlayed = -Infinity
  // A sound is waiting on resume(): a second one now would double it once
  // the context runs. Bounded by the grace period, so a resume() that never
  // settles cannot mute the app.
  let resumingSince = -Infinity

  function context(): AudioContextLike | null {
    if (ctx && ctx.state !== 'closed') return ctx
    ctx = null
    if (!env.hasUserActivation()) return null
    ctx = env.createContext()
    return ctx
  }

  function schedule(c: AudioContextLike, name: SoundName, variant: SoundVariant, volume: SoundVolume): void {
    scheduleSound(c, variant, name, volume, c.currentTime + LEAD_S)
    lastPlayed = env.now()
  }

  function start(c: AudioContextLike, name: SoundName, variant: SoundVariant, volume: SoundVolume): void {
    if (c.state === 'running') {
      schedule(c, name, variant, volume)
      return
    }
    const asked = env.now()
    resumingSince = asked
    c.resume().then(() => {
      resumingSince = -Infinity
      try {
        if (c.state !== 'running' || env.now() - asked > RESUME_GRACE_MS) return
        schedule(c, name, variant, volume)
      } catch { /* see header: never throws */ }
    }, () => { resumingSince = -Infinity /* refused: drop the sound */ })
  }

  function attempt(name: SoundName, variant: SoundVariant, volume: SoundVolume, rules: boolean): boolean {
    try {
      const t = env.now()
      if (rules && (t - lastPlayed < MIN_GAP_MS || t - resumingSince <= RESUME_GRACE_MS)) return false
      const c = context()
      if (!c) return false
      start(c, name, variant, volume)
      return true
    } catch {
      return false
    }
  }

  return {
    play(name) {
      try {
        const p = env.prefs()
        if (!p.enabled) return false
        return attempt(name, p.variant, p.volume, true)
      } catch {
        return false
      }
    },
    preview(name, variant, volume) {
      try {
        const p = env.prefs()
        return attempt(name, variant ?? p.variant, volume ?? p.volume, false)
      } catch {
        return false
      }
    },
    unlock() {
      try {
        if (!env.prefs().enabled) return
        const c = context()
        if (c && c.state === 'suspended') c.resume().catch(() => { /* still locked */ })
      } catch { /* never throws */ }
    },
  }
}
