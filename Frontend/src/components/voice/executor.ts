/**
 * Voice mode — runs the steps a command resolved to, as the user would.
 *
 * For every step: find the element again, scroll it to the middle of the
 * screen, ring it for 600 ms, then act. The safety rules of
 * `lib/voice/contract.ts` (docs/assistant-actions.md) are enforced HERE, not
 * by whoever produced the steps — a step from the LLM and a step from the
 * local resolver go through the same gate:
 *
 *   · navigate / scroll / back, opening a tab or a disclosure, following a
 *     link and typing into a search or filter box run at once, and so does a
 *     `setting` step (theme, language — harmless, undone by saying the
 *     opposite): its control, when on screen, is shown and ringed first;
 *   · so does a click on a control that DECLARES it only opens something:
 *     `aria-haspopup` (it opens a dialog, a menu, a list) or
 *     `data-voice-opens` (it opens an inline form, panel or section, or picks
 *     a type inside a form that has not been submitted). The page says it,
 *     never the model: `backend/assistant/app_map.py` (`Task.opens`) names
 *     those buttons, and test_voice_appmap.py fails when a page drops the
 *     attribute or puts it on a button that writes;
 *   · every other click, fill and select is shown first ("Voy a: …") and runs
 *     only after an explicit yes;
 *   · the confirm button of a danger ConfirmDialog is NEVER pressed by voice;
 *     the element is shown and the user presses it by hand;
 *   · nothing is ever typed into a password field, nor done inside an iframe
 *     or inside the voice panel itself.
 *
 * Pure DOM + callbacks: no React, so the provider owns all the state.
 */
import { scanUi, isDangerConfirm, isSearchLike } from '@/lib/voice/uiMap'
import type { SettingStep, UiElement, VoiceStep } from '@/lib/voice/contract'
import { bestSubjectMatch } from '@/lib/voice/followUp'

type T = (k: string, p?: Record<string, unknown>) => string

/** The scan the steps were resolved against. `info` keeps what each ref was
 *  (kind, name, context), so after a navigation the element can be found
 *  again by what it is rather than by a positional ref that now names
 *  something else. */
export interface ScanSnapshot {
  elements: UiElement[]
  byRef: Map<string, HTMLElement>
}

export type StepGate =
  | { gate: 'now' }
  | { gate: 'confirm' }
  | { gate: 'blocked'; reason: 'danger' | 'password' | 'iframe' | 'disabled' | 'unsupported' }

export interface ExecDeps {
  t: T
  push: (path: string) => void
  back: () => void
  /** Show "Voy a: …" and wait for a yes (true) or anything else (false). */
  confirm: (description: string) => Promise<boolean>
  /** What is happening now, for the panel (and the optional spoken reply). */
  report: (message: string) => void
  /** True once the user said stop / no while the steps were running. */
  aborted: () => boolean
  /** Screen names by path, to say "Abro Proveedores" rather than a URL. */
  screenName: (path: string) => string | null
  /** Apply a theme / language step through the app's contexts; returns the
   *  line to show ("Activo el modo oscuro"), in the language now in effect. */
  applySetting: (step: SettingStep) => string
}

export type RunOutcome =
  | { status: 'done' }
  | { status: 'cancelled' }
  | { status: 'aborted' }
  | { status: 'blocked'; message: string }
  | { status: 'failed'; message: string }

const HIGHLIGHT_MS = 600
// Generous: a first visit to a route can take several seconds on a slow
// connection (or while the dev server compiles it), and reporting "the screen
// did not open" for a screen that then opens is a false failure.
const ROUTE_TIMEOUT_MS = 15000
const SETTLE_TIMEOUT_MS = 4000

// ── Waiting for the page ─────────────────────────────────────────────────────

const sleep = (ms: number) => new Promise<void>(r => setTimeout(r, ms))

/** Resolves once the DOM has gone `quietMs` without a mutation, or after
 *  `timeoutMs` at the latest — a screen that polls never goes fully quiet. */
export function waitForDomQuiet(quietMs = 250, timeoutMs = SETTLE_TIMEOUT_MS): Promise<void> {
  return new Promise(resolve => {
    let quiet: ReturnType<typeof setTimeout>
    const done = () => { obs.disconnect(); clearTimeout(quiet); clearTimeout(hard); resolve() }
    const obs = new MutationObserver(() => { clearTimeout(quiet); quiet = setTimeout(done, quietMs) })
    obs.observe(document.body, { childList: true, subtree: true, attributes: false })
    quiet = setTimeout(done, quietMs)
    const hard = setTimeout(done, timeoutMs)
  })
}

const currentPath = () => window.location.pathname

/** Waits for the route to become `path` (query string ignored) and render. */
async function waitForRoute(path: string): Promise<boolean> {
  const want = path.split('?')[0]
  const start = Date.now()
  while (currentPath() !== want) {
    if (Date.now() - start > ROUTE_TIMEOUT_MS) return false
    await sleep(60)
  }
  await waitForDomQuiet(300)
  return true
}

// ── Finding the element again ────────────────────────────────────────────────

const sameThing = (a: UiElement, b: UiElement) =>
  a.k === b.k && a.n === b.n && (a.c ?? '') === (b.c ?? '')

/**
 * The live node for `ref`. The node tagged in the original scan when it is
 * still in the document; otherwise a fresh scan, matched by kind + name +
 * context, and only when exactly one element matches — a guess is worse than
 * saying "I can't find it".
 */
export function findElement(ref: string, snap: ScanSnapshot): HTMLElement | null {
  const original = snap.byRef.get(ref)
  if (original && original.isConnected) return original
  const info = snap.elements.find(e => e.r === ref)
  if (!info) return null
  const fresh = scanUi()
  const hits = fresh.elements.filter(e => sameThing(e, info))
  if (hits.length !== 1) return null
  return fresh.byRef.get(hits[0].r) ?? null
}

// ── The safety gate ──────────────────────────────────────────────────────────

const isDisclosure = (el: HTMLElement) =>
  el.hasAttribute('aria-expanded') || el.tagName === 'SUMMARY'
const isTab = (el: HTMLElement) => el.getAttribute('role') === 'tab'
/** A real link: it navigates, it does not submit or change anything. */
const isLink = (el: HTMLElement) => el.tagName === 'A' && !!el.getAttribute('href')
  && !el.hasAttribute('download')
/** The control declares that pressing it only opens something — a dialog, a
 *  menu or a list (`aria-haspopup`), or an inline form, panel or section, or a
 *  choice inside a form not yet submitted (`data-voice-opens`). Read on the
 *  element itself, never an ancestor: a marked wrapper must not wave through
 *  the save button inside it. */
const isOpener = (el: HTMLElement) => {
  if (el.hasAttribute('data-voice-opens')) return true
  const popup = el.getAttribute('aria-haspopup')
  return popup !== null && popup !== 'false'
}

/** The text control a fill/select targets (the element itself, or the one
 *  input inside a wrapper the scan named). */
function controlOf(el: HTMLElement): HTMLElement {
  if (el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) return el
  return el.querySelector<HTMLElement>('input, textarea, select') ?? el
}

/** Which gate a step goes through. Re-evaluated right before acting, after a
 *  confirmation too — the screen can change while the question is open. */
export function gateFor(step: VoiceStep, el: HTMLElement | null): StepGate {
  if (step.op === 'navigate' || step.op === 'back' || step.op === 'setting'
    || (step.op === 'scroll' && !('ref' in step))) {
    return { gate: 'now' }
  }
  if (!el) return { gate: 'blocked', reason: 'unsupported' }
  // Never inside the voice panel, never in or on a frame (the ONVO card form).
  if (el.closest('[data-voice-ui]')) return { gate: 'blocked', reason: 'unsupported' }
  if (el.tagName === 'IFRAME' || el.closest('iframe')) return { gate: 'blocked', reason: 'iframe' }
  if (step.op === 'scroll') return { gate: 'now' }

  if (step.op === 'click') {
    // Checked before anything that could let it through: a danger confirm is
    // never pressed by voice, whatever else it looks like.
    if (isDangerConfirm(el) || el.closest('[data-danger="true"]')) return { gate: 'blocked', reason: 'danger' }
    if ((el as HTMLButtonElement).disabled || el.getAttribute('aria-disabled') === 'true') {
      return { gate: 'blocked', reason: 'disabled' }
    }
    if (isTab(el) || isDisclosure(el) || isLink(el) || isOpener(el)) return { gate: 'now' }
    return { gate: 'confirm' }
  }

  const control = controlOf(el)
  if (control instanceof HTMLInputElement && control.type === 'password') return { gate: 'blocked', reason: 'password' }
  if ((control as HTMLInputElement).disabled || (control as HTMLInputElement).readOnly) {
    return { gate: 'blocked', reason: 'disabled' }
  }
  if (step.op === 'fill') {
    if (!(control instanceof HTMLInputElement || control instanceof HTMLTextAreaElement)) {
      return { gate: 'blocked', reason: 'unsupported' }
    }
    return isSearchLike(control) || isSearchLike(el) ? { gate: 'now' } : { gate: 'confirm' }
  }
  // select
  if (!(control instanceof HTMLSelectElement)) return { gate: 'blocked', reason: 'unsupported' }
  return isSearchLike(control) || isSearchLike(el) ? { gate: 'now' } : { gate: 'confirm' }
}

// ── Showing and acting ───────────────────────────────────────────────────────

function highlight(el: HTMLElement): Promise<void> {
  el.classList.add('voice-highlight')
  return sleep(HIGHLIGHT_MS).then(() => { el.classList.remove('voice-highlight') })
}

const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

async function bringIntoView(el: HTMLElement): Promise<void> {
  el.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'center' })
  // Let a smooth scroll land before the ring starts, so the eye can follow.
  await sleep(prefersReducedMotion() ? 0 : 300)
}

/** The app scrolls inside `.page-content`, not the window (globals.css). */
function scroller(): { el: HTMLElement | null; height: number } {
  const page = document.querySelector<HTMLElement>('.page-content')
  if (page && page.scrollHeight > page.clientHeight + 1) return { el: page, height: page.clientHeight }
  return { el: null, height: window.innerHeight }
}

function scrollPage(to: 'up' | 'down' | 'top' | 'bottom') {
  const { el, height } = scroller()
  const behavior: ScrollBehavior = prefersReducedMotion() ? 'auto' : 'smooth'
  const target = el ?? window
  const max = el ? el.scrollHeight : document.documentElement.scrollHeight
  if (to === 'top') target.scrollTo({ top: 0, behavior })
  else if (to === 'bottom') target.scrollTo({ top: max, behavior })
  else target.scrollBy({ top: (to === 'down' ? 1 : -1) * Math.round(height * 0.8), behavior })
}

/** Set a React-controlled field's value the way typing would: through the
 *  native setter (React ignores a plain `.value =`), then input + change. */
function setNativeValue(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, value: string) {
  const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
    : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype
    : HTMLInputElement.prototype
  const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set
  if (setter) setter.call(el, value)
  else el.value = value
  el.dispatchEvent(new Event('input', { bubbles: true }))
  el.dispatchEvent(new Event('change', { bubbles: true }))
}

const normLabel = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim()

function optionFor(select: HTMLSelectElement, wanted: string): HTMLOptionElement | null {
  const w = normLabel(wanted)
  const opts = Array.from(select.options).filter(o => !o.disabled)
  return opts.find(o => normLabel(o.label) === w)
    ?? opts.find(o => normLabel(o.label).startsWith(w))
    ?? (opts.filter(o => normLabel(o.label).includes(w)).length === 1
      ? opts.find(o => normLabel(o.label).includes(w)) ?? null
      : null)
}

// ── Describing a step to the user ────────────────────────────────────────────

function nameFor(ref: string, snap: ScanSnapshot, el: HTMLElement | null): { name: string; ctx: string } {
  const info = snap.elements.find(e => e.r === ref)
  const name = info?.n || el?.getAttribute('aria-label') || el?.textContent?.trim().slice(0, 60) || ''
  return { name, ctx: info?.c ?? '' }
}

/**
 * One line about a step. `will` is the "Voy a: …" proposal (lower-case, it
 * follows that label and is spoken as "Voy a {action}. ¿Confirmas?");
 * `doing` is the status line while it happens ("Abro Proveedores").
 */
export function describeStep(
  step: VoiceStep, snap: ScanSnapshot, el: HTMLElement | null,
  deps: Pick<ExecDeps, 't' | 'screenName'>, mode: 'will' | 'doing' = 'doing',
): string {
  const { t } = deps
  switch (step.op) {
    case 'navigate': return t('voice.doing_navigate', { screen: deps.screenName(step.path) ?? step.path })
    case 'back':     return t('voice.doing_back')
    case 'scroll':
      if ('ref' in step) return t('voice.doing_scroll_to', { name: nameFor(step.ref, snap, el).name })
      return t(`voice.doing_scroll_${step.to}`)
    case 'click': {
      const { name, ctx } = nameFor(step.ref, snap, el)
      if (mode === 'doing') return t('voice.doing_click', { name })
      return ctx ? t('voice.will_click_in', { name, ctx }) : t('voice.will_click', { name })
    }
    case 'fill': {
      const p = { name: nameFor(step.ref, snap, el).name, text: step.text }
      return mode === 'doing' ? t('voice.doing_fill', p) : t('voice.will_fill', p)
    }
    case 'select': {
      const p = { name: nameFor(step.ref, snap, el).name, option: step.option }
      return mode === 'doing' ? t('voice.doing_select', p) : t('voice.will_select', p)
    }
    case 'setting':
      if (step.key === 'theme') return t(`voice.setting_theme_${step.value}`)
      return step.value === 'next' ? t('voice.setting_language_next') : t(`voice.setting_language_${step.value}`)
  }
}

/** The control that hosts a setting on this screen (`data-voice-setting`),
 *  when it is drawn and visible; never one inside the voice panel. */
function settingControl(key: SettingStep['key']): HTMLElement | null {
  const el = document.querySelector<HTMLElement>(`[data-voice-setting="${key}"]`)
  if (!el || el.closest('[data-voice-ui]')) return null
  return el.getClientRects().length ? el : null
}

function blockedMessage(reason: Extract<StepGate, { gate: 'blocked' }>['reason'], name: string, t: T): string {
  switch (reason) {
    case 'danger':      return t('voice.blocked_danger', { name })
    case 'password':    return t('voice.blocked_password')
    case 'iframe':      return t('voice.blocked_iframe')
    case 'disabled':    return t('voice.blocked_disabled', { name })
    case 'unsupported': return t('voice.blocked_unsupported', { name })
  }
}

// ── Bringing a follow-up's subject into view ─────────────────────────────────

/** The row or card a node belongs to: highlighting a whole row says more
 *  than ringing one word in it. */
function rowOf(node: HTMLElement): HTMLElement {
  return node.closest<HTMLElement>('tr,[role="row"],[role="option"],li,[data-voice-scope]') ?? node
}

const foldText = (s: string) =>
  s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim()

/** The subject's row on this screen: a scanned control that names it (its
 *  name, or the row/card it sits in), else the first short piece of text in
 *  the page content that contains it. Never inside the voice panel or the
 *  navigation. */
function findSubjectNode(text: string): HTMLElement | null {
  const { elements, byRef } = scanUi()
  const hit = bestSubjectMatch(elements, text)
  const node = hit ? byRef.get(hit.r) : null
  if (node && !node.closest('nav,aside,[data-voice-ui]')) return rowOf(node)
  const root = document.querySelector<HTMLElement>('.page-content') ?? document.body
  const want = foldText(text)
  if (!want) return null
  const all = root.querySelectorAll<HTMLElement>('td,th,li,p,span,div,h2,h3,h4,strong,b,a,[role="option"],[role="cell"]')
  for (const el of Array.from(all)) {
    if (el.children.length > 3 || el.closest('nav,[data-voice-ui],[aria-hidden="true"]')) continue
    const own = foldText(el.textContent ?? '')
    if (own.length > want.length + 80 || !own.includes(want)) continue
    if (!el.getClientRects().length) continue
    return rowOf(el)
  }
  return null
}

/**
 * After a follow-up opened a screen: wait for the subject to appear (the
 * screen loads its data after the route renders), then scroll it to the
 * middle and ring it. True when it was found; false after `timeoutMs`, so
 * the panel can say it is not on screen rather than pretend.
 */
export async function focusSubject(text: string, aborted: () => boolean, timeoutMs = 5000): Promise<boolean> {
  const start = Date.now()
  while (Date.now() - start < timeoutMs) {
    if (aborted()) return false
    const el = findSubjectNode(text)
    if (el) {
      await bringIntoView(el)
      void highlight(el)
      return true
    }
    await sleep(300)
  }
  return false
}

// ── Running ──────────────────────────────────────────────────────────────────

/**
 * Runs `steps` in order. Stops at the first step that cannot run (element
 * gone, blocked, declined): later steps were planned assuming it happened.
 */
export async function runSteps(steps: VoiceStep[], snap: ScanSnapshot, deps: ExecDeps): Promise<RunOutcome> {
  const { t } = deps
  for (const step of steps) {
    if (deps.aborted()) return { status: 'aborted' }

    if (step.op === 'navigate') {
      deps.report(describeStep(step, snap, null, deps))
      if (currentPath() !== step.path.split('?')[0]) {
        deps.push(step.path)
        if (!(await waitForRoute(step.path))) return { status: 'failed', message: t('voice.failed_navigation') }
      }
      continue
    }
    if (step.op === 'back') {
      deps.report(describeStep(step, snap, null, deps))
      const before = currentPath()
      deps.back()
      const start = Date.now()
      while (currentPath() === before && Date.now() - start < 1500) await sleep(60)
      await waitForDomQuiet(300)
      continue
    }
    if (step.op === 'scroll' && !('ref' in step)) {
      deps.report(describeStep(step, snap, null, deps))
      scrollPage(step.to)
      await sleep(prefersReducedMotion() ? 0 : 350)
      continue
    }
    if (step.op === 'setting') {
      // Where it is set, when this screen draws it ("ve a cambiar el tema"
      // opened it): shown and ringed, then applied — the user sees which
      // control changed. Elsewhere it is applied in place.
      const control = settingControl(step.key)
      if (control) {
        deps.report(describeStep(step, snap, control, deps))
        await bringIntoView(control)
        await highlight(control)
        if (deps.aborted()) return { status: 'aborted' }
      }
      deps.report(deps.applySetting(step))
      // A new language re-renders the whole app; let it settle before the
      // next step (or the next part of a chained command) scans it.
      await sleep(80)
      await waitForDomQuiet(200, 2500)
      continue
    }

    const ref = step.ref
    let el = findElement(ref, snap)
    if (!el) {
      return { status: 'failed', message: t('voice.failed_not_found', { name: nameFor(ref, snap, null).name }) }
    }
    const { name } = nameFor(ref, snap, el)
    let gate = gateFor(step, el)

    if (gate.gate === 'blocked') {
      // Show the user where it is, so "press it yourself" has a target.
      await bringIntoView(el)
      void highlight(el)
      return { status: 'blocked', message: blockedMessage(gate.reason, name, t) }
    }

    await bringIntoView(el)
    await highlight(el)

    if (gate.gate === 'confirm') {
      // The ring stays on while the question is open, so "Voy a pulsar X"
      // always points at the X it means.
      const marked = el
      marked.classList.add('voice-target')
      let ok = false
      try { ok = await deps.confirm(describeStep(step, snap, el, deps, 'will')) }
      finally { marked.classList.remove('voice-target') }
      if (!ok) return { status: 'cancelled' }
      if (deps.aborted()) return { status: 'aborted' }
      // The screen may have changed while the question was open: find the
      // element again and pass it through the gate once more.
      el = findElement(ref, snap)
      if (!el) return { status: 'failed', message: t('voice.failed_not_found', { name }) }
      gate = gateFor(step, el)
      if (gate.gate === 'blocked') return { status: 'blocked', message: blockedMessage(gate.reason, name, t) }
      deps.report(describeStep(step, snap, el, deps))
    } else {
      deps.report(describeStep(step, snap, el, deps))
    }

    const before = currentPath()
    if (step.op === 'scroll') {
      // Already brought into view above.
    } else if (step.op === 'click') {
      el.click()
    } else if (step.op === 'fill') {
      const control = controlOf(el) as HTMLInputElement | HTMLTextAreaElement
      control.focus()
      setNativeValue(control, step.text)
    } else if (step.op === 'select') {
      const control = controlOf(el) as HTMLSelectElement
      const opt = optionFor(control, step.option)
      if (!opt) return { status: 'failed', message: t('voice.failed_option', { option: step.option, name }) }
      setNativeValue(control, opt.value)
    }

    // Let the screen react (a modal opens, a list filters, a link navigates)
    // before the next step looks for its element.
    await sleep(80)
    if (currentPath() !== before) await waitForDomQuiet(300)
    else await waitForDomQuiet(200, 2500)
  }
  return { status: 'done' }
}
