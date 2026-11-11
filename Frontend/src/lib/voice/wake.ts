/**
 * Voice mode — the wake word and the command window (owner, 2026-11-10:
 * "besides the button, the activation word is «stock»").
 *
 * While voice mode is on it listens all the time, but a command is acted on
 * only when
 *   (a) it STARTS with the wake word — "stock, ve a pedidos" runs
 *       "ve a pedidos"; the word anywhere else ("¿cuánto stock queda?") does
 *       not count; or
 *   (b) a COMMAND WINDOW is open: "stock" alone, a click on the microphone or
 *       Ctrl+Shift+Space open one for WINDOW_MS, and the next utterance is the
 *       command, no wake word needed.
 * A few answers never need it, because the app is the one waiting for them:
 * yes/no while a "Voy a: …" or a ConfirmDialog is open, a hush while an
 * answer is being read aloud. A STOP ("para", "stop") always turns voice mode
 * off, with or without the wake word — the microphone must never be harder to
 * close than to open.
 *
 * Pure: no DOM, no React, no clock of its own (`now` is passed in), so the
 * Node test (Frontend/tests/voice_wake.mjs) drives it with numbers.
 *
 * Like vocabulary.ts, the variants below are not UI copy: they are what the
 * browser's and OpenAI's recognisers write when someone says "stock" in
 * Spanish, English or Portuguese.
 */
import { fold } from './scorer'

/** How long a command window stays open with nothing said. */
// Owner (2026-11-10): "stock" or the button STARTS listening, and every
// command after it runs without the wake word — the session stays open and
// each command renews it; it closes after this long with nothing said.
export const WINDOW_MS = 30_000
/** Once the user starts speaking inside a window it stays open this long, so
 *  a command whose transcription arrives after WINDOW_MS still counts. */
// Longer than WINDOW_MS, or a hold could never extend the session.
export const WINDOW_HOLD_MS = 45_000

/** One-word renderings of "stock" — compared after folding (lower case, no
 *  accents). Exact matches only: "stop" (one letter away from "stok") must
 *  never wake the app, and it never will, because it is not in this list. */
const WAKE_WORDS: ReadonlySet<string> = new Set([
  'stock', 'stok', 'stoc', 'estok', 'estoc', 'estock',
  'stockai', 'stokai', 'stocai', 'estocai', 'estokai', 'estockai',
  // More of what recognisers make of "stock" (none is a word a user would
  // open a command with): "stuck", "stoke", "estop", "stuk", "estuk".
  'stuck', 'stoke', 'estop', 'stuk', 'estuk',
])
// Deliberately NOT here: "estoque" (Portuguese for stock — "estoque do arroz"
// is a question, not a call) and "stocks".
/** A second word that belongs to the name ("Stock AI", "stock IA"). */
const WAKE_SUFFIX: ReadonlySet<string> = new Set(['ai', 'ia', 'ei', 'eai'])
/** A call before the name ("oye stock", "hey stock", "ok stock", "oi stock"). */
const WAKE_OPENERS: ReadonlySet<string> = new Set(['oye', 'hey', 'ey', 'ei', 'ok', 'okay', 'okey', 'oi', 'ola', 'hola', 'hi'])

// Same word shape as scorer.tokenize (Latin letters and digits), kept local so
// the match can return the ORIGINAL text after the wake word.
const WORD = /[A-Za-z0-9À-ɏ]+/g

export interface WakeMatch {
  /** The utterance started with the wake word. */
  matched: boolean
  /** What follows the wake word, original spelling, leading punctuation
   *  dropped; the whole utterance when it did not match. '' when the user
   *  said only the wake word. */
  rest: string
  /** Matched through "stop" + command (Chrome's Spanish rendering of
   *  "stock"): the caller must first check the WHOLE utterance is not itself
   *  a stop/hush phrase ("stop talking", "stop listening"). */
  viaStop?: boolean
}

/**
 * Does `text` start with the wake word? Looks at the first words only:
 * [opener] wake [ai]. "Stock, ve a pedidos" → rest "ve a pedidos";
 * "¿Stock, qué tengo que pedir?" keeps its "¿" so it still reads as a question.
 */
export function matchWakeWord(text: string): WakeMatch {
  const src = String(text ?? '')
  const toks: { n: string; end: number }[] = []
  const re = new RegExp(WORD.source, 'g')
  for (let m = re.exec(src); m && toks.length < 4; m = re.exec(src)) {
    toks.push({ n: fold(m[0]), end: m.index + m[0].length })
  }
  let i = 0
  if (toks[0] && WAKE_OPENERS.has(toks[0].n) && toks[1] && WAKE_WORDS.has(toks[1].n)) i = 1
  // Chrome's Spanish recogniser very often writes "stock" as "Stop" (owner,
  // 2026-11-10: "stock, ve a fuentes de datos" did nothing). "stop" ALONE
  // still switches voice mode off — that is decided elsewhere and never gets
  // here as a wake word — but "stop" FOLLOWED BY a command is the wake word.
  const stopThenCommand = i === 0 && toks[0]?.n === 'stop' && toks.length > 1
  if (!toks[i] || (!WAKE_WORDS.has(toks[i].n) && !stopThenCommand)) return { matched: false, rest: src.trim() }
  // Nothing but punctuation may come before the wake word.
  const first = src.search(/[A-Za-z0-9À-ɏ]/)
  const lead = first > 0 ? src.slice(0, first) : ''
  if (/[^\s¿¡"'«(\-–—.,:;]/.test(lead)) return { matched: false, rest: src.trim() }
  let end = toks[i].end
  if (toks[i + 1] && WAKE_SUFFIX.has(toks[i + 1].n)) end = toks[i + 1].end
  // "¿" and "¡" open what follows ("Stock, ¿qué…"): kept.
  let rest = src.slice(end).replace(/^[\s,.:;!?\-–—"'»)]+/, '').trim()
  // A question that started before the wake word keeps its opening mark.
  if (rest && lead.includes('¿') && !rest.startsWith('¿')) rest = `¿${rest}`
  return stopThenCommand && !WAKE_WORDS.has(toks[0].n) ? { matched: true, rest, viaStop: true } : { matched: true, rest }
}

/** How the provider classifies an utterance with no screen in view
 *  (resolveLocally(text, lang, [], [])): only these four matter here. */
export type QuickKind = 'stop' | 'hush' | 'yes' | 'no' | null

/** What the app is waiting for right now. */
export interface GateContext {
  now: number
  /** A "Voy a: …" is waiting for yes/no. */
  pendingConfirm: boolean
  /** The app's own ConfirmDialog is open (yes/no presses it). */
  dialogOpen: boolean
  /** An answer is being read aloud (a hush or a stop may interrupt it). */
  speaking: boolean
  /** The app language. In Spanish and Portuguese a lone "stop" is how
   *  Chrome's recogniser writes "stock" (owner, 2026-11-10: saying "stock"
   *  switched voice mode OFF); there it opens the session, and "para" /
   *  "pare" or the button switch it off. In English "stop" stays stop. */
  lang?: string
}

export type GateDecision =
  /** Not for the app: no wake word and nothing was waiting for it. */
  | { kind: 'ignore' }
  /** The wake word alone: a command window is now open. */
  | { kind: 'open' }
  /** Turn voice mode off. */
  | { kind: 'stop' }
  /** Act on `text` (the wake word already stripped). `via` says why it was
   *  allowed — for the panel and the tests. */
  | { kind: 'command'; text: string; via: 'wake' | 'window' | 'answer' }

/**
 * The command window plus the rule above. One instance per voice session.
 */
export class CommandGate {
  /** performance/Date ms when the open window closes; 0 when closed. */
  private until = 0
  /** Speech started inside the window: it stays open until the words land. */
  private held = false

  /** Open (or re-open) a window: a click, the shortcut, or "stock" alone. */
  open(now: number, ms: number = WINDOW_MS): void {
    this.until = now + ms
    this.held = false
  }

  close(): void {
    this.until = 0
    this.held = false
  }

  isOpen(now: number): boolean {
    return this.until > 0 && now < this.until
  }

  /** Milliseconds left, 0 when closed. */
  remaining(now: number): number {
    return this.isOpen(now) ? this.until - now : 0
  }

  /** The user started speaking inside an open window: keep it open until the
   *  transcription arrives (a precise one takes a round trip). No-op when the
   *  window is closed, and done once per window. */
  hold(now: number): void {
    if (!this.isOpen(now) || this.held) return
    this.held = true
    this.until = Math.max(this.until, now + WINDOW_HOLD_MS)
  }

  /** Whether the window was extended by `hold`. */
  isHeld(now: number): boolean {
    return this.held && this.isOpen(now)
  }

  /**
   * Decide what to do with one final utterance. `classify` reads the text
   * with no screen in view (stop / hush / yes / no). Consumes the window when
   * the utterance becomes a command.
   */
  decide(text: string, ctx: GateContext, classify: (s: string) => QuickKind): GateDecision {
    const raw = String(text ?? '').trim()
    if (!raw) return { kind: 'ignore' }
    if (ctx.lang && ctx.lang !== 'en' && /^[\s¿¡"'«(]*stop[\s.,!?…"'»)]*$/i.test(raw)) {
      this.open(ctx.now)
      return { kind: 'open' }
    }
    let wake = matchWakeWord(raw)
    if (wake.viaStop) {
      // "stop talking" / "stop listening" are what they say, not "stock, …".
      const whole = classify(raw)
      if (whole === 'stop') { this.close(); return { kind: 'stop' } }
      if (whole === 'hush') return { kind: 'command', text: raw, via: 'answer' }
      wake = { matched: true, rest: wake.rest }
    }
    const body = wake.matched ? wake.rest : raw
    if (wake.matched && !body) {
      this.open(ctx.now)
      return { kind: 'open' }
    }
    const quick = classify(body)
    // The microphone is always easy to close.
    if (quick === 'stop') { this.close(); return { kind: 'stop' } }
    // A command does not end the listening session: it renews it, so the
    // next command needs no wake word either (owner, 2026-11-10).
    if (wake.matched) { this.open(ctx.now); return { kind: 'command', text: body, via: 'wake' } }
    if (this.isOpen(ctx.now)) { this.open(ctx.now); return { kind: 'command', text: body, via: 'window' } }
    // The app is the one waiting: these answers need no wake word.
    if (quick === 'hush') return { kind: 'command', text: body, via: 'answer' }
    if ((quick === 'yes' || quick === 'no') && (ctx.pendingConfirm || ctx.dialogOpen)) {
      return { kind: 'command', text: body, via: 'answer' }
    }
    return { kind: 'ignore' }
  }
}

/**
 * Who should be listening right now (owner, 2026-11-10: every server clip
 * costs money).
 *   · A browser recogniser exists (Chrome / Edge / Safari): it listens all the
 *     time, for free — it spots the wake word and hears yes/no/hush. Only
 *     while a command window is open does the server's precise transcription
 *     take over, to capture that one command.
 *   · No browser recogniser (Firefox): nothing can spot the wake word for
 *     free, so the microphone is opened for the server ONLY while a command
 *     window is open or a "Voy a: …" waits for its yes/no — never otherwise.
 *   · No server transcription: the browser's recogniser, all the time.
 * null means nobody listens (the microphone is released).
 */
export interface CaptureInput {
  browserRecogniser: boolean
  /** Server transcription is configured, works, and is not over its day. */
  serverTranscription: boolean
  windowOpen: boolean
  /** A "Voy a: …" is waiting for yes/no. */
  awaitingAnswer: boolean
}

export function captureEngine(i: CaptureInput): 'server' | 'browser' | null {
  if (i.serverTranscription && i.windowOpen) return 'server'
  if (i.browserRecogniser) return 'browser'
  if (i.serverTranscription && i.awaitingAnswer) return 'server'
  return null
}
