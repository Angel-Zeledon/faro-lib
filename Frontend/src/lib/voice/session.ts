/**
 * Voice mode — the listening session and who listens (owner, 2026-11-11:
 * "lo de decir «stock» nunca sirvió; quítalo" — there is no wake word).
 *
 * The microphone button (also Ctrl+Shift+Space and "Modo de voz" in the
 * Ctrl+K palette) is the only way to start listening. From then on every
 * utterance is a command, until voice mode is turned off: the button again,
 * an off phrase ("para", "apaga la voz", "stop" — localIntent's `stop` list,
 * matched in every language), or IDLE_MS with nothing said. The idle switch
 * is the old command window's 30 s, kept for the same reason: an open
 * microphone that uploads whatever the room says is not something to forget.
 *
 * Pure: no DOM, no React, no clock of its own (`now` is passed in), so the
 * Node test (Frontend/tests/voice_session.mjs) drives it with numbers.
 */

/** Voice mode turns itself off after this long with nothing said. */
export const IDLE_MS = 30_000
/** Once the user starts speaking the deadline moves to at least this far
 *  out, so a command whose transcription lands after IDLE_MS still counts.
 *  Longer than IDLE_MS, or a hold could never extend the session. */
export const HOLD_MS = 45_000

/**
 * The idle deadline of one listening session. The provider renews it on every
 * utterance and when a command finishes, holds it while words are arriving,
 * and turns voice mode off when it expires with nothing in progress.
 */
export class IdleClock {
  /** ms timestamp when the session expires; 0 when not running. */
  private until = 0
  /** Speech started: the deadline was pushed out once for it. */
  private held = false

  /** Something was said or done: IDLE_MS (or `ms`) from `now`. */
  renew(now: number, ms: number = IDLE_MS): void {
    this.until = now + ms
    this.held = false
  }

  stop(): void {
    this.until = 0
    this.held = false
  }

  running(): boolean {
    return this.until > 0
  }

  expired(now: number): boolean {
    return this.until > 0 && now >= this.until
  }

  /** Milliseconds left, 0 when expired or not running. */
  remaining(now: number): number {
    return this.until > 0 ? Math.max(0, this.until - now) : 0
  }

  /** The user started speaking: keep the session until the words land (a
   *  precise transcription takes a round trip). Once per renewal; no-op when
   *  not running or already expired. */
  hold(now: number): void {
    if (!this.until || now >= this.until || this.held) return
    this.held = true
    this.until = Math.max(this.until, now + HOLD_MS)
  }
}

/**
 * Who turns speech into text while voice mode is on (every server clip costs).
 *   · Server transcription configured, working and not over its day: the
 *     server. serverRecognition.ts uploads only the stretches its voice
 *     detector calls speech, never the room in between.
 *   · Otherwise the browser's own recogniser, when there is one (free).
 *   · Neither: nobody (voice mode cannot run here).
 * Voice mode off means nobody, whatever this says: the provider only asks
 * while it is on.
 */
export interface CaptureInput {
  browserRecogniser: boolean
  serverTranscription: boolean
}

export function captureEngine(i: CaptureInput): 'server' | 'browser' | null {
  if (i.serverTranscription) return 'server'
  if (i.browserRecogniser) return 'browser'
  return null
}
