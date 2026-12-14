/**
 * Responsive suite: does every screen fit, and work by touch, at 360, 390, 768,
 * 1024 and 1440?
 *
 * The responsive wave (docs/specs/2026-12-14-responsive-mobile-tablet.md, §10)
 * fixes about a hundred defects across 35 routes. Without a measuring stick that
 * runs on every change, each fix is a guess and each regression is invisible
 * until someone opens the app on an iPad. This is that stick: one command, one
 * line per route × width × check, and a list of today's failures that may only
 * shrink.
 *
 * Read-only on purpose. It walks the seeded demo tenant and opens menus, sheets
 * and dialogs only to measure them; nothing is submitted.
 *
 * How a failure is judged (the ratchet):
 *   - a check that fails and is NOT in KNOWN_FAILURES      -> exit 1 (new bug)
 *   - a KNOWN_FAILURES entry that now passes               -> exit 1 ("remove
 *     from KNOWN_FAILURES"), so the list cannot go stale
 *   - a KNOWN_FAILURES entry that still fails              -> reported, not fatal
 * A screen task removes its routes from KNOWN_FAILURES in the commit that fixes
 * them. A task may never add an entry.
 *
 * Run:   node tests/responsive.mjs
 *        SMOKE_BASE=http://localhost:5110 node tests/responsive.mjs
 * Narrow it (same leading-slash rule as all_screens.mjs: Git Bash rewrites a
 * value starting with `/` into a Windows path, so the slash is optional):
 *        SCREENS=compras,inventario WIDTHS=360,1024 CHECKS=overflow,text
 *        SCREENS=precios,login   (public pages work the same way)
 * Other switches:
 *        --write-known      rewrite the KNOWN_FAILURES block from this run (only
 *                           for the baseline; never to hide a new failure)
 *        RESP_INJECT_CSS    CSS injected after the page settles. Test-only, for
 *                           the mutation check: RESP_INJECT_CSS="body{min-width:1200px}"
 * Output: Frontend/e2e-results/responsive/report.json and one screenshot per
 *         route × width (`<route>_<width>.png`).
 * Needs:  the app up (`next start`) with the demo tenant seeded; TESTING_MODE
 *         on the backend so repeated logins are not rate limited.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import { createReporter, login, BASE } from './lib/harness.mjs'
import {
  CHECK_IDS, WIDTHS, appliesAt, pageChecks, coveredCheck, snapshotOverlays,
  overlayChecks, installClsObserver, readCls,
} from './lib/responsive_checks.mjs'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const OUT = path.resolve(__dirname, '../e2e-results/responsive')

/** Every authenticated page of spec §3.1. */
const ROUTES = [
  '/compras', '/inventario', '/pedidos', '/pronosticos', '/ventas', '/proveedores',
  '/proveedores/scorecard', '/consenso', '/escenarios', '/impacto', '/precision',
  '/configuracion', '/organizacion', '/mi-cuenta', '/aprobaciones', '/conteo-fisico',
  '/asistente', '/mensajes', '/usuarios', '/archivos', '/historial',
  '/configurar-inventario', '/plan-de-demanda', '/automatizacion', '/actividad',
  '/reportes-programados', '/sincronizacion', '/api',
]
/** Logged-out pages of spec §3.2. */
const PUBLIC_ROUTES = ['/', '/precios', '/login', '/signup', '/docs', '/integraciones', '/aprende']

/**
 * Failures recorded on the first run (spec §3, measured against the baseline
 * commit). One `route@width:check` per line, sorted. The list may only shrink:
 * a screen task deletes its lines in the commit that fixes them.
 *
 * Regenerate ONLY for a deliberate re-baseline: `node tests/responsive.mjs --write-known`.
 */
// <known-failures>
const KNOWN_FAILURES = new Set([
  '/@1024:tap-min',
  '/@1024:tap-primary',
  '/@1024:text',
  '/@360:cut',
  '/@360:tap-primary',
  '/@360:text',
  '/@390:cut',
  '/@390:tap-primary',
  '/@390:text',
  '/@768:cut',
  '/@768:tap-min',
  '/@768:tap-primary',
  '/@768:text',
  '/actividad@1024:nav',
  '/actividad@1024:tap-min',
  '/actividad@1024:tap-primary',
  '/actividad@1024:text',
  '/actividad@360:text',
  '/actividad@390:cls',
  '/actividad@390:text',
  '/actividad@768:nav',
  '/actividad@768:text',
  '/api@1024:cut',
  '/api@1024:nav',
  '/api@1024:overflow',
  '/api@1024:tap-min',
  '/api@1024:tap-primary',
  '/api@1024:text',
  '/api@1440:cut',
  '/api@1440:overflow',
  '/api@360:covered',
  '/api@360:cut',
  '/api@360:tap-min',
  '/api@360:text',
  '/api@390:cls',
  '/api@390:cut',
  '/api@390:tap-min',
  '/api@390:text',
  '/api@768:nav',
  '/api@768:tap-min',
  '/api@768:text',
  '/aprende@1024:tap-min',
  '/aprende@1024:tap-primary',
  '/aprende@1024:text',
  '/aprende@360:tap-primary',
  '/aprende@390:tap-primary',
  '/aprende@390:text',
  '/aprende@768:tap-min',
  '/aprende@768:tap-primary',
  '/aprende@768:text',
  '/aprobaciones@1024:nav',
  '/aprobaciones@1024:tap-min',
  '/aprobaciones@1024:tap-primary',
  '/aprobaciones@1024:text',
  '/aprobaciones@360:notice',
  '/aprobaciones@360:tap-min',
  '/aprobaciones@360:text',
  '/aprobaciones@390:cls',
  '/aprobaciones@390:notice',
  '/aprobaciones@390:tap-min',
  '/aprobaciones@390:text',
  '/aprobaciones@768:nav',
  '/aprobaciones@768:notice',
  '/aprobaciones@768:tap-min',
  '/aprobaciones@768:text',
  '/archivos@1024:cut',
  '/archivos@1024:nav',
  '/archivos@1024:overflow',
  '/archivos@1024:tap-min',
  '/archivos@1024:tap-primary',
  '/archivos@1024:text',
  '/archivos@1440:cut',
  '/archivos@1440:overflow',
  '/archivos@360:text',
  '/archivos@390:cls',
  '/archivos@390:text',
  '/archivos@768:nav',
  '/archivos@768:text',
  '/asistente@1024:nav',
  '/asistente@1024:tap-min',
  '/asistente@1024:tap-primary',
  '/asistente@1024:text',
  '/asistente@360:tap-min',
  '/asistente@360:text',
  '/asistente@390:cls',
  '/asistente@390:tap-min',
  '/asistente@390:text',
  '/asistente@768:nav',
  '/asistente@768:tap-min',
  '/asistente@768:text',
  '/automatizacion@1024:nav',
  '/automatizacion@1024:tap-min',
  '/automatizacion@1024:tap-primary',
  '/automatizacion@1024:text',
  '/automatizacion@360:cut',
  '/automatizacion@360:text',
  '/automatizacion@390:cls',
  '/automatizacion@390:cut',
  '/automatizacion@390:text',
  '/automatizacion@768:nav',
  '/automatizacion@768:text',
  '/compras@1024:hover-only',
  '/compras@1024:nav',
  '/compras@1024:tap-min',
  '/compras@1024:tap-primary',
  '/compras@1024:text',
  '/compras@360:cut',
  '/compras@360:tap-primary',
  '/compras@360:text',
  '/compras@390:cls',
  '/compras@390:tap-primary',
  '/compras@390:text',
  '/compras@768:nav',
  '/compras@768:tap-primary',
  '/compras@768:text',
  '/configuracion@1024:nav',
  '/configuracion@1024:tap-min',
  '/configuracion@1024:tap-primary',
  '/configuracion@1024:text',
  '/configuracion@360:text',
  '/configuracion@390:cls',
  '/configuracion@390:text',
  '/configuracion@768:nav',
  '/configuracion@768:text',
  '/configurar-inventario@1024:nav',
  '/configurar-inventario@1024:tap-min',
  '/configurar-inventario@1024:tap-primary',
  '/configurar-inventario@1024:text',
  '/configurar-inventario@360:cut',
  '/configurar-inventario@360:text',
  '/configurar-inventario@390:cls',
  '/configurar-inventario@390:cut',
  '/configurar-inventario@390:tap-min',
  '/configurar-inventario@390:text',
  '/configurar-inventario@768:nav',
  '/configurar-inventario@768:tap-min',
  '/configurar-inventario@768:text',
  '/consenso@1024:nav',
  '/consenso@1024:tap-min',
  '/consenso@1024:tap-primary',
  '/consenso@1024:text',
  '/consenso@360:notice',
  '/consenso@360:tap-min',
  '/consenso@360:text',
  '/consenso@390:cls',
  '/consenso@390:notice',
  '/consenso@390:tap-min',
  '/consenso@390:text',
  '/consenso@768:nav',
  '/consenso@768:notice',
  '/consenso@768:tap-min',
  '/consenso@768:text',
  '/conteo-fisico@1024:nav',
  '/conteo-fisico@1024:tap-min',
  '/conteo-fisico@1024:tap-primary',
  '/conteo-fisico@1024:text',
  '/conteo-fisico@360:text',
  '/conteo-fisico@390:cls',
  '/conteo-fisico@390:text',
  '/conteo-fisico@768:nav',
  '/conteo-fisico@768:text',
  '/docs@1024:tap-min',
  '/docs@1024:tap-primary',
  '/docs@1024:text',
  '/docs@360:tap-min',
  '/docs@360:tap-primary',
  '/docs@390:tap-min',
  '/docs@390:tap-primary',
  '/docs@390:text',
  '/docs@768:tap-min',
  '/docs@768:tap-primary',
  '/docs@768:text',
  '/escenarios@1024:input-zoom',
  '/escenarios@1024:nav',
  '/escenarios@1024:tap-min',
  '/escenarios@1024:tap-primary',
  '/escenarios@1024:text',
  '/escenarios@360:text',
  '/escenarios@390:cls',
  '/escenarios@390:text',
  '/escenarios@768:nav',
  '/escenarios@768:text',
  '/historial@1024:cut',
  '/historial@1024:nav',
  '/historial@1024:tap-min',
  '/historial@1024:tap-primary',
  '/historial@1024:text',
  '/historial@360:text',
  '/historial@390:cls',
  '/historial@390:text',
  '/historial@768:nav',
  '/historial@768:text',
  '/impacto@1024:nav',
  '/impacto@1024:tap-min',
  '/impacto@1024:tap-primary',
  '/impacto@1024:text',
  '/impacto@360:tap-min',
  '/impacto@360:text',
  '/impacto@390:cls',
  '/impacto@390:tap-min',
  '/impacto@390:text',
  '/impacto@768:nav',
  '/impacto@768:tap-min',
  '/impacto@768:text',
  '/integraciones@1024:tap-min',
  '/integraciones@1024:tap-primary',
  '/integraciones@1024:text',
  '/integraciones@360:tap-primary',
  '/integraciones@390:tap-primary',
  '/integraciones@390:text',
  '/integraciones@768:tap-min',
  '/integraciones@768:tap-primary',
  '/integraciones@768:text',
  '/inventario@1024:nav',
  '/inventario@1024:tap-min',
  '/inventario@1024:tap-primary',
  '/inventario@1024:text',
  '/inventario@360:cut',
  '/inventario@360:tap-min',
  '/inventario@360:text',
  '/inventario@390:cls',
  '/inventario@390:cut',
  '/inventario@390:tap-min',
  '/inventario@390:text',
  '/inventario@768:nav',
  '/inventario@768:tap-min',
  '/inventario@768:text',
  '/login@1024:tap-min',
  '/login@1024:tap-primary',
  '/login@768:tap-min',
  '/mensajes@1024:cut',
  '/mensajes@1024:nav',
  '/mensajes@1024:overflow',
  '/mensajes@1024:tap-min',
  '/mensajes@1024:tap-primary',
  '/mensajes@1024:text',
  '/mensajes@1440:cut',
  '/mensajes@1440:overflow',
  '/mensajes@360:text',
  '/mensajes@390:cls',
  '/mensajes@390:text',
  '/mensajes@768:nav',
  '/mensajes@768:text',
  '/mi-cuenta@1024:nav',
  '/mi-cuenta@1024:tap-min',
  '/mi-cuenta@1024:tap-primary',
  '/mi-cuenta@1024:text',
  '/mi-cuenta@360:text',
  '/mi-cuenta@390:cls',
  '/mi-cuenta@390:text',
  '/mi-cuenta@768:nav',
  '/mi-cuenta@768:text',
  '/organizacion@1024:nav',
  '/organizacion@1024:tap-min',
  '/organizacion@1024:tap-primary',
  '/organizacion@1024:text',
  '/organizacion@360:notice',
  '/organizacion@360:tap-min',
  '/organizacion@360:text',
  '/organizacion@390:cls',
  '/organizacion@390:notice',
  '/organizacion@390:tap-min',
  '/organizacion@390:text',
  '/organizacion@768:nav',
  '/organizacion@768:notice',
  '/organizacion@768:tap-min',
  '/organizacion@768:text',
  '/pedidos@1024:cut',
  '/pedidos@1024:nav',
  '/pedidos@1024:tap-min',
  '/pedidos@1024:tap-primary',
  '/pedidos@1024:text',
  '/pedidos@360:cut',
  '/pedidos@360:tap-primary',
  '/pedidos@360:text',
  '/pedidos@390:cls',
  '/pedidos@390:tap-primary',
  '/pedidos@390:text',
  '/pedidos@768:nav',
  '/pedidos@768:tap-primary',
  '/pedidos@768:text',
  '/plan-de-demanda@1024:nav',
  '/plan-de-demanda@1024:tap-min',
  '/plan-de-demanda@1024:tap-primary',
  '/plan-de-demanda@1024:text',
  '/plan-de-demanda@360:notice',
  '/plan-de-demanda@360:tap-min',
  '/plan-de-demanda@360:text',
  '/plan-de-demanda@390:cls',
  '/plan-de-demanda@390:notice',
  '/plan-de-demanda@390:tap-min',
  '/plan-de-demanda@390:text',
  '/plan-de-demanda@768:nav',
  '/plan-de-demanda@768:notice',
  '/plan-de-demanda@768:tap-min',
  '/plan-de-demanda@768:text',
  '/precios@1024:tap-min',
  '/precios@1024:tap-primary',
  '/precios@1024:text',
  '/precios@360:cut',
  '/precios@360:tap-primary',
  '/precios@390:cut',
  '/precios@390:tap-primary',
  '/precios@390:text',
  '/precios@768:cut',
  '/precios@768:tap-min',
  '/precios@768:tap-primary',
  '/precios@768:text',
  '/precision@1024:input-zoom',
  '/precision@1024:nav',
  '/precision@1024:tap-min',
  '/precision@1024:tap-primary',
  '/precision@1024:text',
  '/precision@360:cut',
  '/precision@360:input-zoom',
  '/precision@360:notice',
  '/precision@360:overflow',
  '/precision@360:tap-min',
  '/precision@360:text',
  '/precision@390:cls',
  '/precision@390:input-zoom',
  '/precision@390:notice',
  '/precision@390:tap-min',
  '/precision@390:text',
  '/precision@768:input-zoom',
  '/precision@768:nav',
  '/precision@768:notice',
  '/precision@768:tap-min',
  '/precision@768:text',
  '/pronosticos@1024:hover-only',
  '/pronosticos@1024:nav',
  '/pronosticos@1024:tap-min',
  '/pronosticos@1024:tap-primary',
  '/pronosticos@1024:text',
  '/pronosticos@360:hover-only',
  '/pronosticos@360:tap-primary',
  '/pronosticos@360:text',
  '/pronosticos@390:cls',
  '/pronosticos@390:hover-only',
  '/pronosticos@390:tap-primary',
  '/pronosticos@390:text',
  '/pronosticos@768:hover-only',
  '/pronosticos@768:nav',
  '/pronosticos@768:tap-primary',
  '/pronosticos@768:text',
  '/proveedores/scorecard@1024:cut',
  '/proveedores/scorecard@1024:nav',
  '/proveedores/scorecard@1024:tap-min',
  '/proveedores/scorecard@1024:tap-primary',
  '/proveedores/scorecard@1024:text',
  '/proveedores/scorecard@360:text',
  '/proveedores/scorecard@390:cls',
  '/proveedores/scorecard@390:text',
  '/proveedores/scorecard@768:nav',
  '/proveedores/scorecard@768:text',
  '/proveedores@1024:cut',
  '/proveedores@1024:nav',
  '/proveedores@1024:tap-min',
  '/proveedores@1024:tap-primary',
  '/proveedores@1024:text',
  '/proveedores@360:covered',
  '/proveedores@360:tap-primary',
  '/proveedores@360:text',
  '/proveedores@390:cls',
  '/proveedores@390:covered',
  '/proveedores@390:tap-primary',
  '/proveedores@390:text',
  '/proveedores@768:covered',
  '/proveedores@768:nav',
  '/proveedores@768:text',
  '/reportes-programados@1024:nav',
  '/reportes-programados@1024:tap-min',
  '/reportes-programados@1024:tap-primary',
  '/reportes-programados@1024:text',
  '/reportes-programados@360:notice',
  '/reportes-programados@360:tap-min',
  '/reportes-programados@360:text',
  '/reportes-programados@390:cls',
  '/reportes-programados@390:notice',
  '/reportes-programados@390:tap-min',
  '/reportes-programados@390:text',
  '/reportes-programados@768:nav',
  '/reportes-programados@768:notice',
  '/reportes-programados@768:tap-min',
  '/reportes-programados@768:text',
  '/signup@1024:tap-min',
  '/signup@1024:tap-primary',
  '/signup@1024:text',
  '/signup@360:tap-min',
  '/signup@360:text',
  '/signup@390:tap-min',
  '/signup@390:text',
  '/signup@768:tap-min',
  '/signup@768:text',
  '/sincronizacion@1024:nav',
  '/sincronizacion@1024:tap-min',
  '/sincronizacion@1024:tap-primary',
  '/sincronizacion@1024:text',
  '/sincronizacion@360:notice',
  '/sincronizacion@360:tap-min',
  '/sincronizacion@360:text',
  '/sincronizacion@390:cls',
  '/sincronizacion@390:notice',
  '/sincronizacion@390:tap-min',
  '/sincronizacion@390:text',
  '/sincronizacion@768:nav',
  '/sincronizacion@768:notice',
  '/sincronizacion@768:tap-min',
  '/sincronizacion@768:text',
  '/usuarios@1024:nav',
  '/usuarios@1024:tap-min',
  '/usuarios@1024:tap-primary',
  '/usuarios@1024:text',
  '/usuarios@360:text',
  '/usuarios@390:cls',
  '/usuarios@390:text',
  '/usuarios@768:nav',
  '/usuarios@768:text',
  '/ventas@1024:nav',
  '/ventas@1024:tap-min',
  '/ventas@1024:tap-primary',
  '/ventas@1024:text',
  '/ventas@360:covered',
  '/ventas@360:tap-min',
  '/ventas@360:text',
  '/ventas@390:cls',
  '/ventas@390:tap-min',
  '/ventas@390:text',
  '/ventas@768:covered',
  '/ventas@768:nav',
  '/ventas@768:tap-min',
  '/ventas@768:text',
])
// </known-failures>

// ── Narrowing ────────────────────────────────────────────────────────────────

const norm = (r) => (r === '/' ? '/' : `/${r.trim().replace(/^.*[/\\]/, '')}`)
const pickRoutes = (list) => {
  if (!process.env.SCREENS) return list
  const want = process.env.SCREENS.split(',').map(norm)
  // Match on the last path segment, as all_screens.mjs does: `scorecard` selects /proveedores/scorecard.
  return list.filter((r) => want.includes(r) || want.includes(norm(r)))
}
const WIDTH_LIST = (process.env.WIDTHS ? WIDTHS.filter((v) => process.env.WIDTHS.split(',').map(Number).includes(v.w)) : WIDTHS)
const CHECK_LIST = process.env.CHECKS ? CHECK_IDS.filter((c) => process.env.CHECKS.split(',').includes(c)) : CHECK_IDS
const WRITE_KNOWN = process.argv.includes('--write-known')
const INJECT_CSS = process.env.RESP_INJECT_CSS || ''

const slug = (r) => (r === '/' ? 'landing' : r.slice(1).replace(/\//g, '_'))

// ── Page plumbing ────────────────────────────────────────────────────────────

/**
 * Go to a route and wait until it has stopped changing. Determinism is the
 * point: the same page must give the same answer on every run, so this waits
 * on the DOM (`.page-content`, `aria-busy`, spinners), never on the clock alone.
 */
async function settle(page, route, shell) {
  const resp = await page.goto(`${BASE}${route}`, { waitUntil: 'domcontentloaded', timeout: 180000 })
  if (shell) {
    await page.waitForSelector('.page-content', { timeout: 90000 })
  }
  await page.waitForFunction(() => (document.body.innerText || '').trim().length > 200, null, { timeout: 60000 }).catch(() => {})
  // The narrow hook flips after mount; data loads; skeletons and spinners go.
  await page.waitForTimeout(1500)
  await page.waitForFunction(
    () => !document.querySelector('[aria-busy="true"], .animate-spin, .skeleton, [data-loading="true"]'),
    null, { timeout: 30000 },
  ).catch(() => {})
  await page.keyboard.press('Escape').catch(() => {})   // the welcome tour, as harness.visit does
  await page.waitForTimeout(600)
  // One more pass: a row that arrived late can bring its own spinner.
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"], .animate-spin'), null, { timeout: 10000 }).catch(() => {})
  return resp
}

async function clickFirst(page, locators) {
  for (const l of locators) {
    const loc = l.first()
    if (await loc.count() && await loc.isVisible().catch(() => false)) {
      await loc.click({ timeout: 5000 }).catch(() => { throw new Error('click failed') })
      return true
    }
  }
  return false
}

/** The scripted openers, read-only. Each returns a function that opens the thing, or null if it does not apply. */
function openersFor(route, page, w) {
  const phone = w <= 500
  const list = []
  const row = () => clickFirst(page, [
    page.locator('.page-content .mobile-list-item'), page.locator('.page-content tbody tr'),
    page.locator('.page-content [role=row]').nth(1),
    // Desktop and tablet inventory: rows are clickable divs, one per SKU.
    page.locator('.page-content [role=button]').filter({ hasText: /SKU-\d+/ }),
    page.locator('.page-content button').filter({ hasText: /SKU-\d+/ }),
  ])
  if (route === '/compras') {
    if (phone) list.push(['mas-sheet', () => clickFirst(page, [page.locator('[data-mobile-tabbar] button').last()])])
    if (w <= 1024) {
      list.push(['overflow-menu', () => clickFirst(page, [page.getByRole('button', { name: /Más acciones|More actions/i })])])
      list.push(['bell', () => clickFirst(page, [page.getByRole('button', { name: /Notificaciones|Notifications/i })])])
    }
    list.push(['tour', async () => {
      if (await clickFirst(page, [page.getByRole('button', { name: /tutorial|tour/i })])) return true
      if (await clickFirst(page, [page.getByRole('button', { name: /Más acciones|More actions/i })])) {
        await page.waitForTimeout(500)
        return clickFirst(page, [page.getByText(/tutorial|tour/i)])
      }
      return false
    }])
    if (w >= 1024 && !phone) list.push(['palette', async () => { await page.keyboard.press('Control+k'); return true }])
  }
  if (route === '/inventario') list.push(['row-detail', row])
  if (route === '/pronosticos') {
    // Phone: the product list is a sheet behind "Elegir producto". Wider: a list beside the detail.
    list.push(['row-detail', () => clickFirst(page, [page.getByRole('button', { name: /Elegir producto|Choose a product/i })]).then((ok) => ok || row())])
  }
  if (route === '/pedidos') {
    list.push(['row-detail', () => clickFirst(page, [page.getByRole('button', { name: /^OC-\d+/ })]).then((ok) => ok || row())])
    list.push(['nueva-orden', () => clickFirst(page, [page.getByRole('button', { name: /Nueva orden|orden manual|Crear orden/i })])])
  }
  if (route === '/proveedores') list.push(['agregar-proveedor', () => clickFirst(page, [page.getByRole('button', { name: /Agregar proveedor|Nuevo proveedor|Añadir proveedor/i })])])
  if (route === '/usuarios') list.push(['invitar', () => clickFirst(page, [page.getByRole('button', { name: /Crear usuario|Invitar|Agregar usuario|Nuevo usuario/i })])])
  return list
}

// ── One route × one width ────────────────────────────────────────────────────

const rows = []        // every emitted cell: { route, width, id, ok, detail }
const skipped = []     // openers that did not apply or opened nothing

/** Merge a result into a cell, failing it if either part fails. */
function merge(cells, id, r, from) {
  if (!r) return
  const prev = cells[id]
  const detail = r.detail ? (from ? `[${from}] ${r.detail}` : r.detail) : ''
  if (!prev) { cells[id] = { ok: r.ok, detail }; return }
  cells[id] = { ok: prev.ok && r.ok, detail: [prev.detail, detail].filter(Boolean).join(' | ') }
}

async function runCell(page, route, vp, shell) {
  const cells = {}
  const w = vp.w
  let loadError = ''
  try {
    await settle(page, route, shell)
    const u = new URL(page.url())
    const finalPath = u.pathname.replace(/\/$/, '') || '/'
    if (finalPath !== route && !(route === '/' && finalPath === '/')) loadError = `redirected to ${finalPath}`
  } catch (e) {
    loadError = e.message.split('\n')[0]
  }
  if (loadError) {
    rows.push({ route, width: w, id: 'load', ok: false, detail: loadError })
    return
  }
  if (INJECT_CSS) {
    await page.addStyleTag({ content: INJECT_CSS })
    await page.waitForTimeout(300)
  }

  // CLS first: it is the load itself, before anything below moves the page.
  if (w === 390) merge(cells, 'cls', await page.evaluate(readCls))
  if (!shell) {
    // Landing pages fade sections in as they scroll into view (opacity 0 until then).
    // That is not "reachable only by hover", so walk the page once to let them appear.
    await page.evaluate(async () => {
      const step = Math.max(200, innerHeight * 0.6)
      for (let y = 0; y < document.documentElement.scrollHeight; y += step) { scrollTo(0, y); await new Promise((r) => setTimeout(r, 200)) }
      scrollTo(0, document.documentElement.scrollHeight)
      await new Promise((r) => setTimeout(r, 1200))
      scrollTo(0, 0)
      await new Promise((r) => setTimeout(r, 600))
    })
  }
  const base = await page.evaluate(pageChecks, { width: w, shell })
  for (const [id, r] of Object.entries(base)) merge(cells, id, r)
  if (shell) merge(cells, 'covered', await page.evaluate(coveredCheck))
  await page.screenshot({ path: path.join(OUT, `${slug(route)}_${w}.png`) }).catch(() => {})
  if (w === 1440) {
    // Full-page shot at desktop, for the before/after comparison every screen task attaches.
    const h = await page.addStyleTag({ content: '.app-shell,.app-shell-mobile{height:auto!important;overflow:visible!important}.main-content{overflow:visible!important}.page-content{overflow:visible!important;flex:none!important}' }).catch(() => null)
    await page.waitForTimeout(250)
    await page.screenshot({ path: path.join(OUT, `${slug(route)}_${w}_full.png`), fullPage: true }).catch(() => {})
    if (h) await h.evaluate((n) => n.remove()).catch(() => {})
  }

  // Scripted openers: each on a fresh load, so one leftover overlay cannot colour the next.
  let first = true
  let opened = 0
  for (const [name, open] of openersFor(route, page, w)) {
    try {
      if (!first) await settle(page, route, shell)
      first = false
      if (INJECT_CSS) await page.addStyleTag({ content: INJECT_CSS })
      await page.evaluate(snapshotOverlays)
      const did = await open()
      if (!did) { skipped.push(`${route}@${w} ${name}: control not found`); continue }
      await page.waitForTimeout(900)
      const o = await page.evaluate(overlayChecks)
      if (!o.found) { skipped.push(`${route}@${w} ${name}: nothing opened`); continue }
      opened++
      merge(cells, 'dialog', o.dialog, name)
      merge(cells, 'cut', o.cut, name)
      if (w <= 1024) merge(cells, 'tap-primary', o.tapPrimary, name)
      await page.screenshot({ path: path.join(OUT, `${slug(route)}_${w}_${name}.png`) }).catch(() => {})
    } catch (e) {
      skipped.push(`${route}@${w} ${name}: ${e.message.split('\n')[0]}`)
    }
    await page.keyboard.press('Escape').catch(() => {})
  }
  // `dialog` is only reported where an opener actually opened something.
  if (!opened) delete cells.dialog

  for (const id of CHECK_IDS) {
    if (!cells[id] || !appliesAt(id, w)) continue
    rows.push({ route, width: w, id, ok: cells[id].ok, detail: cells[id].detail })
  }
}

// ── Main ─────────────────────────────────────────────────────────────────────

const { group, check, report } = createReporter()
fs.mkdirSync(OUT, { recursive: true })

const appRoutes = pickRoutes(ROUTES)
const publicRoutes = pickRoutes(PUBLIC_ROUTES)

const browser = await chromium.launch()
for (const vp of WIDTH_LIST) {
  const ctxOpts = {
    viewport: { width: vp.w, height: vp.h }, hasTouch: vp.touch, isMobile: vp.mobile,
    deviceScaleFactor: 1, locale: 'es-CR', timezoneId: 'America/Costa_Rica',
  }
  const prep = async (ctx) => {
    await ctx.addInitScript(() => {
      try {
        sessionStorage.setItem('stockai_intro_seen', '1')
        // A returning user: the storage notice is dismissed, so it does not stand in for the page's own bottom bars.
        localStorage.setItem('stockai_storage_notice', JSON.stringify({ version: 1, seenAt: '2026-01-01T00:00:00.000Z', granted: [] }))
      } catch { /* storage unavailable */ }
    })
    if (vp.w === 390 && CHECK_LIST.includes('cls')) await ctx.addInitScript(installClsObserver)
  }

  if (appRoutes.length) {
    const ctx = await browser.newContext(ctxOpts)
    await prep(ctx)
    const page = await ctx.newPage()
    await login(page)
    for (const r of appRoutes) await runCell(page, r, vp, true)
    await ctx.close()
  }
  if (publicRoutes.length) {
    const ctx = await browser.newContext(ctxOpts)
    await prep(ctx)
    const page = await ctx.newPage()
    for (const r of publicRoutes) await runCell(page, r, vp, false)
    await ctx.close()
  }
}
await browser.close()

// ── Judge ────────────────────────────────────────────────────────────────────

const keyOf = (r) => `${r.route}@${r.width}:${r.id}`
const ran = rows.filter((r) => r.id === 'load' || CHECK_LIST.includes(r.id))
const seen = new Set(ran.map(keyOf))
for (const r of ran) {
  group(`${r.route}@${r.width}`)
  const key = keyOf(r)
  const known = KNOWN_FAILURES.has(key)
  if (r.ok) {
    if (known) check(false, `${r.id}  remove from KNOWN_FAILURES`, `${key} passes now`)
    else check(true, r.id)
  } else if (known) {
    check(true, `${r.id}  [known failure]`, r.detail)
  } else {
    check(false, r.id, r.detail)
  }
}
// A KNOWN_FAILURES entry whose cell ran and is not failing was handled above (ok && known).
// One whose cell did not run (a narrowed run, or a check that no longer applies) is left alone,
// except when the whole cell was in scope and the check is now simply not reported.
for (const key of KNOWN_FAILURES) {
  const m = key.match(/^(.*)@(\d+):([\w-]+)$/)
  if (!m) { group('KNOWN_FAILURES'); check(false, `malformed entry "${key}"`); continue }
  const [, route, width, id] = m
  const inScope = [...appRoutes, ...publicRoutes].includes(route) && WIDTH_LIST.some((v) => v.w === Number(width)) && (id === 'load' || CHECK_LIST.includes(id))
  if (inScope && !seen.has(key) && ran.some((r) => r.route === route && String(r.width) === width)) {
    group(`${route}@${width}`)
    check(false, `${id}  remove from KNOWN_FAILURES`, `${key} is no longer reported (the check passes or no longer applies)`)
  }
}

const failures = rows.filter((r) => !r.ok)
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({
  base: BASE, at: new Date().toISOString(), widths: WIDTH_LIST.map((v) => v.w), checks: CHECK_LIST,
  cells: rows.length, failing: failures.length,
  known: failures.filter((r) => KNOWN_FAILURES.has(keyOf(r))).length,
  skipped, rows,
}, null, 1))
console.log(`\n${rows.length} cells measured, ${failures.length} failing (${failures.filter((r) => KNOWN_FAILURES.has(keyOf(r))).length} known). ` +
  `${skipped.length} opener(s) skipped. Report: ${path.relative(process.cwd(), path.join(OUT, 'report.json'))}`)
if (skipped.length) for (const s of skipped) console.log(`  skipped: ${s}`)

if (WRITE_KNOWN) {
  const lines = [...new Set(failures.map(keyOf))].sort().map((k) => `  '${k}',`)
  const src = fs.readFileSync(__filename, 'utf8')
  const next = src.replace(/(\/\/ <known-failures>\n)[\s\S]*?(\/\/ <\/known-failures>)/,
    `$1const KNOWN_FAILURES = new Set([\n${lines.join('\n')}\n])\n$2`)
  fs.writeFileSync(__filename, next)
  console.log(`--write-known: wrote ${lines.length} entries into KNOWN_FAILURES`)
  process.exit(0)
}
process.exit(report())
