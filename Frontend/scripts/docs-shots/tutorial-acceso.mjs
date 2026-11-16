// Captures for the help-center section "tutorial-acceso-y-portales"
// (Frontend/src/i18n/docs/tutorial-acceso.ts). Run from Frontend/:
//
//   node scripts/docs-shots/tutorial-acceso.mjs            # every page
//   node scripts/docs-shots/tutorial-acceso.mjs proveedor  # one group
//
// Groups: signup, login, trial, recover, proveedor, links.
//
// What it creates on the LOCAL dev app, all throwaway:
//  - two accounts `docs-acceso-<lang>-<run>@example.com` (one per language,
//    password below), each with its own empty company;
//  - two trial accounts (POST /trial, erased after 24 h by the reaper);
//  - one manual purchase order for ImportMax LatAm in the demo tenant, plus a
//    supplier confirmation link for it. The link is minted with the SAME
//    service the send flow uses (po_confirmation_service.issue_link), never by
//    sending the order: the seeded suppliers carry real-looking addresses and
//    this machine has SMTP/Twilio configured.
//
// A few steps need a value only the server ever holds in clear (a 6-digit reset
// code, a verification link, an MFA secret). They are produced by a small
// Python helper, written to the temp folder and run with the backend's venv
// against DOCS_DATABASE_URL (default: the throwaway Postgres on :5545).
//
// /cliente/<token> and /aprobar/<token> are served by the Rust API
// (backend-rs) only; with the Python backend alone they answer 404, so the
// script captures their "link not available" state, which is the real page.
import { execFileSync } from 'node:child_process'
import { unlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { openApp, capture, settle, BASE } from './lib.mjs'

const REPO = resolve(process.cwd(), '..')
const PY = process.env.DOCS_PYTHON || join(REPO, 'backend', '.venv', 'Scripts', 'python.exe')
const DB = process.env.DOCS_DATABASE_URL || 'postgresql://postgres:postgres@127.0.0.1:5545/forecasting'
const API = process.env.DOCS_API_URL || 'http://127.0.0.1:8011/api/v1'
const RUN = process.env.ACCESO_RUN || Date.now().toString(36)
const PASSWORD = 'Docs-acceso-2026'
const NEW_PASSWORD = 'Docs-nueva-2026'
const DEMO_TENANT = 'ten_faro_demo'
// The seeded supplier the order goes to; its id is looked up by name, since a
// reseed gives it a new one.
const SUPPLIER = { id: null, name: 'ImportMax LatAm' }
const FAKE_TOKEN = 'Xk3' + 'a'.repeat(40)   // well-formed, matches nothing
const LANGS = ['es', 'en']
const only = process.argv[2]
const want = g => !only || only === g
const sizes = {}

// ── Python helper (server-held secrets, see header) ─────────────────────────
const HELPER = String.raw`
import os, sys
sys.path.insert(0, os.environ["REPO"])
from backend.db.connection import init_pool, query_one, execute
init_pool(os.environ["DATABASE_URL"])
cmd, *args = sys.argv[1:]
def user(email):
    return query_one("SELECT id, tenant_id FROM users WHERE email = %s", (email.lower(),))
if cmd == "supplier_link":
    from backend.inventory import po_confirmation_service as svc
    from backend.inventory import reception_service as rec
    po_id, supplier, lang, tenant, by = args
    token, row = svc.issue_link(tenant, rec.get_po(tenant, po_id), supplier, by, lang)
    print(svc.portal_url(token))
elif cmd in ("verify_token", "reset_token"):
    from backend.auth.jwt_handler import create_signed_token
    u = user(args[0])
    purpose = "email_verify" if cmd == "verify_token" else "password_reset"
    print(create_signed_token({"sub": u["id"], "tenant_id": u["tenant_id"], "purpose": purpose},
                              expires_minutes=10 if purpose == "password_reset" else 1440))
elif cmd == "reset_otp":
    from backend.api.v1.auth import _issue_reset_otp
    u = user(args[0])
    print(_issue_reset_otp(u["id"], u["tenant_id"]))
elif cmd == "enable_mfa":
    from backend.auth import mfa
    from backend.service_config.crypto import encrypt_value
    u = user(args[0])
    secret = mfa.generate_secret()
    execute("""INSERT INTO user_mfa (user_id, tenant_id, secret_enc, status, confirmed_at)
               VALUES (%s, %s, %s, 'active', NOW())
               ON CONFLICT (user_id) DO UPDATE SET secret_enc = EXCLUDED.secret_enc,
                   status = 'active', last_used_step = NULL""",
            (u["id"], u["tenant_id"], encrypt_value(secret)))
    print(secret)
`
const helperFile = join(tmpdir(), `docs-acceso-helper-${RUN}.py`)
writeFileSync(helperFile, HELPER)
function py(...args) {
  const out = execFileSync(PY, [helperFile, ...args], {
    cwd: REPO, env: { ...process.env, REPO, DATABASE_URL: DB }, encoding: 'utf8',
  })
  return out.trim().split(/\r?\n/).pop()
}

async function api(method, path, body, token) {
  const res = await fetch(`${API}${path}`, {
    method, headers: { 'content-type': 'application/json', ...(token ? { authorization: `Bearer ${token}` } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  const json = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(`${method} ${path} -> ${res.status} ${JSON.stringify(json).slice(0, 300)}`)
  return json.data ?? json
}

const accountEmail = lang => `docs-acceso-${lang}-${RUN}@example.com`
// A Costa Rica mobile number that changes every run (users.whatsapp_number is unique).
const phoneFor = lang => `+5068${String(Date.now() + (lang === 'en' ? 7 : 3)).slice(-7)}`

async function shot(page, lang, name, opts) {
  const s = await capture(page, lang, name, opts)
  sizes[`${lang}/${name}`] = s
  console.log(lang, name, s.join('x'))
}

// app.go, retried once: a client-side redirect of the page being left can
// interrupt the navigation (seen leaving the signup "done" screen).
async function go(app, path, opts) {
  try { await app.go(path, opts) } catch (e) {
    await app.page.waitForTimeout(1500)
    await app.go(path, opts)
  }
}

// A public page: no sign-in, same viewport and language as openApp.
const openPublic = lang => openApp({ lang, signIn: false })

// ── crear-cuenta ────────────────────────────────────────────────────────────
async function signup(lang) {
  const app = await openPublic(lang)
  const { page } = app
  await go(app, '/signup', { wait: 1200 })
  await shot(page, lang, 'crear-cuenta-01-formulario')

  await page.fill('#signup-full-name', lang === 'es' ? 'Ana Docs' : 'Ann Docs')
  await page.fill('#signup-company', lang === 'es' ? 'Distribuidora Docs' : 'Docs Distribution')
  await page.fill('#signup-email', accountEmail(lang))
  await page.fill('#signup-whatsapp', phoneFor(lang))
  await page.fill('#signup-password', PASSWORD)
  await page.waitForTimeout(500)
  await shot(page, lang, 'crear-cuenta-02-completo')

  // Submit without the terms box: the warning next to it.
  await page.click('form button[type=submit]')
  await page.waitForTimeout(600)
  await shot(page, lang, 'crear-cuenta-03-terminos')

  // An address that already has an account (the demo admin): refused, nothing created.
  await page.check('#signup-terms')
  await page.fill('#signup-email', 'demo@faro.app')
  await page.click('form button[type=submit]')
  await page.waitForSelector('text=/demo@faro.app|cuenta|account/i', { timeout: 30_000 }).catch(() => {})
  await page.waitForTimeout(1500)
  await page.evaluate(() => window.scrollTo(0, 0))
  await shot(page, lang, 'crear-cuenta-04-correo-registrado')

  // The real signup.
  await page.fill('#signup-email', accountEmail(lang))
  await page.click('form button[type=submit]')
  await page.waitForSelector('#signup-email', { state: 'detached', timeout: 90_000 })
  await settle(page, 800)
  await shot(page, lang, 'crear-cuenta-05-listo')

  // The verification link, as it arrives in the mail.
  const token = py('verify_token', accountEmail(lang))
  await go(app, `/verify-email?token=${encodeURIComponent(token)}`, { wait: 1500 })
  await page.waitForSelector('a[href="/login"]', { timeout: 60_000 }).catch(() => {})
  await shot(page, lang, 'crear-cuenta-06-verificado')

  await go(app, '/verify-email?token=not-a-real-token', { wait: 1500 })
  await page.waitForSelector('#resend-email', { timeout: 60_000 }).catch(() => {})
  await shot(page, lang, 'crear-cuenta-07-enlace-vencido')
  await app.close()
}

// ── iniciar-sesion ──────────────────────────────────────────────────────────
async function login(lang) {
  const email = accountEmail(lang)
  const app = await openPublic(lang)
  const { page } = app
  await go(app, '/login', { wait: 1200 })
  await shot(page, lang, 'iniciar-sesion-01-formulario')

  await page.fill('#login-email', email)
  await page.fill('#login-password', 'wrong-password-1')
  await page.click('button.auth-eye')
  await page.click('form button[type=submit]')
  await page.waitForSelector('[role=alert]', { timeout: 30_000 })
  await page.waitForTimeout(400)
  await shot(page, lang, 'iniciar-sesion-02-error')

  // Two-step verification: an authenticator registered on the throwaway account.
  py('enable_mfa', email)
  await page.fill('#login-password', PASSWORD)
  await page.click('form button[type=submit]')
  await page.waitForSelector('[data-testid=mfa-challenge-step]', { timeout: 30_000 })
  await page.waitForTimeout(500)
  await shot(page, lang, 'iniciar-sesion-03-dos-pasos')
  await page.getByRole('button', { name: lang === 'es' ? 'Usar un código de recuperación' : 'Use a recovery code' }).click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'iniciar-sesion-04-codigo-recuperacion')
  await app.close()
}

// ── probar-sin-registrarte ──────────────────────────────────────────────────
async function trial(lang) {
  const app = await openPublic(lang)
  const { page } = app
  await go(app, '/prueba', { wait: 800 })
  await page.waitForSelector('#trial-user', { timeout: 90_000 })
  await settle(page, 600)
  await shot(page, lang, 'probar-01-credenciales')
  await page.getByRole('checkbox').check()
  await page.waitForTimeout(400)
  await shot(page, lang, 'probar-02-listo-para-entrar')
  await app.close()
}

// ── recuperar-contrasena ────────────────────────────────────────────────────
async function recover(lang) {
  const email = accountEmail(lang)
  const app = await openPublic(lang)
  const { page } = app
  await go(app, '/forgot-password', { wait: 1200 })
  await page.fill('#forgot-email', email)
  await shot(page, lang, 'recuperar-01-correo')
  await page.click('form button[type=submit]')
  await page.waitForSelector('input[name=reset-code-1]', { timeout: 60_000 })
  await page.waitForTimeout(400)
  await shot(page, lang, 'recuperar-02-codigo')

  // A wrong code first, to show the refusal.
  for (let i = 0; i < 6; i++) await page.fill(`input[name=reset-code-${i + 1}]`, '0')
  await page.click('form button[type=submit]')
  await page.waitForTimeout(1500)
  await shot(page, lang, 'recuperar-03-codigo-invalido')

  // The code as the mail would carry it (re-issued: the one mailed is replaced).
  const code = py('reset_otp', email)
  for (let i = 0; i < 6; i++) await page.fill(`input[name=reset-code-${i + 1}]`, code[i])
  await page.click('form button[type=submit]')
  await page.waitForSelector('#forgot-new-password', { timeout: 30_000 })
  await page.fill('#forgot-new-password', NEW_PASSWORD)
  await page.fill('#forgot-confirm-password', NEW_PASSWORD + 'x')
  await page.click('form button[type=submit]')
  await page.waitForTimeout(500)
  await shot(page, lang, 'recuperar-04-no-coinciden')
  await page.fill('#forgot-confirm-password', NEW_PASSWORD)
  await page.click('form button[type=submit]')
  await page.waitForSelector('text=/Contraseña actualizada|Password updated/', { timeout: 30_000 })
  await shot(page, lang, 'recuperar-05-listo')

  // /reset-password: without a token, and with a valid one.
  await go(app, '/reset-password', { wait: 1200 })
  await shot(page, lang, 'recuperar-06-enlace-sin-token')
  const token = py('reset_token', email)
  await go(app, `/reset-password?token=${encodeURIComponent(token)}`, { wait: 1200 })
  await page.fill('#reset-new-password', NEW_PASSWORD)
  await page.fill('#reset-confirm-password', NEW_PASSWORD)
  await shot(page, lang, 'recuperar-07-enlace-nueva')
  await app.close()
}

// ── portal-del-proveedor ────────────────────────────────────────────────────
async function proveedor() {
  // One order of our own, so answering it changes nothing anybody else captures.
  const login = await api('POST', '/auth/login', { email: 'demo@faro.app', password: 'demo1234' })
  const token = login.access_token
  if (!SUPPLIER.id) {
    const list = await api('GET', '/inventory/suppliers', undefined, token)
    const rows = Array.isArray(list) ? list : (list.suppliers ?? list.items ?? [])
    SUPPLIER.id = rows.find(s => s.name === SUPPLIER.name)?.id
    if (!SUPPLIER.id) throw new Error(`supplier ${SUPPLIER.name} not found in the demo tenant`)
  }
  const poId = process.env.ACCESO_PO_ID || (await api('POST', '/inventory/po', {
    supplier_id: SUPPLIER.id,
    // display_name sent explicitly: the "New order" modal sends none and the
    // line would show its code as the product name (reported as a defect).
    lines: [{ sku: 'SKU-006', qty: 240, unit_cost: 4.8, display_name: 'Café Molido 500g' },
            { sku: 'SKU-010', qty: 600, unit_cost: 1.15, display_name: 'Atún en Lata 140g' }],
  }, token)).id
  const url = py('supplier_link', poId, SUPPLIER.name, 'es', DEMO_TENANT, login.user.id)
  const path = new URL(url).pathname

  // A tall viewport instead of fullPage: the reply bar is sticky and a
  // full-page capture paints it in the middle of the list.
  const app = await openApp({ lang: 'es', signIn: false, height: 1250 })
  const { page } = app
  await page.goto(`${BASE}${path}`, { waitUntil: 'domcontentloaded', timeout: 120_000 })
  await page.waitForSelector('ul[aria-label] li', { timeout: 90_000 })
  await settle(page, 600)
  const toggle = async lang => {
    await page.getByRole('button', { name: lang === 'es' ? 'Español' : 'English' }).click()
    await page.waitForTimeout(400)
  }
  const both = async (name, opts) => {
    await toggle('es'); await shot(page, 'es', name, opts)
    await toggle('en'); await shot(page, 'en', name, opts)
    await toggle('es')
  }
  await both('proveedor-01-pedido')

  // Line 1: another date (a change). Line 2: cannot supply.
  const items = page.locator('ul[aria-label] > li')
  const first = items.nth(0)
  const d = new Date(); d.setDate(d.getDate() + 30)
  const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
  await first.locator('input[type=date]').fill(iso)
  await first.locator('textarea').fill('Sale en dos entregas / ships in two deliveries')
  await items.nth(1).getByRole('button', { name: 'No puedo surtir este producto' }).click()
  await page.waitForTimeout(300)
  await both('proveedor-02-cambio-y-sin-surtir')

  // A quantity left empty: the check before sending.
  await items.nth(1).getByRole('button', { name: 'Sí puedo surtirlo' }).click()
  await items.nth(1).locator('input[type=number]').fill('')
  await page.getByRole('button', { name: 'Enviar respuesta' }).click()
  await page.waitForTimeout(800)
  await both('proveedor-03-revisar')

  // Back to the answer we send: line 1 changed, line 2 declined.
  await items.nth(1).locator('input[type=number]').fill('600')
  await items.nth(1).getByRole('button', { name: 'No puedo surtir este producto' }).click()
  await page.getByRole('button', { name: 'Enviar respuesta' }).click()
  await page.waitForSelector('section[role=status]', { timeout: 30_000 })
  await settle(page, 800)
  await page.evaluate(() => window.scrollTo(0, 0))
  await both('proveedor-04-enviado')

  await page.reload({ waitUntil: 'domcontentloaded' })
  await page.waitForSelector('section[role=status]', { timeout: 60_000 })
  await settle(page, 600)
  await both('proveedor-05-ya-respondido')

  await page.goto(`${BASE}/proveedor/${FAKE_TOKEN}`, { waitUntil: 'domcontentloaded' })
  await page.waitForSelector('[role=alert]', { timeout: 60_000 })
  await settle(page, 400)
  await both('proveedor-06-enlace-invalido')
  await app.close()
}

// ── /cliente and /aprobar (Rust-only APIs, see header) ──────────────────────
async function links() {
  const app = await openPublic('es')
  const { page } = app
  for (const [route, name] of [['cliente', 'cliente-01-enlace-no-valido'], ['aprobar', 'aprobar-01-enlace-no-disponible']]) {
    await page.goto(`${BASE}/${route}/${FAKE_TOKEN}`, { waitUntil: 'domcontentloaded', timeout: 120_000 })
    await page.waitForSelector('[role=alert]', { timeout: 90_000 })
    await settle(page, 500)
    for (const lang of LANGS) {
      await page.getByRole('button', { name: lang === 'es' ? 'Español' : 'English' }).click()
      await page.waitForTimeout(400)
      await shot(page, lang, name)
    }
  }
  await app.close()
}

for (const lang of LANGS) if (want('signup')) await signup(lang)
for (const lang of LANGS) if (want('login')) await login(lang)
for (const lang of LANGS) if (want('trial')) await trial(lang)
for (const lang of LANGS) if (want('recover')) await recover(lang)
if (want('proveedor')) await proveedor()
if (want('links')) await links()
try { unlinkSync(helperFile) } catch { /* already gone */ }
console.log(JSON.stringify(sizes))
