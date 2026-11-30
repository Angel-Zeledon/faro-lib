// Area 2 - forecasting from the customer's database (Mis ventas, Pronósticos, Historial).
import { browser, runFlows, check, sql, one, erp, shot, secret, RUN } from './lib.mjs'
import { join } from 'node:path'

const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))
const sourceName = s => `ERP cliente ${s.run}`
const HOST = process.env.QA_CLIENT_DB_HOST || '179.236.228.223'
const PORT = process.env.QA_CLIENT_DB_PORT || '6543'

// Same form as 01_sources.mjs (the customer Postgres, TLS verify-ca).
async function fillDb(u, { name, password }) {
  const p = u.page
  await p.locator('input[name=name]').fill(name)
  await p.locator('select[name=engine]').selectOption('postgresql').catch(() => {})
  await p.locator('input[name=host]').fill(HOST)
  await p.locator('input[name=port]').fill(String(PORT))
  await p.locator('input[name=database]').fill('postgres')
  await p.locator('input[name=username]').fill('stockai_ro')
  await p.locator('input[name=password]').fill(password)
  await p.locator('select[name=ssl_mode]').selectOption('verify-ca')
  await p.locator('input[type=file]').last().setInputFiles(join(RUN, 'ca.crt'))
}

async function useDataset(u, name, { weekly = true } = {}) {
  const p = u.page
  await u.go('/ventas', 3000)
  await u.button(/Usar un archivo ya subido/).click()
  await p.waitForTimeout(1500)
  if (weekly) {
    await p.getByText(/^Opciones/).first().click().catch(() => {})
    await p.waitForTimeout(600)
    await p.getByRole('button', { name: /^Semanal$/ }).first().click().catch(() => {})
  }
  await p.getByText(name, { exact: false }).first().locator('xpath=ancestor::*[.//button][1]').getByRole('button', { name: 'Usar' }).click()
}

async function waitJob(sessionId, minutes) {
  const end = Date.now() + minutes * 60_000
  while (Date.now() < end) {
    const j = one('SELECT status FROM jobs WHERE session_id=%s ORDER BY created_at DESC LIMIT 1', [sessionId])
    if (j && ['COMPLETED', 'FAILED'].includes(j.status)) return j.status
    await sleep(20_000)
  }
  return 'TIMEOUT'
}

export const FLOWS = [
  ['F12', 'train a forecast from the live (database) sales, weekly', async (s, id) => {
    const busy = one("SELECT count(*) AS n FROM jobs WHERE status IN ('RUNNING','QUEUED') AND tenant_id <> %s", [T(s)]).n
    check(Number(busy) === 0, `${busy} customer trainings in the queue: not starting one now`)
    const ds = one('SELECT name FROM datasets WHERE id=%s', [s.sync_ds])
    const u = await browser(s.A.email)
    try {
      await useDataset(u, ds.name)
      check(await u.waitText(/Esto se ve bien, continuar|El sistema está aprendiendo/, 120_000), 'the wizard did not read the data')
      const t = await u.text()
      const m = t.match(/Leímos (\d+) productos/)
      await shot(u.page, id, 'read')
      const cont = u.page.getByRole('button', { name: /Esto se ve bien, continuar/ })
      if (await cont.count()) await cont.click()
      check(await u.waitText(/aprendiendo|Entrenando|%/, 120_000), 'training never started')
      await shot(u.page, id)
      const sess = one('SELECT id, granularity FROM sessions WHERE tenant_id=%s AND dataset_id=%s ORDER BY created_at DESC LIMIT 1', [T(s), s.sync_ds])
      const erpSkus = erp('select count(distinct codigo) from erp.ventas')
      // A second training on the same data reuses the confirmed columns and goes
      // straight to "learning": the product count is then checked on the results (F14).
      check(!m || m[1] === erpSkus, `wizard read ${m && m[1]} products, ERP has ${erpSkus}`)
      check(sess, 'no session on the live dataset')
      s.sess = sess.id
      s.erpSkus = Number(erpSkus)
      return `session ${sess.id} on the live dataset; wizard ${m ? m[1] + ' products == ERP' : 'reused the confirmed columns'}`
    } finally { await u.close() }
  }],

  ['F13', 'a messy ERP table becomes a dataset from the editor and the wizard explains every problem', async (s, id) => {
    // Its own connection: the query editor saves the source's query, and the
    // sales sync of sourceName(s) must keep its own query (F15/F16 read it).
    const messyName = `Tienda B ${s.run}`
    const u = await browser(s.A.email)
    try {
      await u.go('/archivos', 2500)
      await u.button(/Nueva fuente de datos/).click()
      await u.page.waitForTimeout(500)
      await u.button(/^Base de datos$/).click()
      await u.page.waitForTimeout(800)
      await fillDb(u, { name: messyName, password: secret('client_db_password') })
      await u.button(/Crear conexión/).click()
      check(await u.waitText(/Conectada/, 60_000), 'no "Conectada" for the messy table source')
      await u.page.waitForTimeout(1500)
      const ed = u.page.locator('.cm-content, textarea').last()
      await ed.click(); await u.page.keyboard.press('Control+A'); await u.page.keyboard.press('Delete')
      await u.page.keyboard.insertText('select * from tienda_b.sales')
      await u.button(/^Ejecutar$/).click()
      await u.page.waitForTimeout(3000)
      await u.button(/Usar como dataset/).click()
      // "Usar como dataset" creates the dataset at once, with no dialog, named
      // after the source plus " (SQL)" (the toast says so).
      check(await u.waitText(/Dataset creado/, 60_000), 'no confirmation')
      for (let i = 0; i < 60 && Number(one("SELECT count(*) AS n FROM jobs WHERE tenant_id=%s AND status IN ('RUNNING','QUEUED')", [T(s)]).n); i++) await sleep(15_000)
      await useDataset(u, `${messyName} (SQL)`, { weekly: false })
      check(await u.waitText(/Leímos|Revisa esto/, 120_000), 'wizard did not read it')
      await shot(u.page, id)
      const t = await u.text()
      const said = ['coma como separador', 'no son números', 'repetidas', 'fecha vacía'].filter(x => t.includes(x))
      check(said.length >= 3, `only explained: ${said.join(', ')}`)
      check(!/Traceback|NaN|undefined/.test(t), 'technical text on screen')
      return `explained: ${said.join(', ')}`
    } finally { await u.close() }
  }],

  ['F14', 'the forecast finishes; Pronósticos shows a product and its level matches what the ERP sells', async (s, id) => {
    const st = await waitJob(s.sess, 45)
    check(st === 'COMPLETED', `training ${st}`)
    // Every product with a real history is forecast (the run's own QA codes have 1-2 days).
    const nSku = Number(one('SELECT count(*) AS n FROM session_results r, jsonb_object_keys(r.forecasts) k WHERE r.session_id=%s', [s.sess]).n)
    const withHistory = Number(erp("select count(*) from (select codigo from erp.ventas group by 1 having count(distinct fecha) >= 8) x"))
    check(nSku >= withHistory, `forecast covers ${nSku} products; the ERP has ${withHistory} with 8+ days of sales`)
    const u = await browser(s.A.email)
    try {
      await u.go('/pronosticos', 5000)
      await u.page.getByPlaceholder(/Buscar productos/).fill('SKU-010').catch(() => {})
      await u.page.waitForTimeout(1500)
      await u.page.getByText('SKU-010', { exact: true }).first().click().catch(() => {})
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const res = await u.page.evaluate(async sid => {
        const t = localStorage.getItem('fp_access_token')
        const r = await fetch(`/api/sessions/${sid}/forecast-series/SKU-010`, { headers: { Authorization: `Bearer ${t}` } })
        return r.json()
      }, s.sess)
      const fc = (res.data.forecast || res.data.predictions || []).map(p => p.value)
      check(fc.length, 'no forecast points')
      const perWeek = fc.reduce((a, b) => a + b, 0) / fc.length
      const sold = Number(erp("select coalesce(sum(cantidad),0)/8.0 from erp.ventas where codigo='SKU-010' and fecha > current_date - 57"))
      const ratio = perWeek / sold
      check(ratio > 0.5 && ratio < 1.8, `forecast ${perWeek.toFixed(0)}/week vs ${sold.toFixed(0)}/week sold`)
      return `${nSku} products forecast (ERP: ${withHistory} with history); SKU-010 ${perWeek.toFixed(0)}/week forecast vs ${sold.toFixed(0)}/week sold (${ratio.toFixed(2)}x)`
    } finally { await u.close() }
  }],

  ['F15', 'new sales in the ERP: "Sincronizar ahora" brings them and the forecast updates by itself', async (s, id) => {
    const code = `QA-F15-${Date.now() % 100000}`
    erp(`INSERT INTO erp.ventas (fecha,codigo,bodega,cantidad,precio) SELECT current_date, codigo, 'Norte', 9, precio FROM erp.productos WHERE codigo IN ('SKU-020','SKU-021')`)
    const before = one('SELECT count(*) AS n FROM schedule_runs WHERE tenant_id=%s', [T(s)]).n
    const u = await browser(s.A.email)
    try {
      await u.go('/archivos', 2500)
      await u.page.getByText(sourceName(s), { exact: true }).first().click()
      await u.page.waitForTimeout(2500)
      await u.button(/Sincronizar ahora/).click()
      check(await u.waitText(/el pronóstico se está actualizando|Ventas actualizadas/, 60_000), 'no "updated" message')
      await shot(u.page, id)
      let run
      for (let i = 0; i < 40; i++) {
        run = one('SELECT * FROM schedule_runs WHERE tenant_id=%s ORDER BY ran_at DESC LIMIT 1', [T(s)])
        if (Number(one('SELECT count(*) AS n FROM schedule_runs WHERE tenant_id=%s', [T(s)]).n) > Number(before)) break
        await sleep(15_000)
      }
      check(run && Number(one('SELECT count(*) AS n FROM schedule_runs WHERE tenant_id=%s', [T(s)]).n) > Number(before), 'no re-forecast within 10 minutes')
      check(run.outcome === 'launched', `re-forecast ${run.outcome} ${run.reason}`)
      const st = await waitJob(run.session_id, 30)
      check(st === 'COMPLETED', `re-forecast ${st}`)
      s.reforecast = run.session_id
      return `re-forecast ${run.session_id} launched by the database change and completed (${code} unused)`
    } finally { await u.close() }
  }],

  ['F16', 'nothing new in the ERP: "Sincronizar ahora" says so and launches nothing', async (s, id) => {
    const before = one("SELECT count(*) AS n FROM schedule_runs WHERE tenant_id=%s AND outcome='launched'", [T(s)]).n
    const u = await browser(s.A.email)
    try {
      await u.go('/archivos', 2500)
      await u.page.getByText(sourceName(s), { exact: true }).first().click()
      await u.page.waitForTimeout(2500)
      await u.button(/Sincronizar ahora/).click()
      check(await u.waitText(/Sin cambios/, 60_000), 'no "Sin cambios"')
      await shot(u.page, id)
      await sleep(60_000)
      const after = one("SELECT count(*) AS n FROM schedule_runs WHERE tenant_id=%s AND outcome='launched'", [T(s)]).n
      check(after === before, `a training was launched with no new data (${before} -> ${after})`)
      return `"Sin cambios"; launched runs stay ${after}`
    } finally { await u.close() }
  }],

  ['F17', 'deleting the database source that forecasts read is refused with an explanation', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/archivos', 2500)
      await u.page.getByText(sourceName(s), { exact: true }).first().click()
      await u.page.waitForTimeout(2000)
      await u.page.getByRole('button', { name: /Eliminar/ }).first().click()
      await u.page.waitForTimeout(800)
      const dlg = u.page.getByRole('dialog').last()
      // The dialog asks 'Eliminar "<name>"?' and its confirm button is "Confirmar".
      if (await dlg.count()) await dlg.getByRole('button', { name: /^Confirmar$/ }).click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const row = one('SELECT id FROM datasets WHERE id=%s', [s.src])
      check(row, 'the source was deleted')
      const t = await u.text()
      check(/pronóstic|usa|en uso|no se puede/i.test(t), 'no explanation on screen')
      return 'refused, source kept'
    } finally { await u.close() }
  }],

  ['F18', 'Historial lists the forecasts; archiving one and restoring it keeps everything', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/historial', 4000)
      const before = one('SELECT count(*) AS n FROM session_results WHERE session_id=%s', [s.sess]).n
      const row = u.page.locator('tr', { hasText: 'Semanal' }).first()
      await row.getByRole('button', { name: /Archivar/ }).first().click()
      await u.page.waitForTimeout(800)
      const dlg = u.page.getByRole('dialog').last()
      if (await dlg.count()) await dlg.getByRole('button', { name: /Archivar/ }).last().click()
      await u.page.waitForTimeout(2500)
      const archived = one('SELECT id FROM sessions WHERE tenant_id=%s AND archived_at IS NOT NULL ORDER BY archived_at DESC LIMIT 1', [T(s)])
      check(archived, 'nothing archived')
      await shot(u.page, id, 'archived')
      const res = await u.page.evaluate(async sid => {
        const t = localStorage.getItem('fp_access_token')
        return (await fetch(`/api/sessions/${sid}/restore`, { method: 'POST', headers: { Authorization: `Bearer ${t}` } })).status
      }, archived.id)
      const after = one('SELECT archived_at FROM sessions WHERE id=%s', [archived.id])
      const kept = one('SELECT count(*) AS n FROM session_results WHERE session_id=%s', [s.sess]).n
      check(res === 200 && after.archived_at === null && kept === before, `restore ${res}, archived_at ${after.archived_at}, results ${before}->${kept}`)
      return `archived ${archived.id} and restored; results kept (${kept})`
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('02 forecast', FLOWS)
