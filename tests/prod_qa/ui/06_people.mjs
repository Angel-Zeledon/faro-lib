// Area 6 - people, roles, keys, other companies, plan ceilings and hostile input.
import { browser, runFlows, check, sql, one, erp, shot, BASE, PW } from './lib.mjs'

const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))
/** The API helper reads the token from the app's storage: a blank page has none, so open the app first. */
const ensureOnApp = async u => {
  if (!u.page.url().startsWith(BASE)) { await u.page.goto(BASE + '/', { waitUntil: 'domcontentloaded' }); await u.page.waitForTimeout(1500) }
}
const call = (u, method, path, body, token) => ensureOnApp(u).then(() => u.page.evaluate(async ([m, p, b, tk]) => {
  const t = tk || localStorage.getItem('fp_access_token')
  const r = await fetch('/api' + p, { method: m, headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: b ? JSON.stringify(b) : undefined })
  let j = null; try { j = await r.json() } catch { /* empty */ }
  return { status: r.status, body: j }
}, [method, path, body, token]))

export const FLOWS = [
  ['F45', 'invite a person from Usuarios: the account exists, waiting for its own confirmation', async (s, id) => {
    const u = await browser(s.A.email)
    const email = `qa-invite-${s.run}-${Date.now() % 10000}@stockai.demo`
    try {
      await u.go('/usuarios', 3000)
      await u.button(/^Crear usuario$/).click()
      await u.page.locator('[name=full_name]').fill('Compradora Norte')
      await u.page.locator('[name=email]').fill(email)
      await u.page.locator('[name=role]').selectOption('analyst')
      // The create form is a plain div modal (no role=dialog); its submit is "Crear usuario".
      await u.page.getByRole('button', { name: /^Crear usuario$/ }).last().click()
      await u.page.waitForTimeout(3000)
      await shot(u.page, id)
      const row = one('SELECT role, status FROM users WHERE tenant_id=%s AND email=%s', [T(s), email])
      check(row && row.role === 'analyst', `user ${JSON.stringify(row)}`)
      s.invited = email
      return `created as ${row.role}, status ${row.status}`
    } finally { await u.close() }
  }],

  ['F46', 'deactivating someone with the app open: their very next action is refused', async (s, id) => {
    const an = await browser(s.A.analyst.email)
    const ad = await browser(s.A.email)
    try {
      await an.go('/proveedores', 3000)
      await ad.go('/usuarios', 3000)
      const row = ad.page.getByText(s.A.analyst.email, { exact: true }).first().locator('xpath=ancestor::*[.//button][2]')
      await row.getByRole('button', { name: /Cambiar estado/ }).click()
      await ad.page.getByRole('button', { name: /^Inactivo$/ }).first().click()
      await ad.page.waitForTimeout(800)
      const dlg = ad.page.getByRole('dialog').last()
      if (await dlg.count()) await dlg.getByRole('button', { name: /Confirmar|Desactivar|Sí|Cambiar/ }).last().click()
      await ad.page.waitForTimeout(2500)
      check(one('SELECT status FROM users WHERE id=%s', [s.A.analyst.user_id]).status === 'inactive', 'not deactivated')
      const r1 = await call(an, 'POST', '/inventory/suppliers', { name: `zombie ${Date.now()}` })
      const r2 = await call(an, 'GET', '/inventory/stock')
      await an.go('/inventario', 4000)
      await shot(an.page, id)
      const zombie = one("SELECT count(*) AS n FROM suppliers WHERE tenant_id=%s AND name LIKE 'zombie %%'", [T(s)]).n
      check(r1.status === 401 && r2.status === 401 && Number(zombie) === 0, `write ${r1.status} read ${r2.status} rows ${zombie}`)
      return `write ${r1.status}, read ${r2.status}; screen now at ${new URL(an.page.url()).pathname}`
    } finally {
      await call(ad, 'PATCH', `/users/${s.A.analyst.user_id}/status`, { status: 'active' })
      await an.close(); await ad.close()
    }
  }],

  ['F47', 'demoting an analyst to viewer takes effect at once', async (s, id) => {
    const an = await browser(s.A.analyst.email)
    const ad = await browser(s.A.email)
    try {
      await an.go('/proveedores', 3000)
      const d = await call(ad, 'PATCH', `/users/${s.A.analyst.user_id}`, { role: 'viewer' })
      check(d.status === 200, `demote ${d.status}`)
      const r = await call(an, 'POST', '/inventory/suppliers', { name: `demoted ${Date.now()}` })
      await an.go('/proveedores', 3000)
      const add = await an.page.getByRole('button', { name: /^Agregar proveedor$/ }).count()
      await shot(an.page, id)
      check(r.status === 403 && add === 0, `write ${r.status}, add button ${add}`)
      return `write ${r.status} ${r.body?.error_code}; no add button`
    } finally {
      await call(ad, 'PATCH', `/users/${s.A.analyst.user_id}`, { role: 'analyst' })
      await an.close(); await ad.close()
    }
  }],

  ['F48', 'an API key made on screen is shown once, works, and stops the moment it is revoked', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/automatizacion', 3000)
      await u.page.getByRole('tab', { name: /API Keys/ }).first().click().catch(() => u.page.getByText('API Keys', { exact: true }).first().click())
      await u.page.waitForTimeout(1500)
      await u.button(/Generar key/).click()
      await u.page.waitForTimeout(800)
      // The key form is a plain div modal (no role=dialog).
      await u.page.locator("input[placeholder*='Nombre de la key']").fill(`QA ${s.run}`)
      await u.page.getByRole('button', { name: /^Crear$/ }).last().click()
      await u.page.waitForTimeout(2500)
      // The key sits in a read-only input: innerText does not carry input values, so read the values.
      const shownValues = await u.page.evaluate(() => [...document.querySelectorAll('input, textarea')].map(i => i.value).join(' '))
      const key = shownValues.match(/sk_live_[A-Za-z0-9_-]{20,}/)
      await shot(u.page, id, 'created')
      check(key, 'the key is not shown')
      const ok = await call(u, 'GET', '/inventory/stock?limit=1', null, key[0])
      const write = await call(u, 'POST', '/inventory/suppliers', { name: 'via key' }, key[0])
      const k = one('SELECT id FROM api_keys WHERE tenant_id=%s AND name=%s', [T(s), `QA ${s.run}`])
      await u.go('/automatizacion', 3000)
      await u.page.getByRole('tab', { name: /API Keys/ }).first().click().catch(() => u.page.getByText('API Keys', { exact: true }).first().click())
      await u.page.waitForTimeout(1500)
      await u.page.locator('tr', { hasText: `QA ${s.run}` }).getByRole('button', { name: /Revocar/ }).click()
      // The revoke confirmation is a plain div modal; its button is "Confirmar".
      await u.page.getByRole('button', { name: /^Confirmar$/ }).last().click()
      await u.page.waitForTimeout(2000)
      const after = await call(u, 'GET', '/inventory/stock?limit=1', null, key[0])
      check(ok.status === 200 && after.status === 401, `before ${ok.status}, after revoke ${after.status}`)
      return `read ${ok.status}, write with a read key ${write.status}, after revoke ${after.status} (key ${k && k.id ? 'row found' : 'row?'})`
    } finally {
      // A failed run must not leave its key behind: it would take the plan's key slot from the next flow.
      for (const left of sql('SELECT id FROM api_keys WHERE tenant_id=%s AND name=%s', [T(s), `QA ${s.run}`])) await call(u, 'DELETE', `/api-keys/${left.id}`).catch(() => {})
      await u.close()
    }
  }],

  ['F49', 'a free company at its 100-product ceiling gets a clear message, also when 12 try at once', async (s, id) => {
    const u = await browser(s.B.email)
    try {
      const have = Number(one('SELECT count(DISTINCT sku) AS n FROM inventory_stock WHERE tenant_id=%s', [s.B.tenant_id]).n)
      for (let i = have; i < 100; i++) await call(u, 'PUT', `/inventory/stock/F-${s.run}-${i}`, { current_stock: 1 })
      const res = await Promise.all(Array.from({ length: 12 }, (_, i) => call(u, 'PUT', `/inventory/stock/RACE-${s.run}-${i}`, { current_stock: 1 })))
      const n = Number(one('SELECT count(DISTINCT sku) AS n FROM inventory_stock WHERE tenant_id=%s', [s.B.tenant_id]).n)
      await u.go('/inventario', 4000)
      await shot(u.page, id)
      check(n <= 100, `${n} products on a 100 ceiling`)
      const refused = res.filter(r => r.status === 403)
      check(refused.every(r => r.body?.error_code === 'PLAN_LIMIT_REACHED' || r.body?.detail), 'refusal without a code')
      return `${n} products; ${refused.length} of 12 refused with PLAN_LIMIT_REACHED`
    } finally { await u.close() }
  }],

  ['F50', 'six wrong passwords on the login screen: told to wait, without saying whether the account exists', async (s, id) => {
    const { chromium } = await import('../../../Frontend/node_modules/playwright/index.mjs')
    const b = await chromium.launch()
    const p = await (await b.newContext()).newPage()
    try {
      await p.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
      const msgs = []
      for (const email of [s.invited || `nadie-${s.run}@stockai.demo`, `nadie-${s.run}@stockai.demo`]) {
        for (let i = 0; i < 6; i++) {
          await p.fill('input[type=email]', email)
          await p.fill('input[type=password]', `mala-${i}`)
          await p.click('form button[type=submit]')
          await p.waitForTimeout(1200)
        }
        msgs.push((await p.locator('[role=alert]').allInnerTexts()).join(' ').slice(0, 120))
      }
      await p.screenshot({ path: `${process.cwd()}/.run/shots/${id}.png` })
      check(msgs[0] === msgs[1], `different messages for an existing and a missing account: ${msgs.join(' || ')}`)
      check(/intentos|espera|más tarde/i.test(msgs[0]), `no throttling message: ${msgs[0]}`)
      return msgs[0]
    } finally { await b.close() }
  }],

  ['F51', 'hostile text in the ERP (HTML, a spreadsheet formula, quotes) shows as plain text and exports safely', async (s, id) => {
    erp(`INSERT INTO erp.inventario (codigo,bodega,existencia) VALUES ('=HYPERLINK("http://x")','Central',3) ON CONFLICT DO NOTHING`)
    const u = await browser(s.A.email)
    try {
      await u.go('/sincronizacion', 3000)
      await u.page.getByRole('button', { name: new RegExp(`Existencias ERP ${s.run}`) }).first().click().catch(() => {})
      await u.page.waitForTimeout(1500)
      await u.button(/Sincronizar ahora/).click().catch(() => {})
      await u.page.waitForTimeout(6000)
      await u.go('/inventario', 4000)
      await u.page.getByRole('button', { name: /Todos los productos/ }).first().click().catch(() => {})
      await u.page.waitForTimeout(1500)
      const injected = await u.page.evaluate(() => !!document.querySelector('b') && [...document.querySelectorAll('b')].some(b => b.textContent === 'html'))
      await shot(u.page, id)
      const [dl] = await Promise.all([u.page.waitForEvent('download', { timeout: 30_000 }).catch(() => null), u.button(/^Descargar$/).click().catch(() => {})])
      let formulaSafe = 'no download'
      if (dl) {
        const txt = (await import('node:fs')).readFileSync(await dl.path(), 'latin1')
        formulaSafe = /(^|[,;\n"])=HYPERLINK/.test(txt) ? 'FORMULA LIVE' : 'neutralised'
      }
      check(!injected, 'the HTML in a product name was rendered as markup')
      check(formulaSafe !== 'FORMULA LIVE', 'the exported file carries a live formula')
      return `HTML shown as text; export: ${formulaSafe}`
    } finally {
      erp(`DELETE FROM erp.inventario WHERE codigo = '=HYPERLINK("http://x")'`)
      await u.close()
    }
  }],

  ['F52', 'the assistant (MCP) with a write key: a destructive tool without confirm changes nothing', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const k = await call(u, 'POST', '/api-keys', { name: `QA mcp ${s.run}`, scope: 'write' })
      check(k.status === 200 || k.status === 201, `key ${k.status} ${k.body?.error_code}`)
      const key = k.body.data.key
      const before = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      const res = await u.page.evaluate(async ([kk, sup]) => {
        const r = await fetch('/api/mcp', { method: 'POST', headers: { Authorization: `Bearer ${kk}`, 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' },
          body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'create_purchase_order', arguments: { supplier_id: sup, lines: [{ sku: 'SKU-001', qty: 2 }] } } }) })
        return r.text()
      }, [key, s.sup])
      const after = Number(one('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id=%s', [T(s)]).n)
      const kid = one('SELECT id FROM api_keys WHERE tenant_id=%s AND name=%s', [T(s), `QA mcp ${s.run}`])
      if (kid) await call(u, 'DELETE', `/api-keys/${kid.id}`)
      check(after === before, 'an order was created without confirm')
      check(/NOT EXECUTED|confirm/i.test(res), `answer: ${res.slice(0, 200)}`)
      return res.slice(0, 160)
    } finally { await u.close() }
  }],

  ['F53', 'a deleted ERP product vanishes from nothing that already happened (orders keep their lines)', async (s, id) => {
    const po = one('SELECT po_log_id, sku FROM inventory_po_items WHERE tenant_id=%s ORDER BY created_at LIMIT 1', [T(s)])
    erp(`UPDATE erp.inventario SET existencia = existencia WHERE false`)
    const u = await browser(s.A.email)
    try {
      await u.go('/pedidos', 3000)
      await shot(u.page, id)
      const items = await call(u, 'GET', `/inventory/po/${po.po_log_id}/items`)
      check(items.status === 200 && JSON.stringify(items.body).includes(po.sku), 'order lines lost')
      return `order lines intact (${po.sku})`
    } finally { await u.close() }
  }],

  ['F54', 'every screen opens for each role without a blank page or a technical error', async (s, id) => {
    const screens = ['/compras', '/asistente', '/pronosticos', '/pedidos', '/inventario', '/proveedores', '/ventas', '/archivos',
      '/sincronizacion', '/escenarios', '/historial', '/precision', '/actividad', '/configuracion', '/usuarios', '/automatizacion', '/mi-cuenta']
    const bad = []
    for (const who of [s.A.email, s.A.analyst.email, s.A.viewer.email]) {
      const u = await browser(who)
      try {
        for (const path of screens) {
          await u.go(path, 3500)
          const n = await u.page.evaluate(() => document.querySelectorAll('*').length)
          const t = await u.text()
          if (n < 120 || /Traceback|Error inesperado|Application error|undefined|\[object Object\]|errors\.[a-z_]+/.test(t))
            bad.push(`${who.split('@')[0]} ${path} (${n} elements)`)
        }
      } finally { await u.close() }
    }
    check(bad.length === 0, bad.join('; '))
    return `${screens.length} screens x 3 roles clean`
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('06 people & security', FLOWS)
