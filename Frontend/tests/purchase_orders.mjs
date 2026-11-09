/**
 * Purchase orders, end to end: /pedidos, /aprobaciones, the approver's inbox,
 * the supplier's confirmation page (/proveedor/<token>), the /aprobar/<token>
 * page, and ordering from the purchasing panel (/compras). Every action is
 * checked twice: on the screen the person sees AND with a direct query.
 *
 * A company is minted for the run (`lib/e2e_db.py make-tenant`) with three
 * people: the admin (who also approves), an analyst (who buys and asks for
 * approval) and a viewer (who may look and nothing else). Its data is the
 * small kit in `fixtures/purchase_orders/`: 2 suppliers, 4 products, 240 days
 * of daily sales. The sales train ONE forecast (about two minutes on an idle
 * machine) while the manual-order flows run, because "Qué pedir" on /compras
 * only exists once a forecast does.
 *
 * Nothing leaves the machine. The suppliers' addresses are @stockai.demo, which
 * the e-mail transport refuses by design, and they have no WhatsApp number (the
 * instance's SMTP and Twilio credentials are live). Two consequences, handled
 * by `fixtures/purchase_orders/po_helper.py` and nowhere else:
 *   - "the order reached the supplier" (sent_at) cannot happen through a real
 *     send, so for the payment flow it is stamped with the product's own
 *     `mark_po_sent`;
 *   - the supplier's confirmation token lives only inside the e-mail, so the
 *     suite re-issues it with the product's own `issue_link` (exactly what a
 *     re-send does) to open /proveedor/<token> as the supplier would.
 *
 * Not covered, on purpose: a DECISION on /aprobar/<token> (that page's API is
 * served only by the Rust backend and APPROVAL_LINKS_ENABLED is off locally; the
 * invalid-link page is checked), and search on /pedidos (the screen has none —
 * docs/stability.md O13).
 *
 * Run:   cd Frontend && node tests/purchase_orders.mjs
 * Needs: the app on :5000 (SMOKE_BASE), its backend with the training worker
 *        ON, and the LOCAL database (DATABASE_URL, default
 *        postgresql://postgres:postgres@localhost:5545/forecasting).
 * Time:  ~6-10 minutes (training). The company is erased at the end unless
 *        PO_KEEP=1; its id and logins are written to $TMP/purchase_orders_last.json.
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { chromium } from 'playwright'
import { BASE, login, createReporter, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const FX = path.join(HERE, 'fixtures', 'purchase_orders')
const PO_HELPER = path.join(FX, 'po_helper.py')
const DB_URL = process.env.DATABASE_URL || 'postgresql://postgres:postgres@localhost:5545/forecasting'
const STATE_FILE = path.join(os.tmpdir(), 'purchase_orders_last.json')
const TRAIN_TIMEOUT_MS = Number(process.env.PO_TRAIN_MS || 25 * 60 * 1000)

const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const NORTE = 'Ferretera Norte E2E'
const SUR = 'Distribuidora Sur E2E'

const { group, check, report } = createReporter()

// ── Database ─────────────────────────────────────────────────────────────────

async function runPy(script, ...args) {
  const { stdout } = await execFileAsync(PYTHON, [script, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024, env: { ...process.env, DATABASE_URL: DB_URL },
  })
  return JSON.parse(stdout)
}
let tenantId = ''
const sql = (statement) => runPy(DB_HELPER, 'select', tenantId, statement)
const one = async (statement) => (await sql(statement))[0] ?? null
const count = async (statement) => Number((await sql(statement))[0].n)
const helper = (...args) => runPy(PO_HELPER, ...args)

async function until(read, { timeout = 30000, every = 1000 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}

/** Poll a single-row query until `ok(row)`; returns the last row either way. */
async function settles(statement, ok, timeout = 30000) {
  let row = null
  await until(async () => { row = await one(statement); return row && ok(row) }, { timeout })
  return row
}

const poSql = (n, cols = '*') =>
  `SELECT ${cols} FROM inventory_po_log WHERE tenant_id = %(t)s AND po_number = ${Number(n)}`
const stockOf = async (sku) => Number((await one(
  `SELECT current_stock FROM inventory_stock WHERE tenant_id = %(t)s AND sku = '${sku}'`))?.current_stock)
const itemsOf = (n) => sql(
  `SELECT i.sku, i.status, i.final_qty, i.recommended_qty, i.received_qty, i.unit_cost, i.supplier,
          i.signal, i.supplier_id
     FROM inventory_po_items i JOIN inventory_po_log l ON l.id = i.po_log_id
    WHERE i.tenant_id = %(t)s AND l.po_number = ${Number(n)} ORDER BY i.sku`)
const nextPoNumber = async () => Number((await one(
  'SELECT COALESCE(MAX(po_number), 0) + 1 AS n FROM inventory_po_log WHERE tenant_id = %(t)s')).n)
const poCount = () => count('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id = %(t)s')

// ── API (each person keeps a session of their own, apart from the browser's) ──

const sessions = {}
async function apiLogin(who, email, password) {
  const r = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const d = (await r.json()).data
  sessions[who] = { access: d.access_token, refresh: d.refresh_token, at: Date.now(), user: d.user }
}
/** The access token lives 15 minutes and this run outlasts that: refresh at 10. */
async function tokenOf(who) {
  const s = sessions[who]
  if (Date.now() - s.at > 10 * 60 * 1000) {
    const r = await fetch(`${BASE}/api/auth/refresh`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: s.refresh }),
    })
    const d = (await r.json()).data
    Object.assign(s, { access: d.access_token, refresh: d.refresh_token || s.refresh, at: Date.now() })
  }
  return s.access
}
async function api(who, method, route, body) {
  const r = await fetch(`${BASE}/api${route}`, {
    method,
    headers: { Authorization: `Bearer ${await tokenOf(who)}`,
               ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  let json = null
  try { json = await r.json() } catch { /* empty body */ }
  return { status: r.status, json, code: json?.error_code ?? null }
}
async function importFile(who, route, file) {
  const fd = new FormData()
  fd.append('file', new Blob([fs.readFileSync(path.join(FX, file))]), file)
  const r = await fetch(`${BASE}/api${route}`, {
    method: 'POST', headers: { Authorization: `Bearer ${await tokenOf(who)}` }, body: fd,
  })
  return r.status
}

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3']

const browser = await chromium.launch()
const pageErrors = []
const serverErrors = []
async function personPage({ width = 1440, height = 900 } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, acceptDownloads: true })
  await ctx.addInitScript((tours) => {
    localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    localStorage.setItem('stockai_storage_notice',
      JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
  }, TOURS)
  const page = await ctx.newPage()
  page.on('pageerror', e => pageErrors.push(String(e).slice(0, 160)))
  page.on('response', r => {
    if (r.status() >= 500) serverErrors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`)
  })
  return page
}

const norm = (s) => (s || '').replace(/[\u00a0\u202f]/g, ' ').replace(/[ \t]+/g, ' ')
const appears = (loc, ms = 30000) =>
  loc.first().waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
const shown = (loc) => loc.first().isVisible().catch(() => false)
const gone = (loc, ms = 15000) =>
  loc.first().waitFor({ state: 'hidden', timeout: ms }).then(() => true, () => false)
const textOf = async (loc) => norm(await loc.first().innerText().catch(() => ''))
const bodyText = async (page) => norm(await page.evaluate(() => document.body.innerText || ''))
const btn = (scope, name, exact = true) => scope.getByRole('button', { name, exact })
const ocRef = (n) => `OC-${String(n).padStart(6, '0')}`
const row = (page, n) => page.locator('tbody tr').filter({ hasText: ocRef(n) })
const cell = (page, n, i) => row(page, n).locator('td').nth(i)

async function closeTour(page) {
  for (const name of ['Cerrar tutorial', 'Entendido']) {
    const b = btn(page, name)
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}
async function goOrders(page) { await visit(page, '/pedidos'); await closeTour(page) }

/** Expand a row's "Más acciones" (it remembers being open across reloads of the
 *  list). A cancelled order has no such disclosure: its one action is inline. */
async function openMore(page, n) {
  const more = btn(row(page, n), 'Más acciones')
  if (!(await appears(more, 10000))) return
  if (await more.getAttribute('aria-expanded') !== 'true') await more.click()
  await page.waitForTimeout(300)
}
/** Answer the app's own confirmation dialog. */
async function confirmWith(page, title, action) {
  const dialog = page.getByRole('dialog').filter({ hasText: title })
  if (!(await appears(dialog, 15000))) return false
  await btn(dialog, action).click()
  return gone(dialog)
}
async function setPaidFilter(page, name) {
  await page.getByRole('group', { name: 'Pago' }).getByRole('button', { name, exact: true }).click()
  await page.waitForTimeout(1500)
}
async function listedOrders(page) {
  const refs = await page.locator('tbody tr td:first-child').allInnerTexts().catch(() => [])
  return refs.map(r => r.split('\n')[0].trim())
}

/** The manual-order modal, as a buyer fills it. */
async function createManualOrder(page, supplier, lines) {
  await btn(page, 'Nueva orden').click()
  await appears(page.getByText('Nueva orden de compra'))
  await page.locator('select').first().selectOption({ label: supplier })
  for (let i = 0; i < lines.length; i++) {
    if (i > 0) await btn(page, 'Agregar producto').click()
    await page.getByRole('textbox', { name: 'Producto' }).nth(i).fill(lines[i].sku)
    await page.getByRole('spinbutton', { name: 'Cantidad' }).nth(i).fill(String(lines[i].qty))
    await page.getByRole('spinbutton', { name: 'Costo unit.' }).nth(i).fill(String(lines[i].cost))
  }
  await btn(page, 'Crear orden').click()
  return gone(page.getByText('Nueva orden de compra'))
}

/** Runs one group; a throw is reported as a failed check and the suite goes on. */
async function step(name, fn) {
  group(name)
  try { await fn() } catch (e) { check(false, `the group aborted: ${String(e.message || e).split('\n')[0]}`) }
}

let exitCode = 1
const admin = await personPage()
const analyst = await personPage()
const viewer = await personPage()
const supplierPage = await personPage({ width: 420, height: 900 })
let company = ''
const people = {}
let oc1 = 0, oc2 = 0, ocCart = 0, ocApproved = 0, ocRejected = 0, ocPerm = 0

// ── 0. A company with three people, suppliers and stock ─────────────────────
await step('setup', async () => {
  const stamp = Date.now()
  const acct = await runPy(DB_HELPER, 'make-tenant', `E2E Pedidos ${stamp}`, `po-admin-${stamp}@stockai.demo`)
  tenantId = acct.tenant_id
  people.admin = acct
  people.analyst = await helper('make-user', tenantId, `po-analyst-${stamp}@stockai.demo`, 'analyst')
  people.viewer = await helper('make-user', tenantId, `po-viewer-${stamp}@stockai.demo`, 'viewer')
  fs.writeFileSync(STATE_FILE, JSON.stringify({ tenant_id: tenantId, people }))
  company = (await one('SELECT name FROM tenants WHERE id = %(t)s')).name
  for (const who of ['admin', 'analyst', 'viewer']) await apiLogin(who, people[who].email, people[who].password)
  people.admin.id = sessions.admin.user.id
  check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s AND role = 'viewer'`) === 1 &&
        await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s AND role = 'analyst'`) === 1,
        'DB: the company has one analyst and one viewer besides its admin')
  check(await importFile('admin', '/inventory/suppliers/import', 'proveedores.csv') === 200, 'suppliers imported')
  check(await importFile('admin', '/inventory/bulk', 'inventario.csv') === 200, 'stock imported')
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND whatsapp IS NULL
                       AND email LIKE '%%@stockai.demo'`) === 2,
        'DB: 2 suppliers, both reachable only at an undeliverable @stockai.demo address')
  const stock = await sql(`SELECT sku, current_stock FROM inventory_stock WHERE tenant_id = %(t)s ORDER BY sku`)
  check(stock.map(s => `${s.sku}=${Number(s.current_stock)}`).join(',') === 'PO-A=30,PO-B=4000,PO-C=3000,PO-D=12',
        'DB: stock PO-A=30, PO-B=4000, PO-C=3000, PO-D=12', JSON.stringify(stock))
  await login(admin, { email: people.admin.email, password: people.admin.password })
  await login(analyst, { email: people.analyst.email, password: people.analyst.password })
  await login(viewer, { email: people.viewer.email, password: people.viewer.password })
})

// ── 1. Nothing ordered yet ──────────────────────────────────────────────────
await step('empty orders screen', async () => {
  await goOrders(admin)
  check(await appears(admin.getByText('Aún no has generado pedidos')), 'Pedidos says "Aún no has generado pedidos"')
  check(await poCount() === 0, 'DB: no purchase order exists')
})

// ── 2. The one forecast of the run starts training ──────────────────────────
await step('training starts', async () => {
  await visit(admin, '/ventas'); await closeTour(admin)
  const [chooser] = await Promise.all([
    admin.waitForEvent('filechooser', { timeout: 30000 }),
    admin.getByText('Arrastra tu archivo aquí').first().click(),
  ])
  await chooser.setFiles(path.join(FX, 'ventas.csv'))
  const looksGood = btn(admin, 'Esto se ve bien, continuar', false)
  check(await appears(looksGood, 120000), 'the column step offers "Esto se ve bien, continuar"')
  check(/Leímos 4 productos, 240 días/.test(await bodyText(admin)), 'the file was read as 4 products over 240 days')
  await looksGood.first().click()
  check(await until(async () => await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s
          AND NOT is_backtest AND status IN ('QUEUED','RUNNING','COMPLETED')`) >= 1, { timeout: 60000 }),
        'DB: a training session is queued or running')
})

// ── 3. A manual order ───────────────────────────────────────────────────────
await step('manual order', async () => {
  await goOrders(admin)
  oc1 = await nextPoNumber()
  await btn(admin, 'Nueva orden').click()
  check(await appears(admin.getByText('Nueva orden de compra')), 'Nueva orden opens "Nueva orden de compra"')
  const create = btn(admin, 'Crear orden')
  check(await create.isDisabled(), '"Crear orden" starts disabled (no supplier, no lines)')
  await admin.locator('select').first().selectOption({ label: NORTE })
  await admin.getByRole('textbox', { name: 'Producto' }).fill('PO-B')
  await admin.getByRole('spinbutton', { name: 'Cantidad' }).fill('0')
  check(await appears(admin.getByText(/la cantidad debe ser mayor que 0/), 5000),
        'a quantity of 0 shows "la cantidad debe ser mayor que 0"')
  check(await create.isDisabled(), '... and keeps "Crear orden" disabled')
  await admin.getByRole('spinbutton', { name: 'Cantidad' }).fill('40')
  await admin.getByRole('spinbutton', { name: 'Costo unit.' }).fill('50')
  await btn(admin, 'Agregar producto').click()
  await admin.getByRole('textbox', { name: 'Producto' }).nth(1).fill('PO-C')
  await admin.getByRole('spinbutton', { name: 'Cantidad' }).nth(1).fill('25')
  await admin.getByRole('spinbutton', { name: 'Costo unit.' }).nth(1).fill('20')
  check(await poCount() === 0, 'DB: nothing is written while the form is open')
  await create.click()
  check(await gone(admin.getByText('Nueva orden de compra')), 'the form closes on "Crear orden"')

  const po = await settles(poSql(oc1), r => r != null)
  check(po && po.source === 'manual' && Number(po.sku_count) === 2 && Number(po.total_units) === 65 &&
        Number(po.total_value) === 2500 && po.reception_status === 'pending' && po.sent_at === null,
        `DB: ${ocRef(oc1)} is manual, 2 lines, 65 units, value 2500, pending, not sent`, JSON.stringify(po))
  const items = await itemsOf(oc1)
  const norteId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = '${NORTE}'`)).id
  check(items.map(i => `${i.sku}:${Number(i.final_qty)}@${Number(i.unit_cost)}:${i.status}:${i.supplier}`).join('|') ===
        `PO-B:40@50:approved:${NORTE}|PO-C:25@20:approved:${NORTE}`,
        'DB: lines PO-B 40 @ 50 and PO-C 25 @ 20, both to Ferretera Norte', JSON.stringify(items))
  check(items.every(i => i.supplier_id === norteId), 'DB: both lines carry the picked supplier id')

  check(await appears(row(admin, oc1)), `the list shows ${ocRef(oc1)}`)
  check(await textOf(cell(admin, oc1, 2)) === '2', 'the row counts 2 products')
  check(await textOf(cell(admin, oc1, 5)) === '65', 'the row counts 65 units')
  check(await textOf(cell(admin, oc1, 6)) === '₡2 500', 'the row is worth ₡2 500', await textOf(cell(admin, oc1, 6)))
  const status = await textOf(cell(admin, oc1, 7))
  check(/^En camino/.test(status) && /Registrar llegada/.test(status) && /Enviar pedido/.test(status),
        'the row is "En camino" with "Registrar llegada" and "Enviar pedido"', status)
  check(await textOf(admin.getByText(/por recibir$/)) === '1 por recibir', 'the header says "1 por recibir"')
})

// ── 4. Sending when no supplier can be reached ──────────────────────────────
await step('send to a supplier that cannot be reached', async () => {
  const confirmations = `SELECT count(*) AS n FROM po_confirmation_requests r JOIN inventory_po_log l
                          ON l.id = r.po_log_id WHERE r.tenant_id = %(t)s AND l.po_number = ${oc1}`
  await btn(row(admin, oc1), 'Enviar pedido').click()
  const dialog = admin.getByRole('dialog').filter({ hasText: '¿Enviar esta orden a tus proveedores?' })
  check(await appears(dialog), 'Enviar pedido asks "¿Enviar esta orden a tus proveedores?"')
  check((await textOf(dialog)).includes(`Se enviará a: ${NORTE}.`), `the question names the recipient: "Se enviará a: ${NORTE}."`)
  check(await dialog.getByRole('checkbox', { name: /Pedir confirmación al proveedor/ }).isChecked(),
        '"Pedir confirmación al proveedor" starts ticked')
  await btn(dialog, 'Cancelar').click()
  check(await gone(dialog), 'Cancelar closes the question')
  check(await count(confirmations) === 0 && (await one(poSql(oc1, 'sent_at'))).sent_at === null,
        'DB: cancelling the question sent nothing and issued no link')

  await btn(row(admin, oc1), 'Enviar pedido').click()
  await btn(dialog, 'Enviar').click()
  const result = row(admin, oc1).getByRole('status')
  check(await appears(result, 60000), 'the send reports its outcome in the row')
  const msg = await textOf(result)
  console.log(`  send outcome on screen: "${msg}"`)
  check((await one(poSql(oc1, 'sent_at'))).sent_at === null, 'DB: the order is NOT marked sent (nothing was delivered)')
  check(/^No se pudo enviar/.test(msg), 'the screen says "No se pudo enviar"', msg)
  // The supplier HAS an e-mail; the delivery failed. Telling the buyer to fix
  // contact details that are fine sends them to the wrong place.
  check(!/ningún proveedor tiene datos de contacto/.test(msg),
        'it does not claim the supplier has no contact details (it has an e-mail; delivery failed)', msg)
  check(await count(confirmations) === 1, 'DB: a confirmation link was recorded for the supplier')
  // The link only travels inside the message, and the message did not leave.
  check(!/Enlace de confirmación enviado a/.test(msg),
        'it does not claim a confirmation link was sent when no message left', msg)
})

// ── 5. The supplier answers through the link ────────────────────────────────
let linkToken = ''
await step('supplier confirmation page', async () => {
  const po = await one(poSql(oc1, 'id'))
  linkToken = (await helper('supplier-link', tenantId, po.id, NORTE)).token
  await supplierPage.goto(`${BASE}/proveedor/${linkToken}`, { waitUntil: 'domcontentloaded', timeout: 180000 })
  const heading = supplierPage.getByRole('heading', { name: `Confirma el pedido ${ocRef(oc1)}` })
  check(await appears(heading, 120000), `the supplier sees "Confirma el pedido ${ocRef(oc1)}"`)
  // `next dev` mounts effects twice: a late second read of the order would put
  // back what the supplier typed. Start typing once the page has settled.
  await supplierPage.waitForLoadState('networkidle').catch(() => {})
  const pageText = await bodyText(supplierPage)
  check(pageText.includes(`Pedido de ${company} para ${NORTE}`), `it says "Pedido de ${company} para ${NORTE}"`)
  check(!pageText.includes('₡'), 'it shows no price or cost')
  const lineB = supplierPage.locator('li').filter({ hasText: 'PO-B' })
  const lineC = supplierPage.locator('li').filter({ hasText: 'PO-C' })
  check(/Cantidad pedida\s*40 unidad/.test(await textOf(lineB)), 'PO-B: "Cantidad pedida 40 unidad"')
  check(/Cantidad pedida\s*25 unidad/.test(await textOf(lineC)), 'PO-C: "Cantidad pedida 25 unidad"')
  check(pageText.includes('2 confirmados, 0 con cambio, 0 sin surtir'),
        'untouched, both lines count as confirmed: "2 confirmados, 0 con cambio, 0 sin surtir"')

  await lineB.getByLabel('Cantidad que entregarás').fill('35')
  check(/Cambio propuesto/.test(await textOf(lineB)), 'a different quantity marks PO-B "Cambio propuesto"')
  await btn(lineC, 'No puedo surtir este producto').click()
  check(await appears(lineC.getByText('No podrás surtir este producto.')), 'PO-C now says "No podrás surtir este producto."')
  await lineC.getByLabel('Motivo (opcional)').fill('Sin existencias')
  check((await bodyText(supplierPage)).includes('0 confirmados, 1 con cambio, 1 sin surtir'),
        'the tally reads "0 confirmados, 1 con cambio, 1 sin surtir"')
  check(await lineB.getByLabel('Cantidad que entregarás').inputValue() === '35', 'PO-B still reads 35 before sending')
  await btn(supplierPage, 'Enviar respuesta').click()
  check(await appears(supplierPage.getByText('Respuesta enviada'), 30000), 'the page confirms "Respuesta enviada"')

  const answers = await sql(`SELECT i.sku, c.status, c.confirmed_qty, c.note, c.revision
      FROM po_line_confirmations c JOIN inventory_po_items i ON i.id = c.po_item_id
     WHERE c.tenant_id = %(t)s AND c.po_log_id = '${po.id}' ORDER BY i.sku`)
  check(answers.map(a => `${a.sku}:${a.status}:${a.confirmed_qty === null ? '-' : Number(a.confirmed_qty)}:${a.note ?? ''}:r${a.revision}`).join('|') ===
        'PO-B:changed:35::r1|PO-C:declined:-:Sin existencias:r1',
        'DB: PO-B "changed" to 35, PO-C "declined" with its reason, revision 1 each', JSON.stringify(answers))
  check((await one(`SELECT submitted_at FROM po_confirmation_requests WHERE tenant_id = %(t)s
                     AND po_log_id = '${po.id}'`)).submitted_at !== null, 'DB: the link is marked answered')
  check((await itemsOf(oc1)).map(i => Number(i.final_qty)).join(',') === '40,25',
        'DB: the order itself is unchanged (40 and 25) until the buyer accepts')
  await supplierPage.reload({ waitUntil: 'domcontentloaded' })
  check(await appears(supplierPage.getByText('Ya respondiste este pedido'), 60000), 'reopening the link says "Ya respondiste este pedido"')
  check(!(await shown(btn(supplierPage, 'Enviar respuesta'))), 'and offers no second "Enviar respuesta"')
})

// ── 6. The buyer reads the answer, accepts, reopens, revokes ────────────────
await step('buyer reads the supplier answer', async () => {
  const po = await one(poSql(oc1, 'id'))
  await goOrders(admin)
  const chip = row(admin, oc1).getByRole('button', { name: 'Confirmación del proveedor: Cambio propuesto · 1 por decidir' })
  check(await appears(chip), 'the order carries the chip "Cambio propuesto · 1 por decidir"')
  await chip.click()
  const panel = admin.getByRole('dialog').filter({ hasText: 'Confirmación del proveedor' })
  check(await appears(panel), 'the chip opens "Confirmación del proveedor"')
  await appears(panel.getByText(NORTE, { exact: true }))   // the answers load after the panel opens
  const text = await textOf(panel)
  check(text.includes('Cantidad propuesta: 35 (pedido: 40)'), 'it reads "Cantidad propuesta: 35 (pedido: 40)"')
  check(text.includes('El proveedor no puede surtir esta línea.'), 'it reads "El proveedor no puede surtir esta línea."')
  check(text.includes('Nota del proveedor: Sin existencias'), 'it shows the supplier\'s note')
  await btn(panel, 'Aceptar cambio').click()
  const acceptQuestion = admin.getByRole('dialog').filter({ hasText: 'Aceptar el cambio de' })
  check(await appears(acceptQuestion, 15000), 'accepting asks "Aceptar el cambio de …" first')
  const questionText = await textOf(acceptQuestion)
  console.log(`  accept question: "${questionText.replace(/\s+/g, ' ')}"`)
  check(questionText.includes(`Aceptar el cambio de ${NORTE}`) && !questionText.includes('{supplier}'),
        `the question names the supplier ("Aceptar el cambio de ${NORTE}"), not a raw "{supplier}"`,
        questionText.split('\n')[0])
  check(await confirmWith(admin, 'Aceptar el cambio de', 'Aceptar cambio'), 'confirming closes the question')
  const accepted = await until(async () => await count(`SELECT count(*) AS n FROM po_confirmation_acceptances
      WHERE tenant_id = %(t)s AND po_log_id = '${po.id}' AND accepted_by = '${people.admin.id}'`) === 1)
  check(accepted, 'DB: one acceptance, by the admin')
  check(await appears(panel.getByText(/Aceptado el/)), 'the line now says "Aceptado el …"')

  await btn(panel, 'Permitir que responda de nuevo').click()
  check(await settles(`SELECT reopened_at FROM po_confirmation_requests WHERE tenant_id = %(t)s AND po_log_id = '${po.id}'`,
                      r => r.reopened_at !== null) !== null, 'DB: "Permitir que responda de nuevo" reopens the link')
  await supplierPage.reload({ waitUntil: 'domcontentloaded' })
  check(await appears(btn(supplierPage, 'Enviar respuesta'), 60000), 'the supplier can answer again')

  await btn(panel, 'Revocar enlace').click()
  check(await confirmWith(admin, 'Revocar el enlace', 'Revocar enlace'), 'revoking asks first and closes on confirm')
  const revoked = await settles(`SELECT revoked_at FROM po_confirmation_requests WHERE tenant_id = %(t)s
                                  AND po_log_id = '${po.id}'`, r => r.revoked_at !== null)
  check(revoked?.revoked_at != null, 'DB: the link is revoked')
  check(await appears(panel.getByText('Enlace revocado')), 'the panel says "Enlace revocado"')
  await supplierPage.reload({ waitUntil: 'domcontentloaded' })
  check(await appears(supplierPage.getByText('Este enlace no está disponible'), 60000),
        'the revoked link now shows "Este enlace no está disponible"')
  await admin.keyboard.press('Escape')
})

// ── 7. Reception: partial, then complete ────────────────────────────────────
await step('partial then complete reception', async () => {
  await goOrders(admin)
  await btn(row(admin, oc1), 'Registrar llegada').click()
  const modal = admin.getByRole('dialog').filter({ hasText: 'Registrar llegada del pedido' })
  check(await appears(modal), 'Registrar llegada opens "Registrar llegada del pedido"')
  const qtyB = modal.locator('input[name="reception-qty-PO-B"]')
  const qtyC = modal.locator('input[name="reception-qty-PO-C"]')
  check(await qtyB.inputValue() === '40' && await qtyC.inputValue() === '25', 'the form pre-fills what is pending: 40 and 25')
  await qtyB.fill('15'); await qtyC.fill('0')
  await btn(modal, 'Guardar cantidades').click()
  check(await gone(modal), '"Guardar cantidades" closes the form')
  const po = await settles(poSql(oc1, 'reception_status, received_at'), r => r.reception_status === 'partial')
  check(po?.reception_status === 'partial' && po.received_at !== null, 'DB: the order is "partial"')
  check((await itemsOf(oc1)).map(i => Number(i.received_qty)).join(',') === '15,0', 'DB: received 15 of PO-B, 0 of PO-C')
  check(await stockOf('PO-B') === 4015 && await stockOf('PO-C') === 3000, 'DB: stock PO-B 4000 -> 4015, PO-C stays 3000')
  check(await count(`SELECT count(*) AS n FROM supplier_lead_time_obs WHERE tenant_id = %(t)s`) === 0,
        'DB: no lead time learnt from an incomplete delivery')
  check(await appears(row(admin, oc1).getByText('Parcial', { exact: true })), 'the row says "Parcial"')

  await btn(row(admin, oc1), 'Registrar llegada').click()
  check(await appears(modal), 'Registrar llegada opens again')
  const rowB = modal.locator('tr').filter({ hasText: 'PO-B' })
  check(norm(await rowB.locator('td').nth(3).innerText()) === '15', 'PO-B shows 15 "Recibido antes"')
  check(await qtyB.inputValue() === '25' && await qtyC.inputValue() === '25', 'and pre-fills the rest: 25 and 25')
  await btn(modal, 'Llegó todo completo').click()
  check(await gone(modal), '"Llegó todo completo" closes the form')
  const done = await settles(poSql(oc1, 'reception_status'), r => r.reception_status === 'received')
  check(done?.reception_status === 'received', 'DB: the order is "received"')
  check((await itemsOf(oc1)).map(i => Number(i.received_qty)).join(',') === '40,25', 'DB: received 40 and 25')
  check(await stockOf('PO-B') === 4040 && await stockOf('PO-C') === 3025, 'DB: stock PO-B 4040, PO-C 3025')
  check(await count(`SELECT count(*) AS n FROM supplier_lead_time_obs WHERE tenant_id = %(t)s AND supplier = '${NORTE}'`) === 1,
        'DB: one lead-time observation learnt for Ferretera Norte')
  check(await appears(row(admin, oc1).getByText('Recibida', { exact: true })), 'the row says "Recibida"')
  check(!(await shown(btn(row(admin, oc1), 'Registrar llegada'))), 'and offers no "Registrar llegada"')
  check(!(await shown(admin.getByText(/por recibir$/))), 'the header no longer counts anything "por recibir"')

  const again = await api('analyst', 'POST', `/inventory/po/${(await one(poSql(oc1, 'id'))).id}/receive`, {})
  check(again.status === 409 && again.code === 'reception_already_received',
        'API: receiving a received order again is refused (409 reception_already_received)', `${again.status} ${again.code}`)
  check(await stockOf('PO-B') === 4040, 'DB: and the stock did not move')
})

// ── 8. Undo the reception ───────────────────────────────────────────────────
await step('undo reception', async () => {
  await openMore(admin, oc1)
  await btn(row(admin, oc1), 'Deshacer recepción').click()
  check(await confirmWith(admin, '¿Deshacer la recepción de esta orden?', 'Sí, deshacer la recepción'),
        'undoing asks "¿Deshacer la recepción de esta orden?" and closes on confirm')
  const po = await settles(poSql(oc1, 'reception_status, received_at'), r => r.reception_status === 'pending')
  check(po?.reception_status === 'pending' && po.received_at === null, 'DB: the order is pending again, no reception date')
  check((await itemsOf(oc1)).map(i => Number(i.received_qty)).join(',') === '0,0', 'DB: received quantities back to 0')
  check(await stockOf('PO-B') === 4000 && await stockOf('PO-C') === 3000, 'DB: stock back to PO-B 4000, PO-C 3000')
  check(await count(`SELECT count(*) AS n FROM supplier_lead_time_obs WHERE tenant_id = %(t)s`) === 0,
        'DB: the learnt lead time is removed')
  check(await appears(btn(row(admin, oc1), 'Registrar llegada')), 'the row offers "Registrar llegada" again')
  check(/^En camino/.test(await textOf(cell(admin, oc1, 7))), 'and says "En camino"')

  await btn(row(admin, oc1), 'Registrar llegada').click()
  await btn(admin.getByRole('dialog'), 'Llegó todo completo').click()
  const back = await settles(poSql(oc1, 'reception_status'), r => r.reception_status === 'received')
  check(back?.reception_status === 'received' && await stockOf('PO-B') === 4040 && await stockOf('PO-C') === 3025,
        'DB: received again in one go: stock PO-B 4040, PO-C 3025')
})

// ── 9. Cancel and reopen ────────────────────────────────────────────────────
await step('cancel and reopen', async () => {
  oc2 = await nextPoNumber()
  check(await createManualOrder(admin, SUR, [{ sku: 'PO-C', qty: 10, cost: 20 }]), `a second manual order (${ocRef(oc2)}) is created`)
  check(await settles(poSql(oc2, 'total_value'), r => Number(r.total_value) === 200) !== null,
        `DB: ${ocRef(oc2)} exists, worth 200`)
  await openMore(admin, oc2)
  await btn(row(admin, oc2), 'Cancelar orden').click()
  check(await confirmWith(admin, '¿Cancelar esta orden?', 'Sí, cancelar la orden'), 'cancelling asks "¿Cancelar esta orden?"')
  const po = await settles(poSql(oc2, 'cancelled_at, cancelled_by'), r => r.cancelled_at !== null)
  check(po?.cancelled_at !== null && po?.cancelled_by === people.admin.id, 'DB: cancelled, by the admin')
  check(await appears(row(admin, oc2).getByText('Cancelada', { exact: true })), 'the row says "Cancelada"')
  check(await shown(btn(row(admin, oc2), 'Reabrir orden')), 'and offers "Reabrir orden"')
  check(!(await shown(btn(row(admin, oc2), 'Registrar llegada'))) && !(await shown(btn(row(admin, oc2), 'Enviar pedido'))),
        'a cancelled order offers neither "Registrar llegada" nor "Enviar pedido"')
  const recv = await api('analyst', 'POST', `/inventory/po/${(await one(poSql(oc2, 'id'))).id}/receive`, {})
  check(recv.status === 409 && recv.code === 'po_cancelled', 'API: receiving a cancelled order is refused (409 po_cancelled)',
        `${recv.status} ${recv.code}`)
  check((await one(poSql(oc2, 'reception_status'))).reception_status === 'pending' && await stockOf('PO-C') === 3025,
        'DB: refused reception changed nothing')

  await setPaidFilter(admin, 'Canceladas')
  check((await listedOrders(admin)).join(',') === ocRef(oc2), `"Canceladas" lists only ${ocRef(oc2)}`)
  check(await appears(admin.getByText('Mostrando 1 de 1')), 'and says "Mostrando 1 de 1"')
  await setPaidFilter(admin, 'Todas')
  check((await listedOrders(admin)).join(',') === `${ocRef(oc2)},${ocRef(oc1)}`, '"Todas" lists both orders, newest first')

  await btn(row(admin, oc2), 'Reabrir orden').click()
  check(await confirmWith(admin, '¿Reabrir esta orden?', 'Sí, reabrir'), 'reopening asks "¿Reabrir esta orden?"')
  const open = await settles(poSql(oc2, 'cancelled_at'), r => r.cancelled_at === null)
  check(open?.cancelled_at === null, 'DB: no longer cancelled')
  check(await until(async () => /^En camino/.test(await textOf(cell(admin, oc2, 7))), { timeout: 15000 }),
        'the row is "En camino" again')
  await setPaidFilter(admin, 'Canceladas')
  check(await appears(admin.getByText('Ninguna orden coincide con este filtro.')), '"Canceladas" is now empty')
  await setPaidFilter(admin, 'Todas')
})

// ── 10. Payment, and un-sending ─────────────────────────────────────────────
await step('mark paid, unmark, unsend', async () => {
  const id = (await one(poSql(oc2, 'id'))).id
  await helper('mark-sent', tenantId, id)
  check((await one(poSql(oc2, 'sent_at'))).sent_at !== null, `DB: ${ocRef(oc2)} stands as delivered to its supplier`)
  await goOrders(admin)
  await setPaidFilter(admin, 'Sin pagar')
  check((await listedOrders(admin)).join(',') === ocRef(oc2), `"Sin pagar" lists only the sent ${ocRef(oc2)}`)
  await setPaidFilter(admin, 'Todas')
  await openMore(admin, oc2)
  await btn(row(admin, oc2), 'Marcar como pagada').click()
  const paid = await settles(poSql(oc2, 'paid_at, paid_by'), r => r.paid_at !== null)
  check(paid?.paid_at !== null && paid?.paid_by === people.admin.id, 'DB: "Marcar como pagada" stamps paid_at, by the admin')
  check(await appears(row(admin, oc2).getByText('Pagada', { exact: true })), 'the row says "Pagada"')
  check(!(await shown(btn(row(admin, oc2), 'Cancelar orden'))), 'a paid order offers no "Cancelar orden"')
  check(!(await shown(btn(row(admin, oc2), 'Deshacer envío'))), 'nor "Deshacer envío"')
  const cancel = await api('analyst', 'POST', `/inventory/po/${id}/cancel`, {})
  check(cancel.status === 409, 'API: cancelling a paid order is refused (409)', `${cancel.status} ${cancel.code}`)
  check((await one(poSql(oc2, 'cancelled_at'))).cancelled_at === null, 'DB: and it stays uncancelled')
  await setPaidFilter(admin, 'Pagadas')
  check((await listedOrders(admin)).join(',') === ocRef(oc2), `"Pagadas" lists only ${ocRef(oc2)}`)
  await setPaidFilter(admin, 'Sin pagar')
  check(await appears(admin.getByText('Ninguna orden coincide con este filtro.')), '"Sin pagar" is empty once it is paid')
  await setPaidFilter(admin, 'Todas')

  await openMore(admin, oc2)
  await btn(row(admin, oc2), 'Desmarcar pago').click()
  check(await confirmWith(admin, '¿Desmarcar el pago de esta orden?', 'Sí, desmarcar'), 'unmarking asks first')
  check((await settles(poSql(oc2, 'paid_at'), r => r.paid_at === null))?.paid_at === null, 'DB: paid_at cleared')
  await openMore(admin, oc2)
  await btn(row(admin, oc2), 'Deshacer envío').click()
  check(await confirmWith(admin, '¿Marcar esta orden como no enviada?', 'Sí, marcarla como no enviada'), 'un-sending asks first')
  check((await settles(poSql(oc2, 'sent_at'), r => r.sent_at === null))?.sent_at === null, 'DB: sent_at cleared')
  await setPaidFilter(admin, 'Sin pagar')
  check(await appears(admin.getByText('Ninguna orden coincide con este filtro.')), '"Sin pagar" is empty once it is not sent')
  await setPaidFilter(admin, 'Todas')

  await openMore(admin, oc2)
  await btn(row(admin, oc2), 'Enviarme por WhatsApp').click()
  check(await appears(row(admin, oc2).getByText('Sin número registrado — usa copiar o abrir WhatsApp')),
        '"Enviarme por WhatsApp" with no number on file says so')
})

// ── 11. Training ends ───────────────────────────────────────────────────────
await step('training finishes', async () => {
  const t0 = Date.now()
  const finished = await until(async () => {
    const rows = await sql(`SELECT status, granularity FROM sessions WHERE tenant_id = %(t)s AND NOT is_backtest`)
    if (rows.some(r => r.status === 'FAILED')) throw new Error('a training session FAILED')
    return rows.some(r => r.status === 'COMPLETED' && r.granularity === 'daily')
  }, { timeout: TRAIN_TIMEOUT_MS, every: 10000 })
  console.log(`  waited ${Math.round((Date.now() - t0) / 1000)} s for training`)
  check(finished, 'DB: the daily forecast is COMPLETED')
})

// ── 12. The viewer reads the purchasing panel and cannot decide ─────────────
await step('viewer on /compras', async () => {
  await visit(viewer, '/compras'); await closeTour(viewer)
  check(await appears(viewer.getByText('Tornillo A', { exact: true }), 90000), 'the viewer sees the red product "Tornillo A"')
  check(await viewer.getByText('Tu rol no puede generar órdenes').count() === 2,
        'both urgent cards say "Tu rol no puede generar órdenes"')
  check(await btn(viewer, 'Aprobar').count() === 0, 'and no "Aprobar" button is offered')
})

// ── 13. Ordering from the purchasing panel ──────────────────────────────────
await step('order from /compras', async () => {
  await visit(admin, '/compras'); await closeTour(admin)
  const cardWith = (name, inner) => admin.locator('div')
    .filter({ has: admin.getByText(name, { exact: true }) }).filter({ has: inner }).last()
  const cardA = cardWith('Tornillo A', admin.getByText('Pedir:', { exact: true }))
  const cardD = cardWith('Clavo D', admin.getByText('Pedir:', { exact: true }))
  check(await appears(btn(cardA, 'Aprobar'), 90000), '"Tornillo A" is offered with "Aprobar"')
  check(await shown(btn(cardD, 'Aprobar')), '"Clavo D" is offered with "Aprobar"')
  check(await shown(admin.getByText('Urgente — actúa hoy')), 'both sit under "Urgente — actúa hoy"')
  check((await textOf(cardA)).includes('proveedor tarda 5 días') && (await textOf(cardD)).includes('proveedor tarda 7 días'),
        'each card names its supplier lead time (5 and 7 days, from the stock file)')
  // The quantity is the dashed button right after the "Pedir:" label.
  const qtyButton = (card) => card.getByText('Pedir:', { exact: true }).locator('xpath=following-sibling::button[1]')
  const qtyOf = async (card) => Number((await qtyButton(card).innerText()).replace(/[^\d]/g, ''))
  const recA = await qtyOf(cardA)
  const recD = await qtyOf(cardD)
  console.log(`  recommended: Tornillo A ${recA}, Clavo D ${recD}`)
  check(recA > 0 && recD > 0 && recD !== 300, 'both recommendations are positive (and Clavo D is not already 300)', `${recA} ${recD}`)
  const before = await poCount()

  await btn(cardA, 'Rechazar').click()
  const rejected = cardWith('Tornillo A', btn(admin, 'Restaurar'))
  check(await appears(btn(rejected, 'Restaurar')), 'Rechazar leaves only "Restaurar" on Tornillo A')
  await btn(rejected, 'Restaurar').click()
  check(await appears(cardA.getByText('Aprobado', { exact: true })), 'Restaurar puts it back, approved')
  await btn(cardA, 'Deshacer').click()
  check(await appears(btn(cardA, 'Aprobar')), 'Deshacer takes it back out of the cart ("Aprobar" again)')
  check(!(await shown(admin.getByText(/producto\(s\) aprobado\(s\)/))), 'with nothing approved there is no cart bar')
  await btn(cardA, 'Aprobar').click()
  check(await appears(cardA.getByText('Aprobado', { exact: true })), 'Aprobar marks it "Aprobado"')

  await qtyButton(cardD).click()
  const qtyInput = cardD.getByRole('spinbutton', { name: 'Pedir:' })
  await qtyInput.fill('300')
  await qtyInput.press('Enter')
  check(await appears(qtyButton(cardD)) && (await qtyButton(cardD).innerText()).trim() === '300', 'Clavo D now asks for 300')
  check(await shown(cardD.getByText('Aprobado', { exact: true })), 'and editing the quantity put it in the cart')
  check(await poCount() === before, 'DB: deciding in the cart writes no order yet')
  const bar = norm(await bodyText(admin))
  check(bar.includes('2 producto(s) aprobado(s)'), 'the cart bar says "2 producto(s) aprobado(s)"')
  check(new RegExp(`Tornillo A: ${recA.toLocaleString('es-CR').replace(/\s/g, '\\s?')} und · Clavo D: 300 und`).test(bar),
        `it lists "Tornillo A: ${recA} und · Clavo D: 300 und"`)

  ocCart = await nextPoNumber()
  const [download] = await Promise.all([
    admin.waitForEvent('download', { timeout: 30000 }),
    btn(admin, 'Descargar orden de compra').click(),
  ])
  const csvPath = path.join(os.tmpdir(), `po_suite_${Date.now()}.csv`)
  await download.saveAs(csvPath)
  const csv = fs.readFileSync(csvPath, 'utf8').replace(/^﻿/, '').trim().split(/\r?\n/)
  check(download.suggestedFilename() === 'purchase_order.csv', 'the file is purchase_order.csv')
  check(csv.join('\n') === ['SKU,Producto,Cantidad,Proveedor,Valor Estimado',
    `"PO-A","Tornillo A",${recA},"${NORTE}",${recA * 100}`,
    `"PO-D","Clavo D",300,"${SUR}",3000`].join('\n'), 'the file holds exactly the two approved lines', csv.join(' | '))
  check(await appears(admin.getByText(`Orden ${ocRef(ocCart)} guardada`)), `a toast says "Orden ${ocRef(ocCart)} guardada"`)

  const po = await settles(poSql(ocCart), r => r != null)
  check(po?.source === 'forecast' && po.session_id !== null && Number(po.sku_count) === 2 &&
        Number(po.total_units) === recA + 300 && Number(po.total_value) === recA * 100 + 3000 &&
        Number(po.approved_count) === 2 && Number(po.modified_count) === 1 && Number(po.rejected_count) === 0 &&
        Number(po.skus_order_now) === 2,
        `DB: ${ocRef(ocCart)} is a forecast order: 2 lines, ${recA + 300} units, value ${recA * 100 + 3000}, 1 modified`,
        JSON.stringify(po))
  const items = await itemsOf(ocCart)
  check(items.map(i => `${i.sku}:${i.status}:${Number(i.final_qty)}/${Number(i.recommended_qty)}:${i.signal}:${i.supplier}`).join('|') ===
        `PO-A:approved:${recA}/${recA}:PEDIR_YA:${NORTE}|PO-D:modified:300/${recD}:PEDIR_YA:${SUR}`,
        'DB: PO-A approved as recommended, PO-D modified to 300 (recommended kept)', JSON.stringify(items))
  check(await admin.getByText(`Pedido en ${ocRef(ocCart)}`).count() === 2, `both cards now say "Pedido en ${ocRef(ocCart)}"`)

  const panel = admin.locator('div').filter({ has: admin.getByText('Orden de compra generada') })
    .filter({ has: admin.getByText('O envíatelo por WhatsApp', { exact: false }) }).last()
  check(await appears(btn(panel, 'Enviar a proveedores ahora')), 'the "Orden de compra generada" panel offers "Enviar a proveedores ahora"')
  await btn(panel, 'Enviar a proveedores ahora').click()
  // The result replaces the checkbox and the button.
  check(await gone(panel.getByText('Pedir confirmación al proveedor'), 60000), 'the panel shows the outcome of the send')
  const outcome = await textOf(panel)
  console.log(`  panel after sending: "${outcome.replace(/\s+/g, ' ').slice(0, 400)}"`)
  check((await one(poSql(ocCart, 'sent_at'))).sent_at === null, 'DB: nothing was marked sent (no supplier reachable)')
  const outcomeLines = outcome.split(/\r?\n/).map(l => l.trim())
  const norteLine = outcomeLines.find(l => l.startsWith(`${NORTE}: `)) ?? ''
  const surLine = outcomeLines.find(l => l.startsWith(`${SUR}: `)) ?? ''
  check(norteLine !== '' && surLine !== '', 'it reports one outcome line per supplier', `${norteLine} / ${surLine}`)
  check(!/delivery_failed/.test(norteLine + surLine), 'each reason is in words, not the raw code "delivery_failed"',
        `${norteLine} / ${surLine}`)
  check(!/Enlace de confirmación enviado a/.test(outcome),
        'it does not claim confirmation links were sent when no message left', outcome.replace(/\s+/g, ' ').slice(-160))
})

// ── 14. Approval rules ──────────────────────────────────────────────────────
await step('approval rules', async () => {
  await visit(admin, '/aprobaciones'); await closeTour(admin)
  const me = admin.getByRole('checkbox', { name: /E2E From Zero/ })
  check(await appears(me), 'the admin is listed under "Quién puede aprobar"')
  if (!(await me.isChecked())) await me.click()
  check(await until(async () => (await one(`SELECT can_approve_po FROM users WHERE tenant_id = %(t)s
          AND id = '${people.admin.id}'`)).can_approve_po === true), 'DB: ticking the box makes the admin an approver')
  check(await shown(admin.getByText('No hay reglas activas: ninguna orden necesita aprobación.')), 'with no rule: "No hay reglas activas"')
  await admin.locator('input[type="number"]').first().fill('10000')
  await btn(admin, 'Agregar regla').click()
  check(await appears(admin.getByText('Órdenes de ₡10 000 o más')), 'the rule reads "Órdenes de ₡10 000 o más"')
  check(await shown(admin.getByText('Las aprobaciones están activas.')), 'and "Las aprobaciones están activas."')
  const rules = await sql(`SELECT threshold, active, self_approve_below FROM po_approval_rules WHERE tenant_id = %(t)s`)
  check(rules.length === 1 && Number(rules[0].threshold) === 10000 && rules[0].active === true && rules[0].self_approve_below === null,
        'DB: one active rule, threshold 10000, no self-approval', JSON.stringify(rules))

  await visit(analyst, '/aprobaciones'); await closeTour(analyst)
  check(await appears(analyst.getByText('Solo los administradores configuran las aprobaciones.')),
        'an analyst on /aprobaciones reads "Solo los administradores configuran las aprobaciones."')
  const byAnalyst = await api('analyst', 'POST', '/inventory/po-approval/rules', { threshold: 5 })
  check(byAnalyst.status === 403, 'API: an analyst cannot add a rule (403)', String(byAnalyst.status))
  check(await count(`SELECT count(*) AS n FROM po_approval_rules WHERE tenant_id = %(t)s`) === 1, 'DB: still one rule')
})

// ── 15. An analyst's order is approved ──────────────────────────────────────
await step('approval requested and approved', async () => {
  await goOrders(analyst)
  ocApproved = await nextPoNumber()
  check(await createManualOrder(analyst, SUR, [{ sku: 'PO-C', qty: 600, cost: 20 }]), `the analyst creates ${ocRef(ocApproved)} (₡12 000)`)
  const r = row(analyst, ocApproved)
  check(await appears(r.getByText('Necesita aprobación', { exact: true })), 'its row says "Necesita aprobación"')
  check(await shown(btn(r, 'Pedir aprobación')) && !(await shown(btn(r, 'Enviar pedido'))),
        '"Pedir aprobación" replaces "Enviar pedido"')
  const id = (await one(poSql(ocApproved, 'id'))).id
  const send = await api('analyst', 'POST', `/inventory/po/${id}/send`, { request_confirmation: true })
  check(send.status === 409 && send.code === 'po_approval_required', 'API: sending it is refused (409 po_approval_required)',
        `${send.status} ${send.code}`)
  check(await count(`SELECT count(*) AS n FROM po_confirmation_requests WHERE tenant_id = %(t)s AND po_log_id = '${id}'`) === 0,
        'DB: the refused send issued no link')

  await btn(r, 'Pedir aprobación').click()
  check(await appears(r.getByText('Listo, se avisó a quienes pueden aprobar.')), 'the row says "Listo, se avisó a quienes pueden aprobar."')
  const asked = await settles(poSql(ocApproved, 'approval_status'), x => x.approval_status === 'pending_approval')
  check(asked?.approval_status === 'pending_approval', 'DB: the order is pending approval')
  const req = await one(`SELECT status, amount, requested_by FROM po_approvals WHERE tenant_id = %(t)s AND po_log_id = '${id}'`)
  check(req?.status === 'requested' && Number(req.amount) === 12000 && req.requested_by === people.analyst.id,
        'DB: one approval request for 12000 by the analyst', JSON.stringify(req))
  const own = await api('analyst', 'POST', `/inventory/po/${id}/approval/approve`, {})
  check(own.status >= 400 && own.status < 500, 'API: the analyst cannot approve their own order', `${own.status} ${own.code}`)
  check((await one(poSql(ocApproved, 'approval_status'))).approval_status === 'pending_approval', 'DB: still pending')

  await goOrders(admin)
  const inbox = admin.locator('section').filter({ hasText: 'Órdenes por aprobar' })
  check(await appears(inbox), 'the admin\'s Pedidos opens with "Órdenes por aprobar"')
  const item = inbox.locator('li').filter({ hasText: ocRef(ocApproved) })
  const itemText = await textOf(item)
  check(itemText.includes('₡12 000') && itemText.includes(`Pedida por E2E Analyst · ${SUR}`),
        `the request shows ₡12 000, "Pedida por E2E Analyst · ${SUR}"`, itemText)
  await btn(item, 'Aprobar').click()
  const approved = await settles(poSql(ocApproved, 'approval_status, approved_amount'), x => x.approval_status === 'approved')
  check(approved?.approval_status === 'approved' && Number(approved.approved_amount) === 12000, 'DB: approved for 12000')
  const decided = await one(`SELECT status, decided_by FROM po_approvals WHERE tenant_id = %(t)s AND po_log_id = '${id}'`)
  check(decided?.status === 'approved' && decided.decided_by === people.admin.id, 'DB: decided by the admin', JSON.stringify(decided))
  check(await gone(inbox), 'with nothing left to decide, the inbox goes away')
  check(await appears(btn(row(admin, ocApproved), 'Enviar pedido')), 'the approved order offers "Enviar pedido" again')
  check(!(await shown(row(admin, ocApproved).getByText('Pendiente de aprobación'))), 'and no longer says "Pendiente de aprobación"')
})

// ── 16. Another is rejected, with a reason ──────────────────────────────────
await step('approval rejected', async () => {
  await goOrders(analyst)
  ocRejected = await nextPoNumber()
  check(await createManualOrder(analyst, SUR, [{ sku: 'PO-C', qty: 700, cost: 20 }]), `the analyst creates ${ocRef(ocRejected)} (₡14 000)`)
  await btn(row(analyst, ocRejected), 'Pedir aprobación').click()
  check(await settles(poSql(ocRejected, 'approval_status'), x => x.approval_status === 'pending_approval') !== null,
        'DB: it is pending approval')
  await goOrders(admin)
  const item = admin.locator('section').filter({ hasText: 'Órdenes por aprobar' }).locator('li').filter({ hasText: ocRef(ocRejected) })
  check(await appears(item), `the inbox lists ${ocRef(ocRejected)}`)
  await btn(item, 'Rechazar').click()
  await item.getByLabel('Motivo del rechazo (obligatorio)').fill('no')
  check(await btn(item, 'Rechazar la orden').isDisabled(), 'a two-letter reason keeps "Rechazar la orden" disabled')
  await item.getByLabel('Motivo del rechazo (obligatorio)').fill('Precio muy alto')
  await btn(item, 'Rechazar la orden').click()
  const po = await settles(poSql(ocRejected, 'approval_status'), x => x.approval_status === 'rejected')
  check(po?.approval_status === 'rejected', 'DB: the order is rejected')
  const id = (await one(poSql(ocRejected, 'id'))).id
  const d = await one(`SELECT status, comment, decided_by FROM po_approvals WHERE tenant_id = %(t)s AND po_log_id = '${id}'`)
  check(d?.status === 'rejected' && d.comment === 'Precio muy alto' && d.decided_by === people.admin.id,
        'DB: rejected by the admin with "Precio muy alto"', JSON.stringify(d))
  check(await appears(row(admin, ocRejected).getByText('Aprobación rechazada')), 'the row says "Aprobación rechazada"')
  check(!(await shown(btn(row(admin, ocRejected), 'Enviar pedido'))), 'and still offers no "Enviar pedido"')
})

// ── 17. Permission pairs through the API: viewer refused, analyst allowed ───
await step('permission pairs', async () => {
  const before = await poCount()
  const norteId = (await one(`SELECT id FROM suppliers WHERE tenant_id = %(t)s AND name = '${NORTE}'`)).id
  const body = { supplier_id: norteId, lines: [{ sku: 'PO-B', qty: 5, unit_cost: 50 }] }
  const vCreate = await api('viewer', 'POST', '/inventory/po', body)
  check(vCreate.status === 403 && await poCount() === before, 'viewer: creating an order is refused (403), nothing written',
        String(vCreate.status))
  ocPerm = await nextPoNumber()
  const aCreate = await api('analyst', 'POST', '/inventory/po', body)
  check(aCreate.status === 201 && await poCount() === before + 1, 'analyst: creating an order works (201), one written',
        String(aCreate.status))
  const id = (await one(poSql(ocPerm, 'id'))).id
  const P = `/inventory/po/${id}`
  const state = () => one(poSql(ocPerm, 'reception_status, cancelled_at, sent_at, paid_at'))

  /** One pair: the viewer is refused and `same` still holds; the analyst succeeds and `moved` holds. */
  async function pair(label, route, isBefore, isAfter, payload = {}) {
    const v = await api('viewer', 'POST', route, payload)
    check(v.status === 403 && await isBefore(), `viewer: ${label} is refused (403), DB unchanged`, String(v.status))
    const a = await api('analyst', 'POST', route, payload)
    check(a.status === 200 && await isAfter(), `analyst: ${label} works, DB changed`, `${a.status} ${a.code ?? ''}`)
  }
  await pair('receive', `${P}/receive`,
    async () => (await state()).reception_status === 'pending' && await stockOf('PO-B') === 4040,
    async () => (await state()).reception_status === 'received' && await stockOf('PO-B') === 4045)
  await pair('undo reception', `${P}/unreceive`,
    async () => (await state()).reception_status === 'received' && await stockOf('PO-B') === 4045,
    async () => (await state()).reception_status === 'pending' && await stockOf('PO-B') === 4040)
  await pair('cancel', `${P}/cancel`,
    async () => (await state()).cancelled_at === null, async () => (await state()).cancelled_at !== null)
  await pair('reopen', `${P}/uncancel`,
    async () => (await state()).cancelled_at !== null, async () => (await state()).cancelled_at === null)
  await helper('mark-sent', tenantId, id)
  await pair('mark paid', `${P}/mark-paid`,
    async () => (await state()).paid_at === null, async () => (await state()).paid_at !== null)
  await pair('unmark paid', `${P}/mark-unpaid`,
    async () => (await state()).paid_at !== null, async () => (await state()).paid_at === null)
  await pair('undo send', `${P}/unsend`,
    async () => (await state()).sent_at !== null, async () => (await state()).sent_at === null)

  const vSend = await api('viewer', 'POST', `${P}/send`, { request_confirmation: true })
  check(vSend.status === 403 && (await state()).sent_at === null &&
        await count(`SELECT count(*) AS n FROM po_confirmation_requests WHERE tenant_id = %(t)s AND po_log_id = '${id}'`) === 0,
        'viewer: sending is refused (403), no link issued', String(vSend.status))
  const vSelf = await api('viewer', 'POST', `${P}/send-to-me`)
  check(vSelf.status === 403, 'viewer: "send to me" is refused (403)', String(vSelf.status))

  const rejId = (await one(poSql(ocRejected, 'id'))).id
  const appState = async () => (await one(poSql(ocRejected, 'approval_status'))).approval_status
  for (const [label, route, payload] of [
    ['request approval', `/inventory/po/${rejId}/approval/request`, {}],
    ['approve', `/inventory/po/${rejId}/approval/approve`, {}],
    ['reject', `/inventory/po/${rejId}/approval/reject`, { comment: 'No por ahora' }],
  ]) {
    const v = await api('viewer', 'POST', route, payload)
    check(v.status === 403 && await appState() === 'rejected', `viewer: ${label} is refused (403), still rejected`, String(v.status))
  }

  const po1 = (await one(poSql(oc1, 'id'))).id
  const conf = await one(`SELECT c.id FROM po_line_confirmations c WHERE c.tenant_id = %(t)s AND c.po_log_id = '${po1}'
                            AND c.status = 'changed'`)
  const reqRow = await one(`SELECT id, reopened_at, revoked_at FROM po_confirmation_requests WHERE tenant_id = %(t)s AND po_log_id = '${po1}'`)
  const vAccept = await api('viewer', 'POST', `/inventory/po/${po1}/confirmations/${conf?.id}/accept`)
  const vReopen = await api('viewer', 'POST', `/inventory/po/${po1}/confirmation-links/${reqRow?.id}/reopen`)
  const vRevoke = await api('viewer', 'POST', `/inventory/po/${po1}/confirmation-links/${reqRow?.id}/revoke`)
  const reqAfter = await one(`SELECT reopened_at, revoked_at FROM po_confirmation_requests WHERE tenant_id = %(t)s AND po_log_id = '${po1}'`)
  check(vAccept.status === 403 && vReopen.status === 403 && vRevoke.status === 403 &&
        JSON.stringify(reqAfter) === JSON.stringify({ reopened_at: reqRow.reopened_at, revoked_at: reqRow.revoked_at }) &&
        await count(`SELECT count(*) AS n FROM po_confirmation_acceptances WHERE tenant_id = %(t)s`) === 1,
        'viewer: accepting / reopening / revoking a supplier answer is refused (403), DB unchanged',
        `${vAccept.status} ${vReopen.status} ${vRevoke.status}`)

  const session = await one(`SELECT id FROM sessions WHERE tenant_id = %(t)s AND status = 'COMPLETED'
                               AND granularity = 'daily' AND NOT is_backtest`)
  const n = await poCount()
  const vLog = await api('viewer', 'POST', `/inventory/log-po?session_id=${session?.id}`,
    { items: [{ sku: 'PO-C', recommended_qty: 1, final_qty: 1, status: 'approved', supplier: SUR }] })
  check(vLog.status === 403 && await poCount() === n, 'viewer: generating an order from the forecast is refused (403)',
        String(vLog.status))
  const vRule = await api('viewer', 'POST', '/inventory/po-approval/rules', { threshold: 1 })
  check(vRule.status === 403 && await count(`SELECT count(*) AS n FROM po_approval_rules WHERE tenant_id = %(t)s`) === 1,
        'viewer: adding an approval rule is refused (403)', String(vRule.status))
})

// ── 18. What the viewer sees on /pedidos and /aprobaciones ──────────────────
await step('viewer screens', async () => {
  await goOrders(viewer)
  const total = await poCount()
  check(await appears(viewer.getByText(`Mostrando ${total} de ${total}`)), `the viewer sees all ${total} orders`)
  check((await listedOrders(viewer)).length === total, `${total} rows are listed`)
  for (const name of ['Nueva orden', 'Registrar llegada', 'Enviar pedido', 'Pedir aprobación'])
    check(await btn(viewer, name).count() === 0, `no "${name}" button`)
  await openMore(viewer, ocPerm)
  await openMore(viewer, oc1)
  for (const name of ['Cancelar orden', 'Reabrir orden', 'Deshacer recepción', 'Deshacer envío',
    'Marcar como pagada', 'Enviarme por WhatsApp'])
    check(await btn(viewer, name).count() === 0, `"Más acciones" offers no "${name}"`)
  check(!(await shown(viewer.getByText('Órdenes por aprobar'))), 'no approval inbox')
  await visit(viewer, '/aprobaciones')
  check(await appears(viewer.getByText('Solo los administradores configuran las aprobaciones.')),
        '/aprobaciones says "Solo los administradores configuran las aprobaciones."')
})

// ── 19. The approval-link page with a link that does not exist ──────────────
await step('/aprobar with an unknown link', async () => {
  await supplierPage.goto(`${BASE}/aprobar/${'A'.repeat(43)}`, { waitUntil: 'domcontentloaded', timeout: 180000 })
  check(await appears(supplierPage.getByRole('heading', { name: 'Este enlace no está disponible' }), 60000),
        'it says "Este enlace no está disponible"')
  check(await btn(supplierPage, 'Aprobar').count() === 0, 'and offers no decision')
})

await step('browser health', async () => {
  check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.slice(0, 5).join(' | '))
  check(serverErrors.length === 0, 'no 5xx responses', [...new Set(serverErrors)].slice(0, 5).join(' | '))
})

exitCode = report()
await browser.close()
if (tenantId && process.env.PO_KEEP !== '1') {
  try { await helper('erase', tenantId); console.log(`(erased company ${tenantId})`) }
  catch (e) { console.log(`(cleanup failed: ${String(e).slice(0, 200)})`) }
} else if (tenantId) {
  console.log(`(kept company ${tenantId}; logins in ${STATE_FILE})`)
}
process.exit(exitCode)
