// Area 7 - the connectors to real data, end to end, per engine: MySQL and SQL Server
// (Postgres is area 1). The owner's most important feature: a company's own
// database read directly, and kept up to date with nobody uploading anything.
import { browser, runFlows, check, one, otherDb, secret, shot } from './lib.mjs'

const HOST = process.env.QA_CLIENT_DB_HOST || '179.236.228.223'
const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))

const ENGINES = {
  mysql: { label: 'MySQL', port: 3316, database: 'erp', ssl: 'require', pw: 'mysql_password', prefix: 'M',
    salesSql: 'select fecha, codigo as sku, sum(cantidad) as unidades from ventas group by fecha, codigo order by fecha, codigo',
    insert: (code) => `INSERT INTO ventas (fecha, codigo, bodega, cantidad) VALUES (CURDATE(), '${code}', 'Central', 5), (CURDATE() - INTERVAL 1 DAY, '${code}', 'Central', 3)`,
    count: 'select count(*) from (select fecha, codigo from ventas group by fecha, codigo) x',
    stockTable: 'erp.inventario' },
  mssql: { label: 'SQL Server', port: 14333, database: 'erp', ssl: 'require', pw: 'mssql_password', prefix: 'S',
    salesSql: 'select fecha, codigo as sku, sum(cantidad) as unidades from dbo.ventas group by fecha, codigo',
    insert: (code) => `INSERT INTO dbo.ventas (fecha, codigo, bodega, cantidad) VALUES (CAST(GETDATE() AS DATE), '${code}', 'Central', 5), (DATEADD(day, -1, CAST(GETDATE() AS DATE)), '${code}', 'Central', 3)`,
    count: 'select count(*) from (select fecha, codigo from dbo.ventas group by fecha, codigo) x',
    stockTable: 'dbo.inventario' },
}
const name = (s, e) => `ERP ${ENGINES[e].label} ${s.run}`

async function openSource(u, s, e) {
  await u.go('/archivos', 2500)
  await u.page.getByText(name(s, e), { exact: true }).first().click()
  await u.page.waitForTimeout(2500)
}

async function runQuery(u, text) {
  const ed = u.page.locator('.cm-content, textarea').last()
  await ed.click()
  await u.page.keyboard.press('Control+A')
  await u.page.keyboard.press('Delete')
  await u.page.keyboard.insertText(text)
  await u.button(/^Ejecutar$/).click()
  await u.page.waitForTimeout(4000)
}

function flowsFor(e, n0) {
  const E = ENGINES[e]
  const id = k => `F${n0 + k}`
  return [
    [id(0), `${E.label}: connect from the form with TLS and read the customer's tables`, async (s, fid) => {
      const u = await browser(s.A.email)
      try {
        await u.go('/archivos', 2500)
        await u.button(/Nueva fuente de datos/).click()
        await u.button(/^Base de datos$/).click()
        await u.page.waitForTimeout(800)
        const p = u.page
        await p.locator('input[name=name]').fill(name(s, e))
        await p.locator('select[name=engine]').selectOption(e)
        await p.locator('input[name=host]').fill(HOST)
        await p.locator('input[name=port]').fill(String(E.port))
        await p.locator('input[name=database]').fill(E.database)
        await p.locator('input[name=username]').fill('stockai_ro')
        await p.locator('input[name=password]').fill(secret(E.pw))
        await p.locator('select[name=ssl_mode]').selectOption(E.ssl).catch(() => {})
        await u.button(/Crear conexión/).click()
        await p.waitForTimeout(3000)
        await u.button(/Probar conexión/).click().catch(() => {})
        check(await u.waitText(/Conectada/, 60_000), 'not connected')
        await p.waitForTimeout(2500)
        await shot(p, fid)
        const row = one("SELECT id, connection_status, sql_config->'last_test' AS lt FROM datasets WHERE tenant_id=%s AND name=%s", [T(s), name(s, e)])
        check(row && row.connection_status === 'connected', `status ${row && row.connection_status}: ${JSON.stringify(row && row.lt).slice(0, 300)}`)
        s[`src_${e}`] = row.id
        const tls = JSON.stringify(row.lt || {}).match(/"tls"[^}]*"status":"(\w+)"/)
        return `${row.id} connected; TLS stage: ${tls ? tls[1] : '?'}`
      } finally { await u.close() }
    }],

    [id(1), `${E.label}: the query editor's numbers equal the customer's database`, async (s, fid) => {
      const u = await browser(s.A.email)
      try {
        await openSource(u, s, e)
        await runQuery(u, `select count(*) as filas from ${e === 'mssql' ? 'dbo.' : ''}ventas`)
        await shot(u.page, fid)
        const expected = otherDb(e, `select count(*) from ${e === 'mssql' ? 'dbo.' : ''}ventas`)
        const t = (await u.text()).replace(/[\s.,]/g, '')
        check(t.includes(expected), `database has ${expected}; not on screen`)
        await runQuery(u, `delete from ${e === 'mssql' ? 'dbo.' : ''}ventas`)
        check(/Solo se permiten consultas de lectura/.test(await u.text()), 'a DELETE was not refused')
        return `${expected} rows shown; DELETE refused`
      } finally { await u.close() }
    }],

    [id(2), `${E.label}: keep the sales in step - the full history loads`, async (s, fid) => {
      const u = await browser(s.A.email)
      try {
        await openSource(u, s, e)
        await runQuery(u, E.salesSql)
        await u.button(/Guardar consulta/).click()
        await u.page.waitForTimeout(2000)
        await u.button(/Conectar y cargar ventas/).click()
        check(await u.waitText(/Ventas conectadas a la base de datos/, 180_000), 'the sync never connected')
        await shot(u.page, fid)
        const row = one('SELECT dataset_id, status, date_filter FROM sales_syncs WHERE tenant_id=%s AND source_id=%s', [T(s), s[`src_${e}`]])
        check(row && row.status === 'ok', `sync ${JSON.stringify(row)}`)
        const n = Number(one('SELECT row_count FROM datasets WHERE id=%s', [row.dataset_id]).row_count)
        const exp = Number(otherDb(e, E.count))
        check(n === exp, `dataset ${n} rows vs database ${exp}`)
        s[`sync_${e}`] = row.dataset_id
        return `${n} rows == database; the database cuts the window itself: ${row.date_filter === 'database'}`
      } finally { await u.close() }
    }],

    [id(3), `${E.label}: a sale typed into the ERP today arrives with "Sincronizar ahora"`, async (s, fid) => {
      const code = `${E.prefix}-QA-${Date.now() % 100000}`
      otherDb(e, E.insert(code))
      const u = await browser(s.A.email)
      try {
        const before = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s[`sync_${e}`]]).row_count)
        await openSource(u, s, e)
        await u.button(/Sincronizar ahora/).click()
        check(await u.waitText(/Ventas actualizadas|Sin cambios/, 90_000), 'no answer on screen')
        await shot(u.page, fid)
        const after = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s[`sync_${e}`]]).row_count)
        check(after === before + 2, `rows ${before} -> ${after}`)
        return `${before} -> ${after} (${code})`
      } finally { await u.close() }
    }],

    [id(4), `${E.label}: the stock table is proposed and previewed without writing`, async (s, fid) => {
      const u = await browser(s.A.email)
      try {
        await u.go('/sincronizacion', 4000)
        await u.button(/Nueva sincronización/).click()
        await u.page.locator('select:visible').first().selectOption(s[`src_${e}`])
        await u.page.waitForTimeout(3000)
        const cand = u.page.getByRole('button', { name: new RegExp('^' + E.stockTable.replace('.', '\.')) }).first()
        check(await cand.count(), 'the stock table was not proposed')
        await cand.click()
        await u.page.waitForTimeout(2500)
        await u.page.locator('input:not([type]):visible, input[type=text]:visible').first().fill(`Existencias ${E.label} ${s.run}`)
        await u.button(/Guardar y ver vista previa/).click()
        check(await u.waitText(/Se crearían/, 90_000), 'no preview')
        await shot(u.page, fid)
        const m = (await u.text()).match(/Filas de muestra leídas:\s*(\d+)/)
        const rows = Number(otherDb(e, `select count(*) from ${e === 'mssql' ? 'dbo.' : ''}inventario`))
        check(m && Number(m[1]) === rows, `preview read ${m && m[1]} rows, table has ${rows}`)
        return `preview read ${m[1]} rows == table`
      } finally { await u.close() }
    }],
  ]
}

export const FLOWS = [...flowsFor('mysql', 55), ...flowsFor('mssql', 60)]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('07 connectors', FLOWS)
