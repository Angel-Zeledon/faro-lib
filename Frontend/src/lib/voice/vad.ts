/**
 * Voice mode — voice-activity detection for server transcription.
 *
 * Pure: it is fed one loudness reading (RMS of the microphone signal, 0..1)
 * per tick with the time it was taken, and answers with the moments an
 * utterance starts and ends. No DOM, no Web Audio — the recogniser in
 * components/voice/serverRecognition.ts does the listening and the recording,
 * and Frontend/tests/voice_vad.mjs feeds this synthetic sequences.
 *
 * How it decides:
 *   · the first CALIBRATION_MS set the noise floor (a low percentile of what
 *     was heard, so a word said right away does not become "silence");
 *   · the threshold is the floor times THRESHOLD_FACTOR (about +9.5 dB), never
 *     below MIN_THRESHOLD; while idle the floor follows the room — down fast,
 *     up slowly, and only with readings under the threshold;
 *   · speech STARTS after START_MS above the threshold; the clip should begin
 *     PRE_ROLL_MS before that onset, so the first syllable is kept;
 *   · it ENDS after END_SILENCE_MS under the (lower) release threshold, or
 *     when it has lasted MAX_SPEECH_MS;
 *   · an utterance with less than MIN_SPEECH_MS of voice is not kept (a cough,
 *     a door, a click);
 *   · an utterance cut at the maximum lifts the floor to the quietest reading
 *     it contained: real speech pauses between words, steady noise (a fan, a
 *     radio) does not — so steady noise stops counting as speech.
 */
import { MAX_CLIP_SECONDS } from './contract'

export const VAD_TICK_MS = 30
export const CALIBRATION_MS = 500
export const THRESHOLD_FACTOR = 3
export const MIN_THRESHOLD = 0.01
/** Once speech started it continues while above threshold × this. */
export const RELEASE_FACTOR = 0.7
export const START_MS = 150
export const PRE_ROLL_MS = 300
export const END_SILENCE_MS = 700
export const MIN_SPEECH_MS = 300
/** A dip shorter than this does not cancel an onset. */
export const ONSET_GAP_MS = 60
export const MAX_SPEECH_MS = MAX_CLIP_SECONDS * 1000 - PRE_ROLL_MS - END_SILENCE_MS
/** Floor tracking time constants while idle. */
const FLOOR_TAU_UP_MS = 2000
const FLOOR_TAU_DOWN_MS = 150
/** Which percentile of the calibration readings becomes the floor. */
const CALIBRATION_PERCENTILE = 0.3

export interface VadOptions {
  calibrationMs: number
  thresholdFactor: number
  minThreshold: number
  releaseFactor: number
  startMs: number
  preRollMs: number
  endSilenceMs: number
  minSpeechMs: number
  maxSpeechMs: number
  onsetGapMs: number
}

export const VAD_DEFAULTS: VadOptions = {
  calibrationMs: CALIBRATION_MS,
  thresholdFactor: THRESHOLD_FACTOR,
  minThreshold: MIN_THRESHOLD,
  releaseFactor: RELEASE_FACTOR,
  startMs: START_MS,
  preRollMs: PRE_ROLL_MS,
  endSilenceMs: END_SILENCE_MS,
  minSpeechMs: MIN_SPEECH_MS,
  maxSpeechMs: MAX_SPEECH_MS,
  onsetGapMs: ONSET_GAP_MS,
}

export type VadEndReason = 'silence' | 'max' | 'forced'

export type VadEvent =
  /** Speech confirmed at `at`; it began at `onsetAt`; the clip should start
   *  at `clipStartAt` (the pre-roll). */
  | { type: 'start'; at: number; onsetAt: number; clipStartAt: number }
  /** The utterance is over. `keep` is false when it held too little voice. */
  | { type: 'end'; at: number; reason: VadEndReason; speechMs: number; keep: boolean }

export type VadState = 'calibrating' | 'idle' | 'onset' | 'speech'

export interface Vad {
  /** One reading. Returns the events it caused (usually none). */
  push(rms: number, now: number): VadEvent[]
  /** End the current utterance now (the recorder hit its own limit). */
  forceEnd(now: number): VadEvent[]
  /** Drop any utterance in progress without an event and listen again. */
  reset(): void
  readonly state: VadState
  readonly floor: number
  readonly threshold: number
}

export function createVad(options: Partial<VadOptions> = {}): Vad {
  const o: VadOptions = { ...VAD_DEFAULTS, ...options }
  let state: VadState = 'calibrating'
  let startedAt: number | null = null
  let calibration: number[] = []
  let floor = o.minThreshold / o.thresholdFactor
  let lastTick: number | null = null
  let onsetAt = 0
  let lastAboveAt = 0
  let minDuring = Infinity

  const threshold = () => Math.max(o.minThreshold, floor * o.thresholdFactor)

  const finish = (now: number, reason: VadEndReason): VadEvent[] => {
    const speechMs = Math.max(0, lastAboveAt - onsetAt)
    // Cut at the maximum: whatever never went quiet in all that time is the
    // room, not a voice.
    if (reason === 'max' && Number.isFinite(minDuring)) floor = Math.max(floor, minDuring)
    state = 'idle'
    minDuring = Infinity
    return [{ type: 'end', at: now, reason, speechMs, keep: speechMs >= o.minSpeechMs }]
  }

  const push = (rmsIn: number, now: number): VadEvent[] => {
    const rms = Number.isFinite(rmsIn) && rmsIn > 0 ? rmsIn : 0
    const dt = lastTick === null ? 0 : Math.max(0, now - lastTick)
    lastTick = now

    if (state === 'calibrating') {
      if (startedAt === null) startedAt = now
      calibration.push(rms)
      if (now - startedAt >= o.calibrationMs) {
        const sorted = [...calibration].sort((a, b) => a - b)
        floor = sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * CALIBRATION_PERCENTILE))] ?? floor
        calibration = []
        state = 'idle'
      }
      return []
    }

    const th = threshold()

    if (state === 'idle') {
      if (rms >= th) {
        state = 'onset'
        onsetAt = now
        lastAboveAt = now
        minDuring = rms
      } else {
        const tau = rms < floor ? FLOOR_TAU_DOWN_MS : FLOOR_TAU_UP_MS
        floor += (rms - floor) * (1 - Math.exp(-dt / tau))
      }
      return []
    }

    if (state === 'onset') {
      minDuring = Math.min(minDuring, rms)
      if (rms >= th) {
        lastAboveAt = now
        if (now - onsetAt >= o.startMs) {
          state = 'speech'
          return [{ type: 'start', at: now, onsetAt, clipStartAt: onsetAt - o.preRollMs }]
        }
      } else if (now - lastAboveAt > o.onsetGapMs) {
        state = 'idle'
      }
      return []
    }

    // speech
    minDuring = Math.min(minDuring, rms)
    if (rms >= th * o.releaseFactor) lastAboveAt = now
    if (now - onsetAt >= o.maxSpeechMs) return finish(now, 'max')
    if (now - lastAboveAt >= o.endSilenceMs) return finish(now, 'silence')
    return []
  }

  return {
    push,
    forceEnd: now => (state === 'speech' ? finish(now, 'forced') : []),
    reset: () => { if (state !== 'calibrating') state = 'idle'; minDuring = Infinity },
    get state() { return state },
    get floor() { return floor },
    get threshold() { return threshold() },
  }
}

/** Root-mean-square of a block of samples in -1..1. */
export function rmsOf(samples: ArrayLike<number>): number {
  const n = samples.length
  if (!n) return 0
  let sum = 0
  for (let i = 0; i < n; i++) sum += samples[i] * samples[i]
  return Math.sqrt(sum / n)
}

/** Recording formats, best first: Opus in WebM (Chrome, Edge, Firefox), Opus
 *  in Ogg (older Firefox), MP4/AAC (Safari). */
export const CLIP_MIME_TYPES = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'] as const

/** The first format the browser can record, or '' (let it choose). */
export function pickMimeType(isTypeSupported: (type: string) => boolean): string {
  for (const type of CLIP_MIME_TYPES) {
    try { if (isTypeSupported(type)) return type } catch { /* try the next */ }
  }
  return ''
}

/** The file name the upload carries, by container. */
export function clipFileName(mime: string): string {
  const base = mime.split(';')[0].trim().toLowerCase()
  if (base === 'audio/ogg') return 'clip.ogg'
  if (base === 'audio/mp4' || base === 'audio/aac' || base === 'audio/x-m4a') return 'clip.m4a'
  if (base === 'audio/wav' || base === 'audio/x-wav') return 'clip.wav'
  if (base === 'audio/mpeg') return 'clip.mp3'
  return 'clip.webm'
}
