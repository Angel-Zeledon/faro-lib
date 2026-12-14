/**
 * In-page measurements for the responsive suite (`tests/responsive.mjs`), and
 * for the wave-close verification (plan Task 27), which reuses them.
 *
 * Every function here runs INSIDE the page via `page.evaluate`, so each is
 * self-contained: it cannot close over anything in this module (Playwright
 * serialises the function source). That is why the small helpers are repeated
 * inside each function instead of shared.
 *
 * Nothing here asserts or prints. Each returns `{ ok, detail }`, or a map of
 * check id to that, and the suite decides what a failure means (new bug, or an
 * entry of KNOWN_FAILURES).
 *
 * Acceptance criteria: docs/specs/2026-12-14-responsive-mobile-tablet.md §10.
 */

/** Every check id, in the order they are reported. Also the keys of KNOWN_FAILURES. */
export const CHECK_IDS = [
  'overflow', 'cut', 'tap-primary', 'tap-min', 'text', 'input-zoom',
  'dialog', 'covered', 'notice', 'nav', 'hover-only', 'cls',
]

/** Widths: phone, phone, tablet portrait, tablet landscape, desktop. */
export const WIDTHS = [
  { w: 360, h: 740, mobile: true, touch: true },
  { w: 390, h: 844, mobile: true, touch: true },
  { w: 768, h: 1024, mobile: true, touch: true },
  { w: 1024, h: 768, mobile: false, touch: true },
  { w: 1440, h: 900, mobile: false, touch: false },
]

/** Which checks mean something at a width. A check that is not applicable is
 *  not reported (a passing line that measured nothing would be noise). */
export function appliesAt(id, width) {
  switch (id) {
    case 'tap-primary': case 'tap-min': case 'text': case 'hover-only': return width <= 1024
    case 'input-zoom': return width <= 1024   // 16 px is asserted at phone widths inside; number/inputmode at all <= 1024
    case 'cls': return width === 390 || width === 768
    default: return true
  }
}

// ── Page-load checks (one evaluate per route × width) ────────────────────────

/**
 * Runs every check that needs only the settled page.
 * `opts`: `{ width, shell }` — `shell` is false on public pages (no tab bar,
 * no rail, no `.page-content`).
 * Returns `{ [checkId]: { ok, detail } }` for: overflow, cut, tap-primary,
 * tap-min, text, input-zoom, notice, nav, hover-only. (`dialog`, `covered`
 * and `cls` come from their own functions.)
 */
export function pageChecks(opts) {
  const { width, shell } = opts
  // The device width, not `innerWidth`: on a phone a page wider than the screen makes the
  // browser widen the layout viewport (innerWidth grows with the overflow), which would hide it.
  const vw = width
  const de = document.documentElement
  const pc = document.querySelector('.page-content')
  const out = {}
  const fmt = (list, n = 4) => list.slice(0, n).join('; ') + (list.length > n ? `; +${list.length - n} more` : '')

  const desc = (el) => {
    const label = (el.getAttribute('aria-label') || el.innerText || el.value ||
      el.getAttribute('title') || el.getAttribute('placeholder') || '').replace(/\s+/g, ' ').trim().slice(0, 28)
    const cls = (typeof el.className === 'string' ? el.className : '').split(' ').filter(Boolean).slice(0, 1).join('.')
    return `${el.tagName.toLowerCase()}${cls ? '.' + cls : ''}${label ? ` "${label}"` : ''}`
  }
  const visible = (el) => {
    const r = el.getBoundingClientRect()
    if (r.width === 0 || r.height === 0) return false
    const s = getComputedStyle(el)
    return s.visibility !== 'hidden' && s.display !== 'none'
  }
  const hiddenByAria = (el) => !!el.closest('[aria-hidden="true"], [inert]')
  const isVisuallyHidden = (r) => r.width <= 1 || r.height <= 1

  // overflow (AC1)
  {
    const docOv = de.scrollWidth - vw
    const pcOv = pc ? pc.scrollWidth - pc.clientWidth : 0
    // Pages without the shell can hide document overflow (`overflow-x: hidden` on html/body),
    // so also take the widest box that is not inside a clipping or scrolling ancestor.
    let widest = 0
    if (!pc) {
      for (const el of document.body.querySelectorAll('*')) {
        const r = el.getBoundingClientRect()
        if (r.width === 0 || r.height === 0 || r.width <= 1 || r.right <= vw) continue
        if (el.closest('[aria-hidden="true"]')) continue
        let clipped = false
        for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
          if (getComputedStyle(a).overflowX !== 'visible') { clipped = true; break }
        }
        if (!clipped) widest = Math.max(widest, Math.round(r.right - vw))
      }
    }
    const ok = docOv <= 0 && pcOv <= 1 && widest <= 1
    out.overflow = { ok, detail: ok ? '' : `document +${docOv}px, .page-content +${pcOv}px${widest > 1 ? `, widest box +${widest}px` : ''}` }
  }

  // cut (AC2)
  {
    const offenders = []
    const seen = new Set()
    for (const el of document.body.querySelectorAll('*')) {
      if (['SCRIPT', 'STYLE', 'NOSCRIPT', 'LINK', 'META', 'TEMPLATE'].includes(el.tagName)) continue
      const r = el.getBoundingClientRect()
      if (r.width === 0 || r.height === 0 || isVisuallyHidden(r)) continue
      if (r.right <= vw + 1 && r.left >= -1) continue
      if (hiddenByAria(el) || el.closest('[data-scroll-x]')) continue
      const s = getComputedStyle(el)
      if (s.visibility === 'hidden' || s.display === 'none' || parseFloat(s.opacity) === 0) continue
      // Report the outermost offender only: a cut card makes all its children "cut".
      const p = el.parentElement
      if (p && seen.has(p)) { seen.add(el); continue }
      seen.add(el)
      offenders.push(`${desc(el)} ${Math.round(r.left)}..${Math.round(r.right)}`)
    }
    out.cut = { ok: offenders.length === 0, detail: offenders.length ? `${offenders.length} past the edge: ${fmt(offenders)}` : '' }
  }

  // tap-primary (AC3) and tap-min (AC4)
  const interactive = 'a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=tab], [role=link], [role=menuitem], [role=checkbox], [role=switch], [role=radio], summary'
  const controls = [...document.querySelectorAll(interactive)].filter((el) => {
    if (!visible(el) || hiddenByAria(el) || el.disabled) return false
    const r = el.getBoundingClientRect()
    if (isVisuallyHidden(r)) return false
    if (el.tagName === 'INPUT' && el.type === 'file') return false
    return true
  })
  if (width <= 1024) {
    const primarySel = '[data-mobile-tabbar], header, [data-sticky-actions], [role=dialog], [data-primary-action], [data-nav-rail]'
    const bad44 = [], bad24 = []
    for (const el of controls) {
      const r = el.getBoundingClientRect()
      const m = Math.min(r.width, r.height)
      const dim = `${Math.round(r.width)}x${Math.round(r.height)}`
      if (el.closest(primarySel) && m < 43.5) bad44.push(`${desc(el)} ${dim}`)
      // Inline text links inside running text are exempt (WCAG 2.5.8).
      if (el.tagName === 'A' && getComputedStyle(el).display === 'inline' && el.closest('p, li')) continue
      let box = r
      if (el.tagName === 'INPUT' && /^(checkbox|radio)$/.test(el.type) && el.closest('label')) box = el.closest('label').getBoundingClientRect()
      if (Math.min(box.width, box.height) < 23.5) bad24.push(`${desc(el)} ${dim}`)
    }
    out['tap-primary'] = { ok: bad44.length === 0, detail: bad44.length ? `${bad44.length} under 44px: ${fmt(bad44)}` : '' }
    out['tap-min'] = { ok: bad24.length === 0, detail: bad24.length ? `${bad24.length} under 24px: ${fmt(bad24)}` : '' }
  }

  // text (AC5)
  if (width <= 1024) {
    const small = []
    const counted = new Set()
    const tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
    while (tw.nextNode()) {
      const n = tw.currentNode
      if (!n.textContent.trim()) continue
      const p = n.parentElement
      if (!p || counted.has(p) || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'OPTION'].includes(p.tagName)) continue
      counted.add(p)
      if (!visible(p)) continue
      const fs = parseFloat(getComputedStyle(p).fontSize)
      if (fs < 12) small.push(`${fs}px "${n.textContent.trim().slice(0, 22)}"`)
    }
    out.text = { count: small.length, ok: small.length === 0, detail: small.length ? `${small.length} elements under 12px: ${fmt(small, 3)}` : '' }
  }

  // input-zoom (AC6)
  if (width <= 1024) {
    const fields = [...document.querySelectorAll('input, select, textarea')].filter((el) => {
      if (!visible(el) || hiddenByAria(el)) return false
      return !(el.tagName === 'INPUT' && /^(hidden|checkbox|radio|range|file|button|submit|reset|image|color)$/.test(el.type))
    })
    const problems = []
    for (const el of fields) {
      if (width <= 500) {
        const fs = parseFloat(getComputedStyle(el).fontSize)
        if (fs < 16) problems.push(`${desc(el)} ${fs}px`)
      }
      if (el.tagName === 'INPUT' && el.type === 'number' && !el.getAttribute('inputmode')) problems.push(`${desc(el)} type=number without inputmode`)
    }
    out['input-zoom'] = { ok: problems.length === 0, detail: problems.length ? `${problems.length}: ${fmt(problems)}` : '' }
  }

  // notice (AC9)
  {
    const text = document.body.innerText || ''
    // The whole sentence, not the fragment: `mobile.opens_desktop_screen` (voice) also says "pensada para computadora".
    const hit = /Esta vista está pensada para computadora|This screen is designed for a computer|Esta tela foi pensada para computador/i.test(text)
    out.notice = { ok: !hit, detail: hit ? 'DesktopOnlyNotice is rendered' : '' }
  }

  // nav (AC10)
  if (shell) {
    const box = (sel) => {
      const el = [...document.querySelectorAll(sel)].find(visible)
      return el ? el.getBoundingClientRect() : null
    }
    const tabbar = box('[data-mobile-tabbar]')
    const rail = box('[data-nav-rail]')
    // The desktop sidebar is the shell's own <aside> (`.app-shell > aside`, AppShell.tsx).
    // Absent on the narrow shell; an off-canvas drawer (left < 0) does not count.
    const sidebar = [...document.querySelectorAll('.app-shell > aside')].filter(visible).map((a) => a.getBoundingClientRect())
      .find((r) => r.right > 0 && r.left >= -1) || null
    const problems = []
    if (width <= 500) {
      if (!tabbar) problems.push('no tab bar')
      if (sidebar) problems.push('sidebar is present')
    } else if (width <= 1024) {
      if (!rail) problems.push('no nav rail')
      else if (rail.width < 64 || rail.width > 80) problems.push(`rail is ${Math.round(rail.width)}px wide`)
      if (tabbar) problems.push('tab bar is present')
    } else {
      const collapsed = localStorage.getItem('fp_sidebar_collapsed') === '1'
      const want = collapsed ? 48 : 220
      if (!sidebar) problems.push('no sidebar')
      else if (Math.abs(sidebar.width - want) > 1) problems.push(`sidebar is ${Math.round(sidebar.width)}px, want ${want}`)
      if (tabbar) problems.push('tab bar is present')
    }
    out.nav = { ok: problems.length === 0, detail: problems.join('; ') }
  }

  // hover-only (AC11)
  if (width <= 1024) {
    const hidden = []
    for (const el of controls) {
      // A closed menu or drawer is faded out AND not clickable; that is hiding, not a hover reveal.
      if (getComputedStyle(el).pointerEvents === 'none') continue
      let eff = 1
      for (let a = el; a && a !== document.documentElement; a = a.parentElement) eff *= parseFloat(getComputedStyle(a).opacity)
      if (eff < 0.01) hidden.push(desc(el))
    }
    out['hover-only'] = { ok: hidden.length === 0, detail: hidden.length ? `${hidden.length} at opacity 0: ${fmt(hidden)}` : '' }
  }

  return out
}

// ── covered (AC8) ────────────────────────────────────────────────────────────

/** Scrolls the content to its end, then compares the last focusable element
 *  with the highest fixed bar at the bottom of the screen. */
export async function coveredCheck() {
  const vw = window.innerWidth, vh = window.innerHeight
  const pc = document.querySelector('.page-content')
  if (!pc) return { ok: true, detail: 'no .page-content' }
  pc.scrollTop = pc.scrollHeight
  window.scrollTo(0, document.documentElement.scrollHeight)
  await new Promise((r) => setTimeout(r, 400))
  const vis = (el) => {
    const r = el.getBoundingClientRect()
    if (r.width === 0 || r.height === 0) return false
    const s = getComputedStyle(el)
    return s.visibility !== 'hidden' && s.display !== 'none'
  }
  const bars = []
  for (const el of document.body.querySelectorAll('*')) {
    const s = getComputedStyle(el)
    if (s.position !== 'fixed' && s.position !== 'sticky') continue
    if (!vis(el) || el.closest('[aria-hidden="true"]')) continue
    const r = el.getBoundingClientRect()
    if (r.height < 20 || r.width < vw * 0.5) continue
    if (r.top < vh / 2 || r.bottom < vh - 100 || r.top >= vh) continue     // not a bottom bar
    if (r.width * r.height > vw * vh * 0.6) continue                        // full-screen overlay, not a bar
    bars.push({ el, top: r.top })
  }
  if (!bars.length) return { ok: true, detail: '' }
  const barTop = Math.min(...bars.map((b) => b.top))
  const sel = 'a[href], button, input:not([type=hidden]), select, textarea, [tabindex]:not([tabindex="-1"]), [role=button]'
  // The lowest control that starts on screen. One further down is inside an inner
  // scroller or off the page, and a bar cannot cover what is not on screen.
  const focusables = [...pc.querySelectorAll(sel)].filter((el) => {
    if (!vis(el) || el.disabled) return false
    const r = el.getBoundingClientRect()
    if (r.top >= vh || r.bottom <= 0 || r.width <= 1 || r.height <= 1) return false
    for (let a = el; a && a !== pc; a = a.parentElement) if (getComputedStyle(a).position === 'fixed') return false
    // A control that lives IN a bar is the bar's own; only content the bar covers counts.
    if (bars.some((b) => b.el.contains(el))) return false
    return true
  })
  if (!focusables.length) return { ok: true, detail: '' }
  const last = focusables.reduce((a, b) => (b.getBoundingClientRect().bottom > a.getBoundingClientRect().bottom ? b : a))
  const lr = last.getBoundingClientRect()
  const name = (last.getAttribute('aria-label') || last.innerText || last.tagName).replace(/\s+/g, ' ').trim().slice(0, 28)
  const ok = lr.bottom <= barTop + 1
  return { ok, detail: ok ? '' : `last control "${name}" ends at ${Math.round(lr.bottom)}px, bar starts at ${Math.round(barTop)}px` }
}

// ── dialogs (AC7) and the checks an opened overlay adds ──────────────────────

/** Marks the overlays currently on screen, so the next call sees only new ones. */
export function snapshotOverlays() {
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' }
  const cands = [...document.querySelectorAll('[role=dialog], [aria-modal=true], [role=menu], [role=listbox]')].filter(vis)
  // 23 files hand-roll `position: fixed` overlays, many without a role, so a
  // fixed box of any z-index counts, as does an absolute one that is layered.
  const floats = [...document.querySelectorAll('body *')].filter((el) => {
    const s = getComputedStyle(el)
    if (s.position !== 'fixed' && !(s.position === 'absolute' && parseInt(s.zIndex || '0', 10) >= 50)) return false
    const r = el.getBoundingClientRect()
    return vis(el) && r.width > 150 && r.height > 80
  })
  window.__respSeen = new Set([...cands, ...floats])
  return window.__respSeen.size
}

/**
 * Geometry of every overlay that appeared since `snapshotOverlays`, plus the
 * horizontal cut and the 44 px rule inside it.
 * Returns `{ found, dialog, cut, tapPrimary }` where each of the last three is
 * `{ ok, detail }`; `found` is how many new overlays appeared.
 */
export function overlayChecks(opts) {
  const vw = (opts && opts.width) || innerWidth, vh = innerHeight
  const phone = vw <= 500
  const vis = (el) => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' }
  const before = window.__respSeen || new Set()
  const cands = [...document.querySelectorAll('[role=dialog], [aria-modal=true], [role=menu], [role=listbox]')].filter(vis)
  const floats = [...document.querySelectorAll('body *')].filter((el) => {
    const s = getComputedStyle(el)
    if (s.position !== 'fixed' && !(s.position === 'absolute' && parseInt(s.zIndex || '0', 10) >= 50)) return false
    const r = el.getBoundingClientRect()
    return vis(el) && r.width > 150 && r.height > 80
  })
  let fresh = [...new Set([...cands, ...floats])].filter((el) => !before.has(el))
  // Outermost only: a dialog inside a backdrop is one overlay...
  fresh = fresh.filter((el) => !fresh.some((o) => o !== el && o.contains(el)))
  // ...and a backdrop that fills the screen is not the thing to measure: its panel is.
  const panels = []
  for (const el of fresh) {
    const r = el.getBoundingClientRect()
    const full = r.width >= vw - 1 && r.height >= vh - 1
    if (!full || el.getAttribute('role') === 'dialog' || el.getAttribute('aria-modal') === 'true') { panels.push(el); continue }
    const kids = [...el.querySelectorAll('*')].filter((c) => {
      const cr = c.getBoundingClientRect()
      return vis(c) && cr.width > 150 && cr.height > 80 && !(cr.width >= vw - 1 && cr.height >= vh - 1)
    })
    const top = kids.filter((c) => !kids.some((o) => o !== c && o.contains(c)))
    if (top.length) panels.push(...top)
  }
  fresh = panels
  const label = (el) => `${el.getAttribute('role') || el.tagName.toLowerCase()} "${(el.getAttribute('aria-label') || el.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 24)}"`
  const dlg = [], cut = [], tap = []
  for (const el of fresh) {
    const r = el.getBoundingClientRect()
    const where = label(el)
    if (r.bottom > vh + 1 || r.top < -1) dlg.push(`${where} spans ${Math.round(r.top)}..${Math.round(r.bottom)} of ${vh}`)
    if (r.left < -1 || r.right > vw + 1) cut.push(`${where} spans ${Math.round(r.left)}..${Math.round(r.right)} of ${vw}`)
    const isDialog = el.getAttribute('role') === 'dialog' || el.getAttribute('aria-modal') === 'true'
    if (phone && isDialog && r.width < vw - 1) dlg.push(`${where} is ${Math.round(r.width)}px wide, not full width`)
    // Scroll container: the outermost element inside the overlay that scrolls vertically.
    let scroller = null
    for (const d of [el, ...el.querySelectorAll('*')]) {
      const s = getComputedStyle(d)
      if (/(auto|scroll)/.test(s.overflowY) && d.scrollHeight > d.clientHeight + 2 && d.clientHeight > 0) { scroller = d; break }
    }
    // Truncated text (line-clamp, ellipsis) is meant to be cut, not content that overflows.
    const truncated = (d) => {
      for (let a = d; a && a !== el.parentElement; a = a.parentElement) {
        const s = getComputedStyle(a)
        if (/-webkit-box/.test(s.display) || (s.webkitLineClamp && s.webkitLineClamp !== 'none') || s.textOverflow === 'ellipsis') return true
      }
      return false
    }
    if (scroller) {
      const sr = scroller.getBoundingClientRect()
      if (sr.bottom > vh + 1 || sr.top < -1) dlg.push(`${where} scroll area ${Math.round(sr.top)}..${Math.round(sr.bottom)} leaves the ${vh}px viewport`)
    } else {
      let maxBottom = r.bottom
      for (const d of el.querySelectorAll('*')) {
        if (!vis(d) || truncated(d)) continue
        const dr = d.getBoundingClientRect()
        if (dr.height > 0 && dr.width > 0) maxBottom = Math.max(maxBottom, dr.bottom)
      }
      const overflowY = getComputedStyle(el).overflowY
      const spill = maxBottom - r.bottom
      if (spill > 2) {
        dlg.push(/hidden|clip/.test(overflowY)
          ? `${where} clips ${Math.round(spill)}px of content and nothing scrolls`
          : `${where} content runs ${Math.round(spill)}px past the box (overflow ${overflowY}), ends at ${Math.round(maxBottom)} of ${vh}`)
      }
      const natural = Math.max(el.scrollHeight, maxBottom - r.top)
      if (natural > vh + 1) dlg.push(`${where} content is ${Math.round(natural)}px, taller than the ${vh}px viewport, and nothing scrolls`)
    }
    for (const c of el.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=menuitem], [role=tab]')) {
      if (!vis(c) || c.disabled) continue
      const cr = c.getBoundingClientRect()
      if (cr.width <= 1 || cr.height <= 1) continue
      if (Math.min(cr.width, cr.height) < 43.5) tap.push(`${where} > ${(c.getAttribute('aria-label') || c.innerText || c.tagName).replace(/\s+/g, ' ').trim().slice(0, 20)} ${Math.round(cr.width)}x${Math.round(cr.height)}`)
    }
  }
  const sum = (l) => l.slice(0, 3).join('; ') + (l.length > 3 ? `; +${l.length - 3} more` : '')
  return {
    found: fresh.length,
    dialog: { ok: dlg.length === 0, detail: sum(dlg) },
    cut: { ok: cut.length === 0, detail: sum(cut) },
    tapPrimary: { ok: tap.length === 0, detail: tap.length ? `${tap.length} under 44px: ${sum(tap)}` : '' },
  }
}

// ── cls (AC12) ───────────────────────────────────────────────────────────────

/** Add with `context.addInitScript` so it observes from the first paint. */
export function installClsObserver() {
  window.__cls = 0
  try {
    new PerformanceObserver((list) => {
      for (const e of list.getEntries()) if (!e.hadRecentInput) window.__cls += e.value
    }).observe({ type: 'layout-shift', buffered: true })
  } catch { /* not supported: __cls stays 0 */ }
}

export function readCls() {
  const v = window.__cls || 0
  return { ok: v < 0.1, detail: v < 0.1 ? '' : `CLS ${v.toFixed(3)}`, value: v, count: Math.round(v * 1000) }
}
