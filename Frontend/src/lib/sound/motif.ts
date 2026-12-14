/**
 * StockAI's sonic identity: one short motif and the few sounds derived from it.
 *
 * Pure data and arithmetic — no Web Audio here — so the same numbers drive the
 * player in the browser (player.ts), the unit tests, and the offline renderer
 * that writes audition WAVs for the owner.
 *
 * The motif is three notes from a pentatonic set, played with a soft sine or
 * triangle voice, a quick attack, an exponential release and one quiet,
 * low-passed echo that stands in for a room. Every sound is a fragment of it,
 * so they read as one family:
 *
 *   welcome  the whole motif           — once, when you enter the app
 *   success  first note → landing note — a meaningful action completed
 *   notify   a two-note fragment       — something new arrived while you work
 *
 * Three alternative motifs (A/B/C) ship so the owner can listen and choose.
 * They are original compositions; none imitates a product sound.
 */

export type SoundName = 'welcome' | 'success' | 'notify'
export type SoundVariant = 'A' | 'B' | 'C'
export type SoundVolume = 'low' | 'medium'

export const SOUND_NAMES: readonly SoundName[] = ['welcome', 'success', 'notify']
export const SOUND_VARIANTS: readonly SoundVariant[] = ['A', 'B', 'C']
export const SOUND_VOLUMES: readonly SoundVolume[] = ['low', 'medium']

/**
 * Master gain per volume step. `low` (the default) keeps the loudest sample
 * near −18 dBFS; `medium` is about 4 dB louder. There is deliberately no
 * "high": these sounds identify the brand, they must never startle.
 */
export const MASTER_GAIN: Record<SoundVolume, number> = { low: 0.15, medium: 0.24 }

/** Hard ceiling for any sound, echo tail included (seconds). */
export const MAX_DURATION = 0.7

/** Gain the exponential release decays to — inaudible, but > 0 as Web Audio requires. */
export const SILENCE = 0.0001

/** One sine/triangle component of a note. `decay` scales the note's release. */
export interface Partial {
  ratio: number
  gain: number
  type: 'sine' | 'triangle'
  decay: number
}

export interface Voice {
  partials: Partial[]
  /** A single delayed, low-passed copy of the dry signal: the "room". */
  echo: { delay: number; gain: number; lowpass: number }
}

/** A note as scheduled: times in seconds from the sound's start. */
export interface NoteEvent {
  freq: number
  start: number
  attack: number
  release: number
  gain: number
}

export interface SoundSpec {
  notes: NoteEvent[]
  voice: Voice
  /** Last sample of the sound, echo included (seconds). */
  duration: number
}

interface Motif {
  /** Three frequencies (Hz): the motif in order. */
  notes: [number, number, number]
  /** Which motif notes each two-note sound plays. */
  success: [number, number]
  notify: [number, number]
  voice: Voice
}

// Equal-tempered frequencies used below (A4 = 440 Hz).
const D5 = 587.33, G5 = 783.99, A5 = 880.0, B5 = 987.77
const E6 = 1318.51, Fs6 = 1479.98

export const MOTIFS: Record<SoundVariant, Motif> = {
  // A — "Lift": leap up a major sixth, settle a step down (D-major pentatonic).
  // Round sine with a faint octave. Stock replenished: up, then steady.
  A: {
    notes: [A5, Fs6, E6],
    success: [0, 2],   // A5 → E6, a rising fifth
    notify: [1, 2],    // F#6 → E6, a soft step down
    voice: {
      partials: [
        { ratio: 1, gain: 1, type: 'sine', decay: 1 },
        { ratio: 2, gain: 0.1, type: 'sine', decay: 0.6 },
      ],
      echo: { delay: 0.1, gain: 0.2, lowpass: 2400 },
    },
  },
  // B — "Swing": dip a fourth, then rise past the start (G-major pentatonic).
  // Warmer and lower: a triangle voice, closer to a wooden mallet.
  B: {
    notes: [G5, D5, A5],
    success: [1, 2],   // D5 → A5, a rising fifth
    notify: [0, 1],    // G5 → D5, a falling fourth
    voice: {
      partials: [
        { ratio: 1, gain: 0.9, type: 'triangle', decay: 1 },
      ],
      echo: { delay: 0.1, gain: 0.18, lowpass: 1800 },
    },
  },
  // C — "Return": up a fourth and back home (E-major pentatonic), glassy:
  // a sine with one faint inharmonic partial that fades first, like a bell.
  C: {
    notes: [B5, E6, B5],
    success: [0, 1],   // B5 → E6, a rising fourth
    notify: [1, 1],    // E6, E6 — a light double tap
    voice: {
      partials: [
        { ratio: 1, gain: 1, type: 'sine', decay: 1 },
        { ratio: 2.76, gain: 0.07, type: 'sine', decay: 0.4 },
      ],
      echo: { delay: 0.1, gain: 0.22, lowpass: 3000 },
    },
  },
}

const ATTACK = 0.008

// Rhythm and dynamics are shared by every variant: that is what makes A, B and
// C comparable — only the melody and the voice change.
const WELCOME = [
  { start: 0.0, release: 0.22, gain: 0.8 },
  { start: 0.1, release: 0.24, gain: 0.72 },
  { start: 0.2, release: 0.36, gain: 0.78 },
]
const SUCCESS = [
  { start: 0.0, release: 0.2, gain: 0.75 },
  { start: 0.09, release: 0.32, gain: 0.8 },
]
const NOTIFY = [
  { start: 0.0, release: 0.2, gain: 0.7 },
  { start: 0.11, release: 0.3, gain: 0.72 },
]

/** Seconds a note keeps sounding: its attack plus its longest partial release. */
export function noteLength(note: NoteEvent, voice: Voice): number {
  const longest = Math.max(...voice.partials.map(p => p.decay))
  return note.attack + note.release * longest
}

export function soundSpec(variant: SoundVariant, name: SoundName): SoundSpec {
  const motif = MOTIFS[variant] ?? MOTIFS.A
  const pick: number[] = name === 'welcome' ? [0, 1, 2] : motif[name]
  const shape = name === 'welcome' ? WELCOME : name === 'success' ? SUCCESS : NOTIFY
  const notes: NoteEvent[] = pick.map((idx, i) => ({
    freq: motif.notes[idx],
    start: shape[i].start,
    attack: ATTACK,
    release: shape[i].release,
    gain: shape[i].gain,
  }))
  const dryEnd = Math.max(...notes.map(n => n.start + noteLength(n, motif.voice)))
  return { notes, voice: motif.voice, duration: dryEnd + motif.voice.echo.delay }
}
