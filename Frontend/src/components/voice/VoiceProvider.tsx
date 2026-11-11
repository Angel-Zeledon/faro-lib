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
 * Consecutive actions (owner, 2026-11-10: "ve a configuración y ponme el modo
 * dark"): splitCommand() cuts the sentence at "y"/"luego"/"and then"/"e
 * depois" when an action verb follows, and each part runs the pipeline above
 * against the screen the previous part LEFT — scanned again after it — with
 * the local resolver first and the model only for that part. A model that
 * navigates hands back `rest`, which runs the same way on the new screen.
 * The first failure, refusal or "no" stops the rest; the panel shows
 * "1/2 Abro Configuración · 2/2 Activo el modo oscuro", and what was not done.
 * The theme and the language are settings voice changes at once (setting
 * step): a new language restarts the recogniser in it.
 *
 * A QUESTION ("¿qué tengo que pedir hoy?") takes another road: the local
 * resolver flags it (or /voice/resolve answers intent 'question') and it goes
 * to POST /api/voice/ask, with the last few Q&A turns kept in memory and the
 * text of the screen the user is looking at (screenContext.ts).
 *
 * Follow-ups (owner, 2026-11-10: after an answer, "ok, vamos ahí a verlo" must
 * be enough): the session keeps a ConversationMemory (lib/voice/followUp.ts) —
 * the last answer, its link, the last subject (a SKU, a supplier, an order, a
 * screen). A follow-up the local resolver recognises ("vamos ahí",
 * "muéstramelo", "take me there", "vamos lá") goes there with no model, and
 * brings the subject's row into view; one it cannot place goes to
 * /voice/resolve with that memory as `context`. The answer's link is also a
 * chip on the panel. Cleared when voice mode turns off.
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
 * The wake word (owner, 2026-11-10: "besides the button, the activation word
 * is «stock»"): while on it listens, but acts only on an utterance that
 * starts with "stock" ("stock, ve a pedidos") or on the one said inside a
 * COMMAND WINDOW — opened by "stock" alone, by the microphone button or by
 * Ctrl+Shift+Space, for WINDOW_MS, with a soft chirp and "Te escucho…".
 * Yes/no to a pending confirmation or a ConfirmDialog, and a hush while an
 * answer is read, need no wake word; "para"/"stop" always turns it off.
 * The rule and the window live in lib/voice/wake.ts (pure, tested).
 *
 * Who listens, and what costs (wake.ts `captureEngine`): with a browser
 * recogniser it listens all the time for free and spots the wake word; the
 * server's precise (paid) transcription is switched on only for the length of
 * a command window. Without one (Firefox) nothing can spot the wake word for
 * free: the microphone is opened for the server only during a command window
 * or a pending yes/no, and released otherwise — no clip is ever uploaded
 * outside those. A daily AI ceiling (429 voice_daily_limit_reached, or the
 * generic ceiling refusal) is remembered in memory until it resets: no more
 * /voice/resolve or /voice/ask calls (simple commands still work locally),
 * and for transcription the browser's recogniser takes over for the day.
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
import { useTheme } from '@/contexts/ThemeContext'
import { translations } from '@/i18n/translations'
import { LANG_NAME, nextLang } from '@/i18n/lang'
import { useTenantFacts } from '@/hooks/useTenantFacts'
import { getToken, getUser } from '@/lib/auth'
import { askVoice, getVoiceCapabilities, isApiError, resolveVoice } from '@/lib/api'
import { SCREENS, canSee } from '@/components/layout/navItems'
import {
  LANGUAGE_VALUES, LOCAL_CONFIDENCE, MAX_CHAIN_RUNS, MAX_FILL_CHARS, MAX_HISTORY_TURNS, MAX_LLM_ELEMENTS,
  MAX_LLM_SCREENS, MAX_REST_CHARS, MAX_SCREEN_CHARS, MAX_SPOKEN_ANSWER_CHARS, MAX_STEPS, MAX_UTTERANCE_CHARS,
  THEME_VALUES,
  type LanguageValue, type SettingStep, type ThemeValue, type UiElement, type UiScreen, type VoiceAskRequest,
  type VoiceAskResponse, type VoiceLang, type VoiceResolveRequest, type VoiceStep,
} from '@/lib/voice/contract'
import { scanUi, isDangerConfirm } from '@/lib/voice/uiMap'
import { resolveLocally, splitCommand } from '@/lib/voice/localIntent'
import { rankForLlm } from '@/lib/voice/rank'
import { buildHints } from '@/lib/voice/hints'
import { CommandGate, captureEngine, matchWakeWord, type QuickKind } from '@/lib/voice/wake'
import { readVoiceLimit, stillLimited, type VoiceLimit } from '@/lib/voice/voiceLimit'
import { CALIBRATION_MS } from '@/lib/voice/vad'
import { ConversationMemory, validLink, type FollowUpTarget } from '@/lib/voice/followUp'
import { focusSubject, runSteps, type ExecDeps, type RunOutcome, type ScanSnapshot } from './executor'
import { readScreenText } from './screenContext'
import { closeWakeBeep, playWakeBeep } from './beep'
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
  /** Where the answer's subject lives (validated): the panel shows it as a
   *  "Ver en {label}" chip, and "vamos ahí" goes there. */
  link?: { path: string; label: string }
}

export interface VoiceContextValue {
  /** Voice mode can run here: the browser recognises speech (Chrome / Edge /
   *  Safari), or the server transcribes and the browser can record. */
  supported: boolean
  /** Who is listening right now; null while off, still deciding, or with
   *  the microphone released (no browser recogniser, no command window). */
  engine: VoiceEngine | null
  /** The browser recogniser spots the wake word and the server transcribes
   *  the commands. */
  hybrid: boolean
  /** "stock" can wake it: a browser recogniser listens for free. Without one
   *  (Firefox) only the button or the shortcut opens a command window. */
  wakeAvailable: boolean
  /** A command window is open: the next utterance is the command. */
  windowOpen: boolean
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
  /** On/off (the Ctrl+K palette): turning it on also opens a command window. */
  toggle: () => void
  /** The microphone button and Ctrl+Shift+Space: off → on and listen for a
   *  command; on → listen for a command now; pressed again while a command
   *  window is open → off. */
  activate: () => void
  setOn: (on: boolean) => void
  confirmPending: (ok: boolean) => void
  setAnswersMuted: (muted: boolean) => void
  /** Stop saying the current answer; voice mode stays on. */
  stopSpeech: () => void
  dismissNotice: () => void
  /** The answer chip: open the last answer's link, as "vamos ahí" would. */
  openLink: () => void
}

const noop = () => {}
const VoiceContext = createContext<VoiceContextValue>({
  supported: false, engine: null, hybrid: false, wakeAvailable: false, windowOpen: false, on: false, phase: 'off',
  interim: '', heard: '', status: null, reply: null,
  pending: null, notice: null, answersMuted: false, speaking: false, canSpeak: false,
  toggle: noop, activate: noop, setOn: noop, confirmPending: noop, setAnswersMuted: noop, stopSpeech: noop,
  dismissNotice: noop, openLink: noop,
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
/** The longest answer the panel shows; the spoken part is shorter still. */
const MAX_SHOWN_ANSWER_CHARS = 2000
const TOKEN_KEY = 'fp_access_token'

// ── LLM answers, cached for the page's life ──────────────────────────────────
// Keyed by route + normalised utterance + a signature of the element names
// sent. The same command on the same screen never costs tokens twice.

const llmCache = new Map<string, {
  steps: VoiceStep[]; reply: string | null; understood: boolean; question?: true; rest?: string
}>()
const LLM_CACHE_MAX = 200

const normUtterance = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
    .replace(/[¿?¡!.,;:"«»]/g, ' ').replace(/\s+/g, ' ').trim()

function hash(s: string): string {
  let h = 5381
  for (let i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0
  return (h >>> 0).toString(36)
}

// The conversation context is part of the key: "ábrelo" means another thing
// after another answer.
const cacheKey = (req: VoiceResolveRequest) =>
  `${req.lang}|${req.path}|${normUtterance(req.utterance)}|${
    hash(req.elements.map(e => `${e.r}:${e.k}:${e.n}:${e.c ?? ''}:${e.d ?? ''}`).join('\u0001'))}|${
    req.context ? hash(JSON.stringify(req.context)) : ''}`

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
      case 'setting':
        if (s.key === 'theme' && THEME_VALUES.includes(s.value as ThemeValue)) {
          out.push({ op: 'setting', key: 'theme', value: s.value as ThemeValue })
        } else if (s.key === 'language' && LANGUAGE_VALUES.includes(s.value as LanguageValue)) {
          out.push({ op: 'setting', key: 'language', value: s.value as LanguageValue })
        } else return null
        break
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

/** `rest` from the model (VoiceResolveResponse): one line, capped, and never
 *  the very command it came from — that would ask the same thing forever. */
function validRest(rest: unknown, utterance: string): string | undefined {
  if (typeof rest !== 'string') return undefined
  const text = rest.replace(/\s+/g, ' ').trim()
  if (!text || text.length > MAX_REST_CHARS) return undefined
  return normUtterance(text) === normUtterance(utterance) ? undefined : text
}

/** A catalogue string in a language other than the one rendered right now:
 *  the line that confirms a language change is said in the NEW language,
 *  before the app has re-rendered in it. */
function translateIn(lang: VoiceLang, key: string, params?: Record<string, string | number>): string {
  const dict = translations[lang] as Record<string, string>
  let str = dict[key] ?? (translations.es as Record<string, string>)[key] ?? key
  for (const [k, v] of Object.entries(params ?? {})) str = str.split(`{${k}}`).join(String(v))
  return str
}

/** What one command — or one part of a chained one — came to. */
interface PartResult {
  ok: boolean
  /** The line for the panel: what was done, or why not. */
  text: string
  tone: VoiceTone
  /** Nothing to show (stopped, voice turned off, a hush). */
  silent?: true
  /** The panel already shows this part's outcome (an answer to a question). */
  shown?: true
  /** What the model left to do on the screen it navigated to. */
  rest?: string
}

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

// ── Daily AI ceiling, remembered for the page's life ─────────────────────────
// Module-level on purpose: turning voice mode off and on again must not buy
// one more refused call. Memory only; a reload asks the server again (once).

let aiLimit: VoiceLimit | null = null
let transcriptionLimit: VoiceLimit | null = null

/** "Llegaste al límite diario … (50)." + what still works meanwhile. */
function limitText(
  l: VoiceLimit,
  tail: 'simple' | 'browser' | 'off',
  t: (key: string, params?: Record<string, string | number>) => string,
): string {
  const base = l.kind === 'transcription' ? 'voice.limit_transcription' : 'voice.limit_ai'
  const head = l.limit != null ? t(`${base}_n`, { limit: l.limit }) : t(base)
  return `${head} ${t(`voice.limit_tail_${tail}`)}`
}

// ── Provider ─────────────────────────────────────────────────────────────────

export function VoiceProvider({ children }: { children: React.ReactNode }) {
  const { t, lang, setLang } = useLanguage()
  const { theme, setTheme } = useTheme()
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
  const [hybrid, setHybrid] = useState(false)
  const [wakeAvailable, setWakeAvailable] = useState(false)
  const [windowOpen, setWindowOpen] = useState(false)

  // Mirrors for the recognition callbacks, which outlive any one render.
  const onRef = useRef(false)
  const langRef = useRef<VoiceLang>(lang)
  const tRef = useRef(t)
  const mutedRef = useRef(false)
  const recRef = useRef<Recognition | null>(null)
  /** Which kind the recogniser in recRef is. */
  const recKindRef = useRef<VoiceEngine | null>(null)
  /** recRef has started (its onstart fired). */
  const recLiveRef = useRef(false)
  /** Server transcription is usable this session: null while deciding,
   *  false after a 409 / dead key (the browser's recogniser then). */
  const serverOkRef = useRef<boolean | null>(null)
  /** The wake-word rule and the command window (lib/voice/wake.ts). */
  const gateRef = useRef<CommandGate | null>(null)
  if (!gateRef.current) gateRef.current = new CommandGate()
  const windowTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  /** A command window opened and the chirp waits for the microphone. */
  const beepPending = useRef(false)
  const beepTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  /** Start, stop or switch the recogniser to whoever should listen now
   *  (wake.ts captureEngine). Assigned below; a ref so the confirmation
   *  callbacks declared earlier can call it. */
  const syncRef = useRef<() => void>(noop)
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
  /** The conversation so far — Q&A turns, the last answer, its link, the last
   *  subject (lib/voice/followUp.ts). Memory only; cleared on turnOff. */
  const memoryRef = useRef<ConversationMemory | null>(null)
  if (!memoryRef.current) memoryRef.current = new ConversationMemory()
  const memory = () => memoryRef.current as ConversationMemory
  const pendingRef = useRef<{ resolve: (ok: boolean) => void; timer: ReturnType<typeof setTimeout> } | null>(null)
  const screensRef = useRef<UiScreen[]>([])

  /** The theme as last set, ahead of the re-render ("cambia el tema" twice
   *  in one chained command flips it twice). */
  const themeRef = useRef(theme)

  langRef.current = lang
  tRef.current = t
  themeRef.current = theme

  useEffect(() => {
    const browser = speechSupported()
    setSupported(browser)
    setWakeAvailable(browser)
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
    // No longer waiting for a yes/no: release the microphone if nothing
    // else needs it (no browser recogniser).
    syncRef.current()
  }, [])

  const askConfirm = useCallback((description: string) => new Promise<boolean>(resolve => {
    settlePending(false)
    const timer = setTimeout(() => {
      if (pendingRef.current?.resolve !== resolve) return
      pendingRef.current = null
      setPending(null)
      showReply(tRef.current('voice.expired'), 'warn')
      resolve(false)
      syncRef.current()
    }, PENDING_TTL_MS)
    pendingRef.current = { resolve, timer }
    setPending(description)
    setPhase('confirming')
    // Without a browser recogniser the microphone opens for this yes/no.
    syncRef.current()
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
    recKindRef.current = null
    recLiveRef.current = false
    setEngine(null)
    try { rec.abort() } catch { /* already stopped */ }
  }, [])

  const clearWindowTimers = useCallback(() => {
    if (windowTimer.current) { clearTimeout(windowTimer.current); windowTimer.current = null }
    if (beepTimer.current) { clearTimeout(beepTimer.current); beepTimer.current = null }
    beepPending.current = false
  }, [])

  const turnOff = useCallback((why?: string) => {
    onRef.current = false
    sessionRef.current += 1
    serverOkRef.current = null
    gateRef.current?.close()
    clearWindowTimers()
    setWindowOpen(false)
    setHybrid(false)
    closeWakeBeep()
    setEngine(null)
    setOnState(false)
    setPhase('off')
    setInterim('')
    abortRef.current = true
    queuedRef.current = null
    settlePending(false)
    stopRecognition()
    hush()
    memoryRef.current?.clear()
    if (why) setNotice(why)
  }, [settlePending, stopRecognition, hush, clearWindowTimers])

  /** Who should listen right now (wake.ts captureEngine); null = nobody. */
  const wantedEngine = useCallback((): VoiceEngine | null => {
    if (serverOkRef.current === null) return null
    const now = Date.now()
    return captureEngine({
      browserRecogniser: speechSupported(),
      serverTranscription: serverOkRef.current === true && !stillLimited(transcriptionLimit, now),
      windowOpen: gateRef.current?.isOpen(now) ?? false,
      awaitingAnswer: pendingRef.current !== null,
    })
  }, [])

  const chirp = useCallback(() => {
    beepPending.current = false
    if (beepTimer.current) { clearTimeout(beepTimer.current); beepTimer.current = null }
    if (!mutedRef.current && onRef.current) playWakeBeep()
  }, [])

  // Declared before startRecognition uses it; assigned below.
  const handleFinalRef = useRef<(text: string, duringSpeech: boolean) => void>(noop)

  const startRecognition = useCallback(() => {
    if (!onRef.current || hiddenRef.current || recRef.current) return
    // Nobody to listen (no browser recogniser and no command window): the
    // microphone stays released, so nothing can be recorded or uploaded.
    const kind = wantedEngine()
    if (!kind) return
    const rec: Recognition | null = kind === 'server' ? new ServerRecognition() : createRecognition()
    if (!rec) { turnOff(tRef.current('voice.unsupported')); return }
    recKindRef.current = kind
    recLiveRef.current = false
    if (rec instanceof ServerRecognition) {
      // What is on screen right now: product, supplier and screen names.
      rec.getHints = () => buildHints(scanUi().elements, screensRef.current)
      rec.isSpeaking = () => speakingRef.current
    }
    rec.lang = SPEECH_LOCALE[langRef.current]
    rec.continuous = true
    rec.interimResults = true
    rec.maxAlternatives = 1

    rec.onstart = () => {
      if (recRef.current !== rec) return
      recLiveRef.current = true
      setEngine(kind)
      // The chirp waits for the microphone, so "speak after the beep" holds.
      // The server's detector calibrates the room for CALIBRATION_MS first:
      // a chirp inside that would raise its threshold.
      if (beepPending.current) {
        if (beepTimer.current) clearTimeout(beepTimer.current)
        beepTimer.current = setTimeout(chirp, kind === 'server' ? CALIBRATION_MS + 50 : 0)
      }
    }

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
        // The user started speaking inside a command window: keep it open
        // until the words arrive (a precise transcription takes a round trip).
        if (partial.trim()) gateRef.current?.hold(Date.now())
        if (partial.trim()) setInterim(partial.trim())
        // An empty interim clears the "…" of a clip that held no words.
        else if (!sawFinal) setInterim('')
      }
    }

    /** Leave server transcription for the browser's recogniser, for the rest
     *  of this session; with no recogniser in this browser, turn off. */
    const toBrowser = (why?: string) => {
      if (!speechSupported()) { turnOff(why ?? tRef.current('voice.unsupported')); return }
      serverOkRef.current = false
      setHybrid(false)
      if (why) showReply(why, 'warn')
      setTimeout(() => { if (onRef.current) syncRef.current() }, 0)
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
        case SERVER_ERRORS.limited: {
          // The day's transcriptions are used up: never retried, the browser's
          // recogniser listens until it resets (memory only).
          const lim = e.limit ?? readVoiceLimit({ code: 'voice_daily_limit_reached' }, 'transcription', Date.now())
          if (!lim) break
          transcriptionLimit = lim
          if (lim.kind === 'ai') aiLimit = lim
          if (!speechSupported()) { turnOff(limitText(lim, 'off', tt)); break }
          setHybrid(false)
          showReply(limitText(lim, 'browser', tt), 'warn')
          setTimeout(() => { if (onRef.current) syncRef.current() }, 0)
          break
        }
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
      if (recRef.current === rec) {
        recRef.current = null
        recKindRef.current = null
        recLiveRef.current = false
        setEngine(null)
      }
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
      recKindRef.current = null
      setTimeout(() => startRecognition(), 300)
    }
  }, [showReply, turnOff, wantedEngine, chirp])

  /** Make the recogniser match wantedEngine(): start one, stop it, or swap
   *  browser <-> server. Called whenever a command window or a pending yes/no
   *  opens or closes, and when server transcription is given up. */
  const syncRecognition = useCallback(() => {
    if (!onRef.current || hiddenRef.current) return
    const want = wantedEngine()
    if (recRef.current && recKindRef.current === want) return
    stopRecognition()
    if (want) startRecognition()
  }, [wantedEngine, stopRecognition, startRecognition])
  syncRef.current = syncRecognition

  /** The window closed (expired or consumed): back to the free spotter, or
   *  the microphone released. */
  const windowClosed = useCallback(() => {
    clearWindowTimers()
    setWindowOpen(false)
    syncRecognition()
  }, [clearWindowTimers, syncRecognition])

  /** Watch the window until it closes; a hold pushes the deadline out. */
  const armWindowTimer = useCallback(() => {
    if (windowTimer.current) clearTimeout(windowTimer.current)
    const left = gateRef.current?.remaining(Date.now()) ?? 0
    if (left <= 0) { windowTimer.current = null; windowClosed(); return }
    windowTimer.current = setTimeout(() => {
      windowTimer.current = null
      if (!onRef.current) return
      if (gateRef.current?.isOpen(Date.now())) armWindowTimer()
      else windowClosed()
    }, left + 20)
  }, [windowClosed])

  /** Open a command window (the gate may already have opened it, when the
   *  user said "stock" alone): "Te escucho...", the chirp, and the server's
   *  precise transcription for the command when there is one. */
  const openWindow = useCallback(() => {
    if (!onRef.current) return
    const gate = gateRef.current
    if (!gate) return
    if (!gate.isOpen(Date.now())) gate.open(Date.now())
    setWindowOpen(true)
    setInterim('')
    armWindowTimer()
    beepPending.current = true
    syncRecognition()
    // Already listening with the right recogniser: chirp now. Otherwise the
    // new recogniser's onstart chirps; never later than this, though.
    if (recRef.current && recLiveRef.current && recKindRef.current === wantedEngine()) chirp()
    else {
      if (beepTimer.current) clearTimeout(beepTimer.current)
      beepTimer.current = setTimeout(chirp, 1500)
    }
  }, [armWindowTimer, syncRecognition, wantedEngine, chirp])

  const setOn = useCallback((next: boolean) => {
    // Switched off by hand: nothing to explain, the button says it.
    if (!next) { turnOff(); return }
    const browser = speechSupported()
    const capture = serverCaptureSupported()
    if (!browser && !capture) { setNotice(tRef.current('voice.unsupported')); return }
    if (onRef.current) return
    onRef.current = true
    const session = ++sessionRef.current
    serverOkRef.current = null
    setEngine(null)
    setWakeAvailable(browser)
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
      if (!server && !browser) { turnOff(tRef.current('voice.unsupported')); return }
      serverOkRef.current = server
      setHybrid(server && browser)
      // A window opened while this was being decided (the button) is still
      // open: the recogniser chosen now is the one for it.
      syncRecognition()
    })()
  }, [syncRecognition, turnOff])

  /** The microphone button and Ctrl+Shift+Space. */
  const activate = useCallback(() => {
    if (!onRef.current) {
      setOn(true)
      // Turned on by hand: the first command needs no wake word.
      if (onRef.current) openWindow()
      return
    }
    // Pressed again while it is already waiting for a command: off.
    if (gateRef.current?.isOpen(Date.now())) { turnOff(); return }
    openWindow()
  }, [setOn, openWindow, turnOff])

  /** On/off for the Ctrl+K palette; on also opens a command window. */
  const toggle = useCallback(() => {
    if (onRef.current) turnOff()
    else activate()
  }, [turnOff, activate])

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
          syncRecognition()
        }
      }
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [syncRecognition, stopRecognition, turnOff])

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
        activate()
      } else if (e.key === 'Escape') {
        if (pendingRef.current) settlePending(false)
        if (speakingRef.current) hush()
        // A command window opened by mistake: stop waiting for the command.
        if (gateRef.current?.isOpen(Date.now())) { gateRef.current.close(); windowClosed() }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [activate, settlePending, hush, windowClosed])

  // ── One question ───────────────────────────────────────────────────────────

  /** Answer a question out loud; true when an answer was shown. `elements`
   *  is the scan made for this command (what is selected on screen). */
  const ask = useCallback(async (question: string, elements: readonly UiElement[] = []): Promise<boolean> => {
    const tt = tRef.current
    const gen = speechGen.current
    // The day's AI is used up: say so without spending a refused call.
    if (stillLimited(aiLimit, Date.now())) { showReply(limitText(aiLimit, 'simple', tt), 'warn'); return false }
    setPhase('thinking')
    setStatus(tt('voice.thinking'))
    const history = memory().history()
    const screen = readScreenText(elements).slice(0, MAX_SCREEN_CHARS)
    const body: VoiceAskRequest = {
      question: question.slice(0, MAX_UTTERANCE_CHARS),
      lang: langRef.current,
      path: window.location.pathname,
      ...(history.length ? { history } : {}),
      ...(screen ? { screen } : {}),
    }
    let res: VoiceAskResponse
    try {
      try {
        res = await askVoice(body)
      } catch (e) {
        // The contract caps history at MAX_HISTORY_TURNS turns; should the
        // server count messages instead of Q&A pairs, it answers 422 — ask
        // again with the newest messages rather than not answering. A server
        // that refuses the screen text (an older or stricter one) gets the
        // question without it: the question still deserves an answer.
        if (isApiError(e) && e.status === 422 && (history.length > MAX_HISTORY_TURNS || body.screen)) {
          const retry: VoiceAskRequest = { question: body.question, lang: body.lang, path: body.path }
          if (history.length) retry.history = history.slice(-MAX_HISTORY_TURNS)
          res = await askVoice(retry)
        } else throw e
      }
    } catch (e) {
      const lim = isApiError(e) ? readVoiceLimit(e, 'ai', Date.now()) : null
      if (lim) aiLimit = lim
      if (abortRef.current || !onRef.current) return false
      setStatus(null)
      if (lim) showReply(limitText(lim, 'simple', tt), 'warn')
      else if (isApiError(e) && (e.status === 429 || e.code === 'rate_limited')) showReply(tt('voice.rate_limited'), 'warn')
      else showReply(tt('voice.ask_failed'), 'error')
      return false
    }
    if (abortRef.current || !onRef.current) return false
    setStatus(null)
    const answer = typeof res?.answer === 'string' ? res.answer.trim() : ''
    if (!answer) { showReply(tt('voice.ask_empty'), 'warn'); return false }
    const shown = capText(answer, MAX_SHOWN_ANSWER_CHARS)
    // Only a link to a screen this role can see; anything else is dropped,
    // and then "vamos ahí" falls back to the subject (or asks where).
    const link = validLink(res.link, screensRef.current)
    setReply({
      text: shown, tone: 'info',
      source: res.source === 'rules' ? 'rules' : 'model',
      grounded: res.grounded === true,
      ...(link ? { link } : {}),
    })
    memory().noteAnswer(question, answer, link)
    // The user already said something else while this was on its way: show
    // the answer, do not talk over what they asked next.
    if (queuedRef.current) return true
    await speakAnswer(shown, gen)
    return true
  }, [showReply, speakAnswer])

  // ── App settings ───────────────────────────────────────────────────────────

  /** A `setting` step, through the same contexts the controls on /mi-cuenta
   *  use (both persist the choice to the account). Returns the line for the
   *  panel; after a language change it is written in the NEW language, and
   *  the recogniser restarts in it (the effect on `lang` above). */
  const applySetting = useCallback((step: SettingStep): string => {
    if (step.key === 'theme') {
      const current = themeRef.current
      const next = step.value === 'toggle' ? (current === 'dark' ? 'light' : 'dark') : step.value
      if (next === current) return tRef.current(`voice.setting_theme_already_${next}`)
      themeRef.current = next
      setTheme(next)
      return tRef.current(`voice.setting_theme_${next}`)
    }
    const current = langRef.current
    const next: VoiceLang = step.value === 'next' ? nextLang(current) : step.value
    if (next === current) return translateIn(next, 'voice.setting_language_already', { language: LANG_NAME[next] })
    // Ahead of the re-render: the recogniser restarts in it, and a second
    // "cambia el idioma" in the same sentence moves on from it.
    langRef.current = next
    setLang(next)
    return translateIn(next, `voice.setting_language_${next}`)
  }, [setTheme, setLang])

  // ── Follow-ups ─────────────────────────────────────────────────────────────

  /** The executor's callbacks, shared by a command and a follow-up. */
  const execDeps = useCallback((allScreens: UiScreen[], report: (msg: string) => void): ExecDeps => ({
    t: (k, p) => tRef.current(k, p),
    push: path => router.push(path),
    back: () => router.back(),
    confirm: askConfirm,
    report: msg => { report(msg); setPhase('acting') },
    aborted: () => abortRef.current || !onRef.current,
    screenName: path => allScreens.find(s => s.p === path.split('?')[0])?.n ?? null,
    applySetting,
  }), [askConfirm, applySetting, router])

  /** A run that did not finish, as the panel line. */
  const notDone = useCallback((outcome: Exclude<RunOutcome, { status: 'done' }>): PartResult => {
    const tt = tRef.current
    switch (outcome.status) {
      case 'cancelled': return { ok: false, text: tt('voice.cancelled'), tone: 'info' }
      case 'aborted':   return { ok: false, text: tt('voice.stopped'), tone: 'info' }
      case 'blocked':   return { ok: false, text: outcome.message, tone: 'warn' }
      case 'failed':    return { ok: false, text: outcome.message, tone: 'error' }
    }
  }, [])

  /**
   * Go where a follow-up points ("vamos ahí", the answer chip): open the
   * screen through the executor (a navigate runs at once), then bring the
   * subject's row into view. When the row never shows up, the panel says so
   * — it never claims to show what it could not find.
   */
  const followTarget = useCallback(async (
    target: FollowUpTarget, allScreens: UiScreen[], progress: (msg: string) => void,
  ): Promise<PartResult> => {
    const tt = tRef.current
    const quiet: PartResult = { ok: false, text: '', tone: 'info', silent: true }
    setPhase('acting')
    const outcome = await runSteps([{ op: 'navigate', path: target.path }], scanUi(), execDeps(allScreens, progress))
    if (!onRef.current) return quiet
    if (outcome.status !== 'done') return notDone(outcome)
    const screen = allScreens.find(s => s.p === target.path.split('?')[0])?.n ?? target.label
    if (!target.focus) return { ok: true, text: tt('voice.doing_navigate', { screen }), tone: 'info' }
    progress(tt('voice.followup_looking', { name: target.focus }))
    const found = await focusSubject(target.focus, () => abortRef.current || !onRef.current)
    if (!onRef.current) return quiet
    if (abortRef.current) return { ok: false, text: tt('voice.stopped'), tone: 'info' }
    return found
      ? { ok: true, text: tt('voice.followup_found', { screen, name: target.focus }), tone: 'info' }
      : { ok: true, text: tt('voice.followup_not_found', { screen, name: target.focus }), tone: 'warn' }
  }, [execDeps, notDone])

  // ── One command ────────────────────────────────────────────────────────────

  /**
   * One command — or one part of a chained one — against the screen as it is
   * NOW (scanned here, after whatever the previous part did). Shows progress
   * through `progress`; the outcome is returned, not shown, so a chain can
   * say what was and was not done. `vlang`/`allScreens` are those of the
   * sentence as it was SAID: a part that switches the language must not make
   * the rest of it unreadable.
   */
  const execute = useCallback(async (
    utterance: string, vlang: VoiceLang, allScreens: UiScreen[], progress: (msg: string) => void,
  ): Promise<PartResult> => {
    const tt = tRef.current
    const quiet: PartResult = { ok: false, text: '', tone: 'info', silent: true }
    // ask() shows the answer (or why there is none) itself.
    const answered = (ok: boolean): PartResult => ok
      ? { ok, text: tt('voice.chain_answered'), tone: 'info', shown: true }
      : { ok, text: tt('voice.ask_failed'), tone: 'warn', shown: true }
    const snap: ScanSnapshot = scanUi()
    const startPath = window.location.pathname
    const local = resolveLocally(utterance, vlang, snap.elements, allScreens)

    if (local?.hush) { hush(); return { ok: true, text: '', tone: 'info', silent: true } }
    // A request for information: answered out loud, no /voice/resolve call.
    if (local?.question) {
      return answered(await ask(utterance, snap.elements))
    }

    // "vamos ahí", "muéstramelo": where the last answer or subject points, with
    // no model. "dale, vamos" with the app's ConfirmDialog open is a yes to it
    // (below); with nothing to point at, ask where instead of guessing.
    const dialogOpen = !!document.querySelector('[data-confirm-dialog="accept"]')
    if (local?.followUp && !(local.answer && dialogOpen)) {
      const target = memory().target(allScreens)
      if (!target) return { ok: false, text: tt('voice.followup_nothing'), tone: 'info' }
      return followTarget(target, allScreens, progress)
    }

    if (local?.answer) {
      // A yes/no answers the app's own ConfirmDialog when one is open — the
      // dialog IS the confirmation step, so "no" presses Cancel and "sí"
      // presses its confirm button. Except a DANGER dialog: voice never
      // confirms an irreversible action; the user presses it by hand.
      const accept = document.querySelector<HTMLElement>('[data-confirm-dialog="accept"]')
      const cancel = document.querySelector<HTMLElement>('[data-confirm-dialog="cancel"]')
      if (accept && local.answer === 'no' && cancel) {
        cancel.click()
        return { ok: false, text: tt('voice.cancelled'), tone: 'info' }
      }
      if (accept && local.answer === 'yes') {
        const name = (accept.getAttribute('aria-label') || accept.innerText || '').trim()
        if (isDangerConfirm(accept)) {
          accept.classList.add('voice-highlight')
          setTimeout(() => accept.classList.remove('voice-highlight'), 1200)
          return { ok: false, text: tt('voice.blocked_danger', { name }), tone: 'warn' }
        }
        accept.click()
        return { ok: true, text: tt('voice.doing_click', { name }), tone: 'info' }
      }
      // A yes/no with nothing open is not a command.
      return { ok: false, text: tt('voice.nothing_to_confirm'), tone: 'info' }
    }

    const allRefs = new Set(snap.elements.map(e => e.r))
    const allPaths = new Set(allScreens.map(s => s.p))
    let steps: VoiceStep[] | null = null
    let replyText: string | null = null
    let rest: string | undefined

    if (local && local.confidence >= LOCAL_CONFIDENCE && local.steps.length) {
      steps = validSteps(local.steps, allRefs, allPaths)
    }

    if (!steps) {
      const elements: UiElement[] = rankForLlm(utterance, snap.elements, MAX_LLM_ELEMENTS).slice(0, MAX_LLM_ELEMENTS)
      // What was just said or shown, so the model can resolve "eso", "ahí",
      // "el otro proveedor" — only when there is something to point at.
      const context = memory().context()
      const req: VoiceResolveRequest = {
        utterance: utterance.slice(0, MAX_UTTERANCE_CHARS),
        lang: vlang,
        path: window.location.pathname,
        elements,
        screens: allScreens.slice(0, MAX_LLM_SCREENS),
        ...(context ? { context } : {}),
      }
      const key = cacheKey(req)
      let answer = llmCache.get(key)
      // Simple commands were tried locally above; past the day's ceiling the
      // rest is explained, not sent to be refused again.
      if (!answer && stillLimited(aiLimit, Date.now())) {
        return { ok: false, text: limitText(aiLimit, 'simple', tt), tone: 'warn' }
      }
      if (!answer) {
        setPhase('thinking')
        progress(tt('voice.thinking'))
        try {
          const res = await resolveVoice(req)
          const ok = validSteps(res?.steps, new Set(elements.map(e => e.r)), new Set(req.screens.map(s => s.p)))
          answer = res?.intent === 'question'
            ? { steps: [], reply: null, understood: true, question: true }
            : ok
              ? {
                steps: ok, reply: typeof res.reply === 'string' ? res.reply.slice(0, 300) : null,
                understood: !!res.understood,
                // Only with something to run first: a bare `rest` would just
                // ask the same thing again on the same screen.
                ...(ok.length ? { rest: validRest(res.rest, utterance) } : {}),
              }
              : { steps: [], reply: null, understood: false }
          if (llmCache.size >= LLM_CACHE_MAX) llmCache.delete(llmCache.keys().next().value as string)
          llmCache.set(key, answer)
        } catch (e) {
          const lim = isApiError(e) ? readVoiceLimit(e, 'ai', Date.now()) : null
          if (lim) aiLimit = lim
          if (abortRef.current || !onRef.current) return quiet
          if (lim) return { ok: false, text: limitText(lim, 'simple', tt), tone: 'warn' }
          if (isApiError(e) && e.code === 'voice_llm_unavailable') return { ok: false, text: tt('voice.llm_unavailable'), tone: 'warn' }
          if (isApiError(e) && (e.status === 429 || e.code === 'rate_limited')) return { ok: false, text: tt('voice.rate_limited'), tone: 'warn' }
          return { ok: false, text: tt('voice.resolve_failed'), tone: 'error' }
        }
      }
      if (abortRef.current || !onRef.current) return quiet
      if (answer.question) {
        return answered(await ask(utterance, snap.elements))
      }
      if (!answer.understood || answer.steps.length === 0) {
        return { ok: false, text: answer.reply || tt('voice.not_understood'), tone: 'warn' }
      }
      steps = answer.steps
      replyText = answer.reply
      rest = answer.rest
    }

    setPhase('acting')
    if (replyText) progress(replyText)
    let lastReport: string | null = replyText
    const outcome = await runSteps(steps, snap, execDeps(allScreens, msg => { lastReport = msg; progress(msg) }))
    if (!onRef.current) return quiet
    if (outcome.status !== 'done') return notDone(outcome)
    // What the command named (a screen it opened, the supplier row it acted
    // on, a code it said) is what the next "vamos ahí" points at.
    memory().noteCommand(utterance, steps, snap.elements, startPath)
    // A step that changed the language reported in the new one: keep that
    // line rather than the model's sentence in the old one.
    return { ok: true, text: (steps.some(st => st.op === 'setting') ? lastReport : replyText) || lastReport || tt('voice.done'), tone: 'info', rest }
  }, [ask, hush, execDeps, notDone, followTarget])

  /**
   * A whole utterance: split into its consecutive commands (one, usually),
   * each run on the screen the previous one left. A model's `rest` joins the
   * queue right after the part that produced it. The first part that does
   * not succeed stops the rest, and the panel says what was done and what
   * was not.
   */
  const runSentence = useCallback(async (utterance: string) => {
    const vlang = langRef.current
    const allScreens = screensRef.current
    const queue = splitCommand(utterance, vlang)
    const done: string[] = []
    const numbered = (total: number) => done.map((m, i) => `${i + 1}/${total} ${m}`)
    let runs = 0
    while (queue.length) {
      if (!onRef.current) return
      const part = queue.shift() as string
      runs += 1
      const total = () => done.length + 1 + queue.length
      const chained = () => total() > 1
      const progress = (msg: string) => {
        const n = total()
        setStatus(n > 1 ? [...numbered(n), `${done.length + 1}/${n} ${msg}`].join(' · ') : msg)
      }
      const r = await execute(part, vlang, allScreens, progress)
      if (!onRef.current) return
      setStatus(null)
      // A rest that presses several buttons ("pulsa «Nueva fuente de datos» y
      // luego pulsa «Base de datos»") is cut like a spoken chain: each press
      // runs on the screen the previous one left, most with no model at all.
      if (r.ok && r.rest) queue.unshift(...splitCommand(r.rest, vlang))
      if (!r.ok) {
        if (!chained() && !done.length) { if (!r.silent && !r.shown) showReply(r.text, r.tone); return }
        const n = total()
        const tt = tRef.current
        const reason = r.silent ? tt('voice.stopped') : r.text
        const left = queue.map(q => tt('voice.chain_part', { text: q })).join(', ')
        showReply([
          ...(done.length ? [numbered(n).join(' · ')] : []),
          tt('voice.chain_stopped', { step: done.length + 1, total: n, reason }),
          ...(left ? [tt('voice.chain_skipped', { left })] : []),
        ].join(' '), r.silent ? 'info' : r.tone)
        return
      }
      if (!r.silent) done.push(r.text)
      if (queue.length && runs >= MAX_CHAIN_RUNS) {
        const tt = tRef.current
        const left = queue.map(q => tt('voice.chain_part', { text: q })).join(', ')
        showReply([
          numbered(done.length + queue.length).join(' · '),
          tt('voice.chain_too_long', { n: runs }),
          tt('voice.chain_skipped', { left }),
        ].join(' '), 'warn')
        return
      }
      if (!queue.length) {
        // One command: its line, as before. A chain: every step, numbered.
        // An answer already on the panel stays there.
        if (r.shown) return
        if (done.length > 1) showReply(numbered(done.length).join(' · '))
        else if (done.length === 1) showReply(done[0])
        return
      }
      if (abortRef.current) {
        const tt = tRef.current
        const n = total()
        const left = queue.map(q => tt('voice.chain_part', { text: q })).join(', ')
        showReply([
          numbered(n).join(' · '),
          tt('voice.chain_stopped', { step: done.length + 1, total: n, reason: tt('voice.stopped') }),
          tt('voice.chain_skipped', { left }),
        ].join(' '))
        return
      }
    }
  }, [execute, showReply])

  const runCommand = useCallback(async (utterance: string) => {
    // A new command silences whatever was still being said.
    hush()
    busyRef.current = true
    abortRef.current = false
    try {
      await runSentence(utterance)
    } catch {
      if (onRef.current) showReply(tRef.current('voice.resolve_failed'), 'error')
    } finally {
      busyRef.current = false
      if (onRef.current) setPhase(hiddenRef.current ? 'paused' : 'listening')
      // The idle countdown starts after the command finished, not while a
      // screen was loading: the next command still needs no wake word.
      if (onRef.current && gateRef.current?.isOpen(Date.now())) {
        gateRef.current.open(Date.now())
        armWindowTimer()
      }
      const next = queuedRef.current
      queuedRef.current = null
      if (next && onRef.current) void runCommand(next)
    }
  }, [runSentence, hush, showReply, armWindowTimer])

  handleFinalRef.current = (raw: string, duringSpeech: boolean) => {
    const text = raw.trim()
    if (!text || !onRef.current) return
    if (duringSpeech) {
      // Only a hush or a stop, with or without the wake word ("stock,
      // cállate"). Never a wake: the app's own answer may say "stock".
      const body = matchWakeWord(text).rest || text
      const heardWhileSpeaking = resolveLocally(body, langRef.current, [], [])
      if (heardWhileSpeaking?.hush) hush()
      else if (heardWhileSpeaking?.stop) turnOff(tRef.current('voice.turned_off'))
      return
    }
    const n = normUtterance(text)
    const now = Date.now()
    if (n === lastFinal.current.text && now - lastFinal.current.at < DUPLICATE_WINDOW_MS) return
    lastFinal.current = { text: n, at: now }

    // The wake word and the command window (lib/voice/wake.ts): what is not
    // addressed to the app is dropped here, before any scan, model or clip.
    const gate = gateRef.current
    if (!gate) return
    const wasOpen = gate.isOpen(now)
    const classify = (s: string): QuickKind => {
      const r = resolveLocally(s, langRef.current, [], [])
      return r?.stop ? 'stop' : r?.hush ? 'hush' : r?.answer ?? null
    }
    const decision = gate.decide(text, {
      now,
      pendingConfirm: pendingRef.current !== null,
      dialogOpen: !!document.querySelector('[data-confirm-dialog="accept"]'),
      speaking: speakingRef.current,
      lang: langRef.current,
    }, classify)
    if (decision.kind === 'ignore') {
      // Said without the wake word: nothing runs, but the user sees what was
      // heard and how to address the app (owner, 2026-11-10: "no refleja
      // cuando le digo stock" — a recogniser that wrote "Estok" or "Stop"
      // looked like an app that was not listening at all).
      setHeard(text)
      showReply(tRef.current('voice.ignored_no_wake'), 'info')
      return
    }
    if (decision.kind === 'stop') { turnOff(tRef.current('voice.turned_off')); return }
    if (decision.kind === 'open') { setHeard(text); openWindow(); return }
    // A command keeps the listening session open (the gate renewed it): a
    // wake word that carried its command ("stock, ve a pedidos") opens it,
    // a command inside it pushes its deadline out.
    if (!wasOpen) openWindow()
    else armWindowTimer()
    const command = decision.text
    setHeard(command)

    // Only yes/no/stop are read here; scanning for a real command waits until
    // it is that command's turn (the screen may change before then).
    const quick = resolveLocally(command, langRef.current, [], screensRef.current)
    if (quick?.stop) { turnOff(tRef.current('voice.turned_off')); return }
    // "Cállate": stop talking, nothing else — a pending "Voy a: …" stays.
    if (quick?.hush) { hush(); return }

    if (pendingRef.current) {
      if (quick?.answer === 'yes') { settlePending(true); return }
      // Anything other than yes discards the proposal (assistant-actions.md).
      settlePending(false)
      if (quick?.answer !== 'no') queuedRef.current = command
      return
    }
    if (busyRef.current) {
      if (quick?.answer === 'no') { abortRef.current = true; return }
      queuedRef.current = command
      setStatus(tRef.current('voice.busy'))
      return
    }
    void runCommand(command)
  }

  const setAnswersMuted = useCallback((muted: boolean) => {
    mutedRef.current = muted
    setAnswersMutedState(muted)
    if (muted) hush()
    try { localStorage.setItem(ANSWERS_MUTED_KEY, muted ? '1' : '0') } catch { /* per-viewer nicety only */ }
  }, [hush])

  const dismissNotice = useCallback(() => setNotice(null), [])

  /** The answer chip: the last answer's link, run like "vamos ahí" — through
   *  the same busy guard, so it never races a command in progress. */
  const openLink = useCallback(() => {
    if (!onRef.current || busyRef.current) return
    const allScreens = screensRef.current
    const target = memory().linkTarget(allScreens)
    if (!target) return
    hush()
    busyRef.current = true
    abortRef.current = false
    void (async () => {
      try {
        const r = await followTarget(target, allScreens, msg => setStatus(msg))
        if (!onRef.current) return
        setStatus(null)
        if (!r.silent) showReply(r.text, r.tone)
      } catch {
        if (onRef.current) showReply(tRef.current('voice.resolve_failed'), 'error')
      } finally {
        busyRef.current = false
        if (onRef.current) setPhase(hiddenRef.current ? 'paused' : 'listening')
        const next = queuedRef.current
        queuedRef.current = null
        if (next && onRef.current) void runCommand(next)
      }
    })()
  }, [followTarget, hush, showReply, runCommand])

  const value = useMemo<VoiceContextValue>(() => ({
    supported, engine, hybrid, wakeAvailable, windowOpen,
    on, phase, interim, heard, status, reply, pending, notice, answersMuted, speaking, canSpeak,
    toggle, activate, setOn, confirmPending: settlePending, setAnswersMuted, stopSpeech: hush, dismissNotice,
    openLink,
  }), [supported, engine, hybrid, wakeAvailable, windowOpen,
    on, phase, interim, heard, status, reply, pending, notice, answersMuted, speaking, canSpeak,
    toggle, activate, setOn, settlePending, setAnswersMuted, hush, dismissNotice, openLink])

  return (
    <VoiceContext.Provider value={value}>
      {children}
      <VoiceOverlay />
    </VoiceContext.Provider>
  )
}
