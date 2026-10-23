// Captures for the help center's "tutorial-inventario" section
// (Frontend/src/i18n/docs/tutorial-inventario.ts): /inventario,
// /conteo-fisico, /configurar-inventario and /sincronizacion, in es and en.
//
//   cd Frontend && node scripts/docs-shots/tutorial-inventario.mjs
//
// Environment (besides lib.mjs's):
//   DOCS_LANGS   es,en (default both)
//   DOCS_ONLY    comma list of parts: inventario, configurar, conteo, sync, vacio
//   DOCS_S3_ENDPOINT  S3-compatible server for the file-drop part (default the
//                local test server http://127.0.0.1:9200, bucket erp-stock,
//                key stockaiadmin / stockai-secret-123). Unreachable -> the sync
//                part captures only what needs no server.
//   DOCS_KEEP=1  keep the file drop and the sync it creates (default: removed
//                at the end, so the demo tenant is left as it was found).
//
// What it writes to the demo tenant, and why it is safe on shared data:
//   - conteo: one count per language on two real SKUs of the default
//     warehouse. es counts one of them +1 and applies it; en counts it back -1
//     and applies it, so the stock ends where it started.
//   - sync: one S3 file drop per language under its own prefix, fed with a
//     stock file whose quantities and names are the demo's own (a snapshot that
//     changes nothing), then deleted with the sync profile it created.
//   Everything else opens forms and menus without saving.
//
// Image sizes are written to docs-shots/.sizes-tutorial-inventario.json; the
// section file's `size` fields are filled from it.
import { openApp, capture, settle, OUT_ROOT, BASE } from './lib.mjs'
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync, existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { tmpdir } from 'node:os'

const HERE = dirname(fileURLToPath(import.meta.url))
const REPO = join(HERE, '..', '..', '..')
const PY = join(REPO, 'backend', '.venv', 'Scripts', 'python.exe')
const SIZES = join(HERE, '.sizes-tutorial-inventario.json')
const LANGS = (process.env.DOCS_LANGS || 'es,en').split(',').map(s => s.trim()).filter(Boolean)
const ONLY = new Set((process.env.DOCS_ONLY || 'inventario,configurar,conteo,sync,vacio').split(',').map(s => s.trim()))
const S3 = {
  endpoint: process.env.DOCS_S3_ENDPOINT || 'http://127.0.0.1:9200',
  bucket: 'erp-stock', access: 'stockaiadmin', secret: 'stockai-secret-123', region: 'us-east-1',
}
const KEEP = process.env.DOCS_KEEP === '1'

const sizes = existsSync(SIZES) ? JSON.parse(readFileSync(SIZES, 'utf8')) : {}
function remember(lang, name, size) {
  sizes[lang] = sizes[lang] || {}
  sizes[lang][name] = size
  writeFileSync(SIZES, JSON.stringify(sizes, null, 2))
  console.log(`  ${lang}/${name} ${size[0]}x${size[1]}`)
}

// Real UI labels (translations.ts / stockSetup.ts), per language.
const L = {
  es: {
    gotIt: 'Entendido', tabTodo: 'Qué pedir', tabAll: 'Todos los productos', download: 'Descargar',
    more: 'Más acciones', analysis: 'Análisis', seeCalc: 'Ver cómo se calculó', edit: 'Editar',
    cancel: 'Cancelar', updateStock: 'Actualizar stock', discard: 'Descartar', back: 'Volver al inventario',
    logOut: 'Registrar salida', whSetup: 'Configurar bodegas', entities: 'Entidades legales',
    lanes: 'Rutas de traslado', shares: 'Reparto de demanda', all: 'Todas', transfersTab: 'Transferencias',
    views: ['Dinero parado', 'Costos al alza', 'Margen que se achica', 'Pronóstico en dinero', 'Costo de ignorar', 'Demanda comprometida'],
    events: 'Eventos y temporadas', addEvent: 'Agregar evento o temporada', calendarTab: 'Calendario LatAm',
    legend: 'Qué significa cada estado', startCount: 'Empezar conteo', codeLabel: 'Código de barras o SKU',
    next: 'Siguiente', finish: 'Terminar', confirm: 'Confirmar', applyAll: 'Aplicar todas las diferencias',
    apply: 'Aplicar', qtyLabel: 'Cantidad contada', backCounts: 'Volver a los conteos',
    guide: 'Qué archivo subir: existencias actuales',
    addFolder: 'Agregar carpeta', fName: 'Nombre', fKind: 'Tipo', fBucket: 'Bucket',
    fPrefix: 'Prefijo (carpeta dentro del bucket)', fEndpoint: 'Dirección del servicio', fRegion: 'Región',
    fAccess: 'Clave de acceso', fSecret: 'Clave secreta', fPattern: 'Nombres de archivo',
    fInterval: 'Revisar cada (minutos)', fFeeds: 'Qué alimenta', fMode: 'Qué trae cada archivo',
    fExpected: 'Cada cuánto llega un archivo', save: 'Guardar', test: 'Probar conexión', checkNow: 'Revisar ahora',
    review: 'Revisar y confirmar', confirmLoad: 'Confirmar y cargar existencias', remapApply: 'Guardar columnas y aplicar',
    sources: 'Fuentes', dev: 'Para desarrolladores', testerTab: 'Probar transformaciones', testerRun: 'Probar',
    limits: 'Límites conocidos', delete: 'Eliminar', costField: 'Costo unitario', stockField: 'Existencia *',
    folderName: 'ERP central — existencias', syncsTitle: 'Sincronizaciones', doctor: 'Revisar conexión',
    runDetail: 'Ver detalle de la ejecución', close: 'Cerrar',
  },
  en: {
    gotIt: 'Got it', tabTodo: 'What to order', tabAll: 'All products', download: 'Download',
    more: 'More actions', analysis: 'Analysis', seeCalc: 'See how this was calculated', edit: 'Edit',
    cancel: 'Cancel', updateStock: 'Update stock', discard: 'Discard', back: 'Back to inventory',
    logOut: 'Log stock-out', whSetup: 'Warehouse setup', entities: 'Legal entities',
    lanes: 'Transfer lanes', shares: 'Demand split', all: 'All', transfersTab: 'Transfers',
    views: ['Money not moving', 'Rising costs', 'Shrinking margin', 'Forecast in money', 'Cost of ignoring', 'Committed demand'],
    events: 'Events and seasons', addEvent: 'Add event or season', calendarTab: 'LatAm calendar',
    legend: 'What each status means', startCount: 'Start counting', codeLabel: 'Barcode or SKU',
    next: 'Next', finish: 'Finish', confirm: 'Confirm', applyAll: 'Apply all differences',
    apply: 'Apply', qtyLabel: 'Counted quantity', backCounts: 'Back to counts',
    guide: 'What to upload: current stock',
    addFolder: 'Add a file drop', fName: 'Name', fKind: 'Type', fBucket: 'Bucket',
    fPrefix: 'Prefix (folder inside the bucket)', fEndpoint: 'Service address', fRegion: 'Region',
    fAccess: 'Access key', fSecret: 'Secret key', fPattern: 'File names',
    fInterval: 'Check every (minutes)', fFeeds: 'What it feeds', fMode: 'What each file carries',
    fExpected: 'How often a file arrives', save: 'Save', test: 'Test connection', checkNow: 'Check now',
    review: 'Review and confirm', confirmLoad: 'Confirm and load stock', remapApply: 'Save columns and apply',
    sources: 'Sources', dev: 'For developers', testerTab: 'Transform tester', testerRun: 'Try it',
    limits: 'Known limits', delete: 'Delete', costField: 'Unit cost', stockField: 'Stock on hand *',
    folderName: 'Main ERP — stock on hand', syncsTitle: 'Syncs', doctor: 'Check connection',
    runDetail: 'Open run detail', close: 'Close',
  },
}

// ── Helpers ─────────────────────────────────────────────────────────────────

const OUT_TMP = join(tmpdir(), 'stockai-docs-inventario')
mkdirSync(OUT_TMP, { recursive: true })

async function dismissNotice(page, l) {
  const b = page.getByRole('button', { name: l.gotIt, exact: true })
  if (await b.isVisible().catch(() => false)) await b.click().catch(() => {})
}

/** Viewport capture, remembered. */
async function shot(app, lang, name, opts = {}) {
  await app.page.waitForTimeout(opts.wait ?? 500)
  const size = await capture(app.page, lang, name, opts)
  remember(lang, name, size)
}

/** A capture clipped to one element (plus padding), kept inside the viewport. */
async function clip(app, lang, name, locator, { pad = 14, top = false } = {}) {
  const page = app.page
  const el = locator.first()
  if (top) await el.evaluate(n => n.scrollIntoView({ block: 'start' })).catch(() => {})
  else await el.scrollIntoViewIfNeeded().catch(() => {})
  await page.waitForTimeout(450)
  const b = await el.boundingBox()
  if (!b) { console.log(`  !! ${name}: element not visible`); return }
  const vp = page.viewportSize()
  const x = Math.max(0, b.x - pad), y = Math.max(0, b.y - pad)
  const width = Math.min(vp.width - x, b.width + 2 * pad)
  const height = Math.min(vp.height - y, b.height + 2 * pad)
  const file = join(OUT_ROOT, lang, `${name}.png`)
  mkdirSync(dirname(file), { recursive: true })
  const buf = await page.screenshot({ path: file, clip: { x, y, width, height } })
  remember(lang, name, [buf.readUInt32BE(16), buf.readUInt32BE(20)])
}

/** The control a <Field label="…"> wraps (the label has no htmlFor). */
function field(scope, label) {
  return scope.locator(`xpath=.//label[normalize-space(.)="${label}"]/following-sibling::*[1]/descendant-or-self::*[self::input or self::select or self::textarea][1]`)
}

/** The <section>/<Card> that holds a heading. */
function cardWith(page, text) {
  return page.locator('h2').filter({ hasText: text }).first().locator('xpath=../..')
}

/** The API, signed in as the demo admin (for the data the captures need). */
async function api(method, path, body) {
  if (!api.token) {
    const r = await fetch(`${BASE}/api/v1/auth/login`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ email: process.env.DOCS_EMAIL || 'demo@faro.app', password: process.env.DOCS_PASSWORD || 'demo1234' }),
    })
    const j = await r.json()
    api.token = (j.data ?? j).access_token
  }
  const r = await fetch(`${BASE}/api/v1${path}`, {
    method, headers: { authorization: `Bearer ${api.token}`, 'content-type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  const text = await r.text()
  let j = null
  try { j = JSON.parse(text) } catch { /* empty body */ }
  if (!r.ok) throw new Error(`${method} ${path} -> ${r.status} ${text.slice(0, 200)}`)
  return j?.data ?? j
}

/** Put a file in the S3 test server under `key`, signed by the product's own transport. */
function s3put(key, content) {
  const local = join(OUT_TMP, key.replace(/[\\/]/g, '_'))
  writeFileSync(local, content)
  const code = [
    'import os, sys',
    `sys.path.insert(0, ${JSON.stringify(REPO)})`,
    'os.environ.setdefault("SQL_SOURCES_ALLOW_PRIVATE_HOSTS", "true")',
    'from backend.file_drop.transports import S3Transport',
    `t = S3Transport({"bucket": ${JSON.stringify(S3.bucket)}, "endpoint": ${JSON.stringify(S3.endpoint)}, "region": ${JSON.stringify(S3.region)}},`,
    `                {"access_key": ${JSON.stringify(S3.access)}, "secret_key": ${JSON.stringify(S3.secret)}})`,
    'try:\n    t._call("PUT", "")\nexcept Exception:\n    pass',
    `t._call("PUT", ${JSON.stringify(key)}, body=open(${JSON.stringify(local)}, "rb").read())`,
    'print("ok")',
  ].join('\n')
  execFileSync(PY, ['-c', code], { stdio: 'pipe' })
}

async function s3Reachable() {
  try { await fetch(S3.endpoint, { signal: AbortSignal.timeout(3000) }); return true } catch { return false }
}

/** Two real SKUs of the default warehouse, with their stock, names and costs. */
async function demoStock() {
  const whs = await api('GET', '/inventory/warehouses')
  const def = (whs.find(w => w.is_default) ?? whs.find(w => w.name === 'principal') ?? whs[0])?.name
  const rows = (await api('GET', '/inventory/stock')).filter(r => r.warehouse === def && r.current_stock != null)
  rows.sort((a, b) => (b.current_stock ?? 0) - (a.current_stock ?? 0))
  return { warehouse: def, warehouses: whs, rows }
}

// ── /inventario ─────────────────────────────────────────────────────────────

async function inventario(app, lang) {
  const l = L[lang]
  const page = app.page
  await app.go('/inventario', { wait: 2500 })
  await dismissNotice(page, l)
  await page.getByRole('tab', { name: l.tabTodo, exact: true }).click().catch(() => {})
  await settle(page, 1200)
  await shot(app, lang, 'inventario-01-que-pedir')

  const menus = [[l.download, 'inventario-02-descargar'], [l.more, 'inventario-03-mas-acciones'], [l.analysis, 'inventario-04-analisis-menu']]
  for (const [label, name] of menus) {
    await page.getByRole('button', { name: label }).first().click()
    await page.waitForTimeout(400)
    await shot(app, lang, name)
    await page.keyboard.press('Escape')
    await page.waitForTimeout(200)
    // Some menus close only on an outside click.
    await page.mouse.click(5, 300)
  }

  await page.getByRole('tab', { name: l.tabAll, exact: true }).click()
  await settle(page, 1200)
  await shot(app, lang, 'inventario-05-todos')

  // A row's calculation breakdown.
  const expand = page.getByTitle(l.seeCalc).first()
  if (await expand.isVisible().catch(() => false)) {
    await expand.click()
    await settle(page, 1500)
    const row = page.locator('tbody tr').nth(1)
    await row.evaluate(n => n.scrollIntoView({ block: 'start' })).catch(() => {})
    await page.waitForTimeout(500)
    await shot(app, lang, 'inventario-06-calculo')
    await expand.click().catch(() => {})
  }

  // Edit a row in place, then cancel.
  const editBtn = page.locator('table').getByTitle(l.edit, { exact: true }).first()
  if (await editBtn.isVisible().catch(() => false)) {
    await editBtn.evaluate(n => n.closest('tr')?.scrollIntoView({ block: 'center' }))
    await editBtn.click()
    await page.waitForTimeout(600)
    // The wide table starts scrolled to its left edge: name, stock and supplier.
    await page.locator('table').first().evaluate(t => { if (t.parentElement) t.parentElement.scrollLeft = 0 })
    const editRow = page.locator('tr').filter({ has: page.getByRole('button', { name: l.cancel }) }).first()
    await editRow.evaluate(n => n.scrollIntoView({ block: 'center' }))
    await shot(app, lang, 'inventario-07-editar')
    await page.getByRole('button', { name: l.cancel }).first().click().catch(() => {})
  }

  // The quick stock editor: one row modified, then discarded.
  await page.evaluate(() => document.querySelector('main')?.scrollTo?.(0, 0))
  await page.getByRole('button', { name: l.updateStock, exact: true }).first().click()
  await settle(page, 1200)
  const first = page.locator('input[data-stock-input]').first()
  if (await first.isEnabled().catch(() => false)) {
    const v = Number(await first.inputValue()) || 0
    await first.fill(String(v + 5))
  }
  await shot(app, lang, 'inventario-08-actualizar-stock')
  await page.getByRole('button', { name: l.discard, exact: true }).click().catch(() => {})
  await page.getByRole('button', { name: l.back }).click()
  await settle(page, 800)

  // Log a stock-out: the dialog, not submitted.
  await page.getByRole('button', { name: l.more }).first().click()
  await page.getByRole('menuitem', { name: l.logOut }).or(page.getByRole('button', { name: l.logOut })).first().click()
  await page.waitForTimeout(800)
  await shot(app, lang, 'inventario-09-salida')
  await page.getByRole('button', { name: l.cancel }).last().click().catch(() => page.keyboard.press('Escape'))
  await page.waitForTimeout(400)

  // Warehouses: the selector, its setup menu and each editor (none saved).
  const gear = page.getByRole('button', { name: l.whSetup })
  if (await gear.isVisible().catch(() => false)) {
    const tablist = page.getByRole('tablist', { name: lang === 'es' ? 'Bodega' : 'Warehouse' })
    await tablist.evaluate(n => n.scrollIntoView({ block: 'center' }))
    await gear.click()
    await page.waitForTimeout(400)
    await shot(app, lang, 'inventario-10-bodegas')
    const pick = async (label) => {
      await page.getByRole('menuitem', { name: label }).or(page.getByRole('button', { name: label, exact: true })).first().click()
      await page.waitForTimeout(500)
    }
    const whBlock = tablist.locator('xpath=..')
    await pick(l.entities)
    await clip(app, lang, 'inventario-11-entidades', whBlock, { pad: 10 })
    await whBlock.getByRole('button', { name: l.cancel }).first().click().catch(() => {})
    await gear.click(); await pick(l.lanes)
    await clip(app, lang, 'inventario-12-rutas', whBlock, { pad: 10 })
    await gear.click(); await pick(l.lanes)          // toggles it closed
    await gear.click(); await pick(l.shares)
    // Type a split so the "will apply as" line shows; never saved.
    const shareInputs = whBlock.locator('input[name^="demand-share-"]')
    const n = await shareInputs.count()
    for (let i = 0; i < n; i++) await shareInputs.nth(i).fill(String(i === 0 ? 60 : Math.round(40 / Math.max(1, n - 1))))
    await page.waitForTimeout(300)
    await clip(app, lang, 'inventario-13-reparto', whBlock, { pad: 10 })
    await whBlock.getByRole('button', { name: l.cancel }).first().click().catch(() => {})

    // One warehouse's own view: the second tab after "All".
    const tabs = tablist.getByRole('tab')
    if (await tabs.count() >= 3) {
      await tabs.nth(2).click()
      await settle(page, 2000)
      await tablist.evaluate(n => n.scrollIntoView({ block: 'start' }))
      await page.waitForTimeout(400)
      await shot(app, lang, 'inventario-14-bodega')
      await tabs.nth(0).click()
      await settle(page, 800)
    }

    // Transfers live in /pedidos.
    await app.go('/pedidos', { wait: 2000 })
    const tt = page.getByRole('tab', { name: l.transfersTab, exact: true }).or(page.getByRole('button', { name: l.transfersTab, exact: true }))
    if (await tt.first().isVisible().catch(() => false)) {
      await tt.first().click()
      await settle(page, 1500)
      // Open the reversal form of a received transfer (never submitted).
      const rev = page.getByRole('button', { name: lang === 'es' ? 'Revertir' : 'Reverse', exact: true }).first()
      if (await rev.isVisible().catch(() => false)) { await rev.click(); await page.waitForTimeout(400) }
      await shot(app, lang, 'inventario-15-transferencias')
    }
    await app.go('/inventario', { wait: 2000 })
  } else {
    console.log('  !! single warehouse: no selector captures')
  }

  // The six analysis views.
  const names = ['inventario-16-dinero-parado', 'inventario-17-costos-al-alza', 'inventario-18-margen',
                 'inventario-19-pronostico-dinero', 'inventario-20-costo-ignorar', 'inventario-21-demanda-comprometida']
  for (let i = 0; i < l.views.length; i++) {
    await page.getByRole('button', { name: l.analysis }).first().click()
    await page.getByRole('menuitem', { name: l.views[i] }).or(page.getByRole('button', { name: l.views[i], exact: true })).first().click()
    await settle(page, 2500)
    if (i === 0) {
      // The demo's stock history is short: a 7-day window has idle products to show.
      const win = page.getByRole('spinbutton', { name: lang === 'es' ? 'Días mínimos sin moverse' : 'Minimum days without moving' })
      if (await win.isVisible().catch(() => false)) { await win.fill('7'); await settle(page, 2500) }
    }
    await shot(app, lang, names[i])
    await page.getByRole('button', { name: l.back }).click()
    await settle(page, 1000)
  }

  // Events and seasons, opened on "My events" with the add form showing.
  const evBtn = page.getByRole('button', { name: l.events })
  await evBtn.evaluate(n => n.scrollIntoView({ block: 'start' }))
  await evBtn.click()
  await page.waitForTimeout(800)
  const add = page.getByRole('button', { name: l.addEvent })
  if (await add.isVisible().catch(() => false)) { await add.click(); await page.waitForTimeout(400) }
  await evBtn.evaluate(n => n.scrollIntoView({ block: 'start' }))
  await shot(app, lang, 'inventario-22-eventos')

  // The legend.
  const legend = page.getByText(l.legend, { exact: true })
  if (await legend.isVisible().catch(() => false)) {
    await legend.click()
    await page.waitForTimeout(400)
    await clip(app, lang, 'inventario-23-leyenda', page.locator('details').filter({ has: legend }), { pad: 16 })
  }
}

/** The empty state, from a throwaway trial account (reaped by the product after 24 h). */
async function vacio(lang) {
  const l = L[lang]
  const app = await openApp({ lang, signIn: false })
  try {
    const page = app.page
    await page.goto(`${BASE}/prueba?lang=${lang}`, { waitUntil: 'domcontentloaded', timeout: 120_000 })
    // The trial page shows the made-up login, asks to confirm it was saved, then enters.
    const saved = page.getByRole('checkbox').first()
    await saved.waitFor({ timeout: 120_000 })
    await saved.check()
    await page.locator('button.auth-submit').click()
    await page.waitForURL(u => !u.pathname.startsWith('/prueba'), { timeout: 120_000 })
    await settle(page, 1500)
    await app.go('/inventario', { wait: 2500 })
    await dismissNotice(app.page, l)
    await shot(app, lang, 'inventario-24-vacio')
  } finally { await app.close() }
}


/** /configurar-inventario loads three panels on their own: wait for all of them. */
async function setupReady(page, lang) {
  await page.locator('#reglas-semaforo h2').waitFor({ timeout: 120_000 }).catch(() => {})
  await page.locator('#nivel-servicio-clases h2').waitFor({ timeout: 120_000 }).catch(() => {})
  await page.getByRole('heading', { name: lang === 'es' ? 'Empieza por estos' : 'Start with these' }).waitFor({ timeout: 120_000 }).catch(() => {})
  await page.waitForTimeout(500)
}

// ── /configurar-inventario ──────────────────────────────────────────────────

async function configurar(app, lang, demo) {
  const l = L[lang]
  const page = app.page
  await app.go('/configurar-inventario', { wait: 2500 })
  await setupReady(page, lang)
  await dismissNotice(page, l)
  await shot(app, lang, 'configurar-inventario-01-pantalla')

  const importCard = page.locator('section').filter({ has: page.locator('input[type=file]') }).first()
  await page.getByRole('button', { name: l.guide }).click()
  await page.waitForTimeout(500)
  await clip(app, lang, 'configurar-inventario-02-guia', importCard, { top: true })
  await page.getByRole('button', { name: l.guide }).click()

  // A system export with Spanish headers and thousands written with a dot, so
  // the mapping, the number question and the preview all show. Not imported.
  const rows = demo.rows.slice(0, 6)
  const csv = ['Codigo;Descripcion;Existencia;Costo unitario;Bodega']
    .concat(rows.map((r, i) => `${r.sku};${r.display_name ?? ''};${Math.round(r.current_stock)};${i % 2 ? '1.250' : '2.480'};${r.warehouse}`))
    .join('\n')
  const f = join(OUT_TMP, 'existencias_sistema.csv')
  writeFileSync(f, csv)
  await page.locator('input[type=file]').first().setInputFiles(f)
  await settle(page, 2500)
  await clip(app, lang, 'configurar-inventario-03-mapeo', importCard, { top: true })

  await app.go('/configurar-inventario', { wait: 2500 })
  await setupReady(page, lang)
  const gaps = page.locator('section').filter({ has: page.getByRole('heading', { name: lang === 'es' ? 'Empieza por estos' : 'Start with these' }) }).first()
  await clip(app, lang, 'configurar-inventario-04-empieza', gaps, { top: true })

  const rules = page.locator('#reglas-semaforo')
  await clip(app, lang, 'configurar-inventario-05-reglas', rules, { top: true })
  // A tighter overstock line moves products, so the preview has something to say.
  const overstock = page.getByTestId('threshold-overstock')
  if (await overstock.isEnabled().catch(() => false)) {
    await overstock.fill(lang === 'es' ? '1,5' : '1.5')
    await page.getByTestId('threshold-preview').getByText(/\d/).first().waitFor({ timeout: 15_000 }).catch(() => {})
    await page.waitForTimeout(800)
    await clip(app, lang, 'configurar-inventario-06-vista-previa', rules, { top: true })
  }
  await app.go('/configurar-inventario', { wait: 2500 })   // drops the unsaved change
  await setupReady(page, lang)
  await clip(app, lang, 'configurar-inventario-07-nivel-servicio', page.locator('#nivel-servicio-clases'), { top: true })
}

// ── /conteo-fisico ──────────────────────────────────────────────────────────

async function conteo(app, lang, demo) {
  const l = L[lang]
  const page = app.page
  // es counts the SKU one unit over its system figure; en counts it one under
  // what es left, so after both runs the stock is back where it started.
  // Fixed by code, not by quantity: the en run must count the same SKU again.
  const [a, b] = [...demo.rows].sort((x, y) => x.sku.localeCompare(y.sku))
  if (!a || !b) { console.log('  !! conteo: not enough stock rows'); return }
  const sysB = Number(b.current_stock)
  const countedB = lang === 'es' ? sysB + 1 : sysB - 1

  await app.go('/conteo-fisico', { wait: 2000 })
  await dismissNotice(page, l)
  // The demo's default warehouse is preselected.
  await page.getByRole('button', { name: l.startCount }).click()
  await page.waitForURL(/conteo-fisico\?id=/, { timeout: 30_000 })
  await settle(page, 1500)

  const code = page.getByRole('textbox', { name: l.codeLabel })
  const qty = page.getByRole('textbox', { name: l.qtyLabel })
  // A: counted exactly what the system says (no difference).
  await code.fill(a.sku); await code.press('Enter')
  await qty.waitFor({ timeout: 15_000 })
  await qty.fill(String(Math.round(Number(a.current_stock)))); await qty.press('Enter')
  await page.getByRole('button', { name: l.next, exact: true }).click()
  // B: one unit of difference.
  await code.fill(b.sku); await code.press('Enter')
  await qty.waitFor({ timeout: 15_000 })
  await page.waitForTimeout(500)
  await qty.fill(String(countedB)); await qty.press('Enter')
  await page.waitForTimeout(1500)
  await shot(app, lang, 'conteo-fisico-02-contando')

  await page.getByRole('button', { name: l.finish, exact: true }).click()
  await page.getByRole('button', { name: l.confirm, exact: true }).click()
  await settle(page, 2000)
  await shot(app, lang, 'conteo-fisico-03-revision')

  await page.getByRole('button', { name: l.applyAll }).click()
  await page.getByRole('button', { name: l.apply, exact: true }).last().click()
  await settle(page, 2000)
  await shot(app, lang, 'conteo-fisico-04-aplicado')

  await app.go('/conteo-fisico', { wait: 2000 })
  await shot(app, lang, 'conteo-fisico-01-inicio')
}

// ── /sincronizacion ─────────────────────────────────────────────────────────

async function sync(app, lang, demo) {
  const l = L[lang]
  const page = app.page
  await app.go('/sincronizacion', { wait: 2500 })
  await dismissNotice(page, l)
  const syncsCard = cardWith(page, l.syncsTitle)
  await clip(app, lang, 'sincronizacion-10-nueva', syncsCard)

  const s3ok = await s3Reachable()
  let sourceId = null
  if (!s3ok) console.log('  !! S3 test server unreachable: file-drop captures skipped')
  const prefix = `docs-${lang}-${Date.now()}`
  const fileName = lang === 'es' ? 'existencias_erp.csv' : 'erp_stock.csv'
  const rows = demo.rows.slice(0, 5)
  // The demo's own quantities and names: a snapshot that changes no stock. The
  // cost column is written the way a CRC export writes thousands ("1.250"), so
  // the decimal question shows; it is left unmapped on confirmation.
  const header = lang === 'es' ? ['codigo', 'descripcion', 'existencia', 'costo'] : ['item_code', 'description', 'on_hand', 'cost']
  const line = (r, i, stockCol = true) => [r.sku, (r.display_name ?? '').replace(/[,;]/g, ' '),
    stockCol ? String(Math.round(Number(r.current_stock))) : '', ['1.250', '2.480', '12.900', '3.600', '8.750'][i % 5]].join(',')
  const file1 = [header.join(',')].concat(rows.map((r, i) => line(r, i))).join('\n') + '\n'

  if (s3ok) {
    // Leftovers of an earlier run with the same name are removed first.
    for (const s of await api('GET', '/file-drop/sources')) if (s.name === l.folderName) await api('DELETE', `/file-drop/sources/${s.id}`).catch(() => {})
    for (const p of await api('GET', '/inventory-sync/profiles')) if ((p.name || '').includes(l.folderName)) await api('DELETE', `/inventory-sync/profiles/${p.id}`).catch(() => {})
    await app.go('/sincronizacion', { wait: 2000 })

    await page.getByRole('button', { name: l.addFolder }).click()
    const form = page.locator('div').filter({ has: page.getByRole('button', { name: l.save, exact: true }) })
      .filter({ has: page.locator('label', { hasText: l.fKind }) }).last()
    await field(form, l.fName).fill(l.folderName)
    await field(form, l.fKind).selectOption('s3')
    await field(form, l.fBucket).fill(S3.bucket)
    await field(form, l.fPrefix).fill(`${prefix}/`)
    await field(form, l.fEndpoint).fill(S3.endpoint)
    await field(form, l.fRegion).fill(S3.region)
    await field(form, l.fAccess).fill(S3.access)
    await field(form, l.fSecret).fill(S3.secret)
    await field(form, l.fFeeds).selectOption('stock')
    await field(form, l.fInterval).fill('15')
    await field(form, l.fMode).selectOption('snapshot')
    await field(form, l.fExpected).selectOption('1440')
    await page.waitForTimeout(300)
    await clip(app, lang, 'sincronizacion-03-agregar-carpeta', cardWith(page, lang === 'es' ? 'Carpetas de archivos (SFTP y S3)' : 'File drops (SFTP and S3)'), { top: true })
    await form.getByRole('button', { name: l.save, exact: true }).click()
    await settle(page, 1500)
    sourceId = (await api('GET', '/file-drop/sources')).find(s => s.name === l.folderName)?.id

    s3put(`${prefix}/${fileName}`, file1)
    const li = page.locator('li').filter({ hasText: l.folderName }).first()
    await li.getByRole('button', { name: l.test }).click()
    await settle(page, 2500)
    await clip(app, lang, 'sincronizacion-04-carpeta', li)

    // Two looks a minute apart: a file is read once it stopped growing.
    await api('POST', `/file-drop/sources/${sourceId}/check`)
    await page.waitForTimeout(65_000)
    await api('POST', `/file-drop/sources/${sourceId}/check`)
    await app.go('/sincronizacion', { wait: 2500 })

    // The overview, with the held first file and the sources unfolded.
    const ov = page.locator('div').filter({ has: page.locator(`[aria-label="${lang === 'es' ? 'Existencias' : 'Stock'}"]`) }).last()
    const srcBtn = page.getByRole('button', { name: new RegExp(`^. ${l.sources}`) })
    if (await srcBtn.isVisible().catch(() => false)) await srcBtn.click()
    await clip(app, lang, 'sincronizacion-02-existencias', ov)
    await page.evaluate(() => document.querySelector('main')?.scrollTo?.(0, 0))
    await shot(app, lang, 'sincronizacion-01-pantalla')

    // The confirmation panel of the first file.
    const fileRow = page.locator('tr').filter({ hasText: fileName }).first()
    await fileRow.getByRole('button', { name: l.review }).click()
    const dlg = page.getByRole('dialog').first()
    await dlg.waitFor({ timeout: 10_000 })
    await clip(app, lang, 'sincronizacion-05-confirmar', dlg, { top: true })
    // Keep the demo's costs: the cost column is not loaded.
    await field(dlg, l.costField).selectOption('')
    const dec = dlg.locator('select').filter({ has: page.locator('option[value="comma"]') })
    if (await dec.count()) await dec.first().selectOption('comma')
    await dlg.getByRole('button', { name: l.confirmLoad }).click()
    await dlg.waitFor({ state: 'detached', timeout: 60_000 }).catch(() => {})
    await settle(page, 1500)
    await clip(app, lang, 'sincronizacion-06-aplicado', cardWith(page, lang === 'es' ? 'Carpetas de archivos (SFTP y S3)' : 'File drops (SFTP and S3)'))

    // The sync the confirmation created: detail, health, history and run detail.
    const prof = page.locator('ul[data-tour="sync.list"] li').filter({ hasText: l.folderName }).getByRole('button').first()
    if (await prof.isVisible().catch(() => false)) {
      await prof.click()
      await settle(page, 1500)
      const detail = page.locator('#sync-detail')
      await clip(app, lang, 'sincronizacion-08-detalle', detail, { top: true })
      const runBtn = page.getByRole('button', { name: l.runDetail }).first()
      if (await runBtn.isVisible().catch(() => false)) {
        await runBtn.click()
        await settle(page, 1500)
        const hist = page.locator('h2[data-tour="sync.history"]').locator('xpath=..')
        await hist.evaluate(n => n.scrollIntoView({ block: 'start' }))
        await page.waitForTimeout(400)
        await shot(app, lang, 'sincronizacion-09-historial')
      }
    }

    // An ERP upgrade renames the stock column: the next file is held.
    const header2 = [...header]; header2[2] = lang === 'es' ? 'existencia_disponible' : 'available_qty'
    const file2 = [header2.join(',')].concat(rows.map((r, i) => line(r, i))).join('\n') + '\n'
    const fileName2 = lang === 'es' ? 'existencias_erp_v2.csv' : 'erp_stock_v2.csv'
    s3put(`${prefix}/${fileName2}`, file2)
    await api('POST', `/file-drop/sources/${sourceId}/check`)
    await page.waitForTimeout(65_000)
    await api('POST', `/file-drop/sources/${sourceId}/check`)
    await app.go('/sincronizacion', { wait: 2500 })
    const row2 = page.locator('tr').filter({ hasText: fileName2 }).first()
    const rv2 = row2.getByRole('button', { name: l.review })
    if (await rv2.isVisible().catch(() => false)) {
      await rv2.click()
      const dlg2 = page.getByRole('dialog').first()
      await dlg2.waitFor({ timeout: 10_000 })
      await field(dlg2, l.stockField).selectOption(header2[2])
      await page.waitForTimeout(300)
      await clip(app, lang, 'sincronizacion-07-columnas-cambiaron', dlg2, { top: true })
      // The remap proposes every column of the new file again, cost included:
      // leave it out, as on the first confirmation, so the demo's costs stay.
      await field(dlg2, l.costField).selectOption('').catch(() => {})
      await dlg2.getByRole('button', { name: l.remapApply }).click()
      await dlg2.waitFor({ state: 'detached', timeout: 60_000 }).catch(() => {})
      await settle(page, 1500)
    }
  }

  // For developers › transform tester, and the known limits.
  await app.go('/sincronizacion', { wait: 2500 })
  const devBtn = page.getByRole('button', { name: new RegExp(`^${l.dev}`) })
  await devBtn.click()
  await page.getByRole('tab', { name: l.testerTab }).click()
  await page.getByRole('button', { name: l.testerRun, exact: true }).click()
  await page.waitForTimeout(1200)
  await clip(app, lang, 'sincronizacion-11-desarrolladores', page.getByRole('tab', { name: l.testerTab }).locator('xpath=../..'), { top: true })
  const lim = page.getByText(l.limits, { exact: true })
  await lim.click()
  await page.waitForTimeout(500)
  await clip(app, lang, 'sincronizacion-12-limites', page.locator('details').filter({ has: lim }), { top: true })

  if (s3ok && !KEEP) {
    for (const p of await api('GET', '/inventory-sync/profiles')) if ((p.name || '').includes(l.folderName)) await api('DELETE', `/inventory-sync/profiles/${p.id}`).catch(e => console.log('  !! profile delete', e.message))
    if (sourceId) await api('DELETE', `/file-drop/sources/${sourceId}`).catch(e => console.log('  !! source delete', e.message))
  }
}

// ── Run ─────────────────────────────────────────────────────────────────────

const demo = await demoStock()
console.log(`demo: default warehouse ${demo.warehouse}, ${demo.rows.length} stock rows, ${demo.warehouses.length} warehouses`)
for (const lang of LANGS) {
  console.log(`== ${lang}`)
  // The sync screen is long: a taller window keeps its panels whole.
  const app = await openApp({ lang, height: 1000 })
  try {
    if (ONLY.has('inventario')) await inventario(app, lang)
    if (ONLY.has('configurar')) await configurar(app, lang, demo)
    if (ONLY.has('conteo')) await conteo(app, lang, await demoStock())
  } finally { await app.close() }
  if (ONLY.has('sync')) {
    const tall = await openApp({ lang, height: 1500 })
    try { await sync(tall, lang, await demoStock()) } finally { await tall.close() }
  }
  if (ONLY.has('vacio')) await vacio(lang).catch(e => console.log('  !! vacio', e.message))
}
console.log('done')
