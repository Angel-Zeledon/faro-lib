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
import { isApiError, resolveVoice } from '@/lib/api'
import { SCREENS, canSee } from '@/components/layout/navItems'
import {
  LOCAL_CONFIDENCE, MAX_FILL_CHARS, MAX_LLM_ELEMENTS, MAX_LLM_SCREENS, MAX_STEPS,
  MAX_UTTERANCE_CHARS,
  type UiElement, type UiScreen, type VoiceLang, type VoiceResolveRequest, type VoiceStep,
} from '@/lib/voice/contract'
import { scanUi, isDangerConfirm } from '@/lib/voice/uiMap'
import { resolveLocally } from '@/lib/voice/localIntent'
import { rankForLlm } from '@/lib/voice/rank'
import { runSteps, type ScanSnapshot } from './executor'
import {
  SPEECH_LOCALE, createRecognition, speak, speechSupported, stopSpeaking, synthesisSupported,
  type Recognition,
} from './speech'
import VoiceOverlay from './VoiceOverlay'

export type VoicePhase = 'off' | 'listening' | 'thinking' | 'acting' | 'confirming' | 'paused'
export type VoiceTone = 'info' | 'warn' | 'error'

export interface VoiceContextValue {
  /** The browser can recognise speech (Chrome / Edge / Safari). */
  supported: boolean
  on: boolean
  phase: VoicePhase
  /** What is being heard right now (interim result). */
  interim: string
  /** The last complete utterance. */
  heard: string
  /** What it understood / is doing. */
  status: string | null
  /** The last reply or outcome, and how loud to make it. */
  reply: { text: string; tone: VoiceTone } | null
  /** "Voy a: …" waiting for a yes. */
  pending: string | null
  /** Shown even with voice mode off: unsupported browser, mic refused, … */
  notice: string | null
  speakReplies: boolean
  canSpeak: boolean
  toggle: () => void
  setOn: (on: boolean) => void
  confirmPending: (ok: boolean) => void
  setSpeakReplies: (on: boolean) => void
  dismissNotice: () => void
}

const noop = () => {}
const VoiceContext = createContext<VoiceContextValue>({
  supported: false, on: false, phase: 'off', interim: '', heard: '', status: null, reply: null,
  pending: null, notice: null, speakReplies: false, canSpeak: false,
  toggle: noop, setOn: noop, confirmPending: noop, setSpeakReplies: noop, dismissNotice: noop,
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
const SPEAK_PREF_KEY = 'stockai_voice_speak'
const TOKEN_KEY = 'fp_access_token'

// ── LLM answers, cached for the page's life ──────────────────────────────────
// Keyed by route + normalised utterance + a signature of the element names
// sent. The same command on the same screen never costs tokens twice.

const llmCache = new Map<string, { steps: VoiceStep[]; reply: string | null; understood: boolean }>()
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

function readSpeakPref(): boolean {
  try { return localStorage.getItem(SPEAK_PREF_KEY) === '1' } catch { return false }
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
  const [reply, setReply] = useState<{ text: string; tone: VoiceTone } | null>(null)
  const [pending, setPending] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [speakReplies, setSpeakRepliesState] = useState(false)

  // Mirrors for the recognition callbacks, which outlive any one render.
  const onRef = useRef(false)
  const langRef = useRef<VoiceLang>(lang)
  const tRef = useRef(t)
  const speakRef = useRef(false)
  const recRef = useRef<Recognition | null>(null)
  const hiddenRef = useRef(false)
  const hiddenTimer = useRef<ReturnType<typeof setTimeout> | null>(null)
  const restarts = useRef<number[]>([])
  const networkErrors = useRef(0)
  const busyRef = useRef(false)
  const abortRef = useRef(false)
  const queuedRef = useRef<string | null>(null)
  const lastFinal = useRef<{ text: string; at: number }>({ text: '', at: 0 })
  const speakingRef = useRef(false)
  const pendingRef = useRef<{ resolve: (ok: boolean) => void; timer: ReturnType<typeof setTimeout> } | null>(null)
  const screensRef = useRef<UiScreen[]>([])

  langRef.current = lang
  tRef.current = t

  useEffect(() => {
    setSupported(speechSupported())
    setCanSpeak(synthesisSupported())
    setSpeakRepliesState(readSpeakPref())
  }, [])
  useEffect(() => { speakRef.current = speakReplies }, [speakReplies])

  // The screens this user can see, by name in their language (sent to the LLM
  // and used by the local resolver). Role + tenant facts, as the nav draws them.
  const screens = useMemo<UiScreen[]>(() => {
    const role = getUser()?.role
    return SCREENS.filter(s => canSee(s, role, facts)).map(s => ({ p: s.href, n: t(s.labelKey) }))
  }, [facts, t])
  screensRef.current = screens

  // ── Saying things ──────────────────────────────────────────────────────────

  const say = useCallback(async (text: string | null) => {
    if (!text || !speakRef.current) return
    speakingRef.current = true
    try { await speak(text, langRef.current) }
    finally {
      // A short tail: the recogniser delivers the end of our own voice late.
      setTimeout(() => { speakingRef.current = false }, 400)
    }
  }, [])

  const showReply = useCallback((text: string, tone: VoiceTone = 'info', spoken = true) => {
    setReply({ text, tone })
    if (spoken) void say(text)
  }, [say])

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
    void say(tRef.current('voice.confirm_spoken', { action: description }))
  }), [say, settlePending, showReply])

  // The user moved to another screen by hand: whatever was proposed was about
  // the one they left.
  useEffect(() => { settlePending(false) }, [pathname, settlePending])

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
    setOnState(false)
    setPhase('off')
    setInterim('')
    abortRef.current = true
    queuedRef.current = null
    settlePending(false)
    stopRecognition()
    stopSpeaking()
    if (why) setNotice(why)
  }, [settlePending, stopRecognition])

  // Declared before startRecognition uses it; assigned below.
  const handleFinalRef = useRef<(text: string) => void>(noop)

  const startRecognition = useCallback(() => {
    if (!onRef.current || hiddenRef.current || recRef.current) return
    const rec = createRecognition()
    if (!rec) { turnOff(tRef.current('voice.unsupported')); return }
    rec.lang = SPEECH_LOCALE[langRef.current]
    rec.continuous = true
    rec.interimResults = true
    rec.maxAlternatives = 1

    rec.onresult = (e) => {
      if (speakingRef.current) return
      let partial = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i]
        const text = res[0]?.transcript ?? ''
        if (res.isFinal) {
          networkErrors.current = 0
          restarts.current = []
          setInterim('')
          handleFinalRef.current(text)
        } else {
          partial += text
        }
      }
      if (partial) setInterim(partial.trim())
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
        case 'network':
          networkErrors.current += 1
          if (networkErrors.current >= 2) turnOff(tt('voice.error_network'))
          else showReply(tt('voice.error_network'), 'warn', false)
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
  }, [showReply, turnOff])

  const setOn = useCallback((next: boolean) => {
    // Switched off by hand: nothing to explain, the button says it.
    if (!next) { turnOff(); return }
    if (!speechSupported()) { setNotice(tRef.current('voice.unsupported')); return }
    if (onRef.current) return
    onRef.current = true
    abortRef.current = false
    restarts.current = []
    networkErrors.current = 0
    setNotice(null)
    setReply(null)
    setStatus(null)
    setHeard('')
    setOnState(true)
    setPhase('listening')
    startRecognition()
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
      } else if (e.key === 'Escape' && pendingRef.current) {
        settlePending(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggle, settlePending])

  // ── One command ────────────────────────────────────────────────────────────

  const execute = useCallback(async (utterance: string) => {
    const tt = tRef.current
    const vlang = langRef.current
    const allScreens = screensRef.current
    const snap: ScanSnapshot = scanUi()
    const local = resolveLocally(utterance, vlang, snap.elements, allScreens)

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
          answer = ok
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
  }, [askConfirm, router, showReply])

  const runCommand = useCallback(async (utterance: string) => {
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
  }, [execute, showReply])

  handleFinalRef.current = (raw: string) => {
    const text = raw.trim()
    if (!text || !onRef.current) return
    const n = normUtterance(text)
    const now = Date.now()
    if (n === lastFinal.current.text && now - lastFinal.current.at < DUPLICATE_WINDOW_MS) return
    lastFinal.current = { text: n, at: now }
    setHeard(text)

    // Only yes/no/stop are read here; scanning for a real command waits until
    // it is that command's turn (the screen may change before then).
    const quick = resolveLocally(text, langRef.current, [], screensRef.current)
    if (quick?.stop) { turnOff(tRef.current('voice.turned_off')); return }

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

  const setSpeakReplies = useCallback((next: boolean) => {
    setSpeakRepliesState(next)
    if (!next) stopSpeaking()
    try { localStorage.setItem(SPEAK_PREF_KEY, next ? '1' : '0') } catch { /* per-viewer nicety only */ }
  }, [])

  const dismissNotice = useCallback(() => setNotice(null), [])

  const value = useMemo<VoiceContextValue>(() => ({
    supported, on, phase, interim, heard, status, reply, pending, notice, speakReplies, canSpeak,
    toggle, setOn, confirmPending: settlePending, setSpeakReplies, dismissNotice,
  }), [supported, on, phase, interim, heard, status, reply, pending, notice, speakReplies, canSpeak,
    toggle, setOn, settlePending, setSpeakReplies, dismissNotice])

  return (
    <VoiceContext.Provider value={value}>
      {children}
      <VoiceOverlay />
    </VoiceContext.Provider>
  )
}
