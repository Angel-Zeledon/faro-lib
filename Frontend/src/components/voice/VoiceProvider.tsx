'use client'
/**
 * Voice mode — listens, understands, and drives the screen (owner's request,
 * 2026-11-10). Mounted once, in the signed-in shell (layout/AppShell); never
 * on the landing or the sign-in pages.
 *
 * Per final utterance:
 *   scanUi() → resolveLocally()  — zero tokens; most commands end here
 *   → (below LOCAL_CONFIDENCE) rankForLlm() + the screens this role can see
 *     → POST /api/voice/resolve  — never the DOM, at most MAX_LLM_ELEMENTS
 *   → executor.runSteps()        — scroll, ring, act; the safety gate lives there
 *
 * A QUESTION ("¿qué tengo que pedir hoy?") takes another road: the local
 * resolver flags it (or /voice/resolve answers intent 'question') and it goes
 * to POST /api/voice/ask, with the last few Q&A turns kept in memory.
 *
 * What is said out loud (owner, 2026-11-10): ACTIONS run silently — the panel
 * shows what was done, confirmations ("Voy a: …") and errors included; only
 * ANSWERS to questions are spoken, unless the user muted answers in the panel.
 * Speech stops on a new command, Esc, "cállate", turning voice off, and
 * navigation; while it speaks the recogniser's results are ignored (it would
 * hear the app itself), except a hush or a stop.
 *
 * Who listens (owner, 2026-11-10): when the company's AI provider can
 * transcribe (GET /voice/capabilities) and the browser can record, the
 * server does it (serverRecognition.ts — Firefox included); otherwise the
 * browser's own recogniser, exactly as before. A 409 from /voice/transcribe,
 * or a key that no longer works, switches to the browser's recogniser for the
 * rest of the session. The panel says which one is listening.
 *
 * The rules this file keeps (lib/voice/contract.ts, docs/assistant-actions.md):
 *   · nothing that changes data runs until the user says yes (or clicks
 *     Confirmar); anything else they say discards it; it expires on its own;
 *   · when the AI is unavailable the panel SAYS that only simple commands
 *     work — it never pretends it understood;
 *   · it is off by default, off on sign-out, and off after the tab sits
 *     hidden for a while — an open microphone is not something to forget.
 */
import {
  createContext, useCallback, useContext, useEffect, useMemo, useRef, useState,
} from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { useLanguage } from '@/contexts/LanguageContext'
import { useTenantFacts } from '@/hooks/useTenantFacts'
import { getToken, getUser } from '@/lib/auth'
import { askVoice, getVoiceCapabilities, isApiError, resolveVoice } from '@/lib/api'
import { SCREENS, canSee } from '@/components/layout/navItems'
import {
  LOCAL_CONFIDENCE, MAX_FILL_CHARS, MAX_HISTORY_TURNS, MAX_LLM_ELEMENTS, MAX_LLM_SCREENS, MAX_SPOKEN_ANSWER_CHARS,
  MAX_STEPS, MAX_UTTERANCE_CHARS,
  type UiElement, type UiScreen, type VoiceAskRequest, type VoiceAskResponse, type VoiceLang,
  type VoiceResolveRequest, type VoiceStep,
} from '@/lib/voice/contract'
import { scanUi, isDangerConfirm } from '@/lib/voice/uiMap'
import { resolveLocally } from '@/lib/voice/localIntent'
import { rankForLlm } from '@/lib/voice/rank'
import { buildHints } from '@/lib/voice/hints'
import { runSteps, type ScanSnapshot } from './executor'
import {
  SPEECH_LOCALE, createRecognition, primeVoices, speak, speechSupported, stopSpeaking, synthesisSupported,
  type Recognition,
} from './speech'
import { SERVER_ERRORS, ServerRecognition, serverCaptureSupported } from './serverRecognition'
import VoiceOverlay from './VoiceOverlay'

export type VoicePhase = 'off' | 'listening' | 'thinking' | 'acting' | 'confirming' | 'speaking' | 'paused'
export type VoiceTone = 'info' | 'warn' | 'error'
/** Who turns speech into text: the server (the company's OpenAI key) or the
 *  browser's own recogniser. */
export type VoiceEngine = 'server' | 'browser'

/** What the panel shows last. `source` is set only for an ANSWER to a
 *  question, and says where it came from (the panel labels it). */
export interface VoiceReply {
  text: string
  tone: VoiceTone
  source?: VoiceAskResponse['source']
  grounded?: boolean
}

export interface VoiceContextValue {
  /** Voice mode can run here: the browser recognises speech (Chrome / Edge /
   *  Safari), or the server transcribes and the browser can record. */
  supported: boolean
  /** Who is listening; null while off or still deciding. */
  engine: VoiceEngine | null
  on: boolean
  phase: VoicePhase
  /** What is being heard right now (interim result). */
  interim: string
  /** The last complete utterance. */
  heard: string
  /** What it understood / is doing. */
  status: string | null
  /** The last reply, outcome or answer. */
  reply: VoiceReply | null
  /** "Voy a: …" waiting for a yes. */
  pending: string | null
  /** Shown even with voice mode off: unsupported browser, mic refused, … */
  notice: string | null
  /** Answers are spoken unless the user muted them (persisted per browser). */
  answersMuted: boolean
  /** An answer is being said right now. */
  speaking: boolean
  /** The browser can speak at all. */
  canSpeak: boolean
  toggle: () => void
  setOn: (on: boolean) => void
  confirmPending: (ok: boolean) => void
  setAnswersMuted: (muted: boolean) => void
  /** Stop saying the current answer; voice mode stays on. */
  stopSpeech: () => void
  dismissNotice: () => void
}

const noop = () => {}
const VoiceContext = createContext<VoiceContextValue>({
  supported: false, engine: null, on: false, phase: 'off', interim: '', heard: '', status: null, reply: null,
  pending: null, notice: null, answersMuted: false, speaking: false, canSpeak: false,
  toggle: noop, setOn: noop, confirmPending: noop, setAnswersMuted: noop, stopSpeech: noop, dismissNotice: noop,
})

export const useVoice = () => useContext(VoiceContext)

// ── Tunables ─────────────────────────────────────────────────────────────────

/** A pending "Voy a: …" is dropped after this long without an answer. */
const PENDING_TTL_MS = 30_000
/** Voice mode turns itself off after the tab has been hidden this long. */
const HIDDEN_OFF_MS = 120_000
/** The same final result twice inside this window is one utterance. */
const DUPLICATE_WINDOW_MS = 1500
/** More automatic restarts than this inside RESTART_WINDOW_MS, with nothing
 *  heard, means recognition is failing in a loop: stop instead of spinning. */
const MAX_RESTARTS = 8
const RESTART_WINDOW_MS = 15_000
/** Per-browser preference: '1' when the user muted spoken answers. */
const ANSWERS_MUTED_KEY = 'stockai_voice_answers_muted'
/** Each history text is capped to this (VoiceAskRequest.history). */
const HISTORY_TEXT_CHARS = 400
/** The longest answer the panel shows; the spoken part is shorter still. */
const MAX_SHOWN_ANSWER_CHARS = 2000
const TOKEN_KEY = 'fp_access_token'

// ── LLM answers, cached for the page's life ──────────────────────────────────
// Keyed by route + normalised utterance + a signature of the element names
// sent. The same command on the same screen never costs tokens twice.

const llmCache = new Map<string, { steps: VoiceStep[]; reply: string | null; understood: boolean; question?: true }>()
const LLM_CACHE_MAX = 200

const normUtterance = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[¿?¡!.,;:"«»]/g, ' ').replace(/\s+/g, ' ').trim()

function hash(s: string): string {
  let h = 5381
  for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0
  return (h >>> 0).toString(36)
}

const cacheKey = (req: VoiceResolveRequest) =>
  `${req.lang}|${req.path}|${normUtterance(req.utterance)}|${
    hash(req.elements.map(e => `${e.r}:${e.k}:${e.n}:${e.c ?? ''}:${e.d ?? ''}`).join('\u0001'))}`

/** Defence in depth: the backend validates the answer, and so does the
 *  client, against exactly what it offered. One bad step drops the answer. */
function validSteps(steps: unknown, refs: Set<string>, paths: Set<string>): VoiceStep[] | null {
  if (!Array.isArray(steps) || steps.length > MAX_STEPS) return null
  const out: VoiceStep[] = []
  for (const raw of steps) {
    const s = raw as Record<string, unknown>
    if (!s || typeof s !== 'object') return null
    switch (s.op) {
      case 'navigate':
        if (typeof s.path !== 'string' || !paths.has(s.path.split('?')[0])) return null
        out.push({ op: 'navigate', path: s.path }); break
      case 'back':
        out.push({ op: 'back' }); break
      case 'scroll':
        if (typeof s.ref === 'string') {
          if (!refs.has(s.ref)) return null
          out.push({ op: 'scroll', ref: s.ref })
        } else if (s.to === 'up' || s.to === 'down' || s.to === 'top' || s.to === 'bottom') {
          out.push({ op: 'scroll', to: s.to })
        } else return null
        break
      case 'click':
        if (typeof s.ref !== 'string' || !refs.has(s.ref)) return null
        out.push({ op: 'click', ref: s.ref }); break
      case 'fill':
        if (typeof s.ref !== 'string' || !refs.has(s.ref) || typeof s.text !== 'string') return null
        out.push({ op: 'fill', ref: s.ref, text: s.text.slice(0, MAX_FILL_CHARS) }); break
      case 'select':
        if (typeof s.ref !== 'string' || !refs.has(s.ref) || typeof s.option !== 'string') return null
        out.push({ op: 'select', ref: s.ref, option: s.option.slice(0, 60) }); break
      default:
        return null
    }
  }
  return out
}

function readAnswersMuted(): boolean {
  try { return localStorage.getItem(ANSWERS_MUTED_KEY) === '1' } catch { return false }
}

/** The part of an answer that is read aloud: at most MAX_SPOKEN_ANSWER_CHARS,
 *  cut at the end of a sentence when there is one. The panel shows it all. */
function spokenPart(text: string): string {
  if (text.length <= MAX_SPOKEN_ANSWER_CHARS) return text
  const head = text.slice(0, MAX_SPOKEN_ANSWER_CHARS)
  const end = Math.max(head.lastIndexOf('. '), head.lastIndexOf('? '), head.lastIndexOf('! '))
  return end > MAX_SPOKEN_ANSWER_CHARS / 3 ? head.slice(0, end + 1) : head
}

const capText = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1) + '…' : s)

/** Reasons the next clip would hit again: server transcription is left for
 *  the session. The backend (backend/voice/transcribe.py `_REASONS`) renames
 *  some provider codes — quota_exceeded → no_credit, circuit_open → paused —
 *  so both spellings are accepted. */
const PERMANENT_TRANSCRIPTION_FAILURES = new Set([
  'invalid_key', 'no_credit', 'quota_exceeded', 'model_not_found', 'base_url_refused',
])

/** The sentence for a failed transcription (502 voice_transcription_failed). */
function transcriptionFailureText(reason: string, t: (key: string) => string): string {
  switch (reason) {
    case 'invalid_key':    return t('voice.stt_invalid_key')
    case 'no_credit':
    case 'quota_exceeded': return t('voice.stt_no_credit')
    case 'rate_limited':
    case 'paused':
    case 'circuit_open':   return t('voice.stt_rate_limited')
    case 'timeout':        return t('voice.stt_timeout')
    default:               return t('voice.stt_failed')
  }
}

// ── Provider ─────────────────────────────────────────────────────────────────

export function VoiceProvider({ children }: { children: React.ReactNode }) {
  const { t, lang } = useLanguage()
  const router = useRouter()
  const pathname = usePathname()
  const facts = useTenantFacts()

  const [supported, setSupported] = useState(false)
  const [canSpeak, setCanSpeak] = useState(false)
  const [on, setOnState] = useState(false)
  const [phase, setPhase] = useState<VoicePhase>('off')
  const [interim, setInterim] = useState('')
  const [heard, setHeard] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [reply, setReply] = useState<VoiceReply | null>(null)
  const [pending, setPending] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [answersMuted, setAnswersMutedState] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [engine, setEngine] = useState<VoiceEngine | null>(null)

  // Mirrors for the recognition callbacks, which outlive any one render.
  const onRef = useRef(false)
  const langRef = useRef<VoiceLang>(lang)
  const tRef = useRef(t)
  const mutedRef = useRef(false)
  const recRef = useRef<Recognition | null>(null)
  const engineRef = useRef<VoiceEngine | null>(null)
  /** Bumped on every switch on/off: a capabilities answer for an earlier
   *  session is ignored. */
  const sessionRef = useRef(0)
  const hiddenRef = useRef(false)
  const hiddenTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const restarts = useRef<number[]>([])
  const networkErrors = useRef(0)
  const busyRef = useRef(false)
  const abortRef = useRef(false)
  const queuedRef = useRef<string | null>(null)
  const lastFinal = useRef<{ text: string; at: number }>({ text: '', at: 0 })
  const speakingRef = useRef(false)
  /** Bumped by everything that must silence an answer (new command, Esc,
   *  hush, voice off, navigation): an answer is spoken only when the counter
   *  has not moved since its question was asked. */
  const speechGen = useRef(0)
  /** Which speech the 400 ms "still hearing myself" tail belongs to. */
  const speechTail = useRef(0)
  /** The last MAX_HISTORY_TURNS questions and answers — memory only. */
  const historyRef = useRef<{ q: string; a: string }[]>([])
  const pendingRef = useRef<{ resolve: (ok: boolean) => void; timer: ReturnType<typeof setTimeout> } | null>(null)
  const screensRef = useRef<UiScreen[]>([])

  langRef.current = lang
  tRef.current = t

  useEffect(() => {
    const browser = speechSupported()
    setSupported(browser)
    // No recogniser in this browser (Firefox): voice mode still works when the
    // server transcribes. Asked once here so the toggle does not say otherwise.
    if (!browser && serverCaptureSupported()) {
      getVoiceCapabilities()
        .then(caps => { if (caps?.server_transcription === true) setSupported(true) })
        .catch(() => { /* stays unsupported */ })
    }
    setCanSpeak(synthesisSupported())
    const muted = readAnswersMuted()
    mutedRef.current = muted
    setAnswersMutedState(muted)
    // Chrome loads its voice list asynchronously: start now, so the first
    // answer already has the good voice.
    primeVoices()
  }, [])

  // The screens this user can see, by name in their language (sent to the LLM
  // and used by the local resolver). Role + tenant facts, as the nav draws them.
  const screens = useMemo<UiScreen[]>(() => {
    const role = getUser()?.role
    return SCREENS.filter(s => canSee(s, role, facts)).map(s => ({ p: s.href, n: t(s.labelKey) }))
  }, [facts, t])
  screensRef.current = screens

  // ── Saying things ──────────────────────────────────────────────────────────

  /** Stop saying whatever is being said, and keep an answer still on its way
   *  from being said. Voice mode stays on. */
  const hush = useCallback(() => {
    speechGen.current += 1
    stopSpeaking()
  }, [])

  /** Read an ANSWER aloud — the only thing voice mode ever says. Skipped when
   *  answers are muted, or when anything silenced speech since `gen`. */
  const speakAnswer = useCallback(async (text: string, gen: number) => {
    if (!text || mutedRef.current || gen !== speechGen.current || !onRef.current) return
    const mine = ++speechTail.current
    speakingRef.current = true
    setSpeaking(true)
    setPhase('speaking')
    try { await speak(spokenPart(text), langRef.current) }
    finally {
      setSpeaking(false)
      // A short tail: the recogniser delivers the end of our own voice late.
      setTimeout(() => { if (speechTail.current === mine) speakingRef.current = false }, 400)
    }
  }, [])

  /** Actions, confirmations and errors: shown in the panel, never spoken. */
  const showReply = useCallback((text: string, tone: VoiceTone = 'info') => {
    setReply({ text, tone })
  }, [])

  // ── Pending confirmation ───────────────────────────────────────────────────

  const settlePending = useCallback((ok: boolean) => {
    const p = pendingRef.current
    if (!p) return
    pendingRef.current = null
    clearTimeout(p.timer)
    setPending(null)
    p.resolve(ok)
  }, [])

  const askConfirm = useCallback((description: string) => new Promise<boolean>(resolve => {
    settlePending(false)
    const timer = setTimeout(() => {
      if (pendingRef.current?.resolve !== resolve) return
      pendingRef.current = null
      setPending(null)
      showReply(tRef.current('voice.expired'), 'warn')
      resolve(false)
    }, PENDING_TTL_MS)
    pendingRef.current = { resolve, timer }
    setPending(description)
    setPhase('confirming')
  }), [settlePending, showReply])

  // The user moved to another screen: whatever was proposed was about the one
  // they left, and an answer still being read belongs to it too.
  useEffect(() => { settlePending(false); hush() }, [pathname, settlePending, hush])

  // ── Recognition lifecycle ──────────────────────────────────────────────────

  const stopRecognition = useCallback(() => {
    const rec = recRef.current
    recRef.current = null
    if (!rec) return
    rec.onresult = null; rec.onerror = null; rec.onend = null; rec.onstart = null
    try { rec.abort() } catch { /* already stopped */ }
  }, [])

  const turnOff = useCallback((why?: string) => {
    onRef.current = false
    sessionRef.current += 1
    engineRef.current = null
    setEngine(null)
    setOnState(false)
    setPhase('off')
    setInterim('')
    abortRef.current = true
    queuedRef.current = null
    settlePending(false)
    stopRecognition()
    hush()
    historyRef.current = []
    if (why) setNotice(why)
  }, [settlePending, stopRecognition, hush])

  // Declared before startRecognition uses it; assigned below.
  const handleFinalRef = useRef<(text: string, duringSpeech: boolean) => void>(noop)

  const startRecognition = useCallback(() => {
    if (!onRef.current || hiddenRef.current || recRef.current || !engineRef.current) return
    const rec: Recognition | null = engineRef.current === 'server' ? new ServerRecognition() : createRecognition()
    if (!rec) { turnOff(tRef.current('voice.unsupported')); return }
    if (rec instanceof ServerRecognition) {
      // What is on screen right now: product, supplier and screen names.
      rec.getHints = () => buildHints(scanUi().elements, screensRef.current)
      rec.isSpeaking = () => speakingRef.current
    }
    rec.lang = SPEECH_LOCALE[langRef.current]
    rec.continuous = true
    rec.interimResults = true
    rec.maxAlternatives = 1

    rec.onresult = (e) => {
      // While an answer is read aloud the recogniser mostly hears the app
      // itself: those results are ignored, except a hush or a stop.
      // A server clip says itself whether it was recorded while the app spoke:
      // its text arrives later, possibly after the answer ended.
      const duringSpeech = speakingRef.current || e.heardWhileSpeaking === true
      let partial = ''
      let sawFinal = false
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        const text = res[0]?.transcript ?? ''
        if (res.isFinal) {
          sawFinal = true
          networkErrors.current = 0
          restarts.current = []
          if (!duringSpeech) setInterim('')
          handleFinalRef.current(text, duringSpeech)
        } else {
          partial += text
        }
      }
      if (!duringSpeech) {
        if (partial.trim()) setInterim(partial.trim())
        // An empty interim clears the "…" of a clip that held no words.
        else if (!sawFinal) setInterim('')
      }
    }

    /** Leave server transcription for the browser's recogniser, for the rest
     *  of this session; with no recogniser in this browser, turn off. */
    const toBrowser = (why?: string) => {
      if (!speechSupported()) { turnOff(why ?? tRef.current('voice.unsupported')); return }
      engineRef.current = 'browser'
      setEngine('browser')
      if (why) showReply(why, 'warn')
      setTimeout(() => {
        if (!onRef.current) return
        if (recRef.current === rec) stopRecognition()
        startRecognition()
      }, 0)
    }

    rec.onerror = (e) => {
      const tt = tRef.current
      switch (e.error) {
        case 'not-allowed':
        case 'service-not-allowed':
          turnOff(tt('voice.error_not_allowed')); break
        case 'audio-capture':
          turnOff(tt('voice.error_no_mic')); break
        case 'language-not-supported':
          turnOff(tt('voice.error_language')); break
        case SERVER_ERRORS.unavailable:
          toBrowser(); break
        case SERVER_ERRORS.failed: {
          const reason = e.message ?? ''
          const text = transcriptionFailureText(reason, tt)
          // A key that no longer works will not work on the next clip either.
          if (PERMANENT_TRANSCRIPTION_FAILURES.has(reason)) {
            toBrowser(speechSupported() ? `${text} ${tt('voice.stt_using_browser')}` : text)
          } else showReply(text, 'warn')
          break
        }
        case SERVER_ERRORS.rejected:
          showReply(tt('voice.stt_failed'), 'warn'); break
        case 'network':
          networkErrors.current += 1
          if (networkErrors.current >= 2) turnOff(tt('voice.error_network'))
          else showReply(tt('voice.error_network'), 'warn')
          break
        // 'no-speech' (silence) and 'aborted' (we stopped it) are routine:
        // onend restarts it while voice mode is on.
        default: break
      }
    }

    rec.onend = () => {
      if (recRef.current === rec) recRef.current = null
      if (!onRef.current || hiddenRef.current) return
      if (!getToken()) { turnOff(); return }
      const now = Date.now()
      restarts.current = restarts.current.filter(ts => now - ts < RESTART_WINDOW_MS)
      restarts.current.push(now)
      if (restarts.current.length > MAX_RESTARTS) { turnOff(tRef.current('voice.error_generic')); return }
      const delay = networkErrors.current ? 1500 : 150
      setTimeout(() => startRecognition(), delay)
    }

    recRef.current = rec
    try {
      rec.start()
    } catch {
      // start() throws when a previous session has not fully ended yet; onend
      // of that session will not come for this object, so retry shortly.
      recRef.current = null
      setTimeout(() => startRecognition(), 300)
    }
  }, [showReply, stopRecognition, turnOff])

  const setOn = useCallback((next: boolean) => {
    // Switched off by hand: nothing to explain, the button says it.
    if (!next) { turnOff(); return }
    const browser = speechSupported()
    const capture = serverCaptureSupported()
    if (!browser && !capture) { setNotice(tRef.current('voice.unsupported')); return }
    if (onRef.current) return
    onRef.current = true
    const session = ++sessionRef.current
    engineRef.current = null
    setEngine(null)
    abortRef.current = false
    restarts.current = []
    networkErrors.current = 0
    setNotice(null)
    setReply(null)
    setStatus(null)
    setHeard('')
    setOnState(true)
    setPhase('listening')
    // Who listens is decided per session: the company may have configured
    // (or removed) OpenAI since the last one.
    void (async () => {
      let server = false
      if (capture) {
        try { server = (await getVoiceCapabilities())?.server_transcription === true }
        catch { /* the browser's recogniser, then */ }
      }
      if (!onRef.current || sessionRef.current !== session) return
      setSupported(server || browser)
      const chosen: VoiceEngine | null = server ? 'server' : browser ? 'browser' : null
      if (!chosen) { turnOff(tRef.current('voice.unsupported')); return }
      engineRef.current = chosen
      setEngine(chosen)
      startRecognition()
    })()
  }, [startRecognition, turnOff])

  const toggle = useCallback(() => setOn(!onRef.current), [setOn])

  // A new language: restart recognition in it (onend picks up langRef).
  useEffect(() => {
    if (onRef.current && recRef.current) {
      const rec = recRef.current
      try { rec.abort() } catch { /* onend restarts it */ }
    }
  }, [lang])

  // Hidden tab: stop listening at once, and turn off after a while.
  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden) {
        hiddenRef.current = true
        if (!onRef.current) return
        stopRecognition()
        setPhase('paused')
        hiddenTimer.current = setTimeout(() => {
          if (onRef.current && hiddenRef.current) turnOff(tRef.current('voice.off_hidden'))
        }, HIDDEN_OFF_MS)
      } else {
        hiddenRef.current = false
        if (hiddenTimer.current) { clearTimeout(hiddenTimer.current); hiddenTimer.current = null }
        if (onRef.current) {
          setPhase(pendingRef.current ? 'confirming' : busyRef.current ? 'acting' : 'listening')
          startRecognition()
        }
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [startRecognition, stopRecognition, turnOff])

  // Signed out in another tab (the shared token is removed): stop listening.
  // Signing out in this tab unmounts the shell, and the cleanup below stops it.
  useEffect(() => {
    const onStorage = (e: StorageEvent) => {
      if (e.key === TOKEN_KEY && e.newValue === null && onRef.current) turnOff()
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [turnOff])

  useEffect(() => () => {
    onRef.current = false
    abortRef.current = true
    if (hiddenTimer.current) clearTimeout(hiddenTimer.current)
    const p = pendingRef.current
    pendingRef.current = null
    if (p) { clearTimeout(p.timer); p.resolve(false) }
    const rec = recRef.current
    recRef.current = null
    if (rec) { rec.onend = null; try { rec.abort() } catch { /* gone */ } }
    stopSpeaking()
  }, [])

  // Ctrl+Shift+Space. The palette owns Ctrl+K and the toasts Ctrl+Z; nothing
  // else in the app binds this one.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code === 'Space' && e.ctrlKey && e.shiftKey && !e.altKey && !e.metaKey) {
        e.preventDefault()
        toggle()
      } else if (e.key === 'Escape') {
        if (pendingRef.current) settlePending(false)
        if (speakingRef.current) hush()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggle, settlePending, hush])

  // ── One question ───────────────────────────────────────────────────────────

  const ask = useCallback(async (question: string) => {
    const tt = tRef.current
    const gen = speechGen.current
    setPhase('thinking')
    setStatus(tt('voice.thinking'))
    const history = historyRef.current.flatMap(h => [
      { role: 'user' as const, content: h.q },
      { role: 'assistant' as const, content: h.a },
    ])
    const body: VoiceAskRequest = {
      question: question.slice(0, MAX_UTTERANCE_CHARS),
      lang: langRef.current,
      path: window.location.pathname,
      ...(history.length ? { history } : {}),
    }
    let res: VoiceAskResponse
    try {
      try {
        res = await askVoice(body)
      } catch (e) {
        // The contract caps history at MAX_HISTORY_TURNS turns; should the
        // server count messages instead of Q&A pairs, it answers 422 — ask
        // again with the newest messages rather than not answering.
        if (isApiError(e) && e.status === 422 && history.length > MAX_HISTORY_TURNS) {
          res = await askVoice({ ...body, history: history.slice(-MAX_HISTORY_TURNS) })
        } else throw e
      }
    } catch (e) {
      if (abortRef.current || !onRef.current) return
      setStatus(null)
      if (isApiError(e) && (e.status === 429 || e.code === 'rate_limited')) showReply(tt('voice.rate_limited'), 'warn')
      else showReply(tt('voice.ask_failed'), 'error')
      return
    }
    if (abortRef.current || !onRef.current) return
    setStatus(null)
    const answer = typeof res?.answer === 'string' ? res.answer.trim() : ''
    if (!answer) { showReply(tt('voice.ask_empty'), 'warn'); return }
    const shown = capText(answer, MAX_SHOWN_ANSWER_CHARS)
    setReply({
      text: shown, tone: 'info',
      source: res.source === 'rules' ? 'rules' : 'model',
      grounded: res.grounded === true,
    })
    historyRef.current = [
      ...historyRef.current,
      { q: capText(question, HISTORY_TEXT_CHARS), a: capText(answer, HISTORY_TEXT_CHARS) },
    ].slice(-MAX_HISTORY_TURNS)
    // The user already said something else while this was on its way: show
    // the answer, do not talk over what they asked next.
    if (queuedRef.current) return
    await speakAnswer(shown, gen)
  }, [showReply, speakAnswer])

  // ── One command ────────────────────────────────────────────────────────────

  const execute = useCallback(async (utterance: string) => {
    const tt = tRef.current
    const vlang = langRef.current
    const allScreens = screensRef.current
    const snap: ScanSnapshot = scanUi()
    const local = resolveLocally(utterance, vlang, snap.elements, allScreens)

    if (local?.hush) { hush(); return }
    // A request for information: answered out loud, no /voice/resolve call.
    if (local?.question) { await ask(utterance); return }

    if (local?.answer) {
      // A yes/no answers the app's own ConfirmDialog when one is open — the
      // dialog IS the confirmation step, so "no" presses Cancel and "sí"
      // presses its confirm button. Except a DANGER dialog: voice never
      // confirms an irreversible action; the user presses it by hand.
      const accept = document.querySelector<HTMLElement>('[data-confirm-dialog="accept"]')
      const cancel = document.querySelector<HTMLElement>('[data-confirm-dialog="cancel"]')
      if (accept && local.answer === 'no' && cancel) {
        cancel.click()
        showReply(tt('voice.cancelled'))
        return
      }
      if (accept && local.answer === 'yes') {
        const name = (accept.getAttribute('aria-label') || accept.innerText || '').trim()
        if (isDangerConfirm(accept)) {
          accept.classList.add('voice-highlight')
          setTimeout(() => accept.classList.remove('voice-highlight'), 1200)
          showReply(tt('voice.blocked_danger', { name }), 'warn')
          return
        }
        accept.click()
        showReply(tt('voice.doing_click', { name }))
        return
      }
      // A yes/no with nothing open is not a command.
      showReply(tt('voice.nothing_to_confirm'))
      return
    }

    const allRefs = new Set(snap.elements.map(e => e.r))
    const allPaths = new Set(allScreens.map(s => s.p))
    let steps: VoiceStep[] | null = null
    let replyText: string | null = null

    if (local && local.confidence >= LOCAL_CONFIDENCE && local.steps.length) {
      steps = validSteps(local.steps, allRefs, allPaths)
    }

    if (!steps) {
      const elements: UiElement[] = rankForLlm(utterance, snap.elements, MAX_LLM_ELEMENTS).slice(0, MAX_LLM_ELEMENTS)
      const req: VoiceResolveRequest = {
        utterance: utterance.slice(0, MAX_UTTERANCE_CHARS),
        lang: vlang,
        path: window.location.pathname,
        elements,
        screens: allScreens.slice(0, MAX_LLM_SCREENS),
      }
      const key = cacheKey(req)
      let answer = llmCache.get(key)
      if (!answer) {
        setPhase('thinking')
        setStatus(tt('voice.thinking'))
        try {
          const res = await resolveVoice(req)
          const ok = validSteps(res?.steps, new Set(elements.map(e => e.r)), new Set(req.screens.map(s => s.p)))
          answer = res?.intent === 'question'
            ? { steps: [], reply: null, understood: true, question: true }
            : ok
              ? { steps: ok, reply: typeof res.reply === 'string' ? res.reply.slice(0, 300) : null, understood: !!res.understood }
              : { steps: [], reply: null, understood: false }
          if (llmCache.size >= LLM_CACHE_MAX) llmCache.delete(llmCache.keys().next().value as string)
          llmCache.set(key, answer)
        } catch (e) {
          if (abortRef.current || !onRef.current) return
          if (isApiError(e) && e.code === 'voice_llm_unavailable') showReply(tt('voice.llm_unavailable'), 'warn')
          else if (isApiError(e) && (e.status === 429 || e.code === 'rate_limited')) showReply(tt('voice.rate_limited'), 'warn')
          else showReply(tt('voice.resolve_failed'), 'error')
          setStatus(null)
          return
        }
      }
      if (abortRef.current || !onRef.current) return
      if (answer.question) { setStatus(null); await ask(utterance); return }
      if (!answer.understood || answer.steps.length === 0) {
        setStatus(null)
        showReply(answer.reply || tt('voice.not_understood'), 'warn')
        return
      }
      steps = answer.steps
      replyText = answer.reply
    }

    setPhase('acting')
    if (replyText) setStatus(replyText)
    let lastReport: string | null = replyText
    const outcome = await runSteps(steps, snap, {
      t: tt,
      push: path => router.push(path),
      back: () => router.back(),
      confirm: askConfirm,
      report: msg => { lastReport = msg; setStatus(msg); setPhase('acting') },
      aborted: () => abortRef.current || !onRef.current,
      screenName: path => allScreens.find(s => s.p === path.split('?')[0])?.n ?? null,
    })
    if (!onRef.current) return
    setPhase('listening')
    setStatus(null)
    switch (outcome.status) {
      case 'done':      showReply(replyText || lastReport || tt('voice.done')); break
      case 'cancelled': showReply(tt('voice.cancelled')); break
      case 'aborted':   showReply(tt('voice.stopped')); break
      case 'blocked':   showReply(outcome.message, 'warn'); break
      case 'failed':    showReply(outcome.message, 'error'); break
    }
  }, [ask, askConfirm, hush, router, showReply])

  const runCommand = useCallback(async (utterance: string) => {
    // A new command silences whatever was still being said.
    hush()
    busyRef.current = true
    abortRef.current = false
    try {
      await execute(utterance)
    } catch {
      if (onRef.current) showReply(tRef.current('voice.resolve_failed'), 'error')
    } finally {
      busyRef.current = false
      if (onRef.current) setPhase(hiddenRef.current ? 'paused' : 'listening')
      const next = queuedRef.current
      queuedRef.current = null
      if (next && onRef.current) void runCommand(next)
    }
  }, [execute, hush, showReply])

  handleFinalRef.current = (raw: string, duringSpeech: boolean) => {
    const text = raw.trim()
    if (!text || !onRef.current) return
    if (duringSpeech) {
      const heardWhileSpeaking = resolveLocally(text, langRef.current, [], [])
      if (heardWhileSpeaking?.hush) hush()
      else if (heardWhileSpeaking?.stop) turnOff(tRef.current('voice.turned_off'))
      return
    }
    const n = normUtterance(text)
    const now = Date.now()
    if (n === lastFinal.current.text && now - lastFinal.current.at < DUPLICATE_WINDOW_MS) return
    lastFinal.current = { text: n, at: now }
    setHeard(text)

    // Only yes/no/stop are read here; scanning for a real command waits until
    // it is that command's turn (the screen may change before then).
    const quick = resolveLocally(text, langRef.current, [], screensRef.current)
    if (quick?.stop) { turnOff(tRef.current('voice.turned_off')); return }
    // "Cállate": stop talking, nothing else — a pending "Voy a: …" stays.
    if (quick?.hush) { hush(); return }

    if (pendingRef.current) {
      if (quick?.answer === 'yes') { settlePending(true); return }
      // Anything other than yes discards the proposal (assistant-actions.md).
      settlePending(false)
      if (quick?.answer !== 'no') queuedRef.current = text
      return
    }
    if (busyRef.current) {
      if (quick?.answer === 'no') { abortRef.current = true; return }
      queuedRef.current = text
      setStatus(tRef.current('voice.busy'))
      return
    }
    void runCommand(text)
  }

  const setAnswersMuted = useCallback((muted: boolean) => {
    mutedRef.current = muted
    setAnswersMutedState(muted)
    if (muted) hush()
    try { localStorage.setItem(ANSWERS_MUTED_KEY, muted ? '1' : '0') } catch { /* per-viewer nicety only */ }
  }, [hush])

  const dismissNotice = useCallback(() => setNotice(null), [])

  const value = useMemo<VoiceContextValue>(() => ({
    supported, engine, on, phase, interim, heard, status, reply, pending, notice, answersMuted, speaking, canSpeak,
    toggle, setOn, confirmPending: settlePending, setAnswersMuted, stopSpeech: hush, dismissNotice,
  }), [supported, engine, on, phase, interim, heard, status, reply, pending, notice, answersMuted, speaking, canSpeak,
    toggle, setOn, settlePending, setAnswersMuted, hush, dismissNotice])

  return (
    <VoiceContext.Provider value={value}>
      {children}
      <VoiceOverlay />
    </VoiceContext.Provider>
  )
}
