/**
 * Voice mode — what the browser REALLY sends to /voice/resolve, captured on
 * the real screens of a seeded company, for `backend/scripts/voice_eval.py
 * --real`.
 *
 * Why: the eval used to simulate each screen from the app map (the sidebar,
 * the heading, the task buttons). A real screen has hundreds of controls —
 * product rows, a "Aprobar" per card, menus, tabs — and the browser sends the
 * model only the ≤60 its ranker keeps (lib/voice/rank.ts). Whether the button
 * the user meant survives that cut, and what the model sees next to it, is
 * only known on the real screen.
 *
 * For every case of the eval (exported by `voice_eval.py --export-cases`):
 *
 *  1. The starting screen is loaded fresh (no voice memory) and, for a
 *     follow-up case, a question is asked first and answered (/voice/ask is
 *     intercepted) with the case's earlier answer and link — the memory a
 *     real "ok, llévame ahí" reads.
 *  2. The browser's OWN code is called in the page (the dev bundle's modules:
 *     scanUi, splitCommand, resolveLocally, rankForLlm) to record, without
 *     running anything, how the utterance is routed — answered locally, sent to
 *     /voice/ask as a question, or sent to the model — and the body the model
 *     would get (the full scan is kept too, for the ranker's node test).
 *  3. When the utterance reaches the network, it is SAID through the fake
 *     recogniser (the machinery of tests/voice.mjs) and the POST
 *     /voice/resolve is intercepted with `page.route`: its exact body is saved
 *     and checked against step 2, and it is answered as the ideal model would
 *     (navigate to the expected screen, with the expected button left as
 *     `rest`) or as a question — so no model is called and nothing is written:
 *     a navigate runs, a button that only opens a form may open, and any other
 *     click stops at the "Voy a: …" confirmation nobody answers. Settings
 *     (theme, language) are never said: they would change the demo user.
 *  4. For a chain whose first part is answered locally, and for a case that
 *     must press a button after a navigate, the next screen is loaded fresh
 *     and step 2 runs there with the next part (or the `rest` the resolver
 *     gives: «pulsa «X»» — backend/voice/plan.py `task_rest`).
 *
 * Output: backend/scripts/voice_eval_fixtures/{cases.json, scans.json}.
 * Personal-looking values (emails, phone numbers, API keys) are scrubbed.
 *
 * Run:    cd Frontend && node tests/voice_capture.mjs            (every case)
 *         node tests/voice_capture.mjs --only <id,id> | --lang es | --survey
 * Needs:  the dev app on :5000 (SMOKE_BASE) and its backend; a seeded company
 *         (default the demo tenant's admin, SMOKE_EMAIL / SMOKE_PASSWORD).
 *         No model is called. The worktree's python finds voice_eval.py.
 */
import fs from 'node:fs'
import path from 'node:path'
import crypto from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { execFileSync } from 'node:child_process'
import { chromium } from 'playwright'
import { BASE, EMAIL, PASSWORD, login, visit } from './lib/harness.mjs'

const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const OUT = path.join(REPO, 'backend', 'scripts', 'voice_eval_fixtures')
const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
  path.join(REPO, '..', '..', '..', 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, '..', '..', '..', 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const args = process.argv.slice(2)
const flag = (name) => { const i = args.indexOf(name); return i >= 0 ? (args[i + 1] ?? '') : null }
const SURVEY = args.includes('--survey')
const ONLY = (flag('--only') || '').split(',').map(s => s.trim()).filter(Boolean)
const LANG_ONLY = flag('--lang')
const MERGE = args.includes('--merge')   // keep fixtures of cases not captured this run

const LOCAL_CONFIDENCE = 0.8
const MAX_LLM_ELEMENTS = 60
const PRESS = { es: 'pulsa «{0}»', en: 'press «{0}»', pt: 'toque em «{0}»' }

// ── The fake microphone and speaker (as tests/voice.mjs) ─────────────────────

function installFakeSpeech() {
  const V = { recs: [], live: null, spoken: [] }
  window.__voice = V
  class FakeRecognition {
    constructor() {
      this.lang = ''; this.continuous = false; this.interimResults = false; this.maxAlternatives = 1
      this.onresult = null; this.onerror = null; this.onend = null; this.onstart = null
      this.state = 'new'
      V.recs.push(this)
    }
    start() {
      if (this.state !== 'new') throw new DOMException('recognition has already started', 'InvalidStateError')
      this.state = 'starting'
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
  window.__say = (text) => {
    const r = V.live
    if (!r || r.state !== 'live' || !r.onresult) return false
    const result = { isFinal: true, length: 1, 0: { transcript: text, confidence: 0.93 } }
    r.onresult({ resultIndex: 0, results: { length: 1, 0: result } })
    return true
  }
  const synth = window.speechSynthesis
  if (synth) {
    synth.speak = (u) => { V.spoken.push(u.text); setTimeout(() => { if (u.onend) u.onend(new Event('end')) }, 20) }
    synth.cancel = () => {}
    synth.resume = () => {}
    synth.pause = () => {}
    synth.getVoices = () => []
  }
}

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3', 'account-v1', 'archivos-v1', 'activity-v1', 'messages-v1']

// ── Scrubbing: nothing personal-looking leaves the browser ───────────────────

function scrubText(s) {
  if (typeof s !== 'string') return s
  return s
    .replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, 'user@example.com')
    .replace(/\b(sk|pk|rk)_(live|test)_[A-Za-z0-9_]+/g, '$1_$2_…')
    .replace(/\+?\d[\d\s().-]{7,}\d/g, m => (m.replace(/\D/g, '').length >= 8 ? '+00000000' : m))
}
function scrubEl(e) {
  const out = { ...e }
  for (const k of ['n', 'c', 'v']) if (out[k] !== undefined) out[k] = scrubText(out[k])
  if (Array.isArray(out.o)) out.o = out.o.map(scrubText)
  return out
}

// ── The app's own voice modules, from the dev bundle ─────────────────────────

/** Makes `window.__vl` = {uiMap, rank, local}: the exact modules the voice
 *  provider runs (webpack's runtime hands its `require` to a pushed chunk). */
async function loadVoiceLib(page) {
  return page.evaluate(() => {
    if (window.__vl?.uiMap) return true
    let req = null
    const chunks = window.webpackChunk_N_E
    if (!chunks) return false
    chunks.push([[Symbol('voice-capture')], {}, r => { req = r }])
    if (!req) return false
    const get = (name) => {
      const id = Object.keys(req.m).find(k => k.endsWith(`/src/lib/voice/${name}.ts`))
      return id ? req(id) : null
    }
    window.__vl = { uiMap: get('uiMap'), rank: get('rank'), local: get('localIntent') }
    return !!(window.__vl.uiMap && window.__vl.rank && window.__vl.local)
  })
}

/** `probe` once the screen has stopped changing: a panel that is still
 *  loading (the purchasing cards, a list) would otherwise be probed half
 *  drawn, and the body sent a moment later would not match it. */
async function settledProbe(page, utterance, lang, screens) {
  let last = null
  let p = null
  const end = Date.now() + 12000
  for (;;) {
    p = await probe(page, utterance, lang, screens)
    const key = JSON.stringify(p.scan.map(e => [e.k, e.n, e.v ?? null]))
    if (key === last || Date.now() > end) return p
    last = key
    await page.waitForTimeout(900)
  }
}

/** How the browser routes `utterance` on the screen as it is now, and what the
 *  model would be sent. Pure: scanUi only (re)writes its data-voice-ref tags. */
async function probe(page, utterance, lang, screens, max = MAX_LLM_ELEMENTS) {
  if (!(await loadVoiceLib(page))) throw new Error('the voice modules are not in the page bundle')
  return page.evaluate(([utterance, lang, screens, max, conf]) => {
    const { uiMap, rank, local } = window.__vl
    const { elements, byRef } = uiMap.scanUi()
    const parts = local.splitCommand(utterance, lang)
    const first = parts[0]
    const res = local.resolveLocally(first, lang, elements, screens)
    const ranked = rank.rankForLlm(first, elements, max).slice(0, max)
    const named = (s) => {
      const out = { ...s }
      if (s.ref) {
        const el = elements.find(e => e.r === s.ref)
        if (el) { out.k = el.k; out.n = el.n; if (el.c) out.c = el.c }
        const node = byRef.get(s.ref)
        const href = node && node.getAttribute('href')
        if (href) out.href = href
      }
      return out
    }
    // The provider's order (VoiceProvider execute): hush/stop, a question, a
    // follow-up — which wins over its "ok/dale" lead unless a confirmation
    // dialog is open — then a bare yes/no, then a confident local plan.
    const dialogOpen = !!document.querySelector('[data-confirm-dialog="accept"]')
    let route = 'model'
    if (res?.hush || res?.stop) route = 'answer'
    else if (res?.question) route = 'ask'
    else if (res?.followUp && !(res.answer && dialogOpen)) route = 'followup'
    else if (res?.answer) route = 'answer'
    else if (res && res.confidence >= conf && res.steps.length) route = 'local'
    return {
      path: location.pathname + location.search,
      parts, route, scan: elements, ranked,
      local: res ? { confidence: res.confidence, steps: (res.steps || []).map(named) } : null,
    }
  }, [utterance, lang, screens, max, LOCAL_CONFIDENCE])
}

// ── Browser ──────────────────────────────────────────────────────────────────

const pathOf = (page) => new URL(page.url()).pathname
const norm = (s) => (s || '').replace(/\s+/g, ' ').trim()
const until = async (read, { timeout = 15000, every = 200 } = {}) => {
  const end = Date.now() + timeout
  let v = await read()
  while (!v && Date.now() < end) { await new Promise(r => setTimeout(r, every)); v = await read() }
  return v
}
const panel = (page) => page.locator('[data-voice-ui][role="region"]')
const micButton = (page) => page.locator('button[title*="Ctrl+Shift+"]').filter({ visible: true }).first()
const phaseText = async (page) => norm(await page.locator('[data-voice-ui] .voice-phase').innerText({ timeout: 1000 }).catch(() => ''))

async function closeTour(page) {
  for (const name of ['Cerrar tutorial', 'Entendido', 'Close tutorial', 'Got it', 'Fechar tutorial', 'Entendi']) {
    const b = page.getByRole('button', { name, exact: true })
    if (await b.count() && await b.first().isVisible()) await b.first().click().catch(() => {})
  }
}
async function go(page, route) {
  await visit(page, route, { settle: 1500 })
  await closeTour(page)
}
async function voiceOn(page) {
  if (await panel(page).isVisible().catch(() => false)) return true
  await micButton(page).click()
  return page.waitForFunction(() => window.__voice.live?.state === 'live', null, { timeout: 15000 })
    .then(() => true, () => false)
}
async function say(page, text) {
  const ok = await page.waitForFunction(() => {
    const r = window.__voice && window.__voice.live
    return !!(r && r.state === 'live' && r.onresult)
  }, null, { timeout: 15000 }).then(() => true, () => false)
  return ok && page.evaluate(t => window.__say(t), text)
}
/** Until the panel is no longer thinking/acting/answering. */
async function idle(page, ms = 20000) {
  await page.waitForTimeout(400)
  await until(async () => !/Pensando|Haciéndolo|Respondiendo|Thinking|On it|Answering|Pensando|Fazendo|Respondendo/
    .test(await phaseText(page)), { timeout: ms })
  await page.waitForTimeout(600)
}

// ── Cases ────────────────────────────────────────────────────────────────────

function exportCases() {
  const out = execFileSync(PYTHON, ['-m', 'backend.scripts.voice_eval', '--export-cases'], {
    cwd: REPO, maxBuffer: 32 * 1024 * 1024,
    env: { ...process.env, PYTHONPATH: [REPO, path.join(REPO, 'backend')].join(path.delimiter) },
  })
  return JSON.parse(out.toString('utf8'))
}

/** The scans, stored once by content: most screens look the same in every case. */
const scans = {}
function keepScan(lang, at, elements) {
  const clean = elements.map(scrubEl)
  const json = JSON.stringify(clean)
  const key = `${lang}:${at.split('?')[0]}:${crypto.createHash('sha1').update(json).digest('hex').slice(0, 8)}`
  scans[key] = clean
  return key
}

function bodyOf(p, utterance, lang, screens, context) {
  return {
    utterance, lang, path: p.path.split('?')[0],
    elements: p.ranked.map(scrubEl), screens,
    ...(context ? { context } : {}),
  }
}

/** One probe as stored: route, the local plan (named), the body, the scan key. */
function record(p, utterance, lang, screens, context) {
  return {
    utterance, on: p.path, route: p.route, local: p.local,
    body: bodyOf(p, utterance, lang, screens, context),
    scan: keepScan(lang, p.path, p.scan),
  }
}

const first = (go) => (go || '').split('|')[0]
const SAFE_OPS = new Set(['navigate', 'scroll', 'back'])
const isSafeLocal = (p) => p.route === 'followup' || (p.route === 'local' && p.local.steps.every(s =>
  SAFE_OPS.has(s.op) || (s.op === 'click' && (s.k === 'link' || s.k === 'tab'))))
/** Where a local plan leaves the user (a navigate, or a click on a link). */
function landing(p, fallback) {
  for (const s of p.local?.steps || []) {
    if (s.op === 'navigate') return s.path
    if (s.op === 'click' && s.k === 'link' && s.href && s.href.startsWith('/')) return s.href
  }
  return fallback
}

const browser = await chromium.launch()

async function personPage(lang) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  await ctx.addInitScript((tours) => {
    localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    localStorage.setItem('stockai_storage_notice',
      JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
  }, TOURS)
  await ctx.addInitScript(installFakeSpeech)
  const page = await ctx.newPage()
  await login(page, { email: EMAIL, password: PASSWORD, lang })
  return page
}

/** Every request voice made in this page, and how to answer the next resolve. */
function interceptVoice(page, state) {
  page.route('**/api/voice/resolve', async (route) => {
    let body = null
    try { body = JSON.parse(route.request().postData() || 'null') } catch { /* not JSON */ }
    state.seen.push({ endpoint: 'resolve', body })
    const answer = state.answer ? state.answer(body) : { steps: [], reply: '(capture)', understood: false, intent: 'action' }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ data: answer }) })
  })
  page.route('**/api/voice/ask', async (route) => {
    let body = null
    try { body = JSON.parse(route.request().postData() || 'null') } catch { /* not JSON */ }
    state.seen.push({ endpoint: 'ask', body })
    const ctx = state.askAnswer || { answer: 'De acuerdo.', source: 'rules', grounded: false }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ data: ctx }) })
  })
}

/** The screens list the provider sends, read from a real request. */
async function screensFor(page, state, lang) {
  await go(page, '/compras')
  if (!(await voiceOn(page))) throw new Error('voice mode did not start (is the microphone button there?)')
  state.seen.length = 0
  await say(page, 'zorblax quintuple vermeer')
  await until(() => state.seen.some(s => s.endpoint === 'resolve'), { timeout: 15000 })
  const req = state.seen.find(s => s.endpoint === 'resolve')
  if (!req) throw new Error(`no /voice/resolve request for a nonsense utterance in ${lang}`)
  await idle(page)
  return req.body.screens
}

if (SURVEY) {
  const page = await personPage(LANG_ONLY || 'es')
  const state = { seen: [] }
  interceptVoice(page, state)
  const screens = await screensFor(page, state, LANG_ONLY || 'es')
  const report = {}
  for (const s of screens) {
    await go(page, s.p)
    const p = await probe(page, 'zorblax', LANG_ONLY || 'es', screens, 1000)
    report[s.p] = p.scan.map(scrubEl)
    console.log(`${s.p}: ${p.scan.length} elements`)
  }
  const file = path.join(process.env.TEMP || '/tmp', `voice_survey_${LANG_ONLY || 'es'}.json`)
  fs.writeFileSync(file, JSON.stringify({ screens, report }, null, 1))
  console.log(`survey written to ${file}`)
  await browser.close()
  process.exit(0)
}

// ── Capture ──────────────────────────────────────────────────────────────────

const allCases = exportCases()
const cases = allCases.filter(c => (!ONLY.length || ONLY.includes(c.id)) && (!LANG_ONLY || c.lang === LANG_ONLY))
console.log(`capturing ${cases.length} of ${allCases.length} cases against ${BASE}`)

const results = []
const problems = []
for (const lang of ['es', 'en', 'pt']) {
  const mine = cases.filter(c => c.lang === lang)
  if (!mine.length) continue
  const page = await personPage(lang)
  page.on('pageerror', e => problems.push(`[${lang}] page error: ${String(e).slice(0, 160)}`))
  const state = { seen: [], answer: null, askAnswer: null }
  interceptVoice(page, state)
  const screens = await screensFor(page, state, lang)
  console.log(`[${lang}] ${screens.length} screens offered`)

  for (const c of mine) {
    const t0 = Date.now()
    try {
      const rec = { id: c.id, lang, say: c.say, on: c.on, probes: [], seen: [], hops: [] }
      await go(page, c.on)
      if (pathOf(page) !== c.on.split('?')[0]) problems.push(`${c.id}: ${c.on} redirected to ${pathOf(page)}`)
      state.seen.length = 0
      state.answer = null
      state.askAnswer = null
      let context = null
      if (c.context) {
        // The memory a follow-up reads: a spoken question answered with a link.
        await voiceOn(page)
        state.askAnswer = { answer: c.context.answer, source: 'model', grounded: true, link: c.context.link }
        await say(page, lang === 'en' ? 'what is this?' : lang === 'pt' ? 'o que é isso?' : '¿qué es esto?')
        await until(() => state.seen.some(s => s.endpoint === 'ask'))
        await idle(page)
        state.seen.length = 0
        state.askAnswer = null
        context = { answer: c.context.answer, link: c.context.link }
      }

      // 2. What the browser's own code decides, before anything runs — with
      //    voice mode ON, as it is when anything is said (its own toggle is
      //    one of the elements), and once the screen has finished drawing.
      if (!(await voiceOn(page))) throw new Error('voice mode did not start')
      const p1 = await settledProbe(page, c.say, lang, screens)
      rec.parts = p1.parts
      rec.probes.push(record(p1, p1.parts[0], lang, screens, context))

      // 3. Say it when it reaches the network (or is a safe local step of a chain).
      const reachesNetwork = p1.route === 'model' || p1.route === 'ask'
      const chainOn = p1.parts.length > 1 && isSafeLocal(p1)
      const followup = p1.route === 'followup'
      if (reachesNetwork || chainOn || followup) {
        // Answer as the ideal model would: go where the case expects, and leave
        // the button to press as `rest`; a question as a question.
        state.answer = (body) => {
          const target = first(c.go)
          if (c.intent === 'question') return { steps: [], reply: null, understood: true, intent: 'question' }
          if (target && body && body.path !== target.split('?')[0] && body.utterance === p1.parts[0]) {
            const plan = { steps: [{ op: 'navigate', path: target }], reply: null, understood: true, intent: 'action' }
            if (c.press_label && !target.includes('?')) plan.rest = PRESS[lang].replace('{0}', c.press_label)
            return plan
          }
          return { steps: [], reply: '(capture)', understood: false, intent: 'action' }
        }
        await voiceOn(page)
        state.seen.length = 0
        await say(page, c.say)
        await until(() => state.seen.length > 0 || pathOf(page) !== p1.path.split('?')[0], { timeout: 8000 })
        await idle(page)
        // /voice/ask carries the screen's text (supplier e-mails, phones): scrubbed too.
        rec.seen = state.seen.map(s => ({ endpoint: s.endpoint, body: s.endpoint === 'resolve'
          ? { ...s.body, elements: (s.body?.elements || []).map(scrubEl) }
          : s.body && { ...s.body, screen: scrubText(s.body.screen), question: scrubText(s.body.question) } }))
        rec.after = pathOf(page)
        // The exact body must be what step 2 computed: the probe IS the app.
        const sent = state.seen.find(s => s.endpoint === 'resolve' && s.body?.utterance === p1.parts[0])
        if (p1.route === 'model') {
          if (!sent) problems.push(`${c.id}: routed to the model but no /voice/resolve was sent`)
          else {
            const a = JSON.stringify(sent.body.elements.map(scrubEl))
            const b = JSON.stringify(rec.probes[0].body.elements)
            if (a !== b) problems.push(`${c.id}: the sent elements differ from the probe's (${sent.body.elements.length} vs ${rec.probes[0].body.elements.length}); the sent body is kept`)
            // What was sent is the truth; the probe is how we knew it would be.
            rec.probes[0].body = { ...sent.body, elements: sent.body.elements.map(scrubEl) }
            rec.probes[0].exact = a === b
          }
        }
        if (p1.route === 'ask' && !state.seen.some(s => s.endpoint === 'ask')) problems.push(`${c.id}: routed as a question but /voice/ask was not called`)
      }

      // 4. The next screen: a chain's next part after a local step, and the
      //    button to press after the expected navigate.
      let at = landing(p1, null)
      if (followup && c.context?.link?.path) at = c.context.link.path
      let partIdx = 1
      while (partIdx < p1.parts.length && at) {
        await go(page, at)
        await voiceOn(page)
        const pn = await settledProbe(page, p1.parts[partIdx], lang, screens)
        rec.probes.push(record(pn, p1.parts[partIdx], lang, screens, context))
        if (!isSafeLocal(pn)) break
        at = landing(pn, null)
        partIdx += 1
      }
      const target = first(c.go)
      if (target && c.press_label && !target.includes('?')) {
        await go(page, target)
        await voiceOn(page)
        const rest = PRESS[lang].replace('{0}', c.press_label)
        const ph = await settledProbe(page, rest, lang, screens)
        rec.hops.push(record(ph, rest, lang, screens, context))
      }
      results.push(rec)
      const routes = rec.probes.map(p => p.route).join('→')
      console.log(`ok   ${c.id} [${lang}] ${c.on} ${JSON.stringify(c.say)} → ${routes}${rec.hops.length ? ` (+hop ${rec.hops[0].route})` : ''}  ${Date.now() - t0} ms`)
    } catch (e) {
      problems.push(`${c.id}: ${String(e.message || e).split('\n')[0]}`)
      console.log(`FAIL ${c.id} [${lang}] ${JSON.stringify(c.say)}: ${String(e.message || e).split('\n')[0]}`)
    }
  }
  await page.context().close()
}
await browser.close()

fs.mkdirSync(OUT, { recursive: true })
const casesFile = path.join(OUT, 'cases.json')
const scansFile = path.join(OUT, 'scans.json')
let outCases = results
let outScans = scans
if (MERGE && fs.existsSync(casesFile)) {
  const old = JSON.parse(fs.readFileSync(casesFile, 'utf8'))
  const fresh = new Set(results.map(r => r.id))
  outCases = [...old.cases.filter(r => !fresh.has(r.id)), ...results]
  outScans = { ...JSON.parse(fs.readFileSync(scansFile, 'utf8')), ...scans }
}
// Only the scans a stored case refers to.
const used = new Set(outCases.flatMap(r => [...r.probes, ...r.hops].map(p => p.scan)))
outScans = Object.fromEntries(Object.entries(outScans).filter(([k]) => used.has(k)).sort())
outCases.sort((a, b) => a.id.localeCompare(b.id))
fs.writeFileSync(casesFile, JSON.stringify({
  captured: new Date().toISOString().slice(0, 10), base: 'local dev app, demo company', cases: outCases,
}, null, 0).replace(/\},\{"id"/g, '},\n{"id"') + '\n')
fs.writeFileSync(scansFile, JSON.stringify(outScans, null, 0).replace(/\],"/g, '],\n"') + '\n')
console.log(`\n${results.length}/${cases.length} cases captured → ${path.relative(REPO, casesFile)}`)
if (problems.length) {
  console.log('\nproblems:')
  for (const p of problems) console.log(`  ${p}`)
}
process.exit(problems.length ? 1 : 0)
