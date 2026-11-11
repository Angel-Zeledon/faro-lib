/**
 * Voice mode — conversation memory and follow-ups (owner, 2026-11-10: after an
 * answer, "ok, vamos ahí a verlo" must be enough; the app must know what
 * "ahí" is).
 *
 * One `ConversationMemory` per voice session, in memory only, cleared when
 * voice mode turns off. It keeps:
 *   · the last few question/answer turns (sent as /voice/ask history);
 *   · the last answer's text and its `link` (VoiceAskResponse.link);
 *   · the last SUBJECT the conversation mentioned — a SKU by its code, a
 *     supplier, an order, or a screen — from the last answer (its link's
 *     query, or a code in its text) or the last command (a screen it opened,
 *     the row it acted on, a code it named).
 *
 * Where a follow-up goes (`target`): whichever of the link and the subject
 * was mentioned LAST; on a tie (both came from the same answer) the link,
 * with the subject as the row to bring into view. A link or a subject whose
 * screen this role cannot see is ignored. Nothing at all → null, and the
 * provider asks "¿A dónde?".
 *
 * Pure: no DOM, no React, no clock — Frontend/tests/voice_followup.mjs drives
 * it in Node.
 */
import {
  MAX_CONTEXT_ANSWER_CHARS, MAX_HISTORY_TURNS, MAX_LINK_LABEL_CHARS, MAX_SUBJECT_CHARS,
  type UiElement, type UiScreen, type VoiceResolveContext, type VoiceStep, type VoiceSubject,
} from './contract'
import { fold, scoreWords, tokenize } from './scorer'

export interface FollowUpLink { path: string; label: string }

/** Where a follow-up takes the user. */
export interface FollowUpTarget {
  /** A registered screen path, possibly with the query its screen reads. */
  path: string
  /** What to call it in the panel (the link's label or the screen's name). */
  label: string
  /** Text of the row/card to bring into view once there (a supplier's name,
   *  an order number, a SKU code); absent for a bare screen. */
  focus?: string
  via: 'link' | 'subject'
}

/** Each history text is capped to this (VoiceAskRequest.history). */
export const HISTORY_TEXT_CHARS = 400

const cap = (s: string, n: number) => {
  const clean = s.replace(/\s+/g, ' ').trim()
  return clean.length > n ? clean.slice(0, n - 1).trimEnd() + '…' : clean
}

const basePath = (p: string) => p.split(/[?#]/)[0]

/** A path the app can open: absolute, one line, no scheme, no "//" host. */
const SAFE_PATH = /^\/(?!\/)[^\s\\]*$/

// ── Links ────────────────────────────────────────────────────────────────────

/**
 * The answer's link as the panel and the follow-up may use it, or null: a
 * relative path on one line whose screen this role can see (the server
 * validated it too; this is the second line), and a label of at most
 * MAX_LINK_LABEL_CHARS — the screen's own name when the server sent none.
 */
export function validLink(raw: unknown, screens: readonly UiScreen[]): FollowUpLink | null {
  if (!raw || typeof raw !== 'object') return null
  const { path, label } = raw as { path?: unknown; label?: unknown }
  if (typeof path !== 'string' || path.length > 300 || !SAFE_PATH.test(path)) return null
  const screen = screens.find(s => s.p === basePath(path))
  if (!screen) return null
  const text = typeof label === 'string' ? cap(label, MAX_LINK_LABEL_CHARS) : ''
  return { path, label: text || screen.n }
}

/** What the answer chip shows and opens ("Ver en {label}"), or null when the
 *  answer carried no usable link. */
export function linkChip(raw: unknown, screens: readonly UiScreen[]): { href: string; label: string } | null {
  const link = validLink(raw, screens)
  return link ? { href: link.path, label: link.label } : null
}

// ── Subjects ─────────────────────────────────────────────────────────────────

// Uppercase codes with a separator and a digit: "SKU-024", "ACE-900ML",
// "AB_12". Order numbers are "OC-000123" / "PO-12" (inventory/roi_service.py).
const ORDER_CODE = /\b(?:OC|PO)-\d+(?:-\d+)?\b/gi
const SKU_CODE = /\b(?=[A-Z0-9_-]*\d)[A-Z][A-Z0-9]*(?:[-_][A-Z0-9]+)+\b/g
// "sku 24" as a recogniser writes it. A digit is required, so "SKUs" and "el
// SKU que más vendió" name nothing.
const SKU_PREFIXED = /\bSKU[-_ ]?(?=[A-Z]*\d)[A-Z0-9]+(?:[-_][A-Z0-9]+)*\b/gi

const distinct = (list: string[]) => {
  const seen = new Map<string, string>()
  for (const x of list) if (!seen.has(x.toUpperCase())) seen.set(x.toUpperCase(), x)
  return Array.from(seen.values())
}

/**
 * The one SKU or order a text names by its code, or null. Two different codes
 * of the same kind are ambiguous: no subject rather than a guess (an answer
 * that lists three products to order has no single "ahí").
 */
export function subjectFromText(text: string | null | undefined): VoiceSubject | null {
  if (!text) return null
  const orders = distinct(Array.from(text.matchAll(ORDER_CODE), m => m[0].toUpperCase()))
  const skus = distinct([
    ...Array.from(text.matchAll(SKU_PREFIXED), m => m[0].toUpperCase().replace(/^SKU /, 'SKU-')),
    ...Array.from(text.matchAll(SKU_CODE), m => m[0]),
  ].filter(c => !/^(?:OC|PO)-\d/i.test(c)))
  if (orders.length === 1 && skus.length === 0) return { kind: 'order', id: orders[0].slice(0, MAX_SUBJECT_CHARS) }
  if (skus.length === 1 && orders.length === 0) return { kind: 'sku', id: skus[0].slice(0, MAX_SUBJECT_CHARS) }
  return null
}

/** The subject a link's query names (/pronosticos?sku=…, /proveedores?focus=…),
 *  or the screen itself. */
export function subjectFromLink(link: FollowUpLink): VoiceSubject {
  const [base, query = ''] = link.path.split('?')
  let params: URLSearchParams | null = null
  try { params = new URLSearchParams(query) } catch { params = null }
  const sku = params?.get('sku')?.trim()
  if (sku) return { kind: 'sku', id: sku.slice(0, MAX_SUBJECT_CHARS) }
  const focus = params?.get('focus')?.trim()
  if (base === '/proveedores' && focus) return { kind: 'supplier', id: focus.slice(0, MAX_SUBJECT_CHARS) }
  return { kind: 'screen', id: base }
}

/** Screens whose rows are suppliers / orders: what a command acted on there
 *  becomes the subject. */
const ROW_KIND: Readonly<Record<string, VoiceSubject['kind']>> = {
  '/proveedores': 'supplier',
  '/pedidos': 'order',
}

/** The screen a subject lives on. */
export function subjectPath(s: VoiceSubject): string {
  switch (s.kind) {
    case 'sku': return `/pronosticos?sku=${encodeURIComponent(s.id)}`
    case 'supplier': return '/proveedores'
    case 'order': return '/pedidos'
    case 'screen': return s.id
  }
}

/** The text to look for on the subject's screen; none for a bare screen. */
const focusOf = (s: VoiceSubject | null): string | undefined =>
  s && s.kind !== 'screen' ? s.id : undefined

// ── The memory ───────────────────────────────────────────────────────────────

export class ConversationMemory {
  private turns: { q: string; a: string }[] = []
  private answer: string | null = null
  private link: FollowUpLink | null = null
  private subject: VoiceSubject | null = null
  /** When each was last set; a counter, not a clock. */
  private seq = 0
  private linkSeq = 0
  private subjectSeq = 0

  clear(): void {
    this.turns = []
    this.answer = null
    this.link = null
    this.subject = null
    this.seq = 0
    this.linkSeq = 0
    this.subjectSeq = 0
  }

  /** Q&A turns for /voice/ask, oldest first. */
  history(): { role: 'user' | 'assistant'; content: string }[] {
    return this.turns.flatMap(h => [
      { role: 'user' as const, content: h.q },
      { role: 'assistant' as const, content: h.a },
    ])
  }

  lastLink(): FollowUpLink | null { return this.link }
  lastSubject(): VoiceSubject | null { return this.subject }
  lastAnswer(): string | null { return this.answer }

  /**
   * An answer arrived. Its link (already validated) replaces the previous
   * one — an answer without a link leaves none, so "vamos ahí" never opens
   * what an OLDER answer pointed at. The subject comes from the link's query,
   * else from a code the answer (or the question) names, else the link's
   * screen; with none of those the previous subject stays.
   */
  noteAnswer(question: string, answer: string, link: FollowUpLink | null): void {
    this.turns = [...this.turns, { q: cap(question, HISTORY_TEXT_CHARS), a: cap(answer, HISTORY_TEXT_CHARS) }]
      .slice(-MAX_HISTORY_TURNS)
    this.seq += 1
    this.answer = answer
    this.link = link
    this.linkSeq = this.seq
    const fromLink = link ? subjectFromLink(link) : null
    const subject = (fromLink && fromLink.kind !== 'screen' ? fromLink : null)
      ?? subjectFromText(answer) ?? subjectFromText(question) ?? fromLink
    if (subject) { this.subject = subject; this.subjectSeq = this.seq }
  }

  /**
   * A command ran. It changes the subject only when it named one: a SKU or
   * order code it said, the supplier/order row it acted on, or the screen it
   * opened. "baja" or "busca arroz" leave the memory as it was.
   */
  noteCommand(utterance: string, steps: readonly VoiceStep[], elements: readonly UiElement[], path: string): void {
    let subject = subjectFromText(utterance)
    if (!subject) {
      for (let i = steps.length - 1; i >= 0 && !subject; i--) {
        const st = steps[i]
        if (st.op === 'navigate') subject = { kind: 'screen', id: basePath(st.path) }
        else if ((st.op === 'click' || st.op === 'scroll') && 'ref' in st) {
          const kind = ROW_KIND[basePath(path)]
          const el = elements.find(e => e.r === st.ref)
          const label = el?.c || (el?.k === 'heading' ? el.n : '')
          if (kind && label) subject = { kind, id: label.slice(0, MAX_SUBJECT_CHARS) }
        }
      }
    }
    if (!subject) return
    this.seq += 1
    this.subject = subject
    this.subjectSeq = this.seq
  }

  /** Where "vamos ahí" goes, or null when there is nothing to point at. */
  target(screens: readonly UiScreen[]): FollowUpTarget | null {
    const screenOf = (p: string) => screens.find(s => s.p === basePath(p))
    const link = this.link && screenOf(this.link.path) ? this.link : null
    const subj = this.subject && screenOf(subjectPath(this.subject)) ? this.subject : null
    if (link && (!subj || this.linkSeq >= this.subjectSeq)) {
      const same = subj && this.subjectSeq === this.linkSeq ? subj : null
      return { path: link.path, label: link.label, focus: focusOf(same), via: 'link' }
    }
    if (subj) {
      const path = subjectPath(subj)
      return { path, label: screenOf(path)?.n ?? path, focus: focusOf(subj), via: 'subject' }
    }
    return null
  }

  /** The last answer's link as a target (the panel's chip), with its subject. */
  linkTarget(screens: readonly UiScreen[]): FollowUpTarget | null {
    if (!this.link || !screens.some(s => s.p === basePath(this.link!.path))) return null
    const same = this.subject && this.subjectSeq === this.linkSeq ? this.subject : null
    return { path: this.link.path, label: this.link.label, focus: focusOf(same), via: 'link' }
  }

  /** VoiceResolveRequest.context, or undefined when there is nothing to say. */
  context(): VoiceResolveContext | undefined {
    const ctx: VoiceResolveContext = {}
    if (this.answer) ctx.answer = cap(this.answer, MAX_CONTEXT_ANSWER_CHARS)
    if (this.link) ctx.link = { path: this.link.path, label: cap(this.link.label, MAX_LINK_LABEL_CHARS) }
    if (this.subject) {
      ctx.subject = {
        kind: this.subject.kind, id: this.subject.id.slice(0, MAX_SUBJECT_CHARS),
        ...(this.subject.label ? { label: this.subject.label.slice(0, MAX_SUBJECT_CHARS) } : {}),
      }
    }
    return Object.keys(ctx).length ? ctx : undefined
  }
}

// ── Finding the subject on screen ────────────────────────────────────────────

/**
 * The scanned element that IS the subject's row (its name or its row/card
 * context is the subject), or null. A whole-text match wins; otherwise the
 * words must fit almost entirely (scoreWords ≥ 0.85) — highlighting the wrong
 * supplier is worse than highlighting none.
 */
export function bestSubjectMatch(elements: readonly UiElement[], text: string): UiElement | null {
  const want = fold(text).replace(/\s+/g, ' ').trim()
  if (!want) return null
  const words = tokenize(text).map(t => t.n)
  let best: { el: UiElement; score: number } | null = null
  for (const el of elements) {
    const n = fold(el.n).trim()
    const c = fold(el.c ?? '').trim()
    let score = 0
    if (n === want || c === want) score = 1
    else if ((` ${n} `).includes(` ${want} `) || (` ${c} `).includes(` ${want} `)) score = 0.92
    else score = scoreWords(words, tokenize(el.n).map(t => t.n), tokenize(el.c ?? '').map(t => t.n))
    if (score >= 0.85 && (!best || score > best.score)) best = { el, score }
  }
  return best?.el ?? null
}
