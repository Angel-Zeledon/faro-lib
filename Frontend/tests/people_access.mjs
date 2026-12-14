/**
 * People and access, driven like a user and checked in the database.
 *
 * Screens: /usuarios, /mi-cuenta (profile, password, currency, timezone,
 * planning), /automatizacion (API keys tab) + /api (key usage), /configuracion,
 * /actividad, /organizacion — and every main screen walked as a viewer.
 *
 * One brand-new company per run (lib/e2e_db.py make-tenant), three people
 * invited from the screen (one per role), the invitations accepted, a viewer
 * walking the app, a role taken away and given back, an account deactivated
 * and reactivated, one deleted, two API keys minted, used with plain `fetch`
 * and one revoked, the company's currency and timezone changed, a profile
 * renamed and a password changed. Each step is asserted on the screen AND with
 * a direct query.
 *
 * How the codes that normally travel by e-mail are obtained. Test logins end in
 * @stockai.demo, which the e-mail transport refuses on purpose, so:
 *   - the 6-digit codes (password reset / change) are recovered from
 *     `pw_change_codes.code_hash`: the hash is HMAC-SHA256(SECRET_KEY, code), so
 *     the suite tries the million candidates (a few seconds). Read-only.
 *   - the invitation link (`/verify-email?token=…`) is a signed JWT the server
 *     never stores, so the suite signs the same claims the invitation carries
 *     (`backend/api/v1/users.py create_user_admin`) with the server's key.
 * Both need the server's SECRET_KEY: read from `backend/.env` (or
 * STOCKAI_SECRET_KEY), and checked against a real access token before use — a
 * wrong key aborts the run instead of failing in confusing places.
 *
 * Not covered, and why: custom roles (the Python API serves them since the
 * Rust API was retired; /organizacion is checked to load, section 12, not
 * exercised). The planning period can only be changed once a
 * forecast exists (the API refuses with `planning_period_unavailable`), so this
 * suite asserts the refusal and the hidden section, not a switch. Linking a
 * WhatsApp number would send a real message (Twilio is configured), so the
 * notification channels are not exercised.
 *
 * Run:   node tests/people_access.mjs          (from Frontend/)
 * Needs: the app on :5000 (SMOKE_BASE), its backend, and the LOCAL database
 *        (DATABASE_URL, default postgresql://postgres:postgres@localhost:5545/forecasting).
 * Time:  ~4-6 minutes.
 */
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import crypto from 'node:crypto'
import { fileURLToPath } from 'node:url'
import { execFile } from 'node:child_process'
import { promisify } from 'node:util'
import { BASE, createReporter, newBrowser, visit } from './lib/harness.mjs'

const execFileAsync = promisify(execFile)
const HERE = path.dirname(fileURLToPath(import.meta.url))
const REPO = path.resolve(HERE, '../..')
const DB_HELPER = path.join(HERE, 'lib', 'e2e_db.py')
const SAMPLE_CSV = path.join(REPO, 'scripts', 'sample_sales.csv')
process.env.DATABASE_URL = process.env.DATABASE_URL ||
  'postgresql://postgres:postgres@localhost:5545/forecasting'

const PYTHON = process.env.STOCKAI_PYTHON || [
  path.join(REPO, 'backend', '.venv', 'Scripts', 'python.exe'),
  path.join(REPO, 'backend', '.venv', 'bin', 'python'),
].find(p => fs.existsSync(p)) || 'python'

const SECRET = process.env.STOCKAI_SECRET_KEY || (() => {
  const env = fs.readFileSync(path.join(REPO, 'backend', '.env'), 'utf8')
  const m = env.match(/^SECRET_KEY=(.*)$/m)
  return m ? m[1].trim().replace(/^["']|["']$/g, '') : ''
})()

const { group, check, report } = createReporter()

// ── Database ─────────────────────────────────────────────────────────────────

async function py(...args) {
  const { stdout } = await execFileAsync(PYTHON, [DB_HELPER, ...args], {
    cwd: REPO, maxBuffer: 16 * 1024 * 1024,
  })
  return JSON.parse(stdout)
}
let tenantId = ''
const sql = (statement) => py('select', tenantId, statement)
const count = async (statement) => Number((await sql(statement))[0].n)
const lit = (s) => `'${String(s).replace(/'/g, "''")}'`

async function until(read, { timeout = 30000, every = 800 } = {}) {
  const deadline = Date.now() + timeout
  let value = await read()
  while (!value && Date.now() < deadline) {
    await new Promise(r => setTimeout(r, every))
    value = await read()
  }
  return value
}
async function settlesTo(statement, want, timeout = 30000) {
  let last = -1
  await until(async () => (last = await count(statement)) === want, { timeout })
  return last
}
const userRow = async (email) => (await sql(
  `SELECT id, role, status, email_verified, full_name, last_login_at, password_changed_at,
          sessions_invalid_before
     FROM users WHERE tenant_id = %(t)s AND email = ${lit(email)}`))[0] || null
const actions = (action, extra = '') => count(
  `SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s AND action = ${lit(action)} ${extra}`)

// ── HTTP (the API a person's browser or an integration calls) ────────────────

async function rawCall(auth, method, p, body) {
  const r = await fetch(`${BASE}/api${p}`, {
    method,
    headers: { 'Content-Type': 'application/json', ...(auth ? { Authorization: `Bearer ${auth}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  let json = null
  try { json = await r.json() } catch { /* empty body */ }
  return { status: r.status, body: json }
}

// The ADMIN's token is plumbing, not the subject: it is renewed (through the
// refresh token, as the app does) when it expires mid-run, and the call is
// retried once. The analyst's and viewer's tokens are never touched here —
// what happens to THEIR sessions is exactly what the role and deactivation
// checks assert.
const RETIRED_ADMIN_TOKENS = new Set()
async function call(auth, method, p, body) {
  const res = await rawCall(auth, method, p, body)
  let a = null
  try { a = admin } catch { /* before the admin exists (temporal dead zone) */ }
  const isAdmin = auth && a && (auth === a.token || RETIRED_ADMIN_TOKENS.has(auth))
  if (res.status === 401 && isAdmin && JSON.stringify(res.body || {}).includes('expired')) {
    const renewed = await rawCall(null, 'POST', '/auth/refresh', { refresh_token: admin.refresh })
    if (renewed.status === 200) {
      RETIRED_ADMIN_TOKENS.add(admin.token)
      admin.token = renewed.body.data.access_token
      admin.refresh = renewed.body.data.refresh_token || admin.refresh
      return rawCall(admin.token, method, p, body)
    }
  }
  return res
}
const apiLogin = (email, password) => call(null, 'POST', '/auth/login', { email, password })
const codeOf = (res) => res?.body?.error_code || res?.body?.error?.code || res?.body?.detail?.error_code || ''

// ── Secrets that normally arrive by e-mail ───────────────────────────────────

function signed(payload) {
  const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url')
  const head = b64({ alg: 'HS256', typ: 'JWT' })
  const body = b64(payload)
  return `${head}.${body}.${crypto.createHmac('sha256', SECRET).update(`${head}.${body}`).digest('base64url')}`
}
function signatureMatches(jwt) {
  const [h, p, s] = String(jwt).split('.')
  return crypto.createHmac('sha256', SECRET).update(`${h}.${p}`).digest('base64url') === s
}
/** The link the invitation e-mail carries (users.py create_user_admin). */
const invitationLink = (userId) => `${BASE}/verify-email?token=` + signed({
  sub: userId, tenant_id: tenantId, purpose: 'email_verify',
  exp: Math.floor(Date.now() / 1000) + 3600, jti: crypto.randomBytes(8).toString('hex'),
})
/** The newest unused code of `purpose` for a person, recovered from its hash. */
async function mailedCode(userId, purpose) {
  const rows = await sql(`SELECT code_hash FROM pw_change_codes
                           WHERE tenant_id = %(t)s AND user_id = ${lit(userId)}
                             AND purpose = ${lit(purpose)} AND used = FALSE
                           ORDER BY created_at DESC LIMIT 1`)
  if (!rows.length) throw new Error(`no unused ${purpose} code stored for ${userId}`)
  for (let i = 0; i < 1e6; i++) {
    const c = String(i).padStart(6, '0')
    if (crypto.createHmac('sha256', SECRET).update(c).digest('hex') === rows[0].code_hash) return c
  }
  throw new Error('stored code hash matches no 6-digit code (wrong SECRET_KEY?)')
}

// ── Browser ──────────────────────────────────────────────────────────────────

const TOURS = ['analyst-v3', 'config-v2', 'data-v2', 'hoy-v4', 'inventory-setup-v2', 'inventory-sync-v1',
  'inventory-v5', 'pedidos-v2', 'quickStart-v4', 'roi-v2', 'scenarios-v4', 'sessions-v2', 'settings-v3',
  'skus-v3', 'suppliers-v2', 'users-v3']

const { browser, ctx, page } = await newBrowser({ width: 1440, height: 900 })
const pageErrors = []
const serverErrors = []
async function prepare(context, p, who) {
  await context.addInitScript((tours) => {
    localStorage.setItem('fp_tours_seen', JSON.stringify(tours))
    localStorage.setItem('stockai_storage_notice',
      JSON.stringify({ version: 99, seenAt: new Date().toISOString(), granted: [] }))
    localStorage.setItem('theme', 'light')
    localStorage.setItem('lang', 'es')
  }, TOURS)
  p.on('pageerror', e => pageErrors.push(`${who}: ${String(e).slice(0, 160)}`))
  p.on('response', r => {
    if (r.status() >= 500) serverErrors.push(`${who} ${r.status()} ${r.request().method()} ${r.url().replace(BASE, '')}`)
  })
}
await prepare(ctx, page, 'admin')
async function newPerson(who) {
  const c = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const p = await c.newPage()
  await prepare(c, p, who)
  return { c, p }
}

/** Put a session obtained from POST /auth/login where the app keeps it. */
async function signInWith(p, data) {
  await p.goto(`${BASE}/login`, { waitUntil: 'domcontentloaded', timeout: 180000 })
  await p.evaluate((d) => {
    localStorage.setItem('fp_access_token', d.access_token)
    if (d.refresh_token) sessionStorage.setItem('fp_refresh_token', d.refresh_token)
    localStorage.setItem('fp_user', JSON.stringify(d.user))
  }, data)
}
const sessionOf = (p) => p.evaluate(() => ({
  access: localStorage.getItem('fp_access_token'), refresh: sessionStorage.getItem('fp_refresh_token'),
}))
async function appears(loc, timeout = 20000) {
  return loc.first().waitFor({ state: 'visible', timeout }).then(() => true).catch(() => false)
}
const text = (p) => p.evaluate(() => document.querySelector('.page-content')?.innerText || document.body.innerText || '')
const bodyText = (p) => p.evaluate(() => document.body.innerText || '')
async function settleForm(p) {
  // `next dev` attaches handlers after hydration; a click before that submits
  // the native form (see critical_flows.mjs). Wait for the network to go quiet.
  await p.waitForLoadState('networkidle', { timeout: 30000 }).catch(() => {})
  await p.waitForTimeout(1200)
}

/** The grid row of /usuarios that holds this e-mail (the deepest div with it and an Edit button). */
const usersRow = (p, email) => p.locator('div')
  .filter({ has: p.getByText(email, { exact: true }) })
  .filter({ has: p.getByRole('button', { name: 'Editar', exact: true }) })
  .last()

/** Run one part of the walk; an exception is a recorded FAIL, never a silent skip. */
async function part(name, fn) {
  group(name)
  try { await fn() } catch (err) {
    check(false, `the step aborted: ${String(err?.message || err).split('\n')[0]}`)
    const shot = path.join(os.tmpdir(), `people_access_${name.replace(/\W+/g, '_')}.png`)
    await page.screenshot({ path: shot, fullPage: true }).catch(() => {})
    console.log(`  (admin screenshot: ${shot})`)
  }
}

// ── The company and the people ───────────────────────────────────────────────

const STAMP = Date.now()
const ADMIN_EMAIL = `pa-admin-${STAMP}@stockai.demo`
const PEOPLE = {
  analyst: { email: `pa-analyst-${STAMP}@stockai.demo`, name: 'Ana Torres', role: 'analyst', label: 'Analista' },
  viewer:  { email: `pa-viewer-${STAMP}@stockai.demo`,  name: 'Vera Mora',  role: 'viewer',  label: 'Solo lectura' },
  admin2:  { email: `pa-admin2-${STAMP}@stockai.demo`,  name: 'Adán Rojas', role: 'admin',   label: 'Administrador' },
}
const ANALYST_PW = `Analista-${STAMP}-Pw!`
const VIEWER_PW = `Lectura-${STAMP}-Pw!`
const ADMIN_NEW_PW = `Admin-Nuevo-${STAMP}-Pw!`
const NEW_ADMIN_NAME = `Adriana Solís ${STAMP % 10000}`
const READ_KEY_NAME = `E2E lectura ${STAMP}`
const WRITE_KEY_NAME = `E2E escritura ${STAMP}`
const API_SUPPLIER = `Proveedor vía API ${STAMP}`

let admin = null           // { email, password, token, refresh }
const tokens = {}          // per invited person: { access, refresh }
const keys = {}            // raw API keys as shown once on screen

let exitCode = 1
try {
  const account = await py('make-tenant', `E2E Personas ${STAMP}`, ADMIN_EMAIL)
  tenantId = account.tenant_id
  console.log(`(company ${tenantId}, admin ${ADMIN_EMAIL})`)
  const login = await apiLogin(ADMIN_EMAIL, account.password)
  if (login.status !== 200) throw new Error(`admin login answered ${login.status}`)
  admin = { email: ADMIN_EMAIL, password: account.password, token: login.body.data.access_token,
            refresh: login.body.data.refresh_token }
  if (!SECRET || !signatureMatches(admin.token)) {
    throw new Error('the SECRET_KEY read from backend/.env does not sign this server\'s tokens; ' +
                    'set STOCKAI_SECRET_KEY to the running backend\'s key')
  }
  await signInWith(page, login.body.data)
  // Something for the screens to show: one supplier, one approval rule (money).
  const seeded = await call(admin.token, 'POST', '/inventory/suppliers', { name: 'Proveedor Alfa', lead_time_days: 7 })
  // A rule needs an approver first (po_approval_no_approver otherwise).
  const approver = await call(admin.token, 'PUT', `/inventory/po-approval/approvers/${login.body.data.user.id}`,
                              { can_approve: true })
  const rule = await call(admin.token, 'POST', '/inventory/po-approval/rules', { threshold: 500000 })
  if (seeded.status >= 300 || approver.status >= 300 || rule.status >= 300) {
    throw new Error(`seeding answered ${seeded.status}/${approver.status}/${rule.status}`)
  }
} catch (err) {
  check(false, `setup aborted: ${String(err?.message || err).split('\n')[0]}`)
  report()
  await browser.close()
  process.exit(1)
}

// ── 1. Invite one person per role from /usuarios ─────────────────────────────

await part('invite', async () => {
  await visit(page, '/usuarios')
  check(await appears(page.getByText('Invita a quien compra contigo')),
        'alone in the company, /usuarios offers "Invita a quien compra contigo"')
  check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s`) === 1,
        'DB: the company starts with exactly one user (its admin)')

  for (const person of Object.values(PEOPLE)) {
    await page.getByRole('button', { name: 'Crear usuario', exact: true }).first().click()
    await page.locator('#user-full-name').fill(person.name)
    await page.locator('#user-email').fill(person.email)
    await page.locator('#user-role').selectOption(person.role)
    const [resp] = await Promise.all([
      page.waitForResponse(r => r.url().endsWith('/api/users') && r.request().method() === 'POST', { timeout: 30000 }),
      page.locator('form button[type="submit"]').click(),
    ])
    const payload = await resp.json().catch(() => ({}))
    person.id = payload?.data?.user?.id
    check(resp.status() === 201, `inviting ${person.label} answers 201`, String(resp.status()))
    const row = usersRow(page, person.email)
    check(await appears(row, 20000), `the list shows ${person.email}`)
    const rowText = await row.innerText().catch(() => '')
    check(rowText.includes(person.name) && rowText.includes(person.label) && rowText.includes('Pendiente'),
          `the row reads "${person.name}", "${person.label}", "Pendiente"`, rowText.replace(/\s+/g, ' '))
    const db = await userRow(person.email)
    check(db && db.id === person.id && db.role === person.role && db.status === 'pending_confirmation' &&
          db.email_verified === false && db.full_name === person.name,
          `DB: ${person.role} stored as pending, unverified, named "${person.name}"`, JSON.stringify(db))
    // The invitation could not leave (the transport refuses @stockai.demo). The
    // API says so; the admin must be told, or they wait on a mail that never went.
    if (payload?.data?.email_sent === false) {
      const said = /no (se )?(pudo|pudimos) enviar|no se envi|no (lleg|sali)|correo.{0,40}(fall|no )/i.test(await bodyText(page))
      check(said, `the screen says the invitation e-mail to ${person.label} was NOT sent (API: email_sent=false, ` +
                  `email_error=${payload.data.email_error})`)
    } else {
      check(false, 'the API reported the invitation as e-mailed to an @stockai.demo address, which the transport refuses',
            JSON.stringify(payload?.data ?? {}).slice(0, 200))
    }
  }

  check(await appears(page.getByText('4 usuarios en este espacio de trabajo')), 'the header counts "4 usuarios"')
  check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s`) === 4, 'DB: 4 users in the company')
  for (const person of Object.values(PEOPLE)) {
    check(await actions('account.user_invited',
      `AND resource = ${lit(person.id)} AND context->>'email' = ${lit(person.email)} AND context->>'role' = ${lit(person.role)}`) === 1,
      `DB: one "account.user_invited" event for ${person.email} as ${person.role}`)
  }

  // The same address twice is refused, on screen and in the database.
  await page.getByRole('button', { name: 'Crear usuario', exact: true }).first().click()
  await page.locator('#user-email').fill(PEOPLE.analyst.email)
  await page.locator('form button[type="submit"]').click()
  check(await appears(page.getByText('Ese correo ya tiene una cuenta')),
        'inviting an address twice shows "Ese correo ya tiene una cuenta"')
  check(await count(`SELECT count(*) AS n FROM users WHERE email = ${lit(PEOPLE.analyst.email)}`) === 1,
        'DB: still one account with that address')
  await page.getByRole('button', { name: 'Cancelar', exact: true }).click()

  // Your own row: no status menu, no delete; and the API refuses it too.
  const self = usersRow(page, ADMIN_EMAIL)
  check(await self.getByRole('button', { name: 'Cambiar estado' }).count() === 0 &&
        await self.getByRole('button', { name: 'Eliminar', exact: true }).count() === 0,
        'your own row offers neither "Cambiar estado" nor "Eliminar"')
  const me = await userRow(ADMIN_EMAIL)
  const own = await call(admin.token, 'PATCH', `/users/${me.id}/status`, { status: 'inactive' })
  check(own.status === 400 && (await userRow(ADMIN_EMAIL)).status === 'active',
        'API: deactivating yourself is refused (400) and you stay active', `${own.status} ${codeOf(own)}`)
})

// ── 2. The invited people accept ─────────────────────────────────────────────

const analyst = await newPerson('analyst')
await part('analyst accepts the invitation on screen', async () => {
  const pa = analyst.p
  const who = PEOPLE.analyst
  await pa.goto(invitationLink(who.id), { waitUntil: 'domcontentloaded', timeout: 180000 })
  check(await appears(pa.getByText('¡Correo verificado!'), 60000), 'the invitation link shows "¡Correo verificado!"')
  const db = await until(async () => { const r = await userRow(who.email); return r?.status === 'active' ? r : null })
  check(db && db.email_verified === true, 'DB: the account is now active and verified', JSON.stringify(db))
  // The invitation never let this person choose a password (a random one was
  // set and never shown), yet this screen only says "Ya puedes iniciar sesión".
  check(await pa.locator('a[href*="forgot-password"], a[href*="reset-password"], input[type="password"]').count() > 0,
        'the accepted invitation offers a way to choose a password (link or field)')

  // The only way in: "forgot password" from the login screen.
  await pa.getByRole('link', { name: 'Iniciar sesión' }).click()
  await pa.waitForSelector('#login-email', { timeout: 60000 })
  await settleForm(pa)
  await pa.locator('a[href*="forgot-password"]').first().click()
  await pa.waitForSelector('#forgot-email', { timeout: 60000 })
  await settleForm(pa)
  await pa.fill('#forgot-email', who.email)
  await pa.click('button[type="submit"]')
  await pa.waitForSelector('input[name="reset-code-1"]', { timeout: 30000 })
  const code = await mailedCode(who.id, 'reset')
  for (let i = 0; i < 6; i++) await pa.fill(`input[name="reset-code-${i + 1}"]`, code[i])
  await pa.click('button[type="submit"]')
  await pa.waitForSelector('#forgot-new-password', { timeout: 30000 })
  await pa.fill('#forgot-new-password', ANALYST_PW)
  await pa.fill('#forgot-confirm-password', ANALYST_PW)
  await pa.click('button[type="submit"]')
  check(await appears(pa.getByText('¡Contraseña actualizada!'), 30000), 'the reset ends on "¡Contraseña actualizada!"')
  check(await count(`SELECT count(*) AS n FROM pw_change_codes WHERE tenant_id = %(t)s AND user_id = ${lit(who.id)}
                       AND purpose = 'reset' AND used = TRUE`) === 1, 'DB: the reset code was spent')
  check(Boolean((await userRow(who.email)).password_changed_at), 'DB: password_changed_at is set')

  await pa.waitForURL('**/login', { timeout: 30000 })
  await pa.waitForSelector('#login-email', { timeout: 60000 })
  await settleForm(pa)
  await pa.fill('#login-email', who.email)
  await pa.fill('#login-password', ANALYST_PW)
  await pa.click('button[type="submit"]')
  await pa.waitForURL('**/compras', { timeout: 60000 }).catch(() => {})
  check(pa.url().includes('/compras'), 'the analyst signs in with the chosen password and lands on /compras', pa.url())
  check(Boolean((await userRow(who.email)).last_login_at), 'DB: last_login_at is recorded')
  Object.assign(tokens, { analyst: await sessionOf(pa) })
  check(Boolean(tokens.analyst.access && tokens.analyst.refresh), 'the analyst holds a session')
})

const viewer = await newPerson('viewer')
await part('viewer accepts (password first, link second)', async () => {
  const who = PEOPLE.viewer
  // Recovering the password does not activate a pending invitation...
  await call(null, 'POST', '/auth/forgot-password', { email: who.email })
  const code = await mailedCode(who.id, 'reset')
  const verified = await call(null, 'POST', '/auth/forgot-password/verify', { email: who.email, code })
  const reset = await call(null, 'POST', '/auth/reset-password',
    { token: verified.body?.data?.reset_token, new_password: VIEWER_PW })
  check(verified.status === 200 && reset.status === 200, 'the reset-password API flow completes', `${verified.status}/${reset.status}`)
  const early = await apiLogin(who.email, VIEWER_PW)
  check(early.status === 403 && codeOf(early) === 'account_pending_confirmation',
        'signing in before opening the invitation is refused (403 account_pending_confirmation)',
        `${early.status} ${codeOf(early)}`)
  check((await userRow(who.email)).status === 'pending_confirmation', 'DB: still pending')
  // ...the invitation link does.
  await viewer.p.goto(invitationLink(who.id), { waitUntil: 'domcontentloaded', timeout: 180000 })
  check(await appears(viewer.p.getByText('Tu cuenta quedó activa'), 60000), 'the link says "Tu cuenta quedó activa"')
  check((await userRow(who.email)).status === 'active', 'DB: active after the link')
  const ok = await apiLogin(who.email, VIEWER_PW)
  check(ok.status === 200 && ok.body.data.user.role === 'viewer', 'the viewer signs in as "viewer"', String(ok.status))
  tokens.viewer = { access: ok.body.data.access_token, refresh: ok.body.data.refresh_token }
  await signInWith(viewer.p, ok.body.data)
})

// ── 3. A viewer walks the app ────────────────────────────────────────────────

await part('viewer walk', async () => {
  const pv = viewer.p
  const vt = tokens.viewer?.access
  if (!vt) throw new Error('no viewer session (previous part failed)')
  const errorsBefore = serverErrors.length + pageErrors.length

  for (const route of ['/compras', '/pedidos', '/inventario', '/pronosticos', '/archivos']) {
    await visit(pv, route)
    check(!pv.url().includes('/login'), `a viewer can open ${route}`, pv.url())
  }

  await visit(pv, '/usuarios')
  check(await appears(pv.getByText('No tienes permiso para ver esta página.')), '/usuarios tells a viewer "No tienes permiso"')
  check(await pv.getByRole('button', { name: 'Crear usuario' }).count() === 0, '/usuarios offers a viewer no "Crear usuario"')

  await visit(pv, '/proveedores')
  check(await appears(pv.getByText('Proveedor Alfa')), '/proveedores lists "Proveedor Alfa" to a viewer')
  check(await pv.getByRole('button', { name: /Importar proveedores/ }).count() === 0,
        '/proveedores offers a viewer no "Importar proveedores"')
  await visit(page, '/proveedores')
  check(await page.getByRole('button', { name: /Importar proveedores/ }).count() > 0,
        '(control) the admin does see "Importar proveedores" there')

  await visit(pv, '/configuracion')
  check(await pv.locator('.page-content a[href="/usuarios"]').count() === 0, '/configuracion has no "Usuarios" row for a viewer')
  await visit(page, '/configuracion')
  check(await page.locator('.page-content a[href="/usuarios"]').count() === 1, '(control) the admin\'s /configuracion has it')

  await visit(pv, '/mi-cuenta')
  check(await appears(pv.getByText('Solo un administrador de tu empresa puede cambiar la moneda.')) &&
        await pv.locator('select[aria-label="Moneda"]').count() === 0,
        '/mi-cuenta: the viewer reads the currency, with no selector')
  check(await appears(pv.getByText('Solo un administrador puede cambiar la zona horaria.')) &&
        await pv.locator('select[aria-label="Zona horaria"]').count() === 0,
        '/mi-cuenta: the viewer reads the timezone, with no selector')

  await visit(pv, '/actividad')
  check(await pv.getByRole('tab', { name: 'Auditoría' }).count() === 0, '/actividad has no "Auditoría" tab for a viewer')

  await visit(pv, '/api')
  check(await appears(pv.getByText('El consumo de la API lo ve un administrador de la cuenta.')),
        '/api tells a viewer that usage is for an administrator')

  // /ventas no longer offers a viewer an upload the server would refuse
  // (fix/e2e-viewer, 2026-11-10): it says who can load sales, shows no drop
  // zone, and the server still refuses the upload if it is attempted directly.
  const datasetsBefore = await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`)
  await visit(pv, '/ventas')
  check(await appears(pv.getByText('Cargar ventas es para analistas y administradores')),
        '/ventas tells a viewer that loading sales is for analysts and administrators')
  check(await pv.getByText('Arrastra tu archivo aquí').count() === 0 &&
        await pv.locator('input[type="file"]').count() === 0,
        '/ventas offers a viewer no drop zone and no file input')
  const direct = await pv.evaluate(async () => {
    const fd = new FormData()
    fd.append('file', new Blob(['date,sku,sales\n2026-01-01,A,1\n'], { type: 'text/csv' }), 'x.csv')
    const r = await fetch('/api/datasets', {
      method: 'POST', body: fd,
      headers: { Authorization: `Bearer ${localStorage.getItem('fp_access_token')}` },
    })
    return r.status
  })
  check(direct === 403, 'a viewer\'s direct sales upload is refused by the server (403)', String(direct))
  check(await count(`SELECT count(*) AS n FROM datasets WHERE tenant_id = %(t)s`) === datasetsBefore,
        'DB: no dataset was written')

  // A refused key says why and writes nothing.
  await visit(pv, '/automatizacion')
  await pv.getByRole('tab', { name: 'API Keys' }).click()
  await pv.getByRole('button', { name: 'Generar key' }).click()
  await pv.getByPlaceholder("Nombre de la key (ej. 'Integración ERP')").fill('Llave de un lector')
  const [mint] = await Promise.all([
    pv.waitForResponse(r => r.url().endsWith('/api/api-keys') && r.request().method() === 'POST', { timeout: 30000 }),
    pv.getByRole('button', { name: 'Crear', exact: true }).click(),
  ])
  check(mint.status() === 403, 'a viewer\'s "Generar key" is refused by the server (403)', String(mint.status()))
  check(await appears(pv.getByText('Tu rol no puede hacer esto.')), 'the keys tab says "Tu rol no puede hacer esto."')
  check(await count(`SELECT count(*) AS n FROM api_keys WHERE tenant_id = %(t)s`) === 0, 'DB: no API key exists')

  // Forced calls with the viewer's own token: 403 and nothing moves.
  const usersN = await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s`)
  const supN = await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`)
  const settingsBefore = JSON.stringify((await sql(`SELECT settings FROM tenants WHERE id = %(t)s`))[0].settings)
  const forced = [
    ['POST', '/users', { email: `pa-intruder-${STAMP}@stockai.demo`, role: 'admin' }],
    ['PATCH', `/users/${PEOPLE.analyst.id}/status`, { status: 'inactive' }],
    ['PATCH', `/users/${PEOPLE.analyst.id}`, { role: 'admin' }],
    ['POST', '/api-keys', { name: 'forced', scope: 'write' }],
    ['PATCH', '/tenant/currency', { code: 'USD' }],
    ['PATCH', '/tenant/timezone', { timezone: 'UTC' }],
    ['PUT', '/planning', { period: 'weekly', horizon: 4 }],
    ['POST', '/inventory/suppliers', { name: 'Escrito por un lector' }],
  ]
  for (const [m, p, b] of forced) {
    const r = await call(vt, m, p, b)
    check(r.status === 403, `API: viewer ${m} ${p} -> 403`, `${r.status} ${codeOf(r)}`)
  }
  check(await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s`) === usersN &&
        (await userRow(PEOPLE.analyst.email)).status === 'active' &&
        (await userRow(PEOPLE.analyst.email)).role === 'analyst',
        'DB: users unchanged (count, the analyst still active and analyst)')
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`) === supN &&
        await count(`SELECT count(*) AS n FROM api_keys WHERE tenant_id = %(t)s`) === 0,
        'DB: no supplier and no key written')
  check(JSON.stringify((await sql(`SELECT settings FROM tenants WHERE id = %(t)s`))[0].settings) === settingsBefore,
        'DB: the company settings are byte-for-byte unchanged')
  check(serverErrors.length + pageErrors.length === errorsBefore, 'no 5xx and no page error during the viewer walk',
        [...serverErrors, ...pageErrors].slice(-3).join(' | '))
})

// ── 4. A role taken away and given back ──────────────────────────────────────

await part('role change', async () => {
  const who = PEOPLE.analyst
  const at = tokens.analyst?.access
  if (!at) throw new Error('no analyst session (previous part failed)')
  const wrote = await call(at, 'POST', '/inventory/suppliers', { name: `Proveedor del analista ${STAMP}` })
  check(wrote.status < 300 && await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s
                                            AND name = ${lit(`Proveedor del analista ${STAMP}`)}`) === 1,
        '(control) as analyst, a supplier write succeeds and lands in the DB', String(wrote.status))

  await visit(page, '/usuarios')
  const row = usersRow(page, who.email)
  await row.getByRole('button', { name: 'Editar', exact: true }).click()
  await page.locator('#user-role').selectOption('viewer')
  await page.getByRole('button', { name: 'Guardar cambios', exact: true }).click()
  check(await appears(usersRow(page, who.email).getByText('Solo lectura', { exact: true })),
        'the row now reads "Solo lectura"')
  check((await userRow(who.email)).role === 'viewer', 'DB: role = viewer')
  check(await actions('account.user_role_changed', `AND resource = ${lit(who.id)} AND context->>'role' = 'viewer'
                        AND context->>'previous_role' = 'analyst'`) === 1,
        'DB: one "account.user_role_changed" event analyst -> viewer')

  // The person's session opened as analyst must not keep writing.
  const staleName = `Escrito tras perder el rol ${STAMP}`
  const stale = await call(at, 'POST', '/inventory/suppliers', { name: staleName })
  check(stale.status === 403, 'API: the session opened as analyst can no longer write after the demotion (403)',
        `${stale.status}`)
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND name = ${lit(staleName)}`) === 0,
        'DB: nothing written by the demoted session')
  const renewed = await call(null, 'POST', '/auth/refresh', { refresh_token: tokens.analyst.refresh })
  const nt = renewed.body?.data?.access_token
  const fresh = await call(nt, 'POST', '/inventory/suppliers', { name: `${staleName} (renovada)` })
  check(renewed.status === 200 && fresh.status === 403, 'API: a renewed session carries the new role (write -> 403)',
        `${renewed.status}/${fresh.status}`)
  tokens.analyst.access = nt || at

  await usersRow(page, who.email).getByRole('button', { name: 'Editar', exact: true }).click()
  await page.locator('#user-role').selectOption('analyst')
  await page.getByRole('button', { name: 'Guardar cambios', exact: true }).click()
  check(await appears(usersRow(page, who.email).getByText('Analista', { exact: true })), 'the row reads "Analista" again')
  check((await userRow(who.email)).role === 'analyst', 'DB: role = analyst again')
  check(await actions('account.user_role_changed', `AND resource = ${lit(who.id)}`) === 2,
        'DB: two role-change events for this person')
  const again = await call(null, 'POST', '/auth/refresh', { refresh_token: tokens.analyst.refresh })
  tokens.analyst.access = again.body?.data?.access_token || tokens.analyst.access
})

// ── 5. Deactivate, then reactivate ───────────────────────────────────────────

await part('deactivate and reactivate', async () => {
  const who = PEOPLE.analyst
  const at = tokens.analyst?.access
  if (!at) throw new Error('no analyst session (previous part failed)')
  check((await call(at, 'GET', '/users/me')).status === 200, '(control) the analyst session answers before deactivation')

  await visit(page, '/usuarios')
  await usersRow(page, who.email).getByRole('button', { name: 'Cambiar estado' }).click()
  await usersRow(page, who.email).getByRole('button', { name: 'Inactivo', exact: true }).click()
  check(await appears(usersRow(page, who.email).getByText('Inactivo', { exact: true })), 'the row reads "Inactivo"')
  check((await userRow(who.email)).status === 'inactive', 'DB: status = inactive')
  check(await count(`SELECT count(*) AS n FROM refresh_tokens WHERE user_id = ${lit(who.id)}`) === 0,
        'DB: the person has no refresh token left')
  check(await actions('account.user_deactivated', `AND resource = ${lit(who.id)} AND context->>'email' = ${lit(who.email)}`) === 1,
        'DB: one "account.user_deactivated" event for this person')

  const live = await call(at, 'GET', '/users/me')
  check(live.status === 401 || live.status === 403, 'API: the deactivated person\'s open session is cut (401/403)',
        String(live.status))
  const liveWriteName = `Escrito por una cuenta inactiva ${STAMP}`
  const liveWrite = await call(at, 'POST', '/inventory/suppliers', { name: liveWriteName })
  check(liveWrite.status === 401 || liveWrite.status === 403, 'API: the deactivated person\'s open session cannot write',
        String(liveWrite.status))
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND name = ${lit(liveWriteName)}`) === 0,
        'DB: nothing written by the deactivated account')
  const renew = await call(null, 'POST', '/auth/refresh', { refresh_token: tokens.analyst.refresh })
  check(renew.status === 401, 'API: the session cannot be renewed (401)', String(renew.status))
  const blocked = await apiLogin(who.email, ANALYST_PW)
  check(blocked.status === 403, 'API: signing in while inactive is refused (403)', `${blocked.status} ${codeOf(blocked)}`)

  await usersRow(page, who.email).getByRole('button', { name: 'Cambiar estado' }).click()
  await usersRow(page, who.email).getByRole('button', { name: 'Activo', exact: true }).click()
  check(await appears(usersRow(page, who.email).getByText('Activo', { exact: true })), 'the row reads "Activo" again')
  check((await userRow(who.email)).status === 'active', 'DB: status = active')
  const back = await apiLogin(who.email, ANALYST_PW)
  check(back.status === 200, 'API: the reactivated person signs in again', String(back.status))
  if (back.status === 200) tokens.analyst = { access: back.body.data.access_token, refresh: back.body.data.refresh_token }
  // "Who gave that account its access back, and when" must have an answer.
  check(await count(`SELECT count(*) AS n FROM activity_logs WHERE tenant_id = %(t)s
                       AND (resource = ${lit(who.id)} OR position(${lit(who.email)} in context::text) > 0)
                       AND action NOT IN ('account.user_invited', 'account.user_role_changed', 'account.user_deactivated')`) >= 1,
        'DB: the reactivation left a trace in the activity/audit log')
})

// ── 6. Delete a person ───────────────────────────────────────────────────────

await part('delete', async () => {
  const who = PEOPLE.admin2
  await visit(page, '/usuarios')
  await usersRow(page, who.email).getByRole('button', { name: 'Eliminar', exact: true }).click()
  check(await appears(page.getByText('¿Eliminar usuario?')), 'the delete dialog asks "¿Eliminar usuario?"')
  await page.getByRole('button', { name: 'Eliminar usuario', exact: true }).click()
  check(await page.getByText(who.email, { exact: true }).waitFor({ state: 'detached', timeout: 20000 })
    .then(() => true).catch(() => false), `${who.email} is gone from the list`)
  check(await appears(page.getByText('3 usuarios en este espacio de trabajo')), 'the header counts "3 usuarios"')
  check(await userRow(who.email) === null, 'DB: the account row is gone')
  check(await actions('account.user_deactivated', `AND resource = ${lit(who.id)} AND context->>'email' = ${lit(who.email)}`) === 1,
        'DB: the deletion is recorded as "account.user_deactivated" with the address')
  const asAnalyst = await call(tokens.analyst?.access, 'POST', '/users', { email: `pa-x-${STAMP}@stockai.demo`, role: 'viewer' })
  check(asAnalyst.status === 403 && await count(`SELECT count(*) AS n FROM users WHERE tenant_id = %(t)s`) === 3,
        'API: an analyst cannot invite (403) and the count stays 3', String(asAnalyst.status))
})

// ── 7. API keys: mint, use, revoke ───────────────────────────────────────────

await part('api keys', async () => {
  await visit(page, '/automatizacion')
  await page.getByRole('tab', { name: 'API Keys' }).click()
  check(await appears(page.getByText('Aún no tienes API keys.')), 'the keys tab starts with "Aún no tienes API keys."')

  async function mint(name, scope) {
    // "Generar key" toggles the form, which stays open after a key is minted.
    const nameInput = page.getByPlaceholder("Nombre de la key (ej. 'Integración ERP')")
    if (!(await nameInput.isVisible().catch(() => false))) await page.getByRole('button', { name: 'Generar key' }).click()
    await nameInput.fill(name)
    await page.locator('select[name="api_key_scope"]').selectOption(scope)
    await page.getByRole('button', { name: 'Crear', exact: true }).click()
    const banner = page.getByText('Key generada — cópiala ahora. No se volverá a mostrar.')
    check(await appears(banner), `minting "${name}" shows "Key generada — cópiala ahora"`)
    const shown = await until(async () => {
      const v = await page.locator('input[readonly]').first().inputValue().catch(() => '')
      return v.startsWith('sk_live_') && !Object.values(keys).includes(v) ? v : ''
    }, { timeout: 15000 })
    check(/^sk_live_[A-Za-z0-9_-]{20,}$/.test(shown), `the banner holds an sk_live_ key for "${name}"`)
    return shown
  }
  keys.read = await mint(READ_KEY_NAME, 'read')
  keys.write = await mint(WRITE_KEY_NAME, 'write')

  const rows = await sql(`SELECT name, role, scope, last4, key_hash FROM api_keys WHERE tenant_id = %(t)s ORDER BY name`)
  const r = rows.find(k => k.name === READ_KEY_NAME)
  const w = rows.find(k => k.name === WRITE_KEY_NAME)
  check(rows.length === 2, 'DB: exactly 2 keys', String(rows.length))
  check(r && r.role === 'viewer' && r.scope === 'read' && r.last4 === keys.read.slice(-4),
        'DB: the read key is viewer / read with the right last4', JSON.stringify({ ...r, key_hash: undefined }))
  check(w && w.role === 'analyst' && w.scope === 'write' && w.last4 === keys.write.slice(-4),
        'DB: the write key is analyst / write with the right last4', JSON.stringify({ ...w, key_hash: undefined }))
  check(rows.every(k => k.key_hash && k.key_hash !== keys.read && k.key_hash !== keys.write &&
                        !k.key_hash.includes(keys.read.slice(8)) && !k.key_hash.includes(keys.write.slice(8))),
        'DB: only hashes are stored, never the keys')
  const listed = await bodyText(page)
  check(listed.includes(`…${keys.read.slice(-4)}`) && listed.includes(`…${keys.write.slice(-4)}`) &&
        listed.includes('Lectura y escritura'),
        'the table lists both keys by their last four characters, the write one as "Lectura y escritura"')

  // Shown once: after a reload neither the screen nor the API carries them.
  await visit(page, '/automatizacion')
  await page.getByRole('tab', { name: 'API Keys' }).click()
  await appears(page.getByText(READ_KEY_NAME))
  const html = await page.content()
  check(!html.includes(keys.read) && !html.includes(keys.write), 'after a reload the page no longer contains either key')
  const apiList = JSON.stringify((await call(admin.token, 'GET', '/api-keys')).body)
  check(!apiList.includes(keys.read) && !apiList.includes(keys.write) && apiList.includes(READ_KEY_NAME),
        'GET /api-keys lists the keys without the secrets')
  check(await actions('account.api_key_created', `AND context->>'key_name' IN (${lit(READ_KEY_NAME)}, ${lit(WRITE_KEY_NAME)})`) === 2,
        'DB: two "account.api_key_created" events')

  // Use them.
  const supN = await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`)
  const readGet = await call(keys.read, 'GET', '/inventory/suppliers')
  check(readGet.status === 200 && JSON.stringify(readGet.body).includes('Proveedor Alfa'),
        'read key: GET /inventory/suppliers -> 200 with "Proveedor Alfa"', String(readGet.status))
  const readPost = await call(keys.read, 'POST', '/inventory/suppliers', { name: `Escrito con llave de lectura ${STAMP}` })
  check(readPost.status === 403, 'read key: POST /inventory/suppliers -> 403', `${readPost.status} ${codeOf(readPost)}`)
  const readUsers = await call(keys.read, 'GET', '/users')
  check(readUsers.status === 403, 'read key: GET /users (not on the public surface) -> 403', String(readUsers.status))
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s`) === supN, 'DB: the read key wrote nothing')
  const writePost = await call(keys.write, 'POST', '/inventory/suppliers', { name: API_SUPPLIER, lead_time_days: 9 })
  check(writePost.status < 300, 'write key: POST /inventory/suppliers succeeds', String(writePost.status))
  check(await count(`SELECT count(*) AS n FROM suppliers WHERE tenant_id = %(t)s AND name = ${lit(API_SUPPLIER)}
                       AND lead_time_days = 9`) === 1, `DB: "${API_SUPPLIER}" exists with lead time 9`)
  const writeMint = await call(keys.write, 'POST', '/api-keys', { name: 'llave hija', scope: 'write' })
  check(writeMint.status === 403 && await count(`SELECT count(*) AS n FROM api_keys WHERE tenant_id = %(t)s`) === 2,
        'write key: cannot mint another key (403, still 2 keys)', String(writeMint.status))
  check(await count(`SELECT count(*) AS n FROM api_keys WHERE tenant_id = %(t)s AND last_used IS NOT NULL`) === 2,
        'DB: both keys have last_used set')

  // Revoke the read key from the screen.
  const keyRow = page.locator('tr', { hasText: READ_KEY_NAME })
  await keyRow.getByRole('button', { name: 'Revocar' }).click()
  check(await appears(page.getByText('¿Revocar esta API key? Las apps que la usen dejarán de funcionar.')),
        'revoking asks "¿Revocar esta API key?"')
  await page.getByRole('button', { name: 'Confirmar', exact: true }).click()
  check(await page.locator('tr', { hasText: READ_KEY_NAME }).waitFor({ state: 'detached', timeout: 20000 })
    .then(() => true).catch(() => false), 'the read key leaves the table')
  check(await count(`SELECT count(*) AS n FROM api_keys WHERE tenant_id = %(t)s AND name = ${lit(READ_KEY_NAME)}`) === 0,
        'DB: the read key row is gone')
  check(await actions('account.api_key_revoked', `AND context->>'key_name' = ${lit(READ_KEY_NAME)}`) === 1,
        'DB: one "account.api_key_revoked" event')
  const dead = await call(keys.read, 'GET', '/inventory/suppliers')
  check(dead.status === 401, 'the revoked key answers 401', String(dead.status))
  const alive = await call(keys.write, 'GET', '/inventory/suppliers')
  check(alive.status === 200 && JSON.stringify(alive.body).includes(API_SUPPLIER),
        'the write key still works and sees its own supplier', String(alive.status))

  // What /api says these keys cost: counted calls only (2 by the write key, 1 by the read one).
  const usage = await sql(`SELECT key_name, sum(calls)::int AS calls FROM api_usage_daily
                            WHERE tenant_id = %(t)s GROUP BY key_name ORDER BY key_name`)
  const byName = Object.fromEntries(usage.map(u => [u.key_name, u.calls]))
  check(byName[READ_KEY_NAME] === 1 && byName[WRITE_KEY_NAME] === 2 && usage.length === 2,
        'DB: metered calls are read=1, write=2 (refused calls are not counted)', JSON.stringify(byName))
  await visit(page, '/api')
  const usagePanel = page.locator('#api-usage')
  check(await appears(usagePanel.getByText('3 llamadas')), '/api shows "3 llamadas" this month')
  const readLine = usagePanel.locator('li', { hasText: READ_KEY_NAME })
  const writeLine = usagePanel.locator('li', { hasText: WRITE_KEY_NAME })
  const rl = (await readLine.innerText().catch(() => '')).replace(/\s+/g, ' ')
  const wl = (await writeLine.innerText().catch(() => '')).replace(/\s+/g, ' ')
  check(/revocada\s*1$/.test(rl), '/api lists the read key as "revocada" with 1 call', rl)
  check(/Lectura y escritura\s*2$/.test(wl), '/api lists the write key as "Lectura y escritura" with 2 calls', wl)
})

// ── 8. Company settings: currency, timezone, planning ────────────────────────

await part('company settings', async () => {
  await visit(page, '/aprobaciones')
  check(await appears(page.getByText(/Órdenes de ₡500[\s  .,]?000 o más/)),
        '/aprobaciones shows the rule in colones ("Órdenes de ₡500 000 o más")')

  await visit(page, '/mi-cuenta')
  const currency = page.locator('select[aria-label="Moneda"]')
  check(await currency.inputValue() === 'CRC', 'the currency starts as CRC')
  // The screen reloads itself 1.2 s after the change so every figure picks up the symbol.
  const reloaded = page.waitForEvent('load', { timeout: 30000 }).then(() => true).catch(() => false)
  await currency.selectOption('GTQ')
  check(await appears(page.getByText('Moneda actualizada.', { exact: false }), 10000),
        'the change is confirmed ("Moneda actualizada…")')
  check(await reloaded, 'the screen reloads itself after the change')
  await page.waitForSelector('.page-content', { timeout: 60000 })
  check(await appears(page.getByText('Así se ve: Q1,250,000.00')), 'after the reload the example reads "Así se ve: Q1,250,000.00"')
  check((await sql(`SELECT settings->>'currency' AS c FROM tenants WHERE id = %(t)s`))[0].c === 'GTQ',
        'DB: settings.currency = GTQ')
  await visit(page, '/aprobaciones')
  check(await appears(page.getByText('Órdenes de Q500,000.00 o más')), '/aprobaciones now reads "Órdenes de Q500,000.00 o más"')

  await visit(page, '/mi-cuenta')
  const zone = page.locator('select[aria-label="Zona horaria"]')
  check(await zone.inputValue() === 'America/Costa_Rica', 'the timezone starts as America/Costa_Rica')
  await zone.selectOption('America/Guatemala')
  check(await appears(page.getByText('Listo. Las próximas ejecuciones ya se recalcularon con la zona nueva.')),
        'the change is confirmed ("Listo. Las próximas ejecuciones…")')
  check((await sql(`SELECT settings->>'timezone' AS z FROM tenants WHERE id = %(t)s`))[0].z === 'America/Guatemala',
        'DB: settings.timezone = America/Guatemala')
  const audited = await sql(`SELECT resource, context->'before' AS b, context->'after' AS a FROM activity_logs
                              WHERE tenant_id = %(t)s AND action = 'audit.config.changed'
                                AND resource IN ('currency', 'timezone') ORDER BY resource`)
  check(JSON.stringify(audited) === JSON.stringify([
          { resource: 'currency', b: { currency: 'CRC' }, a: { currency: 'GTQ' } },
          { resource: 'timezone', b: { timezone: 'America/Costa_Rica' }, a: { timezone: 'America/Guatemala' } }]),
        'DB: audit rows CRC -> GTQ and America/Costa_Rica -> America/Guatemala', JSON.stringify(audited))
  // Another person, another screen, after their own reload.
  await visit(viewer.p, '/mi-cuenta')
  const vOk = await appears(viewer.p.getByText('GTQ', { exact: true })) &&
              await appears(viewer.p.getByText('Guatemala', { exact: true }))
  check(vOk, 'the viewer\'s /mi-cuenta shows GTQ and Guatemala',
        vOk ? '' : (await text(viewer.p)).replace(/\s+/g, ' ').slice(0, 300))
  const viaKey = await call(keys.write, 'GET', '/tenant/timezone')
  check(viaKey.body?.data?.current?.timezone === 'America/Guatemala', 'the API (write key) reads America/Guatemala')

  // Planning: no forecast yet, so there is nothing to choose and nothing changes.
  const plan = (await call(admin.token, 'GET', '/planning')).body?.data
  const periods = plan?.available_periods || []
  check(periods.length <= 1 && await page.getByText('Cada cuánto se calculan tus compras').count() === 0,
        '/mi-cuenta shows no planning choice while the data affords one grain or none', JSON.stringify(periods))
  const before = JSON.stringify((await sql(`SELECT settings->'planning' AS p FROM tenants WHERE id = %(t)s`))[0].p)
  const put = await call(admin.token, 'PUT', '/planning', { period: 'monthly', horizon: 3 })
  check(put.status === 422 && codeOf(put) === 'planning_period_unavailable',
        'API: an admin asking for a period the data lacks gets 422 planning_period_unavailable', `${put.status} ${codeOf(put)}`)
  check(JSON.stringify((await sql(`SELECT settings->'planning' AS p FROM tenants WHERE id = %(t)s`))[0].p) === before,
        'DB: settings.planning unchanged')
})

// ── 9. Profile ───────────────────────────────────────────────────────────────

await part('profile', async () => {
  await visit(page, '/mi-cuenta')
  const profile = page.locator('[data-tour="config.profile"]')
  await profile.getByRole('button', { name: 'Editar', exact: true }).click()
  await profile.locator('input').first().fill(NEW_ADMIN_NAME)
  await profile.getByRole('button', { name: 'Guardar Cambios' }).click()
  check(await appears(profile.getByText('Guardado')), 'saving the name shows "Guardado"')
  check(await appears(profile.getByText(NEW_ADMIN_NAME, { exact: true })), `the profile reads "${NEW_ADMIN_NAME}"`)
  check(await until(async () => (await userRow(ADMIN_EMAIL)).full_name === NEW_ADMIN_NAME),
        'DB: users.full_name updated')
  await visit(page, '/usuarios')
  check(await appears(usersRow(page, ADMIN_EMAIL).getByText(NEW_ADMIN_NAME)), '/usuarios shows the new name on your row')
  check(await appears(page.locator('aside, nav').getByText(NEW_ADMIN_NAME).first()), 'the sidebar footer shows the new name')
})

// ── 10. Activity feed ────────────────────────────────────────────────────────

await part('activity', async () => {
  const expected = {
    'Usuario invitado': await actions('account.user_invited'),
    'Cambio de rol': await actions('account.user_role_changed'),
    'Usuario desactivado': await actions('account.user_deactivated'),
    'Llave de API creada': await actions('account.api_key_created'),
    'Llave de API revocada': await actions('account.api_key_revoked'),
  }
  check(JSON.stringify(Object.values(expected)) === JSON.stringify([3, 2, 2, 2, 1]),
        'DB: invited 3, role changes 2, deactivations 2, keys created 2, revoked 1', JSON.stringify(expected))
  await visit(page, '/actividad')
  // The feed loads after the shell; read it once its rows are there.
  await appears(page.getByText('Llave de API revocada', { exact: true }), 60000)
  const feed = await text(page)
  for (const [title, n] of Object.entries(expected)) {
    const shown = (feed.match(new RegExp(`^${title}$`, 'gm')) || []).length
    check(shown === n, `/actividad lists "${title}" ${n} time(s)`, `shown ${shown}`)
  }
  check(feed.includes(PEOPLE.viewer.email) && feed.includes(WRITE_KEY_NAME),
        'the feed names the invited address and the key', feed.replace(/\s+/g, ' ').slice(0, 300))
  await page.getByRole('tab', { name: 'Auditoría' }).click()
  await appears(page.getByText(/GTQ/).first(), 60000)
  const audit = await text(page)
  check(/GTQ/.test(audit) && /America\/Guatemala|Guatemala/.test(audit),
        'the "Auditoría" tab shows the currency and timezone changes')
  await visit(viewer.p, '/actividad')
  await appears(viewer.p.getByText('Usuario invitado', { exact: true }), 60000)
  const vfeed = await text(viewer.p)
  check((vfeed.match(/^Usuario invitado$/gm) || []).length === 3, 'the viewer reads the same feed (3 "Usuario invitado")',
        vfeed.replace(/\s+/g, ' ').slice(0, 300))
})

// ── 11. Password change, then the new password ───────────────────────────────

await part('password change', async () => {
  await visit(page, '/mi-cuenta')
  await page.getByRole('button', { name: 'Cambiar contraseña', exact: true }).click()
  await page.getByPlaceholder('Nueva contraseña (mín. 8 caracteres)').fill(ADMIN_NEW_PW)
  const [sent] = await Promise.all([
    page.waitForResponse(r => r.url().endsWith('/change-password/request'), { timeout: 30000 }),
    page.getByRole('button', { name: 'Enviar código al correo' }).click(),
  ])
  const sentBody = await sent.json().catch(() => ({}))
  await page.waitForTimeout(1200)
  const step = await text(page)
  if (sentBody?.data?.email_sent === false) {
    check(!/Código enviado a/.test(step),
          'with the code NOT mailed (API email_sent=false) the screen does not claim "Código enviado a"',
          `email_error=${sentBody.data.email_error}`)
  } else {
    check(false, 'the API claims the code was mailed to an @stockai.demo address', JSON.stringify(sentBody?.data ?? {}))
  }
  check(/Expira en 15 minutos/.test(step), 'the screen states the real lifetime of the code (15 minutes, OTP_EXPIRE_MINUTES)',
        (step.match(/Expira en [^.]*\./) || [''])[0])
  const me = await userRow(ADMIN_EMAIL)
  const code = await mailedCode(me.id, 'change')
  await page.getByPlaceholder('000000').fill(code)
  await page.getByRole('button', { name: 'Confirmar cambio' }).click()
  check(await appears(page.getByText('Contraseña actualizada correctamente.')), 'the screen says "Contraseña actualizada correctamente."')
  const after = await userRow(ADMIN_EMAIL)
  check(Boolean(after.password_changed_at) && Boolean(after.sessions_invalid_before), 'DB: password_changed_at and sessions_invalid_before set')
  check(await count(`SELECT count(*) AS n FROM pw_change_codes WHERE user_id = ${lit(me.id)} AND purpose = 'change' AND used`) === 1,
        'DB: the change code was spent')
  check((await call(admin.token, 'GET', '/users/me')).status === 401, 'the session from before the change is cut (401)')
  check((await apiLogin(ADMIN_EMAIL, admin.password)).status === 401, 'the old password no longer signs in (401)')

  await page.evaluate(() => { localStorage.removeItem('fp_access_token'); localStorage.removeItem('fp_user'); sessionStorage.clear() })
  await page.goto(`${BASE}/login`, { waitUntil: 'domcontentloaded', timeout: 180000 })
  await page.waitForSelector('#login-email', { timeout: 60000 })
  await settleForm(page)
  await page.fill('#login-email', ADMIN_EMAIL)
  await page.fill('#login-password', ADMIN_NEW_PW)
  await page.click('button[type="submit"]')
  await page.waitForURL('**/compras', { timeout: 60000 }).catch(() => {})
  check(page.url().includes('/compras'), 'the new password signs in through the login form', page.url())
})

// ── 12. Screens served elsewhere ─────────────────────────────────────────────

await part('organization', async () => {
  await visit(page, '/organizacion')
  // /org/* used to answer 404 locally (Rust-only); the Python API serves
  // GET /org/overview (backend/api/v1/organization.py), so the screen loads:
  // its intro is shown and no error is.
  check(await appears(page.getByText(/Una empresa matriz ve a sus filiales/), 30000),
        '/organizacion loads (its intro is shown, no endless spinner)')
  check(await page.locator('[role="alert"]').count() === 0, '/organizacion shows no load error')
})

group('browser health')
check(pageErrors.length === 0, 'no uncaught page errors', pageErrors.slice(0, 3).join(' | '))
check(serverErrors.length === 0, 'no 5xx responses', serverErrors.slice(0, 5).join(' | '))

exitCode = report()
console.log(`(company ${tenantId} left in place for inspection)`)
await browser.close()
process.exit(exitCode)
