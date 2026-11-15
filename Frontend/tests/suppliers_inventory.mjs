/**
 * Suppliers and inventory, driven like a user and checked in the database.
 *
 * Screens: /proveedores, /inventario, /conteo-fisico, /configurar-inventario,
 * the transfers tab of /pedidos, and /condiciones-comerciales.
 *
 * A company is minted for the run (login ends in @stockai.demo) and erased at
 * the end. No forecast is trained: everything here works on stock alone, which
 * is the state a new company is in for its first days. The fixtures in
 * `tests/fixtures/suppliers_inventory/` are small and hand-written, so every
 * number below is exact. If one drifts, the product changed: investigate before
 * loosening it.
 *
 * Every action is asserted twice: on the screen and with a direct query against
 * the database. Each step runs inside its own guard — an early failure is
 * reported as a FAIL and the later steps still run (and say so, if they depend
 * on it), instead of silently disappearing.
 *
 * A viewer of the same company is invited through `POST /users` and finishes
 * the invitation through `fixtures/suppliers_inventory/activate_user.py` (the
 * setup mail cannot reach an @stockai.demo address). For each mutating action
 * the viewer is checked on screen (the control is not offered) AND against the
 * API (403) with the database unchanged.
 *
 * Deliberately not driven through the UI, and why:
 *   - creating a transfer: the only buttons that create one are the forecast's
 *     transfer SUGGESTIONS (/inventario per-warehouse tab, /hoy), which need a
 *     trained forecast. The transfer is created through the same endpoint those
 *     buttons call; everything after it (receive, partial, reverse, cancel) is
 *     driven on /pedidos.
 *   - reactivating ONE supplier: the screen offers no way to do it (see the
 *     check that says so); the endpoint is exercised directly.
 *
 * Run:   node tests/suppliers_inventory.mjs     (from Frontend/)
 * Needs: the app on :5000 (SMOKE_BASE) and the LOCAL test database
 *        (DATABASE_URL, default postgresql://postgres:postgres@localhost:5545/forecasting).
 * Exit:  non-zero if any check failed. SI_KEEP=1 keeps the company afterwards.
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { BASE, login, createReporter, newBrowser, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const FIXTURES = path.join(HERE, 'fixtures', 'suppliers_inventory')
const ACTIVATE = path.join(FIXTURES, 'activate_user.py')
const DB_URL = process.env.DATABASE_URL ||
  'postgresql://postgres:postgres@localhost:5545/forecasting'
const SHOTS = path.join(os.tmpdir(), 'suppliers_inventory')
fs.mkdirSync(SHOTS, { recursive: true })

const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const { group, check, report } = createReporter()

// ── Database ─────────────────────────────────────────────────────────────────

async function runPy(script, ...args) {
  const { stdout } = await execFileAsync(PYTHON, [script, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024, env: { ...process.env, DATABASE_URL: DB_URL },
  })
  return JSON.parse(stdout)
}
let tenantId = ''
const rows = (statement) => runPy(DB_HELPER, 'select', tenantId, statement)
const one = async (statement) => (await rows(statement))[0] ?? null
const count = async (statement) => Number((await one(statement)).n)
const esc = (s) => String(s).replace(/'/g, "''")

/** Current stock of one (sku, warehouse) row; null when the row does not exist. */
async function stockOf(sku, warehouse = 'principal') {
  const r = await one(`SELECT current_stock FROM inventory_stock WHERE tenant_id = %(t)s
                         AND sku = '${esc(sku)}' AND warehouse = '${esc(warehouse)}'`)
  return r ? Number(r.current_stock) : null
}

/** Poll until `read()` returns something truthy; returns the last value either way. */
async function until(read, { timeout = 30000, every = 700 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}

/** Poll a read until it equals `want` (writes land a beat after the click). */
async function settles(read, want, timeout = 30000) {
  let last
  await until(async () => (last = await read()) === want, { timeout })
  return last
}

// ── API (used for setup, the transfer create and the viewer's 403s) ──────────

async function apiLogin(email, password) {
  const r = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const j = await r.json()
  if (!r.ok) throw new Error(`login ${email} -> ${r.status} ${JSON.stringify(j).slice(0, 200)}`)
  CREDENTIALS.set(j.data.access_token, { email, password })
  return j.data.access_token
}

// An access token lives 15 minutes and this suite can run longer than that
// (much longer when other suites share the machine). The token a step was
// handed stays its handle: a 401 `token_expired` signs the same person in
// again once, the newest token is remembered against every older handle, and
// the call is retried. Anything else — a 401 for another reason, a 403 — is
// returned untouched, because that IS what the viewer checks assert.
const CREDENTIALS = new Map()   // token -> { email, password }
const RENEWED = new Map()       // any token handed out -> the newest one for that person

async function withFreshToken(token, call) {
  const current = RENEWED.get(token) || token
  let res = await call(current)
  if (res.status === 401 && res.expired && CREDENTIALS.has(current)) {
    const { email, password } = CREDENTIALS.get(current)
    const next = await apiLogin(email, password)
    RENEWED.set(token, next)
    RENEWED.set(current, next)
    res = await call(next)
  }
  return res
}

async function api(token, method, route, body) {
  return withFreshToken(token, async (t) => {
    const r = await fetch(`${BASE}/api${route}`, {
      method,
      headers: { Authorization: `Bearer ${t}`, ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
    let json = null
    try { json = await r.json() } catch { /* 204 */ }
    return { status: r.status, body: json, expired: r.status === 401 && JSON.stringify(json || {}).includes('expired') }
  })
}

async function apiUpload(token, route, file) {
  const res = await withFreshToken(token, async (t) => {
    const fd = new FormData()
    fd.append('file', new Blob([fs.readFileSync(path.join(FIXTURES, file))]), file)
    const r = await fetch(`${BASE}/api${route}`, { method: 'POST', headers: { Authorization: `Bearer ${t}` }, body: fd })
    let text = ''
    try { text = await r.text() } catch { /* empty */ }
    return { status: r.status, expired: r.status === 401 && text.includes('expired') }
  })
  return res.status
}

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3']
const quietTours = (tours) => {
  localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
  localStorage.setItem('stockai_storage_notice',
    JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
}

const { browser, ctx, page } = await newBrowser({ width: 1440, height: 900 })
await ctx.addInitScript(quietTours, TOURS)

const pageErrors = []
const serverErrors = []
function watch(p, tag) {
  p.on('pageerror', e => pageErrors.push(`${tag}: ${String(e.message || e).slice(0, 160)}`))
  p.on('response', r => {
    if (r.status() >= 500) serverErrors.push(`${tag}: ${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`)
  })
}
watch(page, 'admin')

const appears = (loc, ms = 30000) =>
  loc.first().waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
const shown = (loc) => loc.first().isVisible().catch(() => false)
const gone = (loc, ms = 15000) =>
  loc.first().waitFor({ state: 'hidden', timeout: ms }).then(() => true, () => false)
const btnOf = (p) => (name, exact = true) => p.getByRole('button', { name, exact })
const btn = btnOf(page)
const visibleOnly = (loc) => loc.filter({ visible: true })

async function closeTour(p = page) {
  for (const name of ['Cerrar tutorial', 'Entendido']) {
    const b = p.getByRole('button', { name, exact: true })
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}
async function go(route, p = page) { await visit(p, route); await closeTour(p) }
const bodyText = (p = page) => p.evaluate(() => document.body.innerText || '')

async function chooseFile(trigger, file, p = page) {
  const [chooser] = await Promise.all([
    p.waitForEvent('filechooser', { timeout: 30000 }),
    trigger.click(),
  ])
  await chooser.setFiles(path.join(FIXTURES, file))
}

/** Open a MenuButton by its accessible name and pick one of its items. */
async function menuPick(menuName, itemName, p = page) {
  await p.getByRole('button', { name: menuName }).first().click()
  const item = p.getByRole('menuitem', { name: itemName })
  if (await appears(item, 5000)) { await item.first().click(); return true }
  // Some menus render plain buttons rather than menuitems.
  const plain = p.getByRole('button', { name: itemName, exact: true })
  if (await appears(plain, 3000)) { await plain.first().click(); return true }
  return false
}

/** The labels a MenuButton offers, read without choosing any. */
async function menuLabels(menuName, p = page) {
  await p.getByRole('button', { name: menuName }).first().click()
  await p.waitForTimeout(400)
  const labels = await p.getByRole('menuitem').allInnerTexts().catch(() => [])
  await p.keyboard.press('Escape').catch(() => {})
  await p.waitForTimeout(200)
  return labels.map(s => s.trim())
}

/** Confirm the app's ConfirmDialog with its confirm button. */
async function confirmDialog(label = 'Confirmar', p = page) {
  const dialog = p.getByRole('dialog').last()
  await dialog.waitFor({ state: 'visible', timeout: 10000 })
  await dialog.getByRole('button', { name: label, exact: true }).click()
}

/** Run one step; an exception is a FAIL with a screenshot, never a silent skip. */
async function step(name, fn) {
  group(name)
  try {
    await fn()
  } catch (err) {
    check(false, `step aborted: ${String(err.message || err).split('\n')[0].slice(0, 220)}`)
    const shot = path.join(SHOTS, `${name.replace(/\W+/g, '_')}.png`)
    await page.screenshot({ path: shot }).catch(() => {})
    console.log(`  (screenshot: ${shot}; url ${page.url()})`)
  }
}

// ── The run ──────────────────────────────────────────────────────────────────

const stamp = Date.now()
const company = `E2E Proveedores ${stamp}`
let adminToken = ''
let viewerToken = ''
let viewerEmail = ''
let viewerCtx = null
let viewer = null
let countId = ''
let transfer1 = ''
let transfer3 = ''

await step('setup', async () => {
  const account = await runPy(DB_HELPER, 'make-tenant', company, `si-admin-${stamp}@stockai.demo`)
  tenantId = account.tenant_id
  adminToken = await apiLogin(account.email, account.password)
  await login(page, { email: account.email, password: account.password })
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`) === 0 &&
        await count(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s`) === 0,
        'the new company starts with no suppliers and no stock')

  // The viewer: invited by the admin, then finishing the invitation.
  viewerEmail = `si-viewer-${stamp}@stockai.demo`
  const invite = await api(adminToken, 'POST', '/users', { email: viewerEmail, role: 'viewer', full_name: 'Vera Viewer' })
  check(invite.status === 201, 'the admin invites a viewer (POST /users -> 201)', String(invite.status))
  const vRow = await one(`SELECT id, role, status FROM users WHERE tenant_id = %(t)s AND email = '${esc(viewerEmail)}'`)
  check(vRow?.role === 'viewer' && vRow?.status === 'pending_confirmation',
        'DB: the invited user is a viewer, pending confirmation', JSON.stringify(vRow))
  const { password } = await runPy(ACTIVATE, tenantId, vRow.id)
  viewerToken = await apiLogin(viewerEmail, password)
  check(!!viewerToken, 'the viewer can sign in once the invitation is completed')
  viewerCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  await viewerCtx.addInitScript(quietTours, TOURS)
  viewer = await viewerCtx.newPage()
  watch(viewer, 'viewer')
  await login(viewer, { email: viewerEmail, password })
})

// ── Suppliers ────────────────────────────────────────────────────────────────

await step('suppliers: import a file', async () => {
  await go('/proveedores')
  await btn('Importar proveedores').first().click()
  await chooseFile(btn('Elegir archivo'), '01_suppliers.csv')
  const confirm = btn(/Importar proveedores \(\d+\)/, false)
  check(await appears(confirm), 'the preview offers "Importar proveedores (n)"')
  const label = await visibleOnly(confirm).first().innerText().catch(() => '')
  check(/\(2\)/.test(label), 'the preview counts 2 suppliers', label)
  await confirm.first().click()
  check(await appears(page.getByText(/Listo: 2 proveedores creados/)), 'the screen says "Listo: 2 proveedores creados"')
  const saved = await rows(`SELECT name, lead_time_days, lead_time_std, review_period_days, payment_terms_days, email, active
                              FROM suppliers WHERE tenant_id = %(t)s ORDER BY name`)
  check(saved.length === 2, 'DB: 2 suppliers saved', String(saved.length))
  const alfa = saved.find(s => s.name === 'Alfa Distribuciones E2E')
  const beta = saved.find(s => s.name === 'Beta Lacteos E2E')
  check(alfa && Number(alfa.lead_time_days) === 10 && Number(alfa.lead_time_std) === 2 &&
        Number(alfa.review_period_days) === 7 && Number(alfa.payment_terms_days) === 30 &&
        alfa.email === 'pedidos@alfa.example' && alfa.active === true,
        'DB: Alfa = 10 days ±2, every 7 days, 30 days credit, its email, active', JSON.stringify(alfa))
  check(beta && Number(beta.lead_time_days) === 3 && Number(beta.lead_time_std) === 1 &&
        Number(beta.payment_terms_days) === 15, 'DB: Beta = 3 days ±1, 15 days credit', JSON.stringify(beta))
  await btn('Cerrar').last().click().catch(() => {})
  check(await appears(page.getByText('2 proveedores', { exact: true })), 'the list counts "2 proveedores"')
  const alfaRow = page.locator('tr', { hasText: 'Alfa Distribuciones E2E' })
  check(await appears(alfaRow), 'Alfa is listed')
  check(/10d/.test(await alfaRow.first().innerText()) && /±2d/.test(await alfaRow.first().innerText()),
        'Alfa\'s row reads 10d and ±2d')
})

await step('suppliers: create by hand', async () => {
  await go('/proveedores')
  await btn('Agregar proveedor').first().click()
  check(await appears(page.getByText('Nuevo proveedor', { exact: true })), 'the form opens as "Nuevo proveedor"')
  const save = btn('Crear proveedor')
  check(await save.isDisabled(), '"Crear proveedor" is disabled while the name is empty')
  await page.locator('input[name="supplier_name"]').fill('Gamma Importadora E2E')
  await page.locator('input[name="supplier_email"]').fill('compras@gamma.example')
  await page.locator('input[name="supplier_lead_time_days"]').fill('21')
  await page.locator('input[name="supplier_lead_time_std"]').fill('4')
  await page.locator('input[name="supplier_review_period_days"]').fill('14')
  await page.locator('select[name="supplier_payment_terms"]').selectOption('30 días')
  await page.locator('textarea[name="supplier_notes"]').fill('Contenedor cada 2 semanas.')
  await save.click()
  const gammaRow = page.locator('tr', { hasText: 'Gamma Importadora E2E' })
  check(await appears(gammaRow), 'Gamma appears in the list')
  check(await appears(page.getByText('3 proveedores', { exact: true })), 'the list counts "3 proveedores"')
  const g = await one(`SELECT lead_time_days, lead_time_std, review_period_days, payment_terms, payment_terms_days,
                              lead_time_set_by, email, notes, active
                         FROM suppliers WHERE tenant_id = %(t)s AND name = 'Gamma Importadora E2E'`)
  check(g && Number(g.lead_time_days) === 21 && Number(g.lead_time_std) === 4 && Number(g.review_period_days) === 14,
        'DB: Gamma = 21 days ±4, ordered every 14 days', JSON.stringify(g))
  check(g?.payment_terms === '30 días' && Number(g?.payment_terms_days) === 30,
        'DB: payment terms "30 días" became 30 days of credit', JSON.stringify(g))
  check(g?.lead_time_set_by === 'user', 'DB: the typed lead time is recorded as the user\'s', String(g?.lead_time_set_by))
  check(g?.email === 'compras@gamma.example' && g?.notes === 'Contenedor cada 2 semanas.' && g?.active === true,
        'DB: email and notes saved, supplier active')

  // A supplier created with the lead time left empty: nobody "declared" 15 days.
  await btn('Agregar proveedor').first().click()
  await page.locator('input[name="supplier_name"]').fill('Delta Sin Plazo E2E')
  await btn('Crear proveedor').click()
  check(await appears(page.locator('tr', { hasText: 'Delta Sin Plazo E2E' })), 'Delta (no lead time typed) appears')
  const d = await one(`SELECT lead_time_days, lead_time_set_by FROM suppliers WHERE tenant_id = %(t)s AND name = 'Delta Sin Plazo E2E'`)
  check(d && Number(d.lead_time_days) === 15 && d.lead_time_set_by === null,
        'DB: Delta plans with the assumed 15 days, NOT recorded as declared', JSON.stringify(d))
  check(/15d/.test(await page.locator('tr', { hasText: 'Delta Sin Plazo E2E' }).first().innerText()),
        'Delta\'s row reads 15d')
})

await step('suppliers: edit lead time and terms', async () => {
  await go('/proveedores')
  await page.getByRole('button', { name: 'Editar: Gamma Importadora E2E', exact: true }).click()
  check(await appears(page.getByText('Editar proveedor', { exact: true })), 'the form opens as "Editar proveedor"')
  const lead = page.locator('input[name="supplier_lead_time_days"]')
  check(await lead.inputValue() === '21', 'the form is pre-filled with 21 days', await lead.inputValue())
  check(await page.locator('select[name="supplier_payment_terms"]').inputValue() === '30 días', 'and "30 días"')
  await lead.fill('25')
  await page.locator('select[name="supplier_payment_terms"]').selectOption('60 días')
  await btn('Actualizar').click()
  check(await gone(page.getByText('Editar proveedor', { exact: true })), 'the form closes on save')
  const g = await one(`SELECT lead_time_days, payment_terms, payment_terms_days, lead_time_std
                         FROM suppliers WHERE tenant_id = %(t)s AND name = 'Gamma Importadora E2E'`)
  check(Number(g?.lead_time_days) === 25 && g?.payment_terms === '60 días' && Number(g?.payment_terms_days) === 60,
        'DB: Gamma now 25 days, "60 días", 60 days of credit', JSON.stringify(g))
  check(Number(g?.lead_time_std) === 4, 'DB: the untouched variability stays 4', JSON.stringify(g))
  const row = page.locator('tr', { hasText: 'Gamma Importadora E2E' }).first()
  check(/25d/.test(await row.innerText()) && /60 días/.test(await row.innerText()), 'the row reads 25d and "60 días"')
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`) === 4, 'DB: editing created no new row')
})

await step('suppliers: price breaks (commercial terms) with undo', async () => {
  await go('/proveedores')
  const alfaId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = 'Alfa Distribuciones E2E'`)).id
  const breaksSql = `SELECT sku, min_qty, unit_price FROM supplier_price_breaks WHERE tenant_id = %(t)s AND supplier_id = '${alfaId}'`
  await page.getByRole('button', { name: 'Escalas de precio: Alfa Distribuciones E2E' }).click()
  check(await appears(page.getByText('Este proveedor todavía no tiene escalas de precio registradas.')), 'the panel starts empty')
  await page.locator('input[name="pricebreak_sku"]').fill('SI-005')
  await page.locator('input[name="pricebreak_min_qty"]').fill('-5')
  check(await appears(page.getByText('La cantidad mínima tiene que ser mayor que 0.'), 5000), 'a negative quantity says why it is refused')
  check(await btn('Agregar escala').isDisabled(), 'and "Agregar escala" is disabled')
  await page.locator('input[name="pricebreak_min_qty"]').fill('100')
  await page.locator('input[name="pricebreak_unit_price"]').fill('900')
  await btn('Agregar escala').click()
  check(await appears(page.getByRole('button', { name: 'Eliminar escala: SI-005' })), 'the tier SI-005 is listed')
  const saved = await rows(breaksSql)
  check(saved.length === 1 && Number(saved[0].min_qty) === 100 && Number(saved[0].unit_price) === 900,
        'DB: one tier, 100+ units at 900', JSON.stringify(saved))
  // Delete, then undo inside the toast's window.
  await page.getByRole('button', { name: 'Eliminar escala: SI-005' }).first().click()
  check(await appears(page.getByText('Escala de precio eliminada')), 'a toast offers to undo the deletion')
  await btn('Deshacer').first().click()
  await page.waitForTimeout(7000)   // well past the 5.5 s window
  check((await rows(breaksSql)).length === 1, 'DB: undone, the tier is still there after the window')
  check(await shown(page.getByRole('button', { name: 'Eliminar escala: SI-005' })), 'and still on screen')
  // Delete for real.
  await page.getByRole('button', { name: 'Eliminar escala: SI-005' }).first().click()
  check(await settles(async () => (await rows(breaksSql)).length, 0, 20000) === 0,
        'DB: without undo, the tier is deleted once the window closes')
})

await step('suppliers: search', async () => {
  await go('/proveedores')
  const search = page.locator('input[name="supplier_search"]')
  await search.fill('Gamma')
  check(await appears(page.getByText('1 proveedor', { exact: true })), '"Gamma" -> "1 proveedor"')
  check(await shown(page.locator('tr', { hasText: 'Gamma Importadora E2E' })) &&
        !(await shown(page.locator('tr', { hasText: 'Alfa Distribuciones E2E' }))), 'only Gamma is listed')
  await search.fill('pedidos@alfa')
  check(await appears(page.locator('tr', { hasText: 'Alfa Distribuciones E2E' })) &&
        await appears(page.getByText('1 proveedor', { exact: true })), 'searching the email finds Alfa only')
  await search.fill('no-existe-zzz')
  check(await appears(page.getByText('Ningún proveedor coincide', { exact: true })), 'a miss says "Ningún proveedor coincide"')
  await page.getByRole('button', { name: 'Borrar búsqueda' }).first().click()
  check(await appears(page.getByText('4 proveedores', { exact: true })), 'clearing it lists all 4 again')
})

// ── Stock: import, hand edits, supplier link ─────────────────────────────────

const stockSql = `SELECT sku, warehouse, display_name, current_stock, min_stock, lead_time_days, unit_cost, sale_price,
                         moq, supplier, barcode, category, unit_of_measure, lead_time_set_by
                    FROM inventory_stock WHERE tenant_id = %(t)s ORDER BY sku, warehouse`

await step('stock: import a file on /inventario', async () => {
  await go('/inventario')
  check(await appears(page.getByText('Bienvenido al módulo de inventario')), 'an empty company sees the welcome state')
  // The menu entry opens the one stock importer (the same wizard as
  // /configurar-inventario) over this screen; it has no importer of its own.
  const picked = await (async () => {
    await page.getByRole('button', { name: 'Más acciones' }).first().click()
    const item = page.getByRole('menuitem', { name: 'Importar stock (CSV)' })
    if (!(await appears(item, 5000))) return false
    await item.click()
    const pick = page.getByRole('dialog').getByRole('button', { name: 'Elegir archivo', exact: true })
    if (!(await appears(pick, 5000))) return false
    await chooseFile(pick, '02_stock_principal.csv')
    return true
  })()
  check(picked, '"Más acciones" › "Importar stock (CSV)" opens the import wizard')
  const confirmImport = page.getByRole('button', { name: /^Importar \(\d+\)$/ })
  check(await appears(confirmImport, 60000), 'the wizard offers "Importar (n)"')
  check(/\(6\)/.test(await confirmImport.first().innerText()), 'with 6 rows', await confirmImport.first().innerText())
  await confirmImport.first().click()
  check(await appears(page.getByText('Productos importados: 6.')), 'the wizard says "Productos importados: 6."')
  await page.getByRole('dialog').getByRole('button', { name: 'Cerrar' }).first().click()
  const saved = await rows(stockSql)
  check(saved.length === 6, 'DB: 6 stock rows', String(saved.length))
  const s1 = saved.find(r => r.sku === 'SI-001')
  check(s1 && s1.warehouse === 'principal' && Number(s1.current_stock) === 120 && Number(s1.min_stock) === 30 &&
        Number(s1.lead_time_days) === 10 && Number(s1.unit_cost) === 1500 && Number(s1.sale_price) === 2100 &&
        Number(s1.moq) === 12 && s1.supplier === 'Alfa Distribuciones E2E' && s1.barcode === '7790000000011' &&
        s1.display_name === 'Aceite Girasol 1L' && s1.unit_of_measure === 'botella',
        'DB: SI-001 carries every column of the file', JSON.stringify(s1))
  check(saved.map(r => `${r.sku}:${Number(r.current_stock)}`).join(',') ===
        'SI-001:120,SI-002:80,SI-003:200,SI-004:45,SI-005:300,SI-006:75',
        'DB: the six stock quantities are exactly the file\'s', saved.map(r => `${r.sku}:${Number(r.current_stock)}`).join(','))
  check(await count(`SELECT count(*) AS n FROM warehouses WHERE tenant_id = %(t)s`) === 1 &&
        (await one(`SELECT name FROM warehouses WHERE tenant_id = %(t)s`))?.name === 'principal',
        'DB: one warehouse, "principal"')
  check(await appears(page.getByTestId('inv-stock-only')), 'with no forecast the screen says it shows stock only')
  check(/ves la existencia de tus 6 productos/.test(await bodyText()), 'and names 6 products')
  for (const name of ['Aceite Girasol 1L', 'Leche Entera 1L', 'Galletas Soda 200g']) {
    check(await shown(page.getByText(name, { exact: true })), `"${name}" is listed`)
  }
  // 120x1500 + 80x1800 + 200x700 + 45x2600 + 300x950 + 75x400 = 896,000: every
  // product has a cost and a stock, so the value is known without a forecast.
  const kpiText = await page.locator('[data-tour="inv.filters"]').first().innerText().catch(() => '')
  check(/896[.,\s]?000/.test(kpiText), 'the "Valor inventario" card shows 896,000 (stock x cost)',
        kpiText.replace(/\s+/g, ' ').slice(0, 160))
})

await step('stock: edit by hand in "Actualizar stock"', async () => {
  await go('/inventario')
  await btn('Actualizar stock').first().click()
  const s1 = page.locator('input[name="bulk-current-stock-SI-001"]')
  check(await appears(s1), 'the editor lists SI-001 with its stock field')
  check(await s1.inputValue() === '120', 'SI-001 shows 120', await s1.inputValue())
  const before = await one(`SELECT lead_time_days, lead_time_set_by, moq FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'SI-001'`)

  // Enter saves the one row.
  await s1.fill('95')
  await s1.press('Enter')
  check(await settles(() => stockOf('SI-001'), 95) === 95, 'DB: Enter saved SI-001 = 95')
  const after = await one(`SELECT lead_time_days, lead_time_set_by, moq FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'SI-001'`)
  check(JSON.stringify(after) === JSON.stringify(before),
        'DB: counting stock did not touch the lead time, its provenance or the MOQ', `${JSON.stringify(before)} -> ${JSON.stringify(after)}`)

  // Esc discards a row.
  const s3 = page.locator('input[name="bulk-current-stock-SI-003"]')
  await s3.fill('999')
  check(await appears(page.getByText('1 fila modificada')), 'a typed change is counted as "1 fila modificada"')
  await s3.press('Escape')
  check(await s3.inputValue() === '200', 'Esc puts SI-003 back to 200', await s3.inputValue())
  check(await stockOf('SI-003') === 200, 'DB: SI-003 untouched (200)')

  // Link a product to another supplier.
  const sup2 = page.locator('input[name="bulk-supplier-SI-002"]')
  await sup2.fill('Gamma Importadora E2E')
  await sup2.press('Enter')
  check(await settles(async () => (await one(`SELECT supplier FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'SI-002'`))?.supplier,
        'Gamma Importadora E2E') === 'Gamma Importadora E2E', 'DB: SI-002 is now supplied by Gamma')

  // "Guardar N cambios": several rows at once, without Enter.
  const s4 = page.locator('input[name="bulk-current-stock-SI-004"]')
  await s4.fill('50')
  const saveAll = page.locator('[data-tour="inv.save"]').filter({ visible: true }).first()
  check(/Guardar 1 cambio/.test(await saveAll.innerText()), 'the save button reads "Guardar 1 cambio"', await saveAll.innerText())
  await saveAll.click()
  check(await settles(() => stockOf('SI-004'), 50, 15000) === 50, 'DB: "Guardar 1 cambio" saved SI-004 = 50')
  check(await appears(page.getByText('Cambios guardados'), 8000), 'a toast says "Cambios guardados"')
  if (await stockOf('SI-004') !== 50) {
    // Keep the rest of the walk on the numbers it expects; the defect is recorded above.
    console.log('  (save-all did not write: saving SI-004 with Enter so the later steps run on the intended data)')
    await go('/inventario'); await btn('Actualizar stock').first().click()
    await page.locator('input[name="bulk-current-stock-SI-004"]').fill('50')
    await page.locator('input[name="bulk-current-stock-SI-004"]').press('Enter')
    await settles(() => stockOf('SI-004'), 50)
  }
})

await step('stock: edit a product in the full table and delete one', async () => {
  await go('/inventario')
  await page.getByRole('tab', { name: 'Todos los productos' }).click()
  const row = page.locator('tbody tr', { hasText: 'SI-006' }).first()
  check(await appears(row), 'the full table lists SI-006')
  await row.getByRole('button', { name: 'Editar', exact: true }).click()
  const supplierSel = page.locator('select[name="edit-supplier-SI-006"]')
  check(await appears(supplierSel), 'the in-place editor opens with a supplier picker')
  const options = await supplierSel.locator('option').allInnerTexts()
  check(options.includes('Gamma Importadora E2E') && options.includes('Delta Sin Plazo E2E'),
        'the picker lists the company\'s suppliers', options.join(' | '))
  await supplierSel.selectOption('Gamma Importadora E2E')
  await page.locator('input[name="edit-current-stock-SI-006"]').fill('70')
  await page.locator('input[name="edit-unit-cost-SI-006"]').fill('420')
  await page.locator('tr', { has: page.locator('select[name="edit-supplier-SI-006"]') })
    .getByRole('button', { name: /Guardar/ }).first().click()
  const r = await until(async () => {
    const x = await one(`SELECT current_stock, unit_cost, supplier FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'SI-006'`)
    return Number(x?.current_stock) === 70 ? x : null
  })
  check(r && Number(r.current_stock) === 70 && Number(r.unit_cost) === 420 && r.supplier === 'Gamma Importadora E2E',
        'DB: SI-006 = 70 units at 420, supplied by Gamma', JSON.stringify(r))

  // Delete it.
  await page.locator('tbody tr', { hasText: 'SI-006' }).first().getByRole('button', { name: 'Eliminar', exact: true }).click()
  check(await appears(page.getByText('SI-006?', { exact: false })), 'a confirmation names SI-006')
  await page.getByRole('button', { name: 'Sí, eliminar', exact: true }).click()
  check(await settles(() => count(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'SI-006'`), 0) === 0,
        'DB: SI-006 has no stock row left')
  check(await gone(page.locator('tbody tr', { hasText: 'SI-006' })), 'and it leaves the table')
  check(await count(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s`) === 5, 'DB: 5 stock rows remain')
})

await step('inventario: search, supplier view, sort', async () => {
  await go('/inventario')
  await page.getByRole('tab', { name: 'Todos los productos' }).click()
  const search = page.locator('input[name="inventory_search"]')
  const skuCount = page.getByText(/^\d+ SKUs?$/)
  await search.fill('Leche')
  check(await appears(page.getByText('1 SKU', { exact: true })), '"Leche" -> "1 SKU"')
  check(await shown(page.locator('tbody tr', { hasText: 'SI-003' })) && !(await shown(page.locator('tbody tr', { hasText: 'SI-001' }))),
        'only Leche Entera (SI-003) is listed')
  await search.fill('Gamma')
  check(await appears(page.getByText('1 SKU', { exact: true })) && await appears(page.locator('tbody tr', { hasText: 'SI-002' })),
        'searching a supplier name finds the product linked to it (SI-002)')
  await search.fill('zzz-nada')
  check(await appears(page.getByText('Ningún producto coincide con el filtro')), 'a miss says "Ningún producto coincide con el filtro"')
  await page.getByRole('button', { name: 'Borrar búsqueda' }).first().click().catch(async () => { await search.fill('') })
  check(await appears(page.getByText('5 SKUs', { exact: true })), 'cleared: "5 SKUs"', await skuCount.first().innerText().catch(() => ''))

  // Sort by stock, both ways. Stock now: SI-004 50, SI-002 80, SI-001 95, SI-003 200, SI-005 300.
  const order = async () => (await page.locator('tbody tr').allInnerTexts())
    .map(t => (t.match(/SI-\d{3}/) || [''])[0]).filter(Boolean).join(',')
  const stockHeader = page.locator('th[aria-sort] button').filter({ hasText: /^Stock/ })
  await stockHeader.first().click()
  check(await settles(order, 'SI-004,SI-002,SI-001,SI-003,SI-005', 15000) === 'SI-004,SI-002,SI-001,SI-003,SI-005',
        'Stock ascending: 50, 80, 95, 200, 300', await order())
  await stockHeader.first().click()
  check(await settles(order, 'SI-005,SI-003,SI-001,SI-002,SI-004', 15000) === 'SI-005,SI-003,SI-001,SI-002,SI-004',
        'Stock descending: 300, 200, 95, 80, 50', await order())

  // By supplier: SI-002 moved to Gamma, the rest stay with Alfa/Beta.
  await page.getByRole('tab', { name: 'Por proveedor' }).click()
  await page.waitForTimeout(1500)
  const text = await bodyText()
  const gammaAt = text.indexOf('Gamma Importadora E2E')
  check(gammaAt >= 0, 'the supplier view has a Gamma group')
  check(gammaAt >= 0 && /Azucar Morena 2kg/.test(text.slice(gammaAt, gammaAt + 400)),
        'and Azucar Morena (SI-002) sits under Gamma')
})

// ── Shrinkage ────────────────────────────────────────────────────────────────

await step('shrinkage: register an exit', async () => {
  await go('/inventario')
  const picked = await menuPick('Más acciones', 'Registrar salida')
  check(picked, '"Más acciones" offers "Registrar salida"')
  check(await appears(page.getByText('Registrar salida de inventario')), 'the dialog opens')
  const skuInput = page.locator('#shrinkage-sku')
  await skuInput.fill('SI-005')
  check(await appears(page.getByText(/Stock actual:\s*300/)), 'picking SI-005 shows "Stock actual: 300"')
  // Validation: a zero quantity is refused and nothing is written.
  await page.locator('#shrinkage-quantity').fill('0')
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).last().click()
  check(await appears(page.getByText('La cantidad debe ser mayor que 0')), 'quantity 0 -> "La cantidad debe ser mayor que 0"')
  check(await count(`SELECT count(*) AS n FROM inventory_shrinkage WHERE tenant_id = %(t)s`) === 0, 'DB: nothing recorded')
  await page.locator('#shrinkage-quantity').fill('12')
  await page.locator('#shrinkage-reason').selectOption('expiry')
  await page.locator('#shrinkage-notes').fill('Lote vencido E2E')
  check(/11[.,\s]?400/.test(await page.getByText(/Costo estimado:/).first().innerText().catch(() => '')),
        'the estimated cost reads 11,400 (12 x 950)')
  await page.getByRole('button', { name: 'Registrar salida', exact: true }).last().click()
  check(await appears(page.getByText('Salida registrada')), 'a toast says "Salida registrada"')
  check(await settles(() => stockOf('SI-005'), 288) === 288, 'DB: SI-005 went 300 -> 288')
  const s = await one(`SELECT sku, warehouse, quantity, reason, unit_cost, total_cost, notes FROM inventory_shrinkage WHERE tenant_id = %(t)s`)
  check(s && s.sku === 'SI-005' && s.warehouse === 'principal' && Number(s.quantity) === 12 && s.reason === 'expiry' &&
        Number(s.unit_cost) === 950 && Number(s.total_cost) === 11400 && s.notes === 'Lote vencido E2E',
        'DB: one shrinkage row, 12 x 950 = 11,400, expiry, principal', JSON.stringify(s))
})

// ── Physical count ───────────────────────────────────────────────────────────

await step('physical count: count, review, apply', async () => {
  await go('/inventario')
  check(await menuPick('Más acciones', 'Conteo físico'), '"Más acciones" leads to "Conteo físico"')
  await page.waitForURL(/conteo-fisico/, { timeout: 60000 })
  await page.waitForSelector('.page-content', { timeout: 60000 })
  check(await appears(page.getByText('Todavía no has hecho ningún conteo.')), 'no count yet')
  await btn('Empezar conteo').click()
  await page.waitForURL(/conteo-fisico\?id=/, { timeout: 60000 })
  countId = new URL(page.url()).searchParams.get('id') || ''
  const c = await one(`SELECT status, warehouse FROM stock_counts WHERE tenant_id = %(t)s AND id = '${esc(countId)}'`)
  check(c?.status === 'open' && c?.warehouse === 'principal', 'DB: an open count of "principal"', JSON.stringify(c))

  const code = page.getByRole('textbox', { name: 'Código de barras o SKU' })
  const qty = page.getByRole('textbox', { name: 'Cantidad contada' })
  check(await appears(code), 'the code field is ready')
  // Wait for the catalogue to land (the first lookup otherwise goes to the server).
  await page.waitForTimeout(1500)

  // Leche by its barcode: system 200, counted 190.
  await code.fill('7790000000035'); await code.press('Enter')
  check(await appears(page.getByText('Leche Entera 1L').first()), 'the barcode finds "Leche Entera 1L"')
  check(await appears(page.getByText('SI-003 · caja · Sistema: 200')), 'its card says "Sistema: 200"')
  await qty.fill('190'); await qty.press('Enter')
  check(await appears(page.getByText('-10', { exact: true })), 'the difference reads -10')
  await btn('Siguiente').click()

  // Queso by its SKU: system 50, counted 52.
  await code.fill('SI-004'); await code.press('Enter')
  check(await appears(page.getByText('SI-004 · unidad · Sistema: 50')), '"SI-004" finds Queso Fresco, "Sistema: 50"')
  await qty.fill('52'); await qty.press('Enter')
  check(await appears(page.getByText('+2', { exact: true })), 'the difference reads +2')
  await btn('Siguiente').click()

  // Aceite: counted exactly what the system says.
  await code.fill('SI-001'); await code.press('Enter')
  await qty.fill('95'); await qty.press('Enter')
  await btn('Siguiente').click()

  // An unknown code is said out loud and counts nothing.
  await code.fill('NO-EXISTE-77'); await code.press('Enter')
  check(await appears(page.getByText('No encontramos «NO-EXISTE-77» en tu inventario.')), 'an unknown code is reported')

  check(await appears(page.getByText('Todo sincronizado'), 30000), 'every scan reached the server ("Todo sincronizado")')
  check(await appears(page.getByText('3 productos · 337 unidades')), 'the header reads "3 productos · 337 unidades"')
  const lines = await rows(`SELECT sku, counted_qty, system_qty_at_count FROM stock_count_lines
                             WHERE tenant_id = %(t)s AND count_id = '${esc(countId)}' ORDER BY sku`)
  check(lines.map(l => `${l.sku}:${Number(l.counted_qty)}/${Number(l.system_qty_at_count)}`).join(',') ===
        'SI-001:95/95,SI-003:190/200,SI-004:52/50',
        'DB: 3 lines, counted/system = 95/95, 190/200, 52/50', JSON.stringify(lines))
  check(await stockOf('SI-003') === 200 && await stockOf('SI-004') === 50, 'DB: counting alone changed no stock')

  await btn('Terminar').click()
  check(await appears(page.getByText('¿Terminar el conteo?')), 'finishing asks first')
  await confirmDialog('Confirmar')
  check(await settles(async () => (await one(`SELECT status FROM stock_counts WHERE id = '${esc(countId)}' AND tenant_id = %(t)s`))?.status, 'closed') === 'closed',
        'DB: the count is closed')
  check(await appears(page.getByText('Aplicar todas las diferencias')), 'the review offers "Aplicar todas las diferencias"')
  const review = await bodyText()
  check(/Sobrante\s*\+2/.test(review) && /Faltante\s*−10/.test(review), 'the review totals: Sobrante +2, Faltante −10')
  check(/Contado 190 · Sistema 200/.test(review) && /Contado 52 · Sistema 50/.test(review),
        'each line reads "Contado … · Sistema …"')
  check(!/Contado 95 · Sistema 95/.test(review), 'a line with no difference is not offered for applying')
  check(await stockOf('SI-003') === 200, 'DB: closing changed no stock either')

  await btn('Aplicar todas las diferencias').click()
  check(await appears(page.getByText('¿Aplicar el conteo?')), 'applying asks first')
  check(/Se ajustará el stock de 2 productos en principal/.test(await page.getByRole('dialog').last().innerText()),
        'and says "2 productos en principal"')
  await confirmDialog('Aplicar')
  check(await appears(page.getByText('Conteo aplicado')), 'the screen says "Conteo aplicado"')
  check(await appears(page.getByText(/Ajustamos 2 productos en principal: \+2 y −10 unidades\./)),
        'and "Ajustamos 2 productos en principal: +2 y −10 unidades."')
  check(await stockOf('SI-003') === 190 && await stockOf('SI-004') === 52 && await stockOf('SI-001') === 95,
        'DB: stock is now 190 (Leche), 52 (Queso), 95 (Aceite unchanged)')
  const adj = await rows(`SELECT sku, qty_before, qty_after, delta, unit_cost, ref_id FROM stock_adjustments
                           WHERE tenant_id = %(t)s ORDER BY sku`)
  check(adj.map(a => `${a.sku}:${Number(a.qty_before)}>${Number(a.qty_after)}(${Number(a.delta)})`).join(',') ===
        'SI-003:200>190(-10),SI-004:50>52(2)', 'DB: the difference is recorded: 200>190 (-10), 50>52 (+2)', JSON.stringify(adj))
  check(adj.every(a => a.ref_id === countId), 'DB: both adjustments point at this count')
  const applied = await rows(`SELECT sku, applied_from, applied_to FROM stock_count_lines
                               WHERE tenant_id = %(t)s AND count_id = '${esc(countId)}' AND applied_at IS NOT NULL ORDER BY sku`)
  check(applied.map(a => `${a.sku}:${Number(a.applied_from)}>${Number(a.applied_to)}`).join(',') ===
        'SI-001:95>95,SI-003:200>190,SI-004:50>52', 'DB: every line is stamped applied, from -> to', JSON.stringify(applied))
  check((await one(`SELECT status FROM stock_counts WHERE id = '${esc(countId)}' AND tenant_id = %(t)s`))?.status === 'applied',
        'DB: the count is applied')
  // Applying twice is refused.
  const again = await api(adminToken, 'POST', `/inventory/stock-counts/${countId}/apply`, {})
  check(again.status === 409 && await stockOf('SI-003') === 190, 'applying it a second time is refused (409), stock unchanged', String(again.status))
})

await step('physical count: cancel one', async () => {
  await go('/conteo-fisico')
  check(await appears(page.getByText('Conteos anteriores')), 'the applied count is listed under "Conteos anteriores"')
  check(await appears(page.getByText('Aplicado', { exact: true })), 'with status "Aplicado"')
  await btn('Empezar conteo').click()
  await page.waitForURL(/conteo-fisico\?id=/, { timeout: 60000 })
  const id2 = new URL(page.url()).searchParams.get('id') || ''
  const code = page.getByRole('textbox', { name: 'Código de barras o SKU' })
  await page.waitForTimeout(1500)
  await code.fill('SI-005'); await code.press('Enter')
  await page.getByRole('textbox', { name: 'Cantidad contada' }).fill('1'); await page.getByRole('textbox', { name: 'Cantidad contada' }).press('Enter')
  check(await appears(page.getByText('Todo sincronizado'), 30000), 'the scan is synced')
  await btn('Terminar').click(); await confirmDialog('Confirmar')
  check(await appears(btn('Cancelar este conteo')), 'the review offers "Cancelar este conteo"')
  await btn('Cancelar este conteo').click()
  await confirmDialog('Confirmar')
  check(await appears(page.getByText('Este conteo se canceló y no cambió el stock.'), 10000),
        'the screen says it was cancelled (without a reload)')
  check(!(await shown(btn('Aplicar todas las diferencias'))), 'and no longer offers "Aplicar todas las diferencias"')
  await page.reload({ waitUntil: 'domcontentloaded' })
  check(await appears(page.getByText('Este conteo se canceló y no cambió el stock.'), 60000), 'after a reload it says it was cancelled')
  check((await one(`SELECT status FROM stock_counts WHERE id = '${esc(id2)}' AND tenant_id = %(t)s`))?.status === 'cancelled',
        'DB: the count is cancelled')
  check(await stockOf('SI-005') === 288, 'DB: SI-005 stays 288 (the counted 1 was never applied)')
  check(await count(`SELECT count(*) AS n FROM stock_adjustments WHERE tenant_id = %(t)s AND ref_id = '${esc(id2)}'`) === 0,
        'DB: no adjustment points at the cancelled count')
})

// ── A second warehouse, and transfers ────────────────────────────────────────

await step('warehouses: a second one from a stock file (/configurar-inventario)', async () => {
  await go('/configurar-inventario')
  await chooseFile(page.getByRole('button', { name: 'Elegir archivo', exact: true }).first(), '03_stock_norte.csv')
  const confirm = page.getByRole('button', { name: /^Importar \(\d+\)$/ })
  check(await appears(confirm, 60000), 'the wizard offers "Importar (n)"')
  check(/\(2\)/.test(await confirm.first().innerText()), 'with 2 rows', await confirm.first().innerText())
  await confirm.first().click()
  check(await appears(page.getByText('Productos importados: 2.')), 'the wizard says "Productos importados: 2."')
  const whs = (await rows(`SELECT name FROM warehouses WHERE tenant_id = %(t)s ORDER BY name`)).map(r => r.name).join(',')
  check(whs === 'Norte,principal', 'DB: the company now has "Norte" and "principal"', whs)
  check(await stockOf('SI-005', 'Norte') === 40 && await stockOf('SI-003', 'Norte') === 60, 'DB: Norte holds SI-005 40, SI-003 60')
  check(await stockOf('SI-005') === 288 && await stockOf('SI-003') === 190, 'DB: principal untouched (288, 190)')

  // Stock can still be edited by hand per warehouse.
  await go('/inventario')
  await btn('Actualizar stock').first().click()
  check(await appears(page.getByText('Estas cifras suman todas tus bodegas. Elige una arriba para editar su stock.')),
        'with two warehouses the editor says to pick one above')
  check(await page.locator('input[name="bulk-current-stock-SI-005"]').isDisabled(), 'and the network totals are read-only')
  check(await appears(page.getByRole('tab', { name: 'Norte', exact: true }), 5000),
        'a "Norte" warehouse tab is offered to pick, as the hint says')
})

const network = async (sku) => (await stockOf(sku) ?? 0) + (await stockOf(sku, 'Norte') ?? 0)
const inTransit = async (sku) => Number((await one(`SELECT COALESCE(SUM(i.qty_sent - i.qty_received), 0) AS n
    FROM inventory_transfer_items i JOIN inventory_transfer_log l ON l.id = i.transfer_id
   WHERE i.tenant_id = %(t)s AND i.sku = '${esc(sku)}' AND l.status IN ('in_transit', 'partial')`)).n)

await step('transfers: receive in two parts, then reverse', async () => {
  const total = await network('SI-005')
  check(total === 328, 'SI-005 network total before moving: 288 + 40 = 328', String(total))
  // Created through the endpoint the "Trasladar" suggestion buttons call (see header).
  const made = await api(adminToken, 'POST', '/inventory/transfers',
    { from_warehouse: 'principal', to_warehouse: 'Norte', items: [{ sku: 'SI-005', qty: 30 }] })
  check(made.status === 201, 'transfer created (201)', String(made.status))
  transfer1 = made.body?.data?.id || ''
  check(await stockOf('SI-005') === 258 && await stockOf('SI-005', 'Norte') === 40 && await inTransit('SI-005') === 30,
        'DB: 30 left principal (258), Norte still 40, 30 in transit')
  check(await network('SI-005') + await inTransit('SI-005') === 328, 'DB: stock + in transit still 328')

  await go('/pedidos')
  await page.getByRole('tab', { name: 'Transferencias' }).click()
  check(await appears(page.getByText('principal → Norte')), 'the transfer is listed "principal → Norte"')
  check(await appears(page.getByText('En tránsito', { exact: true })), 'as "En tránsito"')
  await btn('Registrar llegada').first().click()
  check(await appears(page.getByText('Pendiente: 30')), 'the form says "Pendiente: 30"')
  await page.locator('input[placeholder="30"]').fill('20')
  await btn('Registrar cantidades').click()
  check(await appears(page.getByText('Parcial', { exact: true })), 'the transfer is now "Parcial"')
  check(await settles(() => stockOf('SI-005', 'Norte'), 60) === 60, 'DB: Norte received 20 (60)')
  const item = await one(`SELECT qty_sent, qty_received FROM inventory_transfer_items WHERE tenant_id = %(t)s AND transfer_id = '${esc(transfer1)}'`)
  check(Number(item?.qty_sent) === 30 && Number(item?.qty_received) === 20, 'DB: 20 of 30 received', JSON.stringify(item))
  check(await network('SI-005') + await inTransit('SI-005') === 328, 'DB: 258 + 60 + 10 in transit = 328')

  await btn('Registrar llegada').first().click()
  check(await appears(page.getByText('Pendiente: 10')), 'the rest is "Pendiente: 10"')
  await btn('Llegó todo').click()
  check(await appears(page.getByText('Recibida', { exact: true })), 'the transfer is "Recibida"')
  check(await settles(() => stockOf('SI-005', 'Norte'), 70) === 70, 'DB: Norte has 70')
  check(await stockOf('SI-005') === 258 && await inTransit('SI-005') === 0 && await network('SI-005') === 328,
        'DB: principal 258 + Norte 70 = 328, nothing in transit')
  check((await one(`SELECT status FROM inventory_transfer_log WHERE tenant_id = %(t)s AND id = '${esc(transfer1)}'`))?.status === 'received',
        'DB: status received')

  // Reverse (admin only): everything goes back to principal.
  await btn('Revertir').first().click()
  const confirmReverse = btn('Revertir').last()
  check(await confirmReverse.isDisabled(), 'reversing without a reason is not possible')
  await page.locator('textarea').last().fill('Traslado registrado por error E2E')
  await confirmReverse.click()
  check(await appears(page.getByText('Revertida', { exact: true })), 'the transfer is "Revertida"')
  check(await appears(page.getByText('Motivo: Traslado registrado por error E2E')), 'with its reason on screen')
  check(await settles(() => stockOf('SI-005'), 288) === 288 && await stockOf('SI-005', 'Norte') === 40,
        'DB: back to principal 288, Norte 40')
  const log = await one(`SELECT status, reversal_reason FROM inventory_transfer_log WHERE tenant_id = %(t)s AND id = '${esc(transfer1)}'`)
  check(log?.status === 'reversed' && log?.reversal_reason === 'Traslado registrado por error E2E', 'DB: reversed, reason kept', JSON.stringify(log))
})

await step('transfers: cancel one in transit', async () => {
  const made = await api(adminToken, 'POST', '/inventory/transfers',
    { from_warehouse: 'principal', to_warehouse: 'Norte', items: [{ sku: 'SI-003', qty: 10 }] })
  const id = made.body?.data?.id || ''
  check(made.status === 201 && await stockOf('SI-003') === 180, 'transfer of 10 Leche created; principal 190 -> 180')
  await go('/pedidos')
  await page.getByRole('tab', { name: 'Transferencias' }).click()
  await page.getByRole('button', { name: 'Cancelar transferencia' }).first().click()
  check(await appears(page.getByText('¿Cancelar esta transferencia?')), 'cancelling asks first')
  await confirmDialog('Confirmar')
  check(await appears(page.getByText('Cancelada', { exact: true })), 'the transfer is "Cancelada"')
  check(await settles(() => stockOf('SI-003'), 190) === 190 && await stockOf('SI-003', 'Norte') === 60,
        'DB: the 10 went back to principal (190), Norte untouched (60)')
  check((await one(`SELECT status FROM inventory_transfer_log WHERE tenant_id = %(t)s AND id = '${esc(id)}'`))?.status === 'cancelled',
        'DB: status cancelled')
  // One left in transit for the viewer's checks.
  const third = await api(adminToken, 'POST', '/inventory/transfers',
    { from_warehouse: 'principal', to_warehouse: 'Norte', items: [{ sku: 'SI-001', qty: 5 }] })
  transfer3 = third.body?.data?.id || ''
  check(third.status === 201 && await stockOf('SI-001') === 90, 'a third transfer (5 Aceite) is left in transit; principal 95 -> 90')
})

// ── Deactivate / reactivate a supplier ───────────────────────────────────────

await step('suppliers: deactivate one, its name stays reserved, reactivate', async () => {
  await go('/proveedores')
  await page.getByRole('button', { name: 'Eliminar: Beta Lacteos E2E', exact: true }).click()
  const dialog = page.getByRole('dialog').last()
  check(await appears(dialog.getByText('¿Eliminar proveedor "Beta Lacteos E2E"?')), 'the confirmation names Beta')
  await confirmDialog('Confirmar')
  check(await gone(page.locator('tr', { hasText: 'Beta Lacteos E2E' })), 'Beta leaves the list')
  check(await appears(page.getByText('3 proveedores', { exact: true })), 'the list counts "3 proveedores"')
  const b = await one(`SELECT active FROM suppliers WHERE tenant_id = %(t)s AND name = 'Beta Lacteos E2E'`)
  check(b?.active === false, 'DB: Beta deactivated, not deleted', JSON.stringify(b))
  check(await count(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s AND supplier = 'Beta Lacteos E2E'`) === 3,
        'DB: the 3 stock rows that name Beta keep it')

  // Re-creating the name is refused, and says why.
  await btn('Agregar proveedor').first().click()
  await page.locator('input[name="supplier_name"]').fill('Beta Lacteos E2E')
  await btn('Crear proveedor').click()
  check(await appears(page.getByText(/El proveedor 'Beta Lacteos E2E' existe pero está dado de baja/)),
        'the form says Beta exists but is deactivated')
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND name = 'Beta Lacteos E2E'`) === 1,
        'DB: still one Beta row')
  await page.getByRole('button', { name: 'Cancelar', exact: true }).first().click().catch(() => {})

  // The error names the deactivated supplier; can the user bring it back from here?
  const offered = await shown(page.getByRole('button', { name: /Reactivar|Activar/ }))
  check(offered, 'the screen offers a way to reactivate the deactivated supplier')

  const bId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = 'Beta Lacteos E2E'`)).id
  const re = await api(adminToken, 'POST', `/inventory/suppliers/${bId}/reactivate`)
  check(re.status === 200, 'POST /suppliers/{id}/reactivate -> 200', String(re.status))
  check((await one(`SELECT active FROM suppliers WHERE id = '${bId}' AND tenant_id = %(t)s`))?.active === true, 'DB: Beta active again')
  await go('/proveedores')
  check(await appears(page.locator('tr', { hasText: 'Beta Lacteos E2E' })) &&
        await appears(page.getByText('4 proveedores', { exact: true })), 'Beta is back in the list (4 proveedores)')
})

// ── The viewer: nothing offered, everything refused, nothing changed ─────────

await step('viewer: /proveedores', async () => {
  await go('/proveedores', viewer)
  check(await appears(viewer.locator('tr', { hasText: 'Alfa Distribuciones E2E' })), 'the viewer reads the supplier list')
  for (const name of ['Agregar proveedor', 'Importar proveedores', 'Desactivar todos los proveedores',
    'Editar: Alfa Distribuciones E2E', 'Eliminar: Alfa Distribuciones E2E']) {
    check(!(await shown(viewer.getByRole('button', { name, exact: true }))), `no "${name}" for a viewer`)
  }
  await viewer.getByRole('button', { name: 'Escalas de precio: Alfa Distribuciones E2E' }).click()
  await viewer.waitForTimeout(1500)
  check(!(await shown(viewer.getByRole('button', { name: 'Agregar escala' }))), 'no "Agregar escala" for a viewer')

  const before = JSON.stringify(await rows(`SELECT name, lead_time_days, active FROM suppliers WHERE tenant_id = %(t)s ORDER BY name`))
  const alfaId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = 'Alfa Distribuciones E2E'`)).id
  const r1 = await api(viewerToken, 'POST', '/inventory/suppliers', { name: 'Viewer Supplier E2E', lead_time_days: 5 })
  const r2 = await api(viewerToken, 'PATCH', `/inventory/suppliers/${alfaId}`, { lead_time_days: 99 })
  const r3 = await api(viewerToken, 'DELETE', `/inventory/suppliers/${alfaId}`)
  const r4 = await api(viewerToken, 'POST', `/inventory/suppliers/${alfaId}/price-breaks`, { sku: 'SI-005', min_qty: 10, unit_price: 1 })
  const r5 = await apiUpload(viewerToken, '/inventory/suppliers/import', '01_suppliers.csv')
  check([r1.status, r2.status, r3.status, r4.status, r5].every(s => s === 403),
        'the API refuses the viewer: create, edit, deactivate, price break, import (403 each)',
        [r1.status, r2.status, r3.status, r4.status, r5].join(','))
  check(JSON.stringify(await rows(`SELECT name, lead_time_days, active FROM suppliers WHERE tenant_id = %(t)s ORDER BY name`)) === before,
        'DB: suppliers unchanged')
  check(await count(`SELECT count(*) AS n FROM supplier_price_breaks WHERE tenant_id = %(t)s`) === 0, 'DB: no price break written')
  const bId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = 'Beta Lacteos E2E'`)).id
  await api(adminToken, 'DELETE', `/inventory/suppliers/${bId}`)
  const r6 = await api(viewerToken, 'POST', `/inventory/suppliers/${bId}/reactivate`)
  check(r6.status === 403 && (await one(`SELECT active FROM suppliers WHERE id = '${bId}' AND tenant_id = %(t)s`))?.active === false,
        'reactivate: 403 for the viewer, the supplier stays inactive', String(r6.status))
  await api(adminToken, 'POST', `/inventory/suppliers/${bId}/reactivate`)
})

await step('viewer: /inventario', async () => {
  await go('/inventario', viewer)
  check(await appears(viewer.getByText('Aceite Girasol 1L', { exact: true })), 'the viewer reads the stock')
  check(!(await shown(viewer.getByRole('button', { name: 'Actualizar stock', exact: true }))), 'no "Actualizar stock" for a viewer')
  const labels = await menuLabels('Más acciones', viewer)
  for (const l of ['Importar stock (CSV)', 'Registrar salida', 'Conteo físico']) {
    check(!labels.includes(l), `"Más acciones" does not offer "${l}"`, labels.join(' | '))
  }
  await viewer.getByRole('tab', { name: 'Todos los productos' }).click()
  const row = viewer.locator('tbody tr', { hasText: 'SI-001' }).first()
  check(await appears(row), 'the full table lists SI-001')
  check(!(await shown(row.getByRole('button', { name: 'Editar', exact: true }))), 'no row "Editar" for a viewer')
  check(!(await shown(row.getByRole('button', { name: 'Eliminar', exact: true }))), 'no row "Eliminar" for a viewer')

  const before = JSON.stringify(await rows(stockSql))
  const shrinkBefore = await count(`SELECT count(*) AS n FROM inventory_shrinkage WHERE tenant_id = %(t)s`)
  const r1 = await api(viewerToken, 'PUT', '/inventory/stock/SI-001', { current_stock: 1 })
  const r2 = await api(viewerToken, 'PATCH', '/inventory/stock/SI-001', { current_stock: 1, warehouse: 'principal' })
  const r3 = await api(viewerToken, 'DELETE', '/inventory/stock/SI-001')
  const r4 = await api(viewerToken, 'POST', '/inventory/shrinkage', { sku: 'SI-001', quantity: 1, reason: 'breakage' })
  const r5 = await apiUpload(viewerToken, '/inventory/bulk', '02_stock_principal.csv')
  check([r1.status, r2.status, r3.status, r4.status, r5].every(s => s === 403),
        'the API refuses the viewer: set, patch, delete stock, shrinkage, import (403 each)',
        [r1.status, r2.status, r3.status, r4.status, r5].join(','))
  check(JSON.stringify(await rows(stockSql)) === before, 'DB: stock unchanged')
  check(await count(`SELECT count(*) AS n FROM inventory_shrinkage WHERE tenant_id = %(t)s`) === shrinkBefore, 'DB: no shrinkage written')
})

await step('viewer: warehouses and transfers', async () => {
  const whBefore = await count(`SELECT count(*) AS n FROM warehouses WHERE tenant_id = %(t)s`)
  const trBefore = await count(`SELECT count(*) AS n FROM inventory_transfer_log WHERE tenant_id = %(t)s`)
  const r1 = await api(viewerToken, 'POST', '/inventory/warehouses', { name: 'Sur Viewer' })
  const r2 = await api(viewerToken, 'POST', '/inventory/transfers',
    { from_warehouse: 'principal', to_warehouse: 'Norte', items: [{ sku: 'SI-004', qty: 1 }] })
  const r3 = await api(viewerToken, 'POST', `/inventory/transfers/${transfer3}/receive`, { lines: null })
  const r4 = await api(viewerToken, 'POST', `/inventory/transfers/${transfer3}/cancel`)
  const r5 = await api(viewerToken, 'POST', `/inventory/transfers/${transfer1}/reverse`, { reason: 'x' })
  check([r1.status, r2.status, r3.status, r4.status, r5.status].every(s => s === 403),
        'the API refuses the viewer: new warehouse, transfer, receive, cancel, reverse (403 each)',
        [r1.status, r2.status, r3.status, r4.status, r5.status].join(','))
  check(await count(`SELECT count(*) AS n FROM warehouses WHERE tenant_id = %(t)s`) === whBefore, 'DB: no warehouse added')
  check(await count(`SELECT count(*) AS n FROM inventory_transfer_log WHERE tenant_id = %(t)s`) === trBefore, 'DB: no transfer added')
  check((await one(`SELECT status FROM inventory_transfer_log WHERE tenant_id = %(t)s AND id = '${esc(transfer3)}'`))?.status === 'in_transit' &&
        await stockOf('SI-001') === 90 && await stockOf('SI-001', 'Norte') === null,
        'DB: the third transfer is still in transit, principal 90, nothing landed in Norte')

  await go('/pedidos', viewer)
  await viewer.getByRole('tab', { name: 'Transferencias' }).click()
  check(await appears(viewer.getByText('En tránsito', { exact: true })), 'the viewer sees the transfer in transit')
  check(!(await shown(viewer.getByRole('button', { name: 'Revertir', exact: true }))), 'no "Revertir" for a viewer')
  check(!(await shown(viewer.getByRole('button', { name: 'Registrar llegada', exact: true }))), 'no "Registrar llegada" for a viewer')
  check(!(await shown(viewer.getByRole('button', { name: 'Cancelar transferencia', exact: true }))), 'no "Cancelar transferencia" for a viewer')
})

await step('viewer: /conteo-fisico', async () => {
  await go('/conteo-fisico', viewer)
  check(await appears(viewer.getByText('Tu rol puede ver los conteos, pero no iniciarlos ni aplicarlos.')), 'the viewer is told what the role allows')
  check(!(await shown(viewer.getByRole('button', { name: 'Empezar conteo', exact: true }))), 'no "Empezar conteo" for a viewer')
  const before = await count(`SELECT count(*) AS n FROM stock_counts WHERE tenant_id = %(t)s`)
  const r1 = await api(viewerToken, 'POST', '/inventory/stock-counts', { warehouse: 'principal' })
  check(r1.status === 403 && await count(`SELECT count(*) AS n FROM stock_counts WHERE tenant_id = %(t)s`) === before,
        'POST /stock-counts: 403 for the viewer, no count created', String(r1.status))
  // A count the admin left closed: the viewer may read it, not apply or cancel it.
  const open = await api(adminToken, 'POST', '/inventory/stock-counts', { warehouse: 'principal' })
  const cid = open.body?.data?.id
  await api(adminToken, 'PUT', `/inventory/stock-counts/${cid}/lines`, { sku: 'SI-004', quantity: 40, mode: 'set', source: 'manual', client_ref: `e2e-${stamp}` })
  const closed = await api(adminToken, 'POST', `/inventory/stock-counts/${cid}/close`)
  check(open.status === 201 && closed.status === 200, 'the admin leaves a closed count with one line (Queso 40)', `${open.status},${closed.status}`)
  const r2 = await api(viewerToken, 'POST', `/inventory/stock-counts/${cid}/apply`, {})
  const r3 = await api(viewerToken, 'POST', `/inventory/stock-counts/${cid}/cancel`)
  const r4 = await api(viewerToken, 'PUT', `/inventory/stock-counts/${cid}/lines`, { sku: 'SI-004', quantity: 1, mode: 'set', source: 'manual', client_ref: `v-${stamp}` })
  check([r2.status, r3.status, r4.status].every(s => s === 403), 'apply, cancel, add a line: 403 each for the viewer',
        [r2.status, r3.status, r4.status].join(','))
  check((await one(`SELECT status FROM stock_counts WHERE id = '${esc(cid)}' AND tenant_id = %(t)s`))?.status === 'closed' &&
        await stockOf('SI-004') === 52, 'DB: the count stays closed and Queso stays 52')
  await go(`/conteo-fisico?id=${cid}`, viewer)
  check(await appears(viewer.getByText('Tu rol puede revisar este conteo, pero no aplicarlo.')), 'the review says the viewer cannot apply')
  check(!(await shown(viewer.getByRole('button', { name: 'Aplicar todas las diferencias', exact: true }))) &&
        !(await shown(viewer.getByRole('button', { name: 'Cancelar este conteo', exact: true }))),
        'no "Aplicar" and no "Cancelar este conteo" for a viewer')
})

await step('/condiciones-comerciales', async () => {
  await page.goto(`${BASE}/condiciones-comerciales`, { waitUntil: 'domcontentloaded', timeout: 120000 })
  check(await appears(page.getByRole('heading', { name: 'Compra del código fuente' }), 60000),
        'the page renders its title "Compra del código fuente"')
  check(/USD 14\.999/.test(await bodyText()), 'and states the price, USD 14.999')
})

await step('browser health', async () => {
  check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.slice(0, 4).join(' | '))
  check(serverErrors.length === 0, 'no 5xx responses', [...new Set(serverErrors)].slice(0, 5).join(' | '))
})

const exitCode = report()
await browser.close()

if (tenantId && process.env.SI_KEEP !== '1') {
  try {
    await execFileAsync(PYTHON, ['-c',
      'import os,sys;sys.path.insert(0,sys.argv[1]);os.environ.setdefault("SECRET_KEY","x");' +
      'os.environ.setdefault("FRONTEND_URL","http://localhost:5000");' +
      'from backend.db.connection import init_pool;init_pool(os.environ["DATABASE_URL"]);' +
      'from backend.tenants.data_export import delete_tenant;delete_tenant(sys.argv[2])',
      REPO, tenantId],
      { cwd: REPO, env: { ...process.env, DATABASE_URL: DB_URL } })
    console.log(`(erased company ${tenantId})`)
  } catch (e) {
    console.log(`(cleanup skipped: ${String(e).slice(0, 200)})`)
  }
} else if (tenantId) {
  console.log(`(kept company ${tenantId})`)
}
process.exit(exitCode)
