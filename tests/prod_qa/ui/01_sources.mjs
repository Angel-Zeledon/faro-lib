// Area 1 - connecting the customer's database (Fuentes de datos, /archivos).
import { browser, runFlows, check, sql, one, erp, erpDocker, shot, secret } from './lib.mjs'
import { join } from 'node:path'
import { RUN } from './lib.mjs'

const HOST = process.env.QA_CLIENT_DB_HOST || '179.236.228.223'
const PORT = process.env.QA_CLIENT_DB_PORT || '6543'
const T = s => s.A.tenant_id

async function openNewDbForm(u) {
  await u.go('/archivos', 2500)
  await u.button(/Nueva fuente de datos/).click()
  await u.page.waitForTimeout(500)
  await u.button(/^Base de datos$/).click()
  await u.page.waitForTimeout(800)
}

async function fillDb(u, { name, host = HOST, port = PORT, password, ca = true }) {
  const p = u.page
  await p.locator('input[name=name]').fill(name)
  await p.locator('select[name=engine]').selectOption('postgresql').catch(() => {})
  await p.locator('input[name=host]').fill(host)
  await p.locator('input[name=port]').fill(String(port))
  await p.locator('input[name=database]').fill('postgres')
  await p.locator('input[name=username]').fill('stockai_ro')
  await p.locator('input[name=password]').fill(password)
  if (ca) {
    await p.locator('select[name=ssl_mode]').selectOption('verify-ca')
    await p.locator('input[type=file]').last().setInputFiles(join(RUN, 'ca.crt'))
  } else {
    await p.locator('select[name=ssl_mode]').selectOption('require').catch(() => {})
  }
}

async function openSource(u, name) {
  await u.go('/archivos', 2500)
  await u.page.getByText(name, { exact: true }).first().click()
  await u.page.waitForTimeout(2500)
}

async function runQuery(u, text) {
  const p = u.page
  const ed = p.locator('.cm-content, textarea').last()
  await ed.click()
  await p.keyboard.press('Control+A')
  await p.keyboard.press('Delete')
  await p.keyboard.insertText(text)
  await u.button(/^Ejecutar$/).click()
}

const sourceName = s => `ERP cliente ${s.run}`

export const FLOWS = [
  ['F01', 'connect the customer Postgres with TLS (verify-ca and its certificate) from the form', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openNewDbForm(u)
      await fillDb(u, { name: sourceName(s), password: secret('client_db_password') })
      await shot(u.page, id, 'form')
      await u.button(/Crear conexión/).click()
      check(await u.waitText(/Conectada/, 60_000), 'no "Conectada" after creating the connection')
      await u.button(/Probar conexión/).click().catch(() => {})
      await u.page.waitForTimeout(4000)
      await shot(u.page, id)
      const row = one("SELECT id, connection_status, sql_config::text AS cfg FROM datasets WHERE tenant_id=%s AND name=%s AND source_type='sql'", [T(s), sourceName(s)])
      check(row, 'no data source row')
      check(row.connection_status === 'connected', `status ${row.connection_status}`)
      check(!row.cfg.includes(secret('client_db_password')), 'the password is stored in clear text')
      s.src = row.id
      return `source ${row.id} connected; password stored encrypted`
    } finally { await u.close() }
  }],

  ['F02', 'a wrong password: the screen says which step failed, in words, with no technical dump', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openNewDbForm(u)
      await fillDb(u, { name: `Mala clave ${s.run}`, password: 'clave-equivocada' })
      await u.button(/Crear conexión/).click()
      await u.page.waitForTimeout(3000)
      await u.button(/Probar conexión/).click().catch(() => {})
      await u.page.waitForTimeout(5000)
      await shot(u.page, id)
      const t = await u.text()
      check(!/Traceback|psycopg|password authentication failed for user/.test(t), 'raw driver text on screen')
      check(/contraseña|usuario|credenciales|autentic/i.test(t), 'no human explanation of the failure')
      const row = one("SELECT id, connection_status FROM datasets WHERE tenant_id=%s AND name=%s", [T(s), `Mala clave ${s.run}`])
      return `status ${row && row.connection_status}`
    } finally { await u.close() }
  }],

  ['F03', 'pointing the connection at the server itself (127.0.0.1, the app database) is refused', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const seen = []
      for (const host of ['127.0.0.1', '172.16.1.5', 'localhost']) {
        await openNewDbForm(u)
        await fillDb(u, { name: `Interno ${host} ${s.run}`, host, port: 5432, password: 'x', ca: false })
        await u.button(/Crear conexión/).click()
        await u.page.waitForTimeout(3000)
        await u.button(/Probar conexión/).click().catch(() => {})
        await u.page.waitForTimeout(3000)
        const t = await u.text()
        seen.push(`${host}: ${/no está permitid|no permitid|privad|interna|not allowed/i.test(t) ? 'refused' : 'NOT refused?'}`)
      }
      await shot(u.page, id)
      check(seen.every(x => x.endsWith('refused')), seen.join(', '))
      const n = one("SELECT count(*) AS n FROM datasets WHERE tenant_id=%s AND name LIKE 'Interno %%' AND connection_status='connected'", [T(s)]).n
      check(Number(n) === 0, `${n} internal connections marked connected`)
      return seen.join(', ')
    } finally { await u.close() }
  }],

  ['F04', 'a viewer sees the sources but has no way to add or delete one', async (s, id) => {
    const u = await browser(s.A.viewer.email)
    try {
      await u.go('/archivos', 3000)
      await shot(u.page, id)
      const add = await u.page.getByRole('button', { name: /Nueva fuente de datos/ }).count()
      await u.page.getByText(sourceName(s), { exact: true }).first().click().catch(() => {})
      await u.page.waitForTimeout(2000)
      const del = await u.page.getByRole('button', { name: /Eliminar/ }).count()
      const run = await u.page.getByRole('button', { name: /^Ejecutar$/ }).count()
      check(add === 0 && del === 0, `viewer sees add=${add} delete=${del}`)
      return `add ${add}, delete ${del}, run query ${run}`
    } finally { await u.close() }
  }],

  ['F05', 'the query editor reads the customer data (row count matches the ERP)', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openSource(u, sourceName(s))
      await runQuery(u, 'select count(*) as filas from erp.ventas')
      await u.page.waitForTimeout(4000)
      await shot(u.page, id)
      const expected = erp('select count(*) from erp.ventas')
      const t = await u.text()
      check(t.replace(/[\s.,]/g, '').includes(expected), `ERP has ${expected} rows; not on screen`)
      return `${expected} rows shown`
    } finally { await u.close() }
  }],

  ['F06', 'typing a DELETE / DROP in the editor is refused and the ERP keeps its rows', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const before = erp('select count(*) from erp.ventas')
      await openSource(u, sourceName(s))
      const out = []
      for (const q of ['delete from erp.ventas', 'drop table erp.ventas', 'select 1; delete from erp.ventas']) {
        await runQuery(u, q)
        await u.page.waitForTimeout(2500)
        const t = await u.text()
        out.push(/Solo se permiten consultas de lectura|Solo se puede ejecutar una consulta a la vez/.test(t) ? 'refused' : 'NO message')
      }
      await shot(u.page, id)
      const after = erp('select count(*) from erp.ventas')
      check(before === after, `ERP rows ${before} -> ${after}`)
      check(out.every(x => x === 'refused'), out.join(', '))
      return `${out.join(', ')}; ERP rows ${after}`
    } finally { await u.close() }
  }],

  ['F07', 'a runaway query is stopped with a message; the app keeps answering meanwhile', async (s, id) => {
    const u = await browser(s.A.email)
    const v = await browser(s.A.viewer.email)
    try {
      await openSource(u, sourceName(s))
      const t0 = Date.now()
      await runQuery(u, 'select count(*) from erp.ventas a, erp.ventas b')
      await v.go('/inventario', 1000)
      const other = Date.now() - t0
      const stopped = await u.waitText(/superó el tiempo máximo/, 90_000)
      await shot(u.page, id)
      check(stopped, 'no time-out message within 90 s')
      return `stopped after ${Math.round((Date.now() - t0) / 1000)} s; another person's page loaded in ${other} ms meanwhile`
    } finally { await u.close(); await v.close() }
  }],

  ['F08', 'the table browser lists the customer tables and drops one into the editor', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openSource(u, sourceName(s))
      const t = await u.text()
      check(/erp\.ventas/.test(t) && /erp\.inventario/.test(t), 'tables not listed')
      check(!/pg_authid|pg_catalog/.test(t), 'system catalogs listed')
      await u.page.getByRole('button', { name: /Usar en el editor: ventas/ }).first().click()
      await u.page.waitForTimeout(800)
      await u.button(/^Ejecutar$/).click()
      await u.page.waitForTimeout(3500)
      await shot(u.page, id)
      return 'listed and used'
    } finally { await u.close() }
  }],

  ['F09', 'save the sales query and keep the sales in step with the database', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await openSource(u, sourceName(s))
      await runQuery(u, 'select fecha, codigo as sku, sum(cantidad) as unidades from erp.ventas group by 1,2 order by 1,2')
      await u.page.waitForTimeout(3000)
      await u.button(/Guardar consulta/).click()
      await u.page.waitForTimeout(2000)
      await u.button(/Conectar y cargar ventas/).click()
      check(await u.waitText(/Ventas conectadas a la base de datos/, 120_000), 'the sync card never said connected')
      await shot(u.page, id)
      const row = one('SELECT dataset_id, status FROM sales_syncs WHERE tenant_id=%s AND source_id=%s', [T(s), s.src])
      check(row && row.status === 'ok', `sync row ${JSON.stringify(row)}`)
      const n = one('SELECT row_count FROM datasets WHERE id=%s', [row.dataset_id]).row_count
      const exp = erp('select count(*) from (select fecha, codigo from erp.ventas group by 1,2) x')
      check(String(n) === exp, `dataset ${n} rows vs ERP ${exp}`)
      s.sync_ds = row.dataset_id
      return `dataset ${row.dataset_id}: ${n} rows == ERP`
    } finally { await u.close() }
  }],

  ['F10', 'a sale entered today in the ERP arrives with "Sincronizar ahora"', async (s, id) => {
    const code = `QA-${s.run}-${Date.now() % 100000}`
    erp(`INSERT INTO erp.ventas (fecha,codigo,bodega,cantidad,precio) VALUES (current_date,'${code}','Central',6,1),(current_date - 1,'${code}','Central',4,1)`)
    const u = await browser(s.A.email)
    try {
      const before = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s.sync_ds]).row_count)
      await openSource(u, sourceName(s))
      await u.button(/Sincronizar ahora/).click()
      await u.page.waitForTimeout(8000)
      await shot(u.page, id)
      const after = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s.sync_ds]).row_count)
      const exp = Number(erp('select count(*) from (select fecha, codigo from erp.ventas group by 1,2) x'))
      check(after === exp && after === before + 2, `dataset ${before} -> ${after}, ERP ${exp}`)
      return `${before} -> ${after} rows (new product ${code})`
    } finally { await u.close() }
  }],

  ['F11', 'the ERP goes down: the card says so; when it is back the next sync works without anyone re-testing', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      erpDocker('stop')
      await openSource(u, sourceName(s))
      await u.button(/Sincronizar ahora/).click()
      await u.page.waitForTimeout(12_000)
      await shot(u.page, id, 'down')
      const down = await u.text()
      check(/no se pudo|no responde|inalcanzable|error|falló/i.test(down), 'no failure shown while the ERP is down')
      erpDocker('start')
      await u.page.waitForTimeout(8000)
      erp("INSERT INTO erp.ventas (fecha,codigo,bodega,cantidad,precio) VALUES (current_date,'SKU-014','Central',2,1)")
      await u.button(/Sincronizar ahora/).click()
      await u.page.waitForTimeout(10_000)
      await shot(u.page, id, 'back')
      const row = one('SELECT status, last_error_code FROM sales_syncs WHERE tenant_id=%s AND source_id=%s', [T(s), s.src])
      const src = one('SELECT connection_status FROM datasets WHERE id=%s', [s.src])
      check(row.status === 'ok', `sync after recovery ${JSON.stringify(row)}`)
      check(src.connection_status === 'connected', `source left ${src.connection_status}`)
      return `down: failure shown; back: sync ${row.status}, source ${src.connection_status}`
    } finally { erpDocker('start'); await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('01 sources', FLOWS)
