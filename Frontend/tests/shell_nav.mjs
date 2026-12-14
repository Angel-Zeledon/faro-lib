/**
 * The app shell, per device (responsive wave, Task 3).
 *
 * `responsive.mjs` measures geometry (is there a rail of 64 to 80 px at 768?).
 * This suite uses the navigation:
 *   - phone (390):    bottom tab bar, a search button in the top bar and a
 *                     search row in "Más" that opens the command palette;
 *   - tablet (768, 1024): the 72 px rail owns the left edge, the content takes
 *                     every other pixel, "Más" opens the 280 px drawer, which
 *                     traps Tab, closes on Esc and gives focus back;
 *   - desktop (1440): the 220 px sidebar, and a visible search field with the
 *                     Ctrl K hint.
 * Every tier opens the same palette from its visible search button.
 *
 * Run:  SMOKE_BASE=http://localhost:5113 node Frontend/tests/shell_nav.mjs
 */
import { chromium } from 'playwright'
import { createReporter, login, visit } from './lib/harness.mjs'

const { group, check, report } = createReporter()
const SEARCH_LABEL = /Buscar producto o pantalla|Search a product or screen/i
const PALETTE_INPUT = 'input[name="sku_search"]'

const browser = await chromium.launch()

async function open(width, height, touch) {
  const ctx = await browser.newContext({
    viewport: { width, height }, hasTouch: touch, isMobile: touch, locale: 'es-CR',
  })
  await ctx.addInitScript(() => {
    try { sessionStorage.setItem('stockai_intro_seen', '1') } catch { /* storage unavailable */ }
    // Where the content starts the moment the shell first exists, before the
    // tier hook has had a chance to run: the first paint must already be right.
    new MutationObserver((_, o) => {
      const m = document.querySelector('.main-content')
      if (m) { window.__firstLeft = m.getBoundingClientRect().left; o.disconnect() }
    }).observe(document, { childList: true, subtree: true })
  })
  const page = await ctx.newPage()
  await login(page)
  await visit(page, '/compras')
  return { ctx, page }
}

const box = (page, sel) => page.evaluate((s) => {
  const el = [...document.querySelectorAll(s)].find((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 })
  if (!el) return null
  const r = el.getBoundingClientRect()
  return { x: r.x, y: r.y, w: r.width, h: r.height }
}, sel)

async function paletteOpensFrom(page, button) {
  await button.click()
  const opened = await page.locator(PALETTE_INPUT).first().isVisible({ timeout: 8000 }).catch(() => false)
  await page.keyboard.press('Escape')
  await page.waitForTimeout(400)
  return opened
}

try {
  // ── Phone ──────────────────────────────────────────────────────────────────
  {
    group('phone 390')
    const { ctx, page } = await open(390, 844, true)
    check(await page.evaluate(() => window.__firstLeft) === 0, 'first paint: content starts at the left edge')
    check(await page.evaluate(() => getComputedStyle(document.querySelector('.page-content')).paddingLeft) === '12px', 'phone page padding comes from CSS')
    check(await box(page, '[data-mobile-tabbar]') !== null, 'bottom tab bar is drawn')
    check(await box(page, '[data-nav-rail]') === null, 'no rail')
    check(await box(page, '.app-shell > aside') === null, 'no sidebar')
    const search = page.locator('header').getByRole('button', { name: SEARCH_LABEL })
    const b = await box(page, 'header button[aria-label*="Buscar producto"], header button[aria-label*="Search a product"]')
    check(b && b.w >= 44 && b.h >= 44, 'top bar has a 44 px search button', JSON.stringify(b))
    check(await paletteOpensFrom(page, search), 'the search button opens the command palette')
    // Más sheet: a search row first.
    await page.locator('[data-mobile-tabbar] button').last().click()
    await page.waitForTimeout(700)
    const row = page.getByRole('dialog').getByRole('button', { name: SEARCH_LABEL })
    check(await row.isVisible().catch(() => false), '"Más" has a search row')
    await row.click()
    check(await page.locator(PALETTE_INPUT).first().isVisible({ timeout: 8000 }).catch(() => false), 'the search row opens the palette')
    await page.keyboard.press('Escape')
    const labels = await page.evaluate(() => [...document.querySelectorAll('[data-mobile-tabbar] a, [data-mobile-tabbar] button')]
      .map((el) => parseFloat(getComputedStyle(el).fontSize)))
    check(labels.length > 0 && labels.every((f) => f >= 12), 'tab labels are at least 12 px', labels.join(','))
    await ctx.close()
  }

  // ── Tablet ─────────────────────────────────────────────────────────────────
  for (const [w, h] of [[768, 1024], [1024, 768]]) {
    group(`tablet ${w}`)
    const { ctx, page } = await open(w, h, true)
    check(await page.evaluate(() => window.__firstLeft) === 72, 'first paint: content already starts at 72 px')
    const rail = await box(page, '[data-nav-rail]')
    check(rail && Math.abs(rail.w - 72) <= 1 && rail.x === 0, 'a 72 px rail on the left edge', JSON.stringify(rail))
    check(await box(page, '[data-mobile-tabbar]') === null, 'no bottom tab bar')
    check(await box(page, '.app-shell > aside') === null, 'no sidebar column')
    const main = await box(page, '.main-content')
    check(main && Math.abs(main.w - (w - 72)) <= 1, 'content takes every pixel the rail does not', JSON.stringify(main))
    const item = await box(page, '[data-nav-rail] a')
    check(item && item.h >= 56, 'rail items are 56 px tall', JSON.stringify(item))
    const search = page.locator('header').getByRole('button', { name: SEARCH_LABEL })
    const sb = await box(page, 'header button[aria-label*="Buscar producto"], header button[aria-label*="Search a product"]')
    check(sb && sb.h >= 44, 'the top bar has a 44 px search field', JSON.stringify(sb))
    check(await paletteOpensFrom(page, search), 'the top bar search opens the palette')
    const railSearch = page.locator('[data-nav-rail]').getByRole('button', { name: SEARCH_LABEL })
    check(await paletteOpensFrom(page, railSearch), 'the rail search opens the palette')
    check(!(await page.getByText(/^\d{1,2}:\d{2}\s?[AP]M$/).first().isVisible().catch(() => false)), 'no clock below 1280')

    // The drawer.
    const more = page.locator('[data-nav-rail] button[aria-haspopup="dialog"]')
    await more.click()
    const drawer = page.getByRole('dialog').filter({ has: page.locator('nav') }).first()
    await drawer.waitFor({ state: 'visible', timeout: 8000 })
    await page.waitForTimeout(600)
    const d = await box(page, 'aside[role="dialog"]')
    check(d && Math.abs(d.w - 280) <= 1, 'the drawer is 280 px wide', JSON.stringify(d))
    const inside = () => page.evaluate(() => !!document.activeElement?.closest('aside[role="dialog"]'))
    check(await inside(), 'focus moves into the drawer')
    let stayed = true
    for (let i = 0; i < 40; i++) { await page.keyboard.press('Tab'); if (!(await inside())) { stayed = false; break } }
    check(stayed, 'Tab stays inside the drawer')
    stayed = true
    for (let i = 0; i < 5; i++) { await page.keyboard.press('Shift+Tab'); if (!(await inside())) { stayed = false; break } }
    check(stayed, 'Shift+Tab stays inside the drawer')
    await page.keyboard.press('Escape')
    await page.waitForTimeout(500)
    check(await box(page, 'aside[role="dialog"]') === null, 'Esc closes the drawer')
    check(await page.evaluate(() => document.activeElement?.getAttribute('aria-haspopup') === 'dialog'), 'focus returns to "Más"')
    // Keyboard focus on a rail item shows a visible ring.
    await page.locator('[data-nav-rail] a').first().focus()
    await page.keyboard.press('Shift+Tab')
    await page.keyboard.press('Tab')
    const ring = await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return `${s.outlineStyle} ${s.outlineWidth}` })
    check(ring === 'solid 2px', 'a focused rail item shows a 2 px ring', ring)
    await more.click()
    await page.waitForTimeout(500)
    // The backdrop is the left-over strip to the right of the drawer.
    await page.mouse.click(w - 20, h / 2)
    await page.waitForTimeout(500)
    check(await box(page, 'aside[role="dialog"]') === null, 'a tap on the backdrop closes the drawer')
    await more.click()
    await page.waitForTimeout(500)
    await page.locator('aside[role="dialog"] a[href="/inventario"]').first().click()
    await page.waitForURL('**/inventario', { timeout: 30000 }).catch(() => {})
    await page.waitForTimeout(500)
    check(await box(page, 'aside[role="dialog"]') === null, 'navigating closes the drawer')
    await ctx.close()
  }

  // ── Desktop ────────────────────────────────────────────────────────────────
  {
    group('desktop 1440')
    const { ctx, page } = await open(1440, 900, false)
    check(await page.evaluate(() => window.__firstLeft) === 220, 'first paint: content already starts at 220 px')
    const side = await box(page, '.app-shell > aside')
    check(side && Math.abs(side.w - 220) <= 1, 'the 220 px sidebar', JSON.stringify(side))
    check(await box(page, '[data-nav-rail]') === null, 'no rail')
    check(await box(page, '[data-mobile-tabbar]') === null, 'no tab bar')
    const search = page.locator('header').getByRole('button', { name: SEARCH_LABEL })
    check(await search.isVisible(), 'the top bar has a visible search field')
    check((await search.innerText()).includes('Ctrl K'), 'it carries the Ctrl K hint')
    check(await paletteOpensFrom(page, search), 'it opens the command palette')
    await page.keyboard.press('Control+k')
    check(await page.locator(PALETTE_INPUT).first().isVisible({ timeout: 8000 }).catch(() => false), 'Ctrl K still opens the palette')
    await page.keyboard.press('Escape')
    await ctx.close()
  }

  // ── The window changes tier ────────────────────────────────────────────────
  {
    group('resize')
    const { ctx, page } = await open(1440, 900, false)
    await page.setViewportSize({ width: 900, height: 800 })
    await page.waitForSelector('[data-nav-rail]', { timeout: 8000 }).catch(() => {})
    check(await box(page, '[data-nav-rail]') !== null && await box(page, '.app-shell > aside') === null, '1440 to 900 swaps the sidebar for the rail')
    await page.setViewportSize({ width: 390, height: 800 })
    await page.waitForSelector('[data-mobile-tabbar]', { timeout: 8000 }).catch(() => {})
    check(await box(page, '[data-mobile-tabbar]') !== null && await box(page, '[data-nav-rail]') === null, '900 to 390 swaps the rail for the tab bar')
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.waitForTimeout(800)
    check(await box(page, '.app-shell > aside') !== null, 'and back to the sidebar')
    await ctx.close()
  }
} finally {
  await browser.close()
}
process.exit(report())
