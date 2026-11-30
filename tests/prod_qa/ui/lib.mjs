// Shared pieces of the production UI flows. Every flow drives app.stockai.es
// the way a person does (clicks, typing), then checks the database.
import { chromium } from '../../../Frontend/node_modules/playwright/index.mjs'
import { execFileSync } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync, existsSync, appendFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
export const ROOT = join(HERE, '..')
export const RUN = join(ROOT, '.run')
export const BASE = process.env.QA_BASE_URL || 'https://app.stockai.es'
export const PW = process.env.QA_PASSWORD || 'Qa-Prod-2026!x7'
const PY = process.env.QA_PYTHON || join(ROOT, '..', '..', 'backend', '.venv', 'Scripts', 'python.exe')
mkdirSync(join(RUN, 'shots'), { recursive: true })

export const state = () => JSON.parse(readFileSync(join(RUN, 'state.json'), 'utf8'))
export const saveState = s => writeFileSync(join(RUN, 'state.json'), JSON.stringify(s, null, 1))
export const secret = name => readFileSync(join(RUN, name), 'utf8').trim()

/** Rows of the StockAI database (read through the tunnel). */
export function sql(text, params = []) {
  return JSON.parse(execFileSync(PY, [join(ROOT, 'db.py'), 'app', text, JSON.stringify(params)], { encoding: 'utf8' }))
}
export const one = (text, params) => sql(text, params)[0]
/** The customer changing their own database. */
export const erp = text => execFileSync(PY, [join(ROOT, 'db.py'), 'erp', text], { encoding: 'utf8' }).trim()
/** SQL on the MySQL / SQL Server customer database. */
export const otherDb = (kind, text) => execFileSync(PY, [join(ROOT, 'db.py'), kind, text], { encoding: 'utf8' }).trim()
export const erpDocker = cmd => execFileSync(PY, [join(ROOT, 'db.py'), 'docker', cmd], { encoding: 'utf8' })

export class Fail extends Error {}
export const check = (cond, msg) => { if (!cond) throw new Fail(msg) }

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1', 'inventory-v5',
  'pedidos-v2', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3', 'skus-v3', 'suppliers-v2', 'users-v3', 'quickStart-v4']

/** A signed-in browser for one person. Sessions are cached on disk so the
 *  login ceiling (5 per address per 5 minutes) is not spent on every flow. */
export async function browser(email, { lang = 'es' } = {}) {
  const b = await chromium.launch({ headless: process.env.QA_HEADED !== '1' })
  const statePath = join(RUN, `session-${email}.json`)
  const fresh = existsSync(statePath) && (Date.now() - JSON.parse(readFileSync(statePath, 'utf8'))._at < 10 * 60_000)
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, locale: 'es-CR',
    storageState: fresh ? statePath : undefined, acceptDownloads: true })
  await ctx.addInitScript(([l, tours]) => {
    try {
      localStorage.setItem('lang', l)
      localStorage.setItem('stockai_storage_notice', JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
      localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    } catch { /* storage blocked */ }
  }, [lang, TOURS])
  const page = await ctx.newPage()
  const api = []
  page.on('response', r => {
    const u = new URL(r.url())
    if (u.pathname.startsWith('/api/')) api.push({ status: r.status(), method: r.request().method(), path: u.pathname })
  })
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  // For the blank-screen watchman: script and chunk loads that failed or answered badly.
  const loads = []
  page.on('requestfailed', r => loads.push(`FAILED ${r.url().slice(-80)} ${r.failure()?.errorText}`))
  page.on('response', r => { if (/_next\/static/.test(r.url()) && r.status() >= 300) loads.push(`${r.status()} ${r.url().slice(-80)}`) })
  if (!fresh) {
    await page.goto(`${BASE}/login`, { waitUntil: 'networkidle' })
    await page.fill('input[type=email]', email)
    await page.fill('input[type=password]', PW)
    await page.click('form button[type=submit]')
    await page.waitForURL(u => !u.pathname.startsWith('/login'), { timeout: 45_000 })
    await page.waitForTimeout(1200)
    const st = await ctx.storageState()
    writeFileSync(statePath, JSON.stringify({ ...st, _at: Date.now() }))
  }
  const go = async (path, wait = 2500) => {
    await page.goto(BASE + path, { waitUntil: 'domcontentloaded' })
    await page.waitForTimeout(wait)
    // Watchman: a screen that never paints (seen on /sincronizacion on 2026-11-29,
    // intermittent) is recorded with its context, then given one reload.
    for (let i = 0; i < 2; i++) {
      const n = await page.evaluate(() => document.querySelectorAll('*').length).catch(() => 0)
      if (n >= 120) return
      await page.waitForTimeout(5000)
    }
    const n = await page.evaluate(() => document.querySelectorAll('*').length).catch(() => 0)
    if (n < 120) {
      appendFileSync(join(RUN, 'blank_screens.jsonl'), JSON.stringify({ at: new Date().toISOString(), email, path, elements: n,
        api: api.slice(-25), errors: errors.slice(-5), loads: loads.slice(-15) }) + '\n')
      await page.screenshot({ path: join(RUN, 'shots', `BLANK-${path.replace(/\W/g, '_')}-${Date.now()}.png`) })
      await page.reload({ waitUntil: 'domcontentloaded' })
      await page.waitForTimeout(wait + 3000)
    }
  }
  const text = async () => page.locator('body').innerText()
  const waitText = async (re, ms = 60_000) => {
    const end = Date.now() + ms
    while (Date.now() < end) { if (re.test(await text())) return true; await page.waitForTimeout(1000) }
    return false
  }
  const button = name => page.getByRole('button', { name }).first()
  return { b, ctx, page, go, text, waitText, button, api, errors, close: () => b.close() }
}

/** Runs the flows of one area, one after the other, and records each outcome. */
export async function runFlows(area, flows) {
  const only = (process.env.QA_ONLY || '').split(',').filter(Boolean)
  const s = state()
  let ok = 0, bad = 0
  for (const [id, title, fn] of flows) {
    if (only.length && !only.includes(id)) continue
    const t0 = Date.now()
    let result = 'PASS', note = ''
    try {
      note = (await fn(s, id)) || ''
    } catch (e) {
      result = e instanceof Fail ? 'FAIL' : 'ERROR'
      note = (e && e.message || String(e)).slice(0, 600)
    }
    saveState(s)
    result === 'PASS' ? ok++ : bad++
    const line = { area, id, title, result, note, secs: Math.round((Date.now() - t0) / 1000), at: new Date().toISOString() }
    appendFileSync(join(RUN, 'results.jsonl'), JSON.stringify(line) + '\n')
    console.log(`${result.padEnd(5)} ${id} ${title} (${line.secs}s) ${note}`)
  }
  console.log(`${area}: ${ok} pass, ${bad} not`)
}

/** Screenshot of the current step, named after the flow. */
export const shot = (page, id, step = '') => page.screenshot({ path: join(RUN, 'shots', `${id}${step ? '-' + step : ''}.png`) })
