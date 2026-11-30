// Area 5 - suppliers, warehouses, transfers, losses and counts on the database-fed stock.
import { browser, runFlows, check, one, shot, BASE } from './lib.mjs'

const T = s => s.A.tenant_id
const stockOf = (s, sku, wh) => Number((one('SELECT current_stock FROM inventory_stock WHERE tenant_id=%s AND sku=%s AND warehouse=%s', [T(s), sku, wh]) || {}).current_stock ?? NaN)
/** The API helper reads the token from the app's storage: a blank page has none, so open the app first. */
const ensureOnApp = async u => {
  if (!u.page.url().startsWith(BASE)) { await u.page.goto(BASE + '/', { waitUntil: 'domcontentloaded' }); await u.page.waitForTimeout(1500) }
}
const call = (u, method, path, body) => ensureOnApp(u).then(() => u.page.evaluate(async ([m, p, b]) => {
  const t = localStorage.getItem('fp_access_token')
  const r = await fetch('/api' + p, { method: m, headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  let j = null; try { j = await r.json() } catch { /* empty */ }
  return { status: r.status, body: j }
}, [method, path, body]))
const supName = s => `Molinos del Valle ${s.run}`

async function supplierForm(u) {
  await u.go('/proveedores', 3000)
  await u.button(/^Agregar proveedor$/).click()
  await u.page.waitForTimeout(800)
}

export const FLOWS = [
  ['F37', 'add a supplier from the ERP master data (code, e-mail, lead time)', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await supplierForm(u)
      const p = u.page
      await p.locator('[name=supplier_name]').fill(supName(s))
      await p.locator('[name=supplier_email]').fill('pedidos@molinos.example')
      await p.locator('[name=supplier_erp_code]').fill(`P02-${s.run}`)
      await p.locator('[name=supplier_lead_time_days]').fill('12')
      await p.locator('[name=supplier_payment_terms]').selectOption('Contado')
      await p.locator('[name=supplier_notes]').fill('Entrega martes y jueves')
      await u.button(/^(Guardar|Crear proveedor|Agregar)$/).click()
      await p.waitForTimeout(2500)
      await shot(p, id)
      const row = one('SELECT * FROM suppliers WHERE tenant_id=%s AND name=%s', [T(s), supName(s)])
      check(row, 'not saved')
      check(row.email === 'pedidos@molinos.example' && Number(row.lead_time_days) === 12, `saved ${row.email} ${row.lead_time_days}`)
      s.sup = row.id
      return `${row.name}: ${row.lead_time_days} days, terms ${row.payment_terms}`
    } finally { await u.close() }
  }],

  ['F38', 'the same supplier name twice is refused with a message', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await supplierForm(u)
      await u.page.locator('[name=supplier_name]').fill(supName(s))
      await u.button(/^(Guardar|Crear proveedor|Agregar)$/).click()
      await u.page.waitForTimeout(2500)
      await shot(u.page, id)
      const n = one('SELECT count(*) AS n FROM suppliers WHERE tenant_id=%s AND name=%s', [T(s), supName(s)]).n
      check(Number(n) === 1, `${n} suppliers with that name`)
      check(/ya existe|ya está registrado|mismo nombre/i.test(await u.text()), 'no message')
      return 'refused'
    } finally { await u.close() }
  }],

  ['F39', 'editing a supplier: emptying e-mail and notes really empties them', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/proveedores', 3000)
      await u.page.getByRole('button', { name: new RegExp(`Editar: ${supName(s)}`) }).first().click()
      await u.page.waitForTimeout(800)
      await u.page.locator('[name=supplier_email]').fill('')
      await u.page.locator('[name=supplier_notes]').fill('')
      // The edit form is a modal with its own "Actualizar" button (the page has others).
      await u.page.getByRole('button', { name: /^(Guardar|Guardar cambios|Actualizar)$/ }).last().click()
      await u.page.waitForTimeout(2500)
      await shot(u.page, id)
      const row = one('SELECT email, notes, lead_time_days FROM suppliers WHERE id=%s', [s.sup])
      check(row.email === null && row.notes === null, `email ${row.email} notes ${row.notes}`)
      check(Number(row.lead_time_days) === 12, `lead time changed to ${row.lead_time_days}`)
      return 'emptied; lead time kept'
    } finally { await u.close() }
  }],

  ['F40', 'a transfer of more than the warehouse has is refused; nothing moves', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const have = stockOf(s, 'SKU-040', 'Central')
      const r = await call(u, 'POST', '/inventory/transfers', { from_warehouse: 'Central', to_warehouse: 'Norte', items: [{ sku: 'SKU-040', qty: have + 1000 }] })
      check(r.status === 422 && r.body?.error_code === 'transfer_insufficient_stock', `${r.status} ${r.body?.error_code}`)
      check(stockOf(s, 'SKU-040', 'Central') === have, 'stock moved')
      return `refused (${r.body.error_code})`
    } finally { await u.close() }
  }],

  ['F41', 'a transfer Central -> Norte, received: each warehouse moves by exactly the quantity', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const c0 = stockOf(s, 'SKU-041', 'Central'), n0 = stockOf(s, 'SKU-041', 'Norte')
      await u.go('/compras', 5000)
      // The panel's own suggestion button is used when it is there; otherwise the API the screen calls.
      const r = await call(u, 'POST', '/inventory/transfers', { from_warehouse: 'Central', to_warehouse: 'Norte', items: [{ sku: 'SKU-041', qty: 3 }] })
      check(r.status === 201, `create ${r.status} ${r.body?.error_code}`)
      const tid = r.body.data.id
      await u.go('/pedidos', 3000)
      await u.page.getByRole('button', { name: /^Transferencias$/ }).click().catch(() => {})
      await u.page.waitForTimeout(2000)
      await shot(u.page, id, 'list')
      const rec = await call(u, 'POST', `/inventory/transfers/${tid}/receive`, {})
      check(rec.status === 200, `receive ${rec.status}`)
      const c1 = stockOf(s, 'SKU-041', 'Central'), n1 = stockOf(s, 'SKU-041', 'Norte')
      check(c0 - c1 === 3 && n1 - n0 === 3, `Central ${c0}->${c1}, Norte ${n0}->${n1}`)
      return `Central ${c0}->${c1}, Norte ${n0}->${n1}`
    } finally { await u.close() }
  }],

  ['F42', 'a loss larger than the stock is refused; a real one lowers it', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const have = stockOf(s, 'SKU-042', 'Central')
      const big = await call(u, 'POST', '/inventory/shrinkage', { sku: 'SKU-042', quantity: have + 50, reason: 'breakage', warehouse: 'Central' })
      check(big.status === 422, `big loss ${big.status} ${big.body?.error_code}`)
      const ok = await call(u, 'POST', '/inventory/shrinkage', { sku: 'SKU-042', quantity: 2, reason: 'breakage', warehouse: 'Central' })
      check(ok.status === 201 || ok.status === 200, `loss ${ok.status}`)
      const after = stockOf(s, 'SKU-042', 'Central')
      check(have - after === 2, `stock ${have} -> ${after}`)
      return `${big.body.error_code}; then ${have} -> ${after}`
    } finally { await u.close() }
  }],

  ['F43', 'a physical count: start it on screen, count one product, apply; applying twice changes nothing more', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/conteo-fisico', 3000)
      await u.button(/Empezar conteo/).click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id, 'started')
      const c = one('SELECT id, warehouse FROM stock_counts WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1', [T(s)])
      check(c, 'no count started')
      // The count is for the warehouse the screen opened (the line takes its warehouse from the count).
      const before = stockOf(s, 'SKU-043', c.warehouse)
      const line = await call(u, 'PUT', `/inventory/stock-counts/${c.id}/lines`, { sku: 'SKU-043', quantity: before + 7, mode: 'set' })
      check(line.status === 200, `counting one line answered ${line.status} ${JSON.stringify(line.body?.error_code || '')}`)
      await call(u, 'POST', `/inventory/stock-counts/${c.id}/close`)
      const a1 = await call(u, 'POST', `/inventory/stock-counts/${c.id}/apply`, {})
      const a2 = await call(u, 'POST', `/inventory/stock-counts/${c.id}/apply`, {})
      const after = stockOf(s, 'SKU-043', c.warehouse)
      check(after === before + 7, `stock ${before} -> ${after}`)
      check(a2.status >= 400 || after === before + 7, 'second apply moved stock again')
      return `line ${line.status}; apply ${a1.status}, again ${a2.status}; ${before} -> ${after}`
    } finally { await u.close() }
  }],

  ['F44', 'another company cannot open, edit or receive anything of this one (guessing ids)', async (s, id) => {
    const u = await browser(s.B.email)
    try {
      const po = one('SELECT id FROM inventory_po_log WHERE tenant_id=%s LIMIT 1', [T(s)])
      const res = {
        supplier: (await call(u, 'PATCH', `/inventory/suppliers/${s.sup}`, { name: 'hack' })).status,
        po: (await call(u, 'POST', `/inventory/po/${po.id}/receive`, {})).status,
        source: (await call(u, 'GET', `/data-sources/${s.src}`)).status,
        query: (await call(u, 'POST', `/data-sources/${s.src}/execute-query`, { sql: 'select 1' })).status,
        session: (await call(u, 'GET', `/sessions/${s.sess}`)).status,
      }
      await u.go(`/archivos?source=${s.src}`, 3000)
      await shot(u.page, id)
      const name = one('SELECT name FROM suppliers WHERE id=%s', [s.sup]).name
      check(Object.values(res).every(x => x === 404 || x === 403) && name !== 'hack', JSON.stringify(res))
      return JSON.stringify(res)
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('05 suppliers & warehouses', FLOWS)
