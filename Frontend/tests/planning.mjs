/**
 * Planning around the forecast, driven like a user and checked in the database.
 *
 * Area: /historial + /pronosticos (the sessions: rename, archive, restore — a
 * session is never erased), /escenarios (what-if), /plan-de-demanda (frozen plan
 * versions, sign-off, manual adjustments flowing into them), /precision
 * (forecast vs reality), /automatizacion (retrain schedules: create, change cron
 * and mode, disable, delete, run history) and /reportes-programados and
 * /consenso (written when the Rust API served them and a plain checkout answered
 * 404; Python serves both now, see the stale-expectation note in section 7).
 *
 * Every action is asserted twice: what the screen shows AND the exact row in
 * the database. Every mutating action also gets its permission pair: a viewer
 * of the same company does not see the control, a forced API call answers 403,
 * and the database is unchanged.
 *
 * The data is `fixtures/planning/` — six products of the seeded "Montecielo"
 * kit (fixtures/from_zero), 551 days each — so one real training takes a few
 * minutes. It is trained once, at the start, and reused by every section.
 *
 * Run:    node tests/planning.mjs            (from Frontend/)
 * Needs:  the app on :5000, a backend with the worker ON, and the LOCAL database
 *         (DATABASE_URL, default postgresql://postgres:postgres@localhost:5545/forecasting).
 * Resume: PLANNING_RESUME=1 reuses the company written to $TMP/planning_last.json
 *         and skips the upload + training.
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
const FIXTURES = path.join(HERE, 'fixtures', 'planning')
const STATE_FILE = path.join(os.tmpdir(), 'planning_last.json')
const RESUME = process.env.PLANNING_RESUME === '1'
const ONLY = (process.env.PLANNING_ONLY || '').split(',').filter(Boolean)
const TRAIN_TIMEOUT_MS = Number(process.env.PLANNING_TRAIN_MS || 30 * 60 * 1000)
process.env.DATABASE_URL ||= 'postgresql://postgres:postgres@localhost:5545/forecasting'

const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const { group, check, report } = createReporter()

// ── Database ─────────────────────────────────────────────────────────────────

async function py(...args) {
  const { stdout } = await execFileAsync(PYTHON, [DB_HELPER, ...args], { cwd: REPO, maxBuffer: 16 << 20 })
  return JSON.parse(stdout)
}

let tenantId = ''
const sql = (statement) => py('select', tenantId, statement)
const one = async (statement) => (await sql(statement))[0] ?? null
const count = async (statement) => Number((await one(statement)).n)

/** A second login in the same company: same backend service the admin's
 *  "Agregar usuario" dialog calls, minus the e-mail round trip (a viewer whose
 *  setup link we cannot receive). Prints {email, password}. */
async function makeViewer(email) {
  const code = `
import json, os, secrets, sys
sys.path.insert(0, sys.argv[1])
os.environ.setdefault("SECRET_KEY", "e2e-db-helper-placeholder-not-used-for-tokens")
os.environ.setdefault("FRONTEND_URL", "http://localhost:5000")
from backend.db.connection import execute, init_pool
init_pool(os.environ["DATABASE_URL"])
from backend.users import service as user_svc
from backend.users.terms import TERMS_VERSION
pw = secrets.token_urlsafe(24)
u = user_svc.create_user(tenant_id=sys.argv[2], email=sys.argv[3], password=pw, role="viewer",
                         full_name="E2E Viewer", terms_version=TERMS_VERSION)
execute("UPDATE users SET email_verified = TRUE WHERE id = %s", (u["id"],))
print(json.dumps({"email": sys.argv[3], "password": pw, "id": u["id"]}))`
  const { stdout } = await execFileAsync(PYTHON, ['-c', code, REPO, tenantId, email], { cwd: REPO })
  return JSON.parse(stdout.trim().split('\n').pop())
}

async function until(read, { timeout = 30000, every = 1000 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}

/** Poll a statement's first row until `pred(row)` holds; returns the last row. */
async function rowSettles(statement, pred, timeout = 30000) {
  let last = null
  await until(async () => pred(last = await one(statement)), { timeout })
  return last
}

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3']

const { browser, ctx, page } = await newBrowser({ width: 1440, height: 900 })
await ctx.addInitScript((tours) => {
  localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
  localStorage.setItem('stockai_storage_notice',
    JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
}, TOURS)

const serverErrors = []
const pageErrors = []
page.on('pageerror', e => pageErrors.push(String(e).slice(0, 160)))
page.on('response', r => {
  if (r.status() >= 500) serverErrors.push(`${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`)
})

const btn = (name, exact = false) => page.getByRole('button', { name, exact })
const visible = (loc) => loc.filter({ visible: true })
const bodyText = () => page.evaluate(() => document.body.innerText || '')
const contentText = () => page.evaluate(() => (document.querySelector('.page-content') || document.body).innerText || '')

async function closeTour() {
  for (const name of ['Cerrar tutorial', 'Entendido']) {
    const b = page.getByRole('button', { name, exact: true })
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}

async function go(route, settle = 2500) {
  await visit(page, route, { settle })
  await closeTour()
}

/** Poll the page text (non-breaking spaces read as spaces) for a substring. */
async function textAppears(needle, timeout = 20000, on = page) {
  const norm = (x) => x.replace(/[  ]/g, ' ')
  return !!await until(async () => norm(await on.evaluate(() => document.body.innerText || '')).includes(norm(needle)),
                       { timeout, every: 500 })
}

async function appears(loc, timeout = 30000) {
  return loc.first().waitFor({ state: 'visible', timeout }).then(() => true).catch(() => false)
}

async function chooseFile(trigger, file) {
  const [chooser] = await Promise.all([
    page.waitForEvent('filechooser', { timeout: 30000 }),
    trigger.click(),
  ])
  await chooser.setFiles(path.join(FIXTURES, file))
}

/** Call the API with whoever is signed in in this page (token from localStorage). */
async function api(method, route, body, on = page) {
  let r = await rawApi(method, route, body, on)
  if (r.status === 401) {
    // The access token lives 15 minutes and this walk is longer: let the app
    // renew it the way it does for a person (on its next load), then retry once.
    await on.reload({ waitUntil: 'domcontentloaded' }).catch(() => {})
    await on.waitForTimeout(5000)
    r = await rawApi(method, route, body, on)
  }
  return r
}

async function rawApi(method, route, body, on) {
  return on.evaluate(async ([method, route, body]) => {
    const r = await fetch(`/api${route}`, {
      method,
      headers: { 'Content-Type': 'application/json',
                 Authorization: `Bearer ${localStorage.getItem('fp_access_token')}` },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    let json = null
    try { json = await r.json() } catch { /* 204 */ }
    return { status: r.status, json }
  }, [method, route, body])
}

/** Click the confirm dialog's action button (the app's ConfirmDialog, not window.confirm). */
async function confirmDialog(label) {
  const dlg = page.getByRole('dialog').or(page.getByRole('alertdialog'))
  await dlg.first().waitFor({ state: 'visible', timeout: 15000 })
  await dlg.first().getByRole('button', { name: label, exact: true }).click()
}

const SECTION = (name) => ONLY.length === 0 || ONLY.includes(name)

// ── Run ──────────────────────────────────────────────────────────────────────

let account, viewer
const S = {}            // session ids: daily, weekly
let vctx = null, vpage = null, setupOk = false

let exitCode = 1
try {
  if (RESUME) {
    ({ account, viewer } = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8')))
    tenantId = account.tenant_id
    console.log(`(resuming company ${tenantId})`)
  } else {
    const stamp = Date.now()
    account = await py('make-tenant', `E2E Planning ${stamp}`, `planning-${stamp}@stockai.demo`)
    tenantId = account.tenant_id
    viewer = await makeViewer(`planning-viewer-${stamp}@stockai.demo`)
    fs.writeFileSync(STATE_FILE, JSON.stringify({ account, viewer }))
  }
  await login(page, { email: account.email, password: account.password })

  // ── 0. One trained forecast for everything below ──────────────────────────
  if (!RESUME) {
    group('setup: sales, inventory, training')
    check(await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s`) === 0,
          'DB: the new company starts with no sessions')
    check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s AND role = 'viewer'`) === 1,
          'DB: the company has exactly one viewer besides its admin')
    await go('/ventas')
    await chooseFile(page.getByText('Arrastra tu archivo aquí').first(), 'ventas_6.csv')
    const looksGood = btn('Esto se ve bien, continuar')
    check(await appears(looksGood, 120000), 'the column-mapping step appears')
    check(/Leímos 6 productos, 551 días/.test(await bodyText()), 'the file is read as 6 products over 551 days')
    await looksGood.first().click()
    check(await appears(page.getByText('Mientras entrena: sube tu inventario'), 120000),
          'training starts and the screen asks for the inventory meanwhile')
    await chooseFile(btn('Elegir archivo'), 'inventario_6.csv')
    const confirmStock = btn(/^Importar \(\d+\)$/)
    check(await appears(confirmStock, 60000), 'the inventory preview offers "Importar (n)"')
    check(/\(6\)/.test(await visible(confirmStock).first().innerText().catch(() => '')),
          'the inventory preview counts 6 rows')
    await confirmStock.first().click()
    check(await appears(page.getByText('Inventario cargado'), 60000), 'the screen confirms "Inventario cargado"')
    check((await rowSettles(`SELECT count(*) AS n FROM inventory_stock WHERE tenant_id = %(t)s`,
                            r => Number(r.n) === 6)).n == 6, 'DB: 6 inventory rows saved')

    const t0 = Date.now()
    const done = await until(async () => {
      const rows = await sql(`SELECT status, granularity FROM sessions WHERE tenant_id = %(t)s AND NOT is_backtest`)
      if (rows.some(r => r.status === 'FAILED')) throw new Error('a training session FAILED')
      return rows.length >= 2 && rows.every(r => r.status === 'COMPLETED')
    }, { timeout: TRAIN_TIMEOUT_MS, every: 10000 })
    console.log(`  training took ${Math.round((Date.now() - t0) / 1000)} s`)
    check(done, 'DB: the daily and the weekly sessions both reach COMPLETED')
  }
  for (const r of await sql(`SELECT id, granularity FROM sessions WHERE tenant_id = %(t)s
                              AND NOT is_backtest AND NOT is_reforecast AND status = 'COMPLETED'
                              ORDER BY created_at`)) {
    S[r.granularity] ||= r.id
  }
  if (!S.daily || !S.weekly) throw new Error(`expected a daily and a weekly session, got ${JSON.stringify(S)}`)
  console.log(`  sessions: ${JSON.stringify(S)}`)

  // The viewer gets a browser of their own, signed in the same way.
  vctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  await vctx.addInitScript((tours) => {
    localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    localStorage.setItem('stockai_storage_notice',
      JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
  }, TOURS)
  vpage = await vctx.newPage()
  vpage.on('pageerror', e => pageErrors.push(`viewer: ${String(e).slice(0, 160)}`))
  await login(vpage, { email: viewer.email, password: viewer.password })
  setupOk = true
} catch (err) {
  check(false, `setup aborted: ${String(err.message || err).split('\n')[0]}`)
  await page.screenshot({ path: path.join(os.tmpdir(), 'planning_fail_setup.png') }).catch(() => {})
}

/** Each section runs on its own: a throw is a FAIL for that section, and the
 *  next one still runs (it re-reads what it needs from the database). */
async function section(name, fn) {
  if (!SECTION(name)) return
  if (!setupOk) { group(name); check(false, 'not run: the setup failed'); return }
  group(name)
  try {
    await fn()
  } catch (err) {
    check(false, `section aborted: ${String(err.message || err).split('\n')[0]}`)
    const shot = path.join(os.tmpdir(), `planning_fail_${name}.png`)
    await page.screenshot({ path: shot, fullPage: true }).catch(() => {})
    console.log(`  (screenshot: ${shot}; url ${page.url()})`)
  }
}

// ── 1. Sessions list: rename, and what a viewer may do ─────────────────────
await section('sessions-rename', async () => {
  const before = await one(`SELECT name, updated_at FROM sessions WHERE tenant_id = %(t)s AND id = '${S.daily}'`)
  const newName = `Diaria E2E ${Date.now() % 100000}`
  await go('/historial')
  const row = page.locator('tbody tr', { has: page.getByText(before.name, { exact: true }) })
  check(await appears(row, 30000), 'the daily session is listed under its current name', before.name)
  await row.first().getByRole('button', { name: 'Renombrar', exact: true }).click()
  const input = page.getByRole('textbox', { name: 'Renombrar', exact: true })
  check(await appears(input, 10000), 'clicking the pencil opens an inline name editor')
  await input.fill(newName)
  await input.press('Enter')
  const after = await rowSettles(`SELECT name FROM sessions WHERE tenant_id = %(t)s AND id = '${S.daily}'`,
                                 r => r.name === newName)
  check(after.name === newName, 'DB: the session name is the one typed', after.name)
  check(await appears(page.locator('tbody tr', { has: page.getByText(newName, { exact: true }) }), 15000),
        'the list shows the new name without a reload')
  await go('/historial')
  check(await appears(page.locator('tbody tr', { has: page.getByText(newName, { exact: true }) }), 20000),
        'the new name survives a reload')
  check(await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s AND id = '${S.weekly}'
                     AND name = 'Ventas al 2 nov 2026 · Semana'`) === 1,
        'DB: the other session kept its name')

  // A cancelled edit writes nothing.
  const row2 = page.locator('tbody tr', { has: page.getByText(newName, { exact: true }) })
  await row2.first().getByRole('button', { name: 'Renombrar', exact: true }).click()
  await page.getByRole('textbox', { name: 'Renombrar', exact: true }).fill('No debe guardarse')
  await page.getByRole('textbox', { name: 'Renombrar', exact: true }).press('Escape')
  await page.waitForTimeout(1500)
  check((await one(`SELECT name FROM sessions WHERE tenant_id = %(t)s AND id = '${S.daily}'`)).name === newName,
        'DB: Escape in the editor leaves the name untouched')

  // Viewer: no pencil, no archive; forcing the API is refused and changes nothing.
  await visit(vpage, '/historial', { settle: 2500 })
  const vrow = vpage.locator('tbody tr', { has: vpage.getByText(newName, { exact: true }) })
  check(await appears(vrow, 30000), 'viewer: the sessions list is readable')
  check(await vrow.first().getByRole('button', { name: 'Renombrar', exact: true }).count() === 0,
        'viewer: no rename button')
  check(await vrow.first().getByRole('button', { name: 'Archivar', exact: true }).count() === 0,
        'viewer: no archive button')
  const vPatch = await api('PATCH', `/sessions/${S.daily}`, { name: 'Viewer was here' }, vpage)
  check(vPatch.status === 403, 'viewer: a forced PATCH /sessions/{id} answers 403', String(vPatch.status))
  const vDel = await api('DELETE', `/sessions/${S.daily}`, undefined, vpage)
  check(vDel.status === 403, 'viewer: a forced archive (DELETE /sessions/{id}) answers 403', String(vDel.status))
  const still = await one(`SELECT name, archived_at FROM sessions WHERE tenant_id = %(t)s AND id = '${S.daily}'`)
  check(still.name === newName && still.archived_at === null,
        'DB: after the viewer tried, the name and the archive state are unchanged', JSON.stringify(still))
})

// ── 2. Scenarios ────────────────────────────────────────────────────────────
const nf0 = (n) => new Intl.NumberFormat('es', { maximumFractionDigits: 0, useGrouping: 'always' }).format(n)
const nf1 = (n) => new Intl.NumberFormat('es', { maximumFractionDigits: 1 }).format(n)

/** Click something that triggers a scenario preview/run and return its JSON. */
async function scenarioCall(trigger, urlPart) {
  const [resp] = await Promise.all([
    page.waitForResponse(r => r.url().includes(urlPart) && r.request().method() === 'POST', { timeout: 120000 }),
    trigger(),
  ])
  return { status: resp.status(), body: (await resp.json().catch(() => ({}))).data }
}

await section('scenarios', async () => {
  await go('/escenarios')
  const sel = page.locator('#scenario-session')
  check(await appears(sel, 30000), 'the session picker is there')
  const active = (await api('GET', '/planning')).json.data.active_session_id
  check(await sel.inputValue() === active, 'the picker opens on the session planning uses',
        `${await sel.inputValue()} vs ${active}`)
  const sid = await sel.inputValue()

  // Preset "Demanda +40%".
  const { status, body: res } = await scenarioCall(() => btn('Demanda +40%', true).first().click(), '/scenarios/preview')
  check(status === 200 && res, 'the preset runs a preview (200)', String(status))
  check(await appears(page.getByText('Plan actual vs escenario'), 60000), 'the result panel appears')
  check(res.rules.length === 1 && res.rules[0].type === 'demand_multiplier' && res.rules[0].multiplier === 1.4,
        'the preview ran exactly one rule: demand x1.4', JSON.stringify(res.rules))
  check(res.applied.series_adjusted === 6, 'all 6 products were adjusted', String(res.applied.series_adjusted))
  check(res.base.skus_evaluated === 6, 'the base plan evaluated the 6 products with stock', String(res.base.skus_evaluated))
  const text = await contentText()
  check(text.includes('6 series ajustadas'), 'the screen says "6 series ajustadas"')
  // The base must be the plan with no rule at all, recomputed independently.
  const baseOnly = await api('POST', `/sessions/${sid}/scenarios/preview`, { rules: [] })
  check(JSON.stringify(baseOnly.json.data.base) === JSON.stringify(res.base),
        'the "Plan actual" side equals a run with no rules', JSON.stringify(baseOnly.json.data.base))
  check(JSON.stringify(baseOnly.json.data.scenario) === JSON.stringify(baseOnly.json.data.base),
        'with no rules, scenario == base (nothing invented)')
  check(res.scenario.total_units_to_order > res.base.total_units_to_order,
        'selling 40% more means more units to order', `${res.base.total_units_to_order} -> ${res.scenario.total_units_to_order}`)
  const units = `Plan actual: ${nf0(res.base.total_units_to_order)}`
  check(text.includes(units) && text.includes(`+${nf0(res.scenario.total_units_to_order - res.base.total_units_to_order)}`),
        'the "Unidades a pedir" tile shows the base and the exact difference', units)
  // Both sides are stored to 4 decimals, so "exactly" means within that rounding.
  const ratiosOk = res.changes.length === 6 && res.changes.every(c =>
    c.base_daily_demand > 0 && Math.abs(c.scenario_daily_demand - c.base_daily_demand * 1.4) <= 2e-4)
  check(ratiosOk, 'every changed product: scenario daily demand is exactly 1.4x the base',
        res.changes.map(c => `${c.sku}:${c.base_daily_demand}->${c.scenario_daily_demand}`).join(' '))
  if (res.changes[0]) {
    const c = res.changes[0]
    check(text.includes(`${nf1(c.base_daily_demand)} → ${nf1(c.scenario_daily_demand)}`),
          `the changes table shows ${c.sku}'s daily demand base → scenario`,
          `${nf1(c.base_daily_demand)} → ${nf1(c.scenario_daily_demand)}`)
  }

  // Save it under a name.
  const nScen = await count(`SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s`)
  const name1 = `Demanda alta E2E ${Date.now() % 100000}`
  await page.getByRole('textbox', { name: 'Guardar escenario', exact: true }).fill(name1)
  await btn('Guardar', true).first().click()
  const saved = await rowSettles(`SELECT id, session_id, rules, created_by FROM scenarios
                                   WHERE tenant_id = %(t)s AND name = '${name1}'`, r => !!r)
  check(!!saved, 'DB: the scenario row exists under the typed name')
  check(saved && saved.session_id === sid, 'DB: it belongs to the session that was simulated')
  check(saved && JSON.stringify(saved.rules) === JSON.stringify([{ type: 'demand_multiplier', multiplier: 1.4 }]),
        'DB: its rules are exactly [demand x1.4]', JSON.stringify(saved?.rules))
  check(await count(`SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s`) === nScen + 1,
        'DB: exactly one scenario row was added')
  check(await appears(page.getByText('Escenario guardado'), 15000), 'a toast confirms "Escenario guardado"')
  const savedCard = page.locator('[data-tour="sc.saved"]')
  check(await appears(savedCard.getByText(name1, { exact: true }), 15000), 'it is listed under "Escenarios guardados"')

  // A second, hand-built rule: a 7-day supplier delay on one product.
  await page.getByRole('combobox', { name: 'Tipo de regla' }).first().selectOption({ label: 'Atraso de proveedor' })
  await page.waitForTimeout(500)
  const ruleBox = page.locator('[data-tour="sc.rule"]')
  const ruleInputs = ruleBox.locator('input[type="number"]')
  await ruleInputs.first().fill('9')
  const { body: delay } = await scenarioCall(() => btn(/^(Simular|Volver a simular)$/).first().click(), '/scenarios/preview')
  check(delay && delay.rules.length === 1 && delay.rules[0].type === 'supplier_delay' && delay.rules[0].extra_days === 9,
        'the hand-built rule ran as supplier_delay +9 days', JSON.stringify(delay?.rules))
  check(delay && delay.changes.every(c => c.scenario_lead_time_days === c.base_lead_time_days + 9),
        'every changed product: lead time is the base + 9 days',
        (delay?.changes || []).map(c => `${c.sku}:${c.base_lead_time_days}->${c.scenario_lead_time_days}`).join(' '))
  // Demand is averaged over the lead-time window, so it may move a little; what
  // a longer wait can never do is make the buyer order LESS.
  check(delay && delay.changes.length > 0 && delay.changes.every(c => c.scenario_qty >= c.base_qty),
        'a longer lead time never lowers the quantity to order',
        (delay?.changes || []).map(c => `${c.sku}:${c.base_qty}->${c.scenario_qty}`).join(' '))

  // Load the saved one: the rules editor and the result come back.
  const savedRow = savedCard.locator('div', { has: page.getByText(name1, { exact: true }) })
    .filter({ has: page.getByRole('button', { name: 'Cargar' }) }).last()
  const { status: runStatus, body: loaded } = await scenarioCall(
    () => savedRow.getByRole('button', { name: 'Cargar', exact: true }).click(), `/scenarios/${saved.id}/run`)
  check(runStatus === 200 && loaded.scenario_id === saved.id && loaded.name === name1,
        'loading replays the saved scenario by id', `${runStatus} ${loaded?.scenario_id}`)
  check(loaded && JSON.stringify(loaded.scenario) === JSON.stringify(res.scenario),
        'the replay gives the same scenario totals as the preview it was saved from')
  check(await page.getByRole('combobox', { name: 'Tipo de regla' }).first().inputValue() === 'demand_multiplier',
        'the rule editor shows the saved rule type again')

  // Viewer: can simulate (a read), cannot save or delete.
  await visit(vpage, '/escenarios', { settle: 2500 })
  check(await appears(vpage.getByText(name1, { exact: true }), 30000), 'viewer: sees the saved scenario')
  check(await vpage.getByRole('textbox', { name: 'Guardar escenario', exact: true }).count() === 0,
        'viewer: no "Guardar escenario" box')
  check(await vpage.getByRole('button', { name: 'Eliminar', exact: true }).count() === 0,
        'viewer: no delete button on saved scenarios')
  const vSave = await api('POST', `/sessions/${sid}/scenarios`, { name: 'viewer scenario', rules: [] }, vpage)
  check(vSave.status === 403, 'viewer: a forced save answers 403', String(vSave.status))
  const vDel = await api('DELETE', `/scenarios/${saved.id}`, undefined, vpage)
  check(vDel.status === 403, 'viewer: a forced delete answers 403', String(vDel.status))
  check(await count(`SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s`) === nScen + 1 &&
        await count(`SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s AND id = '${saved.id}'`) === 1,
        'DB: after the viewer tried, the scenarios are exactly as before')
  const vPrev = await api('POST', `/sessions/${sid}/scenarios/preview`, { rules: [{ type: 'demand_multiplier', multiplier: 1.4 }] }, vpage)
  check(vPrev.status === 200 && JSON.stringify(vPrev.json.data.scenario) === JSON.stringify(res.scenario),
        'viewer: simulating is allowed and gives the admin\'s numbers')

  // Delete with undo: "Deshacer" keeps the row; letting it run removes it.
  await savedRow.getByRole('button', { name: 'Eliminar', exact: true }).click()
  check(await appears(page.getByText('Escenario eliminado'), 10000), 'deleting shows "Escenario eliminado" with an undo')
  await btn('Deshacer', true).first().click()
  await page.waitForTimeout(8000)
  check(await count(`SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s AND id = '${saved.id}'`) === 1,
        'DB: after "Deshacer" the scenario is still there')
  check(await appears(savedCard.getByText(name1, { exact: true }), 5000), 'and it is back in the list')
  await savedCard.locator('div', { has: page.getByText(name1, { exact: true }) })
    .filter({ has: page.getByRole('button', { name: 'Cargar' }) }).last()
    .getByRole('button', { name: 'Eliminar', exact: true }).click()
  const gone = await until(async () => await count(
    `SELECT count(*) AS n FROM scenarios WHERE tenant_id = %(t)s AND id = '${saved.id}'`) === 0, { timeout: 30000 })
  check(gone, 'DB: without undo, the scenario row is deleted once the undo window closes')
  check(await savedCard.getByText(name1, { exact: true }).count() === 0, 'and it is gone from the list')
})

// ── 3. A manual adjustment, frozen into demand plan versions ───────────────
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n)
const close = (a, b, tol = 2e-3) => Math.abs(Number(a) - Number(b)) <= tol
const esNum = (n) => Math.round(n).toLocaleString('es-CR')

/** Open a product in /inventario and save a % adjustment through its panel. */
async function adjustForecast(productName, pct, from, to) {
  await go('/inventario', 4000)
  const tab = page.getByRole('tab', { name: 'Qué pedir' })
  if (await tab.count()) await tab.first().click().catch(() => {})
  const product = visible(page.getByText(productName, { exact: true })).first()
  await product.waitFor({ timeout: 60000 })
  await product.click()
  await btn('Ajustar pronóstico').first().click({ timeout: 20000 })
  const panel = page.locator('div', { has: page.getByText('Ajustes al pronóstico', { exact: true }) })
    .filter({ has: btn('Guardar ajuste') }).last()
  await panel.getByLabel('Cambio en % (+15, -10)').fill(String(pct))
  await panel.getByLabel('Desde').fill(from)
  await panel.getByLabel('Hasta').fill(to)
  await panel.getByRole('button', { name: 'Guardar ajuste' }).click()
  return panel
}

const PLAN = {}
await section('demand-plan', async () => {
  const today = new Date()
  const from = isoDay(today), to = isoDay(addDays(today, 6))
  const active = (await api('GET', '/planning')).json.data.active_session_id
  check(active === S.daily, 'planning runs on the daily session before anything is archived', active)

  // +50% on Arroz 1kg (CR-001) for the next 7 days, typed in its panel.
  const panel = await adjustForecast('Arroz 1kg', 50, from, to)
  const adj = await rowSettles(`SELECT session_id, sku, start_date::text AS s, end_date::text AS e, mode, value, pct,
                                       reason_code, superseded_by FROM forecast_adjustments
                                 WHERE tenant_id = %(t)s AND sku = 'CR-001' AND superseded_by IS NULL`, r => !!r)
  check(!!adj && adj.session_id === active && adj.mode === 'percent' && Number(adj.value) === 50 && Number(adj.pct) === 50,
        'DB: the adjustment is stored on the active session as +50%', JSON.stringify(adj))
  check(!!adj && adj.s === from && adj.e === to && adj.reason_code === 'promotion',
        `DB: it covers ${from} to ${to} with the reason "Promoción"`, `${adj?.s}..${adj?.e} ${adj?.reason_code}`)
  check(await appears(page.getByText('Ajustado por E2E From Zero: +50% · Promoción', { exact: true }), 15000),
        'the product panel lists "Ajustado por E2E From Zero: +50% · Promoción"')

  // Version A: the next 7 periods.
  await go('/plan-de-demanda')
  const nBefore = await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`)
  const nameA = `Plan E2E A ${Date.now() % 100000}`
  await page.getByLabel('Nombre', { exact: true }).fill(nameA)
  await page.getByLabel('Periodos a congelar (vacío = todos los futuros)').fill('7')
  await page.getByLabel('Nota (opcional)').fill('Congelado por la suite')
  await btn('Guardar versión').first().click()
  check(await appears(page.getByText(`Versión «${nameA}» guardada como borrador.`), 30000),
        'the screen confirms the version was saved as a draft')
  const A = await rowSettles(`SELECT id, session_id, granularity, horizon_periods, sku_count, note, totals, snapshot,
                                     first_period::text AS first, anchor_date::text AS anchor
                                FROM demand_plan_versions WHERE tenant_id = %(t)s AND name = '${nameA}'`, r => !!r)
  PLAN.A = A
  check(await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`) === nBefore + 1,
        'DB: exactly one version row was added')
  check(A && A.session_id === active && A.granularity === 'daily' && A.horizon_periods === 7 && A.sku_count === 6,
        'DB: built from the active daily session, 7 periods, 6 products',
        `${A?.session_id} ${A?.granularity} ${A?.horizon_periods} ${A?.sku_count}`)
  check(A && A.note === 'Congelado por la suite' && A.anchor === from && A.first === from,
        'DB: the note is stored and the plan starts today', `${A?.anchor} ${A?.first}`)
  const rice = A?.snapshot?.skus?.['CR-001']
  check(rice && rice.f.length === 7 && rice.f.every((f, i) => f > 0 && close(rice.a[i], f * 0.5)),
        'DB: every one of the 7 days of CR-001 carries an adjustment of exactly half its forecast',
        rice ? rice.f.map((f, i) => `${f}/${rice.a[i]}`).join(' ') : 'no CR-001 line')
  check(rice && rice.p.every((p, i) => close(p, rice.f[i] + rice.a[i] + rice.c[i])),
        'DB: plan = forecast + adjustment + committed, day by day, for CR-001')
  const others = Object.entries(A?.snapshot?.skus || {}).filter(([k]) => k !== 'CR-001')
  check(others.length === 5 && others.every(([, l]) => l.a.every(x => x === 0)),
        'DB: the other 5 products carry no adjustment')
  const sumA = rice ? rice.a.reduce((x, y) => x + y, 0) : NaN
  check(close(A?.totals?.adjustment, sumA, 0.01), 'DB: the version total adjustment equals CR-001\'s adjustments',
        `${A?.totals?.adjustment} vs ${sumA}`)
  check(await count(`SELECT count(*) AS n FROM demand_plan_version_events WHERE tenant_id = %(t)s
                     AND version_id = '${A?.id}' AND kind = 'status' AND to_status = 'draft'`) === 1,
        'DB: one "draft" event opens its history')

  // On screen: the list line and the detail.
  const card = page.locator('li, div', { has: page.getByText(nameA, { exact: true }) })
    .filter({ has: btn(/^(Ver detalle|Cerrar)$/) }).last()
  const cardText = await card.innerText()
  check(cardText.includes(`${esNum(A.totals.plan)}`) && /7 periodos/.test(cardText) && /6 productos/.test(cardText),
        'the list shows the plan total, "7 periodos" and "6 productos"', cardText.replace(/\s+/g, ' ').slice(0, 160))
  check(/Borrador/.test(cardText), 'the version is labelled "Borrador"')
  const detailOpen = await card.getByRole('button', { name: /^(Ver detalle|Cerrar)$/ }).innerText()
  if (detailOpen === 'Ver detalle') await card.getByRole('button', { name: 'Ver detalle' }).click()
  check(await appears(page.getByText(`Versión «${nameA}»`), 15000), 'the detail opens')
  await page.getByRole('searchbox', { name: 'Buscar producto' }).fill('CR-001').catch(() => {})
  const lineRe = new RegExp(`Ajustes\\s${esNum(sumA).replace(/\D/g, '.')}(?!\\d)`)
  check(await appears(page.getByText(lineRe), 15000), `the CR-001 line shows "Ajustes ${esNum(sumA)}"`)

  // Submit → approve (the admin is the only approver, so it is recorded as self-approved).
  await btn('Pasar a aprobación', true).first().click()
  await confirmDialog('Pasar a aprobación')
  const st1 = await rowSettles(`SELECT to_status FROM demand_plan_version_events WHERE tenant_id = %(t)s
                                  AND version_id = '${A.id}' AND kind = 'status' ORDER BY id DESC LIMIT 1`,
                               r => r?.to_status === 'submitted')
  check(st1?.to_status === 'submitted', 'DB: the version moved to "submitted"')
  check(await appears(btn('Aprobar', true), 15000), 'the approver now sees "Aprobar"')
  await page.getByPlaceholder('Escribe un comentario o el motivo de tu decisión').fill('Revisado con ventas')
  await btn('Comentar', true).first().click()
  const cm = await rowSettles(`SELECT comment FROM demand_plan_version_events WHERE tenant_id = %(t)s
                                 AND version_id = '${A.id}' AND kind = 'comment' ORDER BY id DESC LIMIT 1`, r => !!r)
  check(cm?.comment === 'Revisado con ventas', 'DB: the comment is stored on the version', cm?.comment)
  check(await appears(page.getByText(/comentó/), 15000), 'the history shows "… comentó"')
  await btn('Aprobar', true).first().click()
  await confirmDialog('Aprobar')
  const ap = await rowSettles(`SELECT to_status, details FROM demand_plan_version_events WHERE tenant_id = %(t)s
                                 AND version_id = '${A.id}' AND kind = 'status' ORDER BY id DESC LIMIT 1`,
                              r => r?.to_status === 'approved')
  check(ap?.to_status === 'approved' && ap?.details?.self_approved === true,
        'DB: approved, and recorded as self-approved', JSON.stringify(ap))
  check(await appears(page.getByText('Autoaprobada: era la única persona con autoridad para aprobar.'), 15000),
        'the screen says it was self-approved')
  check((await one(`SELECT snapshot FROM demand_plan_versions WHERE id = '${A.id}'`)).snapshot.skus['CR-001'].a
          .every((x, i) => x === rice.a[i]), 'DB: approving did not touch the frozen numbers')

  // A second adjustment, then version B: the comparison shows only what moved.
  await adjustForecast('Arroz 5kg', 100, from, to)
  check(!!await rowSettles(`SELECT id FROM forecast_adjustments WHERE tenant_id = %(t)s AND sku = 'CR-002'
                              AND superseded_by IS NULL AND pct = 100`, r => !!r),
        'DB: +100% on Arroz 5kg (CR-002) is stored')
  await go('/plan-de-demanda')
  const nameB = `Plan E2E B ${Date.now() % 100000}`
  await page.getByLabel('Nombre', { exact: true }).fill(nameB)
  await btn('Guardar versión').first().click()
  const B = await rowSettles(`SELECT id, horizon_periods, totals, snapshot FROM demand_plan_versions
                               WHERE tenant_id = %(t)s AND name = '${nameB}'`, r => !!r)
  PLAN.B = B
  const lastDay = (await one(`SELECT max(last_period)::text AS d FROM demand_plan_versions WHERE id = '${B?.id}'`)).d
  check(B && B.horizon_periods > 7, 'DB: with the period box empty, B freezes every future period', String(B?.horizon_periods))
  const b2 = B?.snapshot?.skus?.['CR-002']
  check(b2 && b2.a.slice(0, 7).every((a, i) => close(a, b2.f[i])) && b2.a.slice(7).every(a => a === 0),
        'DB: in B, CR-002 doubles for the 7 adjusted days only', b2 ? b2.a.join(',') : '')
  // Expected diff on the 7 common periods, from the two snapshots.
  const common = A.snapshot.periods.filter(p => B.snapshot.periods.includes(p))
  const totalOn = (v) => Object.values(v.snapshot.skus).reduce((acc, l) =>
    acc + common.reduce((x, p) => x + l.p[v.snapshot.periods.indexOf(p)], 0), 0)
  const changed = Object.keys(B.snapshot.skus).filter(k => common.some(p =>
    !close(A.snapshot.skus[k].p[A.snapshot.periods.indexOf(p)], B.snapshot.skus[k].p[B.snapshot.periods.indexOf(p)])))
  check(common.length === 7 && changed.length === 1 && changed[0] === 'CR-002',
        'DB: the two versions differ on 7 common days, in CR-002 only', `${common.length} ${changed}`)
  await page.getByLabel('Versión A (antes)').selectOption(A.id)
  await page.getByLabel('Versión B (después)').selectOption(B.id)
  await btn('Comparar', true).first().click()
  const want = `1 productos cambiaron en los 7 periodos que ambas cubren. Total: ${esNum(totalOn(A))} → ${esNum(totalOn(B))}.`
  check(await textAppears(want, 20000), 'the comparison says exactly what moved', want)

  // Approving B supersedes A.
  const cardB = page.locator('li, div', { has: page.getByText(nameB, { exact: true }) })
    .filter({ has: btn(/^(Ver detalle|Cerrar)$/) }).last()
  if (await cardB.getByRole('button', { name: 'Ver detalle' }).count()) await cardB.getByRole('button', { name: 'Ver detalle' }).click()
  await btn('Pasar a aprobación', true).first().click()
  await confirmDialog('Pasar a aprobación')
  await rowSettles(`SELECT to_status FROM demand_plan_version_events WHERE version_id = '${B.id}' AND kind = 'status'
                     ORDER BY id DESC LIMIT 1`, r => r?.to_status === 'submitted')
  await btn('Aprobar', true).first().click()
  await confirmDialog('Aprobar')
  const supA = await rowSettles(`SELECT to_status, details FROM demand_plan_version_events WHERE version_id = '${A.id}'
                                   AND kind = 'status' ORDER BY id DESC LIMIT 1`, r => r?.to_status === 'superseded')
  check(supA?.to_status === 'superseded' && supA?.details?.superseded_by === B.id,
        'DB: approving B marks A "superseded" by B', JSON.stringify(supA))
  check(await count(`SELECT count(*) AS n FROM demand_plan_versions v WHERE v.tenant_id = %(t)s AND
                     (SELECT e.to_status FROM demand_plan_version_events e WHERE e.version_id = v.id
                       AND e.kind = 'status' ORDER BY e.id DESC LIMIT 1) = 'approved'`) === 1,
        'DB: exactly one approved plan in the company')
  await go('/plan-de-demanda')
  const cardA2 = page.locator('li, div', { has: page.getByText(nameA, { exact: true }) })
    .filter({ has: btn(/^(Ver detalle|Cerrar)$/) }).last()
  check(/Reemplazado/.test(await cardA2.innerText()), 'the list labels A "Reemplazado"')

  // Version C, submitted then rejected: a reason is required.
  const nameC = `Plan E2E C ${Date.now() % 100000}`
  await page.getByLabel('Nombre', { exact: true }).fill(nameC)
  await page.getByLabel('Periodos a congelar (vacío = todos los futuros)').fill('3')
  await btn('Guardar versión').first().click()
  const C = await rowSettles(`SELECT id FROM demand_plan_versions WHERE tenant_id = %(t)s AND name = '${nameC}'`, r => !!r)
  PLAN.C = C
  check(await appears(page.getByText(`Versión «${nameC}»`), 15000), 'saving opens the new version')
  await btn('Pasar a aprobación', true).first().click()
  await confirmDialog('Pasar a aprobación')
  await rowSettles(`SELECT to_status FROM demand_plan_version_events WHERE version_id = '${C.id}' AND kind = 'status'
                     ORDER BY id DESC LIMIT 1`, r => r?.to_status === 'submitted')
  await btn('Rechazar', true).first().click()
  check(await appears(page.getByText('Escribe en el comentario por qué rechazas el plan.'), 10000),
        'rejecting without a reason is stopped with "Escribe en el comentario por qué…"')
  check((await one(`SELECT to_status FROM demand_plan_version_events WHERE version_id = '${C.id}' AND kind = 'status'
                     ORDER BY id DESC LIMIT 1`)).to_status === 'submitted', 'DB: C is still "submitted"')
  await page.getByPlaceholder('Escribe un comentario o el motivo de tu decisión').fill('Faltan las ventas de diciembre')
  await btn('Rechazar', true).first().click()
  await confirmDialog('Rechazar')
  const rj = await rowSettles(`SELECT to_status, comment FROM demand_plan_version_events WHERE version_id = '${C.id}'
                                 AND kind = 'status' ORDER BY id DESC LIMIT 1`, r => r?.to_status === 'rejected')
  check(rj?.to_status === 'rejected' && rj?.comment === 'Faltan las ventas de diciembre',
        'DB: C is rejected with the typed reason', JSON.stringify(rj))
  check(await count(`SELECT count(*) AS n FROM demand_plan_version_events e JOIN demand_plan_versions v ON v.id = e.version_id
                     WHERE v.tenant_id = %(t)s AND e.version_id = '${B.id}' AND e.kind = 'status'
                     AND e.to_status = 'superseded'`) === 0, 'DB: rejecting C left the approved B alone')

  // Viewer: reads, never writes.
  await visit(vpage, '/plan-de-demanda', { settle: 2500 })
  check(await appears(vpage.getByText('Puedes ver las versiones; guardarlas y pasarlas a aprobación es para analistas y administradores.'), 20000),
        'viewer: the form is replaced by the view-only note')
  check(await vpage.getByRole('button', { name: 'Guardar versión' }).count() === 0, 'viewer: no "Guardar versión"')
  check(await appears(vpage.getByText(nameB, { exact: true }), 15000), 'viewer: sees the versions')
  const evBefore = await count(`SELECT count(*) AS n FROM demand_plan_version_events WHERE tenant_id = %(t)s`)
  const vBefore = await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`)
  const vc = await api('POST', '/demand-plans', { name: 'viewer plan' }, vpage)
  const vcm = await api('POST', `/demand-plans/${B.id}/comments`, { comment: 'viewer comment' }, vpage)
  const vsub = await api('POST', `/demand-plans/${A.id}/submit`, { comment: null }, vpage)
  const vrej = await api('POST', `/demand-plans/${B.id}/reject`, { comment: 'viewer says no' }, vpage)
  check([vc, vcm, vsub, vrej].every(r => r.status === 403),
        'viewer: forced create / comment / submit / reject all answer 403', [vc, vcm, vsub, vrej].map(r => r.status).join(','))
  check(await count(`SELECT count(*) AS n FROM demand_plan_version_events WHERE tenant_id = %(t)s`) === evBefore &&
        await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`) === vBefore,
        'DB: after the viewer tried, no version and no event was added')
  // The manual adjustment is a write too.
  const adjBefore = await count(`SELECT count(*) AS n FROM forecast_adjustments WHERE tenant_id = %(t)s`)
  const vadj = await api('POST', `/sessions/${active}/adjustments`, { sku: 'CR-003', start_date: from, end_date: to,
    mode: 'percent', value: 10, reason_code: 'promotion' }, vpage)
  check(vadj.status === 403 && await count(`SELECT count(*) AS n FROM forecast_adjustments WHERE tenant_id = %(t)s`) === adjBefore,
        'viewer: a forced forecast adjustment answers 403 and stores nothing', String(vadj.status))
})

// ── 4. Retrain schedules: create, change, pause, delete ────────────────────
/** {weekday 0-6, hh:mm, y-m-d} of an instant read in a timezone. */
function wall(iso, timeZone) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-US', {
    timeZone, weekday: 'short', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(iso)).map(p => [p.type, p.value]))
  return { dow: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(parts.weekday),
           hm: `${parts.hour}:${parts.minute}`, ymd: `${parts.year}-${parts.month}-${parts.day}` }
}
const shownAt = (iso, timeZone) => new Date(iso).toLocaleString('es', { timeZone, dateStyle: 'short', timeStyle: 'short' })
const SCHED_SQL = (sid) => `SELECT id, cron_expr, enabled, retrain_mode, next_run, last_run, last_error
                              FROM scheduled_jobs WHERE tenant_id = %(t)s AND session_id = '${sid}'`

async function openScheduleFor(sid) {
  await go('/automatizacion')
  const sel = page.locator('[data-tour="settings.session"] select')
  await sel.waitFor({ timeout: 30000 })
  await sel.selectOption(sid)
  await page.waitForTimeout(1500)
}

await section('schedules', async () => {
  const tz = (await api('GET', '/tenant/timezone')).json.data.current.timezone
  const dailyName = (await one(`SELECT name FROM sessions WHERE id = '${S.daily}'`)).name
  check(await count(`SELECT count(*) AS n FROM scheduled_jobs WHERE tenant_id = %(t)s`) === 0,
        'DB: the company has no schedule yet')
  await openScheduleFor(S.daily)
  const freq = page.getByRole('combobox', { name: 'Frecuencia' })
  check(await freq.inputValue() === 'daily' && await page.getByLabel('Hora').inputValue() === '06:00',
        'a new schedule proposes "Todos los días" at 06:00')
  const enabledBox = page.getByLabel('Programación activada')
  const fastBox = page.getByLabel(/Modo rápido para cada día/)
  check(await enabledBox.isChecked() && !(await fastBox.isChecked()), 'it starts enabled, fast mode off')

  // Create.
  const t0 = Date.now()
  await btn('Guardar programación', true).click()
  check(await appears(page.getByText('Guardado.', { exact: true }), 15000), 'the screen says "Guardado."')
  const s1 = await rowSettles(SCHED_SQL(S.daily), r => !!r)
  check(s1 && s1.cron_expr === '0 6 * * *' && s1.enabled === true && s1.retrain_mode === 'refit',
        'DB: one schedule, cron "0 6 * * *", enabled, mode refit', JSON.stringify(s1))
  const w1 = s1 ? wall(s1.next_run, tz) : {}
  const ahead1 = s1 ? new Date(s1.next_run) - t0 : -1
  check(w1.hm === '06:00' && ahead1 > 0 && ahead1 <= 24 * 3600e3,
        `DB: next_run is the next 06:00 in the company's zone (${tz})`, `${s1?.next_run} = ${w1.ymd} ${w1.hm}`)
  check(await textAppears(`Próxima ejecución: ${shownAt(s1.next_run, tz)}`, 10000),
        'the screen shows that same next run', shownAt(s1.next_run, tz))
  const esc = (x) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  check(await appears(btn(new RegExp(`^${esc(dailyName)}\\s*Todos los días a las 06:00`)), 10000),
        '"Ya programado" lists it as "<session> Todos los días a las 06:00"')
  check(await appears(btn('Actualizar programación', true), 5000), 'the button now reads "Actualizar programación"')

  // Change cron and mode: Wednesdays 07:30, fast mode (reforecast).
  await freq.selectOption('weekly')
  await page.getByRole('combobox', { name: 'Día de la semana' }).selectOption('3')
  await page.getByLabel('Hora').fill('07:30')
  await fastBox.check()
  const t1 = Date.now()
  await btn('Actualizar programación', true).click()
  const s2 = await rowSettles(SCHED_SQL(S.daily), r => r?.cron_expr === '30 7 * * 3')
  check(s2 && s2.cron_expr === '30 7 * * 3' && s2.retrain_mode === 'reforecast' && s2.enabled === true,
        'DB: cron "30 7 * * 3" and mode reforecast', JSON.stringify(s2))
  check(s2 && s2.id === s1.id && await count(`SELECT count(*) AS n FROM scheduled_jobs WHERE tenant_id = %(t)s`) === 1,
        'DB: the same row was updated, no second schedule')
  const w2 = s2 ? wall(s2.next_run, tz) : {}
  const ahead2 = s2 ? new Date(s2.next_run) - t1 : -1
  check(w2.dow === 3 && w2.hm === '07:30' && ahead2 > 0 && ahead2 <= 7 * 24 * 3600e3,
        'DB: next_run is the coming Wednesday 07:30 in the company zone', `${w2.ymd} ${w2.hm} dow=${w2.dow}`)
  check(await textAppears(`Próxima ejecución: ${shownAt(s2.next_run, tz)}`, 10000), 'the screen shows the new next run')
  check(await textAppears('Cada miércoles a las 07:30', 10000), '"Ya programado" now reads "Cada miércoles a las 07:30"')
  await openScheduleFor(S.daily)
  check(await page.getByRole('combobox', { name: 'Frecuencia' }).inputValue() === 'weekly' &&
        await page.getByRole('combobox', { name: 'Día de la semana' }).inputValue() === '3' &&
        await page.getByLabel('Hora').inputValue() === '07:30' &&
        await page.getByLabel(/Modo rápido para cada día/).isChecked(),
        'reopening the screen shows weekly / miércoles / 07:30 / fast mode')

  // Viewer: the API refuses; nothing moves.
  await visit(vpage, '/automatizacion', { settle: 2500 })
  const vSave = await api('POST', `/sessions/${S.daily}/schedule`, { cron_expr: '0 1 * * *', enabled: false }, vpage)
  const vDel = await api('DELETE', `/sessions/${S.daily}/schedule`, undefined, vpage)
  check(vSave.status === 403 && vDel.status === 403, 'viewer: forced save and delete answer 403', `${vSave.status} ${vDel.status}`)
  const vSel = vpage.locator('[data-tour="settings.session"] select')
  if (await appears(vSel, 20000)) {
    await vSel.selectOption(S.daily)
    await vpage.waitForTimeout(1500)
    const vBtn = vpage.getByRole('button', { name: 'Actualizar programación', exact: true })
    if (await vBtn.count()) {
      await vBtn.click()
      check(await appears(vpage.getByText('Tu rol no puede hacer esto. Pídele a un administrador de tu empresa que lo haga, o que te cambie el rol.'), 10000),
            'viewer: pressing "Actualizar programación" says "Tu rol no puede hacer esto…"')
    } else {
      check(true, 'viewer: no "Actualizar programación" button')
    }
  }
  const s3 = await one(SCHED_SQL(S.daily))
  check(s3 && s3.cron_expr === '30 7 * * 3' && s3.enabled === true && s3.retrain_mode === 'reforecast' &&
        String(s3.next_run) === String(s2.next_run), 'DB: after the viewer tried, the schedule is unchanged')

  // Pause.
  await openScheduleFor(S.daily)
  await page.getByLabel('Programación activada').uncheck()
  await btn('Actualizar programación', true).click()
  const s4 = await rowSettles(SCHED_SQL(S.daily), r => r?.enabled === false)
  check(s4 && s4.enabled === false && s4.cron_expr === '30 7 * * 3' && s4.retrain_mode === 'reforecast',
        'DB: paused (enabled = false), cron and mode kept')
  check(await textAppears('· en pausa', 10000), '"Ya programado" marks it "en pausa"')

  // A second schedule on the weekly session, then delete the first.
  await openScheduleFor(S.weekly)
  check(await appears(btn('Guardar programación', true), 10000), 'the weekly session has its own, empty schedule form')
  await page.getByRole('combobox', { name: 'Frecuencia' }).selectOption('monthly')
  await page.getByRole('combobox', { name: 'Día del mes' }).selectOption('15')
  await page.getByLabel('Hora').fill('05:00')
  await btn('Guardar programación', true).click()
  const sw = await rowSettles(SCHED_SQL(S.weekly), r => !!r)
  check(sw && sw.cron_expr === '0 5 15 * *' && sw.retrain_mode === 'refit' && sw.enabled === true,
        'DB: the weekly session has "0 5 15 * *", refit, enabled', JSON.stringify(sw))
  const ww = sw ? wall(sw.next_run, tz) : {}
  check(ww.hm === '05:00' && ww.ymd.endsWith('-15'), 'DB: its next run is a 15th at 05:00', `${ww.ymd} ${ww.hm}`)
  check(await textAppears('El día 15 de cada mes a las 05:00', 10000), 'it is listed as "El día 15 de cada mes a las 05:00"')

  await openScheduleFor(S.daily)
  await btn('Eliminar', true).click()
  await confirmDialog('Confirmar')
  const gone = await until(async () => !(await one(SCHED_SQL(S.daily))), { timeout: 20000 })
  check(gone, 'DB: the daily schedule row is deleted')
  check(!!(await one(SCHED_SQL(S.weekly))), 'DB: the weekly one is untouched')
  check(await appears(btn('Guardar programación', true), 10000), 'the form is back to "Guardar programación"')
  await go('/automatizacion')
  check(!(await textAppears('Cada miércoles a las 07:30', 3000)), '"Ya programado" no longer lists the deleted one')

  // Durations panel: seconds never read 60.
  await textAppears('Cuánto tarda cada entrenamiento', 30000)
  await page.waitForTimeout(1000)
  const durText = await contentText()
  const bad = [...durText.matchAll(/(\d+) min (\d+) s/g)].filter(m => Number(m[2]) >= 60).map(m => m[0])
  check(/Cuánto tarda cada entrenamiento/.test(durText) && bad.length === 0,
        'the training-duration panel never shows "N min 60 s"', bad.join(', '))
})

// ── 5. Archive and restore: nothing erased, archived never drives planning ──
const optionValues = (loc) => loc.evaluate(s => [...s.options].map(o => o.value))

await section('archive-restore', async () => {
  const daily = await one(`SELECT name, archived_at FROM sessions WHERE id = '${S.daily}'`)
  const weeklyName = (await one(`SELECT name FROM sessions WHERE id = '${S.weekly}'`)).name
  const adminId = (await one(`SELECT id FROM users WHERE tenant_id = %(t)s AND role = 'admin'`)).id
  check(daily.archived_at === null, 'DB: the daily session starts active')
  const kept = async () => ({
    results: await count(`SELECT count(*) AS n FROM session_results WHERE tenant_id = %(t)s AND session_id = '${S.daily}'`),
    configs: await count(`SELECT count(*) AS n FROM session_configs WHERE tenant_id = %(t)s AND session_id = '${S.daily}'`),
    plans: await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s AND session_id = '${S.daily}'`),
    adjustments: await count(`SELECT count(*) AS n FROM forecast_adjustments WHERE tenant_id = %(t)s AND session_id = '${S.daily}'`),
  })
  const before = await kept()
  check(before.results > 0 && before.configs > 0, 'DB: the daily session has results and configs to keep', JSON.stringify(before))

  // Archive through the list, with its confirmation.
  await go('/historial')
  const row = page.locator('tbody tr', { has: page.getByText(daily.name, { exact: true }) })
  await row.first().getByRole('button', { name: 'Archivar', exact: true }).click()
  check(await appears(page.getByText('¿Archivar esta actualización?'), 10000), 'a confirmation asks "¿Archivar esta actualización?"')
  check(await textAppears(`"${daily.name}" saldrá de la lista de actualizaciones activas, pero no se borra nada`, 5000),
        'it names the session and says nothing is erased')
  await confirmDialog('Archivar')
  const arch = await rowSettles(`SELECT archived_at, archived_by, status FROM sessions WHERE id = '${S.daily}'`,
                                r => r.archived_at !== null)
  check(arch.archived_at !== null && arch.archived_by === adminId && arch.status === 'COMPLETED',
        'DB: archived_at set, archived_by = the admin, status still COMPLETED', JSON.stringify(arch))
  check(JSON.stringify(await kept()) === JSON.stringify(before),
        'DB: results, configs, plan versions and adjustments of the session are all still there')
  check(await count(`SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s AND action = 'session.archive'
                     AND resource = '${S.daily}'`) === 1, 'DB: the archive is in the activity log once')
  check(await until(async () => await page.locator('tbody tr', { has: page.getByText(daily.name, { exact: true }) }).count() === 0,
                    { timeout: 15000 }) &&
        await appears(page.locator('tbody tr', { has: page.getByText(weeklyName, { exact: true }) }), 5000),
        'the "Activas" list no longer shows it (the weekly one is still there)')
  await page.getByRole('combobox', { name: 'Mostrar' }).selectOption('archived')
  const archRow = page.locator('tbody tr[data-archived="true"]', { has: page.getByText(daily.name) })
  check(await appears(archRow, 20000), '"Archivadas" lists it')
  check(/Archivada/.test(await archRow.first().innerText()), 'with the "Archivada" tag')

  // Planning moves to what is still active.
  const planning = (await api('GET', '/planning')).json.data
  check(planning.active_session_id === S.weekly && JSON.stringify(planning.available_periods) === '["weekly"]',
        'planning now runs on the weekly session, and "daily" is no longer offered', JSON.stringify(planning))
  await go('/escenarios')
  const scSel = page.locator('#scenario-session')
  await scSel.waitFor({ timeout: 30000 })
  const scOpts = await optionValues(scSel)
  check(!scOpts.includes(S.daily) && scOpts.includes(S.weekly) && await scSel.inputValue() === S.weekly,
        'scenarios: the archived session is not offered; the picker is on the weekly one', scOpts.join(','))
  await go('/automatizacion')
  const auSel = page.locator('[data-tour="settings.session"] select')
  await auSel.waitFor({ timeout: 30000 })
  check(!(await optionValues(auSel)).includes(S.daily), 'schedules: the archived session cannot be picked to schedule')
  // A plan version cannot be built from it, and a new one comes from the weekly session.
  const nPlans = await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`)
  const forced = await api('POST', '/demand-plans', { name: 'from archived', session_id: S.daily })
  check(forced.status === 409 && forced.json?.error_params?.reason === 'archived',
        'a plan version from the archived session is refused (409, reason "archived")', JSON.stringify(forced.json).slice(0, 160))
  await go('/plan-de-demanda')
  const nameW = `Plan semanal E2E ${Date.now() % 100000}`
  await page.getByLabel('Nombre', { exact: true }).fill(nameW)
  await page.getByLabel('Periodos a congelar (vacío = todos los futuros)').fill('2')
  await btn('Guardar versión').first().click()
  const W = await rowSettles(`SELECT session_id, granularity, horizon_periods FROM demand_plan_versions
                               WHERE tenant_id = %(t)s AND name = '${nameW}'`, r => !!r)
  check(W && W.session_id === S.weekly && W.granularity === 'weekly' && W.horizon_periods === 2,
        'DB: a version saved now is built from the weekly session', JSON.stringify(W))
  check(await count(`SELECT count(*) AS n FROM demand_plan_versions WHERE tenant_id = %(t)s`) === nPlans + 1,
        'DB: only that one version was added (the refused one wrote nothing)')
  await go('/pronosticos')
  const prSel = page.getByRole('combobox', { name: 'Actualización:' })
  if (await appears(prSel, 20000)) {
    check(await prSel.inputValue() !== S.daily, '/pronosticos does not open on the archived session', await prSel.inputValue())
  } else check(false, '/pronosticos shows its session picker')

  // Viewer may not restore.
  const vRes = await api('POST', `/sessions/${S.daily}/restore`, undefined, vpage)
  check(vRes.status === 403, 'viewer: a forced restore answers 403', String(vRes.status))
  check((await one(`SELECT archived_at FROM sessions WHERE id = '${S.daily}'`)).archived_at !== null,
        'DB: after the viewer tried, the session is still archived')

  // Restore.
  await go('/historial')
  await page.getByRole('combobox', { name: 'Mostrar' }).selectOption('archived')
  const archRow2 = page.locator('tbody tr[data-archived="true"]', { has: page.getByText(daily.name) })
  await archRow2.first().waitFor({ timeout: 20000 })
  await archRow2.first().getByRole('button', { name: 'Restaurar', exact: true }).click()
  const back = await rowSettles(`SELECT archived_at, archived_by FROM sessions WHERE id = '${S.daily}'`,
                                r => r.archived_at === null)
  check(back.archived_at === null && back.archived_by === null, 'DB: restored (archived_at and archived_by cleared)')
  check(JSON.stringify(await kept()) === JSON.stringify(before), 'DB: everything it had is still attached')
  check(await count(`SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s AND action = 'session.restore'
                     AND resource = '${S.daily}'`) === 1, 'DB: the restore is in the activity log once')
  await page.getByRole('combobox', { name: 'Mostrar' }).selectOption('active')
  check(await appears(page.locator('tbody tr', { has: page.getByText(daily.name, { exact: true }) }), 20000),
        'it is back in "Activas"')
  const p2 = (await api('GET', '/planning')).json.data
  check(p2.active_session_id === S.daily && p2.available_periods.includes('daily'),
        'planning is back on the daily session', JSON.stringify(p2))
  check(await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s AND name = '${weeklyName}'`) === 1,
        'DB: nothing else was renamed or duplicated on the way')
})

// ── 6. Precision: the forecast window, and a back-test against real sales ──
/** The fixture itself: {sku: {date: units}} — the ground truth a back-test must read. */
function salesFixture() {
  const lines = fs.readFileSync(path.join(FIXTURES, 'ventas_6.csv'), 'utf8').replace(/^﻿/, '').trim().split(/\r?\n/)
  const out = {}
  for (const line of lines.slice(1)) {
    const [date, sku, , , qty] = line.split(',')
    ;(out[sku] ||= {})[date] = Number(qty)
  }
  return out
}
const pctEs = (x) => `${(x * 100).toLocaleString('es-CR', { maximumFractionDigits: 1 })}%`

await section('precision', async () => {
  await go('/precision', 3000)
  const runSel = page.locator('select').first()
  await runSel.waitFor({ timeout: 30000 })
  check(await runSel.inputValue() === S.daily, 'it opens on the session planning uses (the daily one)', await runSel.inputValue())
  const horizon = (await one(`SELECT forecast_cfg FROM session_configs WHERE session_id = '${S.daily}'`)).forecast_cfg.horizon
  check(horizon === 28, 'DB: the daily session forecasts 28 days', String(horizon))
  check(await textAppears('Esta corrida pronosticó del 3 nov 2026 al 30 nov 2026 (28 días).', 30000),
        'it states the window: the 28 days after the last sale (2 nov 2026)')
  check(await textAppears('Se entrenó con "ventas_6", con datos del 1 may 2025 al 2 nov 2026.', 5000),
        'it names the training file and its exact date range')
  check(await textAppears('Todavía no hay ventas posteriores', 5000),
        'with no later file it says "Todavía no hay ventas posteriores" instead of a made-up score')

  // Viewer: no back-test button; a forced one is refused and creates nothing.
  const nSessions = await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s`)
  await visit(vpage, '/precision', { settle: 3000 })
  check(await textAppears('Esta corrida pronosticó', 30000, vpage), 'viewer: the comparison is readable')
  check(await vpage.getByRole('button', { name: 'Hacer la prueba', exact: true }).count() === 0,
        'viewer: no "Hacer la prueba" button')
  const vbt = await api('POST', `/sessions/${S.daily}/backtest`, { holdout_periods: 14 }, vpage)
  check(vbt.status === 403 && await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s`) === nSessions,
        'viewer: a forced back-test answers 403 and creates no session', String(vbt.status))

  // A real back-test: hide the last 14 days, forecast them, grade against the file.
  const holdoutBox = page.locator('input[type="number"]').last()
  await holdoutBox.fill('14')
  await btn('Hacer la prueba', true).click()
  const bt = await rowSettles(`SELECT id, status, is_backtest, backtest_holdout_periods FROM sessions
                                WHERE tenant_id = %(t)s AND is_backtest`, r => !!r, 60000)
  check(bt && bt.is_backtest === true && bt.backtest_holdout_periods === 14,
        'DB: a back-test session exists, holding out 14 periods', JSON.stringify(bt))
  if (!bt) return
  const t0 = Date.now()
  const done = await until(async () => {
    const r = await one(`SELECT status FROM sessions WHERE id = '${bt.id}'`)
    if (r.status === 'FAILED') throw new Error('the back-test FAILED')
    return r.status === 'COMPLETED'
  }, { timeout: TRAIN_TIMEOUT_MS, every: 10000 })
  console.log(`  back-test took ${Math.round((Date.now() - t0) / 1000)} s`)
  check(done, 'DB: the back-test reaches COMPLETED')
  const planning = (await api('GET', '/planning')).json.data
  check(planning.active_session_id === S.daily, 'a finished back-test does not take over planning', planning.active_session_id)
  const forced = await api('POST', '/demand-plans', { name: 'from backtest', session_id: bt.id })
  check(forced.status === 409 && forced.json?.error_params?.reason === 'backtest',
        'a plan version from the back-test is refused (409, reason "backtest")', String(forced.status))

  const fva = (await api('GET', `/sessions/${bt.id}/forecast-vs-actual`)).json.data
  check(fva.status === 'ok' && fva.is_backtest === true && fva.forecast_from === '2026-10-20' && fva.forecast_to === '2026-11-02',
        'the back-test forecasts exactly the 14 hidden days, 20 oct → 2 nov 2026', `${fva.status} ${fva.forecast_from} ${fva.forecast_to}`)
  const truth = salesFixture()
  const pts = fva.result?.skus.flatMap(s => s.points.map(p => ({ sku: s.sku, ...p }))) ?? []
  const wrong = pts.filter(p => truth[p.sku]?.[p.date] !== p.actual)
  check(fva.result?.skus.length === 6 && pts.length === 6 * 14 && wrong.length === 0,
        'all 84 graded points (6 products x 14 days) use the exact sales of the uploaded file',
        `${pts.length} points, ${wrong.length} differ ${JSON.stringify(wrong.slice(0, 2))}`)
  const wapeOk = (fva.result?.skus ?? []).every(s => {
    const err = s.points.reduce((a, p) => a + Math.abs(p.forecast - p.actual), 0)
    const vol = s.points.reduce((a, p) => a + p.actual, 0)
    return close(s.wape, err / vol, 1e-6)
  })
  check(wapeOk, 'each product\'s WAPE is sum|forecast - actual| / sum(actual) over its points')

  // The screen switches to the finished back-test by itself and shows those numbers.
  check(await until(async () => await runSel.inputValue() === bt.id, { timeout: 60000, every: 2000 }),
        'the screen opens the back-test once it finishes')
  check(await textAppears(pctEs(fva.result.aggregate.wape), 30000),
        `the overall WAPE on screen is ${pctEs(fva.result.aggregate.wape)}`)
  const first = fva.result.skus[0]
  const rowText = await page.locator('tbody tr', { has: page.getByText(first.sku, { exact: true }) }).first().innerText()
    .catch(() => '')
  check(rowText.includes(Math.round(first.total_actual).toLocaleString('es-CR')) && rowText.includes(pctEs(first.wape)),
        `the per-product table shows ${first.sku}: actual ${first.total_actual}, WAPE ${pctEs(first.wape)}`,
        rowText.replace(/\s+/g, ' '))
  // Back-tests never drive planning: not offered where a plan is built or a
  // retrain is armed. (A schedule armed on a back-test retrains its TRUNCATED
  // file into an ordinary session, which then becomes the active plan.)
  await go('/automatizacion')
  const auSel = page.locator('[data-tour="settings.session"] select')
  await auSel.waitFor({ timeout: 30000 })
  const auOpts = await optionValues(auSel)
  check(await auSel.inputValue() !== bt.id, 'the schedule form does not open on the back-test', await auSel.inputValue())
  check(!auOpts.includes(bt.id), 'the schedule form does not offer the back-test as something to retrain', auOpts.join(','))
  await go('/escenarios')
  const scOpts = await optionValues(page.locator('#scenario-session'))
  check(!scOpts.includes(bt.id), 'scenarios do not offer the back-test as a forecast to plan on', scOpts.join(','))
})

// ── 7. Scheduled reports and consensus screens ─────────────────────────────
// STALE EXPECTATION: written when these routes were Rust-only and answered 404 here;
// Python serves them since 2026-11-30, so the two 404 checks below need updating
// (to 200) the next time this suite is run against a live app.
await section('rust-screens', async () => {
  // (Historic) a plain checkout answered 404. What must hold: the screen says something, does not crash,
  // and a viewer is told the screen is not for them.
  const probe = await api('GET', '/scheduled-reports')
  check(probe.status === 404, 'the scheduled-reports API is absent here (404) — Rust-only', String(probe.status))
  await go('/reportes-programados')
  const txt = await contentText()
  check(txt.trim().length > 0, 'admin: /reportes-programados renders a message, not a blank page', txt.slice(0, 80))
  await visit(vpage, '/reportes-programados', { settle: 2500 })
  check(await appears(vpage.getByText('Los reportes programados los definen administradores y analistas.', { exact: true }), 15000),
        'viewer: /reportes-programados says it is not available to their role')
  const cprobe = await api('GET', '/consensus/settings')
  check(cprobe.status === 404, 'the consensus API is absent here (404) — Rust-only', String(cprobe.status))
  await go('/consenso')
  check(await appears(btn('Enviar ajuste'), 20000), '/consenso renders its form')
  check(await page.getByRole('button', { name: 'Enviar ajuste' }).first().isDisabled(),
        '/consenso keeps "Enviar ajuste" disabled while nothing is filled in')
})

// ── 8. Run history: let the real scheduler fire, then stop it ──────────────
await section('schedule-runs', async () => {
  const tz = (await api('GET', '/tenant/timezone')).json.data.current.timezone
  await openScheduleFor(S.daily)
  await page.getByRole('combobox', { name: 'Frecuencia' }).selectOption('custom')
  await page.getByRole('textbox', { name: 'Expresión cron' }).fill('* * * * *')
  await page.getByLabel(/Modo rápido para cada día/).check()
  const saveBtn = btn(/^(Guardar|Actualizar) programación$/)
  await saveBtn.first().click()
  const s = await rowSettles(SCHED_SQL(S.daily), r => r?.cron_expr === '* * * * *')
  check(s && s.enabled && s.retrain_mode === 'reforecast', 'DB: every-minute schedule, reforecast, enabled', JSON.stringify(s))
  check(await appears(btn(/\* \* \* \* \*/), 10000), '"Ya programado" shows the raw expression it cannot put in words')

  // The worker polls every 60 s: within ~3 minutes it must have fired.
  const fired = await rowSettles(`SELECT count(*) AS n FROM schedule_runs WHERE tenant_id = %(t)s AND schedule_id = '${s.id}'`,
                                 r => Number(r.n) >= 2, 5 * 60000)
  check(Number(fired.n) >= 2, 'DB: the scheduler fired at least twice', fired.n)
  const runs = await sql(`SELECT outcome, reason, reason_params, session_id FROM schedule_runs
                           WHERE tenant_id = %(t)s AND schedule_id = '${s.id}' ORDER BY ran_at`)
  console.log('  schedule runs:', JSON.stringify(runs))
  const launched = runs.find(r => r.outcome === 'launched')
  check(!!launched && launched.reason_params?.mode === 'reforecast',
        'DB: the first due run launched a RE-FORECAST from the stored models', JSON.stringify(runs[0]))
  const rf = launched ? await one(`SELECT is_reforecast, scheduled_job_id, parent_session_id FROM sessions WHERE id = '${launched.session_id}'`) : null
  check(rf && rf.is_reforecast === true && rf.scheduled_job_id === s.id,
        'DB: the run it launched is a re-forecast session tied to this schedule', JSON.stringify(rf))
  const skipped = runs.filter(r => r.outcome === 'skipped')
  check(skipped.length >= 1 && skipped.every(r => ['still_running', 'no_new_data'].includes(r.reason)),
        'DB: later minutes were skipped with a reason (still running / no new data), not re-launched',
        skipped.map(r => r.reason).join(','))
  check(runs.filter(r => r.outcome === 'launched').length === 1, 'DB: exactly one run was launched')

  // Pause it, then prove the scheduler leaves it alone.
  await openScheduleFor(S.daily)
  await page.getByLabel('Programación activada').uncheck()
  await btn('Actualizar programación', true).click()
  await rowSettles(SCHED_SQL(S.daily), r => r?.enabled === false)
  const nAtPause = await count(`SELECT count(*) AS n FROM schedule_runs WHERE schedule_id = '${s.id}'`)
  await page.waitForTimeout(150000)
  check(await count(`SELECT count(*) AS n FROM schedule_runs WHERE schedule_id = '${s.id}'`) === nAtPause,
        'DB: a paused schedule does not fire (2.5 min, no new run)')

  // The history on screen is the database's.
  await go('/automatizacion')
  // (The heading is upper-cased by CSS, so match the DOM text, not innerText.)
  check(await appears(page.getByText('Últimas corridas programadas', { exact: true }), 20000),
        'the screen shows "Últimas corridas programadas"')
  const hist = (await api('GET', '/schedules/history?limit=10')).json.data
  // Company-wide: runs of schedules deleted earlier stay in the history too.
  const fromDb = await count(`SELECT count(*) AS n FROM schedule_runs WHERE tenant_id = %(t)s AND outcome <> 'launched'`) +
                 await count(`SELECT count(*) AS n FROM jobs WHERE tenant_id = %(t)s AND created_by = 'scheduler'`)
  check(hist.length === Math.min(10, fromDb), 'the history lists every scheduler job and every skipped run', `${hist.length} vs ${fromDb}`)
  const skipText = { still_running: 'La ejecución anterior seguía en curso.', no_new_data: 'Sin datos nuevos desde la última actualización exitosa.' }
  const firstSkip = hist.find(h => h.reason)
  check(!!firstSkip && await textAppears(`no se ejecutó`, 5000) && await textAppears(skipText[firstSkip.reason], 5000) &&
        await textAppears(shownAt(firstSkip.created_at, tz), 5000),
        'a skipped run reads "no se ejecutó" with its reason and its time in the company zone',
        firstSkip ? `${firstSkip.reason} ${shownAt(firstSkip.created_at, tz)}` : 'none')
  // Clean up: delete it, as a user.
  await openScheduleFor(S.daily)
  await btn('Eliminar', true).click()
  await confirmDialog('Confirmar')
  check(await until(async () => !(await one(SCHED_SQL(S.daily))), { timeout: 20000 }), 'DB: the schedule is deleted at the end')
})

group('browser health')
check(pageErrors.length === 0, 'no uncaught page errors during the whole walk', pageErrors.join(' | '))
check(serverErrors.length === 0, 'no 5xx responses', [...new Set(serverErrors)].slice(0, 6).join(' | '))

exitCode = report()
await browser.close()
process.exit(exitCode)
