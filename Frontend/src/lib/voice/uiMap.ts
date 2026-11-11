/**
 * Voice mode — what is on screen, as the resolver and the LLM see it (step 2
 * of contract.ts).
 *
 * One querySelectorAll over the interactive controls and the h1–h3 headings,
 * a read pass (rects, names, context — no DOM writes, so layout is computed
 * once), then a write pass that tags each kept node with `data-voice-ref`.
 *
 * Left out on purpose: hidden or zero-size nodes, anything under
 * aria-hidden/inert, the voice overlay itself (`[data-voice-ui]`), password
 * fields, file pickers, and everything inside iframes (the ONVO payment frame
 * is cross-origin and is never ours to drive). While a modal is open only the
 * top-most one is scanned: what is behind it cannot be clicked anyway.
 */
import type { UiElement, UiKind } from './contract'

const SELECTOR = [
  'button', 'a[href]', 'summary', 'input', 'select', 'textarea',
  '[role="button"]', '[role="tab"]', '[role="link"]', '[role="checkbox"]', '[role="switch"]',
  '[role="radio"]', '[role="menuitem"]', '[role="menuitemcheckbox"]', '[role="menuitemradio"]',
  '[role="searchbox"]', '[role="option"]', 'h1', 'h2', 'h3',
  '[role="heading"][aria-level="1"]', '[role="heading"][aria-level="2"]', '[role="heading"][aria-level="3"]',
].join(',')

const MODAL_SELECTOR = '[role="dialog"][aria-modal="true"],[role="alertdialog"][aria-modal="true"]'
const HEADING_SELECTOR = 'h2,h3,h4,h5,h6,[role="heading"],[data-voice-title]'

const NAME_MAX = 60
const CONTEXT_MAX = 40
const VALUE_MAX = 30
const OPTION_MAX = 30
const OPTIONS_MAX = 12
const CONTEXT_DEPTH = 8

const SEARCH_WORDS = /search|busc|pesquis|procur|filtr|filter/i

const clean = (s: string | null | undefined, max: number) =>
  (s ?? '').replace(/\s+/g, ' ').trim().slice(0, max).trim()

/** An element's text with a space at every text-node boundary. `textContent`
 *  glues siblings together, so a heading with a count badge
 *  (<h2>Urgente — actúa hoy<span>2</span></h2>) read "…actúa hoy2" in the
 *  "Voy a:" proposal and in what the model was sent. */
const spacedText = (el: Element | null | undefined): string => {
  if (!el) return ''
  const parts: string[] = []
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT)
  for (let n = walker.nextNode(); n; n = walker.nextNode()) parts.push((n as Text).data)
  return parts.join(' ')
}

const foldKey = (s: string) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim()

/** A text field that filters or searches: typing into it is harmless, so the
 *  executor runs it without asking. */
export function isSearchLike(el: Element): boolean {
  if (el instanceof HTMLInputElement && el.type === 'search') return true
  if (el.getAttribute('role') === 'searchbox') return true
  if (!(el instanceof HTMLInputElement) && !(el instanceof HTMLTextAreaElement)) return false
  const hints = [
    el.getAttribute('placeholder'), el.getAttribute('aria-label'), el.getAttribute('name'),
    el.getAttribute('title'), el.id,
  ]
  return hints.some(h => !!h && SEARCH_WORDS.test(h))
}

/** The confirm button of a DANGER ConfirmDialog (delete, cancel, anything
 *  irreversible). Voice never presses it: the user must click it by hand.
 *  ConfirmDialog marks it with data-danger="true". */
export function isDangerConfirm(el: Element): boolean {
  const btn = el.closest('button,[role="button"]')
  return !!btn && btn.getAttribute('data-danger') === 'true'
}

function isRendered(el: Element): boolean {
  const anyEl = el as Element & { checkVisibility?: (o?: object) => boolean }
  if (typeof anyEl.checkVisibility === 'function') {
    return anyEl.checkVisibility({ visibilityProperty: true, checkVisibilityCSS: true })
  }
  const cs = getComputedStyle(el)
  return cs.display !== 'none' && cs.visibility !== 'hidden' && cs.visibility !== 'collapse'
}

function kindOf(el: Element): UiKind | null {
  const tag = el.tagName
  const role = el.getAttribute('role')
  if (/^H[1-3]$/.test(tag) || role === 'heading') return 'heading'
  if (role === 'tab') return 'tab'
  if (role === 'checkbox' || role === 'menuitemcheckbox') return 'checkbox'
  if (role === 'radio' || role === 'menuitemradio') return 'radio'
  if (role === 'switch') return 'switch'
  if (role === 'searchbox') return 'search'
  // A listbox row (the SKU list on /pronosticos) is picked by a click.
  if (role === 'button' || role === 'menuitem' || role === 'option') return 'button'
  if (role === 'link') return 'link'
  if (tag === 'A') return 'link'
  if (tag === 'BUTTON' || tag === 'SUMMARY') return 'button'
  if (tag === 'SELECT') return 'select'
  if (tag === 'TEXTAREA') return 'textarea'
  if (el instanceof HTMLInputElement) {
    switch (el.type) {
      case 'hidden': case 'password': case 'file': return null
      case 'checkbox': return 'checkbox'
      case 'radio': return 'radio'
      case 'button': case 'submit': case 'reset': case 'image': return 'button'
      default: return isSearchLike(el) ? 'search' : 'input'
    }
  }
  return null
}

function textOfIds(ids: string | null): string {
  if (!ids) return ''
  return ids.split(/\s+/).map(id => document.getElementById(id)?.textContent ?? '').join(' ')
}

function nameOf(el: Element): string {
  const aria = clean(el.getAttribute('aria-label'), NAME_MAX)
  if (aria) return aria
  const labelled = clean(textOfIds(el.getAttribute('aria-labelledby')), NAME_MAX)
  if (labelled) return labelled
  if (el instanceof HTMLInputElement || el instanceof HTMLSelectElement || el instanceof HTMLTextAreaElement) {
    const labels = el.labels ? Array.from(el.labels).map(l => (l as HTMLElement).innerText || l.textContent || '').join(' ') : ''
    const fromLabel = clean(labels, NAME_MAX)
    if (fromLabel) return fromLabel
    const ph = clean(el.getAttribute('placeholder'), NAME_MAX)
    if (ph) return ph
    if (el instanceof HTMLInputElement && ['button', 'submit', 'reset'].includes(el.type)) {
      const v = clean(el.value, NAME_MAX)
      if (v) return v
    }
  }
  const inner = clean((el as HTMLElement).innerText ?? el.textContent, NAME_MAX)
  if (inner) return inner
  const title = clean(el.getAttribute('title'), NAME_MAX)
  if (title) return title
  // Icon-only buttons: an <svg><title> is the last resort.
  return clean(el.querySelector('svg title')?.textContent, NAME_MAX)
}

function valueOf(el: Element, kind: UiKind): string | undefined {
  if (kind === 'checkbox' || kind === 'radio' || kind === 'switch') {
    const on = el instanceof HTMLInputElement ? el.checked : el.getAttribute('aria-checked') === 'true'
    return on ? 'on' : 'off'
  }
  if (kind === 'tab') return el.getAttribute('aria-selected') === 'true' ? 'on' : undefined
  if (el instanceof HTMLSelectElement) {
    return clean(el.selectedOptions[0]?.text, VALUE_MAX) || undefined
  }
  if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement) {
    return clean(el.value, VALUE_MAX) || undefined
  }
  const pressed = el.getAttribute('aria-pressed')
  if (pressed === 'true' || pressed === 'false') return pressed === 'true' ? 'on' : 'off'
  return undefined
}

function isDisabled(el: Element): boolean {
  if ((el as HTMLButtonElement).disabled) return true
  if (el.getAttribute('aria-disabled') === 'true') return true
  return !!el.closest('fieldset[disabled]')
}

/** The modal the user is looking at: the highest z-index, ties to the last
 *  one in the document (portals append at the end). */
function topModal(root: HTMLElement): HTMLElement | null {
  const found: HTMLElement[] = Array.from(root.querySelectorAll<HTMLElement>(MODAL_SELECTOR))
  try {
    root.querySelectorAll<HTMLElement>('dialog').forEach(d => { if (d.matches(':modal')) found.push(d) })
  } catch { /* :modal unsupported */ }
  let best: HTMLElement | null = null
  let bestZ = -Infinity
  for (const d of found) {
    if (d.closest('[data-voice-ui]')) continue
    const r = d.getBoundingClientRect()
    if (r.width === 0 || r.height === 0 || !isRendered(d)) continue
    const z = parseInt(getComputedStyle(d).zIndex, 10)
    const zi = Number.isFinite(z) ? z : 0
    if (zi >= bestZ) { best = d; bestZ = zi }
  }
  return best
}

/** Builds the context finder for one scan; its caches die with the scan. */
function contextFinder(stopAt: Element) {
  const ownCache = new Map<Element, string>()
  const headCache = new Map<Element, string>()

  /** A label the ancestor carries itself: data-voice-scope, a table row's
   *  first cell, a fieldset legend, or a labelled region/dialog/group. */
  const ownLabel = (node: Element, el: Element): string => {
    if (ownCache.has(node) && !(node.tagName === 'TR' || node.getAttribute('role') === 'row')) return ownCache.get(node)!
    let label = ''
    const scope = node.getAttribute('data-voice-scope')
    if (scope) label = scope
    else if (node.tagName === 'TR' || node.getAttribute('role') === 'row') {
      const cells = Array.from(node.children).slice(0, 3)
      for (const cell of cells) {
        if (cell.contains(el)) continue
        const t = clean(spacedText(cell), CONTEXT_MAX)
        if (t) { label = t; break }
      }
      return label
    } else if (node.tagName === 'FIELDSET') {
      label = node.querySelector(':scope > legend')?.textContent ?? ''
    } else {
      const role = node.getAttribute('role')
      const labelled = role === 'dialog' || role === 'alertdialog' || role === 'region' || role === 'group'
        || role === 'tabpanel' || ['SECTION', 'ARTICLE', 'ASIDE', 'NAV', 'FORM'].includes(node.tagName)
      if (labelled) label = node.getAttribute('aria-label') || textOfIds(node.getAttribute('aria-labelledby'))
    }
    label = clean(label, CONTEXT_MAX)
    ownCache.set(node, label)
    return label
  }

  /** The heading just before `branch` among its siblings (a card's title
   *  above its buttons, a section's h2 above its content). */
  const precedingHeading = (branch: Element): string => {
    const cached = headCache.get(branch)
    if (cached !== undefined) return cached
    let label = ''
    let sib = branch.previousElementSibling
    for (let i = 0; sib && i < 4 && !label; i++, sib = sib.previousElementSibling) {
      if (sib.closest('[data-voice-ui]')) continue
      const h = sib.matches(HEADING_SELECTOR) ? sib : (() => {
        const all = sib.querySelectorAll(HEADING_SELECTOR)
        return all.length ? all[all.length - 1] : null
      })()
      if (h) label = clean(h.getAttribute('data-voice-title') || spacedText(h), CONTEXT_MAX)
    }
    headCache.set(branch, label)
    return label
  }

  return (el: Element): string => {
    let node: Element = el
    for (let depth = 0; depth < CONTEXT_DEPTH; depth++) {
      const parent = node.parentElement
      if (!parent || node === stopAt) break
      const h = precedingHeading(node)
      if (h) return h
      const own = ownLabel(parent, el)
      if (own) return own
      if (parent === stopAt || parent === document.body) break
      node = parent
    }
    return ''
  }
}

/**
 * Scan the visible app (inside `root`, default document.body) and tag every
 * kept element with `data-voice-ref`. Refs run "e1".."eN" in document order
 * and are valid until the next scan, which clears them.
 */
export function scanUi(root?: HTMLElement): { elements: UiElement[]; byRef: Map<string, HTMLElement> } {
  const base = root ?? document.body
  const elements: UiElement[] = []
  const byRef = new Map<string, HTMLElement>()
  if (!base) return { elements, byRef }

  // Stale refs from the previous scan go first (a write, before any read).
  document.querySelectorAll('[data-voice-ref]').forEach(n => n.removeAttribute('data-voice-ref'))

  const scope = topModal(base) ?? base
  const findContext = contextFinder(scope)
  const vw = window.innerWidth || document.documentElement.clientWidth
  const vh = window.innerHeight || document.documentElement.clientHeight

  // Read pass.
  const kept: { node: HTMLElement; item: Omit<UiElement, 'r'> }[] = []
  for (const node of Array.from(scope.querySelectorAll<HTMLElement>(SELECTOR))) {
    const kind = kindOf(node)
    if (!kind) continue
    if (node.closest('[data-voice-ui],[aria-hidden="true"],[inert]')) continue
    if ((node as HTMLElement).hidden) continue
    const rect = node.getBoundingClientRect()
    if (rect.width === 0 || rect.height === 0) continue
    if (!isRendered(node)) continue
    const name = nameOf(node)
    if (!name && kind !== 'input' && kind !== 'textarea' && kind !== 'select' && kind !== 'search') continue

    const item: Omit<UiElement, 'r'> = { k: kind, n: name }
    const context = findContext(node)
    if (context && foldKey(context) !== foldKey(name)) item.c = context
    const value = valueOf(node, kind)
    if (value) item.v = value
    if (node instanceof HTMLSelectElement) {
      item.o = Array.from(node.options)
        .filter(o => !o.hidden)
        .slice(0, OPTIONS_MAX)
        .map(o => clean(o.text, OPTION_MAX))
        .filter(Boolean)
    }
    if (kind !== 'heading' && isDisabled(node)) item.d = 1
    if (rect.bottom < 0 || rect.top > vh || rect.right < 0 || rect.left > vw) item.h = 1
    kept.push({ node, item })
  }

  // Write pass.
  kept.forEach(({ node, item }, i) => {
    const r = `e${i + 1}`
    node.setAttribute('data-voice-ref', r)
    byRef.set(r, node)
    elements.push({ r, ...item })
  })
  return { elements, byRef }
}
