/**
 * Voice mode — speech to text on the server (owner, 2026-11-10: the browser's
 * recogniser is not precise enough). Used instead of the browser's recogniser
 * when the company's AI provider can transcribe (GET /voice/capabilities).
 *
 * It implements the same `Recognition` shape as speech.ts, so VoiceProvider
 * drives it like the browser's: start / abort, `onresult` with interim and
 * final results, `onerror`, `onend`, `onstart`.
 *
 * What it does:
 *   · opens the microphone once (echo cancellation, noise suppression, gain
 *     control) and releases it on abort/stop — the browser's mic indicator
 *     goes away with it;
 *   · measures loudness every VAD_TICK_MS (AnalyserNode RMS) and lets the pure
 *     detector in lib/voice/vad.ts decide where an utterance starts and ends;
 *   · records with MediaRecorder, and uploads ONLY the utterance — never the
 *     room in between — to POST /voice/transcribe, with the language and the
 *     names on screen as hints.
 *
 * Why rotating recorders and not one recorder cut into pieces: a WebM/Ogg/MP4
 * stream cut at an arbitrary timeslice is not a valid file past its first
 * piece (the blocks belong to a cluster whose header is in an earlier piece),
 * so "header chunk + the last few chunks" does not decode. Instead a fresh
 * recorder is started every ROTATE_MS while nobody speaks, and the previous
 * one is kept until the new one is old enough to hold the pre-roll. When
 * speech starts, the youngest recorder that began before the pre-roll is
 * claimed and the rest are dropped; when speech ends that recorder is
 * stopped and its file — complete, header first — is the clip. The cost is
 * at most ROTATE_MS + SUCCESSOR_READY_MS of silence before the words.
 *
 * While an answer is being read aloud, only a SHORT clip can be the user
 * ("cállate", "para"); anything longer is the app hearing itself and is
 * dropped without an upload. Every clip recorded while the app spoke is
 * flagged (`heardWhileSpeaking`), so the provider applies only hush/stop to
 * it even if its text comes back after the answer ended.
 */
import { isApiError, transcribeVoice } from '@/lib/api'
import { looksLikeHintEcho } from '@/lib/voice/hints'
import { MAX_CLIP_BYTES, MAX_CLIP_SECONDS, MAX_HINTS, type VoiceLang } from '@/lib/voice/contract'
import {
  PRE_ROLL_MS, START_MS, VAD_TICK_MS, clipFileName, createVad, pickMimeType, rmsOf,
  type Vad, type VadEvent,
} from '@/lib/voice/vad'
import { readVoiceLimit, type VoiceLimit } from '@/lib/voice/voiceLimit'
import type { Recognition, RecognitionErrorEvent, RecognitionEvent } from './speech'

/** `onerror` codes beyond the browser's own ('not-allowed', 'audio-capture',
 *  'network'), read by VoiceProvider. */
export const SERVER_ERRORS = {
  /** 409 voice_transcription_unavailable, or this browser cannot record:
   *  use the browser's recogniser for the rest of the session. */
  unavailable: 'server-unavailable',
  /** 502 voice_transcription_failed (or 429); `message` is the provider's
   *  reason: invalid_key, quota_exceeded, rate_limited, timeout, … */
  failed: 'server-failed',
  /** Any other refusal (422 voice_request_invalid, …); `message` is the code. */
  rejected: 'server-rejected',
  /** The company used its day of voice AI (429 voice_daily_limit_reached, or
   *  the generic ceiling refusal); the event's `limit` says which and until
   *  when. No further clip is uploaded by this recogniser. */
  limited: 'server-limited',
} as const

/** The browser can record the microphone and measure it. */
export function serverCaptureSupported(): boolean {
  if (typeof window === 'undefined' || typeof navigator === 'undefined') return false
  const w = window as unknown as { MediaRecorder?: unknown; AudioContext?: unknown; webkitAudioContext?: unknown }
  return typeof w.MediaRecorder === 'function'
    && !!navigator.mediaDevices && typeof navigator.mediaDevices.getUserMedia === 'function'
    && (typeof w.AudioContext === 'function' || typeof w.webkitAudioContext === 'function')
}

/** A fresh idle recorder this often while nobody speaks. */
const ROTATE_MS = 2000
/** The previous idle recorder is dropped once its successor is this old, so
 *  one of them always covers the pre-roll (detection fires START_MS after
 *  the onset, and the clip begins PRE_ROLL_MS before it). */
const SUCCESSOR_READY_MS = PRE_ROLL_MS + START_MS + 150
/** A clip is closed this long before MAX_CLIP_SECONDS (timer jitter,
 *  encoder latency). */
const CLIP_SAFETY_MS = 500
/** While an answer is read aloud, a clip whose speech runs longer than this
 *  is the app hearing itself, not a "cállate": dropped, never uploaded. */
const SPEAKING_MAX_VOICE_MS = 2500
const TIMESLICE_MS = 500
const AUDIO_BITS_PER_SECOND = 32_000
const ANALYSER_FFT = 1024

interface Take {
  mr: MediaRecorder
  chunks: Blob[]
  /** performance.now() when it started recording. */
  startedAt: number
  done: Promise<Blob>
}

interface Utterance {
  take: Take
  onsetAt: number
  duringSpeech: boolean
  drop: boolean
  hints: string[]
}

const baseType = (mime: string) => mime.split(';')[0].trim()

const VOICE_LANGS: readonly VoiceLang[] = ['es', 'en', 'pt']

export class ServerRecognition extends EventTarget implements Recognition {
  lang = 'es-CR'
  continuous = true
  interimResults = true
  maxAlternatives = 1
  onresult: ((e: RecognitionEvent) => void) | null = null
  onerror: ((e: RecognitionErrorEvent) => void) | null = null
  onend: (() => void) | null = null
  onstart: (() => void) | null = null
  /** Names to bias the transcription towards; read when each utterance
   *  starts (the screen may have changed since the last one). */
  getHints: (() => string[]) | null = null
  /** True while the app is reading an answer aloud. */
  isSpeaking: () => boolean = () => false

  private started = false
  private stopped = false
  private unavailable = false
  private stream: MediaStream | null = null
  private ctx: AudioContext | null = null
  private source: MediaStreamAudioSourceNode | null = null
  private analyser: AnalyserNode | null = null
  private buf: Float32Array<ArrayBuffer> | null = null
  private timer: ReturnType<typeof setInterval> | null = null
  private mime = ''
  private vad: Vad = createVad()
  /** Idle recorders, oldest first. */
  private idle: Take[] = []
  private current: Utterance | null = null
  /** Clips are transcribed one after another, so results arrive in order. */
  private queue: Promise<void> = Promise.resolve()

  start(): void {
    if (this.started) return
    this.started = true
    void this.open()
  }

  /** Same as abort(): a clip still being recorded is dropped. */
  stop(): void { this.abort() }

  abort(): void {
    if (this.stopped) return
    this.shutdown()
    setTimeout(() => this.onend?.(), 0)
  }

  // ── Setup / teardown ──────────────────────────────────────────────────────

  private async open() {
    let stream: MediaStream
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      })
    } catch (e) {
      if (this.stopped) return
      const name = (e as { name?: string } | null)?.name
      this.fail(name === 'NotAllowedError' || name === 'SecurityError' ? 'not-allowed' : 'audio-capture')
      return
    }
    if (this.stopped) { stream.getTracks().forEach(t => t.stop()); return }
    this.stream = stream

    try {
      const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext }
      const Ctx = w.AudioContext ?? w.webkitAudioContext
      if (!Ctx) throw new Error('no AudioContext')
      const ctx = new Ctx()
      this.ctx = ctx
      this.source = ctx.createMediaStreamSource(stream)
      const analyser = ctx.createAnalyser()
      analyser.fftSize = ANALYSER_FFT
      this.source.connect(analyser)
      this.analyser = analyser
      this.buf = new Float32Array(analyser.fftSize)
      // Started from a click or a key press, but after an await: resume in
      // case the browser created it suspended.
      void ctx.resume().catch(() => { /* measured once it runs */ })
      this.mime = pickMimeType(t => MediaRecorder.isTypeSupported(t))
      if (!this.startTake()) throw new Error('MediaRecorder refused')
    } catch {
      this.fail(SERVER_ERRORS.unavailable)
      return
    }

    for (const track of stream.getAudioTracks()) {
      // Unplugged, or taken away by the system.
      track.addEventListener('ended', () => { if (!this.stopped) this.fail('audio-capture') })
    }
    this.timer = setInterval(() => this.tick(), VAD_TICK_MS)
    this.onstart?.()
  }

  private shutdown() {
    this.stopped = true
    if (this.timer) { clearInterval(this.timer); this.timer = null }
    if (this.current) { this.discard(this.current.take); this.current = null }
    for (const take of this.idle) this.discard(take)
    this.idle = []
    try { this.source?.disconnect() } catch { /* gone */ }
    this.stream?.getTracks().forEach(t => { try { t.stop() } catch { /* gone */ } })
    this.stream = null
    const ctx = this.ctx
    this.ctx = null
    if (ctx) void ctx.close().catch(() => { /* already closed */ })
    this.analyser = null
    this.source = null
  }

  /** A failure that ends this recogniser: say why, release, end. */
  private fail(code: string, message = '') {
    this.emitError(code, message)
    if (this.stopped) return
    this.shutdown()
    this.onend?.()
  }

  // ── Recorders ─────────────────────────────────────────────────────────────

  private startTake(): boolean {
    const stream = this.stream
    if (!stream || this.stopped) return false
    let mr: MediaRecorder
    try {
      mr = this.mime
        ? new MediaRecorder(stream, { mimeType: this.mime, audioBitsPerSecond: AUDIO_BITS_PER_SECOND })
        : new MediaRecorder(stream, { audioBitsPerSecond: AUDIO_BITS_PER_SECOND })
    } catch {
      return false
    }
    const take: Take = { mr, chunks: [], startedAt: Infinity, done: Promise.resolve(new Blob()) }
    const type = baseType(mr.mimeType || this.mime || 'audio/webm')
    take.done = new Promise<Blob>(resolve => {
      mr.onstop = () => resolve(new Blob(take.chunks, { type }))
    })
    mr.ondataavailable = e => { if (e.data && e.data.size) take.chunks.push(e.data) }
    mr.onstart = () => { take.startedAt = performance.now() }
    try {
      mr.start(TIMESLICE_MS)
    } catch {
      return false
    }
    // Refined by onstart; set now so a browser that never fires it still
    // rotates and still closes the clip before MAX_CLIP_SECONDS.
    take.startedAt = performance.now()
    this.idle.push(take)
    return true
  }

  private discard(take: Take) {
    take.mr.ondataavailable = null
    take.chunks = []
    try { if (take.mr.state !== 'inactive') take.mr.stop() } catch { /* already stopped */ }
  }

  /** Keep one idle recorder that covers the pre-roll, and no more than two. */
  private rotate(now: number) {
    const newest = this.idle[this.idle.length - 1]
    if (!newest) { this.startTake(); return }
    if (this.idle.length < 2 && now - newest.startedAt >= ROTATE_MS) this.startTake()
    while (this.idle.length > 1 && now - this.idle[1].startedAt >= SUCCESSOR_READY_MS) {
      this.discard(this.idle.shift() as Take)
    }
  }

  /** The recorder for an utterance whose clip should begin at `clipStartAt`:
   *  the youngest one that was already recording then (else the oldest). */
  private claim(clipStartAt: number): Take | null {
    if (!this.idle.length) return null
    let chosen = this.idle[0]
    for (const take of this.idle) if (take.startedAt <= clipStartAt) chosen = take
    for (const take of this.idle) if (take !== chosen) this.discard(take)
    this.idle = []
    return chosen
  }

  // ── Listening ─────────────────────────────────────────────────────────────

  private tick() {
    if (this.stopped || !this.analyser || !this.buf) return
    const now = performance.now()
    this.analyser.getFloatTimeDomainData(this.buf)
    const events: VadEvent[] = this.vad.push(rmsOf(this.buf), now)

    const u = this.current
    if (u) {
      if (this.isSpeaking()) u.duringSpeech = true
      if (u.duringSpeech && now - u.onsetAt > SPEAKING_MAX_VOICE_MS) u.drop = true
      if (now - u.take.startedAt >= MAX_CLIP_SECONDS * 1000 - CLIP_SAFETY_MS) events.push(...this.vad.forceEnd(now))
    }
    for (const ev of events) {
      if (ev.type === 'start') this.speechStarted(ev.onsetAt, ev.clipStartAt)
      else this.speechEnded(ev.keep)
    }
    if (!this.current && !this.stopped) this.rotate(now)
  }

  private speechStarted(onsetAt: number, clipStartAt: number) {
    if (this.unavailable) { this.vad.reset(); return }
    const take = this.claim(clipStartAt)
    if (!take) { this.vad.reset(); return }
    let hints: string[] = []
    try { hints = (this.getHints?.() ?? []).slice(0, MAX_HINTS) } catch { /* no hints, still transcribed */ }
    const duringSpeech = this.isSpeaking()
    this.current = { take, onsetAt, duringSpeech, drop: false, hints }
    // The panel shows it is hearing something while the words are on their way.
    this.emitResult('…', false, duringSpeech)
  }

  private speechEnded(keep: boolean) {
    const u = this.current
    this.current = null
    // A fresh recorder at once: the next utterance may follow right away, and
    // the one just claimed must not carry these words into the next clip.
    this.startTake()
    if (!u) return
    try { if (u.take.mr.state !== 'inactive') u.take.mr.stop() } catch { /* stopped */ }
    const wanted = keep && !u.drop && !this.unavailable
    this.queue = this.queue.then(async () => {
      const blob = await u.take.done
      if (this.stopped) return
      if (!wanted || !blob.size) this.emitResult('', false, u.duringSpeech)
      else await this.transcribe(blob, u)
      // A clip still being recorded keeps its "…" on screen.
      if (this.current && !this.current.duringSpeech && !this.stopped) this.emitResult('…', false, false)
    }).catch(() => { /* one clip never blocks the next */ })
  }

  private async transcribe(blob: Blob, u: Utterance) {
    if (blob.size > MAX_CLIP_BYTES) {
      this.emitResult('', false, u.duringSpeech)
      this.emitError(SERVER_ERRORS.rejected, 'too_large')
      return
    }
    const form = new FormData()
    form.append('file', blob, clipFileName(blob.type))
    form.append('lang', this.voiceLang())
    form.append('hints', JSON.stringify(u.hints))
    try {
      const res = await transcribeVoice(form)
      if (this.stopped) return
      let text = typeof res?.text === 'string' ? res.text.trim() : ''
      // The hint list read back as a "transcript": nothing was said.
      if (text && looksLikeHintEcho(text, u.hints)) text = ''
      // An empty text is a clip with no words in it: nothing to do.
      this.emitResult(text, !!text, u.duringSpeech)
    } catch (e) {
      if (this.stopped) return
      this.emitResult('', false, u.duringSpeech)
      if (!isApiError(e)) { this.emitError(SERVER_ERRORS.failed, ''); return }
      // Read before the generic 429: a ceiling is not "too many at once" —
      // retrying would only be refused again, so nothing more is uploaded.
      const limit = readVoiceLimit(e, 'transcription', Date.now())
      if (limit) {
        this.unavailable = true
        this.emitError(SERVER_ERRORS.limited, '', limit)
        return
      }
      if (e.status === 409 || e.code === 'voice_transcription_unavailable') {
        this.unavailable = true
        this.emitError(SERVER_ERRORS.unavailable)
      } else if (e.kind === 'network') {
        this.emitError('network')
      } else if (e.status === 429 || e.code === 'rate_limited') {
        this.emitError(SERVER_ERRORS.failed, 'rate_limited')
      } else if (e.status === 502 || e.code === 'voice_transcription_failed') {
        const reason = e.params?.reason
        this.emitError(SERVER_ERRORS.failed, typeof reason === 'string' ? reason : '')
      } else {
        this.emitError(SERVER_ERRORS.rejected, e.code || String(e.status))
      }
    }
  }

  private voiceLang(): VoiceLang {
    const base = (this.lang || '').slice(0, 2).toLowerCase() as VoiceLang
    return VOICE_LANGS.includes(base) ? base : 'es'
  }

  // ── Events ────────────────────────────────────────────────────────────────

  private emitResult(transcript: string, isFinal: boolean, heardWhileSpeaking: boolean) {
    const handler = this.onresult
    if (!handler || this.stopped) return
    const result = { isFinal, length: 1, 0: { transcript, confidence: 1 } }
    const ev = Object.assign(new Event('result'), {
      resultIndex: 0,
      results: { length: 1, 0: result },
      heardWhileSpeaking,
    }) as unknown as RecognitionEvent
    handler(ev)
  }

  private emitError(error: string, message = '', limit?: VoiceLimit) {
    const handler = this.onerror
    if (!handler) return
    handler(Object.assign(new Event('error'), { error, message, ...(limit ? { limit } : {}) }) as unknown as RecognitionErrorEvent)
  }
}
