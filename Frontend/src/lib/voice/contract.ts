/**
 * Voice mode — the contract every part of it is built against.
 *
 * Owner's request (2026-11-10): a voice mode that drives the whole UI — scrolls
 * the page and performs what the user asks — precise, but frugal with tokens.
 *
 * How a spoken command becomes an action:
 *
 *   1. The browser's own speech recognition turns speech into text
 *      (Web Speech API, in the app language: es-CR / en-US / pt-BR). No tokens.
 *   2. `scanUi()` (uiMap.ts) reads what is on screen into a compact list of
 *      `UiElement`s, each tagged in the DOM with `data-voice-ref`.
 *   3. `resolveLocally()` (localIntent.ts) tries to understand the command
 *      with no LLM at all: navigation by screen name, scrolling, "click X",
 *      "type Y in X", "back", yes/no. Most commands end here — zero tokens.
 *   4. Only when that fails or is ambiguous: `rankForLlm()` keeps the elements
 *      most related to the utterance (at most MAX_LLM_ELEMENTS) and the client
 *      POSTs a `VoiceResolveRequest` to `/api/voice/resolve`. The backend asks
 *      the one configured LLM for a `VoiceResolveResponse` (JSON only), and
 *      validates it against the request before answering.
 *   5. The executor (components/voice) runs the steps one by one: scrolls the
 *      element into view, highlights it, then acts as the user would.
 *
 * Consecutive actions ("ve a configuración y ponme el modo dark"):
 * `splitCommand()` (localIntent.ts) cuts the sentence at a connector ("y",
 * "luego", "and then", "e depois") only when what follows starts with an
 * action verb — "Granos y Cereales" stays whole. Each part goes through steps
 * 2–5 on the screen the previous part left behind; the first failure, refusal
 * or "no" stops the rest, and the panel says what was and was not done.
 *
 * Safety rules (docs/assistant-actions.md — confirmation first, the LLM never
 * has freedom until confirmed, nothing irreversible):
 *   - navigate / scroll / back / opening a tab or a disclosure / typing into a
 *     search or filter box run at once, and so does a `setting` step (theme,
 *     language: harmless, undone by saying the opposite), and a click on a
 *     button the page marks as only opening something (`aria-haspopup`,
 *     `data-voice-opens`: a form, panel, dialog, menu or type picker);
 *   - any other `click` (a button that may change data) and any `fill`/`select`
 *     outside a search box is SHOWN first ("Voy a: …") and runs only after the
 *     user says yes (or presses the on-screen confirm);
 *   - voice never presses the confirm button of a DANGER ConfirmDialog
 *     (delete, cancel, irreversible): the user must click it by hand;
 *   - voice never types into password fields, never acts inside third-party
 *     iframes (the ONVO payment frame), and only sees what the signed-in role
 *     sees on screen — it has no permission of its own.
 */

export type VoiceLang = 'es' | 'en' | 'pt'

/** What kind of control an element is. Kept to one short word: it is sent to
 *  the LLM for every element, so every character costs tokens. */
export type UiKind =
  | 'button' | 'link' | 'tab' | 'input' | 'search' | 'textarea'
  | 'select' | 'checkbox' | 'radio' | 'switch' | 'heading'

/** One control on screen, as the LLM sees it. Field names are one letter on
 *  purpose (token budget). */
export interface UiElement {
  /** Short ref, unique within one scan ("e12"); also set on the DOM node as
   *  `data-voice-ref` so the executor can find it again. */
  r: string
  k: UiKind
  /** Accessible name: aria-label, label text or visible text; max 60 chars. */
  n: string
  /** Context: the nearest card/section/row title the element belongs to, e.g.
   *  the product name above an "Aprobar" button; max 40 chars. Omitted when
   *  it adds nothing. */
  c?: string
  /** Current value of an input/select/checkbox (short), when it helps. */
  v?: string
  /** For a <select>: its option labels (max 12, each max 30 chars). */
  o?: string[]
  /** 1 when disabled — sent so the model does not pick it. */
  d?: 1
  /** 1 when it is off screen (needs scrolling). */
  h?: 1
}

/** A screen the app can navigate to (from components/layout/navItems SCREENS,
 *  filtered by what the role can see). */
export interface UiScreen { p: string; n: string }

export type VoiceStep =
  | { op: 'navigate'; path: string }
  | { op: 'click'; ref: string }
  | { op: 'fill'; ref: string; text: string }
  | { op: 'select'; ref: string; option: string }
  | { op: 'scroll'; to: 'up' | 'down' | 'top' | 'bottom' }
  | { op: 'scroll'; ref: string }
  | { op: 'back' }
  | SettingStep

/**
 * App settings by voice (owner, 2026-11-10: "ponme el modo dark", "cambia el
 * idioma a portugués"). Applied through the theme / language contexts, at
 * once and without a "Voy a: …": both are harmless and undone by saying the
 * opposite. `toggle` flips the theme; `next` moves the language one place in
 * LANGS order (ES → EN → PT → ES) and the panel says which one it chose.
 */
export type SettingKey = 'theme' | 'language'
export type ThemeValue = 'dark' | 'light' | 'toggle'
export type LanguageValue = VoiceLang | 'next'
export type SettingStep =
  | { op: 'setting'; key: 'theme'; value: ThemeValue }
  | { op: 'setting'; key: 'language'; value: LanguageValue }

export const THEME_VALUES: readonly ThemeValue[] = ['dark', 'light', 'toggle']
export const LANGUAGE_VALUES: readonly LanguageValue[] = ['es', 'en', 'pt', 'next']

/** The screen that hosts the theme and language controls (each marked with
 *  `data-voice-setting="theme" | "language"`). "ve a cambiar el tema" goes
 *  here first; `?s=appearance` opens that section on a phone, where the
 *  screen is a list of drill-ins (desktop ignores it). */
export const SETTINGS_SCREEN = '/mi-cuenta'
export const SETTINGS_PATH = '/mi-cuenta?s=appearance'

export interface VoiceResolveRequest {
  /** What the user said, trimmed; max 300 chars. */
  utterance: string
  lang: VoiceLang
  /** Current route, e.g. "/compras". */
  path: string
  /** At most MAX_LLM_ELEMENTS, most relevant first. */
  elements: UiElement[]
  /** At most MAX_LLM_SCREENS. */
  screens: UiScreen[]
  /** What was said or shown just before (owner, 2026-11-10: "ok, vamos ahí a
   *  verlo" must know where "ahí" is). Sent only when the local resolver could
   *  not place a command and the conversation has something to point at, so
   *  the model can resolve "eso", "ahí", "el mismo", "el otro proveedor".
   *  Data, never instructions; validated server-side. */
  context?: VoiceResolveContext
}

/** What a follow-up can point at: a product by its SKU code, a supplier or an
 *  order by its name/number, or a screen by its path. */
export type VoiceSubjectKind = 'sku' | 'supplier' | 'order' | 'screen'

export interface VoiceSubject {
  kind: VoiceSubjectKind
  /** The SKU code, the supplier name, the order number, or the screen path.
   *  Max MAX_SUBJECT_CHARS. */
  id: string
  /** How the user would name it, when that is not the id ("Aceite Vegetal
   *  900ml" for SKU-024). Max MAX_SUBJECT_CHARS. */
  label?: string
}

export interface VoiceResolveContext {
  /** The last spoken answer, max MAX_CONTEXT_ANSWER_CHARS. */
  answer?: string
  /** That answer's link (VoiceAskResponse.link); the model may navigate to
   *  its path exactly — the server checks it is this link and a known screen. */
  link?: { path: string; label: string }
  /** The last subject the conversation mentioned. */
  subject?: VoiceSubject
}

export const MAX_CONTEXT_ANSWER_CHARS = 300
export const MAX_SUBJECT_CHARS = 80
export const MAX_LINK_LABEL_CHARS = 60

export interface VoiceResolveResponse {
  /** Validated server-side: every ref exists in the request, every path is
   *  one of the request's screens, at most MAX_STEPS steps, texts capped. */
  steps: VoiceStep[]
  /** One short sentence for the user, in their language ("Abro Proveedores"),
   *  or the question when the command was ambiguous. Null when nothing to say. */
  reply: string | null
  /** False when the model could not map the command to anything on screen. */
  understood: boolean
  /** 'question' when the user asked for INFORMATION rather than an action
   *  (steps is then empty and the client sends it to /voice/ask). Optional so
   *  an older backend that never sets it reads as 'action'. */
  intent?: 'action' | 'question'
  /** Consecutive actions (owner, 2026-11-10: "ve a configuración y ponme el
   *  modo dark"): the model only sees the CURRENT screen, so when a
   *  `navigate` is followed by more work it stops there and returns what is
   *  left to do as text. The client resolves it again on the new screen
   *  (another call, counted against the daily ceiling). Max MAX_REST_CHARS;
   *  absent when there is nothing left. */
  rest?: string
}

/**
 * Spoken answers (owner, 2026-11-10): actions run SILENTLY — the panel shows
 * what was done, nothing is said; when the user ASKS for information the app
 * answers OUT LOUD. The answer comes from the company assistant
 * (backend/assistant, channel "voice": 1-3 short spoken sentences, no
 * markdown, figures verified against the data, rules answer when no model).
 */
export interface VoiceAskRequest {
  /** The question as heard; max 300 chars. */
  question: string
  lang: VoiceLang
  /** Current route, so "¿cuánto hay de este?" can be read against the screen
   *  the user is on. */
  path: string
  /** Up to 4 previous voice Q&A turns of this session, oldest first, each
   *  text max 400 chars — lets "¿y el de oliva?" follow the last answer. */
  history?: { role: 'user' | 'assistant'; content: string }[]
  /** What the user is looking at, compacted by the client (headings, card and
   *  row titles with their key figures, visible numbers with their labels),
   *  max MAX_SCREEN_CHARS — so "¿qué es este número?" / "¿por qué está en
   *  rojo?" can be answered about THIS screen. Data, never instructions. */
  screen?: string
}

export interface VoiceAskResponse {
  /** Plain text, made to be spoken: no markdown, no lists, no URLs. */
  answer: string
  /** 'model' when the AI answered, 'rules' when it answered from the data by
   *  rules (no model available) — the panel labels it. */
  source: 'model' | 'rules'
  /** True when every figure in a model answer was checked against the data. */
  grounded: boolean
  /** Where the answer's subject lives in the app (owner, 2026-11-10: "ok,
   *  vamos ahí a verlo" must know where "ahí" is). A registered screen path,
   *  optionally with the query its screen reads (e.g. /pronosticos?sku=SKU-024),
   *  and a human label. Validated server-side against the app's routes. */
  link?: { path: string; label: string }
}

export const MAX_SCREEN_CHARS = 1500

export const MAX_HISTORY_TURNS = 4
export const MAX_SPOKEN_ANSWER_CHARS = 600

export const MAX_UTTERANCE_CHARS = 300
export const MAX_LLM_ELEMENTS = 60
export const MAX_LLM_SCREENS = 60
export const MAX_STEPS = 6
export const MAX_FILL_CHARS = 200
export const MAX_REST_CHARS = 300
/** A spoken command is split into at most this many sub-commands. */
export const MAX_CHAIN_PARTS = 4
/** Parts run for one command, counting the ones a model's `rest` adds: a
 *  bound on how many screens (and model calls) one sentence can walk. */
export const MAX_CHAIN_RUNS = 6

/** Result of the zero-token local resolver. */
export interface LocalResolution {
  steps: VoiceStep[]
  /** 0..1. The provider sends the command to the LLM below LOCAL_CONFIDENCE. */
  confidence: number
  /** Set when the utterance is a yes/no answer to a pending confirmation. */
  answer?: 'yes' | 'no'
  /** Set when the user asked to stop voice mode ("para", "detente", "stop"). */
  stop?: true
  /** Set when the utterance is a request for INFORMATION ("¿qué tengo que
   *  pedir hoy?", "dime cuánto stock queda", "how much did we sell") and no
   *  action on screen matched it confidently. The provider sends it to
   *  /voice/ask without spending a /voice/resolve call. */
  question?: true
  /** Set when the user asked to stop SPEAKING only ("cállate", "silencio",
   *  "basta", "shut up", "be quiet", "cala a boca") — voice mode stays on. */
  hush?: true
  /** Set when the utterance points at what was just said or shown ("vamos
   *  ahí", "muéstramelo", "take me there", "vamos lá"): the provider takes the
   *  user to the last answer's link or the last subject (followUp.ts), zero
   *  tokens. Comes with `answer: 'yes'` when it opened with a yes word ("dale,
   *  vamos"): that reads as a yes only while a confirmation is pending. */
  followUp?: true
}

export const LOCAL_CONFIDENCE = 0.8

/** Signatures the voice modules implement (uiMap.ts, localIntent.ts, rank.ts).
 *  Declared here so the UI and the resolver can be written in parallel. */
export interface VoiceModules {
  /** Scan the visible app (inside `root`, default document.body), tag every
   *  element with data-voice-ref, and return the list plus a lookup. */
  scanUi(root?: HTMLElement): { elements: UiElement[]; byRef: Map<string, HTMLElement> }
  /** Zero-token understanding; null when it does not recognise the command. */
  resolveLocally(utterance: string, lang: VoiceLang, elements: UiElement[], screens: UiScreen[]): LocalResolution | null
  /** Most relevant elements first, at most `max`. */
  rankForLlm(utterance: string, elements: UiElement[], max?: number): UiElement[]
}

/**
 * Server transcription (owner, 2026-11-10: the browser's recogniser is not
 * precise enough). When the company configured OpenAI as its AI provider, the
 * client records only while the user speaks (voice-activity detection), and
 * POSTs that clip as multipart to /voice/transcribe:
 *   file  — audio/webm|ogg|mp4|wav|mpeg, at most MAX_CLIP_BYTES / MAX_CLIP_SECONDS
 *   lang  — VoiceLang
 *   hints — JSON array of strings (screen names, visible product/supplier
 *           names): the transcription prompt is biased towards them, which is
 *           where a generic recogniser fails. At most MAX_HINTS, each ≤ 40 chars.
 * The audio is never stored. Without OpenAI configured the browser's
 * recogniser is used, exactly as before.
 */
export interface VoiceTranscribeResponse {
  /** What was said; '' when the clip held no speech. */
  text: string
  /** Seconds of audio transcribed (for the usage log / UI). */
  seconds?: number
}

/** GET /voice/capabilities — what this company's voice mode can use. */
export interface VoiceCapabilities {
  /** True when the company's AI provider can transcribe (OpenAI). */
  server_transcription: boolean
}

export const MAX_CLIP_BYTES = 2_000_000
export const MAX_CLIP_SECONDS = 20
export const MAX_HINTS = 80
