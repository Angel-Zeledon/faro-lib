/**
 * "Vaciar inventario" / "Desactivar todos los proveedores" and their undo, on
 * screen and in the database — plus the ERP order number an imported order
 * keeps.
 *
 * A company is created for the run (login ends in @stockai.demo), loaded with
 * the from-zero fixtures through the import API (suppliers, stock, open
 * orders) and erased at the end. No training: a company with stock and no
 * forecast is exactly the one that empties a bad upload before its first
 * forecast — and that is the state where the undo used to vanish: the screen
 * fell back to its "welcome" empty state and took the undo banner with it.
 *
 * Local only: `lib/e2e_db.py` refuses a database that is not on localhost.
 *
 * Run:  node tests/data_cleanup.mjs   (app on :5000, its backend up)
 * Exit: non-zero if any check failed.
 *
 * Written to FAIL: the undo-from-the-empty-state checks failed against the
 * code before the fix (2026-11-08) and pass after it.
 */
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { BASE, login, createReporter, newBrowser, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const FIXTURES = path.join(HERE, 'fixtures', 'from_zero')
const DB_URL = process.env.DATABASE_URL ||
  'postgresql://postgres:postgres@localhost:5545/stockai_demo_check?sslmode=disable'

// A linked worktree has no virtualenv of its own: fall back to the main checkout's.
const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '..', '..', 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const { group, check, report } = createReporter()

async function py(...args) {
  const { stdout } = await execFileAsync(PYTHON, [DB_HELPER, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024, env: { ...process.env, DATABASE_URL: DB_URL },
  })
  return JSON.parse(stdout)
}
let tenantId = null
const rows = sql => py('select', tenantId, sql)
const count = async sql => Number((await rows(sql))[0].n)

const { browser, page } = await newBrowser()
const pageErrors = []
page.on('pageerror', e => pageErrors.push(String(e.message || e).slice(0, 200)))

const appears = (loc, ms = 30000) =>
  loc.first().waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
const shown = loc => loc.first().isVisible().catch(() => false)
const btn = name => page.getByRole('button', { name, exact: true })
async function closeTour() {
  for (const name of ['Cerrar tutorial', 'Entendido']) {
    const b = btn(name)
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}
async function openUpdateView() {
  await visit(page, '/inventario'); await closeTour()
  const update = btn('Actualizar stock')
  if (await appears(update, 60000)) await update.first().click()
}

/** Upload one fixture through the same import route the screen uses. */
async function importFile(token, route, file) {
  const fd = new FormData()
  fd.append('file', new Blob([fs.readFileSync(path.join(FIXTURES, file))]), file)
  const r = await fetch(`${BASE}/api${route}`, { method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: fd })
  return r.status
}

let exitCode = 1
try {
  // ── A company with stock, suppliers and imported orders, no forecast ──────
  const stamp = Date.now()
  const account = await py('make-tenant', `E2E Cleanup ${stamp}`, `cleanup-${stamp}@stockai.demo`)
  tenantId = account.tenant_id
  const company = (await rows('SELECT name FROM tenants WHERE id = %(t)s'))[0].name
  const auth = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email: account.email, password: account.password }),
  }).then(r => r.json())
  const token = auth.data.access_token

  group('setup')
  check(await importFile(token, '/inventory/suppliers/import', '02_proveedores.csv') === 200, 'suppliers imported')
  check(await importFile(token, '/inventory/bulk', '03_inventario_actual.csv') === 200, 'stock imported')
  check(await importFile(token, '/inventory/po/import', '04_ordenes_de_compra_abiertas.csv') === 200, 'open orders imported')
  await login(page, { email: account.email, password: account.password })

  // ── The ERP order number ──────────────────────────────────────────────────
  group('ERP order number')
  const refs = await rows(`SELECT external_ref FROM inventory_po_log WHERE tenant_id = %(t)s AND external_ref IS NOT NULL ORDER BY external_ref`)
  check(refs.map(r => r.external_ref).join(',') === 'OC-2026-118,OC-2026-121',
        'each imported order kept the number the file gave it', refs.map(r => r.external_ref).join(','))
  await visit(page, '/pedidos'); await closeTour()
  check(await appears(page.getByText('Ref. ERP: OC-2026-118')), 'Pedidos shows "Ref. ERP: OC-2026-118" under its OC number')

  // ── Clear the stock ───────────────────────────────────────────────────────
  group('clear stock')
  const stockSql = `SELECT sku, warehouse, current_stock, min_stock, lead_time_days, unit_cost, sale_price, moq
                      FROM inventory_stock WHERE tenant_id = %(t)s ORDER BY sku, warehouse`
  const before = await rows(stockSql)
  check(before.length === 30, 'the company starts with 30 stock rows', String(before.length))
  await openUpdateView()
  const clearBtn = btn('Vaciar inventario')
  check(await appears(clearBtn), '"Actualizar stock" offers "Vaciar inventario"')
  await clearBtn.first().click()
  const dialog = page.getByRole('dialog')
  const confirm = dialog.getByRole('button', { name: 'Vaciar inventario', exact: true })
  check(await appears(dialog.getByText(company, { exact: false })), 'the dialog names the company to type')
  check(await confirm.isDisabled(), 'confirm starts disabled')
  await dialog.getByRole('textbox').fill('otra empresa')
  check(await confirm.isDisabled(), 'a wrong name keeps it disabled')
  await page.keyboard.press('Escape')
  check(!(await shown(dialog)), 'Escape closes the dialog')
  check(await count('SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s') === 30, 'closing it cleared nothing')

  await clearBtn.first().click()
  await dialog.getByRole('textbox').fill(`  ${company.toUpperCase()} `)
  check(!(await confirm.isDisabled()), 'the name in another case, with spaces, enables it')
  await confirm.click()
  check(await appears(page.getByText('Inventario vaciado')), 'a toast says the stock was cleared')
  check(await count('SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s') === 0, 'no stock row is left in the DB')

  // The regression: with no forecast and no stock left, the screen shows its
  // welcome state. The undo must still be on it — and the clear button must
  // not, since there is nothing left to clear.
  const banner = page.getByText(/Vaciaste el inventario \(30 filas\)/)
  check(await appears(page.getByText('Bienvenido al módulo de inventario')), 'the emptied company falls back to the welcome state')
  check(await appears(banner), 'the undo banner is on that welcome state')
  check(!(await shown(clearBtn)), 'no "Vaciar inventario" button on an empty company')
  await page.reload({ waitUntil: 'domcontentloaded' }); await closeTour()
  check(await appears(banner, 60000), 'the undo banner survives a reload')

  await btn('Deshacer').first().click()
  check(await appears(page.getByText('Listo, se deshizo')), 'a toast confirms the undo')
  const after = await rows(stockSql)
  check(JSON.stringify(after) === JSON.stringify(before), 'undo restored every row exactly as it was',
        `${after.length}/${before.length}`)
  check(!(await shown(page.getByText('Bienvenido al módulo de inventario'))), 'the screen leaves the welcome state')
  check(!(await shown(banner)), 'the undo banner is gone once used')
  check(await count(`SELECT count(*) AS n FROM data_cleanups WHERE tenant_id = %(t)s AND kind = 'inventory' AND restored_at IS NOT NULL`) === 1,
        'the clear is recorded as undone')

  // ── Deactivate every supplier ─────────────────────────────────────────────
  group('clear suppliers')
  const activeSql = 'SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND active'
  const supBefore = await count(activeSql)
  check(supBefore === 5, 'the company starts with 5 active suppliers', String(supBefore))
  await visit(page, '/proveedores'); await closeTour()
  const supBtn = btn('Desactivar todos los proveedores')
  check(await appears(supBtn), 'Proveedores offers "Desactivar todos los proveedores"')
  await supBtn.first().click()
  await dialog.getByRole('textbox').fill(company)
  await dialog.getByRole('button', { name: 'Desactivar todos', exact: true }).click()
  check(await appears(page.getByText('Proveedores desactivados')), 'a toast says they were deactivated')
  check(await count(activeSql) === 0, 'no active supplier is left in the DB')
  check(await count('SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s') === 5, 'deactivated, not deleted')
  check(await count('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id = %(t)s') === 2, 'the orders that name them are untouched')
  const supBanner = page.getByText(/Desactivaste 5 proveedores/)
  check(await appears(supBanner), 'the undo banner is on screen')
  const bannerText = await supBanner.first().innerText().catch(() => '')
  check(!/\.\.\s*$/.test(bannerText), 'the banner does not end in a double period ("p. m..")', bannerText)
  // The list counts active suppliers only: emptied by a deactivation, it must
  // not claim the company never had any, nor offer to deactivate nothing.
  check(await appears(page.getByText('Todos tus proveedores están desactivados')), 'the empty state says they are deactivated')
  check(!(await shown(page.getByText('Aún no tienes proveedores registrados'))), 'it does not say there were never any')
  check(!(await shown(supBtn)), 'no "Desactivar todos" with none active')
  await page.reload({ waitUntil: 'domcontentloaded' }); await closeTour()
  check(await appears(supBanner, 60000), 'it survives a reload')
  check(await appears(page.getByText('Todos tus proveedores están desactivados')), 'and so does the honest empty state')
  await btn('Deshacer').first().click()
  check(await appears(page.getByText('Listo, se deshizo')), 'a toast confirms the undo')
  check(await count(activeSql) === 5, 'undo reactivated all 5')
  check(await appears(page.getByText('Granos del Valle S.A.')), 'the list shows them again')
  check(await appears(supBtn), '"Desactivar todos" is back once there are active suppliers')

  check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.join(' | '))
} catch (err) {
  check(false, `the walk aborted: ${String(err.message || err).split('\n')[0]}`)
}

exitCode = report()
await browser.close()

if (tenantId) {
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
}
process.exit(exitCode)
