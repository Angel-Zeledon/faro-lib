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
 *        --write-known      rewrite the KNOWN_FAILURES and EXPECTED_SKIPS blocks from
 *                           this run (only for the baseline; never to hide a new
 *                           failure; refuses when narrowed). `text` and `cls`
 *                           entries carry `#limit`: the offender count (CLS in
 *                           thousandths) may not grow beyond a small headroom.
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
  '/@1024:text#7',
  '/@360:cut',
  '/@360:tap-primary',
  '/@360:text#4',
  '/@390:cut',
  '/@390:tap-primary',
  '/@390:text#7',
  '/@768:cut',
  '/@768:tap-min',
  '/@768:tap-primary',
  '/@768:text#7',
  '/actividad@1024:nav',
  '/actividad@1024:tap-min',
  '/actividad@1024:tap-primary',
  '/actividad@1024:text#18',
  '/actividad@360:text#19',
  '/actividad@390:cls#550',
  '/actividad@390:text#19',
  '/actividad@768:nav',
  '/actividad@768:tap-min#until:R3',
  '/actividad@768:tap-primary#until:R3',
  '/actividad@768:text#19',
  '/api@1024:cut',
  '/api@1024:nav',
  '/api@1024:overflow',
  '/api@1024:tap-min',
  '/api@1024:tap-primary',
  '/api@1024:text#925',
  '/api@1440:cut',
  '/api@1440:overflow',
  '/api@360:covered',
  '/api@360:cut',
  '/api@360:tap-min',
  '/api@360:text#907',
  '/api@390:cls#550',
  '/api@390:cut',
  '/api@390:tap-min',
  '/api@390:text#907',
  '/api@768:cut#until:R3',
  '/api@768:nav',
  '/api@768:overflow#until:R3',
  '/api@768:tap-min',
  '/api@768:tap-primary#until:R3',
  '/api@768:text#907',
  '/aprende@1024:tap-min',
  '/aprende@1024:tap-primary',
  '/aprende@1024:text#6',
  '/aprende@360:tap-primary',
  '/aprende@390:tap-primary',
  '/aprende@390:text#6',
  '/aprende@768:tap-min',
  '/aprende@768:tap-primary',
  '/aprende@768:text#6',
  '/aprobaciones@1024:nav',
  '/aprobaciones@1024:tap-min',
  '/aprobaciones@1024:tap-primary',
  '/aprobaciones@1024:text#7',
  '/aprobaciones@360:notice',
  '/aprobaciones@360:tap-min',
  '/aprobaciones@360:text#9',
  '/aprobaciones@390:cls#550',
  '/aprobaciones@390:notice',
  '/aprobaciones@390:tap-min',
  '/aprobaciones@390:text#9',
  '/aprobaciones@768:nav',
  '/aprobaciones@768:tap-min',
  '/aprobaciones@768:tap-primary#until:R3',
  '/aprobaciones@768:text#9',
  '/archivos@1024:cut',
  '/archivos@1024:nav',
  '/archivos@1024:overflow',
  '/archivos@1024:tap-min',
  '/archivos@1024:tap-primary',
  '/archivos@1024:text#10',
  '/archivos@1440:cut',
  '/archivos@1440:overflow',
  '/archivos@360:text#10',
  '/archivos@390:cls#550',
  '/archivos@390:text#10',
  '/archivos@768:cut#until:R3',
  '/archivos@768:nav',
  '/archivos@768:overflow#until:R3',
  '/archivos@768:tap-min#until:R3',
  '/archivos@768:tap-primary#until:R3',
  '/archivos@768:text#10',
  '/asistente@1024:nav',
  '/asistente@1024:tap-min',
  '/asistente@1024:tap-primary',
  '/asistente@1024:text#7',
  '/asistente@360:tap-min',
  '/asistente@360:text#8',
  '/asistente@390:cls#800',
  '/asistente@390:tap-min',
  '/asistente@390:text#8',
  '/asistente@768:nav',
  '/asistente@768:tap-min',
  '/asistente@768:tap-primary#until:R3',
  '/asistente@768:text#8',
  '/automatizacion@1024:nav',
  '/automatizacion@1024:tap-min',
  '/automatizacion@1024:tap-primary',
  '/automatizacion@1024:text#15',
  '/automatizacion@360:cut',
  '/automatizacion@360:text#17',
  '/automatizacion@390:cls#1900',
  '/automatizacion@390:cut',
  '/automatizacion@390:text#17',
  '/automatizacion@768:nav',
  '/automatizacion@768:tap-min#until:R3',
  '/automatizacion@768:tap-primary#until:R3',
  '/automatizacion@768:text#17',
  '/compras@1024:nav',
  '/compras@1024:tap-min',
  '/compras@1024:tap-primary',
  '/compras@1024:text#37',
  '/compras@360:cut',
  '/compras@360:tap-primary',
  '/compras@360:text#52',
  '/compras@390:cls#1150',
  '/compras@390:tap-primary',
  '/compras@390:text#52',
  '/compras@768:nav',
  '/compras@768:tap-min#until:R3',
  '/compras@768:tap-primary',
  '/compras@768:text#52',
  '/configuracion@1024:nav',
  '/configuracion@1024:tap-min',
  '/configuracion@1024:tap-primary',
  '/configuracion@1024:text#8',
  '/configuracion@360:text#10',
  '/configuracion@390:cls#550',
  '/configuracion@390:text#10',
  '/configuracion@768:nav',
  '/configuracion@768:tap-min#until:R3',
  '/configuracion@768:tap-primary#until:R3',
  '/configuracion@768:text#10',
  '/configurar-inventario@1024:nav',
  '/configurar-inventario@1024:tap-min',
  '/configurar-inventario@1024:tap-primary',
  '/configurar-inventario@1024:text#9',
  '/configurar-inventario@360:cut',
  '/configurar-inventario@360:text#11',
  '/configurar-inventario@390:cls#900',
  '/configurar-inventario@390:cut',
  '/configurar-inventario@390:tap-min',
  '/configurar-inventario@390:text#11',
  '/configurar-inventario@768:cut#until:R3',
  '/configurar-inventario@768:nav',
  '/configurar-inventario@768:tap-min',
  '/configurar-inventario@768:tap-primary#until:R3',
  '/configurar-inventario@768:text#11',
  '/consenso@1024:nav',
  '/consenso@1024:tap-min',
  '/consenso@1024:tap-primary',
  '/consenso@1024:text#20',
  '/consenso@360:notice',
  '/consenso@360:tap-min',
  '/consenso@360:text#13',
  '/consenso@390:cls#550',
  '/consenso@390:notice',
  '/consenso@390:tap-min',
  '/consenso@390:text#13',
  '/consenso@768:nav',
  '/consenso@768:tap-min',
  '/consenso@768:tap-primary#until:R3',
  '/consenso@768:text#20#until:R3',
  '/conteo-fisico@1024:nav',
  '/conteo-fisico@1024:tap-min',
  '/conteo-fisico@1024:tap-primary',
  '/conteo-fisico@1024:text#6',
  '/conteo-fisico@360:text#8',
  '/conteo-fisico@390:cls#600',
  '/conteo-fisico@390:text#8',
  '/conteo-fisico@768:nav',
  '/conteo-fisico@768:tap-min#until:R3',
  '/conteo-fisico@768:tap-primary#until:R3',
  '/conteo-fisico@768:text#8',
  '/docs@1024:tap-min',
  '/docs@1024:tap-primary',
  '/docs@1024:text#6',
  '/docs@360:tap-min',
  '/docs@360:tap-primary',
  '/docs@390:tap-min',
  '/docs@390:tap-primary',
  '/docs@390:text#5',
  '/docs@768:tap-min',
  '/docs@768:tap-primary',
  '/docs@768:text#5',
  '/escenarios@1024:input-zoom',
  '/escenarios@1024:nav',
  '/escenarios@1024:tap-min',
  '/escenarios@1024:tap-primary',
  '/escenarios@1024:text#17',
  '/escenarios@360:text#10',
  '/escenarios@390:cls#550',
  '/escenarios@390:text#10',
  '/escenarios@768:input-zoom#until:R3',
  '/escenarios@768:nav',
  '/escenarios@768:tap-min#until:R3',
  '/escenarios@768:tap-primary#until:R3',
  '/escenarios@768:text#17#until:R3',
  '/historial@1024:cut',
  '/historial@1024:nav',
  '/historial@1024:tap-min',
  '/historial@1024:tap-primary',
  '/historial@1024:text#20',
  '/historial@360:text#12',
  '/historial@390:cls#550',
  '/historial@390:text#12',
  '/historial@768:cut#until:R3',
  '/historial@768:nav',
  '/historial@768:tap-min#until:R3',
  '/historial@768:tap-primary#until:R3',
  '/historial@768:text#20#until:R3',
  '/impacto@1024:nav',
  '/impacto@1024:tap-min',
  '/impacto@1024:tap-primary',
  '/impacto@1024:text#34',
  '/impacto@360:tap-min',
  '/impacto@360:text#21',
  '/impacto@390:cls#600',
  '/impacto@390:tap-min',
  '/impacto@390:text#21',
  '/impacto@768:cut#until:R3',
  '/impacto@768:nav',
  '/impacto@768:tap-min',
  '/impacto@768:tap-primary#until:R3',
  '/impacto@768:text#34#until:R3',
  '/integraciones@1024:tap-min',
  '/integraciones@1024:tap-primary',
  '/integraciones@1024:text#6',
  '/integraciones@360:tap-primary',
  '/integraciones@390:tap-primary',
  '/integraciones@390:text#6',
  '/integraciones@768:tap-min',
  '/integraciones@768:tap-primary',
  '/integraciones@768:text#6',
  '/inventario@1024:nav',
  '/inventario@1024:tap-min',
  '/inventario@1024:tap-primary',
  '/inventario@1024:text#117',
  '/inventario@360:cut',
  '/inventario@360:tap-min',
  '/inventario@360:text#90',
  '/inventario@390:cls#1200',
  '/inventario@390:cut',
  '/inventario@390:tap-min',
  '/inventario@390:text#90',
  '/inventario@768:cut#until:R3',
  '/inventario@768:nav',
  '/inventario@768:tap-min',
  '/inventario@768:tap-primary#until:R3',
  '/inventario@768:text#90',
  '/login@1024:tap-min',
  '/login@1024:tap-primary',
  '/login@768:tap-min',
  '/login@768:tap-primary#until:R3',
  '/mensajes@1024:cut',
  '/mensajes@1024:nav',
  '/mensajes@1024:overflow',
  '/mensajes@1024:tap-min',
  '/mensajes@1024:tap-primary',
  '/mensajes@1024:text#8',
  '/mensajes@1440:cut',
  '/mensajes@1440:overflow',
  '/mensajes@360:text#8',
  '/mensajes@390:cls#550',
  '/mensajes@390:text#8',
  '/mensajes@768:cut#until:R3',
  '/mensajes@768:nav',
  '/mensajes@768:overflow#until:R3',
  '/mensajes@768:tap-min#until:R3',
  '/mensajes@768:tap-primary#until:R3',
  '/mensajes@768:text#8',
  '/mi-cuenta@1024:nav',
  '/mi-cuenta@1024:tap-min',
  '/mi-cuenta@1024:tap-primary',
  '/mi-cuenta@1024:text#71',
  '/mi-cuenta@360:text#8',
  '/mi-cuenta@390:cls#550',
  '/mi-cuenta@390:text#8',
  '/mi-cuenta@768:nav',
  '/mi-cuenta@768:tap-min#until:R3',
  '/mi-cuenta@768:tap-primary#until:R3',
  '/mi-cuenta@768:text#72#until:R3',
  '/organizacion@1024:nav',
  '/organizacion@1024:tap-min',
  '/organizacion@1024:tap-primary',
  '/organizacion@1024:text#7',
  '/organizacion@360:notice',
  '/organizacion@360:tap-min',
  '/organizacion@360:text#9',
  '/organizacion@390:cls#850',
  '/organizacion@390:notice',
  '/organizacion@390:tap-min',
  '/organizacion@390:text#9',
  '/organizacion@768:nav',
  '/organizacion@768:tap-min',
  '/organizacion@768:tap-primary#until:R3',
  '/organizacion@768:text#9',
  '/pedidos@1024:cut',
  '/pedidos@1024:nav',
  '/pedidos@1024:tap-min',
  '/pedidos@1024:tap-primary',
  '/pedidos@1024:text#45',
  '/pedidos@360:cut',
  '/pedidos@360:tap-primary',
  '/pedidos@360:text#20',
  '/pedidos@390:cls#600',
  '/pedidos@390:tap-primary',
  '/pedidos@390:text#20',
  '/pedidos@768:cut#until:R3',
  '/pedidos@768:nav',
  '/pedidos@768:tap-min#until:R3',
  '/pedidos@768:tap-primary',
  '/pedidos@768:text#45#until:R3',
  '/plan-de-demanda@1024:nav',
  '/plan-de-demanda@1024:tap-min',
  '/plan-de-demanda@1024:tap-primary',
  '/plan-de-demanda@1024:text#15',
  '/plan-de-demanda@360:notice',
  '/plan-de-demanda@360:tap-min',
  '/plan-de-demanda@360:text#13',
  '/plan-de-demanda@390:cls#550',
  '/plan-de-demanda@390:notice',
  '/plan-de-demanda@390:tap-min',
  '/plan-de-demanda@390:text#13',
  '/plan-de-demanda@768:nav',
  '/plan-de-demanda@768:tap-min',
  '/plan-de-demanda@768:tap-primary#until:R3',
  '/plan-de-demanda@768:text#13',
  '/precios@1024:tap-min',
  '/precios@1024:tap-primary',
  '/precios@1024:text#6',
  '/precios@360:cut',
  '/precios@360:tap-primary',
  '/precios@390:cut',
  '/precios@390:tap-primary',
  '/precios@390:text#6',
  '/precios@768:cut',
  '/precios@768:tap-min',
  '/precios@768:tap-primary',
  '/precios@768:text#6',
  '/precision@1024:input-zoom',
  '/precision@1024:nav',
  '/precision@1024:tap-min',
  '/precision@1024:tap-primary',
  '/precision@1024:text#9',
  '/precision@360:cut',
  '/precision@360:input-zoom',
  '/precision@360:notice',
  '/precision@360:overflow',
  '/precision@360:tap-min',
  '/precision@360:text#11',
  '/precision@390:cls#550',
  '/precision@390:input-zoom',
  '/precision@390:notice',
  '/precision@390:tap-min',
  '/precision@390:text#11',
  '/precision@768:input-zoom',
  '/precision@768:nav',
  '/precision@768:tap-min',
  '/precision@768:tap-primary#until:R3',
  '/precision@768:text#11',
  '/pronosticos@1024:hover-only',
  '/pronosticos@1024:nav',
  '/pronosticos@1024:tap-min',
  '/pronosticos@1024:tap-primary',
  '/pronosticos@1024:text#60',
  '/pronosticos@360:hover-only',
  '/pronosticos@360:tap-primary',
  '/pronosticos@360:text#16',
  '/pronosticos@390:cls#850',
  '/pronosticos@390:hover-only',
  '/pronosticos@390:tap-primary',
  '/pronosticos@390:text#16',
  '/pronosticos@768:cut#until:R3',
  '/pronosticos@768:hover-only',
  '/pronosticos@768:nav',
  '/pronosticos@768:tap-min#until:R3',
  '/pronosticos@768:tap-primary',
  '/pronosticos@768:text#64#until:R3',
  '/proveedores/scorecard@1024:cut',
  '/proveedores/scorecard@1024:nav',
  '/proveedores/scorecard@1024:tap-min',
  '/proveedores/scorecard@1024:tap-primary',
  '/proveedores/scorecard@1024:text#17',
  '/proveedores/scorecard@360:text#11',
  '/proveedores/scorecard@390:cls#550',
  '/proveedores/scorecard@390:text#11',
  '/proveedores/scorecard@768:cut#until:R3',
  '/proveedores/scorecard@768:nav',
  '/proveedores/scorecard@768:tap-min#until:R3',
  '/proveedores/scorecard@768:tap-primary#until:R3',
  '/proveedores/scorecard@768:text#17#until:R3',
  '/proveedores@1024:cut',
  '/proveedores@1024:nav',
  '/proveedores@1024:tap-min',
  '/proveedores@1024:tap-primary',
  '/proveedores@1024:text#41',
  '/proveedores@360:covered',
  '/proveedores@360:tap-primary',
  '/proveedores@360:text#20',
  '/proveedores@390:cls#650',
  '/proveedores@390:covered',
  '/proveedores@390:tap-primary',
  '/proveedores@390:text#20',
  '/proveedores@768:cut#until:R3',
  '/proveedores@768:nav',
  '/proveedores@768:tap-min#until:R3',
  '/proveedores@768:tap-primary#until:R3',
  '/proveedores@768:text#41#until:R3',
  '/reportes-programados@1024:nav',
  '/reportes-programados@1024:tap-min',
  '/reportes-programados@1024:tap-primary',
  '/reportes-programados@1024:text#6',
  '/reportes-programados@360:notice',
  '/reportes-programados@360:tap-min',
  '/reportes-programados@360:text#8',
  '/reportes-programados@390:cls#550',
  '/reportes-programados@390:notice',
  '/reportes-programados@390:tap-min',
  '/reportes-programados@390:text#8',
  '/reportes-programados@768:nav',
  '/reportes-programados@768:tap-min',
  '/reportes-programados@768:tap-primary#until:R3',
  '/reportes-programados@768:text#8',
  '/signup@1024:tap-min',
  '/signup@1024:tap-primary',
  '/signup@1024:text#4',
  '/signup@360:tap-min',
  '/signup@360:text#4',
  '/signup@390:tap-min',
  '/signup@390:text#4',
  '/signup@768:tap-min',
  '/signup@768:tap-primary#until:R3',
  '/signup@768:text#4',
  '/sincronizacion@1024:nav',
  '/sincronizacion@1024:tap-min',
  '/sincronizacion@1024:tap-primary',
  '/sincronizacion@1024:text#6',
  '/sincronizacion@360:notice',
  '/sincronizacion@360:tap-min',
  '/sincronizacion@360:text#8',
  '/sincronizacion@390:cls#750',
  '/sincronizacion@390:notice',
  '/sincronizacion@390:tap-min',
  '/sincronizacion@390:text#8',
  '/sincronizacion@768:nav',
  '/sincronizacion@768:tap-min',
  '/sincronizacion@768:tap-primary#until:R3',
  '/sincronizacion@768:text#8',
  '/usuarios@1024:nav',
  '/usuarios@1024:tap-min',
  '/usuarios@1024:tap-primary',
  '/usuarios@1024:text#22',
  '/usuarios@360:text#9',
  '/usuarios@390:cls#550',
  '/usuarios@390:text#9',
  '/usuarios@768:nav',
  '/usuarios@768:tap-min#until:R3',
  '/usuarios@768:tap-primary#until:R3',
  '/usuarios@768:text#22#until:R3',
  '/ventas@1024:nav',
  '/ventas@1024:tap-min',
  '/ventas@1024:tap-primary',
  '/ventas@1024:text#7',
  '/ventas@360:covered',
  '/ventas@360:tap-min',
  '/ventas@360:text#9',
  '/ventas@390:cls#700',
  '/ventas@390:tap-min',
  '/ventas@390:text#9',
  '/ventas@768:nav',
  '/ventas@768:tap-min',
  '/ventas@768:tap-primary#until:R3',
  '/ventas@768:text#9',
])
// </known-failures>

/**
 * Openers whose control is not found, or that open nothing, at a width. Same
 * ratchet as above: an opener that skips and is not listed fails (the control
 * was probably renamed, and its dialog stopped being measured); a listed one
 * that now opens fails too.
 */
// <expected-skips>
const EXPECTED_SKIPS = new Set([
  '/compras@1024:overflow-menu',
  '/inventario@1024:row-detail',
  '/inventario@1440:row-detail',
  '/pedidos@1024:row-detail',
  '/pedidos@1440:row-detail',
  '/pronosticos@1024:row-detail',
  '/pronosticos@1440:row-detail',
  '/proveedores@1024:agregar-proveedor',
  '/proveedores@1440:agregar-proveedor',
  '/compras@768:overflow-menu#until:R3',
  '/inventario@768:row-detail#until:R3',
  '/pedidos@768:row-detail#until:R3',
  '/pronosticos@768:row-detail#until:R3',
  '/proveedores@768:agregar-proveedor#until:R3',
])
// </expected-skips>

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
if (WRITE_KNOWN && (process.env.SCREENS || process.env.WIDTHS || process.env.CHECKS || process.env.RESP_INJECT_CSS)) {
  // A narrowed run would overwrite the whole list with a fraction of it.
  console.error('--write-known refuses to run narrowed (SCREENS / WIDTHS / CHECKS / RESP_INJECT_CSS set). Unset them for a full baseline.')
  process.exit(2)
}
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
  // Screens that announce their own loading ("Cargando datos del día") are not ready until it is gone.
  await page.waitForFunction(() => !/Cargando datos del día|Preparando tu resumen del día/.test(document.body.innerText), null, { timeout: 45000 }).catch(() => {})
  await waitQuiet(page)
  return resp
}

/**
 * Wait until the DOM stops changing: no mutation for `quietMs`, capped at `maxMs`.
 * Data arrives at different times under load (five widths run at once), and a
 * late select or row has no `aria-busy` to wait on; a quiet DOM is the signal that
 * does not depend on how busy the machine is.
 */
async function waitQuiet(page, quietMs = 2000, maxMs = 15000) {
  await page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => {})
  await page.evaluate(([q, m]) => new Promise((resolve) => {
    let timer
    const done = () => { obs.disconnect(); clearTimeout(cap); resolve() }
    const arm = () => { clearTimeout(timer); timer = setTimeout(done, q) }
    // A ticking clock in the top bar is not "the page still loading".
    const obs = new MutationObserver((recs) => {
      if (recs.some((r) => { const el = r.target.nodeType === 1 ? r.target : r.target.parentElement; return !(el && el.closest('header, [data-mobile-tabbar]')) })) arm()
    })
    obs.observe(document.body, { childList: true, subtree: true, characterData: true })
    const cap = setTimeout(done, m)
    arm()
  }), [quietMs, maxMs]).catch(() => {})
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

const rows = []        // every emitted cell: { route, width, id, ok, detail, count }
const skipped = []     // openers that did not apply or opened nothing, as `route@width:opener (why)`
const loaded = new Set() // cells that rendered, as `label@width`
const progress = (msg) => process.stderr.write(`${msg}\n`)

/** Merge a result into a cell, failing it if either part fails. */
function merge(cells, id, r, from) {
  if (!r) return
  const prev = cells[id]
  const detail = r.detail ? (from ? `[${from}] ${r.detail}` : r.detail) : ''
  const count = r.count
  if (!prev) { cells[id] = { ok: r.ok, detail, count }; return }
  cells[id] = {
    ok: prev.ok && r.ok, detail: [prev.detail, detail].filter(Boolean).join(' | '),
    count: prev.count === undefined && count === undefined ? undefined : (prev.count || 0) + (count || 0),
  }
}

/** `label` names the cell in output and in KNOWN_FAILURES; it is the route unless a cell is a variant of one. */
async function runCell(page, route, vp, shell, label = route) {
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
    rows.push({ route: label, width: w, id: 'load', ok: false, detail: loadError })
    progress(`[${w}] ${label} LOAD FAILED: ${loadError}`)
    return
  }
  loaded.add(`${label}@${w}`)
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
  // Screenshots before `covered`, which scrolls the content to its end.
  await page.screenshot({ path: path.join(OUT, `${slug(label)}_${w}.png`) }).catch(() => {})
  if (w === 1440) {
    // Full-page shot at desktop, for the before/after comparison every screen task attaches.
    const h = await page.addStyleTag({ content: '.app-shell,.app-shell-mobile{height:auto!important;overflow:visible!important}.main-content{overflow:visible!important}.page-content{overflow:visible!important;flex:none!important}' }).catch(() => null)
    await page.waitForTimeout(250)
    await page.screenshot({ path: path.join(OUT, `${slug(label)}_${w}_full.png`), fullPage: true }).catch(() => {})
    if (h) await h.evaluate((n) => n.remove()).catch(() => {})
  }
  if (shell) merge(cells, 'covered', await page.evaluate(coveredCheck))

  // Scripted openers: each on a fresh load, so one leftover overlay cannot colour the next.
  let first = true
  let opened = 0
  if (label === route) {
    for (const [name, open] of openersFor(route, page, w)) {
      const where = `${route}@${w}:${name}`
      try {
        if (!first) await settle(page, route, shell)
        first = false
        if (INJECT_CSS) await page.addStyleTag({ content: INJECT_CSS })
        await page.evaluate(snapshotOverlays)
        const did = await open()
        if (!did) { skipped.push(`${where} (control not found)`); continue }
        // Sheets slide in: measure once the box has stopped moving, not mid-animation.
        await page.waitForTimeout(900)
        await page.evaluate(overlayChecks, { width: w })
        await page.waitForTimeout(700)
        const o = await page.evaluate(overlayChecks, { width: w })
        if (!o.found) { skipped.push(`${where} (nothing opened)`); continue }
        opened++
        merge(cells, 'dialog', o.dialog, name)
        merge(cells, 'cut', o.cut, name)
        if (w <= 1024) merge(cells, 'tap-primary', o.tapPrimary, name)
        await page.screenshot({ path: path.join(OUT, `${slug(label)}_${w}_${name}.png`) }).catch(() => {})
      } catch (e) {
        skipped.push(`${where} (${e.message.split('\n')[0]})`)
      }
      await page.keyboard.press('Escape').catch(() => {})
    }
  }
  // `dialog` is only reported where an opener actually opened something.
  if (!opened) delete cells.dialog

  for (const id of CHECK_IDS) {
    if (!cells[id] || !appliesAt(id, w)) continue
    rows.push({ route: label, width: w, id, ok: cells[id].ok, detail: cells[id].detail, count: cells[id].count })
  }
  progress(`[${w}] ${label} done`)
}

// ── Main ─────────────────────────────────────────────────────────────────────

const { group, check, report } = createReporter()
fs.mkdirSync(OUT, { recursive: true })

const appRoutes = pickRoutes(ROUTES)
const publicRoutes = pickRoutes(PUBLIC_ROUTES)

// The version the app asks people to have seen; read from the source so a bump does not silently re-open the notice here.
const NOTICE_VERSION = Number(
  /NOTICE_VERSION\s*=\s*(\d+)/.exec(fs.readFileSync(path.resolve(__dirname, '../src/lib/consent.ts'), 'utf8'))?.[1] ?? 1)
/** One cell per run keeps the storage notice UP (a first-time visitor), so the notice itself is measured. */
const NOTICE_CELL = { route: '/login', label: '/login+notice', width: 390 }

const browser = await chromium.launch()

/** Widths are independent (own context, own login), so they run side by side. */
async function runWidth(vp) {
  const ctxOpts = {
    viewport: { width: vp.w, height: vp.h }, hasTouch: vp.touch, isMobile: vp.mobile,
    deviceScaleFactor: 1, locale: 'es-CR', timezoneId: 'America/Costa_Rica',
  }
  const prep = async (ctx, { dismissNotice = true } = {}) => {
    await ctx.addInitScript(([dismiss, version]) => {
      try {
        sessionStorage.setItem('stockai_intro_seen', '1')
        // A returning user: the storage notice is dismissed, so it does not stand in for the page's own bottom bars.
        if (dismiss) localStorage.setItem('stockai_storage_notice', JSON.stringify({ version, seenAt: '2026-01-01T00:00:00.000Z', granted: [] }))
      } catch { /* storage unavailable */ }
    }, [dismissNotice, NOTICE_VERSION])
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
  if (vp.w === NOTICE_CELL.width && (!process.env.SCREENS || publicRoutes.includes(NOTICE_CELL.route))) {
    const ctx = await browser.newContext(ctxOpts)
    await prep(ctx, { dismissNotice: false })
    const page = await ctx.newPage()
    await runCell(page, NOTICE_CELL.route, vp, false, NOTICE_CELL.label)
    await ctx.close()
  }
}
// Two widths at a time by default: five at once made late data (the user chip in the top bar,
// a table) land after the measurement in some runs and not in others. RESP_CONCURRENCY=5 for speed.
{
  const queue = [...WIDTH_LIST]
  const workers = Array.from({ length: Math.max(1, Number(process.env.RESP_CONCURRENCY || 2)) }, async () => {
    while (queue.length) await runWidth(queue.shift())
  })
  await Promise.all(workers)
}
await browser.close()

// ── Judge ────────────────────────────────────────────────────────────────────

/** `route@width:check` or `route@width:check#limit` -> { key, limit }. A limit caps an offender count (text) or CLS in thousandths. */
const parseKnown = (entry) => {
  const [key, ...tags] = entry.split('#')
  const until = tags.find((t) => t.startsWith('until:'))
  const limit = tags.find((t) => !t.startsWith('until:'))
  return { key, limit: limit === undefined ? null : Number(limit), until: until ? until.slice(6) : null }
}
const KNOWN = new Map([...KNOWN_FAILURES].map((e) => { const p = parseKnown(e); return [p.key, p.limit] }))
/** Entries tagged `#until:R3` are pending the named task: reported separately, and that task must remove them. */
const PENDING = new Map([...KNOWN_FAILURES].map(parseKnown).filter((p) => p.until).map((p) => [p.key, p.until]))
const keyOf = (r) => `${r.route}@${r.width}:${r.id}`
const order = (r) => [...ROUTES, ...PUBLIC_ROUTES, NOTICE_CELL.label].indexOf(r.route) * 10 + WIDTHS.findIndex((v) => v.w === r.width)
rows.sort((a, b) => order(a) - order(b) || CHECK_IDS.indexOf(a.id) - CHECK_IDS.indexOf(b.id))

const ran = rows.filter((r) => r.id === 'load' || CHECK_LIST.includes(r.id))
const seen = new Set(ran.map(keyOf))
for (const r of ran) {
  group(`${r.route}@${r.width}`)
  const key = keyOf(r)
  const known = KNOWN.has(key)
  const limit = KNOWN.get(key)
  if (r.ok) {
    if (known) check(false, `${r.id}  remove from KNOWN_FAILURES`, `${key} passes now`)
    else check(true, r.id)
  } else if (known) {
    if (limit !== null && limit !== undefined && (r.count ?? 0) > limit) check(false, `${r.id}  got worse`, `${r.count} > recorded ${limit}. ${r.detail}`)
    else check(true, `${r.id}  [${PENDING.has(key) ? `pending ${PENDING.get(key)}` : 'known failure'}]`, r.detail)
  } else {
    check(false, r.id, r.detail)
  }
}
// A KNOWN_FAILURES entry whose cell ran but no longer reports the check.
const labels = new Set([...appRoutes, ...publicRoutes, NOTICE_CELL.label])
for (const key of KNOWN.keys()) {
  const m = key.match(/^(.*)@(\d+):([\w-]+)$/)
  if (!m) { group('KNOWN_FAILURES'); check(false, `malformed entry "${key}"`); continue }
  const [, route, width, id] = m
  const inScope = labels.has(route) && WIDTH_LIST.some((v) => v.w === Number(width)) && (id === 'load' || CHECK_LIST.includes(id))
  // A cell that failed to load reports itself (`load`); its entries are not "no longer reported".
  if (inScope && loaded.has(`${route}@${width}`) && !seen.has(key)) {
    group(`${route}@${width}`)
    check(false, `${id}  remove from KNOWN_FAILURES`, `${key} is no longer reported (the check passes or no longer applies)`)
  }
}

// Openers: a skip outside EXPECTED_SKIPS is a rename or a regression; an expected skip that opened is stale.
const skipKey = (s) => s.replace(/ \(.*\)$/, '')
const skipBase = (e) => e.split('#')[0]
const skippedKeys = new Set(skipped.map(skipKey))
group('openers')
for (const s of skipped) if (![...EXPECTED_SKIPS].some((e) => skipBase(e) === skipKey(s))) check(false, `opener skipped: ${s}`, 'not in EXPECTED_SKIPS; was the control renamed?')
for (const e of [...EXPECTED_SKIPS].map(skipBase)) {
  const m = e.match(/^(.*)@(\d+):([\w-]+)$/)
  if (!m) { check(false, `malformed EXPECTED_SKIPS entry "${e}"`); continue }
  const cellRan = loaded.has(`${m[1]}@${m[2]}`)
  if (cellRan && !skippedKeys.has(e) && (!process.env.SCREENS || labels.has(m[1]))) check(false, `opener ${e}  remove from EXPECTED_SKIPS`, 'it opens now')
}

const failures = rows.filter((r) => !r.ok)
fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify({
  base: BASE, at: new Date().toISOString(), widths: WIDTH_LIST.map((v) => v.w), checks: CHECK_LIST,
  cells: rows.length, failing: failures.length,
  known: failures.filter((r) => KNOWN.has(keyOf(r))).length,
  skipped, rows,
}, null, 1))
if (PENDING.size) {
  const byTask = {}
  for (const u of PENDING.values()) byTask[u] = (byTask[u] || 0) + 1
  console.log(`\npending: ${Object.entries(byTask).map(([u, n]) => `${n} entries until ${u}`).join(', ')} (${failures.filter((r) => PENDING.has(keyOf(r))).length} failing in this run)`)
}
console.log(`\n${rows.length} cells measured, ${failures.length} failing (${failures.filter((r) => KNOWN.has(keyOf(r))).length} known). ` +
  `${skipped.length} opener(s) skipped. Report: ${path.relative(process.cwd(), path.join(OUT, 'report.json'))}`)

if (WRITE_KNOWN) {
  // Headroom for run-to-run noise (a late-loading row or chip), so the ratchet catches real growth, not jitter:
  // text +10 % and +2; CLS (which follows data timing) up to twice the measured value, in 0.05 steps.
  const limitOf = (r) => (r.id === 'text' ? Math.ceil((r.count ?? 0) * 1.1) + 2 : r.id === 'cls' ? Math.ceil(((r.count ?? 0) * 2) / 50) * 50 : null)
  const lines = [...new Map(failures.map((r) => [keyOf(r), r])).entries()].sort(([a], [b]) => (a < b ? -1 : 1))
    .map(([k, r]) => { const l = limitOf(r); return `  '${k}${l === null || l === undefined ? '' : `#${l}`}',` })
  const skipLines = [...new Set(skipped.map(skipKey))].sort().map((k) => `  '${k}',`)
  let src = fs.readFileSync(__filename, 'utf8').replace(/\r\n/g, '\n')
  src = src.replace(/(\/\/ <known-failures>\n)[\s\S]*?(\/\/ <\/known-failures>)/,
    `$1const KNOWN_FAILURES = new Set([\n${lines.join('\n')}\n])\n$2`)
  src = src.replace(/(\/\/ <expected-skips>\n)[\s\S]*?(\/\/ <\/expected-skips>)/,
    `$1const EXPECTED_SKIPS = new Set([\n${skipLines.join('\n')}\n])\n$2`)
  fs.writeFileSync(__filename, src)
  console.log(`--write-known: wrote ${lines.length} KNOWN_FAILURES and ${skipLines.length} EXPECTED_SKIPS entries`)
  process.exit(0)
}
process.exit(report())
