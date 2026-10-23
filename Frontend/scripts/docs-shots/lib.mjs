// Screenshots for the help center's screen-by-screen tutorials, taken from the
// real app against the seeded demo tenant (backend/scripts/seed_demo*.py).
//
//   import { openApp, capture } from './lib.mjs'
//   const app = await openApp({ lang: 'es' })            // signed in as the demo admin
//   await app.go('/pedidos')
//   const size = await capture(app.page, 'es', 'pedidos-01-lista')            // whole viewport
//   const s2 = await capture(app.page, 'es', 'pedidos-02-filtro', { selector: 'main' })
//   await app.close()
//
// Files land in Frontend/public/docs-img/<lang>/<name>.png and `capture`
// returns [width, height]: that pair is the `size` of the doc's `img` block.
//
// Environment: DOCS_APP_URL (default http://localhost:5000), DOCS_EMAIL /
// DOCS_PASSWORD (default the seeded demo admin). Runs headless at 1440x900 and
// device scale 2, so text stays sharp in the PDF manual too.
import { chromium } from 'playwright'
import { mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
export const OUT_ROOT = join(HERE, '..', '..', 'public', 'docs-img')
export const BASE = process.env.DOCS_APP_URL || 'http://localhost:5000'
const EMAIL = process.env.DOCS_EMAIL || 'demo@faro.app'
const PASSWORD = process.env.DOCS_PASSWORD || 'demo1234'

/** Wait until the app has settled: no spinner, no skeleton, network quiet. */
export async function settle(page, ms = 600) {
  await page.waitForLoadState('networkidle', { timeout: 60_000 }).catch(() => {})
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"], .animate-pulse, [data-loading="true"]'),
    null, { timeout: 20_000 }).catch(() => {})
  await page.waitForTimeout(ms)
}

/**
 * A browser signed in to the app in one language. `role` picks another seeded
 * user (analyst: compras@faro.app, viewer: bodega@faro.app) when a screen looks
 * different by role; they share the demo password.
 */
export async function openApp({ lang = 'es', email = EMAIL, password = PASSWORD, width = 1440, height = 900,
                                signIn = true } = {}) {
  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, locale: lang === 'en' ? 'en-US' : 'es-CR' })
  // Tours and one-time banners would cover the screen in every capture.
  await context.addInitScript(([l]) => {
    try {
      localStorage.setItem('lang', l)
      // The first-visit storage notice (lib/consent.ts NOTICE_KEY), marked seen:
      // necessary storage only, nothing granted, as a real visitor who closed it.
      localStorage.setItem('stockai_storage_notice', JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
      // Every guided tour marked seen (contexts/TourContext.tsx SEEN_KEY), so
      // none opens over a capture. A tour added later: add its id here.
      localStorage.setItem('fp_tours_seen', JSON.stringify([
        'analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1', 'inventory-v5',
        'pedidos-v2', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3', 'skus-v3', 'suppliers-v2', 'users-v3',
        'quickStart-v4']))
    } catch { /* storage blocked */ }
  }, [lang])
  const page = await context.newPage()
  const go = async (path, { wait = 600 } = {}) => {
    const sep = path.includes('?') ? '&' : '?'
    await page.goto(`${BASE}${path}${sep}lang=${lang}`, { waitUntil: 'domcontentloaded', timeout: 120_000 })
    await settle(page, wait)
  }
  if (signIn) {
    await page.goto(`${BASE}/login?lang=${lang}`, { waitUntil: 'networkidle', timeout: 120_000 })
    await page.fill('input[type=email]', email)
    await page.fill('input[type=password]', password)
    await Promise.all([
      page.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 120_000 }),
      page.click('form button[type=submit]'),
    ])
    await settle(page)
  }
  return { browser, context, page, go, close: () => browser.close() }
}

/**
 * Save a PNG and return its [width, height] in pixels.
 * opts.selector: capture one element (scrolled into view) instead of the viewport.
 * opts.fullPage: the whole scrollable page.
 */
export async function capture(page, lang, name, opts = {}) {
  const file = join(OUT_ROOT, lang, `${name}.png`)
  mkdirSync(dirname(file), { recursive: true })
  let buf
  if (opts.selector) {
    const el = page.locator(opts.selector).first()
    await el.scrollIntoViewIfNeeded().catch(() => {})
    await page.waitForTimeout(200)
    buf = await el.screenshot({ path: file })
  } else {
    buf = await page.screenshot({ path: file, fullPage: !!opts.fullPage })
  }
  // PNG IHDR: width and height are big-endian at bytes 16..23.
  return [buf.readUInt32BE(16), buf.readUInt32BE(20)]
}
