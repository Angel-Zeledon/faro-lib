/**
 * Voice mode — the browser's own speech recognition and synthesis.
 *
 * The Web Speech API is not in TypeScript's DOM library, so the little of it
 * voice mode uses is declared here. Recognition is Chrome / Edge / Safari
 * (prefixed `webkitSpeechRecognition`); Firefox has none — `speechSupported()`
 * says so. When the company's AI provider can transcribe, voice mode uses
 * serverRecognition.ts instead (same `Recognition` shape), which only needs
 * the microphone — Firefox included.
 */
import type { VoiceLang } from '@/lib/voice/contract'
import type { VoiceLimit } from '@/lib/voice/voiceLimit'

export interface RecognitionAlternative { transcript: string; confidence: number }
export interface RecognitionResult { readonly isFinal: boolean; readonly length: number; [i: number]: RecognitionAlternative }
export interface RecognitionResultList { readonly length: number; [i: number]: RecognitionResult }
export interface RecognitionEvent extends Event {
  readonly resultIndex: number
  readonly results: RecognitionResultList
  /** Server transcription only: the clip was recorded while an answer was
   *  being read aloud. Its text arrives later, when the answer may be over,
   *  so "is the app speaking now" is not enough to tell. */
  readonly heardWhileSpeaking?: boolean
}
export interface RecognitionErrorEvent extends Event {
  readonly error: string
  readonly message?: string
  /** Server transcription only: the daily ceiling it ran into. */
  readonly limit?: VoiceLimit
}

export interface Recognition extends EventTarget {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  start(): void
  stop(): void
  abort(): void
  onresult: ((e: RecognitionEvent) => void) | null
  onerror: ((e: RecognitionErrorEvent) => void) | null
  onend: (() => void) | null
  onstart: (() => void) | null
}

type RecognitionCtor = new () => Recognition

function recognitionCtor(): RecognitionCtor | null {
  if (typeof window === 'undefined') return null
  const w = window as unknown as { SpeechRecognition?: RecognitionCtor; webkitSpeechRecognition?: RecognitionCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export const speechSupported = () => recognitionCtor() !== null

export function createRecognition(): Recognition | null {
  const Ctor = recognitionCtor()
  return Ctor ? new Ctor() : null
}

/** The recognition / synthesis locale for the app language. */
export const SPEECH_LOCALE: Record<VoiceLang, string> = { es: 'es-CR', en: 'en-US', pt: 'pt-BR' }

export const synthesisSupported = () =>
  typeof window !== 'undefined' && 'speechSynthesis' in window && typeof SpeechSynthesisUtterance !== 'undefined'

// ── Voice choice ────────────────────────────────────────────────────────────
// Browsers ship many voices and the first one for a language is often the
// robotic one. The best installed voice wins: a neural/"natural" voice
// (Edge's "Online (Natural)", Safari's "Premium"/"Enhanced"), then Google's
// network voices, then the platform default. Within a quality tier the app's
// own locale wins over its neighbours (es-CR, then Latin-American Spanish,
// then any es-*; pt-BR before pt-PT). Voices load asynchronously in Chrome:
// the list is re-read on `voiceschanged`.

const QUALITY_HIGH = /natural|neural|online|premium|enhanced/i
const QUALITY_GOOD = /google/i

/** Region preference per language, best first; anything else of the same
 *  language comes after these. */
const REGION_ORDER: Record<VoiceLang, string[]> = {
  es: ['es-cr', 'es-419', 'es-mx', 'es-us', 'es-co', 'es-pa', 'es-gt', 'es-sv', 'es-hn', 'es-ni', 'es-pe', 'es-cl',
    'es-ar', 'es-ve', 'es-ec', 'es-do', 'es-pr', 'es-uy', 'es-py', 'es-bo', 'es-es'],
  en: ['en-us', 'en-ca', 'en-gb', 'en-au'],
  pt: ['pt-br', 'pt-pt'],
}

let voiceList: SpeechSynthesisVoice[] = []
let voicesWired = false

function readVoices() {
  try { voiceList = window.speechSynthesis.getVoices() } catch { voiceList = [] }
}

/** Read the installed voices now and again whenever the browser finishes
 *  loading them. Idempotent; call it as soon as voice mode can be used. */
export function primeVoices() {
  if (!synthesisSupported()) return
  readVoices()
  if (voicesWired) return
  voicesWired = true
  const synth = window.speechSynthesis
  try {
    if (typeof synth.addEventListener === 'function') synth.addEventListener('voiceschanged', readVoices)
    else synth.onvoiceschanged = readVoices
  } catch { /* the list read above is what there is */ }
}

const normLang = (l: string) => l.toLowerCase().replace(/_/g, '-')

/** Best installed voice for `lang`, or null (the browser then picks one from
 *  `utterance.lang`). Exported for the panel's tooltip and for tests. */
export function pickVoice(lang: VoiceLang, voices: readonly SpeechSynthesisVoice[] = voiceList): SpeechSynthesisVoice | null {
  const same = voices.filter(v => normLang(v.lang).split('-')[0] === lang)
  if (!same.length) return null
  const regions = REGION_ORDER[lang]
  const quality = (v: SpeechSynthesisVoice) => QUALITY_HIGH.test(v.name) ? 0 : QUALITY_GOOD.test(v.name) ? 1 : v.default ? 2 : 3
  const region = (v: SpeechSynthesisVoice) => {
    const i = regions.indexOf(normLang(v.lang))
    return i < 0 ? regions.length : i
  }
  return [...same].sort((a, b) => quality(a) - quality(b) || region(a) - region(b))[0]
}

// ── Splitting ───────────────────────────────────────────────────────────────

/** Chrome cuts an utterance off after ~15 s (~200 chars); one per sentence
 *  keeps every piece well under that. */
const MAX_CHUNK = 180

/** Sentences of `text`, each at most MAX_CHUNK chars (a long one is cut at
 *  a comma, else at a space). */
/** Words a period follows without ending the sentence ("Sr. Pérez",
 *  "aprox. 40"). Lower-cased, without the period. */
const ABBREVIATIONS = new Set([
  'sr', 'sra', 'srta', 'dr', 'dra', 'lic', 'ing', 'aprox', 'approx', 'etc', 'no', 'nro', 'núm', 'num',
  'vs', 'mr', 'mrs', 'ms', 'st', 'av', 'ave', 'sto', 'sta', 'cía', 'cia', 'ltda', 'inc', 'co',
])

/** Sentence boundaries: a terminator FOLLOWED BY WHITESPACE. Splitting on any
 *  period cut "quedan 26 (1.2 días)" into "…(1." / "2 días)" and "Andina S.A."
 *  into "S." / "A." — the voice stopped mid-number. A period after a single
 *  letter (an initial, "S.A.") or a known abbreviation does not end one. */
function sentencesOf(clean: string): string[] {
  const out: string[] = []
  let start = 0
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i]
    if (!'.!?…;'.includes(ch)) continue
    let j = i
    while (j + 1 < clean.length && '.!?…;'.includes(clean[j + 1])) j++
    if (j + 1 < clean.length && clean[j + 1] !== ' ') { i = j; continue }
    if (ch === '.' && j === i) {
      const word = clean.slice(start, i).split(' ').pop() ?? ''
      const bare = word.replace(/^[(«"']+/, '').toLowerCase()
      if (bare.length === 1 || ABBREVIATIONS.has(bare) || /\.[a-záéíóúñ]$/i.test(word)) { continue }
    }
    out.push(clean.slice(start, j + 1).trim())
    start = j + 1
    i = j
  }
  const rest = clean.slice(start).trim()
  if (rest) out.push(rest)
  return out.filter(Boolean)
}

export function splitForSpeech(text: string): string[] {
  const clean = text.replace(/\s+/g, ' ').trim()
  if (!clean) return []
  const sentences = sentencesOf(clean)
  const out: string[] = []
  for (const raw of sentences) {
    let s = raw.trim()
    while (s.length > MAX_CHUNK) {
      const head = s.slice(0, MAX_CHUNK)
      const comma = head.lastIndexOf(', ')
      const space = head.lastIndexOf(' ')
      // Keep the comma with the first half; a word is never cut in two
      // unless there is no space at all.
      const end = comma >= MAX_CHUNK / 3 ? comma + 1 : space >= MAX_CHUNK / 3 ? space : MAX_CHUNK
      out.push(s.slice(0, end).trim())
      s = s.slice(end).trim()
    }
    if (s) out.push(s)
  }
  return out
}

// ── Speaking ────────────────────────────────────────────────────────────────

/** The utterances being said: kept referenced (Chrome drops `onend` for an
 *  utterance it garbage-collected) and resolved at once by stopSpeaking(). */
let current: { done: () => void; utterances: SpeechSynthesisUtterance[] } | null = null

/**
 * Speak `text` in the app language, sentence by sentence, with the best voice
 * installed. Resolves when the last sentence ends, when stopSpeaking() is
 * called, or at once when the browser cannot speak. Cancels anything still
 * being said.
 */
export function speak(text: string, lang: VoiceLang): Promise<void> {
  stopSpeaking()
  const chunks = splitForSpeech(text)
  if (!synthesisSupported() || !chunks.length) return Promise.resolve()
  primeVoices()
  return new Promise(resolve => {
    let settled = false
    let guard: ReturnType<typeof setTimeout> | null = null
    const synth = window.speechSynthesis
    const session = {
      utterances: [] as SpeechSynthesisUtterance[],
      done: () => {
        if (settled) return
        settled = true
        if (guard) clearTimeout(guard)
        if (current === session) current = null
        resolve()
      },
    }
    // A sentence that fails takes the rest with it: never leave later ones
    // talking after the caller was told the answer is over.
    const fail = () => {
      if (settled) return
      try { synth.cancel() } catch { /* already silent */ }
      session.done()
    }
    current = session
    try {
      const voice = pickVoice(lang)
      chunks.forEach((chunk, i) => {
        const u = new SpeechSynthesisUtterance(chunk)
        u.lang = voice?.lang ?? SPEECH_LOCALE[lang]
        if (voice) u.voice = voice
        u.rate = 1.02
        if (i === chunks.length - 1) u.onend = session.done
        u.onerror = fail
        session.utterances.push(u)
      })
      // A paused engine (Chrome, after a tab switch) queues silently forever.
      try { synth.resume() } catch { /* not paused */ }
      for (const u of session.utterances) synth.speak(u)
      // Some engines never fire onend: never leave the caller (and the
      // microphone guard) waiting longer than the text could take to say.
      const chars = chunks.reduce((n, c) => n + c.length, 0)
      guard = setTimeout(session.done, 4000 + chars * 110)
    } catch {
      session.done()
    }
  })
}

export function stopSpeaking() {
  const s = current
  current = null
  try { if (synthesisSupported()) window.speechSynthesis.cancel() } catch { /* nothing to stop */ }
  s?.done()
}

export const isSpeaking = () => current !== null
