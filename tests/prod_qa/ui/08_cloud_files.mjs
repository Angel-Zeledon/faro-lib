// Area 8 - spreadsheets in the cloud as a source: a workbook published at a link
// (an ERP's nightly export, OneDrive/Dropbox share) and a Google Sheet, read on a
// schedule. The QA workbook is served by the `qa-files` container on the server
// (QA_FILES_URL); it is rewritten between looks to play the company editing it.
import { browser, runFlows, check, one, shot, RUN } from './lib.mjs'
import { execFileSync } from 'node:child_process'
import { join } from 'node:path'

const T = s => s.A.tenant_id
const sleep = ms => new Promise(r => setTimeout(r, ms))
const FILES = process.env.QA_FILES_URL || 'http://179.236.228.223:8099'
const PY = process.env.QA_PYTHON || join(RUN, '..', '..', '..', 'backend', '.venv', 'Scripts', 'python.exe')
// Google's own public sample sheet ("Class Data"): proves the Google download path.
const GOOGLE_SAMPLE = 'https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0'

const field = (scope, label) => scope.locator(`xpath=.//label[normalize-space(.)="${label}"]/following-sibling::*[1]/descendant-or-self::*[self::input or self::select or self::textarea][1]`)
const linkName = s => `Excel en la nube ${s.run}`

/** Rewrite the published workbook (extra days of sales, or an empty file). */
function publish(extraDays, { empty = false } = {}) {
  const local = join(RUN, 'ventas.xlsx')
  if (empty) execFileSync(PY, ['-c', `from openpyxl import Workbook; w=Workbook(); w.active.append(["Fecha","Código","Unidades vendidas"]); w.save(r"${local}")`])
  else execFileSync(PY, [join(RUN, '..', 'client_db', 'make_cloud_excel.py'), local, String(extraDays)])
  execFileSync('scp', ['-q', '-i', process.env.QA_SSH_KEY, local, `${process.env.QA_SSH_HOST}:/root/qa-files/ventas.xlsx`])
}

async function addLink(u, name, url) {
  const p = u.page
  await u.go('/sincronizacion', 3000)
  await u.button(/^Agregar carpeta$/).click()
  await p.waitForTimeout(1000)
  const form = p.locator('div').filter({ has: p.getByRole('button', { name: 'Guardar', exact: true }) }).filter({ has: p.locator('label', { hasText: 'Tipo' }) }).last()
  await field(form, 'Nombre').fill(name)
  await field(form, 'Tipo').selectOption('url')
  await p.waitForTimeout(600)
  await field(form, 'Enlace del archivo').fill(url)
  await field(form, 'Revisar cada (minutos)').fill('15')
  await form.getByRole('button', { name: 'Guardar', exact: true }).click()
  await p.waitForTimeout(2500)
}

/** "Revisar ahora" on the link's row; a file is read once two looks agree. */
async function checkNow(u, name, looks = 2) {
  for (let i = 0; i < looks; i++) {
    await u.go('/sincronizacion', 3000)
    const li = u.page.locator('li').filter({ hasText: name }).first()
    await li.getByRole('button', { name: /Revisar ahora/ }).click()
    await u.page.waitForTimeout(4000)
    if (i < looks - 1) await sleep(65_000)
  }
}

const lastFile = id => one('SELECT * FROM file_drop_files WHERE source_id=%s ORDER BY seen_at DESC NULLS LAST, decided_at DESC NULLS LAST LIMIT 1', [id])

export const FLOWS = [
  ['F66', 'link an Excel published on the web as the sales source: the first look creates the sales data', async (s, id) => {
    publish(0)
    const u = await browser(s.A.email)
    try {
      await addLink(u, linkName(s), `${FILES}/ventas.xlsx`)
      const src = one('SELECT * FROM file_drop_sources WHERE tenant_id=%s AND name=%s', [T(s), linkName(s)])
      check(src && src.kind === 'url', `source ${JSON.stringify(src)}`)
      s.link = src.id
      await checkNow(u, linkName(s), 2)
      await shot(u.page, id)
      const row = one('SELECT target_dataset_id FROM file_drop_sources WHERE id=%s', [s.link])
      check(row.target_dataset_id, `no dataset; last file ${JSON.stringify(lastFile(s.link))}`)
      const n = Number(one('SELECT row_count FROM datasets WHERE id=%s', [row.target_dataset_id]).row_count)
      check(n === 12900, `dataset ${n} rows; the workbook has 12900`)
      s.link_ds = row.target_dataset_id
      return `dataset ${row.target_dataset_id}: ${n} rows`
    } finally { await u.close() }
  }],

  ['F67', 'the company adds two days to the workbook: the next looks replace the data, the old file is kept', async (s, id) => {
    publish(2)
    const u = await browser(s.A.email)
    try {
      await checkNow(u, linkName(s), 2)
      await shot(u.page, id)
      const n = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s.link_ds]).row_count)
      check(n === 12950, `dataset ${n} rows; the workbook now has 12950`)
      return `${n} rows`
    } finally { await u.close() }
  }],

  ['F68', 'the workbook is emptied by mistake: the file is held for a person, the history stays', async (s, id) => {
    publish(0, { empty: true })
    const u = await browser(s.A.email)
    try {
      const before = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s.link_ds]).row_count)
      await checkNow(u, linkName(s), 2)
      await shot(u.page, id)
      const after = Number(one('SELECT row_count FROM datasets WHERE id=%s', [s.link_ds]).row_count)
      const f = lastFile(s.link)
      check(after === before, `history ${before} -> ${after}`)
      check(f && /held|rejected/.test(f.status), `file ${f && f.status} ${f && f.reason_code}`)
      check(/en espera|revisar|vacío/i.test(await u.text()), 'the hold is not explained on screen')
      return `held (${f.status} ${f.reason_code || ''}); history ${after}`
    } finally { publish(2); await u.close() }
  }],

  ['F69', 'the link stops working (404): a clear failure on screen; nothing else breaks', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      await u.go('/sincronizacion', 3000)
      const r = await u.page.evaluate(async ([sid, url]) => {
        const t = localStorage.getItem('fp_access_token')
        return (await fetch(`/api/file-drop/sources/${sid}`, { method: 'PATCH', headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ config: { url } }) })).status
      }, [s.link, `${FILES}/no-existe.xlsx`])
      check(r === 200, `edit ${r}`)
      await checkNow(u, linkName(s), 1)
      await shot(u.page, id)
      const src = one('SELECT last_error_code, status FROM file_drop_sources WHERE id=%s', [s.link])
      const t = await u.text()
      check(src.last_error_code || /no se encontr|404|no existe|no responde/i.test(t), `no failure recorded: ${JSON.stringify(src)}`)
      return `${src.status || ''} ${src.last_error_code || ''}`
    } finally {
      await u.page.evaluate(async ([sid, url]) => {
        const t = localStorage.getItem('fp_access_token')
        await fetch(`/api/file-drop/sources/${sid}`, { method: 'PATCH', headers: { Authorization: `Bearer ${t}`, 'Content-Type': 'application/json' }, body: JSON.stringify({ config: { url } }) })
      }, [s.link, `${FILES}/ventas.xlsx`]).catch(() => {})
      await u.close()
    }
  }],

  ['F70', 'a Google Sheets share link is downloaded as a workbook and read', async (s, id) => {
    const u = await browser(s.A.email)
    try {
      const name = `Google Sheet ${s.run}`
      await addLink(u, name, GOOGLE_SAMPLE)
      const src = one('SELECT id FROM file_drop_sources WHERE tenant_id=%s AND name=%s', [T(s), name])
      check(src, 'not saved')
      await checkNow(u, name, 2)
      await shot(u.page, id)
      const f = lastFile(src.id)
      const srcRow = one('SELECT last_error_code, status FROM file_drop_sources WHERE id=%s', [src.id])
      check(f, `the sheet was never downloaded: ${JSON.stringify(srcRow)}`)
      return `Google sheet read: ${f.remote_name}, ${f.rows_count} rows, ${f.status} ${f.reason_code || ''}`
    } finally { await u.close() }
  }],
]

if (import.meta.url === `file:///${process.argv[1].replace(/\\/g, '/')}`) await runFlows('08 cloud files', FLOWS)
