/**
 * Voice mode — the browser's own speech recognition and synthesis.
 *
 * The Web Speech API is not in TypeScript's DOM library, so the little of it
 * voice mode uses is declared here. Recognition is Chrome / Edge / Safari
 * (prefixed `webkitSpeechRecognition`); Firefox has none — `speechSupported()`
 * says so, and the toggle explains instead of being a dead button.
 */
import type { VoiceLang } from '@/lib/voice/contract'

export interface RecognitionAlternative { transcript: string; confidence: number }
export interface RecognitionResult { readonly isFinal: boolean; readonly length: number; [i: number]: RecognitionAlternative }
export interface RecognitionResultList { readonly length: number; [i: number]: RecognitionResult }
export interface RecognitionEvent extends Event { readonly resultIndex: number; readonly results: RecognitionResultList }
export interface RecognitionErrorEvent extends Event { readonly error: string; readonly message?: string }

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

/** Speak `text` in the app language; resolves when done (or at once when the
 *  browser cannot speak). Cancels anything still being said. */
export function speak(text: string, lang: VoiceLang): Promise<void> {
  if (!synthesisSupported() || !text) return Promise.resolve()
  return new Promise(resolve => {
    try {
      window.speechSynthesis.cancel()
      const u = new SpeechSynthesisUtterance(text)
      u.lang = SPEECH_LOCALE[lang]
      const voice = window.speechSynthesis.getVoices().find(v => v.lang === u.lang)
        ?? window.speechSynthesis.getVoices().find(v => v.lang.startsWith(lang))
      if (voice) u.voice = voice
      u.rate = 1.05
      u.onend = () => resolve()
      u.onerror = () => resolve()
      window.speechSynthesis.speak(u)
    } catch {
      resolve()
    }
  })
}

export function stopSpeaking() {
  try { if (synthesisSupported()) window.speechSynthesis.cancel() } catch { /* nothing to stop */ }
}
