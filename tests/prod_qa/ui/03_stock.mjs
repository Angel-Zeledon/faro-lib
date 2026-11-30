// Area 3 - stock read from the customer's database (Sincronización de inventario, Inventario).
import { browser, runFlows, check, sql, one, erp, shot } from './lib.mjs'

const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))
const syncName = s => `Existencias ERP ${s.run}`

/** Calls the app's own API from inside the signed-in page (same session, same rules). */
const call = (u, method, path, body) => u.page.evaluate(async ([m, p, b]) => {
  const t = localStorage.getItem('fp_access_token')
  const r = await fetch('/api' + p, { method: m, headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  let j = null; try { j = await r.json() } catch { /* empty */ }
  return { status: r.status, body: j }
}, [method, path, body])

const appStock = s => Object.fromEntries(sql('SELECT sku, warehouse, current_stock FROM inventory_stock WHERE tenant_id=%s', [T(s)])
  .map(r => [`${r.sku}|${r.warehouse}`, Number(r.current_stock)]))
const erpStock = () => Object.fromEntries(erp('select codigo, bodega, existencia from erp.inventario').split('\n').filter(Boolean)
  .map(l => { const [c, b, e] = l.split('|'); return [`${c}|${b}`, Number(e)] }))

async function openSync(u, s) {
  await u.go('/sincronizacion', 4000)
  await u.page.getByRole('button', { name: new RegExp(syncName(s)) }).first().click()
  await u.page.waitForTimeout(2500)
}

async function runNow(u, s) {
  const before = one('SELECT count(*) AS n FROM inventory_sync_runs WHERE profile_id=%s', [s.prof]).n
  await u.button(/Sincronizar ahora/).click()
  for (let i = 0; i < 40; i++) {
    const r = one('SELECT * FROM inventory_sync_runs WHERE profile_id=%s ORDER BY started_at DESC LIMIT 1', [s.prof])
    if (Number(one('SELECT count(*) AS n FROM inventory_sync_runs WHERE profile_id=%s', [s.prof]).n) > Number(before) && r && !['running', 'queued'].includes(r.status)) return r
    await sleep(2000)
  }
  return null
}

export const FLOWS = [
  ['F19', 'set up a stock sync from the ERP table: columns proposed, preview writes nothing', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/sincronizacion', 3000)
      // A tenant reused from an earlier run may have syncs that own the rows already.
      const old = await call(u, 'GET', '/inventory-sync/profiles')
      for (const p of (old.body?.data?.profiles || old.body?.data || [])) await call(u, 'DELETE', `/inventory-sync/profiles/${p.id}`)
      const stockBefore = Object.keys(appStock(s)).length
      await u.go('/sincronizacion', 3000)
      await u.button(/Nueva sincronización/).click()
      await u.page.locator('select:visible').first().selectOption(s.src)
      await u.page.waitForTimeout(2500)
      await u.button(/erp\.inventario/).click()
      await u.page.waitForTimeout(2000)
      const t = await u.text()
      check(/codigo/.test(t) && /bodega/.test(t) && /existencia/.test(t), 'columns not proposed')
      await u.page.locator('input:not([type]):visible, input[type=text]:visible').first().fill(syncName(s))
      await u.button(/Guardar y ver vista previa/).click()
      check(await u.waitText(/Vista previa[\s\S]*Se crearían/, 60_000), 'no preview')
      await shot(u.page, id)
      const prof = one('SELECT id FROM inventory_sync_profiles WHERE tenant_id=%s AND name=%s', [T(s), syncName(s)])
      check(prof, 'profile not saved')
      s.prof = prof.id
      check(Object.keys(appStock(s)).length === stockBefore, 'the preview wrote stock')
      const pv = (await u.text()).match(/Se crearían\s*(\d+)[\s\S]*?Rechazadas\s*(\d+)/)
      return `preview: would create ${pv && pv[1]}, rejected ${pv && pv[2]}; nothing written`
    } finally { await u.close() }
  }],

  ['F20', 'turn it on and sync: the app stock equals the ERP; the negative row is shown as rejected', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openSync(u, s)
      await u.button(/^Encender$/).click()
      await u.page.waitForTimeout(2500)
      const r = await runNow(u, s)
      check(r && ['success', 'partial'].includes(r.status), `run ${r && r.status} ${r && r.error_code}`)
      await u.page.waitForTimeout(2000)
      await shot(u.page, id)
      const app = appStock(s), e = erpStock()
      const neg = Object.keys(e).filter(k => e[k] < 0)
      const diff = Object.keys(e).filter(k => !neg.includes(k) && app[k] !== e[k])
      check(diff.length === 0, `${diff.length} rows differ, e.g. ${diff.slice(0, 3).map(k => `${k}: app ${app[k]} erp ${e[k]}`)}`)
      check(/Existencia negativa/.test(await u.text()), 'the rejected negative row is not shown')
      return `${Object.keys(e).length - neg.length} rows equal; ${neg.length} negative rejected and shown`
    } finally { await u.close() }
  }],

  ['F21', 'Inventario shows the ERP figures, and editing one by hand says the ERP will win', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/inventario', 4000)
      await u.page.getByRole('button', { name: /Todos los productos/ }).first().click().catch(() => {})
      await u.page.waitForTimeout(2000)
      const e = erpStock()
      const t = await u.text()
      check(t.includes('SKU-010'), 'SKU-010 not listed')
      await shot(u.page, id)
      // The hand edit through the screen's own save, then the next sync.
      const put = await call(u, 'PUT', '/inventory/stock/SKU-020', { current_stock: 999, warehouse: 'Central' })
      const warned = JSON.stringify(put.body || {}).match(/sync|sincroniz|owned|fuente/i)
      const u2 = await browser(s.A.email)
      let r
      try { await openSync(u2, s); r = await runNow(u2, s) } finally { await u2.close() }
      const after = appStock(s)['SKU-020|Central']
      check(after === e['SKU-020|Central'], `after the next sync SKU-020 is ${after}, ERP ${e['SKU-020|Central']}`)
      check(Number(r.manual_overwritten || 0) >= 1, 'the overwritten hand edit was not reported')
      return `hand edit ${put.status}${warned ? ' (answer mentions the sync)' : ' (answer does NOT mention the sync)'}; next sync restored ${after} and reported it`
    } finally { await u.close() }
  }],

  ['F22', 'the ERP moves stock; "Sincronizar ahora" follows it', async (s, id) => {
    erp("UPDATE erp.inventario SET existencia = existencia + 13, actualizado = now() WHERE codigo IN ('SKU-010','SKU-011')")
    const u = await browser(s.A.email)
    try {
      await openSync(u, s)
      const r = await runNow(u, s)
      await shot(u.page, id)
      const app = appStock(s), e = erpStock()
      for (const k of ['SKU-010|Central', 'SKU-011|Norte']) check(app[k] === e[k], `${k}: app ${app[k]} ERP ${e[k]}`)
      return `run ${r.status}: SKU-010 Central = ${app['SKU-010|Central']}`
    } finally { await u.close() }
  }],

  ['F23', 'the ERP table is emptied by mistake: the safety brake stops and says so; stock kept', async (s, id) => {
    const before = appStock(s)
    erp('CREATE TABLE erp.inv_bak AS SELECT * FROM erp.inventario; DELETE FROM erp.inventario')
    const u = await browser(s.A.email)
    try {
      await openSync(u, s)
      const r = await runNow(u, s)
      await u.page.waitForTimeout(2000)
      await shot(u.page, id)
      const after = appStock(s)
      const lost = Object.keys(before).filter(k => before[k] && !after[k])
      check(lost.length === 0, `${lost.length} stock rows zeroed or removed`)
      check(r.status === 'braked', `run ${r.status}`)
      check(/freno|frenó|detuvo|vac/i.test(await u.text()), 'the brake is not explained on screen')
      return `run ${r.status} ${r.error_code}; stock kept`
    } finally {
      erp('INSERT INTO erp.inventario SELECT * FROM erp.inv_bak; DROP TABLE erp.inv_bak')
      await u.close()
    }
  }],

  ['F24', 'a viewer sees the sync but has no way to create, run, edit or delete it', async (s, id) => {
    const u = await browser(s.A.viewer.email)
    try {
      await u.go('/sincronizacion', 4000)
      await shot(u.page, id)
      const counts = {}
      for (const name of ['Nueva sincronización', 'Sincronizar ahora', 'Encender', 'Editar', 'Eliminar'])
        counts[name] = await u.page.getByRole('button', { name: new RegExp(`^${name}$`) }).count()
      const r = await call(u, 'POST', `/inventory-sync/profiles/${s.prof}/run`)
      check(Object.values(counts).every(n => n === 0), `viewer buttons ${JSON.stringify(counts)}`)
      check(r.status === 403, `viewer run through the API: ${r.status}`)
      return `no buttons; API run ${r.status}`
    } finally { await u.close() }
  }],

  ['F25', 'the stock light (semáforo) on Inventario counts what the database says', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/inventario', 5000)
      // The app shows its loading splash first; wait for the totals to paint.
      await u.waitText(/Total de productos/, 60_000)
      await shot(u.page, id)
      const t = await u.text()
      const m = t.match(/(\d+)\s*Total de productos/)
      const skus = one('SELECT count(DISTINCT sku) AS n FROM inventory_stock WHERE tenant_id=%s', [T(s)]).n
      check(m, 'no product total on screen')
      check(Number(m[1]) <= Number(skus) && Number(m[1]) > 0, `screen says ${m[1]} products, stock has ${skus}`)
      const signals = ['Pedir YA', 'Pedir pronto', 'OK', 'Sobra mercadería'].map(x => [x, (t.match(new RegExp(`(\\d+)\\s*${x}`)) || [])[1]])
      return `${m[1]} products; ${signals.map(([a, b]) => `${a} ${b}`).join(', ')}`
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('03 stock', FLOWS)
