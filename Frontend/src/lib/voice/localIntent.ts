/**
 * Voice mode — zero-token understanding (step 3 of contract.ts).
 *
 * Most spoken commands are one of a handful of shapes — "ve a Proveedores",
 * "baja", "aprueba el aceite vegetal", "busca arroz", "sí" — and none of them
 * needs a model. This module recognises those shapes in es/en/pt and maps the
 * target onto what is on screen with the shared scorer. It returns a
 * confidence, and it deliberately returns a LOW one whenever two controls fit
 * about equally well (five "Aprobar" buttons and no product named): below
 * LOCAL_CONFIDENCE the provider asks the LLM, which can ask the user back.
 *
 * Never returns a disabled control: when the best fit is disabled the result
 * is either null or a low-confidence alternative, so the LLM can explain why.
 */
import {
  LOCAL_CONFIDENCE, MAX_CHAIN_PARTS, MAX_FILL_CHARS, MAX_UTTERANCE_CHARS, SETTINGS_PATH, SETTINGS_SCREEN,
  type LocalResolution, type SettingStep, type UiElement, type UiKind, type UiScreen, type VoiceLang,
  type VoiceStep,
} from './contract'
import { confidenceFrom, fold, phraseKey, scoreWords, tokenize, type Tok } from './scorer'
import { LANGUAGE_NAMES, VOCABULARY, type LangVocab } from './vocabulary'

// ── Compiled vocabulary ─────────────────────────────────────────────────────

type VerbKind =
  | 'navigate' | 'click' | 'scrollTo' | 'fill' | 'fillReverse' | 'search' | 'select' | 'setReverse'

interface Compiled {
  stop: Set<string>
  hush: Set<string>
  /** Question openers, longest first. */
  questionOpeners: string[][]
  /** "How/where do I…" openers (LangVocab.howTo / howToSelf), longest first. */
  howTo: string[][]
  howToSelf: string[][]
  /** LangVocab.seeVerbs, longest first. */
  seeVerbs: string[][]
  yes: Set<string>
  no: Set<string>
  preambles: string[][]
  trailers: string[][]
  back: Set<string>
  verbs: { kind: VerbKind; words: string[] }[]
  into: Set<string>
  with: Set<string>
  from: Set<string>
  to: Set<string>
  scroll: {
    verbs: Set<string>; fillers: Set<string>; up: Set<string>; down: Set<string>
    top: Set<string>; bottom: Set<string>; extreme: Set<string>
    impliedUp: Set<string>; impliedDown: Set<string>
  }
  kindHints: Map<string, UiKind>
  ordinals: Map<string, number>
  stopwords: Set<string>
  numbers: Record<string, number>
  /** Longest first. */
  connectors: string[][]
  /** Every phrase that can start a chained command, longest first. */
  starters: string[][]
  settings: {
    go: string[][]
    verbs: Set<string>; change: Set<string>; fillers: Set<string>
    themeNouns: Set<string>; modeWords: Set<string>
    dark: Set<string>; light: Set<string>; darkPaired: Set<string>; lightPaired: Set<string>
    languageNouns: Set<string>
  }
  followUp: {
    /** Longest first. */
    leads: string[][]
    yesLeads: Set<string>
    verbs: Set<string>; weakVerbs: Set<string>; pointers: Set<string>; fillers: Set<string>
    phrases: Set<string>
  }
}

const words = (p: string) => phraseKey(p).split(' ').filter(Boolean)
const keySet = (list: string[]) => new Set<string>(list.map(phraseKey))
const wordSet = (list: string[]): Set<string> => new Set<string>(list.flatMap(words))

function compile(v: LangVocab): Compiled {
  const numbers: Record<string, number> = {}
  for (const [k, n] of Object.entries(v.numbers)) numbers[fold(k)] = n
  const verbs: Compiled['verbs'] = []
  const addVerbs = (kind: VerbKind, list: string[]) => {
    for (const p of list) { const w = words(p); if (w.length) verbs.push({ kind, words: w }) }
  }
  addVerbs('scrollTo', v.scrollTo)
  addVerbs('click', v.click)
  addVerbs('fillReverse', v.fillReverse)
  addVerbs('fill', v.fill)
  addVerbs('search', v.search)
  addVerbs('select', v.select)
  addVerbs('setReverse', v.setReverse)
  addVerbs('navigate', v.navigate)
  // Longest phrase first; on equal length the insertion order above decides.
  verbs.sort((a, b) => b.words.length - a.words.length)
  const kindHints = new Map<string, UiKind>()
  for (const [kind, list] of Object.entries(v.kindHints) as [UiKind, string[]][]) {
    for (const w of list.flatMap(words)) kindHints.set(w, kind)
  }
  const ordinals = new Map<string, number>()
  for (const [k, n] of Object.entries(v.ordinals)) ordinals.set(fold(k), n)
  const byLength = (list: string[][]) => list.filter(w => w.length).sort((a, b) => b.length - a.length)
  const st = v.settings
  const starters = byLength([
    ...verbs.map(x => x.words),
    ...v.back.map(words),
    ...[...v.chainStarters, ...st.verbs, ...st.change, ...st.go].map(words),
  ])
  return {
    stop: keySet(v.stop), hush: keySet(v.hush), yes: keySet(v.yes), no: keySet(v.no),
    questionOpeners: v.questionOpeners.map(words).filter(w => w.length).sort((a, b) => b.length - a.length),
    howTo: byLength(v.howTo.map(words)),
    howToSelf: byLength(v.howToSelf.map(words)),
    seeVerbs: byLength(v.seeVerbs.map(words)),
    preambles: v.preambles.map(words).sort((a, b) => b.length - a.length),
    trailers: v.trailers.map(words).sort((a, b) => b.length - a.length),
    back: keySet(v.back),
    verbs,
    into: wordSet(v.into), with: wordSet(v.with), from: wordSet(v.from), to: wordSet(v.to),
    scroll: {
      verbs: wordSet(v.scroll.verbs), fillers: wordSet(v.scroll.fillers),
      up: wordSet(v.scroll.up), down: wordSet(v.scroll.down),
      top: wordSet(v.scroll.top), bottom: wordSet(v.scroll.bottom),
      extreme: wordSet(v.scroll.extreme),
      impliedUp: wordSet(v.scroll.impliedUp), impliedDown: wordSet(v.scroll.impliedDown),
    },
    kindHints, ordinals,
    stopwords: wordSet(v.stopwords),
    numbers,
    connectors: byLength(v.chainConnectors.map(words)),
    starters,
    settings: {
      go: byLength(st.go.map(words)),
      verbs: wordSet(st.verbs), change: wordSet(st.change), fillers: wordSet(st.fillers),
      themeNouns: wordSet(st.themeNouns), modeWords: wordSet(st.modeWords),
      dark: wordSet(st.dark), light: wordSet(st.light),
      darkPaired: wordSet(st.darkPaired), lightPaired: wordSet(st.lightPaired),
      languageNouns: wordSet(st.languageNouns),
    },
    followUp: {
      leads: byLength(v.followUp.leads.map(words)),
      yesLeads: keySet(v.followUp.yesLeads),
      verbs: wordSet(v.followUp.verbs), weakVerbs: wordSet(v.followUp.weakVerbs),
      pointers: wordSet(v.followUp.pointers), fillers: wordSet(v.followUp.fillers),
      phrases: keySet(v.followUp.phrases),
    },
  }
}

const compiledCache = new Map<VoiceLang, Compiled>()
function vocab(lang: VoiceLang): Compiled {
  let c = compiledCache.get(lang)
  if (!c) { c = compile(VOCABULARY[lang] ?? VOCABULARY.es); compiledCache.set(lang, c) }
  return c
}

/** Hush, stop and yes/no are matched in every language: someone running the
 *  app in Spanish who says "stop", "shut up" or "ok" means it. */
let answerSets: { hush: Set<string>; stop: Set<string>; yes: Set<string>; no: Set<string> } | null = null
function answers() {
  if (!answerSets) {
    const all = (['es', 'en', 'pt'] as VoiceLang[]).map(vocab)
    answerSets = {
      hush: new Set(all.flatMap(c => Array.from(c.hush))),
      stop: new Set(all.flatMap(c => Array.from(c.stop))),
      yes: new Set(all.flatMap(c => Array.from(c.yes))),
      no: new Set(all.flatMap(c => Array.from(c.no))),
    }
  }
  return answerSets
}

// ── Element and screen words ────────────────────────────────────────────────

/** Content words of a label: folded, numbers as digits, articles dropped
 *  (unless that would leave nothing, e.g. a button named "A"). */
export function contentWords(text: string, lang: VoiceLang): string[] {
  const c = vocab(lang)
  const all = tokenize(text, c.numbers).map(t => t.n)
  const kept = all.filter(w => !c.stopwords.has(w))
  return kept.length ? kept : all
}

interface Prepared {
  el: UiElement
  idx: number
  name: string[]
  ctx: string[]
  /** Folded full name, for "these two go to the same place" checks. */
  key: string
  options?: { label: string; words: string[] }[]
}

function prepare(elements: UiElement[], lang: VoiceLang): Prepared[] {
  return elements.map((el, idx) => ({
    el, idx,
    name: contentWords(el.n, lang),
    ctx: el.c ? contentWords(el.c, lang) : [],
    key: phraseKey(el.n),
    options: el.o?.map(label => ({ label, words: contentWords(label, lang) })),
  }))
}

interface PreparedScreen { s: UiScreen; idx: number; name: string[]; slug: string[]; key: string }

function prepareScreens(screens: UiScreen[], lang: VoiceLang): PreparedScreen[] {
  return screens.map((s, idx) => ({
    s, idx,
    name: contentWords(s.n, lang),
    slug: contentWords(s.p.replace(/[/_-]+/g, ' '), lang),
    key: phraseKey(s.n),
  }))
}

// ── Candidates and the ambiguity rule ───────────────────────────────────────

interface Cand {
  score: number
  step: VoiceStep
  /** Two candidates with the same `same` do the same thing (the screen
   *  "Proveedores" and the sidebar link "Proveedores"): never ambiguous. */
  same: string
  idx: number
  disabled: boolean
}

interface Target { words: string[]; hint?: UiKind; ordinal?: number }

const CLICKABLE: ReadonlySet<UiKind> = new Set<UiKind>(['button', 'link', 'tab', 'checkbox', 'radio', 'switch'])
const FIELDS: ReadonlySet<UiKind> = new Set<UiKind>(['input', 'search', 'textarea', 'select'])
const TEXT_FIELDS: ReadonlySet<UiKind> = new Set<UiKind>(['input', 'search', 'textarea'])

/** Below this a candidate is not a match at all. */
const MIN_SCORE = 0.4
/** A command with no verb ("proveedores", "aprobar") must fit better. */
const MIN_BARE_SCORE = 0.6

function hintFits(hint: UiKind, kind: UiKind): boolean {
  if (hint === kind) return true
  if (hint === 'input') return kind === 'search' || kind === 'textarea' || kind === 'select'
  if (hint === 'search') return kind === 'input'
  if (hint === 'checkbox') return kind === 'switch'
  return false
}

function scoreEl(p: Prepared, t: Target): number {
  let s = scoreWords(t.words, p.name, p.ctx)
  if (t.hint) s = hintFits(t.hint, p.el.k) ? s + 0.1 : s * 0.85
  return s
}

function scoreScreen(p: PreparedScreen, t: Target): number {
  const s = Math.max(scoreWords(t.words, p.name), scoreWords(t.words, p.slug))
  return t.hint && t.hint !== 'link' ? s * 0.85 : s
}

function elCand(p: Prepared, score: number, step: VoiceStep): Cand {
  const dest = p.el.k === 'link' ? `dest:${p.key}` : `el:${p.el.r}`
  return { score, step, same: dest, idx: p.idx, disabled: p.el.d === 1 }
}

function screenCand(p: PreparedScreen, score: number): Cand {
  // Screens sort after elements of equal score only by index; offset keeps
  // them from colliding with element indexes in the ordinal rule.
  return { score, step: { op: 'navigate', path: p.s.p }, same: `dest:${p.key}`, idx: 100000 + p.idx, disabled: false }
}

/**
 * Pick the winner. Confidence falls when the runner-up is close (see
 * confidenceFrom); an ordinal ("el segundo") picks among the near-tied group
 * in screen order instead.
 */
function pick(cands: Cand[], ordinal: number | undefined, min: number): { step: VoiceStep; confidence: number } | null {
  if (!cands.length) return null
  const sorted = [...cands].sort((a, b) => b.score - a.score || a.idx - b.idx)
  const enabled = sorted.filter(c => !c.disabled)
  const best = enabled[0]
  if (!best || best.score < min) return null

  if (ordinal !== undefined) {
    const group = enabled.filter(c => c.score >= best.score - 0.03).sort((a, b) => a.idx - b.idx)
    const chosen = ordinal < 0 ? group[group.length - 1] : group[ordinal - 1]
    if (!chosen) return { step: best.step, confidence: Math.min(0.4, best.score) }
    return { step: chosen.step, confidence: Math.min(1, chosen.score) }
  }

  const second = enabled.find(c => c !== best && c.same !== best.same)
  let confidence = confidenceFrom(best.score, second ? second.score : 0)
  // The control the user most likely meant is disabled: do not press the
  // next best thing with confidence — let the LLM say why it cannot.
  const top = sorted[0]
  if (top.disabled && top.score > best.score + 0.05) confidence = Math.min(confidence, 0.4)
  return { step: best.step, confidence }
}

// ── Utterance helpers ───────────────────────────────────────────────────────

function startsWith(toks: Tok[], phrase: string[], at = 0): boolean {
  if (toks.length - at < phrase.length) return false
  for (let i = 0; i < phrase.length; i++) if (toks[at + i].n !== phrase[i]) return false
  return true
}

function endsWith(toks: Tok[], phrase: string[]): boolean {
  return startsWith(toks, phrase, toks.length - phrase.length)
}

function stripEdges(toks: Tok[], c: Compiled): Tok[] {
  let out = toks
  for (let changed = true; changed && out.length;) {
    changed = false
    for (const p of c.preambles) {
      if (p.length < out.length && startsWith(out, p)) { out = out.slice(p.length); changed = true; break }
    }
  }
  for (let changed = true; changed && out.length;) {
    changed = false
    for (const p of c.trailers) {
      if (p.length < out.length && endsWith(out, p)) { out = out.slice(0, out.length - p.length); changed = true; break }
    }
  }
  return out
}

const keyOf = (toks: Tok[]) => toks.map(t => t.n).join(' ')

function toTarget(toks: Tok[], c: Compiled): Target {
  let hint: UiKind | undefined
  let ordinal: number | undefined
  const kept: string[] = []
  for (const t of toks) {
    const h = c.kindHints.get(t.n)
    if (h && toks.length > 1) { hint = hint ?? h; continue }
    const o = c.ordinals.get(t.n)
    if (o !== undefined && toks.length > 1) { ordinal = o; continue }
    if (c.stopwords.has(t.n)) continue
    kept.push(t.n)
  }
  return { words: kept, hint, ordinal }
}

/** The text to type: what the user said, as said (accents, case), except a
 *  number said in words, which is typed as digits. */
function spokenText(original: string, toks: Tok[]): string {
  if (!toks.length) return ''
  if (toks.length === 1 && toks[0].num !== undefined) return String(toks[0].num)
  return original.slice(toks[0].start, toks[toks.length - 1].end).trim().slice(0, MAX_FILL_CHARS)
}

function scrollDirection(toks: Tok[], c: Compiled): 'up' | 'down' | 'top' | 'bottom' | null {
  const s = c.scroll
  let dir: 'up' | 'down' | 'top' | 'bottom' | null = null
  let implied: 'up' | 'down' | null = null
  let extreme = false
  for (const { n } of toks) {
    if (s.top.has(n)) dir = 'top'
    else if (s.bottom.has(n)) dir = 'bottom'
    else if (s.up.has(n)) { if (dir !== 'top' && dir !== 'bottom') dir = 'up' }
    else if (s.down.has(n)) { if (dir !== 'top' && dir !== 'bottom') dir = 'down' }
    else if (s.verbs.has(n) || s.fillers.has(n) || s.extreme.has(n)) {
      if (s.impliedUp.has(n)) implied = 'up'
      else if (s.impliedDown.has(n)) implied = implied ?? 'down'
      if (s.extreme.has(n)) extreme = true
    } else return null
  }
  const d = dir ?? implied
  if (!d) return null
  if (extreme && d === 'up') return 'top'
  if (extreme && d === 'down') return 'bottom'
  return d
}

/**
 * Is this a request for INFORMATION? A "¿" or "?" the recogniser kept, or a
 * question opener ("cuánto", "dime", "how many") at the start — of the
 * utterance as said, of it without its preambles ("oye, ¿cuánto…"), or right
 * after a navigate verb ("muéstrame cuánto vendí"). Shape only: whether an
 * action on screen still wins is decided by the caller.
 */
function looksLikeQuestion(text: string, raw: Tok[], stripped: Tok[], c: Compiled): boolean {
  if (/[¿?]/.test(text)) return true
  const opensWith = (toks: Tok[], at = 0) => c.questionOpeners.some(o => startsWith(toks, o, at))
  // "Quiero que te conectes a Postgres", "quero que você conecte": once the
  // preamble is dropped, what is left starts with a bare "que" — the
  // conjunction that introduces what the user wants DONE, not the "qué" of a
  // question (folding strips the accent, so look at the text as said). It was
  // answered as a question and nothing ran (owner, 2026-11-11).
  const first = stripped[0]
  const conjunctionQue = stripped.length < raw.length && !!first && first.n === 'que'
    && text.slice(first.start, first.end).toLowerCase() === 'que'
  if (opensWith(raw) || (opensWith(stripped) && !conjunctionQue)) return true
  const verb = c.verbs.find(v => v.kind === 'navigate' && startsWith(stripped, v.words))
  return !!verb && opensWith(stripped, verb.words.length)
}

/**
 * "¿Cómo conecto mi base de datos?", "¿dónde invito a un usuario?", "how do I
 * create a supplier?": asked as a question, meant as an action (owner,
 * 2026-11-11 — go there and start it). A `howTo` opener counts on its own; a
 * `howToSelf` one ("cómo", "dónde") only before a first-person verb — a word
 * ending in "o" as SAID, so "¿dónde quedó mi pedido?" (an accented "ó") and
 * "¿cómo va el arroz?" stay questions.
 */
function asksHowTo(text: string, raw: Tok[], stripped: Tok[], c: Compiled): boolean {
  const at = (toks: Tok[]): boolean => {
    if (c.howTo.some(o => startsWith(toks, o) && toks.length > o.length)) return true
    for (const o of c.howToSelf) {
      if (!startsWith(toks, o) || toks.length <= o.length) continue
      const next = toks[o.length]
      const said = text.slice(next.start, next.end).toLowerCase()
      if (said.length >= 3 && said.endsWith('o')) return true
    }
    return false
  }
  return at(raw) || at(stripped)
}

/**
 * "Quiero ver cuánto ahorramos con las órdenes", "ver qué ha pasado en la
 * cuenta", "let me see what is late": a `seeVerbs` phrase followed by a
 * question opener wants the SCREEN that shows it opened (owner, 2026-11-13),
 * not the figure said aloud. "Muéstrame / dime cuánto vendí" are not see
 * verbs and stay questions.
 */
function asksToSee(raw: Tok[], stripped: Tok[], c: Compiled): boolean {
  const at = (toks: Tok[]): boolean => c.seeVerbs.some(v =>
    startsWith(toks, v) && c.questionOpeners.some(o => startsWith(toks, o, v.length)))
  return at(raw) || at(stripped)
}

// ── Intent handlers ─────────────────────────────────────────────────────────

interface Ctx {
  utterance: string
  c: Compiled
  els: Prepared[]
  screens: PreparedScreen[]
}

function resolveNavigate(t: Target, x: Ctx): ReturnType<typeof pick> {
  const cands: Cand[] = []
  for (const p of x.screens) cands.push(screenCand(p, scoreScreen(p, t) + (t.hint ? 0 : 0.08)))
  for (const p of x.els) {
    const k = p.el.k
    if (k === 'heading') cands.push(elCand(p, scoreEl(p, t) * 0.95, { op: 'scroll', ref: p.el.r }))
    else if (k === 'link' || k === 'tab') cands.push(elCand(p, scoreEl(p, t), { op: 'click', ref: p.el.r }))
    else if (k === 'button') cands.push(elCand(p, scoreEl(p, t) * 0.9, { op: 'click', ref: p.el.r }))
    else if (CLICKABLE.has(k)) cands.push(elCand(p, scoreEl(p, t) * 0.8, { op: 'click', ref: p.el.r }))
  }
  return pick(cands, t.ordinal, MIN_SCORE)
}

function resolveClick(t: Target, x: Ctx): ReturnType<typeof pick> {
  const cands: Cand[] = []
  for (const p of x.els) {
    const k = p.el.k
    if (CLICKABLE.has(k)) cands.push(elCand(p, scoreEl(p, t), { op: 'click', ref: p.el.r }))
    else if (FIELDS.has(k)) cands.push(elCand(p, scoreEl(p, t) * 0.8, { op: 'click', ref: p.el.r }))
  }
  for (const p of x.screens) cands.push(screenCand(p, scoreScreen(p, t) * 0.9))
  return pick(cands, t.ordinal, MIN_SCORE)
}

function resolveScrollTo(t: Target, x: Ctx): ReturnType<typeof pick> {
  const cands: Cand[] = x.els.map(p =>
    elCand(p, scoreEl(p, t) * (p.el.k === 'heading' ? 1 : 0.85), { op: 'scroll', ref: p.el.r }))
  return pick(cands, t.ordinal, MIN_SCORE)
}

function resolveBare(t: Target, x: Ctx): ReturnType<typeof pick> {
  const cands: Cand[] = []
  // A screen named outright beats the sidebar link with the same name: same
  // destination, but navigating does not depend on the link being drawn.
  for (const p of x.screens) cands.push(screenCand(p, scoreScreen(p, t) + 0.02))
  for (const p of x.els) {
    const k = p.el.k
    if (CLICKABLE.has(k)) cands.push(elCand(p, scoreEl(p, t), { op: 'click', ref: p.el.r }))
    else if (k === 'heading') cands.push(elCand(p, scoreEl(p, t) * 0.9, { op: 'scroll', ref: p.el.r }))
  }
  const r = pick(cands, t.ordinal, MIN_BARE_SCORE)
  return r && { step: r.step, confidence: r.confidence * 0.95 }
}

/** The search box to type into: the one on screen, else the first. */
function searchBox(x: Ctx): { p: Prepared; confidence: number } | null {
  const boxes = x.els.filter(p => p.el.k === 'search' && p.el.d !== 1)
  if (!boxes.length) return null
  const visible = boxes.filter(p => p.el.h !== 1)
  if (visible.length === 1) return { p: visible[0], confidence: 0.92 }
  if (visible.length > 1) return { p: visible[0], confidence: 0.7 }
  return { p: boxes[0], confidence: boxes.length === 1 ? 0.88 : 0.7 }
}

/** Best option of a select for the words said, with its own confidence. */
function matchOption(p: Prepared, words: string[]): { option: string; confidence: number; score: number } | null {
  if (!p.options?.length || !words.length) return null
  const scored = p.options
    .map(o => ({ o, s: scoreWords(words, o.words) }))
    .sort((a, b) => b.s - a.s)
  const best = scored[0]
  if (best.s < MIN_SCORE) return null
  const second = scored.find(e => e !== best && fold(e.o.label) !== fold(best.o.label))
  return { option: best.o.label, confidence: confidenceFrom(best.s, second ? second.s : 0), score: best.s }
}

/** Fields scored against the words that name one. */
function fieldCands(t: Target, x: Ctx, kinds: ReadonlySet<UiKind>): { p: Prepared; score: number }[] {
  return x.els
    .filter(p => kinds.has(p.el.k))
    .map(p => ({ p, score: scoreEl(p, t) }))
    .sort((a, b) => b.score - a.score || a.p.idx - b.p.idx)
}

function fieldPick(t: Target, x: Ctx, kinds: ReadonlySet<UiKind>): { p: Prepared; score: number; confidence: number } | null {
  const all = fieldCands(t, x, kinds)
  const enabled = all.filter(f => f.p.el.d !== 1)
  const best = enabled[0]
  if (!best || best.score < 0.55) return null
  const second = enabled[1]
  let confidence = confidenceFrom(best.score, second ? second.score : 0)
  if (all[0].p.el.d === 1 && all[0].score > best.score + 0.05) confidence = Math.min(confidence, 0.4)
  return { p: best.p, score: best.score, confidence }
}

/** Put `valueToks` into the field `field`: a select gets an option, anything
 *  else gets the spoken text. */
function intoField(field: { p: Prepared; confidence: number }, valueToks: Tok[], x: Ctx): LocalResolution | null {
  const ref = field.p.el.r
  if (field.p.el.k === 'select') {
    const opt = matchOption(field.p, toTarget(valueToks, x.c).words)
    if (!opt) return null
    return { steps: [{ op: 'select', ref, option: opt.option }], confidence: Math.min(field.confidence, opt.confidence) }
  }
  const text = spokenText(x.utterance, valueToks)
  if (!text) return null
  return { steps: [{ op: 'fill', ref, text }], confidence: field.confidence }
}

/** Every split of `toks` at a separator word, both sides non-empty. */
function splits(toks: Tok[], seps: Set<string>): { left: Tok[]; right: Tok[] }[] {
  const out: { left: Tok[]; right: Tok[] }[] = []
  for (let i = toks.length - 2; i >= 1; i--) {
    if (seps.has(toks[i].n)) out.push({ left: toks.slice(0, i), right: toks.slice(i + 1) })
  }
  return out
}

/**
 * "escribe X en Y" (valueFirst) or "llena Y con X" / "cambia Y a X"
 * (fieldFirst). Tries every split and keeps the one whose field side names a
 * field best; a select may also be named on the other side ("pon el periodo
 * en mensual").
 */
function resolveFieldValue(rest: Tok[], seps: Set<string>, valueFirst: boolean, x: Ctx): LocalResolution | null {
  let best: { res: LocalResolution; score: number } | null = null
  for (const { left, right } of splits(rest, seps)) {
    const [valueToks, fieldToks] = valueFirst ? [left, right] : [right, left]
    const field = fieldPick(toTarget(fieldToks, x.c), x, FIELDS)
    if (field) {
      const res = intoField(field, valueToks, x)
      if (res && (!best || field.score > best.score)) best = { res, score: field.score }
    }
    // The other orientation, for selects only: "pon el periodo en mensual".
    const sel = fieldPick(toTarget(valueToks, x.c), x, new Set<UiKind>(['select']))
    if (sel && (!best || sel.score > best.score + 0.05)) {
      const res = intoField(sel, fieldToks, x)
      if (res) best = { res, score: sel.score }
    }
  }
  return best?.res ?? null
}

function resolveFill(rest: Tok[], x: Ctx, isSearch: boolean): LocalResolution | null {
  const named = resolveFieldValue(rest, x.c.into, true, x)
  if (named) return named
  let value = rest
  if (isSearch) {
    // "busca el aceite" types "aceite": the article was not part of the query.
    while (value.length > 1 && x.c.stopwords.has(value[0].n)) value = value.slice(1)
  }
  const box = searchBox(x)
  if (box && isSearch) return intoField(box, value, x)
  // "escribe X" with no field named: the only text field on screen, if one.
  const fields = x.els.filter(p => TEXT_FIELDS.has(p.el.k) && p.el.d !== 1)
  if (fields.length === 1) return intoField({ p: fields[0], confidence: 0.85 }, value, x)
  if (box) return intoField({ p: box.p, confidence: Math.min(box.confidence, 0.6) }, value, x)
  return null
}

function resolveSelect(rest: Tok[], x: Ctx): LocalResolution | null {
  // "selecciona mensual en periodo"
  for (const { left, right } of splits(rest, x.c.from)) {
    const sel = fieldPick(toTarget(right, x.c), x, new Set<UiKind>(['select']))
    if (sel) {
      const res = intoField(sel, left, x)
      if (res) return res
    }
  }
  // "elige mensual": the option among every list on screen, or a control to
  // tick or open ("selecciona la pestaña aprobadas").
  const t = toTarget(rest, x.c)
  const cands: Cand[] = []
  for (const p of x.els) {
    if (p.el.k === 'select' && p.options) {
      for (const o of p.options) {
        // The list's own name counts as context: "elige la bodega norte".
        const s = scoreWords(t.words, o.words, p.name)
        cands.push({
          score: s, step: { op: 'select', ref: p.el.r, option: o.label },
          same: `opt:${p.el.r}:${fold(o.label)}`, idx: p.idx, disabled: p.el.d === 1,
        })
      }
    } else if (CLICKABLE.has(p.el.k)) {
      cands.push(elCand(p, scoreEl(p, t) * (p.el.k === 'button' || p.el.k === 'link' ? 0.85 : 1), { op: 'click', ref: p.el.r }))
    }
  }
  const r = pick(cands, t.ordinal, MIN_SCORE)
  return r && { steps: [r.step], confidence: r.confidence }
}

// ── App settings ────────────────────────────────────────────────────────────

/**
 * "ponme el modo oscuro", "cambia el idioma a portugués", "switch to Spanish",
 * "mude para inglês", "ve a cambiar el tema". Every word must belong to the
 * setting vocabulary (or be a stopword): a command that also names anything
 * else ("busca dark chocolate", "escribe inglés en notas") is not a setting.
 *
 * A value needs company to count: a theme value a theme/mode word or a verb
 * ("modo claro", "activa el oscuro"; "claro" alone is a yes), a language name
 * a language word or a verb ("pon la app en inglés"; "inglés" alone is not a
 * command). With no value, a CHANGE verb plus the setting's name flips the
 * theme or moves to the next language. A `go` opener ("ve a", "llévame a")
 * first opens the screen that hosts the control.
 */
function resolveSetting(toks: Tok[], c: Compiled, screens: UiScreen[]): LocalResolution | null {
  const st = c.settings
  const go = st.go.find(p => p.length < toks.length && startsWith(toks, p))
  const rest = go ? toks.slice(go.length) : toks
  let themeNoun = false, mode = false, langNoun = false, verb = false, change = false
  let dark = false, light = false, darkPaired = false, lightPaired = false
  let target: VoiceLang | null = null
  for (const { n } of rest) {
    const named = Object.prototype.hasOwnProperty.call(LANGUAGE_NAMES, n) ? LANGUAGE_NAMES[n] : undefined
    if (named) {
      if (target && target !== named) return null
      target = named
    } else if (st.themeNouns.has(n)) themeNoun = true
    else if (st.modeWords.has(n)) mode = true
    else if (st.languageNouns.has(n)) langNoun = true
    else if (st.dark.has(n)) dark = true
    else if (st.light.has(n)) light = true
    else if (st.darkPaired.has(n)) darkPaired = true
    else if (st.lightPaired.has(n)) lightPaired = true
    else if (st.change.has(n)) { change = true; verb = true }
    else if (st.verbs.has(n)) verb = true
    else if (!st.fillers.has(n) && !c.stopwords.has(n)) return null
  }
  const themeCtx = themeNoun || mode
  const wantsDark = dark || (darkPaired && themeCtx)
  const wantsLight = light || (lightPaired && themeCtx)
  if (wantsDark && wantsLight) return null
  const themeValue = wantsDark ? 'dark' : wantsLight ? 'light' : null
  // "modo oscuro en inglés": two settings in one breath, not one of them.
  if (target && themeValue) return null

  let step: SettingStep | null = null
  if (target && (langNoun || verb || go)) step = { op: 'setting', key: 'language', value: target }
  else if (themeValue && (themeCtx || verb || go)) step = { op: 'setting', key: 'theme', value: themeValue }
  else if (!target && !themeValue && change) {
    if (themeNoun && !langNoun) step = { op: 'setting', key: 'theme', value: 'toggle' }
    else if (langNoun && !themeNoun) step = { op: 'setting', key: 'language', value: 'next' }
  }
  if (!step) return null
  const steps: VoiceStep[] = go && screens.some(s => s.p === SETTINGS_SCREEN)
    ? [{ op: 'navigate', path: SETTINGS_PATH }, step]
    : [step]
  return { steps, confidence: 0.95 }
}

// ── Conversational follow-ups ───────────────────────────────────────────────

/**
 * "ok, vamos ahí a verlo", "muéstramelo", "take me there", "abre isso": the
 * user points at what the app just said or showed. Word by word over the
 * whole utterance (vocabulary.ts `followUp`): leads are dropped from the
 * start, then every word must be a follow-up word, and there must be a verb
 * that stands alone ("vamos", "llévame") or a weak verb with a pointer ("ve
 * AHÍ", "open IT") — or the rest is one of the listed phrases ("a ver", "show
 * me"). A word that names anything ("vamos a pedidos", "muéstrame el stock")
 * makes it an ordinary command. Null when it is not a follow-up; `yesLead`
 * when it opened with a yes word ("dale, vamos").
 */
export function matchFollowUp(toks: Tok[], lang: VoiceLang): { yesLead: boolean } | null {
  const f = vocab(lang).followUp
  let rest = toks
  let yesLead = false
  for (let lead = f.leads.find(p => p.length < rest.length && startsWith(rest, p)); lead;
    lead = f.leads.find(p => p.length < rest.length && startsWith(rest, p))) {
    if (f.yesLeads.has(lead.join(' '))) yesLead = true
    rest = rest.slice(lead.length)
  }
  if (!rest.length) return null
  if (f.phrases.has(keyOf(rest))) return { yesLead }
  let verb = false, weak = false, pointer = false
  for (const { n } of rest) {
    const known = f.verbs.has(n) || f.weakVerbs.has(n) || f.pointers.has(n) || f.fillers.has(n)
    if (!known) return null
    if (f.verbs.has(n)) verb = true
    if (f.weakVerbs.has(n)) weak = true
    if (f.pointers.has(n)) pointer = true
  }
  return verb || (weak && pointer) ? { yesLead } : null
}

// ── Consecutive commands ────────────────────────────────────────────────────

/** Does a command start at `at`? An action verb, possibly after one preamble
 *  ("y luego por favor abre…"). */
function startsCommand(toks: Tok[], at: number, c: Compiled): boolean {
  const verbAt = (i: number) => c.starters.some(p => i + p.length <= toks.length && startsWith(toks, p, i))
  if (verbAt(at)) return true
  const pre = c.preambles.find(p => p.length && at + p.length < toks.length && startsWith(toks, p, at))
  return !!pre && verbAt(at + pre.length)
}

/**
 * Cut one spoken sentence into the commands it chains: "ve a configuración y
 * ponme el modo dark" → ["ve a configuración", "ponme el modo dark"]. A cut
 * happens at a connector ("y", "luego", "and then", "e depois") ONLY when what
 * follows starts with an action verb, so names with "y"/"and"/"e" in them
 * ("Granos y Cereales", "busca aceite y arroz", "arroz e feijão") stay whole.
 * At most MAX_CHAIN_PARTS parts: the last one keeps whatever is left. Parts
 * are slices of the ORIGINAL text, so a value to type keeps its accents.
 * Zero tokens, pure.
 */
export function splitCommand(utterance: string, lang: VoiceLang): string[] {
  const c = vocab(lang)
  const text = (utterance ?? '').slice(0, MAX_UTTERANCE_CHARS)
  // No number folding: "veinte y cinco" keeps its "y" as a word — and stays
  // whole anyway, "cinco" is no verb.
  const toks = tokenize(text)
  const parts: string[] = []
  let from = 0
  // A sentence that OPENS with a connector ("y luego abre pedidos") has
  // nothing before it to run first: skip them, the resolver drops them later.
  let lead = 0
  for (let conn = c.connectors.find(p => startsWith(toks, p)); conn && lead < toks.length;
    conn = c.connectors.find(p => startsWith(toks, p, lead))) lead += conn.length
  let i = lead + 1
  while (i < toks.length - 1 && parts.length < MAX_CHAIN_PARTS - 1) {
    const conn = c.connectors.find(p => i + p.length < toks.length && startsWith(toks, p, i))
    if (conn && startsCommand(toks, i + conn.length, c)) {
      parts.push(text.slice(from, toks[i].start))
      from = toks[i + conn.length].start
      i += conn.length + 1
      continue
    }
    i++
  }
  parts.push(text.slice(from))
  const clean = parts.map(p => p.replace(/^[\s,;:.]+|[\s,;:.]+$/g, '')).filter(Boolean)
  return clean.length ? clean : [text.trim()]
}

// ── Entry point ─────────────────────────────────────────────────────────────

/**
 * Zero-token understanding of one spoken command. Null when it is not one
 * of the shapes this module knows, or names nothing on screen.
 */
export function resolveLocally(
  utterance: string, lang: VoiceLang, elements: UiElement[], screens: UiScreen[],
): LocalResolution | null {
  const c = vocab(lang)
  const text = (utterance ?? '').slice(0, MAX_UTTERANCE_CHARS)
  let toks = tokenize(text, c.numbers)
  if (!toks.length) return null

  const ans = answers()
  const checkAnswer = (k: string): LocalResolution | null => {
    // Hush before stop: the two never share a phrase, but if a language ever
    // did, stopping the speech is the harmless reading.
    if (ans.hush.has(k)) return { steps: [], confidence: 1, hush: true }
    if (ans.stop.has(k)) return { steps: [], confidence: 1, stop: true }
    if (ans.yes.has(k)) return { steps: [], confidence: 1, answer: 'yes' }
    if (ans.no.has(k)) return { steps: [], confidence: 1, answer: 'no' }
    return null
  }
  const direct = checkAnswer(keyOf(toks))
  if (direct) return direct

  // "vamos ahí", "muéstramelo", "dale, vamos": before the verbs, which would
  // read "ve a verlo" as a "Ver" button, and before the question shape, which
  // would send "¿me lo enseñas?" to /voice/ask. A lone "dale" stays a yes
  // (caught above); with a follow-up after it, it is a yes only while
  // something is pending — the provider decides that.
  const follow = matchFollowUp(toks, lang)
  if (follow) return { steps: [], confidence: 1, followUp: true, ...(follow.yesLead ? { answer: 'yes' as const } : {}) }

  const raw = toks
  toks = stripEdges(toks, c)
  if (!toks.length) return null
  const key = keyOf(toks)
  const answered = checkAnswer(key)
  if (answered) return answered

  // Theme and language, before anything that could read "pon"/"cambia" as a
  // field to fill or "switch to" as a screen to open.
  const setting = resolveSetting(toks, c, screens)
  if (setting) return setting

  if (c.back.has(key)) return { steps: [{ op: 'back' }], confidence: 0.95 }

  const dir = scrollDirection(toks, c)
  if (dir) return { steps: [{ op: 'scroll', to: dir }], confidence: 0.95 }

  const x: Ctx = { utterance: text, c, els: prepare(elements, lang), screens: prepareScreens(screens, lang) }
  const verb = c.verbs.find(v => startsWith(toks, v.words) && toks.length > v.words.length)
  const rest = verb ? toks.slice(verb.words.length) : toks
  const asSteps = (r: ReturnType<typeof pick>): LocalResolution | null =>
    r && { steps: [r.step], confidence: r.confidence }

  const action = ((): LocalResolution | null => {
    switch (verb?.kind) {
      case 'navigate': return asSteps(resolveNavigate(toTarget(rest, c), x))
      case 'click': return asSteps(resolveClick(toTarget(rest, c), x))
      case 'scrollTo': return asSteps(resolveScrollTo(toTarget(rest, c), x))
      case 'fill': return resolveFill(rest, x, false)
      case 'search': return resolveFill(rest, x, true)
      case 'fillReverse': return resolveFieldValue(rest, c.with, false, x)
      case 'setReverse': return resolveFieldValue(rest, c.to, false, x)
      case 'select': return resolveSelect(rest, x)
      default: return asSteps(resolveBare(toTarget(rest, c), x))
    }
  })()

  // A question keeps its shape unless an ACTION VERB led it to a confident
  // match ("¿me llevas a pedidos?", "can you open orders?"). A verb-less match
  // does not count: "¿cuántos pedidos tengo?" names the Pedidos screen, but
  // it asks a number, not to go there.
  if (looksLikeQuestion(text, raw, toks, c)) {
    if (verb && action && action.steps.length && action.confidence >= LOCAL_CONFIDENCE) return action
    // A how-to is planned by the model, which knows the app map and starts
    // the task (`rest`); a local navigate here would stop at the screen.
    if (asksHowTo(text, raw, toks, c)) return null
    // "Quiero ver cuánto…": open the screen that shows it. Which one is
    // the model's to pick from the app map: the words after the verb name a
    // figure, rarely a screen.
    if (asksToSee(raw, toks, c)) return null
    return { steps: [], confidence: 1, question: true }
  }
  return action
}
