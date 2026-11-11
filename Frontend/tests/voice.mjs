/**
 * Voice mode, end to end, in a real browser: the wake word and the listening
 * session, navigation to every sidebar screen in Spanish and English, scroll
 * and back, chained commands with the theme and the language, the "Voy a: …"
 * confirmation (no → nothing written, sí → written), the danger dialog voice
 * must never confirm, what a viewer can reach by voice, spoken answers to
 * questions and the hush, and the daily AI ceiling.
 *
 * The microphone and the speaker are FAKED before the app loads
 * (`addInitScript`): `window.SpeechRecognition` is a class that records every
 * instance the app starts (and in which language) and `say(page, text)` hands
 * the live one a final result, exactly the event Chrome's recogniser fires;
 * `speechSynthesis.speak` records what the app reads aloud and ends at once
 * (or, for the hush test, keeps "speaking" until it is cancelled). Everything
 * else is the real app on the real backend: the local resolver, the executor,
 * /voice/ask and /voice/resolve, the ConfirmDialog, the database.
 *
 * Locally there is no LLM credit (the model answers 402) and no OpenAI key:
 * /voice/resolve says the AI is unavailable, /voice/ask answers by RULES, and
 * the browser's recogniser (our fake) is the one listening. That is the
 * environment these checks are written for.
 *
 * The company is minted for the run with the purchase-order kit
 * (`fixtures/purchase_orders/`: 2 suppliers, 4 products, 240 days of daily
 * sales — one small training, ~2-5 min) and a viewer. Its voice ceiling is set
 * through `fixtures/voice/voice_helper.py` (the per-tenant quota override).
 *
 * Run:    cd Frontend && node tests/voice.mjs
 * Needs:  the app on :5000 (SMOKE_BASE), its backend with the training worker
 *         ON, and the LOCAL database (DATABASE_URL, default
 *         postgresql://postgres:postgres@localhost:5545/forecasting).
 * Resume: VOICE_RESUME=1 reuses the company in $TMP/voice_last.json (no upload,
 *         no training). VOICE_KEEP=1 keeps the company at the end.
 *         VOICE_ONLY=wake,nav-es,... runs only those sections (setup always).
 * Audit:  VOICE_MUTATE=<fault> injects a product fault into the suite's OWN
 *         browser (never the shared server) and the run must go red where
 *         named — the proof that those checks can fail:
 *           danger-unmarked     the ConfirmDialog's accept loses data-danger
 *                               (a delete dialog that forgot `danger`)
 *                               → red in "danger"
 *           answer-mislabelled  /voice/ask answers claim source "model"
 *                               → red in "questions"
 *           deaf-to-language    the recogniser keeps es-CR whatever the app sets
 *                               → red in "language"
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { chromium } from 'playwright'
import { BASE, login, createReporter, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const FX = path.join(HERE, 'fixtures', 'purchase_orders')
const PO_HELPER = path.join(FX, 'po_helper.py')
const VOICE_HELPER = path.join(HERE, 'fixtures', 'voice', 'voice_helper.py')
const DB_URL = process.env.DATABASE_URL || 'postgresql://postgres:postgres@localhost:5545/forecasting'
const STATE_FILE = path.join(os.tmpdir(), 'voice_last.json')
const RESUME = process.env.VOICE_RESUME === '1'
const KEEP = process.env.VOICE_KEEP === '1'
const ONLY = (process.env.VOICE_ONLY || '').split(',').map(s => s.trim()).filter(Boolean)
const TRAIN_TIMEOUT_MS = Number(process.env.VOICE_TRAIN_MS || 25 * 60 * 1000)
const MUTATE = process.env.VOICE_MUTATE || ''
const MUTATIONS = ['danger-unmarked', 'answer-mislabelled', 'deaf-to-language']
if (MUTATE && !MUTATIONS.includes(MUTATE)) throw new Error(`unknown VOICE_MUTATE=${MUTATE}; one of ${MUTATIONS.join(', ')}`)
if (MUTATE) console.log(`MUTATION ${MUTATE}: this run MUST report failures`)

// A git worktree (.claude/worktrees/<name>) has no venv of its own: the main
// checkout's is three levels up.
const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
  path.join(REPO, '..', '..', '..', 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '..', '..', '..', 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const NORTE = 'Ferretera Norte E2E'
const SUR = 'Distribuidora Sur E2E'

const { group, check, report, results } = createReporter()
const skipped = []
/** A check that could not run in this environment or on this build: reported
 *  apart, never counted as a pass or a failure. */
function skip(what, why) {
  skipped.push({ what, why })
  console.log(`SKIP ${what}  (${why})`)
}

// ── Database ─────────────────────────────────────────────────────────────────

async function runPy(script, ...args) {
  const { stdout } = await execFileAsync(PYTHON, [script, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024, env: { ...process.env, DATABASE_URL: DB_URL },
  })
  return JSON.parse(stdout)
}
let tenantId = ''
const sql = (statement) => runPy(DB_HELPER, 'select', tenantId, statement)
const one = async (statement) => (await sql(statement))[0] ?? null
const count = async (statement) => Number((await sql(statement))[0].n)
const poCount = () => count('SELECT count(*) AS n FROM inventory_po_log WHERE tenant_id = %(t)s')
const supplierRow = (name) => one(`SELECT id, name, active FROM suppliers WHERE tenant_id = %(t)s AND name = '${name}'`)
const prefsOf = (userId) => one(`SELECT language, theme FROM user_preferences WHERE tenant_id = %(t)s AND user_id = '${userId}'`)
const voiceUsage = () => sql(`SELECT kind, amount, refused_at FROM voice_usage_daily WHERE tenant_id = %(t)s
                               AND day = (now() AT TIME ZONE 'utc')::date ORDER BY kind`)

async function until(read, { timeout = 30000, every = 500 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}

// ── API (setup only) ─────────────────────────────────────────────────────────

const sessions = {}
async function apiLogin(who, email, password) {
  const r = await fetch(`${BASE}/api/auth/login`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const d = (await r.json()).data
  sessions[who] = { access: d.access_token, user: d.user }
}
async function api(who, method, route, body) {
  const r = await fetch(`${BASE}/api${route}`, {
    method,
    headers: { Authorization: `Bearer ${sessions[who].access}`,
               ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  let json = null
  try { json = await r.json() } catch { /* empty body */ }
  return { status: r.status, json }
}
async function importFile(who, route, file) {
  const fd = new FormData()
  fd.append('file', new Blob([fs.readFileSync(path.join(FX, file))]), file)
  const r = await fetch(`${BASE}/api${route}`, {
    method: 'POST', headers: { Authorization: `Bearer ${sessions[who].access}` }, body: fd,
  })
  return r.status
}

// ── The fake microphone and speaker ──────────────────────────────────────────

/**
 * Runs in the page before any app code. The app reads
 * `window.SpeechRecognition ?? window.webkitSpeechRecognition`
 * (components/voice/speech.ts); this class is what it gets. Every instance is
 * kept in `__voice.recs` with the language it was started in, and the one
 * currently started is `__voice.live`.
 */
function installFakeSpeech({ mutate } = {}) {
  const V = { recs: [], live: null, spoken: [], cancels: 0, holdSpeech: false, current: null }
  window.__voice = V
  class FakeRecognition {
    constructor() {
      this.lang = ''; this.continuous = false; this.interimResults = false; this.maxAlternatives = 1
      this.onresult = null; this.onerror = null; this.onend = null; this.onstart = null
      this.state = 'new'; this.startedLang = null
      V.recs.push(this)
    }
    start() {
      if (this.state !== 'new') throw new DOMException('recognition has already started', 'InvalidStateError')
      this.state = 'starting'
      this.startedLang = mutate === 'deaf-to-language' ? 'es-CR' : this.lang
      V.live = this
      setTimeout(() => {
        if (this.state !== 'starting') return
        this.state = 'live'
        if (this.onstart) this.onstart(new Event('start'))
      }, 0)
    }
    stop() { this.finish() }
    abort() { this.finish() }
    finish() {
      if (this.state === 'ended' || this.state === 'new') { this.state = 'ended'; return }
      this.state = 'ended'
      if (V.live === this) V.live = null
      setTimeout(() => { if (this.onend) this.onend(new Event('end')) }, 0)
    }
    addEventListener() {}
    removeEventListener() {}
    dispatchEvent() { return true }
  }
  window.SpeechRecognition = FakeRecognition
  window.webkitSpeechRecognition = FakeRecognition
  /** One FINAL result, as Chrome's recogniser delivers it. */
  window.__say = (text) => {
    const r = V.live
    if (!r || r.state !== 'live' || !r.onresult) return false
    const alt = { transcript: text, confidence: 0.93 }
    const result = { isFinal: true, length: 1, 0: alt }
    r.onresult({ resultIndex: 0, results: { length: 1, 0: result } })
    return true
  }
  const synth = window.speechSynthesis
  if (synth) {
    synth.speak = (u) => {
      V.spoken.push(u.text)
      V.current = u
      if (V.holdSpeech) return
      setTimeout(() => {
        if (V.current === u) V.current = null
        if (u.onend) u.onend(new Event('end'))
      }, 20)
    }
    synth.cancel = () => { V.cancels += 1; V.current = null }
    synth.resume = () => {}
    synth.pause = () => {}
    synth.getVoices = () => []
  }
}

/** Say `text` to the app: waits for a started recogniser, then delivers it. */
async function say(page, text) {
  const ok = await page.waitForFunction(() => {
    const r = window.__voice && window.__voice.live
    return !!(r && r.state === 'live' && r.onresult)
  }, null, { timeout: 15000 }).then(() => true, () => false)
  if (!ok) return false
  // The app drops the same final text twice within 1.5 s as one utterance.
  return page.evaluate(t => window.__say(t), text)
}
const liveLang = (page) => page.evaluate(() => window.__voice.live?.state === 'live' ? window.__voice.live.startedLang : null)
const recCount = (page) => page.evaluate(() => window.__voice.recs.length)
const spokenTexts = (page) => page.evaluate(() => window.__voice.spoken.slice())

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3', 'account-v1', 'archivos-v1', 'activity-v1', 'messages-v1']

const browser = await chromium.launch()
const pageErrors = []
const serverErrors = []
/** Every /voice/resolve answer: {status, code, reason}. Locally the model has
 *  no credit, so a 503 `voice_llm_unavailable` is the HONEST degraded answer
 *  (backend/voice/service.py) — checked on purpose in "questions", and kept
 *  out of the 5xx sweep only when it is exactly that. */
const resolveAnswers = []
const pendingBodies = []
async function personPage({ width = 1440, height = 900, clock = false } = {}) {
  const ctx = await browser.newContext({ viewport: { width, height }, acceptDownloads: true })
  await ctx.addInitScript((tours) => {
    localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    localStorage.setItem('stockai_storage_notice',
      JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
  }, TOURS)
  await ctx.addInitScript(installFakeSpeech, { mutate: MUTATE })
  if (MUTATE === 'danger-unmarked') {
    await ctx.addInitScript(() => {
      const strip = () => {
        for (const b of document.querySelectorAll('[data-confirm-dialog="accept"][data-danger]')) b.removeAttribute('data-danger')
      }
      new MutationObserver(strip).observe(document, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-danger'] })
    })
  }
  if (MUTATE === 'answer-mislabelled') {
    await ctx.route('**/api/voice/ask', async (route) => {
      const res = await route.fetch()
      let body = null
      try { body = await res.json() } catch { /* not JSON: pass it through */ }
      if (body?.data) body.data.source = 'model'
      await route.fulfill(body ? { response: res, json: body } : { response: res })
    })
  }
  const page = await ctx.newPage()
  if (clock) await page.clock.install()
  page.on('pageerror', e => pageErrors.push(String(e).slice(0, 160)))
  page.on('response', r => {
    const what = `${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`
    if (/\/api\/voice\/resolve$/.test(new URL(r.url()).pathname)) {
      pendingBodies.push(r.json().catch(() => null).then(j => {
        const a = { status: r.status(), code: j?.error_code ?? null, reason: j?.error_params?.reason ?? null }
        resolveAnswers.push(a)
        if (r.status() >= 500 && !(r.status() === 503 && a.code === 'voice_llm_unavailable')) serverErrors.push(`${what} ${a.code}`)
      }))
      return
    }
    if (r.status() >= 500) serverErrors.push(what)
  })
  return page
}

const norm = (s) => (s || '').replace(/[\u00a0\u202f]/g, ' ').replace(/\s+/g, ' ').trim()
const appears = (loc, ms = 30000) =>
  loc.first().waitFor({ state: 'visible', timeout: ms }).then(() => true, () => false)
const gone = (loc, ms = 15000) =>
  loc.first().waitFor({ state: 'hidden', timeout: ms }).then(() => true, () => false)
const pathOf = (page) => new URL(page.url()).pathname
const btn = (scope, name, exact = true) => scope.getByRole('button', { name, exact })

async function closeTour(page) {
  for (const name of ['Cerrar tutorial', 'Entendido', 'Close tutorial', 'Got it']) {
    const b = btn(page, name)
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}
async function go(page, route) { await visit(page, route); await closeTour(page) }

/** The voice panel and what it says. */
const panel = (page) => page.locator('[data-voice-ui][role="region"]')
const notice = (page) => page.locator('[data-voice-ui][role="status"]')
const panelText = async (page) => norm(await panel(page).innerText({ timeout: 2000 }).catch(() => ''))
const phaseText = async (page) => norm(await page.locator('[data-voice-ui] .voice-phase').innerText({ timeout: 2000 }).catch(() => ''))
/** The microphone in the top bar (the desktop one; the phone one is hidden). */
const micButton = (page) => page.locator('button[title*="Ctrl+Shift+"]').filter({ visible: true }).first()

/** Wait until the panel's text matches `re`; returns { ok, text }. */
async function panelSays(page, re, ms = 20000) {
  let text = ''
  const ok = await until(async () => { text = await panelText(page); return re.test(text) }, { timeout: ms, every: 200 })
  return { ok: !!ok, text }
}
/** Wait until the panel is no longer working on a command, nor reading an
 *  answer aloud. While it speaks — and for a 400 ms tail after, its own voice
 *  arriving late — the app ignores everything but a hush or a stop
 *  (VoiceProvider handleFinal), so a command said then is dropped by design. */
async function idle(page, ms = 30000) {
  const wasSpeaking = /Respondiendo|Answering/.test(await phaseText(page))
  await until(async () => !/Pensando|Haciéndolo|Respondiendo|Thinking|On it|Answering/.test(await phaseText(page)), { timeout: ms, every: 200 })
  if (wasSpeaking || await page.evaluate(() => window.__voice.spoken.length > 0)) await page.waitForTimeout(600)
}
/** Wait for the route to become `want` (query ignored). */
async function routeIs(page, want, ms = 30000) {
  return !!(await until(async () => pathOf(page) === want, { timeout: ms, every: 150 }))
}

/** Voice mode on with the microphone button; resolves once a recogniser is live. */
async function voiceOn(page) {
  if (await panel(page).isVisible().catch(() => false)) return true
  await micButton(page).click()
  await appears(panel(page), 10000)
  return page.waitForFunction(() => window.__voice.live?.state === 'live', null, { timeout: 15000 })
    .then(() => true, () => false)
}
/** Voice mode off with the panel's power button. */
async function voiceOff(page) {
  const power = panel(page).locator('button[aria-label="Apagar modo de voz"], button[aria-label="Turn off voice mode"]')
  if (await power.count()) await power.first().click().catch(() => {})
  await gone(panel(page), 5000)
}
/** A fresh listening session on a fresh screen: off, visit, on. */
async function freshSession(page, route) {
  await go(page, route)
  return voiceOn(page)
}

/** Runs one section; a throw is reported as a failed check and the suite goes on. */
async function step(name, fn) {
  if (ONLY.length && !ONLY.includes(name) && name !== 'setup') return
  group(name)
  try { await fn() } catch (e) { check(false, `the section aborted: ${String(e.message || e).split('\n')[0]}`) }
}

let exitCode = 1
const people = {}
let admin = null, viewer = null

// ── 0. A trained company, a viewer, suppliers and stock ─────────────────────
await step('setup', async () => {
  if (RESUME) {
    const saved = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'))
    tenantId = saved.tenant_id
    Object.assign(people, saved.people)
    console.log(`(resuming company ${tenantId})`)
  } else {
    const stamp = Date.now()
    const acct = await runPy(DB_HELPER, 'make-tenant', `E2E Voz ${stamp}`, `voice-admin-${stamp}@stockai.demo`)
    tenantId = acct.tenant_id
    people.admin = acct
    people.viewer = await runPy(PO_HELPER, 'make-user', tenantId, `voice-viewer-${stamp}@stockai.demo`, 'viewer')
    fs.writeFileSync(STATE_FILE, JSON.stringify({ tenant_id: tenantId, people }))
  }
  await apiLogin('admin', people.admin.email, people.admin.password)
  people.admin.id = sessions.admin.user.id
  await apiLogin('viewer', people.viewer.email, people.viewer.password)
  people.viewer.id = sessions.viewer.user.id

  if (!RESUME) {
    check(await importFile('admin', '/inventory/suppliers/import', 'proveedores.csv') === 200, 'suppliers imported')
    check(await importFile('admin', '/inventory/bulk', 'inventario.csv') === 200, 'stock imported')
    const up = await personPage()
    await login(up, { email: people.admin.email, password: people.admin.password })
    await go(up, '/ventas')
    const [chooser] = await Promise.all([
      up.waitForEvent('filechooser', { timeout: 30000 }),
      up.getByText('Arrastra tu archivo aquí').first().click(),
    ])
    await chooser.setFiles(path.join(FX, 'ventas.csv'))
    const looksGood = btn(up, 'Esto se ve bien, continuar', false)
    check(await appears(looksGood, 120000), 'the sales file is read and "Esto se ve bien, continuar" offered')
    await looksGood.first().click()
    // The wizard configures and queues the session in several requests after
    // the click: closing the page before they land leaves it half-configured.
    check(await until(async () => await count(`SELECT count(*) AS n FROM sessions WHERE tenant_id = %(t)s
            AND NOT is_backtest AND status IN ('QUEUED','RUNNING','COMPLETED')`) >= 1, { timeout: 90000, every: 1000 }),
          'DB: a training session is queued')
    await up.context().close()
  }
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND active`) === 2,
        'DB: 2 active suppliers')
  check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s AND role = 'viewer'`) === 1,
        'DB: the company has one viewer besides its admin')
  const t0 = Date.now()
  const trained = await until(async () => {
    const rows = await sql(`SELECT status, granularity FROM sessions WHERE tenant_id = %(t)s AND NOT is_backtest`)
    if (rows.some(r => r.status === 'FAILED')) throw new Error('a training session FAILED')
    return rows.some(r => r.status === 'COMPLETED' && r.granularity === 'daily')
  }, { timeout: TRAIN_TIMEOUT_MS, every: 10000 })
  if (!RESUME) console.log(`  waited ${Math.round((Date.now() - t0) / 1000)} s for training`)
  check(trained, 'DB: the daily forecast is COMPLETED')
  // Voice ceilings: none set (corporate tier = unlimited) until the limit section.
  await runPy(VOICE_HELPER, 'set-quota', tenantId, 'max_voice_ai_calls_per_day', 'null')

  admin = await personPage({ width: 1440, height: 800 })
  await login(admin, { email: people.admin.email, password: people.admin.password })
  viewer = await personPage()
  await login(viewer, { email: people.viewer.email, password: people.viewer.password })
})

if (!admin) {
  exitCode = report()
  await browser.close()
  process.exit(exitCode)
}

// ── 1. The wake word and the listening session ──────────────────────────────
await step('wake', async () => {
  await go(admin, '/compras')
  check(!(await panel(admin).isVisible()), 'voice mode starts OFF (no panel)')
  check(await admin.evaluate(() => window.__voice.recs.length) === 0, 'and no recogniser was created before it was asked for')
  check(await micButton(admin).getAttribute('aria-pressed') === 'false', 'the microphone is not pressed')

  check(await voiceOn(admin), 'the microphone button turns voice mode on and a recogniser starts')
  check(await liveLang(admin) === 'es-CR', 'the recogniser listens in Spanish (es-CR)', String(await liveLang(admin)))
  check((await phaseText(admin)) === 'Te escucho…', 'the button opens a listening session: "Te escucho…"', await phaseText(admin))
  check(/Reconocimiento del navegador/.test(await panelText(admin)), 'the panel says the browser recogniser listens')
  check(await micButton(admin).getAttribute('aria-pressed') === 'true', 'the microphone shows pressed')

  // The session takes a command without the wake word…
  check(await say(admin, 've a pedidos'), 'a command is delivered to the live recogniser')
  check(await routeIs(admin, '/pedidos'), '"ve a pedidos" inside the session opens /pedidos', pathOf(admin))
  let r = await panelSays(admin, /Abro Pedidos/)
  check(r.ok, 'the panel says "Abro Pedidos"', r.text)
  await idle(admin)
  // …and the command RENEWS the session: the next one needs no wake word either.
  check((await phaseText(admin)) === 'Te escucho…', 'after a command the session is still open ("Te escucho…")', await phaseText(admin))
  await say(admin, 've a inventario')
  check(await routeIs(admin, '/inventario'), 'a second command without "stock" also runs (/inventario)', pathOf(admin))
  await idle(admin)

  // Esc closes the session; a command without the wake word is then not for the app.
  await admin.keyboard.press('Escape')
  r = await until(async () => (await phaseText(admin)) === 'Escuchando…', { timeout: 5000 })
  check(r, 'Esc closes the session: the phase reads "Escuchando…"', await phaseText(admin))
  await say(admin, 've a proveedores')
  r = await panelSays(admin, /No era para mí/)
  check(r.ok, 'without the wake word the panel says "No era para mí…"', r.text)
  check(/«ve a proveedores»/.test(r.text), 'and shows what it heard: «ve a proveedores»', r.text)
  await admin.waitForTimeout(800)
  check(pathOf(admin) === '/inventario', 'and nothing ran (still /inventario)', pathOf(admin))

  // "stock" alone opens it again.
  await say(admin, 'stock')
  r = await until(async () => (await phaseText(admin)) === 'Te escucho…', { timeout: 5000 })
  check(r, '"stock" alone opens a session ("Te escucho…")', await phaseText(admin))
  await say(admin, 'llévame a proveedores')
  check(await routeIs(admin, '/proveedores'), 'the command after "stock" needs no wake word (/proveedores)', pathOf(admin))
  await idle(admin)

  // The wake word carrying its command, with the session closed.
  await admin.keyboard.press('Escape')
  await until(async () => (await phaseText(admin)) === 'Escuchando…', { timeout: 5000 })
  await say(admin, 'Stock, ve a pedidos')
  check(await routeIs(admin, '/pedidos'), '"Stock, ve a pedidos" with the session closed runs at once', pathOf(admin))
  await idle(admin)

  // In Spanish a lone "Stop" is how Chrome writes "stock": it OPENS the session.
  await admin.keyboard.press('Escape')
  await until(async () => (await phaseText(admin)) === 'Escuchando…', { timeout: 5000 })
  await say(admin, 'Stop')
  r = await until(async () => (await phaseText(admin)) === 'Te escucho…', { timeout: 5000 })
  check(r, 'in Spanish a lone "Stop" opens the session instead of turning voice off', await phaseText(admin))
  check(await panel(admin).isVisible(), 'voice mode is still on after "Stop"')

  // "para" switches it off, with or without the session.
  const before = await recCount(admin)
  await say(admin, 'para')
  check(await gone(panel(admin), 5000), '"para" turns voice mode off: the panel closes')
  await admin.waitForTimeout(600)
  check(await admin.evaluate(() => window.__voice.live) === null, 'no recogniser is listening any more')
  check(await recCount(admin) === before, 'and none is restarted afterwards')
  check(await micButton(admin).getAttribute('aria-pressed') === 'false', 'the microphone is no longer pressed')

  // The button: off → on (session); pressed again while the session is open → off.
  await voiceOn(admin)
  await micButton(admin).click()
  check(await gone(panel(admin), 5000), 'pressing the microphone again while the session is open turns voice off')
})

// ── 2. The session closes after 30 s of silence (fake clock) ────────────────
await step('silence', async () => {
  const p = await personPage({ clock: true })
  try {
    await login(p, { email: people.admin.email, password: people.admin.password })
    await go(p, '/pedidos')
    check(await voiceOn(p), 'voice on in a page with a controllable clock')
    check((await phaseText(p)) === 'Te escucho…', 'session open: "Te escucho…"')
    await p.clock.fastForward(20000)
    await p.waitForTimeout(300)
    check((await phaseText(p)) === 'Te escucho…', 'after 20 s of silence it is still listening for a command', await phaseText(p))
    await say(p, 've a inventario')
    check(await routeIs(p, '/inventario'), 'a command at 20 s still runs without the wake word', pathOf(p))
    await idle(p)
    // The command renewed the 30 s: 25 s later it is still open…
    await p.clock.fastForward(25000)
    await p.waitForTimeout(300)
    check((await phaseText(p)) === 'Te escucho…', 'the command renewed the session: still open 25 s after it', await phaseText(p))
    // …and 30 s of silence after that closes it.
    await p.clock.fastForward(31000)
    const closed = await until(async () => (await phaseText(p)) === 'Escuchando…', { timeout: 5000 })
    check(closed, 'after 30 s of silence the session closes ("Escuchando…")', await phaseText(p))
    check(await panel(p).isVisible(), 'voice mode itself stays on (only the session closed)')
    await say(p, 've a proveedores')
    const r = await panelSays(p, /No era para mí/)
    check(r.ok && pathOf(p) === '/inventario', 'a command after the session closed is ignored: "No era para mí"', `${pathOf(p)} | ${r.text}`)
  } finally {
    await p.context().close()
  }
})

// ── 3. Every sidebar screen by voice, in Spanish ────────────────────────────
const SCREENS_ES = [
  ['ve a pedidos', '/pedidos', 'Pedidos'],
  ['vea proveedores', '/proveedores', 'Proveedores'],
  ['llévame a inventario', '/inventario', 'Inventario'],
  ['pronósticos', '/pronosticos', 'Pronósticos'],
  ['abre el panel de compras', '/compras', 'Panel de compras'],
  ['ve al asistente', '/asistente', 'Asistente IA'],
  ['vea fuentes de datos', '/archivos', 'Fuentes de datos'],
  ['ve a mis ventas', '/ventas', 'Mis ventas'],
  ['escenarios', '/escenarios', 'Escenarios'],
  ['llévame a mensajes', '/mensajes', 'Mensajes'],
  ['ve a qué ha pasado', '/actividad', 'Qué ha pasado'],
  ['ve a configuración', '/configuracion', 'Configuración'],
]
await step('nav-es', async () => {
  check(await freshSession(admin, '/compras'), 'voice on, on /compras')
  // The sidebar draws these screens for this company: voice must reach each one.
  for (const [, route] of SCREENS_ES) {
    const drawn = await admin.locator(`nav a[href="${route}"], aside a[href="${route}"]`).count()
    if (!drawn) console.log(`  note: ${route} is not drawn in the sidebar for this company`)
  }
  for (const [utterance, route, name] of SCREENS_ES) {
    await idle(admin)
    if (pathOf(admin) === route) { await say(admin, 've a pedidos'); await routeIs(admin, '/pedidos'); await idle(admin) }
    await say(admin, utterance)
    const ok = await routeIs(admin, route, 20000)
    const r = await panelSays(admin, new RegExp(`Abro ${name}`), ok ? 8000 : 1000)
    check(ok && r.ok, `"${utterance}" → ${route} and the panel says "Abro ${name}"`, `${pathOf(admin)} | ${r.text}`)
  }
})

// ── 4. Scroll, top, back ────────────────────────────────────────────────────
await step('scroll-back', async () => {
  check(await freshSession(admin, '/mi-cuenta'), 'voice on, on /mi-cuenta')
  const scrollTop = () => admin.evaluate(() => {
    const el = document.querySelector('.page-content')
    return el && el.scrollHeight > el.clientHeight + 1 ? el.scrollTop : window.scrollY
  })
  const scrollable = await admin.evaluate(() => {
    const el = document.querySelector('.page-content')
    return !!el && el.scrollHeight > el.clientHeight + 200
  })
  check(scrollable, '/mi-cuenta is taller than the viewport (the scroll checks mean something)')
  const top0 = await scrollTop()
  await say(admin, 'baja')
  let r = await panelSays(admin, /Bajo/)
  await admin.waitForTimeout(900)
  const top1 = await scrollTop()
  check(r.ok && top1 > top0 + 100, '"baja" scrolls down and says "Bajo"', `${top0} → ${top1} | ${r.text}`)
  await idle(admin)
  await say(admin, 'baja más')
  await admin.waitForTimeout(1200)
  const top2 = await scrollTop()
  check(top2 > top1, '"baja más" scrolls further down', `${top1} → ${top2}`)
  await idle(admin)
  await say(admin, 'sube')
  r = await panelSays(admin, /Subo/)
  await admin.waitForTimeout(900)
  const top3 = await scrollTop()
  check(r.ok && top3 < top2, '"sube" scrolls up and says "Subo"', `${top2} → ${top3} | ${r.text}`)
  await idle(admin)
  await say(admin, 've al final')
  await admin.waitForTimeout(1200)
  const atBottom = await admin.evaluate(() => {
    const el = document.querySelector('.page-content')
    return el.scrollTop + el.clientHeight >= el.scrollHeight - 4
  })
  check(atBottom, '"ve al final" reaches the bottom of the page')
  await idle(admin)
  await say(admin, 'sube hasta arriba')
  r = await panelSays(admin, /Voy al inicio de la página/)
  await admin.waitForTimeout(1200)
  check(r.ok && await scrollTop() === 0, '"sube hasta arriba" goes back to the top', `${await scrollTop()} | ${r.text}`)
  await idle(admin)

  // Back: the browser history, as the back button.
  await say(admin, 've a proveedores')
  await routeIs(admin, '/proveedores')
  await idle(admin)
  await say(admin, 'atrás')
  check(await routeIs(admin, '/mi-cuenta'), '"atrás" goes back to the previous screen (/mi-cuenta)', pathOf(admin))
  r = await panelSays(admin, /Vuelvo atrás/)
  check(r.ok, 'and says "Vuelvo atrás"', r.text)
  await idle(admin)
})

// ── 5. Chained commands, the theme ──────────────────────────────────────────
await step('chain-theme', async () => {
  check(await freshSession(admin, '/pedidos'), 'voice on, on /pedidos')
  check(await admin.evaluate(() => document.documentElement.getAttribute('data-theme')) === 'light', 'the app starts light')
  await say(admin, 've a configuración y ponme el modo oscuro')
  const routed = await routeIs(admin, '/configuracion')
  const dark = await until(async () => await admin.evaluate(() => document.documentElement.getAttribute('data-theme')) === 'dark', { timeout: 15000 })
  check(routed, '"ve a configuración y ponme el modo oscuro": first part opens /configuracion', pathOf(admin))
  check(dark, '…and the second part turns the app dark (html[data-theme="dark"])')
  const r = await panelSays(admin, /1\/2 Abro Configuración · 2\/2 Activo el modo oscuro/)
  check(r.ok, 'the panel numbers both steps: "1/2 Abro Configuración · 2/2 Activo el modo oscuro"', r.text)
  const prefs = await until(async () => { const p = await prefsOf(people.admin.id); return p?.theme === 'dark' ? p : null }, { timeout: 10000 })
  check(prefs, 'DB: the account preference is theme = dark', JSON.stringify(await prefsOf(people.admin.id)))
  await idle(admin)
  await say(admin, 'ponme el modo oscuro')
  const again = await panelSays(admin, /El modo oscuro ya estaba activo/)
  check(again.ok, 'asking again says "El modo oscuro ya estaba activo"', again.text)
  await idle(admin)
  await say(admin, 'pon el modo claro')
  const light = await until(async () => await admin.evaluate(() => document.documentElement.getAttribute('data-theme')) === 'light', { timeout: 10000 })
  check(light && pathOf(admin) === '/configuracion', '"pon el modo claro" turns it light again, without leaving the screen')
  check(await until(async () => (await prefsOf(people.admin.id))?.theme === 'light', { timeout: 10000 }), 'DB: theme back to light')
  await idle(admin)
})

// ── 6. "Voy a: …", no and yes, with a real write ────────────────────────────
await step('confirm', async () => {
  check(await freshSession(admin, '/compras'), 'voice on, on /compras')
  await appears(admin.getByText('Tornillo A', { exact: true }), 90000)
  const cardWith = (name, inner) => admin.locator('div')
    .filter({ has: admin.getByText(name, { exact: true }) }).filter({ has: inner }).last()
  const cardA = cardWith('Tornillo A', admin.getByText('Pedir:', { exact: true }))
  check(await appears(btn(cardA, 'Aprobar'), 30000), '"Tornillo A" is offered with "Aprobar"')
  const pos0 = await poCount()

  // 1. A click that changes something is PROPOSED, not done.
  await say(admin, 'pulsa aprobar en tornillo a')
  let r = await panelSays(admin, /Voy a: pulsar «Aprobar»/)
  check(r.ok, 'the panel proposes "Voy a: pulsar «Aprobar» …"', r.text)
  check(/Tornillo A/.test(r.text), 'naming the product it belongs to (Tornillo A)', r.text)
  check(await btn(cardA, 'Aprobar').evaluate(el => el.classList.contains('voice-target')),
        'the "Aprobar" of Tornillo A is ringed while the question is open (.voice-target)')
  check((await phaseText(admin)) === 'Esperando tu confirmación', 'the phase reads "Esperando tu confirmación"')
  await admin.waitForTimeout(800)
  check(await appears(btn(cardA, 'Aprobar'), 2000) && !(await cardA.getByText('Aprobado', { exact: true }).count()),
        'nothing happened yet: the card still offers "Aprobar"')
  // 2. "no" cancels.
  await say(admin, 'no')
  r = await panelSays(admin, /Cancelado\. No hice nada\./)
  check(r.ok, '"no" → "Cancelado. No hice nada."', r.text)
  await admin.waitForTimeout(600)
  check(await btn(cardA, 'Aprobar').count() === 1 && !(await btn(cardA, 'Aprobar').evaluate(el => el.classList.contains('voice-target'))),
        'the card is untouched and the ring is gone')
  check(await poCount() === pos0, 'DB: no purchase order written')
  await idle(admin)

  // 3. "sí" does it.
  await say(admin, 'pulsa aprobar en tornillo a')
  r = await panelSays(admin, /Voy a: pulsar «Aprobar»/)
  check(r.ok, 'asked again, it proposes again', r.text)
  await say(admin, 'sí')
  check(await appears(cardA.getByText('Aprobado', { exact: true }), 10000), '"sí" presses it: Tornillo A is "Aprobado"')
  r = await panelSays(admin, /Pulso «Aprobar»/)
  check(r.ok, 'the panel says "Pulso «Aprobar»"', r.text)
  await idle(admin)

  // 4. The order itself: a real write, by voice, after a yes.
  await say(admin, 'pulsa descargar orden de compra')
  r = await panelSays(admin, /Voy a: pulsar «Descargar orden de compra»/)
  check(r.ok, '"pulsa descargar orden de compra" proposes it first', r.text)
  // The proposal names where the button is; the user reads that line before
  // saying yes, so it must read as words (a count badge glued to a heading's
  // text, "actúa hoy2", is the scanner reading textContent across elements).
  const proposal = norm(await panel(admin).locator('.voice-pending .voice-text').innerText().catch(() => ''))
  check(proposal && !/[a-záéíóúñ]\d/.test(proposal), 'the context in the proposal reads cleanly (no count glued to a word)', proposal)
  check(await poCount() === pos0, 'DB: still no order while the question is open')
  const download = admin.waitForEvent('download', { timeout: 30000 }).catch(() => null)
  await say(admin, 'sí, hazlo')
  // The comma is dropped by the tokenizer: "sí, hazlo" is the yes "sí hazlo".
  const dl = await download
  const written = await until(async () => (await poCount()) === pos0 + 1, { timeout: 20000 })
  check(written, 'DB: "sí, hazlo" wrote exactly one purchase order', `${pos0} → ${await poCount()}`)
  check(!!dl, 'and the order file was downloaded, as the button does')
  const po = await one(`SELECT source, sku_count, approved_count FROM inventory_po_log WHERE tenant_id = %(t)s
                          ORDER BY po_number DESC LIMIT 1`)
  check(po?.source === 'forecast' && Number(po.sku_count) === 1 && Number(po.approved_count) === 1,
        'DB: it is a forecast order with the one approved line (Tornillo A)', JSON.stringify(po))
  const line = await one(`SELECT i.sku, i.status FROM inventory_po_items i JOIN inventory_po_log l ON l.id = i.po_log_id
                           WHERE i.tenant_id = %(t)s ORDER BY l.po_number DESC LIMIT 1`)
  check(line?.sku === 'PO-A' && line.status === 'approved', 'DB: the line is PO-A, approved', JSON.stringify(line))
  await idle(admin)

  // 5. A proposal is dropped when the user says something else.
  await say(admin, 'pulsa aprobar en clavo d')
  r = await panelSays(admin, /Voy a: pulsar «Aprobar»/)
  check(r.ok, 'a third proposal (Clavo D)', r.text)
  await say(admin, 've a pedidos')
  check(await routeIs(admin, '/pedidos'), 'saying something else drops it and runs the new command (/pedidos)', pathOf(admin))
  check(await poCount() === pos0 + 1, 'DB: nothing more was written')
  await idle(admin)
})

// ── 7. A danger dialog is never confirmed by voice ──────────────────────────
await step('danger', async () => {
  check(await freshSession(admin, '/proveedores'), 'voice on, on /proveedores')
  check((await supplierRow(NORTE))?.active === true, `DB: ${NORTE} is active`)
  await say(admin, 'pulsa eliminar ferretera norte')
  let r = await panelSays(admin, /Voy a: pulsar «Eliminar: Ferretera Norte E2E»/)
  check(r.ok, 'opening the delete question is proposed first ("Voy a: pulsar «Eliminar: Ferretera Norte E2E»")', r.text)
  await say(admin, 'sí')
  const dialog = admin.getByRole('dialog').filter({ hasText: '¿Eliminar proveedor' })
  check(await appears(dialog, 10000), '"sí" opens the app\'s own "¿Eliminar proveedor …?" dialog')
  await idle(admin)
  await say(admin, 'sí, confirmar')
  r = await panelSays(admin, /no se puede deshacer\. Por seguridad, púlsalo tú a mano\./)
  check(r.ok, '"sí, confirmar" is REFUSED: "… no se puede deshacer. Por seguridad, púlsalo tú a mano."', r.text)
  await admin.waitForTimeout(1000)
  check(await dialog.isVisible(), 'the dialog is still open, waiting for a hand')
  check((await supplierRow(NORTE))?.active === true, `DB: ${NORTE} is still active`)
  await idle(admin)
  await say(admin, 'confirmar')
  r = await panelSays(admin, /púlsalo tú a mano/)
  await admin.waitForTimeout(800)
  check(r.ok && await dialog.isVisible() && (await supplierRow(NORTE))?.active === true,
        'a bare "confirmar" is refused too; DB unchanged')
  await idle(admin)
  await say(admin, 'no')
  check(await gone(dialog, 10000), '"no" presses the dialog\'s Cancel: it closes')
  r = await panelSays(admin, /Cancelado\. No hice nada\./)
  check(r.ok, 'and says "Cancelado. No hice nada."', r.text)
  check((await supplierRow(NORTE))?.active === true, `DB: ${NORTE} still active after all of it`)
  check(await admin.getByText(NORTE, { exact: true }).count() > 0, `and still listed on screen`)
})

// ── 8. A viewer cannot write by voice ───────────────────────────────────────
await step('viewer', async () => {
  check(await freshSession(viewer, '/proveedores'), 'the viewer turns voice on, on /proveedores')
  check(await viewer.locator(`button[aria-label="Eliminar: ${NORTE}"]`).count() === 0,
        'the viewer has no "Eliminar" control on screen')
  await say(viewer, 'pulsa eliminar ferretera norte')
  await idle(viewer)
  const r = await panelSays(viewer, /.+/, 3000)
  await viewer.waitForTimeout(1500)
  check(!/Voy a:/.test(await panelText(viewer)), 'no "Voy a: …" is proposed for a control the viewer does not have', await panelText(viewer))
  check(await viewer.getByRole('dialog').count() === 0, 'no dialog opens')
  check((await supplierRow(NORTE))?.active === true, `DB: ${NORTE} is still active`)
  console.log(`  viewer panel: ${r.text}`)

  await say(viewer, 've al panel de compras')
  check(await routeIs(viewer, '/compras'), 'navigation still works for a viewer (/compras)', pathOf(viewer))
  await idle(viewer)
  await appears(viewer.getByText('Tornillo A', { exact: true }), 60000)
  check(await btn(viewer, 'Aprobar').count() === 0, 'the viewer sees no "Aprobar" on /compras')
  const pos = await poCount()
  await say(viewer, 'pulsa aprobar en tornillo a')
  await idle(viewer)
  await viewer.waitForTimeout(1500)
  check(!/Voy a:/.test(await panelText(viewer)), 'asking to approve proposes nothing', await panelText(viewer))
  await say(viewer, 'pulsa descargar orden de compra')
  await idle(viewer)
  await viewer.waitForTimeout(1500)
  check(!/Voy a:/.test(await panelText(viewer)), 'asking to download an order proposes nothing', await panelText(viewer))
  await say(viewer, 'sí')
  await viewer.waitForTimeout(1500)
  check(await poCount() === pos, 'DB: no purchase order was written by the viewer')
  await voiceOff(viewer)
})

// ── 9. Questions are answered aloud; actions are not ────────────────────────
await step('questions', async () => {
  check(await freshSession(admin, '/compras'), 'voice on, on /compras')
  const spoken0 = (await spokenTexts(admin)).length
  await say(admin, '¿qué tengo que pedir hoy?')
  const answer = admin.locator('[data-voice-ui] .voice-answer')
  check(await appears(answer, 60000), 'the question gets an answer in the panel')
  const shown = norm(await answer.locator('.voice-text').innerText().catch(() => ''))
  const source = norm(await answer.locator('.voice-source').innerText().catch(() => ''))
  console.log(`  answer: ${shown.slice(0, 160)}`)
  check(shown.length > 20, 'the answer has content', shown)
  check(source === 'Respondido con tus datos, sin IA', 'labelled "Respondido con tus datos, sin IA" (no model credit)', source)
  check(/Tornillo A|Clavo D|PO-A|PO-D/.test(shown), 'it names a product that must be ordered (Tornillo A / Clavo D)', shown)
  // By now "confirm" has put Tornillo A on order: the answer may list it, but
  // telling the user to order ZERO of a product it calls urgent is not an
  // answer (the units already on their way are what it should say).
  check(!/\bpedir 0(?![\d.,])/.test(shown), 'it never tells the user to "pedir 0" of a product', shown)
  const said = await until(async () => {
    const s = await spokenTexts(admin)
    return s.length > spoken0 ? s.slice(spoken0) : null
  }, { timeout: 10000 })
  check(!!said, 'the answer is read aloud (speechSynthesis.speak was called)')
  const saidText = norm((said || []).join(' '))
  check(saidText.length > 0 && shown.startsWith(saidText.slice(0, 40)), 'what is read aloud is the answer shown', `${saidText.slice(0, 80)} | ${shown.slice(0, 80)}`)
  await idle(admin)
  await admin.waitForTimeout(500)

  // Actions are silent.
  const spoken1 = (await spokenTexts(admin)).length
  await say(admin, 've a pedidos')
  await routeIs(admin, '/pedidos')
  await panelSays(admin, /Abro Pedidos/)
  await idle(admin)
  await say(admin, 'baja')
  await panelSays(admin, /Bajo/)
  await admin.waitForTimeout(800)
  check((await spokenTexts(admin)).length === spoken1, 'actions ("ve a pedidos", "baja") are not spoken', JSON.stringify((await spokenTexts(admin)).slice(spoken1)))

  // A question on a screen where the answer is NOT the screen's topic still answers.
  await idle(admin)
  await say(admin, '¿cuántos proveedores tengo?')
  check(await appears(admin.locator('[data-voice-ui] .voice-answer'), 60000), 'a second question is answered too')
  await idle(admin)

  // A command only the model could place: with no model it must SAY so, never
  // pretend it understood (VoiceProvider "the rules this file keeps").
  const before = resolveAnswers.length
  const url0 = pathOf(admin)
  await say(admin, 'pulsa el botón morado de la esquina')
  await idle(admin)
  await Promise.all(pendingBodies)
  const res = resolveAnswers.slice(before)
  if (res.length === 1 && res[0].status === 200) {
    skip('questions: with no model, a command it cannot place says the AI is unavailable',
         'POST /voice/resolve answered 200: a funded model is configured here')
  } else {
    check(res.length === 1 && res[0].status === 503 && res[0].code === 'voice_llm_unavailable',
          'API: the model-only command went to /voice/resolve once and got 503 voice_llm_unavailable', JSON.stringify(res))
    const r = await panelSays(admin, /El asistente de IA no está disponible ahora: solo entiendo órdenes simples/, 10000)
    check(r.ok, 'the panel says the AI is unavailable and only simple commands work', r.text)
    check(pathOf(admin) === url0 && !/Voy a:/.test(r.text), 'and nothing was done or proposed', `${pathOf(admin)} | ${r.text}`)
    console.log(`  /voice/resolve reason: ${res[0]?.reason}`)
  }
  await idle(admin)
})

// ── 10. Hush: "cállate" stops the voice, the session stays ──────────────────
await step('hush', async () => {
  check(await freshSession(admin, '/compras'), 'voice on, on /compras')
  await admin.evaluate(() => { window.__voice.holdSpeech = true })
  const cancels0 = await admin.evaluate(() => window.__voice.cancels)
  await say(admin, '¿qué tengo que pedir hoy?')
  const speaking = await until(async () => (await phaseText(admin)) === 'Respondiendo…', { timeout: 60000 })
  check(speaking, 'while the answer is read the phase says "Respondiendo…"', await phaseText(admin))
  check(await appears(panel(admin).locator('button[aria-label="Dejar de hablar (Esc)"]'), 3000),
        'and a "Dejar de hablar (Esc)" button is offered')
  // While it speaks, an ordinary command is ignored (it would be the app hearing itself).
  await say(admin, 've a inventario')
  await admin.waitForTimeout(1200)
  check(pathOf(admin) === '/compras', 'a command said over the answer is ignored (still /compras)', pathOf(admin))
  await say(admin, 'cállate')
  const hushed = await until(async () => (await phaseText(admin)) !== 'Respondiendo…', { timeout: 5000 })
  check(hushed, '"cállate" stops the answer', await phaseText(admin))
  check(await admin.evaluate(() => window.__voice.cancels) > cancels0, 'speechSynthesis.cancel() was called')
  check(await panel(admin).isVisible(), 'voice mode stays on')
  check(await admin.evaluate(() => window.__voice.live?.state === 'live'), 'and the recogniser keeps listening')
  await admin.evaluate(() => { window.__voice.holdSpeech = false })
  await admin.waitForTimeout(600)
  await say(admin, 've a inventario')
  check(await routeIs(admin, '/inventario'), 'the next command runs normally (/inventario)', pathOf(admin))
  await idle(admin)
  // Muting answers: the next question is shown, not spoken.
  await panel(admin).locator('button[aria-label="No leer las respuestas en voz alta"]').click()
  const n = (await spokenTexts(admin)).length
  await say(admin, '¿qué tengo que pedir hoy?')
  check(await appears(admin.locator('[data-voice-ui] .voice-answer'), 60000), 'muted: the answer is still shown')
  await admin.waitForTimeout(800)
  check((await spokenTexts(admin)).length === n, 'muted: nothing is read aloud')
  await panel(admin).locator('button[aria-label="Leer las respuestas en voz alta"]').click()
  await idle(admin)
})

// ── 11. The language by voice; English ──────────────────────────────────────
const SCREENS_EN = [
  ['go to orders', '/pedidos', 'Orders'],
  ['open suppliers', '/proveedores', 'Suppliers'],
  ['take me to inventory', '/inventario', 'Inventory'],
  ['forecasts', '/pronosticos', 'Forecasts'],
  ['open the purchasing panel', '/compras', 'Purchasing Panel'],
  ['go to the AI assistant', '/asistente', 'AI Assistant'],
  ['open data sources', '/archivos', 'Data sources'],
  ['go to my sales', '/ventas', 'My sales'],
  ['show me scenarios', '/escenarios', 'Scenarios'],
  ['messages', '/mensajes', 'Messages'],
  ['go to what happened', '/actividad', 'What happened'],
  ['take me to settings', '/configuracion', 'Settings'],
]
await step('language', async () => {
  check(await freshSession(admin, '/pedidos'), 'voice on, on /pedidos')
  const recs0 = await recCount(admin)
  await say(admin, 've a cambiar el idioma a inglés')
  check(await routeIs(admin, '/mi-cuenta'), '"ve a cambiar el idioma a inglés" opens /mi-cuenta (where it is set)', pathOf(admin))
  const en = await until(async () => await admin.evaluate(() => document.documentElement.lang) === 'en', { timeout: 15000 })
  check(en, 'the app switches to English (html[lang="en"])')
  const r = await panelSays(admin, /Switching the app to English/)
  check(r.ok, 'the panel confirms in the NEW language: "Switching the app to English"', r.text)
  check(await appears(admin.getByRole('link', { name: 'Orders' }), 10000), 'the sidebar now reads "Orders"')
  const restarted = await until(async () => (await recCount(admin)) > recs0 && (await liveLang(admin)) === 'en-US', { timeout: 10000 })
  check(restarted, 'the recogniser was restarted in en-US', `${await liveLang(admin)} recs ${recs0}→${await recCount(admin)}`)
  check(await until(async () => (await prefsOf(people.admin.id))?.language === 'en', { timeout: 10000 }),
        'DB: the account preference is language = en')
  check((await phaseText(admin)) === 'I\'m listening…', 'the session is still open, now in English', await phaseText(admin))
  await idle(admin)

  for (const [utterance, route, name] of SCREENS_EN) {
    await idle(admin)
    if (pathOf(admin) === route) { await say(admin, 'go to orders'); await routeIs(admin, '/pedidos'); await idle(admin) }
    await say(admin, utterance)
    const ok = await routeIs(admin, route, 20000)
    const rr = await panelSays(admin, new RegExp(`Opening ${name}`), ok ? 8000 : 1000)
    check(ok && rr.ok, `"${utterance}" → ${route} and "Opening ${name}"`, `${pathOf(admin)} | ${rr.text}`)
  }
  await idle(admin)
  await say(admin, 'scroll down')
  const sd = await panelSays(admin, /Scrolling down/)
  check(sd.ok, '"scroll down" in English: "Scrolling down"', sd.text)
  await idle(admin)

  // In English "stop" is stop.
  await say(admin, 'stop')
  check(await gone(panel(admin), 5000), 'in English "stop" turns voice mode off')

  // Back to Spanish, by voice.
  check(await voiceOn(admin), 'voice on again (English)')
  check(await liveLang(admin) === 'en-US', 'listening in en-US')
  await say(admin, 'switch to Spanish')
  const es = await until(async () => await admin.evaluate(() => document.documentElement.lang) === 'es', { timeout: 15000 })
  check(es, '"switch to Spanish" puts the app back in Spanish')
  const back = await panelSays(admin, /Pongo la app en español/)
  check(back.ok, 'confirmed in Spanish: "Pongo la app en español"', back.text)
  check(await until(async () => (await liveLang(admin)) === 'es-CR', { timeout: 10000 }), 'the recogniser is back in es-CR')
  check(await until(async () => (await prefsOf(people.admin.id))?.language === 'es', { timeout: 10000 }),
        'DB: language = es again')
  await voiceOff(admin)
})

// ── 12. Follow-ups: "ok, vamos ahí a verlo" (feature probe) ─────────────────
await step('follow-up', async () => {
  // Whatever the build: with NO answer before it, "vamos ahí" has nowhere to
  // go and must not guess one.
  check(await freshSession(admin, '/pedidos'), 'voice on, on /pedidos (fresh page: no previous answer)')
  await say(admin, 'ok, vamos ahí a verlo')
  await idle(admin)
  await admin.waitForTimeout(1500)
  const blind = await panelText(admin)
  check(pathOf(admin) === '/pedidos' && !/Abro /.test(blind),
        'a follow-up with no previous answer opens nothing (still /pedidos, no "Abro …")', `${pathOf(admin)} | ${blind}`)

  // The feature is detected on the CONTRACT, not on a CSS class: the answer
  // carries `link` (lib/voice/contract.ts VoiceAskResponse) once it lands.
  // Asked from /pedidos so the link can point elsewhere.
  const probe = await api('admin', 'POST', '/voice/ask', { question: '¿qué tengo que pedir hoy?', lang: 'es', path: '/pedidos' })
  const link = probe.json?.data?.link
  if (probe.status !== 200 || !link?.path) {
    skip('follow-up: the answer offers a link to where it lives',
         `POST /voice/ask → ${probe.status} with no \`link\` on this build`)
    skip('follow-up: "ok, vamos ahí a verlo" opens that screen', 'no `link` in the answer yet')
    return
  }
  const target = new URL(link.path, BASE).pathname
  await say(admin, '¿qué tengo que pedir hoy?')
  check(await appears(admin.locator('[data-voice-ui] .voice-answer'), 60000), 'the question is answered in the panel')
  await idle(admin)
  // The chip: the link's own label, inside the answer (a link or a button).
  const chip = admin.locator('[data-voice-ui] .voice-answer').getByText(link.label, { exact: false })
  check(await appears(chip, 5000), `the answer shows where it lives: "${link.label}"`, await panelText(admin))
  await say(admin, 'ok, vamos ahí a verlo')
  check(await routeIs(admin, target, 20000), `"ok, vamos ahí a verlo" opens ${target}`, pathOf(admin))
  await idle(admin)
})

// ── 13. The daily AI ceiling ────────────────────────────────────────────────
await step('limit', async () => {
  // Reload first: the client remembers a ceiling for the page's life.
  await go(admin, '/compras')
  await runPy(VOICE_HELPER, 'set-quota', tenantId, 'max_voice_ai_calls_per_day', '0')
  const q = await one(`SELECT quota FROM tenants WHERE id = %(t)s`)
  check(q?.quota?.max_voice_ai_calls_per_day === 0, 'DB: the company\'s voice AI ceiling is 0 for today', JSON.stringify(q))
  const usage0 = await voiceUsage()
  const ai0 = usage0.find(u => u.kind === 'ai')
  // TESTING_MODE (backend/.env) disables every ceiling. Probe it with the
  // endpoint itself: a ceiling of 0 must refuse BEFORE any provider call.
  const probe = await api('admin', 'POST', '/voice/ask', { question: '¿qué tengo que pedir hoy?', lang: 'es', path: '/compras' })
  if (probe.status === 200) {
    // A 200 with the ceiling at 0 is only acceptable when the backend runs with
    // every ceiling off: say so from the answer, never assume it.
    skip('limit: the API refuses at a ceiling of 0',
         'POST /voice/ask answered 200 with max_voice_ai_calls_per_day = 0: the backend enforces no ceiling (TESTING_MODE=true in backend/.env turns them all off)')
    skip('limit: a question and a model-only command show the daily-limit message', 'the ceiling is not enforced here')
    return
  }
  if (probe.status !== 403) {
    check(false, 'API: with the ceiling at 0, /voice/ask refuses with 403', `${probe.status} ${JSON.stringify(probe.json).slice(0, 200)}`)
    return
  }
  check(/"PLAN_LIMIT_REACHED"/.test(JSON.stringify(probe.json)),
        'API: the ceiling refuses with PLAN_LIMIT_REACHED', JSON.stringify(probe.json).slice(0, 200))
  check(await voiceOn(admin), 'voice on, on /compras')
  await say(admin, '¿qué tengo que pedir hoy?')
  let r = await panelSays(admin, /Llegaste al límite diario de consultas de voz con IA \(0\)\. Se renueva mañana; mientras tanto entiendo órdenes simples\./)
  check(r.ok, 'a question shows "Llegaste al límite diario de consultas de voz con IA (0). Se renueva mañana; mientras tanto entiendo órdenes simples."', r.text)
  check((await spokenTexts(admin)).every(s => !/límite diario/.test(s)), 'the refusal is shown, not spoken')
  await idle(admin)
  // A simple command still works locally.
  await say(admin, 've a pedidos')
  check(await routeIs(admin, '/pedidos'), 'a simple command still works (/pedidos)', pathOf(admin))
  await idle(admin)
  // A command the local resolver cannot place (it would need the model).
  const calls = []
  admin.on('request', req => { if (/\/api\/voice\/(resolve|ask)/.test(req.url())) calls.push(req.url()) })
  await say(admin, 'pulsa el botón morado de la esquina')
  r = await panelSays(admin, /Llegaste al límite diario de consultas de voz con IA/)
  check(r.ok, 'a command that needs the model shows the daily-limit message too', r.text)
  await admin.waitForTimeout(500)
  check(calls.length === 0, 'and, remembered from the first refusal, no further /voice call is made', calls.join(', '))
  const usage = await voiceUsage()
  const ai = usage.find(u => u.kind === 'ai')
  check(ai && Number(ai.amount) === Number(ai0?.amount ?? 0) && ai.refused_at !== null,
        'DB: voice_usage_daily (ai) counted no model call and records the refusal', JSON.stringify(usage))
  await voiceOff(admin)
})

await step('browser health', async () => {
  await Promise.all(pendingBodies)
  check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.slice(0, 5).join(' | '))
  check(serverErrors.length === 0, 'no 5xx responses', [...new Set(serverErrors)].slice(0, 5).join(' | '))
})

exitCode = report()
if (skipped.length) {
  console.log(`\nSKIPPED (${skipped.length}):`)
  for (const s of skipped) console.log(`  ${s.what}  (${s.why})`)
}
await browser.close()
if (tenantId) {
  try { await runPy(VOICE_HELPER, 'set-quota', tenantId, 'max_voice_ai_calls_per_day', 'null') } catch { /* erased below anyway */ }
}
if (tenantId && !KEEP && !ONLY.length) {
  try { await runPy(PO_HELPER, 'erase', tenantId); console.log(`(erased company ${tenantId})`) }
  catch (e) { console.log(`(cleanup failed: ${String(e).slice(0, 200)})`) }
} else if (tenantId) {
  console.log(`(kept company ${tenantId}; logins in ${STATE_FILE})`)
}
process.exit(exitCode)
