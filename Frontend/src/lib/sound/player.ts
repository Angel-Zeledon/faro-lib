import {
  MASTER_GAIN, SILENCE, soundSpec,
  type SoundName, type SoundVariant, type SoundVolume,
} from './motif'
import type { SoundPrefs } from './prefs'

/**
 * Web Audio side of the brand sounds: synthesis at runtime, no audio files.
 *
 * `createSoundPlayer` takes everything it touches from the outside (how to
 * build a context, the clock, whether the page has had a user gesture, the
 * preference) so the scheduling and the rules can be unit-tested with a fake
 * AudioContext. `index.ts` wires the browser in.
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
  'state' | 'currentTime' | 'destination' | 'resume'
  | 'createGain' | 'createOscillator' | 'createDelay' | 'createBiquadFilter'>

export interface SoundEnv {
  createContext: () => AudioContextLike | null
  /** Milliseconds, monotonic enough for a debounce. */
  now: () => number
  /** Whether the page has had a user gesture (navigator.userActivation). */
  hasUserActivation: () => boolean
  prefs: () => SoundPrefs
}

/**
 * Schedules one sound on `ctx` starting at `at` (context seconds) and returns
 * the time its last sample ends. Builds: partial oscillators → per-partial
 * envelope gain → dry bus → master; dry bus → delay → low-pass → echo gain →
 * master; master → destination. Disconnects itself when done.
 */
export function scheduleSound(
  ctx: AudioContextLike, variant: SoundVariant, name: SoundName, volume: SoundVolume, at: number,
): number {
  const spec = soundSpec(variant, name)
  const { voice } = spec

  const master = ctx.createGain()
  master.gain.setValueAtTime(MASTER_GAIN[volume] ?? MASTER_GAIN.low, at)
  master.connect(ctx.destination)

  const bus = ctx.createGain()
  bus.connect(master)

  const delay = ctx.createDelay(1)
  delay.delayTime.setValueAtTime(voice.echo.delay, at)
  const lowpass = ctx.createBiquadFilter()
  lowpass.type = 'lowpass'
  lowpass.frequency.setValueAtTime(voice.echo.lowpass, at)
  const echo = ctx.createGain()
  echo.gain.setValueAtTime(voice.echo.gain, at)
  bus.connect(delay)
  delay.connect(lowpass)
  lowpass.connect(echo)
  echo.connect(master)

  let lastStop = at
  let last: OscillatorNode | null = null
  for (const note of spec.notes) {
    const t0 = at + note.start
    for (const p of voice.partials) {
      const end = t0 + note.attack + note.release * p.decay
      const osc = ctx.createOscillator()
      osc.type = p.type
      osc.frequency.setValueAtTime(note.freq * p.ratio, t0)
      const env = ctx.createGain()
      env.gain.setValueAtTime(0, t0)
      env.gain.linearRampToValueAtTime(note.gain * p.gain, t0 + note.attack)
      env.gain.exponentialRampToValueAtTime(SILENCE, end)
      osc.connect(env)
      env.connect(bus)
      osc.start(t0)
      osc.stop(end + 0.02)
      if (end >= lastStop) { lastStop = end; last = osc }
    }
  }

  const endsAt = at + spec.duration
  // Let the echo ring out, then free the graph. `onended` fires on the
  // oscillator that stops last; the echo tail is at most one delay later.
  if (last) {
    last.onended = () => {
      setTimeout(() => {
        try { master.disconnect() } catch { /* already gone */ }
      }, Math.ceil(voice.echo.delay * 1000) + 50)
    }
  }
  return endsAt
}

export interface SoundPlayer {
  /** Plays a brand sound if the rules allow it. Returns whether it was scheduled. */
  play: (name: SoundName) => boolean
  /** "Probar" in Mi cuenta: plays even when sounds are off and ignores the gap. */
  preview: (name: SoundName, variant?: SoundVariant, volume?: SoundVolume) => boolean
  /** Call from a user gesture: creates/resumes the context while it is allowed. */
  unlock: () => void
}

export function createSoundPlayer(env: SoundEnv): SoundPlayer {
  let ctx: AudioContextLike | null = null
  let lastPlayed = -Infinity

  function context(): AudioContextLike | null {
    if (ctx && ctx.state !== 'closed') return ctx
    ctx = null
    if (!env.hasUserActivation()) return null
    ctx = env.createContext()
    return ctx
  }

  function start(c: AudioContextLike, name: SoundName, variant: SoundVariant, volume: SoundVolume): void {
    if (c.state === 'running') {
      scheduleSound(c, variant, name, volume, c.currentTime + LEAD_S)
      return
    }
    const asked = env.now()
    c.resume().then(() => {
      try {
        if (c.state !== 'running' || env.now() - asked > RESUME_GRACE_MS) return
        scheduleSound(c, variant, name, volume, c.currentTime + LEAD_S)
      } catch { /* see header: never throws */ }
    }, () => { /* refused: drop the sound */ })
  }

  function attempt(name: SoundName, variant: SoundVariant, volume: SoundVolume, rules: boolean): boolean {
    try {
      const t = env.now()
      if (rules && t - lastPlayed < MIN_GAP_MS) return false
      const c = context()
      if (!c) return false
      lastPlayed = t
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
