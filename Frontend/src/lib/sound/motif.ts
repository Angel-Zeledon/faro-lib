/**
 * StockAI's sonic identity: a small family of warm, glassy sounds.
 *
 * Pure data and arithmetic — no Web Audio here — so the same numbers drive the
 * player in the browser (player.ts), the unit tests, and the offline render
 * that writes the audition WAVs (which runs player.ts itself in an
 * OfflineAudioContext, so the files ARE what the app plays).
 *
 * The aesthetic (owner, 2026-12-13: "más estilo Windows Vista, tipo
 * Macintosh"): layered bell partials with a soft FM attack, a slow pad
 * underneath, a light two-voice chorus, a synthesized room and stereo width.
 * The melodies, voicings and rhythms are original — none reproduces a system
 * sound of any product.
 *
 *   welcome  the signature: a short rising arpeggio that blooms into a held
 *            chord — once, when you enter the app (~1.9 s with its tail)
 *   success  a two-note rising chime with a sparkle (~0.85 s)
 *   notify   a soft glassy ping, single or double (~0.55 s)
 *
 * Three variants ship (D/E/F). The owner chose E · Calidez as THE brand sound
 * (2026-12-13): it is the default and comes first in the picker; D and F stay
 * selectable.
 */

export type SoundName = 'welcome' | 'success' | 'notify'
export type SoundVariant = 'D' | 'E' | 'F'
export type SoundVolume = 'low' | 'medium'

export const SOUND_NAMES: readonly SoundName[] = ['welcome', 'success', 'notify']
/** The brand sound: what everybody hears until they pick another style. */
export const BRAND_VARIANT: SoundVariant = 'E'

/** Picker order: the brand sound first. */
export const SOUND_VARIANTS: readonly SoundVariant[] = ['E', 'D', 'F']
export const SOUND_VOLUMES: readonly SoundVolume[] = ['low', 'medium']

/**
 * Master gain per volume step, applied before the soft limiter. `low` (the
 * default) keeps the loudest sample between about −17 and −21 dBFS; `medium` is ~4 dB louder.
 * There is deliberately no "high": these sounds identify the brand, they must
 * never startle.
 */
export const MASTER_GAIN: Record<SoundVolume, number> = { low: 0.15, medium: 0.24 }

/** Final low-pass: nothing harsh above it. */
export const TONE_LOWPASS_HZ = 8000

/** Longest each sound may last, tail included (seconds). */
export const MAX_DURATION: Record<SoundName, number> = { welcome: 2.0, success: 0.9, notify: 0.6 }

/**
 * A release falls exponentially to this fraction of the note's peak (−60 dB),
 * then fades linearly to zero over RELEASE_FADE seconds. Relative to the peak,
 * so a soft pad and a bright bell decay at a natural, similar pace.
 */
export const RELEASE_FLOOR = 0.001
export const RELEASE_FADE = 0.03

/** Chorus LFO: a slow wobble of the two voices' detune, in cents. */
export const CHORUS_LFO = { rate: 0.35, depth: 2 }

/** One sine component of a timbre. `decay` scales the note's release for it. */
export interface Partial {
  ratio: number
  gain: number
  decay: number
}

export interface Timbre {
  partials: Partial[]
  /** Optional FM bell attack: a modulator at `ratio`× the note whose
   *  deviation starts at `index`× the note frequency and fades in `decay` s. */
  fm?: { ratio: number; index: number; decay: number }
  /** The two chorus voices sit at ±cents and are panned ±width. */
  chorusCents: number
  width: number
}

export type Layer = 'bell' | 'pad' | 'sparkle'

export interface Voice {
  bell: Timbre
  pad: Timbre
  sparkle: Timbre
  /** Wet level of the synthesized room (ConvolverNode). */
  reverbWet: number
  /** Colour of the room's noise (one-pole low-pass, Hz). */
  reverbLowpass: number
}

/** A note as scheduled: times in seconds from the sound's start. */
export interface NoteEvent {
  layer: Layer
  freq: number
  start: number
  attack: number
  hold: number
  release: number
  gain: number
  /** Stereo position of the note, −1…1 (the chorus spreads around it). */
  pan: number
}

export interface SoundSpec {
  notes: NoteEvent[]
  voice: Voice
  /** Length of the room's impulse response (s). */
  reverbSeconds: number
  /** Last sample of the sound, room tail included (s). */
  duration: number
}

// Equal-tempered frequencies used below (A4 = 440 Hz).
const G3 = 196.0, A3 = 220.0
const D4 = 293.66, F$4 = 369.99, G4 = 392.0, E4 = 329.63, G$4 = 415.3, A4 = 440.0, B4 = 493.88
const C$5 = 554.37, D5 = 587.33, E5 = 659.25, F$5 = 739.99, G5 = 783.99, A5 = 880.0, B5 = 987.77
const C$6 = 1108.73, D6 = 1174.66, E6 = 1318.51, F$6 = 1479.98, G$6 = 1661.22
const A6 = 1760.0, B6 = 1975.53, C$7 = 2217.46, E7 = 2637.02

type N = [Layer, number, number, number, number, number, number, number?]
//        layer  freq    start   attack  hold    release gain    pan

function notes(list: N[]): NoteEvent[] {
  return list.map(([layer, freq, start, attack, hold, release, gain, pan]) =>
    ({ layer, freq, start, attack, hold, release, gain, pan: pan ?? 0 }))
}

interface Design {
  voice: Voice
  sounds: Record<SoundName, { notes: NoteEvent[]; reverbSeconds: number }>
}

const B = 0.004 // bell attack: quick, but never a click

export const DESIGNS: Record<SoundVariant, Design> = {
  // D — "Cristal": a glass bell over a soft pad, D major add9.
  // Welcome climbs D–A–E (fifths) and lands on F#, while Dadd9 blooms below.
  D: {
    voice: {
      bell: {
        partials: [
          { ratio: 1, gain: 1, decay: 1 },
          { ratio: 2, gain: 0.28, decay: 0.6 },
          { ratio: 3.01, gain: 0.08, decay: 0.35 },   // a twelfth, slightly off: shimmer
          { ratio: 5.43, gain: 0.025, decay: 0.2 },   // inharmonic glass partial
        ],
        fm: { ratio: 3.5, index: 1.1, decay: 0.08 },
        chorusCents: 5, width: 0.35,
      },
      pad: {
        partials: [{ ratio: 1, gain: 1, decay: 1 }, { ratio: 2, gain: 0.18, decay: 1 }],
        chorusCents: 7, width: 0.5,
      },
      sparkle: {
        partials: [{ ratio: 1, gain: 1, decay: 1 }, { ratio: 2.76, gain: 0.2, decay: 0.5 }],
        fm: { ratio: 2, index: 0.5, decay: 0.04 },
        chorusCents: 4, width: 0.6,
      },
      reverbWet: 0.45, reverbLowpass: 4200,
    },
    sounds: {
      welcome: {
        notes: notes([
          ['bell', D5, 0.0, B, 0, 0.9, 0.84, -0.2],
          ['bell', A5, 0.075, B, 0, 0.9, 0.76, -0.05],
          ['bell', E6, 0.15, B, 0, 1, 0.68, 0.1],
          ['bell', F$6, 0.27, B, 0, 1.1, 0.8, 0.2],
          ['pad', D4, 0.15, 0.28, 0.35, 0.7, 0.22, -0.3],
          ['pad', A4, 0.15, 0.28, 0.35, 0.7, 0.22, 0.3],
          ['pad', E5, 0.15, 0.28, 0.35, 0.7, 0.2, -0.15],
          ['pad', F$5, 0.15, 0.28, 0.35, 0.7, 0.2, 0.15],
        ]),
        reverbSeconds: 0.45,
      },
      success: {
        notes: notes([
          ['bell', A5, 0.0, B, 0, 0.45, 0.8, -0.15],
          ['bell', D6, 0.09, B, 0, 0.6, 0.84, 0.15],
          ['sparkle', A6, 0.12, B, 0, 0.3, 0.16, 0.4],
          ['sparkle', E7, 0.16, B, 0, 0.25, 0.1, -0.4],
        ]),
        reverbSeconds: 0.17,
      },
      notify: {
        notes: notes([
          ['bell', E6, 0.0, B, 0, 0.4, 0.76, 0.1],
          ['bell', A5, 0.0, B, 0, 0.34, 0.32, -0.1],
        ]),
        reverbSeconds: 0.16,
      },
    },
  },

  // E — "Calidez": THE BRAND SOUND. A warm electric-piano / marimba voice over
  // a pad, G major 9.
  // Welcome walks up G–B–D, pauses, and opens to A over Gmaj9.
  E: {
    voice: {
      bell: {
        partials: [
          { ratio: 1, gain: 1, decay: 1 },
          { ratio: 2, gain: 0.22, decay: 0.5 },
          { ratio: 3.93, gain: 0.06, decay: 0.12 },   // marimba-like overtone
          { ratio: 7.1, gain: 0.015, decay: 0.06 },   // the tine's brief knock
        ],
        fm: { ratio: 1, index: 0.6, decay: 0.12 },
        chorusCents: 4, width: 0.3,
      },
      pad: {
        partials: [
          { ratio: 1, gain: 1, decay: 1 },
          { ratio: 2, gain: 0.12, decay: 1 },
          { ratio: 3, gain: 0.04, decay: 1 },
        ],
        chorusCents: 6, width: 0.5,
      },
      sparkle: {
        partials: [{ ratio: 1, gain: 1, decay: 1 }, { ratio: 4.2, gain: 0.1, decay: 0.3 }],
        fm: { ratio: 3, index: 0.4, decay: 0.03 },
        chorusCents: 4, width: 0.6,
      },
      reverbWet: 0.38, reverbLowpass: 3600,
    },
    sounds: {
      welcome: {
        notes: notes([
          ['bell', G4, 0.0, B, 0, 0.95, 1, -0.2],
          ['bell', B4, 0.1, B, 0, 0.95, 0.92, -0.07],
          ['bell', D5, 0.2, B, 0, 1, 0.88, 0.07],
          ['bell', A5, 0.36, B, 0, 1, 0.92, 0.2],
          ['pad', G3, 0.28, 0.25, 0.3, 0.65, 0.18, -0.3],
          ['pad', D4, 0.28, 0.25, 0.3, 0.65, 0.18, 0.3],
          ['pad', F$4, 0.28, 0.25, 0.3, 0.65, 0.16, -0.15],
          ['pad', A4, 0.28, 0.25, 0.3, 0.65, 0.16, 0.15],
          ['pad', B4, 0.28, 0.25, 0.3, 0.65, 0.14, 0.0],
        ]),
        reverbSeconds: 0.45,
      },
      success: {
        notes: notes([
          ['bell', D5, 0.0, B, 0, 0.5, 0.96, -0.15],
          ['bell', G5, 0.11, B, 0, 0.6, 1, 0.15],
          ['sparkle', B6, 0.15, B, 0, 0.3, 0.12, 0.4],
        ]),
        reverbSeconds: 0.15,
      },
      notify: {
        notes: notes([
          ['bell', B5, 0.0, B, 0, 0.26, 0.8, -0.1],
          ['bell', B5, 0.12, B, 0, 0.3, 0.72, 0.1],
        ]),
        reverbSeconds: 0.14,
      },
    },
  },

  // F — "Aire": an airy pad that blooms first, chimes rising through A maj7
  // above it (E–A–C#–G#).
  F: {
    voice: {
      bell: {
        partials: [
          { ratio: 1, gain: 1, decay: 1 },
          { ratio: 2, gain: 0.15, decay: 0.6 },
          { ratio: 2.76, gain: 0.07, decay: 0.4 },
          { ratio: 5.4, gain: 0.02, decay: 0.2 },
        ],
        fm: { ratio: 1.4, index: 0.8, decay: 0.06 },
        chorusCents: 6, width: 0.4,
      },
      pad: {
        partials: [
          { ratio: 1, gain: 1, decay: 1 },
          { ratio: 2, gain: 0.25, decay: 1 },
          { ratio: 3, gain: 0.06, decay: 1 },
          { ratio: 4, gain: 0.03, decay: 1 },
        ],
        chorusCents: 7, width: 0.6,
      },
      sparkle: {
        partials: [{ ratio: 1, gain: 1, decay: 1 }, { ratio: 3.1, gain: 0.12, decay: 0.3 }],
        chorusCents: 5, width: 0.6,
      },
      reverbWet: 0.5, reverbLowpass: 4800,
    },
    sounds: {
      welcome: {
        notes: notes([
          ['pad', A3, 0.0, 0.4, 0.4, 0.7, 0.2, -0.3],
          ['pad', E4, 0.0, 0.4, 0.4, 0.7, 0.2, 0.3],
          ['pad', G$4, 0.0, 0.4, 0.4, 0.7, 0.18, -0.15],
          ['pad', C$5, 0.0, 0.4, 0.4, 0.7, 0.18, 0.15],
          ['bell', E5, 0.12, B, 0, 0.8, 0.64, -0.25],
          ['bell', A5, 0.22, B, 0, 0.85, 0.6, -0.08],
          ['bell', C$6, 0.32, B, 0, 0.9, 0.6, 0.08],
          ['bell', G$6, 0.48, B, 0, 0.95, 0.56, 0.25],
        ]),
        reverbSeconds: 0.43,
      },
      success: {
        notes: notes([
          ['pad', A4, 0.0, 0.08, 0.1, 0.4, 0.12, -0.3],
          ['pad', E5, 0.0, 0.08, 0.1, 0.4, 0.12, 0.3],
          ['bell', A5, 0.0, B, 0, 0.45, 0.76, -0.15],
          ['bell', E6, 0.1, B, 0, 0.58, 0.8, 0.15],
          ['sparkle', C$7, 0.14, B, 0, 0.3, 0.1, 0.4],
        ]),
        reverbSeconds: 0.18,
      },
      notify: {
        notes: notes([
          ['bell', C$6, 0.0, B, 0, 0.38, 0.72, 0.1],
          ['pad', E5, 0.0, 0.05, 0.05, 0.3, 0.1, -0.2],
        ]),
        reverbSeconds: 0.16,
      },
    },
  },
}

export function timbreOf(voice: Voice, layer: Layer): Timbre {
  return voice[layer]
}

/** Seconds a note keeps sounding: attack + hold + its longest partial release + fade. */
export function noteLength(note: NoteEvent, timbre: Timbre): number {
  const longest = Math.max(...timbre.partials.map(p => p.decay))
  return note.attack + note.hold + note.release * longest + RELEASE_FADE
}

export function soundSpec(variant: SoundVariant, name: SoundName): SoundSpec {
  const design = DESIGNS[variant] ?? DESIGNS[BRAND_VARIANT]
  const { notes: list, reverbSeconds } = design.sounds[name]
  const dryEnd = Math.max(...list.map(n => n.start + noteLength(n, timbreOf(design.voice, n.layer))))
  return { notes: list, voice: design.voice, reverbSeconds, duration: dryEnd + reverbSeconds }
}

/**
 * The synthesized room: stereo decaying noise, low-passed, reaching −60 dB at
 * its end, after a short pre-delay. Seeded, so every render is identical and
 * the two channels differ (that difference is the stereo width).
 */
export function reverbImpulse(
  sampleRate: number, seconds: number, lowpassHz: number, seed = 0x5eed,
): [Float32Array, Float32Array] {
  const length = Math.max(1, Math.round(seconds * sampleRate))
  const predelay = Math.round(0.008 * sampleRate)
  const k = Math.log(1000) / seconds                    // −60 dB at the end
  const a = Math.exp(-2 * Math.PI * lowpassHz / sampleRate)
  let s = seed >>> 0
  const rand = () => {                                   // mulberry32
    s = (s + 0x6d2b79f5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
  const out: [Float32Array, Float32Array] = [new Float32Array(length), new Float32Array(length)]
  for (const ch of out) {
    let y = 0
    for (let i = predelay; i < length; i++) {
      y = (1 - a) * (rand() * 2 - 1) + a * y
      ch[i] = y * Math.exp(-k * ((i - predelay) / sampleRate))
    }
  }
  return out
}
