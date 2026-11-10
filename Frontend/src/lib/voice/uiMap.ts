/**
 * STUB — to be replaced by the real module from `feat/voice-vintent` at merge.
 *
 * It exists only so the voice UI (components/voice) compiles and runs against
 * the contract in `./contract.ts` before the real scanner lands. It is
 * deliberately simple: buttons, links, tabs, inputs, selects and headings,
 * named by aria-label / label / visible text. Nothing in components/voice may
 * depend on behaviour beyond the signatures below.
 */
import type { UiElement, UiKind } from './contract'

const SELECTOR = [
  'button', 'a[href]', '[role="button"]', '[role="tab"]', '[role="link"]',
  '[role="switch"]', 'input', 'textarea', 'select', 'summary', 'h1', 'h2', 'h3',
].join(',')

function kindOf(el: HTMLElement): UiKind {
  const role = el.getAttribute('role')
  if (role === 'tab') return 'tab'
  if (role === 'switch') return 'switch'
  const tag = el.tagName
  if (tag === 'A' || role === 'link') return 'link'
  if (tag === 'TEXTAREA') return 'textarea'
  if (tag === 'SELECT') return 'select'
  if (/^H[1-3]$/.test(tag)) return 'heading'
  if (tag === 'INPUT') {
    const type = (el as HTMLInputElement).type
    if (type === 'checkbox') return 'checkbox'
    if (type === 'radio') return 'radio'
    if (isSearchLike(el)) return 'search'
    return 'input'
  }
  return 'button'
}

function nameOf(el: HTMLElement): string {
  const aria = el.getAttribute('aria-label')
  let name = aria ?? ''
  if (!name && (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement)) {
    name = el.labels?.[0]?.textContent ?? ''
    if (!name && 'placeholder' in el) name = (el as HTMLInputElement).placeholder ?? ''
  }
  if (!name) name = el.textContent ?? ''
  if (!name) name = el.getAttribute('title') ?? ''
  return name.replace(/\s+/g, ' ').trim().slice(0, 60)
}

function visible(el: HTMLElement): boolean {
  if (el.closest('[data-voice-ui]') || el.closest('[aria-hidden="true"]')) return false
  const r = el.getBoundingClientRect()
  return r.width > 0 && r.height > 0
}

export function scanUi(root: HTMLElement = document.body): { elements: UiElement[]; byRef: Map<string, HTMLElement> } {
  root.querySelectorAll('[data-voice-ref]').forEach(n => n.removeAttribute('data-voice-ref'))
  const elements: UiElement[] = []
  const byRef = new Map<string, HTMLElement>()
  let i = 0
  root.querySelectorAll<HTMLElement>(SELECTOR).forEach(el => {
    if (!visible(el)) return
    if (el instanceof HTMLInputElement && el.type === 'hidden') return
    const n = nameOf(el)
    if (!n) return
    const r = `e${++i}`
    el.setAttribute('data-voice-ref', r)
    byRef.set(r, el)
    const item: UiElement = { r, k: kindOf(el), n }
    if ((el as HTMLButtonElement).disabled) item.d = 1
    const rect = el.getBoundingClientRect()
    if (rect.bottom < 0 || rect.top > window.innerHeight) item.h = 1
    if (el instanceof HTMLSelectElement) {
      item.o = Array.from(el.options).slice(0, 12).map(o => o.label.slice(0, 30))
    }
    elements.push(item)
  })
  return { elements, byRef }
}

/** True for the confirm button of a danger ConfirmDialog. */
export function isDangerConfirm(el: HTMLElement): boolean {
  if (!el.closest('[role="dialog"][aria-modal="true"]')) return false
  if (el.getAttribute('data-voice-danger') === 'true') return true
  const bg = getComputedStyle(el).backgroundColor.replace(/\s+/g, '')
  return bg === 'rgb(185,74,74)'
}

/** True for a search or filter box (typing there changes no data). */
export function isSearchLike(el: HTMLElement): boolean {
  if (el.getAttribute('role') === 'searchbox') return true
  if (el instanceof HTMLInputElement && el.type === 'search') return true
  const hint = [
    el.getAttribute('placeholder'), el.getAttribute('aria-label'), el.getAttribute('name'),
  ].filter(Boolean).join(' ')
  return /search|buscar|busca|filtr|pesquis/i.test(hint)
}
