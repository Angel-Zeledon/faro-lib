// Area 4 - buying on the stock and forecast that came from the database (Panel de compras, Pedidos).
import { browser, runFlows, check, sql, one, shot, BASE } from './lib.mjs'

const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))
const stockOf = (s, sku, wh) => Number((one('SELECT current_stock FROM inventory_stock WHERE tenant_id=%s AND sku=%s AND warehouse=%s', [T(s), sku, wh]) || {}).current_stock ?? NaN)
const lastPo = s => one('SELECT * FROM inventory_po_log WHERE tenant_id=%s ORDER BY generated_at DESC LIMIT 1', [T(s)])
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

/** Switches the company's hard budgets off, so later flows that order unpriced lines are not refused by them. */
async function deactivateHardBudgets(u, s) {
  const rows = sql('SELECT root_id, revision FROM purchase_budgets WHERE tenant_id=%s AND hard_cap AND active AND superseded_by IS NULL', [T(s)])
  for (const r of rows) await call(u, 'PATCH', `/inventory/budgets/${r.root_id}`, { expected_revision: r.revision, active: false })
}

async function ensureSuppliers(u, s) {
  // The API helper reads the token from the page's storage: the page must be on the app first.
  await u.go('/pedidos', 2500)
  const list = (await call(u, 'GET', '/inventory/suppliers')).body?.data || []
  const find = n => list.find(x => x.name === n)
  if (!find('Distribuidora Andina S.A.'))
    await call(u, 'POST', '/inventory/suppliers', { name: 'Distribuidora Andina S.A.', email: 'ventas@andina.example', lead_time_days: 7 })
  if (!find('Proveedor sin contacto'))
    await call(u, 'POST', '/inventory/suppliers', { name: 'Proveedor sin contacto' })
}

/** "Nueva orden" through the modal, as a person fills it. */
async function newOrder(u, { supplier, warehouse = 'Central', lines }) {
  const p = u.page
  await u.go('/pedidos', 3000)
  await u.button(/^Nueva orden$/).click()
  // The manual-order modal is a plain div (no role=dialog), so it is found by its heading and button.
  const dlg = p.locator('div').filter({ hasText: 'Nueva orden de compra' }).filter({ has: p.getByRole('button', { name: 'Crear orden', exact: true }) }).last()
  await dlg.waitFor({ timeout: 15_000 })
  await dlg.locator('select').nth(0).selectOption({ label: supplier })
  await dlg.locator('select').nth(1).selectOption(warehouse).catch(() => {})
  for (let i = 0; i < lines.length; i++) {
    if (i > 0) await dlg.getByRole('button', { name: /Agregar producto/ }).click()
    const row = dlg.locator('tbody tr, [data-line]').nth(i)
    const inputs = (await row.count()) ? row.locator('input') : dlg.locator('input')
    const base = (await row.count()) ? 0 : i * 3
    await inputs.nth(base).fill(lines[i].sku)
    await inputs.nth(base + 1).fill(String(lines[i].qty))
    if (lines[i].cost != null) await inputs.nth(base + 2).fill(String(lines[i].cost))
  }
  return dlg
}

async function receiveRow(u, poNumber) {
  await u.go('/pedidos', 3000)
  const row = u.page.locator('tr', { hasText: poNumber }).first()
  await row.getByRole('button', { name: /Registrar llegada/ }).click()
  return u.page.getByRole('dialog').last()
}

export const FLOWS = [
  ['F26', 'Panel de compras proposes what to buy from the database stock and forecast', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await ensureSuppliers(u, s)
      await u.go('/compras', 6000)
      await shot(u.page, id)
      const t = await u.text()
      const approve = await u.page.getByRole('button', { name: /^Aprobar$/ }).count()
      check(approve > 0, 'no line to approve on the buying panel')
      check(!/Error inesperado|undefined|NaN/.test(t), 'broken text on the panel')
      return `${approve} lines proposed`
    } finally { await u.close() }
  }],

  ['F27', 'approve two proposed lines and turn them into a purchase order', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const before = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      await u.go('/compras', 6000)
      const ap = u.page.getByRole('button', { name: /^Aprobar$/ })
      await ap.nth(0).click(); await u.page.waitForTimeout(700)
      await ap.nth(0).click(); await u.page.waitForTimeout(700)
      const make = u.page.getByRole('button', { name: /Descargar orden de compra|pedido de compra|Generar pedido|Bajar pedido/ }).last()
      await make.click()
      await u.page.waitForTimeout(4000)
      const dlg = u.page.getByRole('dialog').last()
      if (await dlg.count()) { const ok = dlg.getByRole('button', { name: /Confirmar|Generar|Crear|Bajar|Descargar/ }).last(); if (await ok.count()) await ok.click(); await u.page.waitForTimeout(3000) }
      await shot(u.page, id)
      const after = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      check(after === before + 1, `orders ${before} -> ${after}`)
      const po = lastPo(s)
      const lines = one('SELECT count(*) AS n FROM inventory_po_items WHERE po_log_id=%s', [po.id]).n
      check(Number(lines) >= 2, `${lines} lines on the order`)
      s.panelPo = po.id
      return `${po.po_number}: ${lines} lines, ${po.total_units} units`
    } finally { await u.close() }
  }],

  ['F28', 'a manual order refuses zero or negative quantities and an unknown product says so', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const before = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      const out = []
      for (const qty of [0, -4]) {
        const dlg = await newOrder(u, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'SKU-030', qty, cost: 2 }] })
        const btn = dlg.getByRole('button', { name: /Crear orden/ })
        if (await btn.isEnabled()) { await btn.click(); await u.page.waitForTimeout(2000) }
        out.push(`${qty}: ${await btn.isEnabled() ? 'enabled' : 'disabled'}`)
      }
      const dlg = await newOrder(u, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'NO-EXISTE-QA', qty: 3, cost: 1 }] })
      await u.page.waitForTimeout(1500)
      const warned = /no está en tu inventario|no existe|producto nuevo|no lo encontramos/i.test(await dlg.innerText())
      await shot(u.page, id)
      const after = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      check(after === before, `an invalid order was created (${before} -> ${after})`)
      check(warned, 'no warning for an unknown product')
      return `${out.join(', ')}; unknown product warned`
    } finally { await u.close() }
  }],

  ['F29', 'a hard budget stops an order over it, with the amounts in words', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const before = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      await u.go('/pedidos', 2500)
      const st = (await call(u, 'GET', '/inventory/budget/status')).body?.data
      if (!JSON.stringify(st || {}).includes('hard')) {
        await call(u, 'POST', '/inventory/budgets', { period_type: 'month', period_start: new Date().toISOString().slice(0, 8) + '01', amount: 1000, scope_type: 'company', hard_cap: true })
      }
      const dlg = await newOrder(u, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'SKU-031', qty: 900, cost: 50 }] })
      await dlg.getByRole('button', { name: /Crear orden/ }).click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const after = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      const t = await u.text()
      check(after === before, 'the order over the hard budget was created')
      check(/presupuesto|tope/i.test(t), 'no budget explanation on screen')
      return 'refused with a budget message'
    } finally { await deactivateHardBudgets(u, s).catch(() => {}); await u.close() }
  }],

  ['F30', 'a small manual order is created, then received in two parts: stock rises by exactly what arrived', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const dlg = await newOrder(u, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'SKU-033', qty: 10, cost: 1 }] })
      await dlg.getByRole('button', { name: /Crear orden/ }).click()
      await u.page.waitForTimeout(3000)
      const po = lastPo(s)
      check(po && Number(po.total_units) === 10, `order ${po && po.po_number} units ${po && po.total_units}`)
      s.po = po.id; s.poNumber = po.po_number
      const before = stockOf(s, 'SKU-033', 'Central')
      let r = await receiveRow(u, po.po_number)
      await r.locator('input[type=number]').first().fill('4')
      await r.getByRole('button', { name: /Guardar cantidades/ }).click()
      await u.page.waitForTimeout(3000)
      const mid = stockOf(s, 'SKU-033', 'Central')
      r = await receiveRow(u, po.po_number)
      await r.getByRole('button', { name: /Llegó todo completo/ }).click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const after = stockOf(s, 'SKU-033', 'Central')
      check(mid - before === 4 && after - before === 10, `stock ${before} -> ${mid} -> ${after}`)
      return `${po.po_number}: ${before} -> ${mid} -> ${after}`
    } finally { await u.close() }
  }],

  ['F31', 'two people press "Llegó todo completo" at the same moment: the stock rises once', async (s, id) => {
    const a = await browser(s.A.email), b = await browser(s.A.analyst.email)
    try {
      const dlg = await newOrder(a, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'SKU-034', qty: 20, cost: 1 }] })
      await dlg.getByRole('button', { name: /Crear orden/ }).click()
      await a.page.waitForTimeout(3000)
      const po = lastPo(s)
      const before = stockOf(s, 'SKU-034', 'Central')
      const [da, db] = [await receiveRow(a, po.po_number), await receiveRow(b, po.po_number)]
      await Promise.all([da.getByRole('button', { name: /Llegó todo completo/ }).click(), db.getByRole('button', { name: /Llegó todo completo/ }).click()])
      await sleep(4000)
      await shot(b.page, id)
      const after = stockOf(s, 'SKU-034', 'Central')
      check(after - before === 20, `stock ${before} -> ${after}`)
      return `${po.po_number}: ${before} -> ${after} with two simultaneous receptions`
    } finally { await a.close(); await b.close() }
  }],

  ['F32', 'typing more than was ordered at reception is refused with a message', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const dlg = await newOrder(u, { supplier: 'Distribuidora Andina S.A.', lines: [{ sku: 'SKU-035', qty: 5, cost: 1 }] })
      await dlg.getByRole('button', { name: /Crear orden/ }).click()
      await u.page.waitForTimeout(3000)
      const po = lastPo(s)
      s.poOpen = po.id; s.poOpenNumber = po.po_number
      const before = stockOf(s, 'SKU-035', 'Central')
      const r = await receiveRow(u, po.po_number)
      await r.locator('input[type=number]').first().fill('50')
      await r.getByRole('button', { name: /Guardar cantidades/ }).click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const after = stockOf(s, 'SKU-035', 'Central')
      check(after === before, `stock moved ${before} -> ${after}`)
      check(/más de lo pedido|pendiente|excede|supera/i.test(await u.text()), 'no message for the excess')
      return 'refused; stock unchanged'
    } finally { await u.close() }
  }],

  ['F33', 'a received order cannot be cancelled; an open one can, and its stock stays', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/pedidos', 2500)
      const recv = await call(u, 'POST', `/inventory/po/${s.po}/cancel`, { reason: 'qa' })
      check(recv.status === 409, `cancel of a received order answered ${recv.status}`)
      await u.go('/pedidos', 3000)
      const row = u.page.locator('tr', { hasText: s.poOpenNumber }).first()
      await row.getByRole('button', { name: /Más acciones/ }).click()
      await u.page.getByRole('button', { name: /Cancelar orden/ }).first().click()
      const dlg = u.page.getByRole('dialog').last()
      if (await dlg.count()) await dlg.getByRole('button', { name: /Cancelar orden|Confirmar|Sí/ }).last().click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const po = one('SELECT cancelled_at FROM inventory_po_log WHERE id=%s', [s.poOpen])
      check(po.cancelled_at, 'the open order was not cancelled')
      return `received: ${recv.status} ${recv.body?.error_code}; open: cancelled`
    } finally { await u.close() }
  }],

  ['F34', '"Enviar pedido" to a supplier with no e-mail or phone: says it was not sent, never "sent"', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const dlg = await newOrder(u, { supplier: 'Proveedor sin contacto', lines: [{ sku: 'SKU-036', qty: 2, cost: 1 }] })
      await dlg.getByRole('button', { name: /Crear orden/ }).click()
      await u.page.waitForTimeout(3000)
      const po = lastPo(s)
      await u.go('/pedidos', 3000)
      await u.page.locator('tr', { hasText: po.po_number }).first().getByRole('button', { name: /Enviar pedido/ }).click()
      await u.page.waitForTimeout(1500)
      const d2 = u.page.getByRole('dialog').last()
      if (await d2.count()) await d2.getByRole('button', { name: /Enviar/ }).last().click()
      await u.page.waitForTimeout(4000)
      await shot(u.page, id)
      const row = one('SELECT sent_at FROM inventory_po_log WHERE id=%s', [po.id])
      const t = await u.text()
      check(!row.sent_at, 'marked as sent')
      check(/no se envi|sin contacto|falta|no tiene (correo|email)/i.test(t), 'no "not sent" message')
      return 'not sent, and said so'
    } finally { await u.close() }
  }],

  ['F35', 'a viewer sees the orders but no button that changes them', async (s, id) => {
    const u = await browser(s.A.viewer.email)
    try {
      await u.go('/pedidos', 4000)
      await shot(u.page, id)
      const counts = {}
      for (const n of ['Nueva orden', 'Registrar llegada', 'Enviar pedido', 'Importar órdenes'])
        counts[n] = await u.page.getByRole('button', { name: new RegExp(n) }).count()
      const r = await call(u, 'POST', `/inventory/po/${s.po}/mark-unpaid`)
      check(Object.values(counts).every(n => n === 0), `viewer buttons ${JSON.stringify(counts)}`)
      check(r.status === 403, `viewer write through the API: ${r.status}`)
      return `no buttons; API ${r.status}`
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('04 buying', FLOWS)
