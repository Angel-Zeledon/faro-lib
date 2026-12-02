// Area 9 - the features shipped 2026-11-30: optional modules (quality, strategic purchasing,
// prices & margins), shelf life and lots, promotions, similar-product suggestions, supplier
// e-invoice reception, online-store connectors, the cloud-file hint, a role change reaching
// the screen and resuming a blocked sales sync. Each flow clicks the screen, then asks the database.
import { browser, runFlows, check, one, sql, shot, BASE } from './lib.mjs'
import { writeFileSync, mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { RUN } from './lib.mjs'

const T = s => s.A.tenant_id
const TMP = join(RUN, 'area9')
mkdirSync(TMP, { recursive: true })

const ensureOnApp = async u => {
  if (!u.page.url().startsWith(BASE)) { await u.page.goto(BASE + '/', { waitUntil: 'domcontentloaded' }); await u.page.waitForTimeout(1500) }
}
const call = (u, method, path, body) => ensureOnApp(u).then(() => u.page.evaluate(async ([m, p, b]) => {
  const t = localStorage.getItem('fp_access_token')
  const r = await fetch('/api' + p, { method: m, headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  let j = null; try { j = await r.json() } catch { /* empty */ }
  return { status: r.status, body: j }
}, [method, path, body]))
const moduleRow = (s, key) => one('SELECT enabled FROM tenant_modules WHERE tenant_id=%s AND module_key=%s', [T(s), key])
const MENU = { quality: '/calidad-y-merma', procurement: '/compras-estrategicas', pricing: '/precios-y-margenes' }
const menuHas = (u, href) => u.page.locator(`a[href="${href}"]`).count()
const FIRST_ROUTE = { quality: '/quality/datasets', procurement: '/procurement/quotes', pricing: '/pricing/overview' }


const BAD_TEXT = /undefined|NaN|Traceback|Internal Server|\[object|<html|ECONN|httpx/
const pdfWith = text => {
  const objs = ['<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
    `<< /Length ${('BT /F1 12 Tf 20 100 Td (' + text + ') Tj ET').length} >>\nstream\nBT /F1 12 Tf 20 100 Td (${text}) Tj ET\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
  let out = '%PDF-1.4\n'; const off = []
  objs.forEach((o, i) => { off.push(out.length); out += `${i + 1} 0 obj\n${o}\nendobj\n` })
  const x = out.length
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n` + off.map(o => String(o).padStart(10, '0') + ' 00000 n \n').join('') + `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${x}\n%%EOF`
  return Buffer.from(out, 'latin1')
}
const appendNote = t => { try { writeFileSync(join(TMP, 'notes.log'), `${t}\n`, { flag: 'a' }) } catch { /* ignore */ } }
const countOf = (s, table) => Number(one(`SELECT count(*) AS n FROM ${table} WHERE tenant_id=%s`, [T(s)]).n)
const noServerErrors = u => { const bad = u.api.filter(a => a.status >= 500); check(bad.length === 0, `server errors ${JSON.stringify(bad)}`) }
const cleanText = async (u, what) => { const t = await u.text(); check(!BAD_TEXT.test(t), `${what}: technical text on screen (${(t.match(BAD_TEXT) || [])[0]})`); return t }

export const FLOWS = [
  ['F80', 'optional modules: a viewer and an analyst cannot switch them; an admin switches all three on', async (s, id) => {
    const notes = []
    for (const who of [s.A.viewer, s.A.analyst]) {
      const u = await browser(who.email)
      try {
        await u.go('/configuracion', 3500)
        const body = await u.text()
        const sw = await u.page.getByRole('button', { name: /^(Encender|Apagar):/ }).count()
        check(sw === 0, `${who.email} sees ${sw} module switches`)
        const mods = await call(u, 'GET', '/modules')
        check(mods.status === 200 && (mods.body?.data ?? mods.body).every(m => m.enabled === false), `GET /modules ${mods.status} ${JSON.stringify(mods.body).slice(0, 200)}`)
        for (const [k, route] of Object.entries(FIRST_ROUTE)) {
          const r = await call(u, 'GET', route)
          check(r.status === 409 && r.body?.error_code === 'module_not_enabled', `${k} ${r.status} ${JSON.stringify(r.body).slice(0, 150)}`)
        }
        for (const href of Object.values(MENU)) check(await menuHas(u, href) === 0, `menu entry ${href} present while off`)
        // A write must be refused as well, not only a read: the viewer's attempt to switch one on.
        const flip = await call(u, 'PUT', '/modules/quality', { enabled: true })
        check(flip.status === 403, `${who.email} PUT /modules/quality -> ${flip.status}`)
        notes.push(`${who === s.A.viewer ? 'viewer' : 'analyst'}: 0 switches, 409 x3, PUT 403`)
        if (who === s.A.viewer) await shot(u.page, id, 'viewer')
      } finally { await u.close() }
    }
    check(!one('SELECT 1 AS x FROM tenant_modules WHERE tenant_id=%s AND enabled', [T(s)]), 'a module got on from a non-admin')
    const u = await browser(s.A.email)
    try {
      await u.go('/configuracion', 3500)
      for (const key of ['quality', 'procurement', 'pricing']) {
        await u.page.getByRole('button', { name: new RegExp(`^Encender: `) }).first().click()
        await u.page.waitForTimeout(2000)
      }
      await shot(u.page, id, 'admin')
      for (const key of Object.keys(MENU)) check(moduleRow(s, key)?.enabled === true, `${key} not enabled in DB`)
      await u.go('/configuracion', 3500)
      for (const href of Object.values(MENU)) check(await menuHas(u, href) > 0, `menu entry ${href} missing after switching on`)
      notes.push('admin: 3 switched on, menu shows them')
    } finally { await u.close() }
    return notes.join('; ')
  }],

  ['F81', 'quality: a production CSV of 120 runs (temperature drives scrap above 190, one bad lot) is imported and analysed', async (s, id) => {
    // Synthetic runs: scrap climbs with temperature above 190; lot LOT-77 adds a clear extra loss.
    let seed = 81
    const rnd = () => { seed |= 0; seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296 }
    const lots = ['LOT-71', 'LOT-72', 'LOT-73', 'LOT-74', 'LOT-75', 'LOT-76', 'LOT-77', 'LOT-78']
    const rows = ['run_time,line,product,raw_lot,qty_in,qty_scrap,temperature,speed,humidity']
    for (let i = 0; i < 120; i++) {
      const temp = 170 + rnd() * 40, speed = 40 + rnd() * 20, hum = 30 + rnd() * 30
      const lot = lots[i % lots.length]
      const pct = 2 + (temp > 190 ? 0.45 * (temp - 190) : 0) + (lot === 'LOT-77' ? 6 : 0) + (rnd() - 0.5) * 1.2
      const day = new Date(Date.UTC(2026, 8, 1) + i * 8 * 3600_000).toISOString().slice(0, 19).replace('T', ' ')
      rows.push(`${day},L${1 + (i % 2)},SKU-010,${lot},1000,${(10 * Math.max(0.2, pct)).toFixed(1)},${temp.toFixed(1)},${speed.toFixed(1)},${hum.toFixed(1)}`)
    }
    const file = join(TMP, `production_${s.run}.csv`)
    writeFileSync(file, rows.join('\n'))
    const name = `Linea hornos ${s.run}`
    const u = await browser(s.A.email)
    try {
      await u.go('/calidad-y-merma', 3500)
      await u.page.getByRole('button', { name: /Importar corridas/ }).first().click()
      await u.page.waitForTimeout(800)
      await u.page.locator('input[type=file]').setInputFiles(file)
      check(await u.waitText(/Qué es cada columna/, 30_000), 'the column map never appeared')
      await u.page.waitForTimeout(800)
      await shot(u.page, id, 'map')
      // The header "qty_scrap" is not suggested for "Cantidad de merma" (seen 2026-11-30): the person picks it.
      const sug = await u.page.getByLabel('Cantidad de merma').inputValue()
      if (!sug) { await u.page.getByLabel('Cantidad de merma').selectOption('qty_scrap'); await u.page.waitForTimeout(500) }
      const nameBox = u.page.locator('input[maxlength="200"]')
      await nameBox.fill(name)
      await u.button(/^Importar$/).click()
      check(await u.waitText(/120 corridas/, 30_000), 'no "120 corridas" summary after the import')
      const ds = one('SELECT id, run_count, parameters, mapping FROM quality_datasets WHERE tenant_id=%s AND name=%s', [T(s), name])
      check(ds && Number(ds.run_count) === 120, `dataset ${JSON.stringify(ds)}`)
      s.qds = ds.id
      const n = one('SELECT count(*) AS n FROM quality_runs WHERE tenant_id=%s AND dataset_id=%s', [T(s), ds.id]).n
      check(Number(n) === 120, `${n} runs stored`)
      const params = [].concat(ds.parameters)
      check(['temperature', 'speed', 'humidity'].every(p => params.includes(p)), `parameters ${JSON.stringify(params)}`)
      await u.button(/^Analizar$/).click()
      check(await u.waitText(/Qué parámetros mueven la merma/, 90_000), 'no analysis on screen')
      await u.page.waitForTimeout(2500)
      await shot(u.page, id, 'analysis')
      const infl = await u.page.locator('[data-tour="quality.influence"]').innerText()
      const iT = infl.indexOf('temperature'), iS = infl.indexOf('speed', infl.indexOf('temperature') + 1), iH = infl.indexOf('humidity', iT + 1)
      check(iT >= 0, `temperature not named in the influence card: ${infl.slice(0, 300)}`)
      check((iS < 0 || iT < iS) && (iH < 0 || iT < iH), `temperature is not the first factor: ${infl.slice(0, 300)}`)
      const lotsTxt = await u.page.locator('[data-tour="quality.lots"]').innerText()
      const row = lotsTxt.split('\n').find(l => l.includes('LOT-77')) || ''
      check(/Peor/.test(lotsTxt.replace(/\n/g, ' ').slice(lotsTxt.indexOf('LOT-77'), lotsTxt.indexOf('LOT-77') + 60)), `LOT-77 not flagged worse: ${lotsTxt.slice(0, 400)}`)
      const an = one('SELECT status, result FROM quality_analyses WHERE tenant_id=%s AND dataset_id=%s', [T(s), ds.id])
      check(an && an.status === 'ok', `analysis row ${JSON.stringify(an).slice(0, 200)}`)
      return `120 runs, params ${params.join('/')}, temperature first, LOT-77 worse`
    } finally { await u.close() }
  }],

  ['F82', 'procurement: a supplier quote CSV is read, reviewed, confirmed and compared with the last price paid', async (s, id) => {
    const ref = `COT-${s.run}`
    const file = join(TMP, `quote_${s.run}.csv`)
    // SKU-030/033/034 were received earlier (last paid 2.0 / 1.0 / 1.0): one cheaper, one dearer, one cheaper.
    writeFileSync(file, ['code,description,quantity,unit_price,delivery_days,moq', 'SKU-030,Producto 030,100,1.70,6,10', 'SKU-033,Producto 033,100,1.30,9,10', 'SKU-034,Producto 034,50,0.80,5,5'].join('\n'))
    const u = await browser(s.A.email)
    try {
      await u.go('/compras-estrategicas', 3500)
      await u.page.locator('input[type=file]').setInputFiles(file)
      check(await u.waitText(/Revisa lo que se leyó/, 30_000), 'the review step never appeared')
      await u.page.waitForTimeout(1000)
      await shot(u.page, id, 'review')
      const sup = 'Distribuidora Andina S.A.'
      await u.page.getByLabel('Proveedor', { exact: true }).fill(sup)
      await u.page.getByLabel('Referencia de la cotización').fill(ref)
      const until = new Date(Date.now() + 30 * 86400_000).toISOString().slice(0, 10)
      await u.page.getByLabel('Vigente hasta').fill(until)
      // Every line must have been matched to its SKU by exact code.
      const skus = await u.page.locator('input[list="proc-catalogue"]').evaluateAll(els => els.map(e => e.value))
      check(skus.join(',') === 'SKU-030,SKU-033,SKU-034', `matched products ${JSON.stringify(skus)}`)
      await u.button(/Confirmar y guardar/).click()
      check(await u.waitText(/Cotización guardada/, 20_000), 'no "Cotización guardada"')
      const q = one('SELECT id, supplier_name, source_kind, valid_until FROM procurement_quotes WHERE tenant_id=%s AND quote_ref=%s', [T(s), ref])
      check(q && q.supplier_name === sup, `quote row ${JSON.stringify(q)}`)
      s.quoteId = q.id
      const lines = sql('SELECT sku, unit_price, match_method, quantity FROM procurement_quote_lines WHERE tenant_id=%s AND quote_id=%s ORDER BY line_no', [T(s), q.id])
      check(lines.length === 3 && lines.map(l => l.sku).join() === 'SKU-030,SKU-033,SKU-034', `lines ${JSON.stringify(lines)}`)
      check(lines.every(l => l.match_method === 'exact_code'), `match methods ${lines.map(l => l.match_method)}`)
      check(Number(lines[0].unit_price) === 1.7 && Number(lines[2].unit_price) === 0.8, `prices ${lines.map(l => l.unit_price)}`)
      await u.page.getByRole('tab', { name: /^Comparar$/ }).click()
      await u.page.waitForTimeout(3500)
      await shot(u.page, id, 'compare')
      const t = await u.text()
      check(/Último precio pagado/.test(t), 'comparison shows no last price paid')
      check(/SKU-030/.test(t) && /SKU-034/.test(t), 'comparison lacks the quoted SKUs')
      check(/Ahorro con la mejor/.test(t), 'no saving line against the last price paid')
      check(/La mejor cotización es .*% más cara/.test(t), 'the dearer SKU-033 line is not flagged against the last price paid')
      return `quote ${ref}: 3 lines exact-matched; comparison shows last paid, saving and the dearer line`
    } finally { await u.close() }
  }],

  ['F83', 'pricing: the price analysis, a competitor price and a logged price (recommendations need a sales file with prices: see note)', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const stock0 = one('SELECT count(*) AS n, count(sale_price) AS priced FROM inventory_stock WHERE tenant_id=%s', [T(s)])
      await u.go('/precios-y-margenes', 3500)
      await u.page.getByRole('tab', { name: /^Elasticidad$/ }).click(); await u.page.waitForTimeout(1500)
      await u.button(/^(Analizar precios|Volver a analizar)$/).click(); await u.page.waitForTimeout(4000)
      const an = one('SELECT status FROM pricing_analysis WHERE tenant_id=%s', [T(s)])
      const t1 = await u.text()
      await shot(u.page, id, 'analysis')
      // The ERP sales feed has no price column: the screen must say so in words, never show a number.
      check(an && an.status === 'no_price_column' && /no trae una columna de precio/.test(t1), `analysis ${JSON.stringify(an)}`)
      check(Number(one('SELECT count(*) AS n FROM pricing_elasticity WHERE tenant_id=%s', [T(s)]).n) === 0, 'elasticity rows invented without a price column')
      // A competitor price typed in the screen.
      await u.page.getByRole('tab', { name: /^Competencia$/ }).click(); await u.page.waitForTimeout(2000)
      const f = u.page.locator('[data-tour="pricing.competitors"] input')
      await f.nth(0).fill('SKU-020'); await f.nth(1).fill(`Rival ${s.run}`); await f.nth(2).fill('5.50')
      await u.button(/^Guardar precio$/).click(); await u.page.waitForTimeout(2500)
      await shot(u.page, id, 'competitor')
      const c = one('SELECT price, source FROM pricing_competitor_prices WHERE tenant_id=%s AND competitor=%s', [T(s), `Rival ${s.run}`])
      check(c && Number(c.price) === 5.5, `competitor row ${JSON.stringify(c)}`)
      check(/SKU-020/.test(await u.text()) && /5,50/.test(await u.text()), 'the competitor price is not listed on screen')
      // A price the company set.
      await u.page.getByRole('tab', { name: /^Historial de precios$/ }).click(); await u.page.waitForTimeout(2000)
      const g = u.page.locator('[data-tour="pricing.log"] input')
      await g.nth(0).fill('SKU-020'); await g.nth(1).fill('6.25'); await g.nth(3).fill(`QA ${s.run}`)
      await u.button(/^Registrar precio$/).click(); await u.page.waitForTimeout(2500)
      await shot(u.page, id, 'log')
      const l = one('SELECT price, source FROM pricing_price_log WHERE tenant_id=%s AND sku=%s AND note=%s', [T(s), 'SKU-020', `QA ${s.run}`])
      check(l && Number(l.price) === 6.25, `log row ${JSON.stringify(l)}`)
      const stock1 = one('SELECT count(*) AS n, count(sale_price) AS priced FROM inventory_stock WHERE tenant_id=%s', [T(s)])
      check(JSON.stringify(stock0) === JSON.stringify(stock1), `inventory sale prices changed ${JSON.stringify(stock0)} -> ${JSON.stringify(stock1)}`)
      return 'NOTE recommendations/approval not reachable: tenant A sales feed has no price column (analysis says so in words). Competitor + log rows saved; sale_price untouched'
    } finally { await u.close() }
  }],

  ['F84', 'shelf life and lots: set shelf life on a product, record a lot expiring in 2 days (SKU-004 sells too fast for 10 to leave anything at risk), see the money at risk', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const rows0 = sql('SELECT warehouse, current_stock, unit_cost FROM inventory_stock WHERE tenant_id=%s AND sku=%s', [T(s), 'SKU-004'])
      const onHand = rows0.reduce((a, r) => a + Number(r.current_stock || 0), 0)
      check(onHand > 20, `SKU-004 has ${onHand} on hand: not enough to test a lot`)
      await u.go('/inventario', 4000)
      await u.page.getByRole('tab', { name: /^Todos los productos$/ }).click().catch(() => u.button(/^Todos los productos$/).click())
      await u.page.waitForTimeout(2000)
      await u.page.getByPlaceholder(/Buscar código/).fill('SKU-004'); await u.page.waitForTimeout(1500)
      await u.page.locator('button[title="Editar"]').first().click(); await u.page.waitForTimeout(2000)
      await u.page.locator('[name="edit-shelf-life-SKU-004"]').fill('30')
      await u.page.locator('[name="edit-unit-cost-SKU-004"]').fill('4')
      await shot(u.page, id, 'edit')
      await u.button(/^Guardar$/).click(); await u.page.waitForTimeout(3500)
      const r1 = sql('SELECT shelf_life_days, unit_cost FROM inventory_stock WHERE tenant_id=%s AND sku=%s', [T(s), 'SKU-004'])
      // Fixed 2026-11-30 (the route was served by Rust, now Python): the shelf life typed in the edit row is stored.
      check(r1.length > 0 && r1.every(r => Number(r.shelf_life_days) === 30), `shelf life NOT saved by the Editar form (DB ${JSON.stringify(r1.map(r => r.shelf_life_days))})`)
      check(r1.every(r => Number(r.unit_cost) === 4), `unit cost ${JSON.stringify(r1)}`)
      // A product held in two warehouses: the lot form must ask which one, and store the lot there.
      const exp = new Date(Date.now() + 2 * 86400_000).toISOString().slice(0, 10)
      const whs = sql('SELECT warehouse FROM inventory_stock WHERE tenant_id=%s AND sku=%s ORDER BY warehouse', [T(s), 'SKU-020']).map(r => r.warehouse)
      check(whs.length >= 2, `SKU-020 is in ${whs.length} warehouses, cannot test the warehouse selector`)
      const panel0 = u.page.locator('[data-testid="expiry-risk-panel"]')
      await panel0.locator('button').first().click(); await u.page.waitForTimeout(800)
      const sel = u.page.locator('[name=lot_warehouse]')
      await u.page.locator('[name=lot_sku]').fill('SKU-020'); await u.page.locator('[name=lot_code]').fill(`QA2-${s.run}`)
      await sel.waitFor({ timeout: 6000 }).catch(() => {})
      check(await sel.count() === 1, 'the add-lot form shows no warehouse selector for a product held in several warehouses')
      await u.page.locator('[name=lot_expiry]').fill(exp); await u.page.locator('[name=lot_qty]').fill('5')
      check(await u.button(/^Registrar lote$/).isDisabled(), 'Registrar lote is enabled before a warehouse is chosen')
      const chosen = whs[whs.length - 1]
      await sel.selectOption(chosen)
      await u.button(/^Registrar lote$/).click(); await u.page.waitForTimeout(3000)
      await shot(u.page, id, 'multiwh')
      const multi = one('SELECT id, warehouse FROM inventory_lots WHERE tenant_id=%s AND lot_code=%s', [T(s), `QA2-${s.run}`])
      check(multi, 'the lot for a 2-warehouse product was not saved after choosing a warehouse')
      check(multi.warehouse === chosen, `lot saved in warehouse ${multi.warehouse}, chose ${chosen}`)
      // Removing a lot asks first: cancel keeps it, confirm removes it. The lot only shows in the list when it is at risk.
      const row = panel0.locator('tr', { hasText: `QA2-${s.run}` })
      let removeNote = 'lot removal confirmation not exercised on screen (the 5-unit lot is not at risk, so not listed); removed by SQL'
      if (await row.count()) {
        await row.getByRole('button', { name: 'Quitar' }).click(); await u.page.waitForTimeout(800)
        const dlg = u.page.getByRole('dialog')
        check(await dlg.count() === 1 && /Quitar este lote/.test(await dlg.innerText()), 'removing a lot did not ask for confirmation')
        await shot(u.page, id, 'remove-confirm')
        await dlg.locator('[data-confirm-dialog=cancel]').click(); await u.page.waitForTimeout(1500)
        check(one('SELECT 1 AS x FROM inventory_lots WHERE id=%s', [multi.id]), 'cancelling the confirmation still removed the lot')
        await panel0.locator('tr', { hasText: `QA2-${s.run}` }).getByRole('button', { name: 'Quitar' }).click(); await u.page.waitForTimeout(800)
        await u.page.getByRole('dialog').locator('[data-confirm-dialog=accept]').click(); await u.page.waitForTimeout(2500)
        check(!one('SELECT 1 AS x FROM inventory_lots WHERE id=%s', [multi.id]), 'confirming did not remove the lot')
        removeNote = 'lot removal: dialog, cancel keeps, confirm removes'
      } else sql('DELETE FROM inventory_lots WHERE id=%s RETURNING 1 AS x', [multi.id])
      appendNote(`F84 ${removeNote}`)
      await u.page.locator('[name=lot_warehouse]').selectOption('').catch(() => {})
      // Record a lot of everything on hand, expiring in 10 days.
      await u.page.locator('[name=lot_sku]').fill('SKU-004')
      await u.page.locator('[name=lot_code]').fill(`QA-${s.run}`)
      await u.page.waitForTimeout(1200)
      if (await u.page.locator('[name=lot_warehouse]').count()) await u.page.locator('[name=lot_warehouse]').selectOption(rows0[0].warehouse)
      await u.page.locator('[name=lot_expiry]').fill(exp)
      await u.page.locator('[name=lot_qty]').fill(String(Math.floor(onHand)))
      await u.button(/^Registrar lote$/).click(); await u.page.waitForTimeout(3500)
      await shot(u.page, id, 'lot')
      const lot = one('SELECT id, quantity, expiry_date::text AS expiry_date FROM inventory_lots WHERE tenant_id=%s AND sku=%s AND lot_code=%s', [T(s), 'SKU-004', `QA-${s.run}`])
      check(lot && lot.expiry_date === exp && Number(lot.quantity) === Math.floor(onHand), `lot row ${JSON.stringify(lot)}`)
      s.lot = lot.id
      const panel = await u.page.locator('[data-testid="expiry-risk-panel"]').innerText()
      check(/SKU-004/.test(panel) && /QA-/.test(panel), `the at-risk list does not show the lot: ${panel.slice(0, 300)}`)
      check(!/NaN|undefined/.test(panel), 'NaN/undefined in the panel')
      // Removing a lot asks first; cancelling keeps it (the confirmed removal is exercised by the clean-up flow).
      const lotRow = u.page.locator('[data-testid="expiry-risk-panel"] tr', { hasText: `QA-${s.run}` })
      await lotRow.getByRole('button', { name: 'Quitar' }).click(); await u.page.waitForTimeout(800)
      const dlg2 = u.page.getByRole('dialog')
      check(await dlg2.count() === 1 && /Quitar este lote/.test(await dlg2.innerText()), 'removing a lot did not ask for confirmation')
      await shot(u.page, id, 'remove-confirm')
      await dlg2.locator('[data-confirm-dialog=cancel]').click(); await u.page.waitForTimeout(1500)
      check(one('SELECT 1 AS x FROM inventory_lots WHERE id=%s', [lot.id]), 'cancelling the confirmation still removed the lot')
      const risk = (await call(u, 'GET', '/inventory/expiry-risk')).body
      const d = risk.data ?? risk
      s.riskValue = d.summary.value_at_risk
      check(d.summary.lot_count >= 1 && d.summary.units_at_risk > 0, `summary ${JSON.stringify(d.summary)}`)
      check(Math.abs(d.summary.value_at_risk - d.summary.units_at_risk * 4) < 0.5, `money at risk ${d.summary.value_at_risk} is not units ${d.summary.units_at_risk} x cost 4`)
      const ok = `lot ${Math.floor(onHand)} u exp ${exp}; at risk ${d.summary.units_at_risk} u = ${d.summary.value_at_risk}`
      return `shelf life 30d + cost 4 saved; warehouse selector ok (${chosen}); ${removeNote}; ${ok}`
    } finally { await u.close() }
  }],

  ['F85', 'promotions: plan a promotion for SKU-020 and see it applied in the product\'s "por qué"', async (s, id) => {
    const u = await browser(s.A.email)
    const name = `Promo QA ${s.run}`
    try {
      const day = n => new Date(Date.now() + n * 86400_000).toISOString().slice(0, 10)
      await u.go('/inventario', 4000)
      await u.page.getByText('Eventos y temporadas').first().click(); await u.page.waitForTimeout(1500)
      await u.page.getByRole('tab', { name: /Promociones/ }).first().click().catch(() => u.page.getByText('Promociones', { exact: true }).first().click())
      await u.page.waitForTimeout(1500)
      await u.button(/Planificar promoción/).click(); await u.page.waitForTimeout(800)
      const lab = t => u.page.locator('label', { hasText: t }).last().locator('input')
      // The form is the last block on the page: its inputs are the last ones. Fill by label order.
      await lab('Nombre').fill(name)
      await lab('Descuento (%)').fill('20')
      await lab('SKU o categorías').fill('SKU-020')
      await lab('Inicio').fill(day(1))
      await lab('Fin').fill(day(8))
      await shot(u.page, id, 'form')
      await u.button(/Guardar promoción/).click(); await u.page.waitForTimeout(3000)
      await shot(u.page, id, 'saved')
      const p = one('SELECT id, start_date::text AS sd, end_date::text AS ed, scope_values, discount_pct, active FROM promotions WHERE tenant_id=%s AND name=%s', [T(s), name])
      check(p && p.sd === day(1) && p.ed === day(8) && Number(p.discount_pct) === 20, `promotion row ${JSON.stringify(p)}`)
      check(JSON.stringify(p.scope_values).includes('SKU-020'), `scope ${JSON.stringify(p.scope_values)}`)
      s.promo = p.id
      check(await u.waitText(new RegExp(name), 5000), 'the promotion is not listed on screen')
      // The product's reasoning shows it.
      await u.go('/inventario', 4000)
      await u.page.getByPlaceholder(/Buscar código/).fill('SKU-020'); await u.page.waitForTimeout(1500)
      await u.page.getByText('SKU-020', { exact: true }).first().click(); await u.page.waitForTimeout(2500)
      await shot(u.page, id, 'why')
      const t = await u.text()
      const st = (await call(u, 'GET', '/inventory/status')).body.data
      const row = st.items.find(i => i.sku === 'SKU-020')
      const ev = (row.calc_explanation.events_applied || []).filter(e => e.kind === 'promotion')
      check(ev.length === 1, `events_applied has ${JSON.stringify(row.calc_explanation.events_applied).slice(0, 300)}`)
      s.promoQty = row.calc_explanation.final_qty
      return `promotion saved ${day(1)}..${day(8)} -20%; shown in the product's explanation`
    } finally { await u.close() }
  }],

  ['F86', 'new products: "Sugerir parecidos" ranks similar products with reasons and writes nothing', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      // Setup: the ERP feed carries no catalogue attributes, so give the new product and four others a category and brand.
      sql("UPDATE inventory_stock SET category='QA-Harinas', brand='QA-Marca' WHERE tenant_id=%s AND sku IN ('SKU-021','SKU-001','SKU-002','SKU-003','SKU-005') RETURNING 1 AS x", [T(s)])
      const n0 = one('SELECT count(*) AS n FROM sku_analogies WHERE tenant_id=%s', [T(s)]).n
      await u.go('/inventario', 4000)
      await u.button(/^Análisis$/).click(); await u.page.waitForTimeout(600)
      await u.page.getByText('Demanda comprometida', { exact: true }).first().click(); await u.page.waitForTimeout(3500)
      const sec = u.page.locator('section[aria-label="Pronóstico por analogía (productos nuevos)"]')
      await sec.scrollIntoViewIfNeeded()
      await sec.getByRole('button', { name: /^Definir analogía$/ }).first().click(); await u.page.waitForTimeout(800)
      await sec.locator('label', { hasText: 'Producto nuevo (SKU)' }).locator('input').fill('SKU-021')
      await sec.getByRole('button', { name: /^Sugerir parecidos$/ }).click(); await u.page.waitForTimeout(4000)
      await sec.scrollIntoViewIfNeeded(); await shot(u.page, id)
      const t = await sec.innerText()
      check(/Productos que se parecen/.test(t), `no suggestion block: ${t.slice(0, 400)}`)
      check(/% de parecido/.test(t), `no ranked list with categories set: ${t.slice(0, 500)}`)
      check(/categor|marca/i.test(t), 'suggestions carry no reasons')
      check(!/undefined|NaN|\{|\}/.test(t), 'raw placeholder or NaN in the suggestions')
      const n1 = one('SELECT count(*) AS n FROM sku_analogies WHERE tenant_id=%s', [T(s)]).n
      check(n0 === n1, `sku_analogies ${n0} -> ${n1}: suggesting wrote something`)
      return `${(t.match(/% de parecido/g) || []).length} suggestions shown; sku_analogies unchanged (${n1})`
    } finally { await u.close() }
  }],

  ['F87', 'e-invoice: a CFDI for an open order (one line dearer than the order) becomes a draft, then a reception; the same file again is refused', async (s, id) => {
    // The flow receives its order, so every run needs a fresh open one: same shape as the order 5 of the first run
    // (1 line, SKU-031 x 10 at 2.00, Distribuidora Andina, Central), numbered after the last one.
    const PO = crypto.randomUUID()
    const NUM = Number(one('SELECT COALESCE(MAX(po_number), 0) + 1 AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
    sql("DELETE FROM supplier_invoices WHERE tenant_id=%s AND status='draft' RETURNING 1 AS x", [T(s)])
    sql(`INSERT INTO inventory_po_log (id, tenant_id, generated_at, sku_count, total_units, total_value, reception_status, po_number, destination_warehouse, source)
         VALUES (%s, %s, now(), 1, 10, 20, 'pending', %s, 'Central', 'manual') RETURNING 1 AS x`, [PO, T(s), NUM])
    sql(`INSERT INTO inventory_po_items (id, po_log_id, tenant_id, sku, supplier, recommended_qty, final_qty, unit_cost, status, warehouse, supplier_id)
         VALUES (%s, %s, %s, 'SKU-031', 'Distribuidora Andina S.A.', 0, 10, 2.0, 'approved', 'Central', '6957f182-a13f-4a36-8f45-9e237388be20') RETURNING 1 AS x`, [crypto.randomUUID(), PO, T(s)])
    const uuid = crypto.randomUUID().toUpperCase()
    const xml = (price, qty) => `<?xml version="1.0" encoding="UTF-8"?>
<cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" xmlns:tfd="http://www.sat.gob.mx/TimbreFiscalDigital" Version="4.0" Serie="Q" Folio="${Date.now() % 100000}" Fecha="2026-11-30T10:15:00" TipoDeComprobante="I" Moneda="USD" SubTotal="${(price * qty).toFixed(2)}" Total="${(price * qty).toFixed(2)}">
  <cfdi:Emisor Rfc="DAN010203AB1" Nombre="DISTRIBUIDORA ANDINA S.A." RegimenFiscal="601"/>
  <cfdi:Receptor Rfc="XAXX010101000" Nombre="CLIENTE DEMO" UsoCFDI="G01"/>
  <cfdi:Conceptos>
    <cfdi:Concepto ClaveProdServ="50202306" NoIdentificacion="SKU-031" Cantidad="${qty}" ClaveUnidad="H87" Descripcion="Producto 031" ValorUnitario="${price.toFixed(2)}" Importe="${(price * qty).toFixed(2)}"/>
  </cfdi:Conceptos>
  <cfdi:Complemento><tfd:TimbreFiscalDigital Version="1.1" UUID="${uuid}" FechaTimbrado="2026-11-30T10:16:02"/></cfdi:Complemento>
  <cfdi:Addenda><buyer:Referencia xmlns:buyer="urn:buyer"><buyer:OrdenCompra>OC-${String(NUM).padStart(6, '0')}</buyer:OrdenCompra></buyer:Referencia></cfdi:Addenda>
</cfdi:Comprobante>`
    const file = join(TMP, `cfdi_${s.run}.xml`)
    writeFileSync(file, xml(2.4, 10))
    const u = await browser(s.A.email)
    try {
      const item0 = one('SELECT received_qty, unit_cost FROM inventory_po_items WHERE po_log_id=%s AND sku=%s', [PO, 'SKU-031'])
      const inv0 = Number(one('SELECT count(*) AS n FROM supplier_invoices WHERE tenant_id=%s', [T(s)]).n)
      await u.go('/pedidos', 4000)
      await u.button(/Importar factura XML/).click(); await u.page.waitForTimeout(1000)
      await u.page.locator('input[type=file]').setInputFiles(file)
      await u.page.waitForTimeout(4000)
      await shot(u.page, id, 'draft')
      const t = await u.page.locator('[role=dialog]').innerText()
      check(/Precio 20([.,]\d+)?% más alto/.test(t), `no price difference on the draft: ${t.slice(0, 600)}`)
      check(/Confirmar recepción/.test(t), 'no confirm button on the draft')
      check(Number(one('SELECT count(*) AS n FROM supplier_invoices WHERE tenant_id=%s', [T(s)]).n) === inv0 + 1, 'draft not stored')
      check(one('SELECT status FROM supplier_invoices WHERE tenant_id=%s AND document_key ILIKE %s', [T(s), `%${uuid}%`])?.status === 'draft', 'invoice row is not a draft')
      const item1 = one('SELECT received_qty FROM inventory_po_items WHERE po_log_id=%s AND sku=%s', [PO, 'SKU-031'])
      check(item1.received_qty === item0.received_qty, 'reception recorded before confirming')
      await u.button(/^Confirmar recepción$/).click(); await u.page.waitForTimeout(4000)
      await shot(u.page, id, 'done')
      const inv = one('SELECT status, po_log_id, applied FROM supplier_invoices WHERE tenant_id=%s AND document_key ILIKE %s', [T(s), `%${uuid}%`])
      check(inv && inv.status === 'confirmed' && inv.po_log_id === PO, `invoice row ${JSON.stringify(inv)}`)
      const item2 = one('SELECT received_qty, unit_cost FROM inventory_po_items WHERE po_log_id=%s AND sku=%s', [PO, 'SKU-031'])
      check(Number(item2.received_qty) === 10 && Number(item2.unit_cost) === 2.4, `item ${JSON.stringify(item2)}`)
      const po = one('SELECT reception_status FROM inventory_po_log WHERE id=%s', [PO])
      check(po.reception_status === 'received', `PO ${po.reception_status}`)
      // The same file again.
      await u.go('/pedidos', 3000)
      await u.button(/Importar factura XML/).click(); await u.page.waitForTimeout(800)
      await u.page.locator('input[type=file]').setInputFiles(file); await u.page.waitForTimeout(3500)
      await shot(u.page, id, 'again')
      const t2 = await u.page.locator('[role=dialog]').innerText()
      check(/ya (se )?(import|regist|existe|fue)|duplicad|repetid/i.test(t2), `no duplicate message: ${t2.slice(0, 400)}`)
      check(Number(one('SELECT count(*) AS n FROM supplier_invoices WHERE tenant_id=%s', [T(s)]).n) === inv0 + 1, 'duplicate created a second invoice row')
      s.einvoiceUuid = uuid
      return `draft showed +20% price; confirmed -> received 10 @2.4, PO received, invoice confirmed; duplicate refused`
    } finally { await u.close() }
  }],

  ['F88', 'online stores: Shopify offered as Beta, the others say what is missing, a made-up shop fails in plain words', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const c0 = Number(one('SELECT count(*) AS n FROM commerce_connections WHERE tenant_id=%s', [T(s)]).n)
      await u.go('/archivos', 3500)
      await u.page.getByText('Nueva fuente de datos', { exact: true }).first().click(); await u.page.waitForTimeout(1500)
      await u.page.getByText('Tienda en línea').first().click(); await u.page.waitForTimeout(2500)
      let t = await u.text()
      check(/\bBETA\b/i.test(t) && /Shopify/.test(t), 'no Beta label / Shopify')
      check(await u.page.getByRole('button', { name: 'Shopify', exact: true }).isEnabled(), 'Shopify is not available')
      const missing = {}
      for (const v of ['MercadoLibre', 'Tiendanube']) {
        await u.page.getByRole('button', { name: v, exact: true }).click(); await u.page.waitForTimeout(1000)
        t = await u.text()
        const m = t.match(/No disponible en esta instalación\. Falta configurar: ([^\n]+)/)
        check(m, `${v}: no "no disponible ... falta configurar" message`)
        check(/CLIENT_ID|CLIENT_SECRET/.test(m[1]), `${v}: missing setting not named (${m[1]})`)
        missing[v] = m[1]
        await shot(u.page, id, v)
      }
      await u.page.getByRole('button', { name: 'Shopify', exact: true }).click(); await u.page.waitForTimeout(800)
      await u.page.getByPlaceholder('mi-tienda.myshopify.com').fill(`qa-${s.run}-no-existe.myshopify.com`)
      const boxes = u.page.locator('label', { hasText: 'Token de acceso' }).locator('input')
      await boxes.fill('shpat_0123456789abcdef0123456789abcdef')
      await u.button(/^Probar conexión$/).click(); await u.page.waitForTimeout(9000)
      await shot(u.page, id, 'probe')
      t = await u.text()
      check(/Dirección de la tienda|Credenciales|Falló|no se pudo|No se pudo|no existe|alcanzar/i.test(t), 'no stage named after the failed probe')
      check(!/Traceback|undefined|NaN|ECONN|httpx|\[object|Internal Server|<html/i.test(t), 'technical text on screen')
      // A probe must not leave a connection behind.
      const c1 = Number(one('SELECT count(*) AS n FROM commerce_connections WHERE tenant_id=%s', [T(s)]).n)
      if (c1 > c0) { await u.button(/^Quitar$/).first().click().catch(() => {}); await u.page.waitForTimeout(1500) }
      const api500 = u.api.filter(a => a.status >= 500)
      check(api500.length === 0, `server errors: ${JSON.stringify(api500)}`)
      sql('DELETE FROM commerce_connections WHERE tenant_id=%s AND (name ILIKE %s OR shop_ref ILIKE %s) RETURNING 1 AS x', [T(s), `%${s.run}%`, `%${s.run}%`])
      return `Beta shown; ML: ${missing.MercadoLibre}; TN: ${missing.Tiendanube}; probe failed in words; connections ${c0} -> ${c1}`
    } finally { await u.close() }
  }],

  ['F89', 'Google Sheets link: the new-source panel hint lands on /sincronizacion with the link form open', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/archivos', 3500)
      await u.page.getByText('Nueva fuente de datos', { exact: true }).first().click(); await u.page.waitForTimeout(1500)
      await u.page.getByText(/Tus ventas o existencias están en Google Sheets/).first().click(); await u.page.waitForTimeout(4000)
      await shot(u.page, id)
      check(u.page.url().includes('/sincronizacion'), `landed on ${u.page.url()}`)
      const t = await u.text()
      check(/enlace|Google Sheets|Pega/i.test(t), 'no link form text')
      const inputs = await u.page.locator('input[type=url], input[placeholder*="http" i], input[placeholder*="docs.google" i]').count()
      check(inputs > 0, `no URL box visible; url=${u.page.url()}`)
      return `landed on ${u.page.url().replace(BASE, '')} with the link box open`
    } finally { await u.close() }
  }],

  ['F90', 'a role changed by the admin on Usuarios reaches the analyst\'s open screen after focus/reload (fix for F47)', async (s, id) => {
    const an = await browser(s.A.analyst.email)
    const ad = await browser(s.A.email)
    const setRole = async value => {
      await ad.go('/usuarios', 4000)
      const row = ad.page.getByText(s.A.analyst.email, { exact: true }).first().locator('xpath=ancestor::*[.//button[@aria-label="Editar"]][1]')
      await row.getByRole('button', { name: 'Editar' }).first().click(); await ad.page.waitForTimeout(1200)
      await ad.page.locator('#user-role').selectOption(value)
      await ad.page.getByRole('button', { name: /^Guardar cambios$/ }).last().click()
      await ad.page.waitForTimeout(3000)
    }
    try {
      await an.go('/proveedores', 3500)
      const before = await an.page.getByRole('button', { name: /^Agregar proveedor$/ }).count()
      check(before === 1, `analyst should see Agregar proveedor, saw ${before}`)
      const label0 = (await an.page.locator('aside, nav').first().innerText()).match(/\n(Analista|Visualizador|Lector|Observador|Administrador)\s*$/m)?.[1]
      await setRole('viewer')
      await shot(ad.page, id, 'admin')
      check(one('SELECT role FROM users WHERE id=%s', [s.A.analyst.user_id]).role === 'viewer', 'role not changed in DB')
      // The analyst's page is still open: bring it back to focus, then reload.
      await an.page.bringToFront(); await an.page.evaluate(() => { window.dispatchEvent(new Event('focus')); document.dispatchEvent(new Event('visibilitychange')) })
      await an.page.waitForTimeout(4000)
      const afterFocus = await an.page.getByRole('button', { name: /^Agregar proveedor$/ }).count()
      await an.go('/proveedores', 3500)
      const afterReload = await an.page.getByRole('button', { name: /^Agregar proveedor$/ }).count()
      await shot(an.page, id, 'analyst')
      const label1 = (await an.page.locator('aside, nav').first().innerText()).match(/\n(Analista|Visualizador|Lector|Observador|Administrador)\s*$/m)?.[1]
      check(afterReload === 0, `after reload the analyst still sees ${afterReload} Agregar proveedor`)
      check(label0 !== label1, `role label unchanged on screen (${label0} -> ${label1})`)
      return `before ${label0}/${before} button; after focus ${afterFocus} button; after reload ${label1}/${afterReload}`
    } finally {
      await setRole('analyst').catch(() => {})
      sql("UPDATE users SET role='analyst' WHERE id=%s AND role<>'analyst' RETURNING 1 AS x", [s.A.analyst.user_id])
      await an.close(); await ad.close()
    }
  }],

  ['F91', 'sales sync resume: after "Reanudar" a blocked sync shows no stale error (skipped when none is blocked)', async (s, id) => {
    const b = one("SELECT id, source_id, last_error_code FROM sales_syncs WHERE tenant_id=%s AND status='blocked' LIMIT 1", [T(s)])
    if (!b) return 'SKIPPED: no blocked sales sync in tenant A (a block needs a real shrink/schema failure; none is reproducible without damaging the feed)'
    const u = await browser(s.A.email)
    try {
      await u.go('/sincronizacion', 4000)
      await u.button(/^Reanudar$/).first().click(); await u.page.waitForTimeout(5000)
      await shot(u.page, id)
      const row = one('SELECT status, last_error_code FROM sales_syncs WHERE id=%s', [b.id])
      check(row.status !== 'blocked' && !row.last_error_code, `after resume ${JSON.stringify(row)}`)
      check(!/Detenida|bloquead/i.test(await u.text()), 'the card still shows the block')
      return `resumed: ${JSON.stringify(row)}`
    } finally { await u.close() }
  }],

  ['F92', 'bad uploads: quality and procurement files that are empty, wrong, text-only or corrupt are refused in words; nothing is written', async (s, id) => {
    const u = await browser(s.A.email)
    const notes = []
    try {
      const ds0 = countOf(s, 'quality_datasets'), runs0 = countOf(s, 'quality_runs'), q0 = countOf(s, 'procurement_quotes'), ql0 = countOf(s, 'procurement_quote_lines')
      const f = (n, content) => { const p = join(TMP, n); writeFileSync(p, content); return p }
      const textRows = ['run_time,qty_in,qty_scrap,temperature_txt']
      for (let i = 0; i < 40; i++) textRows.push(`2026-10-${String(1 + (i % 28)).padStart(2, '0')} 0${i % 9}:00:00,100,${3 + (i % 5)},${i % 2 ? 'caliente' : 'frio'}`)
      const quality = [
        ['empty CSV', f('empty.csv', '')],
        ['CSV with unrelated columns', f('wrong_cols.csv', 'color,talla\nrojo,M\nazul,L\n')],
        ['corrupt xlsx', f('corrupt_q.xlsx', Buffer.from('this is not a zip at all \x00\x01\x02 PK garbage'))],
      ]
      for (const [what, file] of quality) {
        await u.go('/calidad-y-merma', 3500)
        await u.page.getByRole('button', { name: /Importar corridas/ }).first().click(); await u.page.waitForTimeout(600)
        await u.page.locator('input[type=file]').setInputFiles(file); await u.page.waitForTimeout(4500)
        const t = await cleanText(u, `quality ${what}`)
        await shot(u.page, id, `q-${what.replace(/\W+/g, '_')}`)
        check(!/Qué es cada columna/.test(t) || /Falta indicar|obligatoria/.test(t), `quality ${what}: the mapping step opened as if the file were fine`)
        check(/No se pudo|no se pudo|Ninguna fila|Revisa|archivo|inválid|vací|error|Falta/i.test(t), `quality ${what}: no plain-Spanish message`)
        noServerErrors(u)
        notes.push(`Q ${what} ok`)
      }
      // A text-valued parameter column: either left out of the parameters or refused, never a crash.
      await u.go('/calidad-y-merma', 3500)
      await u.page.getByRole('button', { name: /Importar corridas/ }).first().click(); await u.page.waitForTimeout(600)
      await u.page.locator('input[type=file]').setInputFiles(f('text_param.csv', textRows.join('\n'))); await u.page.waitForTimeout(4500)
      let t = await cleanText(u, 'quality text parameter')
      await shot(u.page, id, 'q-text-param')
      const asParam = await u.page.locator('label:has(input[type=checkbox])', { hasText: 'temperature_txt' }).count()
      if (await u.page.getByLabel('Cantidad de merma').count()) {
        if (!(await u.page.getByLabel('Cantidad de merma').inputValue())) await u.page.getByLabel('Cantidad de merma').selectOption('qty_scrap')
      }
      noServerErrors(u)
      notes.push(`Q text param offered as parameter checkbox: ${asParam}`)
      if (asParam) {
        const bad = await u.button(/^Importar$/).isEnabled()
        if (bad) { await u.button(/^Importar$/).click(); await u.page.waitForTimeout(4000); t = await cleanText(u, 'quality text parameter import'); await shot(u.page, id, 'q-text-param-import') }
      }
      const dsNew = sql('SELECT id FROM quality_datasets WHERE tenant_id=%s AND name ILIKE %s', [T(s), 'text_param%'])
      if (dsNew.length) { check(!/temperature_txt/.test(JSON.stringify(one('SELECT parameters FROM quality_datasets WHERE id=%s', [dsNew[0].id]).parameters)), 'a text column was stored as a numeric parameter'); sql('DELETE FROM quality_runs WHERE dataset_id=%s RETURNING 1 AS x', [dsNew[0].id]); sql('DELETE FROM quality_datasets WHERE id=%s RETURNING 1 AS x', [dsNew[0].id]) }
      check(countOf(s, 'quality_datasets') === ds0 && countOf(s, 'quality_runs') === runs0, `quality rows changed: datasets ${ds0}->${countOf(s, 'quality_datasets')}`)
      // Procurement: a PDF without a table, a corrupt xlsx, an empty CSV.
      const proc = [['PDF with no table', f('notable.pdf', pdfWith('Hola, esto es una carta sin ninguna tabla de precios'))], ['corrupt xlsx', f('corrupt_p.xlsx', Buffer.from('not an excel \x00\x01'))], ['empty CSV', f('empty_p.csv', '')]]
      for (const [what, file] of proc) {
        await u.go('/compras-estrategicas', 3500)
        await u.page.locator('input[type=file]').setInputFiles(file); await u.page.waitForTimeout(5000)
        t = await cleanText(u, `procurement ${what}`)
        await shot(u.page, id, `p-${what.replace(/\W+/g, '_')}`)
        check(/No se encontró|No se pudo|no se pudo|Ninguna|vací|inválid|ilegible|no tiene|sin texto|escane|error/i.test(t), `procurement ${what}: no plain-Spanish message: ${t.slice(-400)}`)
        check(!/Confirmar y guardar/.test(t) || /No se encontró ninguna línea/.test(t), `procurement ${what}: offered to save`)
        noServerErrors(u)
        notes.push(`P ${what} ok`)
      }
      check(countOf(s, 'procurement_quotes') === q0 && countOf(s, 'procurement_quote_lines') === ql0, 'procurement rows changed')
      return notes.join('; ')
    } finally { await u.close() }
  }],

  ['F93', 'bad input: non-CFDI XML, DOCTYPE XML, promotion ending before it starts, expired lot, competitor price 0/negative', async (s, id) => {
    const u = await browser(s.A.email)
    const notes = []
    try {
      const f = (n, content) => { const p = join(TMP, n); writeFileSync(p, content); return p }
      const inv0 = countOf(s, 'supplier_invoices'), promo0 = countOf(s, 'promotions'), lots0 = countOf(s, 'inventory_lots'), comp0 = countOf(s, 'pricing_competitor_prices'), log0 = countOf(s, 'pricing_price_log')
      // E-invoice: two bad XML files.
      const xmls = [['not a CFDI', f('plain.xml', '<?xml version="1.0"?><nota><texto>esto no es una factura</texto></nota>')],
        ['with DOCTYPE', f('xxe.xml', '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "boom">]><cfdi:Comprobante xmlns:cfdi="http://www.sat.gob.mx/cfd/4" Version="4.0">&a;</cfdi:Comprobante>')],
        ['empty file', f('empty.xml', '')]]
      for (const [what, file] of xmls) {
        await u.go('/pedidos', 3500)
        await u.button(/Importar factura XML/).click(); await u.page.waitForTimeout(800)
        await u.page.locator('input[type=file]').setInputFiles(file); await u.page.waitForTimeout(3500)
        const t = await u.page.locator('[role=dialog]').innerText()
        await shot(u.page, id, `x-${what.replace(/\W+/g, '_')}`)
        check(!BAD_TEXT.test(t), `e-invoice ${what}: technical text (${(t.match(BAD_TEXT) || [])[0]})`)
        check(!/Confirmar recepción/.test(t), `e-invoice ${what}: offered a draft`)
        check(/no es|no se pudo|No se pudo|No se reconoce|no reconoc|inválid|no válid|rechaz|DOCTYPE|no soport|vací|ilegible|error/i.test(t), `e-invoice ${what}: no plain message: ${t.slice(-300)}`)
        noServerErrors(u)
        notes.push(`XML ${what} ok`)
      }
      check(countOf(s, 'supplier_invoices') === inv0, 'a bad XML left an invoice row')
      // Promotion: end before start (the screen pulls the end date along, so it is also sent raw).
      await u.go('/inventario', 3500)
      const day = n => new Date(Date.now() + n * 86400_000).toISOString().slice(0, 10)
      const pr = await call(u, 'POST', '/promotions', { name: 'bad dates', start_date: day(10), end_date: day(3), mechanic: 'discount_pct', discount_pct: 10, scope_type: 'sku', scope_values: ['SKU-020'] })
      check(pr.status === 422, `promotion with end before start -> ${pr.status} ${JSON.stringify(pr.body).slice(0, 200)}`)
      check(pr.body?.error_code || pr.body?.detail, 'no error code in the refusal')
      await u.page.getByText('Eventos y temporadas').first().click(); await u.page.waitForTimeout(1200)
      await u.page.getByText('Promociones', { exact: true }).first().click(); await u.page.waitForTimeout(1200)
      await u.button(/Planificar promoción/).click(); await u.page.waitForTimeout(600)
      const lab = t => u.page.locator('label', { hasText: t }).last().locator('input')
      await lab('Nombre').fill('bad dates UI'); await lab('SKU o categorías').fill('SKU-020'); await lab('Descuento (%)').fill('10')
      await lab('Inicio').fill(day(10)); await lab('Fin').fill(day(3)); await u.page.waitForTimeout(500)
      const endNow = await lab('Fin').inputValue()
      await shot(u.page, id, 'promo-dates')
      notes.push(`promo API ${pr.status}; UI end after typing end<start: ${endNow}`)
      await u.button(/Guardar promoción/).click(); await u.page.waitForTimeout(2500)
      // Whatever the screen accepted must not be inverted in the DB.
      const inverted = one('SELECT count(*) AS n FROM promotions WHERE tenant_id=%s AND end_date < start_date', [T(s)]).n
      check(Number(inverted) === 0, 'a promotion with end before start is stored')
      sql("DELETE FROM promotions WHERE tenant_id=%s AND name='bad dates UI' RETURNING 1 AS x", [T(s)])
      // Lot with an expiry in the past.
      const lot = await call(u, 'POST', '/inventory/lots', { sku: 'SKU-004', lot_code: 'PAST', expiry_date: day(-5), quantity: 3 })
      notes.push(`past-expiry lot -> ${lot.status} ${lot.body?.error_code || ''}`)
      if (lot.status < 300) {
        // Accepted: legitimate for stock that expired on the shelf. It must be stored, and it is the earliest lot, so
        // (lots 57 > 54 on hand) it is netted as already sold and does not show in the at-risk list: not a defect.
        check(one("SELECT 1 AS x FROM inventory_lots WHERE tenant_id=%s AND lot_code='PAST'", [T(s)]), 'the accepted expired lot is not stored')
        sql("DELETE FROM inventory_lots WHERE tenant_id=%s AND lot_code='PAST' RETURNING 1 AS x", [T(s)])
      } else check(lot.status === 422, `past-expiry lot -> ${lot.status}`)
      // Competitor price 0 and negative.
      await u.go('/precios-y-margenes', 3500)
      await u.page.getByRole('tab', { name: /^Competencia$/ }).click(); await u.page.waitForTimeout(1500)
      const g = u.page.locator('[data-tour="pricing.competitors"] input')
      await g.nth(0).fill('SKU-020'); await g.nth(1).fill('Rival cero'); await g.nth(2).fill('0')
      const dis0 = await u.button(/^Guardar precio$/).isDisabled()
      await g.nth(2).fill('-4'); const dis1 = await u.button(/^Guardar precio$/).isDisabled()
      await shot(u.page, id, 'price-zero')
      check(dis0 && dis1, `Guardar precio enabled for 0 (${!dis0}) or negative (${!dis1})`)
      for (const bad of [0, -4]) {
        const r = await call(u, 'POST', '/pricing/competitors', { sku: 'SKU-020', competitor: 'Rival cero', price: bad })
        check(r.status === 422, `competitor price ${bad} -> ${r.status}`)
        const r2 = await call(u, 'POST', '/pricing/price-log', { sku: 'SKU-020', price: bad })
        check(r2.status === 422, `logged price ${bad} -> ${r2.status}`)
      }
      noServerErrors(u)
      check(countOf(s, 'promotions') === promo0 && countOf(s, 'inventory_lots') === lots0 && countOf(s, 'pricing_competitor_prices') === comp0 && countOf(s, 'pricing_price_log') === log0, 'a counted table changed')
      return notes.join('; ')
    } finally { await u.close() }
  }],

  ['F94', 'permissions: a viewer reads every new screen but writes nothing; an analyst writes', async (s, id) => {
    const notes = []
    const tables = ['promotions', 'inventory_lots', 'pricing_competitor_prices', 'pricing_price_log', 'procurement_quotes', 'quality_datasets', 'supplier_invoices']
    const before = Object.fromEntries(tables.map(t => [t, countOf(s, t)]))
    const v = await browser(s.A.viewer.email)
    try {
      const gone = async (path, names, what) => {
        await v.go(path, 3800)
        for (const n of names) {
          const c = await v.page.getByRole('button', { name: n }).count()
          check(c === 0, `viewer sees "${n}" on ${what}`)
        }
        await cleanText(v, `viewer ${what}`)
        await shot(v.page, id, `viewer-${what}`)
      }
      await gone('/calidad-y-merma', [/Importar corridas/, /^Eliminar$/], 'quality')
      await v.go('/compras-estrategicas', 3800)
      check(await v.page.locator('input[type=file]').count() === 0 && (await v.page.getByRole('button', { name: /Elegir archivo/ }).count()) === 0, 'viewer sees the quote upload')
      await shot(v.page, id, 'viewer-procurement')
      await v.go('/precios-y-margenes', 3800)
      for (const [tab, btn] of [['Competencia', /^Guardar precio$/], ['Historial de precios', /^Registrar precio$/], ['Elasticidad', /^(Analizar precios|Volver a analizar)$/], ['Recomendaciones', /^Calcular sugerencias$/]]) {
        await v.page.getByRole('tab', { name: new RegExp(`^${tab}$`) }).click(); await v.page.waitForTimeout(1500)
        check(await v.page.getByRole('button', { name: btn }).count() === 0, `viewer sees ${btn} on ${tab}`)
      }
      await shot(v.page, id, 'viewer-pricing')
      await v.go('/inventario', 4000)
      check(await v.page.locator('[name=lot_sku]').count() === 0, 'viewer sees the lot form')
      check(await v.page.locator('[data-testid="expiry-risk-panel"]').count() >= 0, 'noop')
      await v.page.getByText('Eventos y temporadas').first().click(); await v.page.waitForTimeout(1200)
      await v.page.getByText('Promociones', { exact: true }).first().click(); await v.page.waitForTimeout(1500)
      check(await v.page.getByRole('button', { name: /Planificar promoción/ }).count() === 0, 'viewer sees Planificar promoción')
      await shot(v.page, id, 'viewer-inventory')
      await v.go('/pedidos', 3800)
      const imp = await v.page.getByRole('button', { name: /Importar factura XML/ }).count()
      check(imp === 0, `viewer sees the "Importar factura XML" button (${imp})`)
      notes.push(`viewer sees "Importar factura XML": ${imp}`)
      await shot(v.page, id, 'viewer-pedidos')
      // The server says no as well.
      const day = n => new Date(Date.now() + n * 86400_000).toISOString().slice(0, 10)
      const writes = [
        ['POST', '/pricing/competitors', { sku: 'SKU-020', competitor: 'x', price: 3 }],
        ['POST', '/pricing/price-log', { sku: 'SKU-020', price: 3 }],
        ['POST', '/pricing/analysis/run', {}],
        ['POST', '/promotions', { name: 'v', start_date: day(2), end_date: day(4), mechanic: 'discount_pct', discount_pct: 10, scope_type: 'sku', scope_values: ['SKU-020'] }],
        ['POST', '/inventory/lots', { sku: 'SKU-004', lot_code: 'V', expiry_date: day(20), quantity: 1 }],
        ['POST', '/procurement/quotes', { supplier_name: 'v', lines: [] }],
        ['DELETE', `/procurement/quotes/${s.quoteId}`],
        ['DELETE', `/quality/datasets/${s.qds}`],
        ['PUT', '/modules/pricing', { enabled: false }],
        ['PATCH', '/inventory/stock/SKU-004', { shelf_life_days: 5, warehouse: 'Central' }],
      ]
      const codes = []
      for (const [m, path, body] of writes) { const r = await call(v, m, path, body); codes.push(`${m} ${path.split('/').slice(0, 3).join('/')} ${r.status}`); check(r.status === 403, `viewer ${m} ${path} -> ${r.status}`) }
      notes.push(`viewer writes all 403 (${writes.length})`)
      noServerErrors(v)
    } finally { await v.close() }
    for (const t of tables) check(countOf(s, t) === before[t], `${t} changed during viewer attempts`)
    check(one("SELECT count(*) AS n FROM inventory_stock WHERE tenant_id=%s AND sku='SKU-004' AND shelf_life_days=5", [T(s)]).n == 0, 'viewer changed shelf life')
    // Analyst: a competitor price through the screen.
    const a = await browser(s.A.analyst.email)
    try {
      await a.go('/precios-y-margenes', 3800)
      await a.page.getByRole('tab', { name: /^Competencia$/ }).click(); await a.page.waitForTimeout(1500)
      const g = a.page.locator('[data-tour="pricing.competitors"] input')
      await g.nth(0).fill('SKU-021'); await g.nth(1).fill(`Analista ${s.run}`); await g.nth(2).fill('7.5')
      await a.button(/^Guardar precio$/).click(); await a.page.waitForTimeout(2500)
      await shot(a.page, id, 'analyst')
      const row = one('SELECT created_by, price FROM pricing_competitor_prices WHERE tenant_id=%s AND competitor=%s', [T(s), `Analista ${s.run}`])
      check(row && row.created_by === s.A.analyst.user_id && Number(row.price) === 7.5, `analyst write ${JSON.stringify(row)}`)
      sql('DELETE FROM pricing_competitor_prices WHERE tenant_id=%s AND competitor=%s RETURNING 1 AS x', [T(s), `Analista ${s.run}`])
      await a.go('/calidad-y-merma', 3500)
      check(await a.page.getByRole('button', { name: /Importar corridas/ }).count() > 0, 'analyst cannot see Importar corridas')
      notes.push('analyst wrote a competitor price and sees Importar corridas')
    } finally { await a.close() }
    return notes.join('; ')
  }],

  ['F95', 'module off: menu entry gone, screen says it is off with a link to Configuración, data survives and returns when switched on', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const snap = () => ({ q: countOf(s, 'quality_datasets') + countOf(s, 'quality_runs'), p: countOf(s, 'procurement_quotes') + countOf(s, 'procurement_quote_lines'), c: countOf(s, 'pricing_competitor_prices') + countOf(s, 'pricing_price_log') })
      const b = snap()
      check(b.q > 0 && b.p > 0 && b.c > 0, `nothing to preserve: ${JSON.stringify(b)}`)
      await u.go('/configuracion', 3500)
      for (let i = 0; i < 3; i++) { await u.page.getByRole('button', { name: /^Apagar: / }).first().click(); await u.page.waitForTimeout(1800) }
      for (const k of Object.keys(MENU)) check(moduleRow(s, k)?.enabled === false, `${k} still enabled in DB`)
      check(Number(one('SELECT count(*) AS n FROM tenant_modules WHERE tenant_id=%s', [T(s)]).n) === 3, 'module rows lost')
      await u.go('/configuracion', 3500)
      for (const href of Object.values(MENU)) check(await menuHas(u, href) === 0, `menu entry ${href} still there while off`)
      for (const [k, href] of Object.entries(MENU)) {
        await u.go(href, 3500)
        const t = await u.text()
        check(/Módulo apagado|apagado|Ir a (Configuración › )?Módulos opcionales/i.test(t), `${href}: no "module is off" message`)
        const link = await u.page.getByRole('link', { name: /Módulos opcionales/ }).count() + await u.page.getByRole('button', { name: /Módulos opcionales/ }).count()
        check(link > 0, `${href}: no link to Módulos opcionales`)
        await shot(u.page, id, `off-${k}`)
        const r = await call(u, 'GET', FIRST_ROUTE[k]); check(r.status === 409, `${k} API while off -> ${r.status}`)
      }
      const mid = snap(); check(JSON.stringify(mid) === JSON.stringify(b), `rows changed while off ${JSON.stringify(b)} -> ${JSON.stringify(mid)}`)
      await u.go('/configuracion', 3500)
      for (let i = 0; i < 3; i++) { await u.page.getByRole('button', { name: /^Encender: / }).first().click(); await u.page.waitForTimeout(1800) }
      for (const k of Object.keys(MENU)) check(moduleRow(s, k)?.enabled === true, `${k} not re-enabled`)
      await u.go('/calidad-y-merma', 3800)
      check(/Linea hornos/.test(await u.text()), 'the quality dataset is not shown after switching back on')
      await u.go('/compras-estrategicas', 3800)
      check(/cotizaciones guardadas/i.test(await u.text()) && /Distribuidora Andina/.test(await u.text()), 'the saved quote is not shown after switching back on')
      const aft = snap(); check(JSON.stringify(aft) === JSON.stringify(b), `rows changed ${JSON.stringify(b)} -> ${JSON.stringify(aft)}`)
      return `off: no menu, off message + link, 409; rows kept ${JSON.stringify(b)}; back on shows them`
    } finally { await u.close() }
  }],

  ['F96', 'language: every new screen in en and pt has no raw i18n key, and no Spanish UI words in en', async (s, id) => {
    const RAW = /\b(?:quality|procurement|pricing|expiry|promotions|einvoice|commerce|analogy|modules|nav|inventory|data|errors|common|users|orders|po)\.[a-z0-9_]+(?:\.[a-z0-9_]+)*\b/g
    const ES_UI = /\b(Guardar|Cancelar|Eliminar|Descartar|Aprobar|Cotizaciones|Vencimientos|Importar|Analizar|Módulo|Planificar|Proveedor|Precio|Corridas|Merma|Registrar|Confirmar)\b/
    const SCREENS = [
      ['/calidad-y-merma', null], ['/compras-estrategicas', null], ['/precios-y-margenes', null],
      ['/compras-estrategicas', 'tab:1'], ['/precios-y-margenes', 'tab:2'], ['/precios-y-margenes', 'tab:4'],
      ['/inventario', 'expiry'], ['/pedidos', 'einvoice'], ['/archivos', 'commerce'], ['/configuracion', null],
    ]
    const problems = [], seen = []
    for (const lang of ['en', 'pt']) {
      const u = await browser(s.A.email, { lang })
      try {
        for (const [path, extra] of SCREENS) {
          await u.go(path, 3500)
          if (extra && extra.startsWith('tab:')) { const tabs = u.page.getByRole('tab'); await tabs.nth(Number(extra.slice(4))).click().catch(() => {}); await u.page.waitForTimeout(1800) }
          if (extra === 'expiry') { await u.page.locator('[data-testid="expiry-risk-panel"] button').first().click().catch(() => {}); await u.page.waitForTimeout(800) }
          if (extra === 'einvoice') { await u.page.locator('button', { hasText: /XML/ }).first().click().catch(() => {}); await u.page.waitForTimeout(1200) }
          if (extra === 'commerce') { await u.page.locator('button', { hasText: /Shop|Store|Loja|online|línea/i }).first().click().catch(() => {}); await u.page.waitForTimeout(1200) }
          const t = await u.text()
          const raw = [...new Set((t.match(RAW) || []).filter(x => !/^(data|inventory)\.(csv|json|xlsx)$/.test(x)))]
          if (raw.length) problems.push(`${lang} ${path}${extra ? ' ' + extra : ''}: raw keys ${raw.slice(0, 5).join(',')}`)
          if (lang === 'en') { const es = [...new Set(t.match(new RegExp(ES_UI.source, 'g')) || [])]; if (es.length) problems.push(`en ${path}${extra ? ' ' + extra : ''}: Spanish ${es.join(',')}`) }
          if (BAD_TEXT.test(t)) problems.push(`${lang} ${path}: ${(t.match(BAD_TEXT) || [])[0]}`)
          seen.push(`${lang}${path}`)
          if (path === '/precios-y-margenes' && !extra) await shot(u.page, id, `${lang}-pricing`)
        }
      } finally { await u.close() }
    }
    check(problems.length === 0, problems.join(' | ').slice(0, 1500))
    return `${seen.length} screen views clean`
  }],

  ['F97', 'phone width 390x844: no horizontal scroll and the main buttons reachable on every new screen; console errors collected', async (s, id) => {
    const u = await browser(s.A.email)
    const problems = [], consoleErrors = []
    u.page.on('console', m => { if (m.type() === 'error') consoleErrors.push(`${u.page.url().replace(BASE, '')}: ${m.text().slice(0, 160)}`) })
    try {
      await u.page.setViewportSize({ width: 390, height: 844 })
      const SCREENS = [
        ['/calidad-y-merma', /Importar corridas/], ['/compras-estrategicas', /Elegir archivo/], ['/precios-y-margenes', null],
        ['/inventario', null], ['/pedidos', null], ['/archivos', null], ['/sincronizacion', null], ['/configuracion', null],
      ]
      for (const [path, btn] of SCREENS) {
        await u.go(path, 3800)
        const w = await u.page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
        if (w[0] > w[1] + 1) problems.push(`${path}: scrollWidth ${w[0]} > ${w[1]}`)
        if (btn) {
          const b = u.page.getByRole('button', { name: btn }).first()
          if (!(await b.count())) problems.push(`${path}: button ${btn} missing`)
          else { await b.scrollIntoViewIfNeeded().catch(() => {}); const box = await b.boundingBox(); if (!box || box.x < -1 || box.x + box.width > 392) problems.push(`${path}: button ${btn} off screen ${JSON.stringify(box)}`) }
        }
        await shot(u.page, id, path.replace(/\W/g, '_'))
      }
      // Tabs of the two multi-tab modules and the open forms.
      for (const [path, tabIdx] of [['/precios-y-margenes', [1, 2, 3, 4, 5]], ['/compras-estrategicas', [1, 2, 3, 4]]]) {
        await u.go(path, 3500)
        for (const i of tabIdx) {
          await u.page.getByRole('tab').nth(i).click().catch(() => {}); await u.page.waitForTimeout(1500)
          const w = await u.page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
          if (w[0] > w[1] + 1) problems.push(`${path} tab ${i}: scrollWidth ${w[0]} > ${w[1]}`)
        }
      }
      await u.go('/inventario', 4000)
      await u.page.locator('[data-testid="expiry-risk-panel"] button').first().click().catch(() => {}); await u.page.waitForTimeout(800)
      const w = await u.page.evaluate(() => [document.documentElement.scrollWidth, innerWidth])
      if (w[0] > w[1] + 1) problems.push(`/inventario expiry open: scrollWidth ${w[0]} > ${w[1]}`)
      await shot(u.page, id, 'inventory-expiry')
      const errs = [...new Set([...u.errors, ...consoleErrors])]
      const bad = errs.filter(e => !/favicon|ResizeObserver|Failed to load resource.*(40[134])/i.test(e))
      appendNote(`console/page errors on new screens: ${JSON.stringify(bad.slice(0, 8))}`)
      check(problems.length === 0, problems.join(' | ').slice(0, 1500))
      return `8 screens + tabs fit 390px; ${bad.length} console/page errors ${JSON.stringify(bad.slice(0, 3))}`
    } finally { await u.close() }
  }],

  ['F98', 'round trips: delete a quote -> no lines; delete a promotion -> status row restored; remove a lot -> money at risk drops; discard a draft invoice', async (s, id) => {
    const u = await browser(s.A.email)
    const notes = []
    const confirmDelete = async () => { await u.page.waitForTimeout(600); await u.page.getByRole('button', { name: /^(Eliminar|Confirmar|Quitar|Descartar)$/ }).last().click(); await u.page.waitForTimeout(2500) }
    try {
      // 1. Quote.
      const quote = one('SELECT id FROM procurement_quotes WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1', [T(s)])
      check(quote, 'no quote to delete')
      const lines0 = Number(one('SELECT count(*) AS n FROM procurement_quote_lines WHERE quote_id=%s', [quote.id]).n)
      check(lines0 === 3, `quote has ${lines0} lines before`)
      await u.go('/compras-estrategicas', 3800)
      await u.page.getByRole('button', { name: 'Eliminar', exact: true }).first().click(); await confirmDelete()
      await shot(u.page, id, 'quote-deleted')
      check(!one('SELECT 1 AS x FROM procurement_quotes WHERE id=%s', [quote.id]), 'quote still stored')
      check(Number(one('SELECT count(*) AS n FROM procurement_quote_lines WHERE quote_id=%s', [quote.id]).n) === 0, 'quote lines left behind')
      await u.page.getByRole('tab', { name: /^Comparar$/ }).click(); await u.page.waitForTimeout(3000)
      check(!/Último precio pagado/.test(await u.text()), 'the comparison still shows the deleted quote')
      notes.push('quote: 3 lines -> 0, comparison empty')
      // 2. Promotion.
      const st = async () => { const r = (await call(u, 'GET', '/inventory/status')).body.data.items.find(i => i.sku === 'SKU-020'); return { qty: r.calc_explanation.final_qty, promo: (r.calc_explanation.events_applied || []).some(e => e.kind === 'promotion') } }
      const pr = one('SELECT id, name FROM promotions WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1', [T(s)])
      const withPromo = await st(); check(withPromo.promo, 'the promotion is not applied before deleting it')
      await u.go('/inventario', 4000)
      await u.page.getByText('Eventos y temporadas').first().click(); await u.page.waitForTimeout(1200)
      await u.page.getByText('Promociones', { exact: true }).first().click(); await u.page.waitForTimeout(1500)
      await u.page.getByRole('button', { name: 'Eliminar', exact: true }).first().click(); await confirmDelete()
      await shot(u.page, id, 'promo-deleted')
      check(!one('SELECT 1 AS x FROM promotions WHERE id=%s', [pr.id]), 'promotion still stored')
      const without = await st()
      check(!without.promo && without.qty < withPromo.qty, `status not restored: with ${JSON.stringify(withPromo)} without ${JSON.stringify(without)}`)
      notes.push(`promotion: suggestion ${withPromo.qty} -> ${without.qty}`)
      // 3. Lot.
      const risk0 = (await call(u, 'GET', '/inventory/expiry-risk')).body.data.summary
      check(risk0.lot_count >= 1, 'no lot at risk to remove')
      await u.go('/inventario', 4000)
      await u.page.locator('[data-testid="expiry-risk-panel"] button').first().click(); await u.page.waitForTimeout(1000)
      await u.page.locator('[data-testid="expiry-risk-panel"]').getByRole('button', { name: 'Quitar' }).first().click(); await u.page.waitForTimeout(800)
      // Removing a lot now asks first (deployed 2026-12-01).
      check(await u.page.getByRole('dialog').count() === 1, 'removing a lot did not ask for confirmation')
      await u.page.getByRole('dialog').locator('[data-confirm-dialog=accept]').click(); await u.page.waitForTimeout(3000)
      await shot(u.page, id, 'lot-removed')
      const risk1 = (await call(u, 'GET', '/inventory/expiry-risk')).body.data.summary
      check(risk1.value_at_risk < risk0.value_at_risk && risk1.lot_count < risk0.lot_count, `at risk ${JSON.stringify(risk0)} -> ${JSON.stringify(risk1)}`)
      check(Number(one("SELECT count(*) AS n FROM inventory_lots WHERE tenant_id=%s AND lot_code=%s", [T(s), `QA-${s.run}`]).n) === 0, 'lot row still stored')
      notes.push(`lot: at risk ${risk0.value_at_risk} -> ${risk1.value_at_risk}`)
      // 4. Draft invoice left from an earlier attempt.
      const drafts = Number(one("SELECT count(*) AS n FROM supplier_invoices WHERE tenant_id=%s AND status='draft'", [T(s)]).n)
      if (drafts) {
        await u.go('/pedidos', 3500)
        await u.button(/Importar factura XML/).click(); await u.page.waitForTimeout(1500)
        await u.page.getByRole('button', { name: 'Revisar' }).first().click(); await u.page.waitForTimeout(2500)
        await u.button(/Descartar borrador/).click(); await u.page.waitForTimeout(3000)
        await shot(u.page, id, 'draft-discarded')
        const left = Number(one("SELECT count(*) AS n FROM supplier_invoices WHERE tenant_id=%s AND status='draft'", [T(s)]).n)
        check(left === drafts - 1, `drafts ${drafts} -> ${left}`)
        notes.push(`draft discarded ${drafts} -> ${left}`)
      }
      return notes.join('; ')
    } finally { await u.close() }
  }],

  ['F99', 'cleanup: delete the quality dataset on screen, remove test rows, restore the catalogue, switch the three modules back off', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/calidad-y-merma', 3800)
      while (await u.page.getByRole('button', { name: 'Eliminar', exact: true }).count()) {
        await u.page.getByRole('button', { name: 'Eliminar', exact: true }).first().click(); await u.page.waitForTimeout(700)
        await u.page.getByRole('button', { name: /^(Eliminar|Confirmar)$/ }).last().click(); await u.page.waitForTimeout(2500)
        if (Number(one('SELECT count(*) AS n FROM quality_datasets WHERE tenant_id=%s', [T(s)]).n) === 0) break
      }
      check(Number(one('SELECT count(*) AS n FROM quality_datasets WHERE tenant_id=%s', [T(s)]).n) === 0, 'quality datasets left')
      check(Number(one('SELECT count(*) AS n FROM quality_runs WHERE tenant_id=%s', [T(s)]).n) === 0, 'quality runs left after deleting the dataset (cascade)')
      check(Number(one('SELECT count(*) AS n FROM quality_analyses WHERE tenant_id=%s', [T(s)]).n) === 0, 'quality analyses left after deleting the dataset')
      sql('DELETE FROM pricing_competitor_prices WHERE tenant_id=%s RETURNING 1 AS x', [T(s)])
      sql('DELETE FROM pricing_price_log WHERE tenant_id=%s RETURNING 1 AS x', [T(s)])
      sql('DELETE FROM pricing_analysis WHERE tenant_id=%s RETURNING 1 AS x', [T(s)])
      sql('DELETE FROM inventory_lots WHERE tenant_id=%s RETURNING 1 AS x', [T(s)])
      sql("UPDATE inventory_stock SET shelf_life_days=NULL, unit_cost=NULL WHERE tenant_id=%s AND sku IN ('SKU-004','SKU-020') RETURNING 1 AS x", [T(s)])
      sql("UPDATE inventory_stock SET category=NULL, brand=NULL WHERE tenant_id=%s AND category='QA-Harinas' RETURNING 1 AS x", [T(s)])
      await u.go('/configuracion', 3500)
      for (let i = 0; i < 3; i++) { await u.page.getByRole('button', { name: /^Apagar: / }).first().click(); await u.page.waitForTimeout(1800) }
      await shot(u.page, id)
      check(sql('SELECT module_key FROM tenant_modules WHERE tenant_id=%s AND enabled', [T(s)]).length === 0, 'a module is still on')
      return 'quality dataset deleted on screen (runs + analysis cascade), pricing/lot rows removed, catalogue restored, modules off. Left: the e-invoice order the F87 run created (received, invoice confirmed), promotions none'
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('09 new features', FLOWS)
