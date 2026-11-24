// Captures for the help center's "tutorial-compras" section (the purchasing
// screens). Run from Frontend/:
//
//   node scripts/docs-shots/tutorial-compras.mjs            # es and en
//   node scripts/docs-shots/tutorial-compras.mjs en         # one language
//
// It signs in as the seeded demo admin. Two steps write to the demo tenant on
// purpose, because the screen cannot be shown otherwise: saving one purchase
// order from the cart (the "order generated" box) and, when the admin has no
// conversation yet, one team message. Every other dialog is opened, filled and
// then cancelled — no rule, chain, supplier or order is saved.
//
// Prints the [width, height] of every file as JSON at the end: that is the
// SIZES table of src/i18n/docs/tutorial-compras.ts.
import { openApp, capture, settle, ptOf, say } from './lib.mjs'

const T = {
  es: {
    cookieOk: 'Entendido', urgent: 'Urgente — actúa hoy', why: 'Ver por qué', approve: 'Aprobar',
    newBudget: 'Nuevo presupuesto', cancel: 'Cancelar', budgetTitle: 'Presupuesto de compras',
    downloadPo: 'Descargar orden de compra', generated: 'Orden de compra generada', more: 'Más análisis',
    moreActions: 'Más acciones', sendPo: 'Enviar pedido', logArrival: 'Registrar llegada', confirmArrival: 'Confirmar llegada',
    newOrder: 'Nueva orden', erp: 'Exportar al ERP', importOrders: 'Importar órdenes', close: 'Cerrar',
    addRule: 'Agregar una regla', addChain: 'Agregar una cadena', addLevel: 'Agregar nivel', chainName: 'Compras grandes',
    inbox: 'Órdenes por aprobar', addSupplier: 'Agregar proveedor', priceBreaks: 'Escalas de precio',
    legal: '/condiciones-comerciales', search: 'Buscar persona…', firstTime: 'Escribirle por primera vez',
    message: '¿Ya llegó el pedido de esta semana? Lo necesito para el conteo del viernes.',
    dmPartner: 'Marcela Ruiz', dmSearchNew: 'bo',
    supplierName: 'Distribuidora Central S.A.', notes: 'Entrega martes y jueves. Pedido mínimo 2 cajas.',
  },
  en: {
    cookieOk: 'Got it', urgent: 'Urgent — act today', why: 'Why?', approve: 'Approve',
    newBudget: 'New budget', cancel: 'Cancel', budgetTitle: 'Purchase budget',
    downloadPo: 'Download purchase order', generated: 'Purchase order generated', more: 'More analysis',
    moreActions: 'More actions', sendPo: 'Send order', logArrival: 'Log arrival', confirmArrival: 'Confirm arrival',
    newOrder: 'New order', erp: 'Export to ERP', importOrders: 'Import orders', close: 'Close',
    addRule: 'Add a rule', addChain: 'Add a chain', addLevel: 'Add level', chainName: 'Large purchases',
    inbox: 'Orders to approve', addSupplier: 'Add supplier', priceBreaks: 'Price breaks',
    legal: '/en/commercial-terms', search: 'Search for a person…', firstTime: 'Write to them for the first time',
    message: 'Has this week’s order arrived? I need it for Friday’s count.',
    dmPartner: 'Diego Fallas', dmSearchNew: 'mar',
    supplierName: 'Central Distributors Inc.', notes: 'Delivers Tuesday and Thursday. Minimum order 2 boxes.',
  },
}
T.pt = ptOf(T.es)

const sizes = {}
const failures = []

async function shot(page, lang, name, opts) {
  try {
    sizes[`${lang}/${name}`] = await capture(page, lang, name, opts)
    console.log('ok  ', lang, name, sizes[`${lang}/${name}`])
  } catch (e) {
    failures.push(`${lang}/${name}: ${e.message.split('\n')[0]}`)
    console.log('FAIL', lang, name, e.message.split('\n')[0])
  }
}

/** Run one step; a failure is reported and the run goes on. */
async function step(label, fn) {
  try { await fn() } catch (e) {
    failures.push(`${label}: ${e.message.split('\n')[0]}`)
    console.log('FAIL', label, e.message.split('\n')[0])
  }
}

async function dismissCookie(page, t) {
  const b = page.getByRole('button', { name: t.cookieOk, exact: true })
  if (await b.count()) await b.first().click().catch(() => {})
}

async function compras(app, lang, t) {
  const { page } = app
  await app.go('/compras', { wait: 2500 })
  await dismissCookie(page, t)
  await page.getByText(t.urgent).first().waitFor({ timeout: 90_000 }).catch(() => {})
  await settle(page, 2500)
  await page.evaluate(() => window.scrollTo(0, 0))
  await shot(page, lang, 'panel-de-compras-01-pantalla')

  await step(`${lang} why`, async () => {
    const why = page.getByRole('button', { name: t.why }).first()
    // Mark the card BEFORE clicking: the button's label changes once open, so
    // the locator would re-resolve to the next card's button.
    await why.locator('xpath=ancestor::div[2]').evaluate(el => el.setAttribute('data-why-card', '1'))
    await page.locator('[data-why-card] button').first().click()
    await page.waitForTimeout(1000)
    await shot(page, lang, 'panel-de-compras-02-por-que', { selector: '[data-why-card]' })
    await page.getByRole('button', { name: t.why === 'Why?' ? 'Hide details' : 'Ocultar detalles' }).first().click()
  })

  await step(`${lang} budget`, async () => {
    await page.getByRole('button', { name: t.newBudget }).first().click()
    await page.waitForTimeout(800)
    await shot(page, lang, 'panel-de-compras-05-presupuesto', { selector: `section[aria-label="${t.budgetTitle}"]` })
    await page.locator(`section[aria-label="${t.budgetTitle}"]`).getByRole('button', { name: t.cancel, exact: true }).click()
  })

  await step(`${lang} cart`, async () => {
    const approve = page.getByRole('button', { name: t.approve, exact: true })
    await approve.first().click()
    await page.waitForTimeout(400)
    await approve.first().click()
    await settle(page, 2000)
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
    const cart = page.locator('[data-tour="hoy.cart"]')
    await cart.scrollIntoViewIfNeeded()
    await page.evaluate(() => window.scrollBy(0, 400))
    await page.waitForTimeout(800)
    await shot(page, lang, 'panel-de-compras-03-carrito')
  })

  await step(`${lang} generate`, async () => {
    // Saving writes a real order: SKIP_GENERATE=es,en reuses the capture already on disk.
    if ((process.env.SKIP_GENERATE || '').split(',').includes(lang)) {
      await page.locator('[data-tour="hoy.cart"]').getByRole('button').first().click()  // "Limpiar"
      return
    }
    await page.locator('[data-tour="hoy.download"]').click()
    const head = page.getByText(t.generated, { exact: true }).last()
    await head.waitFor({ timeout: 30_000 })
    await settle(page, 1500)
    const box = head.locator('xpath=ancestor::div[2]')
    await box.evaluate(el => el.setAttribute('data-generated-box', '1'))
    await shot(page, lang, 'panel-de-compras-06-orden-generada', { selector: '[data-generated-box]' })
  })

  await step(`${lang} more`, async () => {
    // Let the "order saved" toast leave first: it would sit over the capture.
    await page.waitForTimeout(9000)
    const more = page.locator('[data-tour="hoy.more"] > button')
    if ((await more.getAttribute('aria-expanded')) !== 'true') await more.click()
    await page.waitForTimeout(1000)
    await page.locator('[data-tour="hoy.more"]').evaluate(el => el.scrollIntoView({ block: 'start' }))
    await page.waitForTimeout(800)
    await shot(page, lang, 'panel-de-compras-04-mas-analisis')
  })
}

async function pedidos(app, lang, t) {
  const { page } = app
  await app.go('/pedidos', { wait: 2500 })
  await dismissCookie(page, t)
  await page.locator('[data-tour="pedidos.table"]').waitFor({ timeout: 60_000 }).catch(() => {})
  await settle(page, 1500)
  await shot(page, lang, 'pedidos-01-lista')

  await step(`${lang} more-actions`, async () => {
    const btn = page.getByRole('button', { name: t.moreActions }).first()
    await btn.click()
    await page.waitForTimeout(600)
    const row = btn.locator('xpath=ancestor::tr[1]')
    await row.evaluate(el => el.setAttribute('data-shot-row', '1'))
    await shot(page, lang, 'pedidos-02-mas-acciones', { selector: '[data-shot-row]' })
    await btn.click()
  })

  await step(`${lang} receive`, async () => {
    const btn = page.getByRole('button', { name: new RegExp(`^(${t.logArrival}|${t.confirmArrival})$`) }).first()
    await btn.click()
    const dlg = page.locator('[role=dialog][aria-labelledby="po-reception-title"]')
    await dlg.locator('table').waitFor({ timeout: 20_000 })
    await page.waitForTimeout(500)
    await shot(page, lang, 'pedidos-03-recibir')
    await page.keyboard.press('Escape')
  })

  await step(`${lang} send`, async () => {
    await page.getByRole('button', { name: t.sendPo }).first().click()
    const dlg = page.getByRole('dialog').last()
    await dlg.waitFor({ timeout: 20_000 })
    await page.waitForTimeout(600)
    await shot(page, lang, 'pedidos-04-enviar')
    await dlg.getByRole('button', { name: t.cancel, exact: true }).click()
  })

  await step(`${lang} manual`, async () => {
    await page.getByRole('button', { name: t.newOrder, exact: true }).click()
    const sel = page.locator('select').filter({ has: page.locator('option[value=""]') }).first()
    await sel.waitFor({ timeout: 20_000 })
    const opts = await sel.locator('option').count()
    if (opts > 1) await sel.selectOption({ index: 1 })
    await page.locator('input[placeholder="SKU-001"]').first().fill('SKU-003')
    await page.locator('input[type=number]').nth(0).fill('120')
    await page.locator('input[type=number]').nth(1).fill('1850')
    await page.waitForTimeout(500)
    await shot(page, lang, 'pedidos-05-nueva-orden')
    await page.getByRole('button', { name: t.cancel, exact: true }).click()
  })

  await step(`${lang} erp`, async () => {
    await page.getByRole('button', { name: t.erp }).click()
    const dlg = page.locator('[role=dialog][aria-modal="true"]').last()
    await dlg.waitFor({ timeout: 20_000 })
    await settle(page, 1200)
    const box = dlg.locator('input[type=checkbox]')
    if (await box.count()) await box.first().check()
    await page.waitForTimeout(400)
    await shot(page, lang, 'pedidos-06-erp')
    await dlg.getByRole('button', { name: t.close, exact: true }).last().click()
  })

  await step(`${lang} import`, async () => {
    await page.getByRole('button', { name: t.importOrders }).click()
    await page.waitForTimeout(1500)
    await shot(page, lang, 'pedidos-07-importar')
    await page.keyboard.press('Escape')
    const close = page.getByRole('button', { name: t.close, exact: true })
    if (await close.count()) await close.last().click().catch(() => {})
  })

}

async function aprobaciones(app, lang, t) {
  const { page } = app
  await app.go('/aprobaciones', { wait: 2500 })
  await dismissCookie(page, t)
  await settle(page, 1500)
  // Clipped above the cost-centre card's error line when the Rust API is not
  // running in this environment (it answers 404 there).
  await step(`${lang} approvals top`, async () => {
    const errTop = await page.evaluate(() => {
      const el = [...document.querySelectorAll('p[role=alert]')][0]
      return el ? el.getBoundingClientRect().top : null
    })
    const { join } = await import('node:path')
    const { OUT_ROOT } = await import('./lib.mjs')
    const height = errTop ? Math.min(900, Math.floor(errTop) - 12) : 900
    const buf = await page.screenshot({ path: join(OUT_ROOT, lang, 'aprobaciones-01-pantalla.png'), clip: { x: 0, y: 0, width: 1440, height } })
    sizes[`${lang}/aprobaciones-01-pantalla`] = [buf.readUInt32BE(16), buf.readUInt32BE(20)]
    console.log('ok  ', lang, 'aprobaciones-01-pantalla', sizes[`${lang}/aprobaciones-01-pantalla`])
  })

  await step(`${lang} rule`, async () => {
    const card = page.getByText(t.addRule, { exact: true }).locator('xpath=ancestor::div[1]')
    const inputs = card.locator('input[type=number]')
    await inputs.nth(0).fill('2000000')
    await inputs.nth(1).fill('3000000')
    await card.evaluate(el => el.setAttribute('data-rule-card', '1'))
    await page.waitForTimeout(400)
    await shot(page, lang, 'aprobaciones-02-regla', { selector: '[data-rule-card]' })
    await inputs.nth(0).fill('')
    await inputs.nth(1).fill('')
  })

  await step(`${lang} chain`, async () => {
    await page.getByRole('button', { name: t.addChain, exact: true }).click()
    const draft = page.getByRole('heading', { name: t.addChain, level: 3 }).locator('xpath=ancestor::div[1]')
    await draft.locator('input').first().fill(t.chainName)
    await draft.locator('input[type=number]').first().fill('5000000')
    await draft.getByRole('button', { name: t.addLevel, exact: true }).click()
    await draft.evaluate(el => el.setAttribute('data-chain-draft', '1'))
    await page.waitForTimeout(400)
    await shot(page, lang, 'aprobaciones-03-cadena', { selector: '[data-chain-draft]' })
    await draft.getByRole('button', { name: t.cancel, exact: true }).click()
  })
}

async function proveedores(app, lang, t) {
  const { page } = app
  await app.go('/proveedores', { wait: 2500 })
  await dismissCookie(page, t)
  await settle(page, 1500)
  await shot(page, lang, 'proveedores-01-lista')

  await step(`${lang} supplier form`, async () => {
    await page.locator('[data-tour="sup.add"]').first().click()
    await page.locator('input[name=supplier_name]').fill(t.supplierName)
    await page.locator('input[name=supplier_email]').fill('compras@centralsa.com')
    await page.locator('select[name=supplier_payment_terms]').selectOption({ index: 3 })
    await page.locator('input[name=supplier_lead_time_days]').fill('12')
    await page.locator('input[name=supplier_review_period_days]').fill('7')
    await page.locator('textarea[name=supplier_notes]').fill(t.notes)
    await page.waitForTimeout(400)
    await page.evaluate(() => window.scrollTo(0, 0))
    await shot(page, lang, 'proveedores-02-formulario')
    await page.getByRole('button', { name: t.cancel, exact: true }).first().click()
  })

  await step(`${lang} price breaks`, async () => {
    const btn = page.locator(`button[aria-label^="${t.priceBreaks}:"]`).first()
    await btn.click()
    await settle(page, 1200)
    const row = btn.locator('xpath=ancestor::tr[1]')
    await row.evaluate(el => { el.setAttribute('data-pb-row', '1'); el.nextElementSibling?.setAttribute('data-pb-body', '1') })
    await page.locator('[data-pb-body]').scrollIntoViewIfNeeded()
    // The row and its expansion are two <tr>: wrap both in one capture box.
    const box = await page.evaluate(() => {
      const a = document.querySelector('[data-pb-row]').getBoundingClientRect()
      const b = document.querySelector('[data-pb-body]').getBoundingClientRect()
      return { x: Math.min(a.left, b.left), y: a.top, width: Math.max(a.right, b.right) - Math.min(a.left, b.left), height: b.bottom - a.top }
    })
    const { join } = await import('node:path')
    const { OUT_ROOT } = await import('./lib.mjs')
    const buf = await page.screenshot({ path: join(OUT_ROOT, lang, 'proveedores-03-escalas.png'), clip: box })
    sizes[`${lang}/proveedores-03-escalas`] = [buf.readUInt32BE(16), buf.readUInt32BE(20)]
    console.log('ok  ', lang, 'proveedores-03-escalas')
  })

  await app.go('/proveedores/scorecard', { wait: 2500 })
  await settle(page, 1500)
  await shot(page, lang, 'scorecard-01-tabla')
}

async function legal(app, lang, t) {
  const { page } = app
  await app.go(t.legal, { wait: 2500 })
  await dismissCookie(page, t)
  await settle(page, 1000)
  await shot(page, lang, 'condiciones-comerciales-01-pagina')
  await step(`${lang} legal body`, async () => {
    await page.locator('.lg-body').scrollIntoViewIfNeeded()
    await page.evaluate(() => window.scrollBy(0, -40))
    await page.waitForTimeout(600)
    await shot(page, lang, 'condiciones-comerciales-02-secciones')
  })
}

async function mensajes(app, lang, t) {
  const { page } = app
  await app.go('/mensajes', { wait: 2500 })
  await dismissCookie(page, t)
  await settle(page, 1500)
  const search = page.getByPlaceholder(t.search)

  await step(`${lang} thread`, async () => {
    // Open the conversation with the analyst teammate; write once if it is empty.
    // The seeded thread: es demo <-> Marcela (compras@), en demo <-> Diego (bodega@).
    await search.fill(t.dmPartner)
    await page.waitForTimeout(800)
    await page.getByText(t.dmPartner).first().click()
    await settle(page, 1500)
    const input = page.locator('input[name=dm_body]')
    const bubbles = await page.locator('.msg-prose').count()
    if (bubbles === 0) {
      await input.fill(t.message)
      await input.press('Enter')
      await settle(page, 1500)
    }
    await search.fill('')
    await page.waitForTimeout(800)
    await shot(page, lang, 'mensajes-01-pantalla')
  })

  await step(`${lang} search`, async () => {
    await search.fill(t.dmSearchNew)
    await page.waitForTimeout(1000)
    const box = await search.locator('xpath=ancestor::div[3]').boundingBox()
    const { join } = await import('node:path')
    const { OUT_ROOT } = await import('./lib.mjs')
    const buf = await page.screenshot({ path: join(OUT_ROOT, lang, 'mensajes-02-buscar.png'),
      clip: { x: box.x, y: box.y, width: box.width, height: 300 } })
    sizes[`${lang}/mensajes-02-buscar`] = [buf.readUInt32BE(16), buf.readUInt32BE(20)]
    console.log('ok  ', lang, 'mensajes-02-buscar')
    await search.fill('')
  })
}

const langs = process.argv[2] ? [process.argv[2]] : ['es', 'en']
for (const lang of langs) {
  const t = T[lang]
  const app = await openApp({ lang })
  try {
    // ONLY=mensajes,legal runs just those sections.
    const only = (process.env.ONLY || '').split(',').filter(Boolean)
    for (const [label, fn] of [['compras', compras], ['pedidos', pedidos], ['aprobaciones', aprobaciones],
                               ['proveedores', proveedores], ['legal', legal], ['mensajes', mensajes]]) {
      if (only.length && !only.includes(label)) continue
      await step(`${lang} ${label}`, () => fn(app, lang, t))
    }
  } finally {
    await app.close()
  }
}
console.log('\nSIZES ' + JSON.stringify(sizes))
if (failures.length) console.log('\nFAILURES\n' + failures.join('\n'))
