/**
 * Data sources, driven like a user and checked in the database and on disk.
 *
 * Covers /archivos (file sources: upload, preview, edit-and-save-as-new,
 * replace, "Agregar ventas", delete — and the refusal while a session reads
 * it), the "Mantener las ventas al día" card on a SQL connection
 * (backend/sales_sync/), /ventas picking an existing dataset, and the stock
 * sync + file-drop setup on /sincronizacion.
 *
 * Every step is asserted on the screen AND against the exact database row or
 * file it should have produced. Numbers are exact: they come from data this
 * suite created (fixtures/data_sources/ and the ERP rows in ds_helper.py).
 *
 * The "customer database" is a throwaway database on the local Postgres
 * server (e2e_erp_<stamp>), connected through the UI at 127.0.0.1:5545 (the
 * backend must run with SQL_SOURCES_ALLOW_PRIVATE_HOSTS=true). It is dropped
 * at the end, and the suite's own company is erased.
 *
 * Run:   node tests/data_sources.mjs        (from Frontend/)
 * Needs: app on :5000 (SMOKE_BASE), its backend, DATABASE_URL pointing at the
 *        app database on localhost (default postgresql://postgres:postgres@
 *        localhost:5545/forecasting). No training is started.
 * Keep:  DATA_SOURCES_KEEP=1 leaves the company and the ERP database in place
 *        for a look by hand (both names are printed).
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import zlib from 'node:zlib'
import crypto from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { BASE, login, createReporter, newBrowser, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const FIX = path.join(HERE, 'fixtures', 'data_sources')
const DS_HELPER = path.join(FIX, 'ds_helper.py')
const DB_URL = process.env.DATABASE_URL || 'postgresql://postgres:postgres@localhost:5545/forecasting'
const ERP_PORT = new URL(DB_URL.replace(/^postgresql:/, 'http:')).port || '5432'
const KEEP = process.env.DATA_SOURCES_KEEP === '1'

const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const { group, check, report } = createReporter()

// ── Database / disk ──────────────────────────────────────────────────────────

async function runPy(script, ...args) {
  const { stdout } = await execFileAsync(PYTHON, [script, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024, env: { ...process.env, DATABASE_URL: DB_URL },
  })
  return JSON.parse(stdout)
}
let tenantId = ''
const rows = (statement) => runPy(DB_HELPER, 'select', tenantId, statement)
const one = async (statement) => (await rows(statement))[0] || null
const count = async (statement) => Number((await one(statement)).n)
const STAMP = Date.now()
const ERP_DB = `e2e_erp_${STAMP}`
const erp = (statement) => runPy(DS_HELPER, 'erp-exec', ERP_DB, statement)
const lit = (s) => `'${String(s).replace(/'/g, "''")}'`

async function until(read, { timeout = 30000, every = 750 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}

/** The dataset row with this exact name in the suite's tenant (or null). */
const datasetByName = (name) => one(
  `SELECT id, name, file_path, row_count, column_count, original_filename, source_type, parent_id,
          size_bytes, updated_at::text AS updated_at
     FROM datasets WHERE tenant_id = %(t)s AND name = ${lit(name)}`)

const readFile = (p) => fs.readFileSync(p)
const sha = (buf) => crypto.createHash('sha256').update(buf).digest('hex')
/** CSV text -> array of row arrays (no quoting in this suite's data). */
const csvRows = (buf) => buf.toString('utf8').replace(/\r/g, '').trim().split('\n').map(l => l.split(','))

/** Every superseded file kept under previous/<stamp>/, oldest first, decompressed. */
function previousVersions(filePath) {
  const dir = path.join(path.dirname(filePath), 'previous')
  if (!fs.existsSync(dir)) return []
  return fs.readdirSync(dir).sort().flatMap(stamp => fs.readdirSync(path.join(dir, stamp)).map(f => {
    const raw = fs.readFileSync(path.join(dir, stamp, f))
    return { name: `${stamp}/${f}`, content: f.endsWith('.gz') ? zlib.gunzipSync(raw) : raw }
  }))
}

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3', 'sync-v1', 'sync-v2', 'ventas-v1', 'archivos-v1']
const quiet = (tours) => {
  localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
  localStorage.setItem('stockai_storage_notice',
    JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
}

const { browser, ctx, page } = await newBrowser({ width: 1440, height: 900 })
await ctx.addInitScript(quiet, TOURS)
const pageErrors = []
const serverErrors = []
page.on('pageerror', e => pageErrors.push(String(e.message || e).slice(0, 200)))
page.on('response', r => {
  if (r.status() >= 500) serverErrors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`)
})

const btn = (name, exact = true) => page.getByRole('button', { name, exact })
const appears = (loc, ms = 30000) =>
  loc.first().waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
const gone = (loc, ms = 20000) =>
  loc.first().waitFor({ state: 'hidden', timeout: ms }).then(() => true, () => false)
const bodyText = () => page.evaluate(() => document.body.innerText || '')

async function closeTour(p = page) {
  for (const name of ['Cerrar tutorial', 'Entendido']) {
    const b = p.getByRole('button', { name, exact: true })
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}

async function openArchivos(p = page) {
  await visit(p, '/archivos')
  await closeTour(p)
  await appears(p.getByRole('button', { name: 'Nueva fuente de datos', exact: true }), 60000)
}

/** Click a source in the left list by its exact name. */
async function selectSource(name, p = page) {
  const search = p.locator('input[name="source_search"]').first()
  await search.fill(name)
  const item = p.locator('button').filter({ has: p.getByText(name, { exact: true }) }).first()
  await item.waitFor({ state: 'visible', timeout: 30000 })
  // The list re-renders as the filter applies: a click can land on the row being
  // replaced. Click until the detail header names the source.
  const header = p.getByRole('heading', { level: 2, name, exact: true }).first()
  for (let i = 0; i < 4 && !(await header.isVisible().catch(() => false)); i++) {
    await item.click()
    await header.waitFor({ state: 'visible', timeout: 8000 }).catch(() => {})
  }
  await header.waitFor({ state: 'visible', timeout: 15000 })
  await search.fill('')
}

async function chooseFile(trigger, file) {
  const [chooser] = await Promise.all([
    page.waitForEvent('filechooser', { timeout: 30000 }),
    trigger.click(),
  ])
  await chooser.setFiles(path.join(FIX, file))
}

/** One named step. A throw is a FAILED check, never a silent skip. */
async function step(name, fn) {
  try { await fn() } catch (err) {
    check(false, `step "${name}" aborted: ${String(err.message || err).split('\n')[0]}`)
    const shot = path.join(os.tmpdir(), `data_sources_${name.replace(/\W+/g, '_')}.png`)
    await page.screenshot({ path: shot }).catch(() => {})
    console.log(`  (screenshot: ${shot}; url ${page.url()})`)
  }
}

/** Create a SQL connection to the ERP database through the "Base de datos" form. */
async function createSqlSource(name) {
  await openArchivos()
  await btn('Nueva fuente de datos').first().click()
  await btn('Base de datos', false).first().click()
  await page.locator('input[name="name"]').first().fill(name)
  await page.locator('input[name="host"]').first().fill('127.0.0.1')
  await page.locator('input[name="port"]').first().fill(ERP_PORT)
  await page.locator('input[name="database"]').first().fill(ERP_DB)
  await page.locator('input[name="username"]').first().fill('postgres')
  await page.locator('input[name="password"]').first().fill('postgres')
  await btn('Crear conexión').first().click()
  await page.locator('h2', { hasText: name }).first().waitFor({ state: 'visible', timeout: 60000 })
}

/** Type a query, run it, save it. Returns when the save is in the database. */
async function writeAndSaveQuery(sourceName, sql) {
  const editor = page.locator('textarea[name="sql_query"]').first()
  await editor.waitFor({ state: 'visible', timeout: 30000 })
  await editor.fill(sql)
  await btn('Ejecutar').first().click()
  await btn('Guardar consulta').first().click()
  await until(async () => (await one(
    `SELECT saved_query FROM datasets WHERE tenant_id = %(t)s AND name = ${lit(sourceName)}`))?.saved_query === sql,
  { timeout: 20000 })
}

const card = () => page.locator('section').filter({
  has: page.getByText(/^(Mantener las ventas al día|Ventas conectadas a la base de datos)$/) }).first()
const syncOf = (sourceName) => one(
  `SELECT s.*, s.latest_date::text AS latest, s.last_run_at::text AS last_run,
          s.last_changed_at::text AS last_changed, s.last_stats::text AS stats_text
     FROM sales_syncs s JOIN datasets d ON d.id = s.source_id AND d.tenant_id = s.tenant_id
    WHERE s.tenant_id = %(t)s AND d.name = ${lit(sourceName)}`)

/** "Sincronizar ahora" and wait until the run is recorded (last_run_at moves). */
async function syncNow(sourceName) {
  const before = (await syncOf(sourceName))?.last_run
  for (const t of ['Sin cambios', 'Ventas actualizadas']) await gone(page.getByText(t, { exact: true }), 15000)
  await card().getByRole('button', { name: 'Sincronizar ahora', exact: true }).click()
  await until(async () => (await syncOf(sourceName))?.last_run !== before, { timeout: 60000 })
  await gone(card().getByRole('button', { name: 'Sincronizando…', exact: true }), 30000)
}

let exitCode = 1
let viewerBrowser = null
try {
  // ── 0. A company of our own, the customer's database, a viewer ────────────
  const account = await runPy(DB_HELPER, 'make-tenant', `E2E Data Sources ${STAMP}`, `data-sources-${STAMP}@stockai.demo`)
  tenantId = account.tenant_id
  console.log(`(company ${tenantId}, customer database ${ERP_DB})`)
  const erpMade = await runPy(DS_HELPER, 'erp-create', ERP_DB)
  const viewer = await runPy(DS_HELPER, 'make-viewer', tenantId, `data-sources-viewer-${STAMP}@stockai.demo`)
  await login(page, { email: account.email, password: account.password })

  group('setup')
  check(erpMade.sales_rows === 183, 'the customer database holds 183 sales rows (61 days x 3 products)', String(erpMade.sales_rows))
  check(await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`) === 0,
        'DB: the new company has no data sources')

  // ── 1. Upload a file source ───────────────────────────────────────────────
  const V1 = readFile(path.join(FIX, 'tienda_v1.csv'))
  const V2 = readFile(path.join(FIX, 'tienda_v2.csv'))
  await step('upload', async () => {
    group('file upload')
    await openArchivos()
    check(await appears(page.getByText('Ninguna fuente seleccionada')), 'an empty /archivos says "Ninguna fuente seleccionada"')
    await btn('Nueva fuente de datos').first().click()
    await chooseFile(page.getByText('Arrastra y suelta o haz clic para explorar').first(), 'tienda_v1.csv')
    check(await appears(page.getByText('tienda_v1.csv', { exact: true })), 'the staged file shows its name "tienda_v1.csv"')
    await page.locator('#upload-source-name').fill('Tienda Central')
    await page.locator('#upload-source-description').fill('Ventas de la tienda central')
    await btn('Subir archivo').last().click()
    check(await appears(page.locator('h2', { hasText: 'Tienda Central' }), 60000), 'the new source opens as "Tienda Central"')
    const ds = await until(() => datasetByName('Tienda Central'))
    check(ds && ds.row_count === 20 && ds.column_count === 3 && ds.original_filename === 'tienda_v1.csv' &&
          ds.source_type === 'file',
          'DB: the dataset row holds 20 rows, 3 columns, original filename tienda_v1.csv', JSON.stringify(ds))
    check(ds && sha(readFile(ds.file_path)) === sha(V1), 'disk: the stored file is byte-for-byte the uploaded one')
    const descr = await one(`SELECT description FROM datasets WHERE tenant_id = %(t)s AND name = 'Tienda Central'`)
    check(descr?.description === 'Ventas de la tienda central', 'DB: the description was stored', descr?.description)
    const stats = await bodyText()
    check(/FILAS\s*20\b/i.test(stats) || /Filas\s*\n?\s*20\b/.test(stats), 'the stats strip shows 20 rows')
  })

  // ── 2. Preview ────────────────────────────────────────────────────────────
  await step('preview', async () => {
    group('file preview')
    check(await appears(page.getByText(/Mostrando\s*20\s*filas/)), 'the preview says "Mostrando 20 filas"')
    const grid = page.locator('table').first()
    const headers = await grid.locator('th').allInnerTexts()
    check(['fecha', 'sku', 'cantidad'].every(h => headers.some(x => x.trim().toLowerCase() === h)),
          'the preview grid has the columns fecha, sku, cantidad', headers.join('|'))
    const cells = (await grid.locator('td').allInnerTexts()).map(s => s.trim())
    check(cells.filter(c => c === '00123').length === 10, 'the preview shows the code "00123" exactly, 10 times',
          `00123 x${cells.filter(c => c === '00123').length}, 123 x${cells.filter(c => c === '123').length}`)
    check(cells.includes('2026-01-10') || cells.some(c => c.startsWith('2026-01-10')), 'the preview shows the last day 2026-01-10')
  })

  // ── 3. Edit the table and save it as a new source ─────────────────────────
  await step('edit-save-as-new', async () => {
    group('edit table, save as new')
    await btn('Editar columnas y filas').first().click()
    const nameBox = page.locator('input[name="dataset_new_name"]')
    check(await appears(nameBox), 'the editor opens with a name field')
    check(await nameBox.inputValue() === 'Tienda Central (editado)', 'the proposed name is "Tienda Central (editado)"',
          await nameBox.inputValue())
    check(await appears(page.getByText(/^20$/).first()), 'the editor counts 20 rows')
    // Change the first quantity and delete the last row.
    const firstQty = page.locator('input[name="cell-0-cantidad"]')
    check(await firstQty.inputValue() === '5', 'row 1 cantidad starts at 5', await firstQty.inputValue())
    check(await page.locator('input[name="cell-0-sku"]').inputValue() === '00123', 'the editor keeps the code "00123"')
    await firstQty.fill('55')
    await page.getByTitle('Eliminar fila').last().click()
    await btn('Guardar como nuevo').first().click()
    check(await appears(page.getByText('Guardado como un archivo nuevo')), 'the toast says "Guardado como un archivo nuevo"')
    const copy = await until(() => datasetByName('Tienda Central (editado)'))
    check(copy && copy.row_count === 19 && copy.column_count === 3, 'DB: the copy holds 19 rows and 3 columns', JSON.stringify(copy))
    if (copy) {
      const r = csvRows(readFile(copy.file_path))
      check(r[0].join(',') === 'fecha,sku,cantidad', 'disk: the copy keeps the header fecha,sku,cantidad', r[0].join(','))
      check(r.length === 20 && r[1].join(',') === '2026-01-01,00123,55',
            'disk: the copy has 19 data rows and the edited first row 2026-01-01,00123,55', `${r.length - 1} | ${r[1]}`)
      check(!r.some(x => x.join(',') === '2026-01-10,00456,20'), 'disk: the deleted last row 2026-01-10,00456,20 is gone')
    }
    const orig = await datasetByName('Tienda Central')
    check(orig && orig.row_count === 20 && sha(readFile(orig.file_path)) === sha(V1),
          'the original source is untouched (20 rows, same bytes)')
    check(await appears(page.locator('h2', { hasText: 'Tienda Central (editado)' })), 'the copy is opened after saving')
    const listCount = await page.locator('p').filter({ hasText: /^\s*2\s*fuentes\s*$/i }).count()
    check(listCount >= 1, 'the list header now counts "2 fuentes"')
  })

  // ── 4. Replace the whole file ─────────────────────────────────────────────
  await step('replace', async () => {
    group('replace file')
    await selectSource('Tienda Central')
    await btn('Actualizar archivo').first().click()
    await page.getByRole('radio').nth(1).check()
    check(await page.getByRole('radio').nth(1).isChecked(), '"Reemplazar todo" is selected')
    await chooseFile(page.getByText('Arrastra y suelta o haz clic para explorar').first(), 'tienda_v2.csv')
    const ds = await until(async () => {
      const d = await datasetByName('Tienda Central'); return d && d.row_count === 24 ? d : null
    }, { timeout: 30000 })
    check(!!ds, 'DB: the source now holds 24 rows', JSON.stringify(await datasetByName('Tienda Central')))
    if (ds) {
      check(sha(readFile(ds.file_path)) === sha(V2), 'disk: the current file is byte-for-byte tienda_v2.csv')
      check(ds.original_filename === 'tienda_v2.csv', 'DB: original filename is tienda_v2.csv', ds.original_filename)
      const prev = previousVersions(ds.file_path)
      check(prev.length === 1 && sha(prev[0].content) === sha(V1),
            'disk: the replaced file is kept under previous/, byte-for-byte tienda_v1.csv', prev.map(p => p.name).join(','))
    }
    check(await appears(page.getByText(/Mostrando\s*24\s*filas/), 30000) ||
          /24/.test(await bodyText()), 'the screen reflects the 24 rows')
  })

  // ── 5. "Agregar ventas" (append) ──────────────────────────────────────────
  await step('append', async () => {
    group('append sales')
    // A freshly opened source: the mode must default to "Agregar ventas".
    await openArchivos()
    await selectSource('Tienda Central')
    await btn('Actualizar archivo').first().click()
    check(await page.getByRole('radio').first().isChecked(), '"Agregar ventas" is the default mode')
    await chooseFile(page.getByText('Arrastra y suelta o haz clic para explorar').first(), 'tienda_nuevas.csv')
    const note = page.getByText(/^Listo: \d+ filas nuevas/)
    check(await appears(note, 30000), 'the screen reports the append')
    const text = await note.first().innerText().catch(() => '')
    check(text === 'Listo: 3 filas nuevas, 1 actualizadas y 1 productos nuevos. El archivo tiene ahora 27 filas.',
          'the note says 3 new, 1 updated, 1 new product, 27 rows', text)
    const ds = await datasetByName('Tienda Central')
    check(ds && ds.row_count === 27, 'DB: the source holds 27 rows', String(ds?.row_count))
    if (ds) {
      const r = csvRows(readFile(ds.file_path))
      const body = r.slice(1).map(x => x.join(','))
      check(r[0].join(',') === 'fecha,sku,cantidad' && body.length === 27, 'disk: header kept, 27 data rows', String(body.length))
      check(body.includes('2026-01-12,00123,99') && !body.includes('2026-01-12,00123,22'),
            'disk: the existing day 2026-01-12 of 00123 was updated to 99')
      check(body.includes('2026-01-13,00789,3') && body.includes('2026-01-13,00456,7') && body.includes('2026-01-13,00123,6'),
            'disk: the three new rows of 2026-01-13 were added')
      const codes = new Set(r.slice(1).map(x => x[1]))
      check([...codes].sort().join(',') === '00123,00456,00789', 'disk: the codes stay exactly 00123, 00456, 00789',
            [...codes].join(','))
      check(!body.some(l => /\.0\b/.test(l)), 'disk: no quantity was rewritten as "x.0"')
      const prev = previousVersions(ds.file_path)
      check(prev.length === 2 && sha(prev[1].content) === sha(V2),
            'disk: the pre-append file (tienda_v2.csv) is kept under previous/', prev.map(p => p.name).join(','))
    }
  })

  // ── 6. Delete a source nobody uses ────────────────────────────────────────
  await step('delete-unused', async () => {
    group('delete unused source')
    const copy = await datasetByName('Tienda Central (editado)')
    await selectSource('Tienda Central (editado)')
    await page.getByRole('button', { name: 'Eliminar', exact: true }).first().click()
    const dlg = page.getByRole('dialog')
    check(await appears(dlg.getByText('Eliminar "Tienda Central (editado)"?')), 'the confirm dialog names the source')
    await dlg.getByRole('button', { name: 'Confirmar', exact: true }).click()
    check(await until(async () => !(await datasetByName('Tienda Central (editado)')), { timeout: 20000 }),
          'DB: the unused copy is deleted')
    check(copy && !fs.existsSync(copy.file_path), 'disk: its file is gone')
    check(await appears(page.getByText('Ninguna fuente seleccionada')), 'the panel goes back to "Ninguna fuente seleccionada"')
  })

  // ── 7. A session reads a source: deleting it is refused ───────────────────
  await step('delete-in-use', async () => {
    group('delete refused while in use')
    await btn('Nueva fuente de datos').first().click()
    await chooseFile(page.getByText('Arrastra y suelta o haz clic para explorar').first(), 'columnas_raras.csv')
    await page.locator('#upload-source-name').fill('Columnas raras')
    await btn('Subir archivo').last().click()
    const odd = await until(() => datasetByName('Columnas raras'), { timeout: 30000 })
    check(odd && odd.row_count === 30, 'DB: "Columnas raras" uploaded with 30 rows', JSON.stringify(odd))

    // The session is created by the wizard, the way a person would: pick it in /ventas.
    await visit(page, '/ventas'); await closeTour()
    await btn('Usar un archivo ya subido').first().click()
    const row = page.locator('div').filter({ has: page.getByText('columnas_raras.csv', { exact: true }) })
      .filter({ has: page.getByRole('button', { name: 'Usar', exact: true }) }).last()
    check(await appears(row), '/ventas lists "columnas_raras.csv" under "Usar un archivo ya subido"')
    await row.getByRole('button', { name: 'Usar', exact: true }).click()
    const sess = await until(() => one(
      `SELECT id, name, status FROM sessions WHERE tenant_id = %(t)s AND dataset_id = ${lit(odd?.id)}`), { timeout: 60000 })
    check(!!sess, 'DB: picking it created a session that reads it', JSON.stringify(sess))
    await page.waitForTimeout(3000)
    check(await count(`SELECT count(*) AS n FROM jobs WHERE tenant_id = %(t)s`) === 0,
          'DB: no training job was queued (the unknown columns stop on the mapping step)')

    await openArchivos()
    await selectSource('Columnas raras')
    await page.getByRole('button', { name: 'Eliminar', exact: true }).first().click()
    await page.getByRole('dialog').getByRole('button', { name: 'Confirmar', exact: true }).click()
    const refusal = page.getByText(/No se puede eliminar: esta fuente de datos la usan 1 sesiones/)
    check(await appears(refusal, 20000), 'the screen says "No se puede eliminar: esta fuente de datos la usan 1 sesiones"')
    const msg = await refusal.first().innerText().catch(() => '')
    // Read the name now: the wizard renames the run after the data's last date.
    const named = sess && await one(`SELECT name FROM sessions WHERE tenant_id = %(t)s AND id = ${lit(sess.id)}`)
    check(named && msg.includes(`(${named.name})`), 'the refusal names the session', `${msg} | ${named?.name}`)
    const still = await datasetByName('Columnas raras')
    check(!!still && still.row_count === 30, 'DB: the dataset is still there')
    check(still && fs.existsSync(still.file_path) && sha(readFile(still.file_path)) ===
          sha(readFile(path.join(FIX, 'columnas_raras.csv'))), 'disk: its file is still there, unchanged')
  })

  // ── 8. A SQL connection: the card asks for a saved query first ────────────
  const SQL_A = 'SELECT fecha, sku, cantidad FROM ventas'
  await step('sql-source', async () => {
    group('SQL connection')
    await createSqlSource('ERP Ventas A')
    const src = await datasetByName('ERP Ventas A')
    const st = await one(`SELECT connection_status, source_type FROM datasets WHERE tenant_id = %(t)s AND name = 'ERP Ventas A'`)
    check(st?.source_type === 'sql' && st?.connection_status === 'connected', 'DB: the connection is saved and tested as connected', JSON.stringify(st))
    check(await appears(page.getByText('Conectada').first()), 'the screen says "Conectada"')
    check(await appears(card().getByText('Mantener las ventas al día', { exact: true })), 'the card "Mantener las ventas al día" is shown')
    check(await appears(card().getByText(/^Primero guarda la consulta que trae las ventas/)),
          'with no saved query the card asks to save the query first')
    check(await card().getByRole('button', { name: 'Conectar y cargar ventas' }).count() === 0,
          'there is no start button before a query is saved')
    check(await count(`SELECT count(*) AS n FROM sales_syncs WHERE tenant_id = %(t)s`) === 0, 'DB: no sales sync yet')
    void src
  })

  // ── 9. Start the sync with an explicit date column ────────────────────────
  await step('sync-start-explicit', async () => {
    group('sales sync: start, explicit date column')
    await writeAndSaveQuery('ERP Ventas A', SQL_A)
    check(await appears(card().getByRole('button', { name: 'Conectar y cargar ventas' })), 'after saving the query the card offers "Conectar y cargar ventas"')
    const dateSel = card().getByLabel('Columna de fecha')
    const opts = await dateSel.locator('option').allInnerTexts()
    check(opts.join('|') === 'Detectarla sola|fecha|sku|cantidad', 'the date column offers the query result columns', opts.join('|'))
    await dateSel.selectOption('fecha')
    await card().getByLabel('Revisar la base').selectOption({ label: 'Cada 12 horas' })
    await card().getByLabel('Volver a leer').selectOption({ label: 'Últimos 14 días' })
    const datasetsBefore = await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`)
    await card().getByRole('button', { name: 'Conectar y cargar ventas' }).click()
    check(await appears(page.getByText('Ventas conectadas', { exact: true }), 60000), 'the toast says "Ventas conectadas"')
    check(await appears(card().getByText('Ventas conectadas a la base de datos', { exact: true })), 'the card turns into "Ventas conectadas a la base de datos"')
    const s = await until(() => syncOf('ERP Ventas A'))
    check(s && s.date_column === 'fecha' && s.date_filter === 'database' && s.interval_minutes === 720 &&
          s.window_days === 14 && s.enabled === true && s.status === 'ok' && s.latest === '2026-10-31',
          'DB: sync on "fecha", cut by the database, every 720 min, 14 days, newest sale 2026-10-31',
          JSON.stringify(s && { d: s.date_column, f: s.date_filter, i: s.interval_minutes, w: s.window_days, l: s.latest }))
    check(await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`) === datasetsBefore + 1,
          'DB: exactly one new dataset was created')
    const ds = await datasetByName('ERP Ventas A (en vivo)')
    check(ds && ds.id === s?.dataset_id && ds.row_count === 183 && ds.original_filename === 'ERP Ventas A (en vivo).csv' &&
          ds.parent_id === (await datasetByName('ERP Ventas A'))?.id,
          'DB: dataset "ERP Ventas A (en vivo)" holds 183 rows and points at its connection', JSON.stringify(ds))
    if (ds) {
      const r = csvRows(readFile(ds.file_path))
      check(r.length === 184 && r[0].join(',') === 'fecha,sku,cantidad', 'disk: the file has the header and 183 rows', String(r.length - 1))
      check(r.filter(x => x[1] === '00123').length === 61, 'disk: the code "00123" survived the database read (61 rows)')
      check(previousVersions(ds.file_path).length === 0, 'disk: no previous version yet')
    }
    const t = await card().innerText()
    check(/Al día: ventas hasta el 31 oct 2026/.test(t), 'the card says "Al día: ventas hasta el 31 oct 2026"', t.split('\n')[1])
    check(/Filas guardadas\s*183/.test(t), 'the card shows "Filas guardadas 183"')
    check(/La base de datos filtra por fecha \(rápido\)/.test(t), 'the card says the database filters by date')
    check(await appears(page.locator('button').filter({ has: page.getByText('ERP Ventas A (en vivo)', { exact: true }) })),
          'the new dataset appears in the sources list')
  })

  // ── 10. Runs ──────────────────────────────────────────────────────────────
  let liveId = null
  const liveFile = async () => {
    const d = await datasetByName('ERP Ventas A (en vivo)'); liveId = d?.id; return d
  }

  await step('sync-unchanged', async () => {
    group('sales sync: unchanged database')
    const d0 = await liveFile()
    const s0 = await syncOf('ERP Ventas A')
    const h0 = sha(readFile(d0.file_path))
    await syncNow('ERP Ventas A')
    check(await appears(page.getByText('Sin cambios', { exact: true }), 15000), 'the toast says "Sin cambios"')
    const d1 = await liveFile()
    const s1 = await syncOf('ERP Ventas A')
    check(sha(readFile(d1.file_path)) === h0, 'disk: the file is byte-for-byte the same')
    check(previousVersions(d1.file_path).length === 0, 'disk: no new file version under previous/')
    check(d1.updated_at === d0.updated_at && d1.row_count === 183, 'DB: the dataset row was not touched (183 rows)')
    check(s1.last_changed === s0.last_changed && JSON.parse(s1.stats_text).changed === false && s1.status === 'ok',
          'DB: the sync recorded a run with changed=false and kept last_changed_at')
  })

  await step('sync-new-rows', async () => {
    group('sales sync: new sales, two lines of one product on one day')
    await erp(`INSERT INTO ventas (fecha, sku, cantidad) VALUES
               ('2026-11-01','00123',5), ('2026-11-01','00123',7), ('2026-11-01','A-7',4), ('2026-11-01','B-15',9)`)
    const before = await liveFile()
    const h0 = sha(readFile(before.file_path))
    await syncNow('ERP Ventas A')
    check(await appears(page.getByText('Ventas actualizadas', { exact: true }), 15000), 'the toast says "Ventas actualizadas"')
    const d = await liveFile()
    const s = await syncOf('ERP Ventas A')
    check(d.row_count === 187, 'DB: the dataset holds 187 rows (183 + 4)', String(d.row_count))
    check(s.latest === '2026-11-01' && s.status === 'ok', 'DB: the newest sale moved to 2026-11-01', s.latest)
    const r = csvRows(readFile(d.file_path))
    const nov1 = r.filter(x => x[0] === '2026-11-01')
    check(nov1.filter(x => x[1] === '00123').map(x => x[2]).sort().join(',') === '5,7',
          'disk: both lines of 00123 on 2026-11-01 are kept (5 and 7)', nov1.map(x => x.join(' ')).join(' | '))
    check(nov1.length === 4, 'disk: 2026-11-01 has exactly 4 rows', String(nov1.length))
    const prev = previousVersions(d.file_path)
    check(prev.length === 1 && sha(prev[0].content) === h0 && prev[0].name.endsWith('.gz'),
          'disk: the previous file is kept compressed, byte-for-byte', prev.map(p => p.name).join(','))
    check(/Al día: ventas hasta el 1 nov 2026/.test(await card().innerText()), 'the card says "ventas hasta el 1 nov 2026"')
    check(/Filas guardadas\s*187/.test(await card().innerText()), 'the card shows "Filas guardadas 187"')
    const conn = await one(`SELECT row_count FROM datasets WHERE tenant_id = %(t)s AND name = 'ERP Ventas A'`)
    check(conn?.row_count === 187, 'DB: the connection itself counts 187 rows', String(conn?.row_count))
  })

  await step('sync-delete-inside', async () => {
    group('sales sync: a sale cancelled inside the window')
    const del = await erp(`DELETE FROM ventas WHERE fecha = '2026-10-20' AND sku = 'A-7'`)
    check(del.rowcount === 1, 'ERP: one sale deleted on 2026-10-20 (inside the 14-day window)')
    await syncNow('ERP Ventas A')
    check(await appears(page.getByText('Ventas actualizadas', { exact: true }), 15000), 'the toast says "Ventas actualizadas"')
    const d = await liveFile()
    const r = csvRows(readFile(d.file_path))
    check(!r.some(x => x[0] === '2026-10-20' && x[1] === 'A-7'), 'disk: the cancelled sale disappeared')
    check(r.filter(x => x[0] === '2026-10-20').length === 2, 'disk: the other two sales of 2026-10-20 stay')
    check(d.row_count === 186 && r.length - 1 === 186, 'DB and disk: 186 rows', `${d.row_count} / ${r.length - 1}`)
    check(previousVersions(d.file_path).length === 2, 'disk: a second previous version is kept')
  })

  await step('sync-delete-outside', async () => {
    group('sales sync: a sale deleted outside the window')
    const del = await erp(`DELETE FROM ventas WHERE fecha = '2026-10-01' AND sku = 'B-15'`)
    check(del.rowcount === 1, 'ERP: one sale deleted on 2026-10-01 (outside the window)')
    const before = await liveFile()
    const h0 = sha(readFile(before.file_path))
    await syncNow('ERP Ventas A')
    check(await appears(page.getByText('Sin cambios', { exact: true }), 15000), 'the toast says "Sin cambios"')
    const d = await liveFile()
    const r = csvRows(readFile(d.file_path))
    check(r.some(x => x[0] === '2026-10-01' && x[1] === 'B-15'), 'disk: the old sale stays in the history')
    check(sha(readFile(d.file_path)) === h0 && d.row_count === 186, 'disk: the file is unchanged, 186 rows')
    check(previousVersions(d.file_path).length === 2, 'disk: no new version was written')
  })

  await step('sync-window-empties', async () => {
    group('sales sync: a window that empties is refused')
    const del = await erp(`DELETE FROM ventas WHERE fecha >= '2026-10-18'`)
    check(del.rowcount === 45, 'ERP: every sale since 2026-10-18 deleted (45 rows)', String(del.rowcount))
    const before = await liveFile()
    const h0 = sha(readFile(before.file_path))
    await syncNow('ERP Ventas A')
    const t = card()
    check(await appears(t.getByText('La última lectura falló.', { exact: true }), 15000), 'the card says "La última lectura falló."')
    const alertText = await t.getByRole('alert').first().innerText().catch(() => '')
    check(/de 45 a 0 filas desde el 2026-10-18/.test(alertText) && /no se aplicó/.test(alertText),
          'the card explains: 45 to 0 rows since 2026-10-18, not applied', alertText)
    const s = await syncOf('ERP Ventas A')
    check(s.status === 'error' && s.last_error_code === 'sales_sync_window_shrank' && s.enabled === true,
          'DB: status error, sales_sync_window_shrank, still enabled', `${s.status} ${s.last_error_code}`)
    const d = await liveFile()
    check(sha(readFile(d.file_path)) === h0 && d.row_count === 186 && previousVersions(d.file_path).length === 2,
          'disk + DB: the history is untouched (same bytes, 186 rows, no new version)')
    check(await count(`SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s AND action = 'sales_sync.run_failed'`) === 1,
          'DB: the failure was recorded once in the activity log')
  })

  await step('sync-recovers', async () => {
    group('sales sync: the rows come back')
    // Put back exactly what was there (the 41 + 4 rows of the window).
    await erp(`INSERT INTO ventas (fecha, sku, cantidad)
               SELECT d::date, s.sku,
                      ((d::date - DATE '2026-09-01') % 7) + 2 + s.i * 3
                 FROM generate_series(DATE '2026-10-18', DATE '2026-10-31', INTERVAL '1 day') d
                 CROSS JOIN (VALUES ('00123',0),('A-7',1),('B-15',2)) AS s(sku, i)
                WHERE NOT (d::date = DATE '2026-10-20' AND s.sku = 'A-7')`)
    await erp(`INSERT INTO ventas (fecha, sku, cantidad) VALUES
               ('2026-11-01','00123',5), ('2026-11-01','00123',7), ('2026-11-01','A-7',4), ('2026-11-01','B-15',9)`)
    const before = await liveFile()
    const h0 = sha(readFile(before.file_path))
    await syncNow('ERP Ventas A')
    check(await appears(page.getByText('Sin cambios', { exact: true }), 15000), 'restored exactly: the toast says "Sin cambios"')
    const s = await syncOf('ERP Ventas A')
    check(s.status === 'ok' && s.last_error_code === null, 'DB: the sync is ok again, error cleared')
    check(/Al día: ventas hasta el 1 nov 2026/.test(await card().innerText()), 'the card is back to "Al día"')
    check(sha(readFile((await liveFile()).file_path)) === h0, 'disk: the file did not change')
    check(await count(`SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s AND action = 'sales_sync.recovered'`) === 1,
          'DB: the recovery was recorded in the activity log')
  })

  // ── 11. Auto-detected date column ─────────────────────────────────────────
  await step('sync-start-auto', async () => {
    group('sales sync: date column detected')
    await createSqlSource('ERP Ventas B')
    await writeAndSaveQuery('ERP Ventas B', SQL_A)
    const dateSel = card().getByLabel('Columna de fecha')
    check(await dateSel.inputValue() === '', 'the date column is left on "Detectarla sola"')
    await card().getByRole('button', { name: 'Conectar y cargar ventas' }).click()
    check(await appears(card().getByText('Ventas conectadas a la base de datos', { exact: true }), 60000), 'the sync starts')
    const s = await until(() => syncOf('ERP Ventas B'))
    check(s && s.date_column === 'fecha' && s.date_filter === 'local' && s.interval_minutes === 360 && s.window_days === 14,
          'DB: "fecha" detected, cut locally until proven, defaults 360 min / 14 days',
          JSON.stringify(s && [s.date_column, s.date_filter, s.interval_minutes, s.window_days]))
    const ds = await datasetByName('ERP Ventas B (en vivo)')
    check(ds?.row_count === 185, 'DB: "ERP Ventas B (en vivo)" holds the 185 rows the database has now', String(ds?.row_count))
    check(/Se lee todo y se filtra aquí/.test(await card().innerText()), 'the card says it reads everything and filters here')
    await syncNow('ERP Ventas B')
    const s2 = await syncOf('ERP Ventas B')
    check(s2.date_filter === 'database' && s2.status === 'ok', 'DB: after one run the real DATE column earns the database cut', s2.date_filter)
    check(/La base de datos filtra por fecha \(rápido\)/.test(await card().innerText()), 'the card now says the database filters by date')
  })

  // ── 12. A date column nobody can guess ────────────────────────────────────
  await step('sync-start-unknown', async () => {
    group('sales sync: unknown date column is asked for')
    await createSqlSource('ERP Ventas C')
    await page.locator('textarea[name="sql_query"]').first().fill('SELECT fecha AS dia_x, sku AS cod_x, cantidad AS q_x FROM ventas')
    await btn('Guardar consulta').first().click()
    await until(async () => (await one(`SELECT saved_query FROM datasets WHERE tenant_id = %(t)s AND name = 'ERP Ventas C'`))?.saved_query?.includes('dia_x'))
    const datasetsBefore = await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`)
    const dateSel = card().getByLabel('Columna de fecha')
    check((await dateSel.locator('option').allInnerTexts()).join('|') === 'Detectarla sola',
          'without a run the date column offers only "Detectarla sola"')
    await card().getByRole('button', { name: 'Conectar y cargar ventas' }).click()
    const ask = card().getByText('No se reconoce cuál columna es la fecha de cada venta. Elígela en la lista.')
    check(await appears(ask, 60000), 'the card asks: "No se reconoce cuál columna es la fecha de cada venta"')
    const opts = await dateSel.locator('option').allInnerTexts()
    check(opts.join('|') === 'Elige la columna…|dia_x|cod_x|q_x', 'the list now offers the query\'s own columns', opts.join('|'))
    check(await card().getByRole('button', { name: 'Conectar y cargar ventas' }).isDisabled(), 'start stays disabled until a column is picked')
    check(await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`) === datasetsBefore &&
          !(await syncOf('ERP Ventas C')), 'DB: the refusal left no dataset and no sync behind')
    await dateSel.selectOption('dia_x')
    await card().getByRole('button', { name: 'Conectar y cargar ventas' }).click()
    check(await appears(card().getByText('Ventas conectadas a la base de datos', { exact: true }), 60000), 'with dia_x picked the sync starts')
    const s = await until(() => syncOf('ERP Ventas C'))
    check(s?.date_column === 'dia_x' && s?.date_filter === 'database' && s?.latest === '2026-11-01',
          'DB: sync on dia_x, cut by the database, newest 2026-11-01', JSON.stringify(s && [s.date_column, s.date_filter, s.latest]))
    const ds = await datasetByName('ERP Ventas C (en vivo)')
    check(ds?.row_count === 185 && csvRows(readFile(ds.file_path))[0].join(',') === 'dia_x,cod_x,q_x' &&
          csvRows(readFile(ds.file_path)).length === 186,
          'DB + disk: 185 rows with the header dia_x,cod_x,q_x', String(ds?.row_count))
  })

  // ── 13. /ventas offers the synced dataset ─────────────────────────────────
  await step('ventas-picker', async () => {
    group('/ventas lists the synced dataset')
    await visit(page, '/ventas'); await closeTour()
    await btn('Usar un archivo ya subido').first().click()
    const item = page.getByText('ERP Ventas A (en vivo).csv', { exact: true })
    check(await appears(item), '"Usar un archivo ya subido" lists "ERP Ventas A (en vivo).csv"')
    const rowText = await page.locator('div').filter({ has: item }).filter({ has: btn('Usar') }).last().innerText().catch(() => '')
    check(/186 filas/.test(rowText), 'its line says 186 filas', rowText.replace(/\n/g, ' '))
    check(await appears(page.getByText('columnas_raras.csv', { exact: true })) &&
          await appears(page.getByText('tienda_v2.csv', { exact: true })),
          'the uploaded files are listed too')
    check(await page.getByText('ERP Ventas A', { exact: true }).count() === 0, 'the SQL connection itself is not offered as a file')
  })

  // A fourth connection with a saved query and no sync, for the viewer's refusal.
  await step('source-without-sync', async () => {
    group('connection without a sync')
    await createSqlSource('ERP Ventas D')
    await writeAndSaveQuery('ERP Ventas D', SQL_A)
    check(await appears(card().getByRole('button', { name: 'Conectar y cargar ventas' })), 'an analyst is offered the start button')
    check(!(await syncOf('ERP Ventas D')), 'DB: no sync on "ERP Ventas D"')
  })

  // ── 14. A viewer ──────────────────────────────────────────────────────────
  await step('viewer', async () => {
    group('viewer: read-only card, API refuses')
    const v = await newBrowser({ width: 1440, height: 900 })
    viewerBrowser = v.browser
    await v.ctx.addInitScript(quiet, TOURS)
    const vp = v.page
    await login(vp, { email: viewer.email, password: viewer.password })
    await openArchivos(vp)
    await selectSource('ERP Ventas A', vp)
    const vcard = vp.locator('section').filter({ has: vp.getByText('Ventas conectadas a la base de datos', { exact: true }) }).first()
    check(await appears(vcard), 'the viewer sees "Ventas conectadas a la base de datos"')
    check(/Al día: ventas hasta el 1 nov 2026/.test(await vcard.innerText().catch(() => '')), 'the viewer sees the state "Al día"')
    for (const b of ['Sincronizar ahora', 'Pausar', 'Dejar de sincronizar'])
      check(await vcard.getByRole('button', { name: b }).count() === 0, `no "${b}" button for a viewer`)
    check(await vcard.locator('select').count() === 0, 'no interval/window selects for a viewer')
    await selectSource('ERP Ventas D', vp)
    check(await appears(vp.getByText(/^Escribir y ejecutar consultas sobre la base de datos de la empresa es para analistas/)),
          'the viewer is told running queries is for analysts')
    check(await appears(vp.getByText('Un analista o administrador puede activar la sincronización de ventas para esta conexión.')),
          'on a connection without a sync the viewer is told an analyst can turn it on')
    check(await vp.getByRole('button', { name: 'Conectar y cargar ventas' }).count() === 0, 'no start button for a viewer')

    const token = await vp.evaluate(() => localStorage.getItem('fp_access_token'))
    const srcA = await datasetByName('ERP Ventas A')
    const before = await syncOf('ERP Ventas A')
    const call = (method, url, body) => fetch(`${BASE}/api${url}`, {
      method, headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    }).then(r => r.status)
    const runS = await call('POST', `/data-sources/${srcA.id}/sales-sync/run`)
    const patchS = await call('PATCH', `/data-sources/${srcA.id}/sales-sync`, { enabled: false, interval_minutes: 60 })
    const delS = await call('DELETE', `/data-sources/${srcA.id}/sales-sync`)
    check(runS === 403 && patchS === 403 && delS === 403, 'run / change / stop answer 403 to a viewer', `${runS} ${patchS} ${delS}`)
    // A connection without a sync: the viewer cannot start one either.
    const srcD = await datasetByName('ERP Ventas D')
    const nDatasets = await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`)
    const createS = await call('POST', `/data-sources/${srcD.id}/sales-sync`, { date_column: 'fecha' })
    check(createS === 403, 'starting a sync answers 403 to a viewer', String(createS))
    check(!(await syncOf('ERP Ventas D')) &&
          await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`) === nDatasets,
          'DB: no sync and no dataset were created')
    const after = await syncOf('ERP Ventas A')
    check(after.enabled === true && after.interval_minutes === 720 && after.last_run === before.last_run &&
          after.updated_at === before.updated_at,
          'DB: the sync is unchanged (enabled, 720 min, same last run)')
    const getS = await call('GET', `/data-sources/${srcA.id}/sales-sync`)
    check(getS === 200, 'reading the sync is allowed to a viewer', String(getS))
  })

  // ── 15. Change, pause, resume, stop ───────────────────────────────────────
  await step('sync-settings', async () => {
    group('sales sync: change interval and window, pause, resume, stop')
    await openArchivos()
    await selectSource('ERP Ventas A')
    await card().getByLabel('Revisar la base').selectOption({ label: 'Cada hora' })
    check(await until(async () => (await syncOf('ERP Ventas A')).interval_minutes === 60), 'DB: interval is now 60 minutes')
    await card().getByLabel('Volver a leer').selectOption({ label: 'Últimos 30 días' })
    check(await until(async () => (await syncOf('ERP Ventas A')).window_days === 30), 'DB: window is now 30 days')
    await card().getByRole('checkbox').click()
    check(await until(async () => (await syncOf('ERP Ventas A')).reforecast_on_change === false),
          'DB: "Actualizar el pronóstico al llegar ventas" is off')
    await openArchivos()
    await selectSource('ERP Ventas A')
    check(await card().getByLabel('Revisar la base').inputValue() === '60' &&
          await card().getByLabel('Volver a leer').inputValue() === '30' &&
          !(await card().getByRole('checkbox').isChecked()),
          'after a reload the card shows every hour, 30 days, re-forecast off')

    await card().getByRole('button', { name: 'Pausar', exact: true }).click()
    check(await appears(card().getByText('En pausa: no se está leyendo la base de datos.', { exact: true })),
          'the card says "En pausa: no se está leyendo la base de datos."')
    check(await until(async () => (await syncOf('ERP Ventas A')).enabled === false), 'DB: the sync is disabled')
    check(await card().getByRole('button', { name: 'Sincronizar ahora' }).count() === 0, 'paused: no "Sincronizar ahora"')
    check(!/Próxima lectura/.test(await card().innerText()), 'paused: no "Próxima lectura" line')
    await card().getByRole('button', { name: 'Reanudar', exact: true }).click()
    check(await until(async () => (await syncOf('ERP Ventas A')).enabled === true), 'DB: resumed, enabled again')
    check(await appears(card().getByText(/^Al día: ventas hasta el 1 nov 2026$/)), 'the card says "Al día" again')

    const live = await datasetByName('ERP Ventas A (en vivo)')
    await card().getByRole('button', { name: 'Dejar de sincronizar', exact: true }).click()
    const dlg = page.getByRole('dialog')
    check(await appears(dlg.getByText('¿Dejar de sincronizar estas ventas?')), 'the stop asks "¿Dejar de sincronizar estas ventas?"')
    await dlg.getByRole('button', { name: 'Dejar de sincronizar', exact: true }).click()
    check(await until(async () => !(await syncOf('ERP Ventas A'))), 'DB: the sync row is gone')
    const still = await datasetByName('ERP Ventas A (en vivo)')
    check(still && still.id === live.id && still.row_count === 186 && fs.existsSync(still.file_path) &&
          sha(readFile(still.file_path)) === sha(readFile(live.file_path)),
          'DB + disk: the dataset stays, 186 rows, same file')
    check(await appears(card().getByRole('button', { name: 'Conectar y cargar ventas' })),
          'the card offers to start again')
  })

  // ── 16. /sincronizacion: stock read from the customer's database ──────────
  /** The control under a <Field label="..."> (those labels carry no htmlFor). */
  const fieldControl = (label, scope = page) => scope.locator('label').filter({ hasText: new RegExp(`^${label}$`) })
    .first().locator('xpath=..').locator('input, select, textarea').first()

  await step('stock-sync', async () => {
    group('/sincronizacion: stock sync from the database')
    await visit(page, '/sincronizacion'); await closeTour()
    check(await appears(page.getByText(/^Todavía no hay sincronizaciones/)), 'no stock syncs yet')
    await btn('Nueva sincronización').click()
    await fieldControl('Nombre').fill('Existencias ERP')
    await fieldControl('Base de datos').selectOption({ label: 'ERP Ventas A · postgresql' })
    const table = fieldControl('Tabla o vista')
    await table.waitFor({ state: 'visible', timeout: 60000 })
    await table.selectOption('public|existencias')
    const skuCol = page.getByLabel('Código (SKU) — Columna')
    const stockCol = page.getByLabel('Existencia — Columna')
    await until(async () => (await stockCol.inputValue().catch(() => '')) !== '', { timeout: 20000 })
    check(await skuCol.inputValue() === 'sku' && await stockCol.inputValue() === 'existencia',
          'the mapping proposes sku -> Código and existencia -> Existencia',
          `${await skuCol.inputValue()} / ${await stockCol.inputValue()}`)
    // A brand-new company has no warehouse yet: the first preview says so, and
    // the person allows the one the database names.
    await btn('Vista previa (sin escribir)').click()
    const unknownWh = page.getByText(/^Bodegas que no existen en StockAI: principal./)
    check(await appears(unknownWh, 30000), 'a first preview names the unknown warehouse "principal"')
    await page.getByRole('checkbox', { name: /Crear bodegas nuevas si la fuente las nombra/ }).check()
    await btn('Vista previa (sin escribir)').click()
    check(await appears(page.getByText('Bodegas que se crearían: principal'), 30000), 'the new preview says it would create the warehouse "principal"')
    check(await appears(page.getByText('Filas de muestra leídas: 3.', { exact: false }), 30000), 'the preview read 3 sample rows')
    const dryText = await page.locator('h2', { hasText: /^Vista previa$/ }).locator('xpath=..').innerText().catch(() => '')
    check(/Se crearían\s*3/.test(dryText) && /Rechazadas\s*0/.test(dryText), 'the preview would create 3 and reject 0', dryText.replace(/\n/g, ' ').slice(0, 160))
    check(await count(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s`) === 0 &&
          await count(`SELECT count(*) AS n FROM inventory_sync_profiles WHERE tenant_id = %(t)s`) === 0,
          'DB: the preview wrote nothing (no stock, no profile)')
    await btn('Guardar y ver vista previa').click()
    const prof = await until(() => one(`SELECT id, name, source_object, enabled, data_source_id FROM inventory_sync_profiles
                                         WHERE tenant_id = %(t)s`), { timeout: 30000 })
    const srcA = await datasetByName('ERP Ventas A')
    check(prof && prof.name === 'Existencias ERP' && prof.source_object === 'existencias' && prof.data_source_id === srcA?.id,
          'DB: profile "Existencias ERP" reads existencias from ERP Ventas A', JSON.stringify(prof))
    check(await appears(btn('Encender'), 30000), 'the saved profile offers "Encender"')
    check(await appears(page.getByText('Se crearían'), 30000), 'saving shows the preview of the saved configuration')
    const hashes = await until(() => one(`SELECT config_hash, dry_run_hash FROM inventory_sync_profiles
                                            WHERE tenant_id = %(t)s AND dry_run_hash IS NOT NULL`), { timeout: 20000 })
    check(hashes && hashes.config_hash === hashes.dry_run_hash, 'DB: the saved configuration counts as previewed (dry_run_hash = config_hash)')
    await page.waitForTimeout(1500)
    // PRODUCT CHECK: with that preview on screen, "Encender" must be usable.
    check(await btn('Encender').isEnabled(), '"Encender" is enabled right after "Guardar y ver vista previa"')
    if (!(await btn('Encender').isEnabled())) {
      // The workaround a person finds: preview again from the detail card.
      await btn('Vista previa (sin escribir)').click()
      await until(() => btn('Encender').isEnabled(), { timeout: 20000 })
    }
    await btn('Encender').click()
    check(await until(async () => (await one(`SELECT enabled FROM inventory_sync_profiles WHERE tenant_id = %(t)s`))?.enabled === true),
          'DB: the profile is on')
    await btn('Sincronizar ahora').click()
    const run = await until(async () => {
      const r = await one(`SELECT status, rows_read, created, rejected FROM inventory_sync_runs
                            WHERE tenant_id = %(t)s ORDER BY started_at DESC LIMIT 1`)
      return r && r.status !== 'running' ? r : null
    }, { timeout: 90000 })
    check(run && run.status === 'success' && run.rows_read === 3 && run.created === 3 && run.rejected === 0,
          'DB: the run succeeded: 3 read, 3 created, 0 rejected', JSON.stringify(run))
    const stock = await rows(`SELECT sku, current_stock::float AS q FROM inventory_stock WHERE tenant_id = %(t)s ORDER BY sku`)
    check(stock.map(r => `${r.sku}=${r.q}`).join(',') === '00123=40,A-7=12,B-15=0',
          'DB: stock is exactly 00123=40, A-7=12, B-15=0', stock.map(r => `${r.sku}=${r.q}`).join(','))
    check(await appears(page.getByText('Bien', { exact: true }), 30000), 'the history shows the run as "Bien"')
  })

  // ── 17. /sincronizacion: a file published at a link feeds a dataset ───────
  await step('file-drop', async () => {
    group('/sincronizacion: file drop from a link')
    const http = await import('node:http')
    const body = readFile(path.join(FIX, 'tienda_enlace.csv'))
    let hits = 0
    const server = http.createServer((req, res) => {
      hits += 1
      res.writeHead(200, { 'Content-Type': 'text/csv', 'Content-Length': body.length }); res.end(body)
    })
    await new Promise(r => server.listen(0, '127.0.0.1', r))
    const url = `http://127.0.0.1:${server.address().port}/tienda_enlace.csv`
    try {
      const target = await datasetByName('Tienda Central')
      await visit(page, '/sincronizacion'); await closeTour()
      await btn('Agregar carpeta').click()
      const panel = page.locator('h2', { hasText: 'Carpetas de archivos (SFTP y S3)' }).locator('xpath=../..')
      await fieldControl('Nombre', panel).fill('Enlace tienda')
      await fieldControl('Tipo', panel).selectOption('url')
      await fieldControl('Enlace del archivo', panel).fill(url)
      await fieldControl('Datos que reemplaza', panel).selectOption({ label: 'Tienda Central' })
      await fieldControl('Cada archivo trae', panel).selectOption('partial')
      await panel.getByRole('button', { name: 'Guardar', exact: true }).click()
      check(await appears(page.getByText(/^Carpeta agregada\./)), 'the panel says "Carpeta agregada."')
      const src = await until(() => one(`SELECT id, kind, target_dataset_id, file_mode, status FROM file_drop_sources WHERE tenant_id = %(t)s`))
      check(src && src.kind === 'url' && src.target_dataset_id === target.id && src.file_mode === 'partial',
            'DB: a link source feeding "Tienda Central", adding rows', JSON.stringify(src))
      const applied = async () => (await one(`SELECT status, rows_count FROM file_drop_files WHERE tenant_id = %(t)s`))
      for (let i = 0; i < 3 && (await applied())?.status !== 'applied'; i++) {
        await panel.getByRole('button', { name: 'Revisar ahora', exact: true }).click()
        await appears(page.getByText(/^Revisión lista:/), 30000)
        await page.waitForTimeout(500)
      }
      const f = await applied()
      check(f?.status === 'applied', 'DB: the linked file was applied (two looks agree)', JSON.stringify(f))
      check(hits >= 2, 'the link was really fetched (twice: unchanged size means finished)', String(hits))
      const ds = await datasetByName('Tienda Central')
      check(ds.row_count === 29, 'DB: "Tienda Central" grew from 27 to 29 rows', String(ds.row_count))
      const r = csvRows(readFile(ds.file_path)).slice(1).map(x => x.join(','))
      check(r.includes('2026-01-14,00123,8') && r.includes('2026-01-14,00456,9') && !r.some(l => l.split(',')[1] === '123'),
            'disk: the two rows of 2026-01-14 were added with their codes intact')
      check(await appears(page.getByText('Aplicado', { exact: true })), 'the recent-files list shows "Aplicado"')
      // Delete the source: the data it loaded stays.
      await panel.getByRole('button', { name: 'Eliminar', exact: true }).click()
      await page.getByRole('dialog').getByRole('button', { name: 'Confirmar', exact: true }).click()
      check(await until(async () => await count(`SELECT count(*) AS n FROM file_drop_sources WHERE tenant_id = %(t)s`) === 0),
            'DB: the link source is deleted')
      check((await datasetByName('Tienda Central')).row_count === 29, 'DB: the data it loaded stays (29 rows)')
    } finally {
      server.close()
    }
  })
} catch (err) {
  check(false, `the walk aborted: ${String(err.message || err).split('\n')[0]}`)
}

group('browser health')
check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.slice(0, 3).join(' | '))
check(serverErrors.length === 0, 'no 5xx responses', [...new Set(serverErrors)].slice(0, 5).join(' | '))

exitCode = report()
await browser.close()
if (viewerBrowser) await viewerBrowser.close().catch(() => {})
if (KEEP) {
  console.log(`(kept company ${tenantId} and database ${ERP_DB})`)
} else {
  if (tenantId) await runPy(DS_HELPER, 'erase-tenant', tenantId).then(
    () => console.log(`(erased company ${tenantId})`), e => console.log(`(erase failed: ${String(e).slice(0, 200)})`))
  await runPy(DS_HELPER, 'erp-drop', ERP_DB).then(
    () => console.log(`(dropped ${ERP_DB})`), e => console.log(`(drop failed: ${String(e).slice(0, 200)})`))
}
process.exit(exitCode)
