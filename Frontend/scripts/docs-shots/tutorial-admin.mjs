// Captures for the help center's "tutorial-administracion" section
// (src/i18n/docs/tutorial-admin.ts). Run from Frontend/:
//
//   node scripts/docs-shots/tutorial-admin.mjs            # both languages
//   node scripts/docs-shots/tutorial-admin.mjs es         # one language
//
// Signed in as the seeded demo admin (and, for the role views, as the seeded
// analyst compras@faro.app). What it changes in the demo tenant, and undoes:
//   - creates one read-only API key named "Tutorial", uses it once in the /api
//     console (GET /planning) and REVOKES it before moving on;
// Nothing else is saved: every other form is captured filled and cancelled.
//
// Optional: DOCS_TEXT_DUMP=<dir> also writes the visible text of every capture
// there, to check the labels the doc quotes against what the screen says.
import { openApp, capture, settle } from './lib.mjs'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'

const LANGS = process.argv[2] ? [process.argv[2]] : ['es', 'en']
const DUMP = process.env.DOCS_TEXT_DUMP || ''
const ANALYST = 'compras@faro.app'
const sizes = {}

const L = (lang, es, en) => (lang === 'es' ? es : en)

/** Mark the nearest bordered, rounded ancestor (a card) of the element whose own
 *  text matches, so it can be captured by `[data-shot="id"]`. */
async function markCard(page, text, id, { exact = true, minWidth = 280, nth = 0 } = {}) {
  const ok = await page.evaluate(([text, id, exact, minWidth, nth]) => {
    const own = e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').trim()
    const hits = [...document.querySelectorAll('body *')].filter(e => {
      const s = own(e)
      return s && (exact ? s === text : s.includes(text)) && e.offsetParent !== null
    })
    let el = hits[nth]
    if (!el) return false
    while (el && el !== document.body) {
      const cs = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      if (cs.borderTopWidth !== '0px' && parseFloat(cs.borderTopLeftRadius) >= 8 && r.width >= minWidth) {
        el.setAttribute('data-shot', id)
        return true
      }
      el = el.parentElement
    }
    return false
  }, [text, id, exact, minWidth, nth])
  if (!ok) throw new Error(`card not found: ${text}`)
  return `[data-shot="${id}"]`
}

/** Grow the viewport to fit the scrolling content, so a long screen is one image. */
async function fitHeight(page, max = 4200) {
  const h = await page.evaluate(() => {
    const sc = document.querySelector('.page-content')
    const extra = sc ? sc.getBoundingClientRect().top : 0
    return Math.ceil((sc ? sc.scrollHeight : document.body.scrollHeight) + extra)
  })
  await page.setViewportSize({ width: 1440, height: Math.min(Math.max(h, 900), max) })
  await page.waitForTimeout(400)
}
const resetHeight = page => page.setViewportSize({ width: 1440, height: 900 })

async function shot(page, lang, name, opts = {}) {
  const size = await capture(page, lang, name, opts)
  sizes[`${lang}/${name}`] = size
  if (DUMP) {
    mkdirSync(DUMP, { recursive: true })
    const txt = await page.locator(opts.selector || 'body').first().innerText().catch(() => '')
    writeFileSync(join(DUMP, `${lang}_${name}.txt`), txt)
  }
  console.log(lang, name, size.join('x'))
}

async function hideStorageNotice(app) {
  await app.context.addInitScript(() => {
    try {
      localStorage.setItem('stockai_storage_notice',
        JSON.stringify({ version: 1, seenAt: new Date().toISOString(), granted: [] }))
    } catch { /* storage blocked */ }
  })
}

async function adminRun(lang) {
  const app = await openApp({ lang })
  await hideStorageNotice(app)
  const { page } = app
  // FROM=instalacion re-takes only the last two screens (no key is created).
  if (process.env.FROM === 'instalacion') { await adminTail(app, lang); return }

  // ── /configuracion ────────────────────────────────────────────────────────
  await app.go('/configuracion', { wait: 1500 })
  await fitHeight(page)
  await shot(page, lang, 'configuracion-01-hub')
  await resetHeight(page)

  // ── /mi-cuenta ────────────────────────────────────────────────────────────
  await app.go('/mi-cuenta', { wait: 2000 })
  await shot(page, lang, 'mi-cuenta-01-pantalla')
  await shot(page, lang, 'mi-cuenta-02-perfil', { selector: await markCard(page, L(lang, 'Perfil de Usuario', 'User Profile'), 'profile') })
  await page.getByRole('button', { name: L(lang, 'Cambiar contraseña', 'Change password') }).first().click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'mi-cuenta-03-seguridad', { selector: await markCard(page, L(lang, 'Seguridad', 'Security'), 'security') })
  await shot(page, lang, 'mi-cuenta-04-whatsapp', { selector: await markCard(page, L(lang, 'Vincular WhatsApp', 'Link WhatsApp'), 'wa') })
  await shot(page, lang, 'mi-cuenta-05-limites', { selector: await markCard(page, L(lang, 'Uso y límites', 'Usage and limits'), 'limits') })
  await shot(page, lang, 'mi-cuenta-06-calculo', { selector: await markCard(page, L(lang, 'Cada cuánto se calculan tus compras', 'How often your purchases are calculated'), 'planning') })
  await shot(page, lang, 'mi-cuenta-07-moneda', { selector: await markCard(page, L(lang, 'Moneda', 'Currency'), 'currency') })
  await shot(page, lang, 'mi-cuenta-09-zona', { selector: await markCard(page, L(lang, 'Zona horaria', 'Time zone'), 'tz') })
  await shot(page, lang, 'mi-cuenta-10-registro', { selector: await markCard(page, L(lang, 'Registros de Actividad', 'Activity Logs'), 'logs') })
  // The "write to us" dialog, opened by hand from the usage panel.
  await page.getByRole('button', { name: L(lang, 'Necesito más espacio', 'I need more room') }).first().click()
  await page.waitForTimeout(700)
  await shot(page, lang, 'facturacion-02-escribenos')
  await page.keyboard.press('Escape')
  await page.waitForTimeout(300)

  // ── /usuarios ─────────────────────────────────────────────────────────────
  await app.go('/usuarios', { wait: 1500 })
  await shot(page, lang, 'usuarios-01-lista')
  await page.getByRole('button', { name: L(lang, 'Crear usuario', 'Create user') }).first().click()
  await page.fill('#user-full-name', L(lang, 'Ana Rojas', 'Ana Rojas'))
  await page.fill('#user-email', 'ana.rojas@ejemplo.com')
  await page.waitForTimeout(300)
  await shot(page, lang, 'usuarios-02-crear')
  await page.getByRole('button', { name: L(lang, 'Cancelar', 'Cancel') }).first().click()
  // Edit the analyst's row (second row: Marcela Ruiz).
  const row = page.locator('div', { hasText: 'compras@faro.app' }).filter({ has: page.getByRole('button', { name: L(lang, 'Editar', 'Edit') }) }).last()
  await row.getByRole('button', { name: L(lang, 'Editar', 'Edit') }).click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'usuarios-03-editar')
  await page.getByRole('button', { name: L(lang, 'Cancelar', 'Cancel') }).first().click()
  const vrow = page.locator('div', { hasText: 'bodega@faro.app' }).filter({ has: page.getByRole('button', { name: L(lang, 'Cambiar estado', 'Change status') }) }).last()
  await vrow.getByRole('button', { name: L(lang, 'Cambiar estado', 'Change status') }).click()
  await page.waitForTimeout(300)
  await shot(page, lang, 'usuarios-04-estado', { selector: await markCard(page, 'bodega@faro.app', 'urow', { minWidth: 600 }) })
  await vrow.getByRole('button', { name: L(lang, 'Cambiar estado', 'Change status') }).click() // close
  await page.getByText(L(lang, 'Bodegas: Todas', 'Warehouses: All')).first().click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'usuarios-05-bodegas')
  await page.getByRole('button', { name: L(lang, 'Cancelar', 'Cancel') }).first().click()
  await page.waitForTimeout(300)
  await vrow.getByRole('button', { name: L(lang, 'Eliminar', 'Delete') }).click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'usuarios-06-eliminar')
  await page.getByRole('button', { name: L(lang, 'Cancelar', 'Cancel') }).first().click()
  await page.waitForTimeout(300)
  await page.evaluate(() => document.querySelector('.page-content')?.scrollTo({ top: 99999 }))
  await page.waitForTimeout(400)
  await shot(page, lang, 'usuarios-07-seguridad')

  // ── /facturacion ──────────────────────────────────────────────────────────
  await app.go('/facturacion', { wait: 1500 })
  await shot(page, lang, 'facturacion-01-plan')

  // ── /modelo-ia ────────────────────────────────────────────────────────────
  await app.go('/modelo-ia', { wait: 1500 })
  await shot(page, lang, 'modelo-ia-01-pantalla')
  await page.locator('[data-testid="ai-provider-openai"]').click()
  await page.waitForTimeout(300)
  // A made-up key, typed into the masked field and NEVER saved.
  await page.fill('[data-testid="ai-api-key"]', 'sk-ejemplo-no-es-una-llave-real')
  await page.getByText(L(lang, 'Opciones avanzadas', 'Advanced options')).click()
  await page.fill('input[name="ai_price_in"]', '0.15')
  await page.fill('input[name="ai_price_out"]', '0.6')
  await page.waitForTimeout(300)
  await fitHeight(page)
  await shot(page, lang, 'modelo-ia-02-formulario', { selector: await markCard(page, L(lang, 'Proveedor', 'Provider'), 'aiform') })
  await resetHeight(page)
  await page.locator('[data-testid="ai-provider-custom"]').click()
  await page.fill('input[name="ai_base_url"]', 'https://api.together.xyz/v1')
  await page.waitForTimeout(300)
  await fitHeight(page)
  await shot(page, lang, 'modelo-ia-03-url-propia', { selector: await markCard(page, L(lang, 'Proveedor', 'Provider'), 'aiform2') })
  await resetHeight(page)

  // ── /automatizacion ───────────────────────────────────────────────────────
  await app.go('/automatizacion', { wait: 2000 })
  await fitHeight(page)
  await shot(page, lang, 'automatizacion-01-tareas')
  await resetHeight(page)
  await page.getByRole('tab', { name: 'API Keys' }).click()
  await settle(page)
  await shot(page, lang, 'automatizacion-02-llaves')
  await page.getByRole('button', { name: L(lang, 'Generar key', 'Generate key') }).click()
  await page.getByPlaceholder(L(lang, "Nombre de la key (ej. 'Integración ERP')", "Key name (e.g. 'ERP integration')")).fill('Tutorial')
  await page.waitForTimeout(300)
  await shot(page, lang, 'automatizacion-03-nueva-llave')
  await page.getByRole('button', { name: L(lang, 'Crear', 'Create'), exact: true }).click()
  await page.waitForTimeout(1200)
  const key = await page.locator('input[readonly]').first().inputValue()
  await shot(page, lang, 'automatizacion-04-llave-creada')

  // ── /api, with that key ───────────────────────────────────────────────────
  await app.go('/api', { wait: 2000 })
  await shot(page, lang, 'pantalla-api-01-cabecera')
  await page.fill('input[name="api_console_token"]', key)
  const planning = page.locator('section').filter({ hasText: '/planning' }).filter({ has: page.getByRole('button', { name: L(lang, 'Ejecutar', 'Run') }) }).first()
  await planning.getByRole('button', { name: L(lang, 'Ejecutar', 'Run') }).click()
  await page.waitForTimeout(2500)
  await shot(page, lang, 'pantalla-api-02-probar', { selector: await markSection(page, planning, 'apiplan') })
  await shot(page, lang, 'pantalla-api-03-consumo', { selector: '#api-usage' })
  const logpo = page.locator('section').filter({ hasText: '/inventory/log-po' }).filter({ has: page.getByRole('button', { name: L(lang, 'Ejecutar', 'Run') }) }).last()
  await shot(page, lang, 'pantalla-api-04-escritura', { selector: await markSection(page, logpo, 'apilogpo') })
  await shot(page, lang, 'pantalla-api-05-mcp', { selector: await markCard(page, L(lang, 'Conecta tu asistente (MCP)', 'Connect your assistant (MCP)'), 'mcp', { minWidth: 400 }) })

  // Back to revoke the key: it never outlives the run.
  await app.go('/automatizacion', { wait: 1500 })
  await page.getByRole('tab', { name: 'API Keys' }).click()
  await settle(page)
  const keyRow = page.locator('tr', { hasText: 'Tutorial' }).first()
  await keyRow.getByRole('button', { name: L(lang, 'Revocar', 'Revoke') }).click()
  await page.waitForTimeout(400)
  await shot(page, lang, 'automatizacion-05-revocar')
  await page.getByRole('dialog').getByRole('button').last().click()
  await page.waitForTimeout(1000)
  await page.getByRole('tab', { name: L(lang, 'Avisos automáticos', 'Automatic notices') }).click()
  await settle(page)
  await shot(page, lang, 'automatizacion-06-avisos')
  await page.getByRole('button', { name: L(lang, 'Agregar webhook', 'Add webhook') }).click()
  await page.getByPlaceholder(L(lang, 'https://tu-app.com/webhook', 'https://your-app.com/webhook')).fill('https://erp.ejemplo.com/stockai/avisos')
  await page.locator('label', { hasText: 'purchase_order.approved' }).locator('input').check()
  await page.locator('label', { hasText: 'stockout.imminent' }).locator('input').check()
  await page.waitForTimeout(300)
  await fitHeight(page)
  await shot(page, lang, 'automatizacion-07-nuevo-aviso')
  await resetHeight(page)
  await page.getByRole('button', { name: L(lang, 'Cancelar', 'Cancel') }).first().click()
  await adminTail(app, lang)
}

async function adminTail(app, lang) {
  const { page } = app
  // ── /instalacion ──────────────────────────────────────────────────────────
  await app.go('/instalacion', { wait: 2500 })
  await shot(page, lang, 'instalacion-01-estado')
  await shot(page, lang, 'instalacion-02-servicio', { selector: await markCard(page, L(lang, 'Correo transaccional — Resend primero, SMTP como respaldo.', 'Transactional email — Resend first, SMTP as the fallback.'), 'svcmail', { exact: false }) })
  await shot(page, lang, 'instalacion-03-apagado', { selector: await markCard(page, L(lang, 'Pago en línea (Stripe y PayPal)', 'Online payment (Stripe and PayPal)'), 'svcpay') })
  await page.getByRole('button', { name: L(lang, 'Mis canales', 'My channels') }).click()
  await settle(page)
  await fitHeight(page)
  await shot(page, lang, 'instalacion-04-mis-canales')
  await resetHeight(page)

  // ── /actividad ────────────────────────────────────────────────────────────
  await app.go('/actividad', { wait: 1500 })
  await shot(page, lang, 'actividad-01-feed')
  await page.locator('select').nth(1).selectOption('warning')
  await settle(page)
  await shot(page, lang, 'actividad-02-filtro')
  await page.getByRole('tab', { name: L(lang, 'Auditoría', 'Audit') }).click()
  await settle(page, 1500)
  await shot(page, lang, 'actividad-03-auditoria')

  await app.close()
}

/** Mark a located section (an endpoint card) for a selector capture. */
async function markSection(page, locator, id) {
  await locator.evaluate((el, id) => el.setAttribute('data-shot', id), id)
  return `[data-shot="${id}"]`
}

/** What the analyst sees where the admin sees more. */
async function analystRun(lang) {
  const app = await openApp({ lang, email: ANALYST })
  await hideStorageNotice(app)
  const { page } = app
  await app.go('/configuracion', { wait: 1500 })
  await fitHeight(page)
  await shot(page, lang, 'configuracion-02-analista')
  await resetHeight(page)
  await app.go('/usuarios', { wait: 1200 })
  await shot(page, lang, 'usuarios-08-sin-permiso')
  await app.go('/modelo-ia', { wait: 1500 })
  await shot(page, lang, 'modelo-ia-04-analista')
  await app.go('/instalacion', { wait: 1500 })
  await shot(page, lang, 'instalacion-05-analista')
  await app.close()
}

// The analyst captures need compras@faro.app to have a password; the seeded
// teammate is invited but cannot sign in yet, so they run only on request:
// DOCS_ANALYST=1. The doc does not reference them.
for (const lang of LANGS) {
  if (!process.env.ONLY_ANALYST) await adminRun(lang)
  if (process.env.DOCS_ANALYST) await analystRun(lang)
}
console.log(JSON.stringify(sizes, null, 1))
