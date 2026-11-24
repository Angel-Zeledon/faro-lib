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
import { mkdirSync, readFileSync } from 'node:fs'
import ts from 'typescript'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
export const OUT_ROOT = join(HERE, '..', '..', 'public', 'docs-img')
export const BASE = process.env.DOCS_APP_URL || 'http://localhost:5000'
const EMAIL = process.env.DOCS_EMAIL || 'demo@faro.app'
const PASSWORD = process.env.DOCS_PASSWORD || 'demo1234'

// Portuguese labels are looked up, not retyped: the Spanish label of a script is
// found in the interface catalogue and its Portuguese twin is what the screen
// says. A label that is part of a longer text, or typed data, goes here.
const PT_EXTRA = {
  'Bodegas: Todas': 'Depósitos: Todos',
  'archivos frente a este pronóstico': 'arquivos em relação a esta previsão',
  'Haz clic en una fila': 'Clique em uma linha',
  'Versión «': 'Versão «',
  'Mis canales': 'Meus canais',
  'Correo transaccional — Resend primero, SMTP como respaldo.': 'E-mail transacional — Resend primeiro, SMTP como reserva.',
  'SMS por Twilio — aviso de los mensajes del equipo.': 'SMS pela Twilio — aviso para as mensagens da equipe.',
  '/condiciones-comerciales': '/pt/condicoes-comerciais',
  'Versión de ejemplo del tutorial': 'Versão de exemplo do tutorial',
  'Plan noviembre — revisión comercial': 'Plano de novembro — revisão comercial',
  'Revisado con ventas: subimos la línea de limpieza por la promoción.': 'Revisado com vendas: aumentamos a linha de limpeza por causa da promoção.',
  'Ventas octubre — revisión de compras': 'Vendas de outubro — revisão de compras',
  'Entrega martes y jueves. Pedido mínimo 2 cajas.': 'Entrega às terças e quintas. Pedido mínimo de 2 caixas.',
  '¿Ya llegó el pedido de esta semana? Lo necesito para el conteo del viernes.': 'O pedido desta semana já chegou? Preciso dele para a contagem de sexta-feira.',
}
let ptByEs = null
function ptLabels() {
  if (ptByEs) return ptByEs
  const src = readFileSync(join(HERE, '..', '..', 'src', 'i18n', 'translations.ts'), 'utf8')
  const mod = { exports: {} }
  new Function('module', 'exports', 'require', ts.transpileModule(src, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText)(mod, mod.exports, () => ({}))
  const cat = Object.values(mod.exports).find(v => v && v.es && v.pt)
  const votes = {}
  for (const [k, es] of Object.entries(cat.es)) {
    const pt = cat.pt[k]
    if (pt) ((votes[es] ||= {})[pt] ||= []).push(k)
  }
  ptByEs = Object.fromEntries(Object.entries(votes).map(([es, by]) =>
    [es, Object.entries(by).sort((a, b) => b[1].length - a[1].length)[0][0]]))
  return ptByEs
}
/** The Portuguese twin of a Spanish label (or of every label of an object). */
export function ptOf(v) {
  if (Array.isArray(v)) return v.map(ptOf)
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, ptOf(x)]))
  if (typeof v !== 'string') return v
  return PT_EXTRA[v] ?? ptLabels()[v] ?? ptLabels()[v.replace(/ \*$/, '')] ?? v
}
/** One label in the language of the run. */
export const say = (lang, es, en) => (lang === 'es' ? es : lang === 'en' ? en : ptOf(es))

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
  const browser = await chromium.launch({ headless: true, args: ['--font-render-hinting=none'] })
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, locale: lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR' })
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
  // On a machine without Segoe UI (the app's system face on Windows), DOCS_FONT_DIR
  // names a folder with Selawik's .ttf files (microsoft/Selawik, OFL), the free face
  // with the same metrics: the layout, and so the rectangles of the lessons, match
  // the captures taken on Windows. The FontFace API: the CSP says nothing about it.
  if (process.env.DOCS_FONT_DIR) {
    const faces = [['selawkl', '300'], ['selawk', '400'], ['selawksb', '600'], ['selawkb', '700']].map(([f, w]) =>
      [w, readFileSync(join(process.env.DOCS_FONT_DIR, `${f}.ttf`)).toString('base64')])
    await context.addInitScript(list => {
      for (const [weight, b64] of list) {
        document.fonts.add(new FontFace('Inter', Uint8Array.from(atob(b64), c => c.charCodeAt(0)), { weight }))
      }
    }, faces)
  }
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
