// Captures for the help-center section "tutorial-datos-y-analisis"
// (Frontend/src/i18n/docs/tutorial-analisis.ts), taken from the real app against
// the seeded demo tenant. Run from Frontend/:
//
//   node scripts/docs-shots/tutorial-analisis.mjs            # every page, es + en
//   node scripts/docs-shots/tutorial-analisis.mjs pronosticos es
//
// Each page's block opens its own screen and prints the [w, h] of every PNG:
// that pair is the `size` of the page's `img` block.
import { openApp, capture, settle } from './lib.mjs'

const PAGES = {}

// ── mis-ventas ────────────────────────────────────────────────────────────
{
async function shoot_mis_ventas(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/ventas', { wait: 2500 })
  await p.locator('[data-tour="qs.steps"]').waitFor({ timeout: 60_000 }).catch(() => {})
  await settle(p, 800)
  out['mis-ventas-01-subir'] = await capture(p, lang, 'mis-ventas-01-subir')

  await p.locator('[data-tour="qs.options"] > summary').click()
  await settle(p, 500)
  await p.locator('[data-tour="qs.options"]').evaluate(el => el.scrollIntoView({ block: 'start' }))
  await settle(p, 300)
  out['mis-ventas-02-opciones'] = await capture(p, lang, 'mis-ventas-02-opciones')
  await p.locator('[data-tour="qs.options"] > summary').click()

  // A small file whose product column has a name StockAI cannot be sure of, so
  // the wizard stops at step 2 (a certain reading would start training at once).
  // Nothing past step 2 is clicked: no training is launched.
  const { writeFileSync, mkdtempSync } = await import('node:fs')
  const { join } = await import('node:path')
  const { tmpdir } = await import('node:os')
  const dir = mkdtempSync(join(tmpdir(), 'docs-shots-'))
  const file = join(dir, lang === 'es' ? 'ventas_tutorial.csv' : 'sales_tutorial.csv')
  const rows = ['Clave,Fecha,Unidades,Precio lista']
  const start = new Date('2026-01-05T00:00:00Z')
  for (let d = 0; d < 120; d++) {
    const day = new Date(start.getTime() + d * 86_400_000).toISOString().slice(0, 10)
    rows.push(`A-100,${day},${10 + (d % 7)},4.50`, `B-200,${day},${3 + (d % 3)},12.00`)
  }
  writeFileSync(file, rows.join('\n'))
  try {
    const tabUpload = p.getByRole('button', { name: L('Subir archivo nuevo', 'Upload a new file') })
    if (await tabUpload.count()) await tabUpload.click()
    await p.locator('input[type=file]').first().setInputFiles(file)
    await p.waitForFunction(() => /Confirma tus columnas|Confirm your columns|Leímos|We read|Revisamos|We checked/.test(document.body.innerText), null, { timeout: 120_000 })
    await settle(p, 2000)
    if (/El sistema está aprendiendo|The system is learning/.test(await p.locator('body').innerText())) {
      console.error('mis-ventas: the wizard skipped to training; captures 03/04 not taken')
      return out
    }
    out['mis-ventas-03-columnas'] = await capture(p, lang, 'mis-ventas-03-columnas')
    const adv = p.getByRole('button', { name: L('Ver todas las columnas (avanzado)', 'Show all columns (advanced)') })
    if (await adv.count()) { await adv.click(); await settle(p, 600) }
    const firstSelect = p.locator('select').first()
    await firstSelect.evaluate(el => el.scrollIntoView({ block: 'center' }))
    await settle(p, 400)
    out['mis-ventas-04-columnas-avanzado'] = await capture(p, lang, 'mis-ventas-04-columnas-avanzado')
  } catch (e) { console.error('mis-ventas-03/04', e.message) }
  return out
}

PAGES['mis-ventas'] = shoot_mis_ventas
}

// ── archivos ──────────────────────────────────────────────────────────────
{
async function shoot_archivos(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/archivos', { wait: 2500 })
  await p.locator('[data-tour="data.item"]').waitFor({ timeout: 60_000 }).catch(() => {})
  // Open the first file source (the database icon marks SQL ones; prefer a file).
  const all = p.locator('div[style*="overflow-y: auto"] > button')
  const n = await all.count()
  let sqlIdx = -1, fileIdx = -1
  const texts = await all.allInnerTexts()
  texts.forEach((txt, i) => {
    if (/postgresql|mysql|mssql|oracle|mongodb/i.test(txt)) { if (sqlIdx < 0) sqlIdx = i }
    else if (fileIdx < 0) fileIdx = i
  })
  const demo = texts.findIndex(x => /Ventas Demo/i.test(x))
  if (demo >= 0) fileIdx = demo
  await all.nth(Math.max(0, fileIdx)).click()
  await settle(p, 2500)
  out['archivos-01-pantalla'] = await capture(p, lang, 'archivos-01-pantalla')

  const tab = async (es, en) => { await p.getByRole('button', { name: L(es, en), exact: true }).click(); await settle(p, 2500) }
  try {
    await p.getByRole('button', { name: /^(Análisis|Analysis)$/ }).click()
    await settle(p, 2500)
    // Pick the three columns explicitly (date, quantity, product), then analyse.
    await p.waitForFunction(() => (document.querySelector('#analysis-date-col')?.options.length ?? 0) > 2, null, { timeout: 60_000 })
    const pick = async (id, re) => {
      const v = await p.locator(id).locator('option').evaluateAll((os, src) => {
        const r = new RegExp(src, 'i'); const o = os.find(o => r.test(o.value)); return o ? o.value : null
      }, re)
      if (v) await p.locator(id).selectOption(v)
    }
    await pick('#analysis-date-col', '^(fecha|date)$'); await pick('#analysis-target-col', '^(cantidad|ventas|demand|unidades)$')
    await pick('#analysis-sku-col', '^(sku|clave)$')
    await p.getByRole('button', { name: L('Analizar', 'Analyze'), exact: true }).click()
    await p.getByText(L('Haz clic en una fila', 'Click a row')).waitFor({ timeout: 360_000 })
    await settle(p, 1000)
    out['archivos-04-analisis'] = await capture(p, lang, 'archivos-04-analisis')
  } catch (e) { console.error('archivos-04', e.message) }

  try {
    // The in-browser editor on the 21,640-row demo file freezes the tab: edit a small file.
    const small = texts.findIndex(x => /tutorial/i.test(x))
    if (small >= 0) { await all.nth(small).click(); await settle(p, 2000) }
    await tab('Editar columnas y filas', 'Edit columns and rows')
    out['archivos-03-editar'] = await capture(p, lang, 'archivos-03-editar')
  } catch (e) { console.error('archivos-03', e.message) }
  await p.locator('[data-tour="data.new"]').click()
  await settle(p, 800)
  out['archivos-02-nueva-fuente'] = await capture(p, lang, 'archivos-02-nueva-fuente')
  await p.locator('[data-tour="data.new"]').click()

  if (sqlIdx >= 0) {
    await all.nth(sqlIdx).click()
    await settle(p, 2500)
    out['archivos-05-sql'] = await capture(p, lang, 'archivos-05-sql')
  } else {
    console.error('archivos-05: no database source in this tenant')
  }
  return out
}

PAGES['archivos'] = shoot_archivos
}

// ── pronosticos ───────────────────────────────────────────────────────────
{
async function shoot_pronosticos(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  const tabBtn = (es, en) => p.getByRole('button', { name: L(es, en), exact: true }).or(p.getByRole('tab', { name: L(es, en), exact: true })).first()
  const view = async (es, en) => {
    const b = p.getByRole('radio', { name: L(es, en) }).or(p.getByRole('button', { name: L(es, en), exact: true })).or(p.getByRole('tab', { name: L(es, en), exact: true })).first()
    await b.click(); await settle(p, 1500)
  }
  await app.go('/pronosticos', { wait: 3000 })
  await p.locator('[data-tour="skus.header"]').waitFor({ timeout: 90_000 }).catch(() => {})
  await view('Vista comprador', 'Buyer view').catch(() => {})
  await settle(p, 2500)
  out['pronosticos-01-comprador'] = await capture(p, lang, 'pronosticos-01-comprador')

  await tabBtn('Cómo se vende', 'How it sells').click(); await settle(p, 2000)
  out['pronosticos-02-como-se-vende'] = await capture(p, lang, 'pronosticos-02-como-se-vende')
  await tabBtn('Inventario', 'Inventory').click(); await settle(p, 1500)
  out['pronosticos-03-inventario'] = await capture(p, lang, 'pronosticos-03-inventario')
  await tabBtn('Pronóstico', 'Forecast').click(); await settle(p, 1500)

  await view('Vista técnica', 'Technical view')
  await settle(p, 2500)
  out['pronosticos-04-tecnica'] = await capture(p, lang, 'pronosticos-04-tecnica')

  try {
    await p.getByRole('button', { name: L('Exportar', 'Export'), exact: true }).first().click()
    await settle(p, 500)
    out['pronosticos-05-exportar'] = await capture(p, lang, 'pronosticos-05-exportar')
    await p.keyboard.press('Escape')
    await p.mouse.click(5, 300)
    await settle(p, 300)
  } catch (e) { console.error('pronosticos-05', e.message) }

  try {
    await p.locator('[data-tour="skus.compare"]').click()
    await settle(p, 2000)
    // Add one more run to the comparison when the picker offers one.
    const add = p.getByLabel(L('Agregar una actualización', 'Add an update'))
    if (await add.count()) {
      const opts = await add.locator('option').evaluateAll(os => os.map(o => o.value).filter(Boolean))
      if (opts.length) { await add.selectOption(opts[0]); await settle(p, 3000) }
    }
    out['pronosticos-06-comparar'] = await capture(p, lang, 'pronosticos-06-comparar')
    await p.locator('[data-tour="skus.compare"]').click()
  } catch (e) { console.error('pronosticos-06', e.message) }
  // Leave the viewer on the default view for the next visit.
  await view('Vista comprador', 'Buyer view').catch(() => {})
  return out
}

PAGES['pronosticos'] = shoot_pronosticos
}

// ── precision ─────────────────────────────────────────────────────────────
{
async function shoot_precision(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/precision', { wait: 2500 })
  await p.waitForSelector('[data-testid="precision-session"]', { timeout: 60_000 }).catch(() => {})
  // Prefer a run that has something to compare: walk the runs until a verdict shows.
  const values = await p.locator('[data-testid="precision-session"] option').evaluateAll(os => os.map(o => o.value)).catch(() => [])
  for (const v of values.slice(0, 12)) {
    if (await p.locator('[data-testid="precision-verdict"]').count()) break
    await p.selectOption('[data-testid="precision-session"]', v)
    await settle(p, 1500)
  }
  out['precision-01-pantalla'] = await capture(p, lang, 'precision-01-pantalla')
  if (await p.locator('table tbody tr').count()) {
    await p.locator('table tbody tr').first().click(); await settle(p, 600)
    out['precision-02-producto'] = await capture(p, lang, 'precision-02-producto')
  }
  try {
    await p.getByRole('button', { name: new RegExp(L('archivos frente a este pronóstico', 'files against this forecast')) }).click()
    await settle(p, 600)
    await p.locator('[data-testid="precision-files"]').scrollIntoViewIfNeeded()
    out['precision-03-archivos'] = await capture(p, lang, 'precision-03-archivos')
  } catch (e) { console.error('precision-03', e.message) }
  try {
    const bt = p.locator('#precision-backtest').locator('xpath=..')
    out['precision-04-prueba-historica'] = await capture(p, lang, 'precision-04-prueba-historica', { selector: '#precision-backtest >> xpath=..' })
  } catch (e) { console.error('precision-04', e.message) }
  return out
}

PAGES['precision'] = shoot_precision
}

// ── plan-de-demanda ───────────────────────────────────────────────────────
{
async function shoot_plan_de_demanda(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/plan-de-demanda', { wait: 2000 })
  const openBtn = () => p.getByRole('button', { name: L('Ver detalle', 'View details') })
  // The screen's own data: make sure two versions exist so details and the comparison have something to show.
  for (let i = 0; i < 2 && (await openBtn().count()) < 2; i++) {
    const n = await openBtn().count()
    await p.getByLabel(L('Nota (opcional)', 'Note (optional)')).fill(L('Versión de ejemplo del tutorial', 'Tutorial example version'))
    await p.getByRole('button', { name: L('Guardar versión', 'Save version') }).click()
    await p.waitForFunction(k => document.querySelectorAll('button[aria-expanded]').length > k, n, { timeout: 30_000 }).catch(() => {})
    await settle(p, 800)
    // Close the opened detail so the list screenshot stays clean.
    const close = p.getByRole('button', { name: L('Cerrar', 'Close'), exact: true })
    if (await close.count()) { await close.first().click(); await settle(p, 300) }
  }
  await p.getByLabel(L('Nombre', 'Name'), { exact: true }).fill(L('Plan noviembre — revisión comercial', 'November plan — sales review')).catch(() => {})
  await p.evaluate(() => window.scrollTo(0, 0))
  out['plan-de-demanda-01-pantalla'] = await capture(p, lang, 'plan-de-demanda-01-pantalla')
  await p.getByLabel(L('Nombre', 'Name'), { exact: true }).fill('').catch(() => {})
  try {
    await openBtn().first().click()
    await settle(p, 1500)
    const h = p.getByRole('heading', { level: 2, name: new RegExp(L('Versión «', 'Version "')) })
    await h.scrollIntoViewIfNeeded()
    await p.evaluate(() => window.scrollBy(0, -80))
    await settle(p, 300)
    out['plan-de-demanda-02-detalle'] = await capture(p, lang, 'plan-de-demanda-02-detalle')
    const ta = p.getByLabel(L('Comentario', 'Comment'))
    await ta.fill(L('Revisado con ventas: subimos la línea de limpieza por la promoción.', 'Reviewed with sales: cleaning line raised for the promotion.'))
    await ta.scrollIntoViewIfNeeded()
    await p.evaluate(() => window.scrollBy(0, 200))
    await settle(p, 300)
    out['plan-de-demanda-03-aprobacion'] = await capture(p, lang, 'plan-de-demanda-03-aprobacion')
    await ta.fill('')
  } catch (e) { console.error('plan-02/03', e.message) }
  try {
    await p.getByRole('button', { name: L('Comparar', 'Compare'), exact: true }).click()
    await settle(p, 1200)
    await p.evaluate(() => window.scrollTo(0, document.body.scrollHeight))
    await settle(p, 300)
    out['plan-de-demanda-04-comparar'] = await capture(p, lang, 'plan-de-demanda-04-comparar')
  } catch (e) { console.error('plan-04', e.message) }
  return out
}

PAGES['plan-de-demanda'] = shoot_plan_de_demanda
}

// ── escenarios ────────────────────────────────────────────────────────────
{
async function shoot_escenarios(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/escenarios', { wait: 2500 })
  await p.locator('[data-tour="sc.builder"]').waitFor({ timeout: 60_000 }).catch(() => {})
  await settle(p, 800)
  out['escenarios-01-pantalla'] = await capture(p, lang, 'escenarios-01-pantalla')
  // Two rules: demand +40% and a 7-day supplier delay, then simulate.
  await p.getByRole('button', { name: L('Agregar regla', 'Add rule') }).click()
  await p.getByLabel(L('Tipo de regla', 'Rule type')).nth(1).selectOption('supplier_delay')
  await p.getByRole('button', { name: L('Simular', 'Simulate'), exact: true }).click()
  await p.locator('[data-tour="sc.compare"]').waitFor({ timeout: 120_000 })
  await settle(p, 1000)
  out['escenarios-02-resultado'] = await capture(p, lang, 'escenarios-02-resultado')
  await p.locator('[data-tour="sc.changes"]').evaluate(el => el.scrollIntoView({ block: 'start' }))
  await settle(p, 400)
  out['escenarios-03-productos'] = await capture(p, lang, 'escenarios-03-productos', { selector: '[data-tour="sc.changes"]' })
  return out
}

PAGES['escenarios'] = shoot_escenarios
}

// ── impacto ───────────────────────────────────────────────────────────────
{
async function shoot_impacto(app, lang, capture, settle) {
  const p = app.page
  const out = {}
  await app.go('/impacto', { wait: 2500 })
  await p.locator('[data-tour="roi.hero"]').waitFor({ timeout: 60_000 }).catch(() => {})
  out['impacto-01-pantalla'] = await capture(p, lang, 'impacto-01-pantalla')
  const target = (await p.locator('[data-tour="roi.adoption"]').count()) ? '[data-tour="roi.adoption"]' : '[data-tour="roi.monthly"]'
  await p.locator(target).scrollIntoViewIfNeeded().catch(() => {})
  await p.locator(target).evaluate(el => el.scrollIntoView({ block: 'start' })).catch(() => {})
  await settle(p, 400)
  out['impacto-02-adopcion'] = await capture(p, lang, 'impacto-02-adopcion')
  // The what-if replay card (2026-11-09): computed on demand, so wait for its table.
  const whatIf = p.locator('[data-tour="roi.what_if"]')
  if (await whatIf.count()) {
    await whatIf.locator('table').first().waitFor({ timeout: 120_000 }).catch(() => {})
    // The card is taller than the screen and sits in a scroll container that
    // clips an element capture: bring its top to the top and take the viewport.
    await whatIf.evaluate(el => el.scrollIntoView({ block: 'start' })).catch(() => {})
    await settle(p, 800)
    out['impacto-03-simulacion'] = await capture(p, lang, 'impacto-03-simulacion')
  }
  return out
}

PAGES['impacto'] = shoot_impacto
}

// ── historial ─────────────────────────────────────────────────────────────
{
async function shoot_historial(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/historial', { wait: 2500 })
  await p.locator('tbody tr').first().waitFor({ timeout: 60_000 }).catch(() => {})
  out['historial-01-lista'] = await capture(p, lang, 'historial-01-lista')
  try {
    await p.getByTitle(L('Renombrar', 'Rename')).first().click()
    await p.getByLabel(L('Renombrar', 'Rename')).fill(L('Ventas octubre — revisión de compras', 'October sales — purchasing review'))
    await settle(p, 300)
    out['historial-02-renombrar'] = await capture(p, lang, 'historial-02-renombrar', { selector: 'table' })
    await p.keyboard.press('Escape')   // never saved
    await settle(p, 300)
  } catch (e) { console.error('historial-02', e.message) }
  try {
    await p.getByRole('button', { name: L('Archivar', 'Archive') }).first().click()
    await p.getByRole('dialog').waitFor({ timeout: 10_000 })
    await settle(p, 300)
    out['historial-03-archivar'] = await capture(p, lang, 'historial-03-archivar')
    await p.getByRole('dialog').getByRole('button', { name: L('Cancelar', 'Cancel') }).click()   // never archived
  } catch (e) { console.error('historial-03', e.message); await p.keyboard.press('Escape') }
  return out
}

PAGES['historial'] = shoot_historial
}

// ── asistente ─────────────────────────────────────────────────────────────
{
async function shoot_asistente(app, lang, capture, settle) {
  const p = app.page
  const L = (es, en) => (lang === 'es' ? es : en)
  const out = {}
  await app.go('/asistente', { wait: 3000 })
  await p.locator('[data-tour="an.start"]').waitFor({ timeout: 60_000 }).catch(() => {})
  await settle(p, 1500)
  out['asistente-01-pantalla'] = await capture(p, lang, 'asistente-01-pantalla')

  // A conversation: ask one of the suggested questions about the account.
  const off = await p.locator('[data-testid="assistant-provider-notice"]').count()
  try {
    if (!off) {
      // A suggested question about the account: clicking it sends it at once.
      await p.locator('[data-tour="an.start"] button').first().click()
      await p.locator('[data-testid="assistant-message"]').last().waitFor({ timeout: 120_000 })
      await p.waitForFunction(() => !document.querySelector('[role="log"][aria-busy="true"]'), null, { timeout: 120_000 }).catch(() => {})
      await settle(p, 1500)
      const last = p.locator('[data-testid="assistant-message"]').last()
      await last.hover()
      const star = last.locator('[data-testid="message-star"]')
      if (await star.count()) await star.click().catch(() => {})
      await last.hover()
      await settle(p, 800)
    } else {
      // No model: open an existing conversation if there is one.
      const item = p.locator('span[title]').filter({ hasNot: p.locator('input') }).first()
      await item.click().catch(() => {})
      await settle(p, 1500)
    }
    out['asistente-03-conversacion'] = await capture(p, lang, 'asistente-03-conversacion')
  } catch (e) { console.error('asistente-03', e.message) }

  try {
    await p.locator('[data-testid="assistant-tab-favorites"]').click()
    await settle(p, 1500)
    out['asistente-04-favoritos'] = await capture(p, lang, 'asistente-04-favoritos')
  } catch (e) { console.error('asistente-04', e.message) }

  // The admin's AI model screen: captured as it is, never saved.
  await app.go('/modelo-ia', { wait: 2500 })
  out['asistente-02-modelo-ia'] = await capture(p, lang, 'asistente-02-modelo-ia')
  return out
}

PAGES['asistente'] = shoot_asistente
}

const [only, onlyLang] = process.argv.slice(2)
for (const lang of onlyLang ? [onlyLang] : ['es', 'en']) {
  for (const [slug, shoot] of Object.entries(PAGES)) {
    if (only && only !== slug) continue
    const app = await openApp({ lang })
    try {
      // lib.mjs marks the known tours as seen; the upload wizard's tour is not
      // on its list yet, and it would cover the captures of /ventas.
      await app.context.addInitScript(() => {
        try {
          const k = 'fp_tours_seen', seen = JSON.parse(localStorage.getItem(k) || '[]')
          if (!seen.includes('quickStart-v4')) localStorage.setItem(k, JSON.stringify([...seen, 'quickStart-v4']))
        } catch { /* storage blocked */ }
      })
      // The one-time storage notice would sit over every capture: close it.
      await app.page.getByRole('button', { name: lang === 'es' ? 'Entendido' : 'Got it', exact: true })
        .first().click({ timeout: 5_000 }).catch(() => {})
      const sizes = await shoot(app, lang, capture, settle)
      console.log(lang, slug, JSON.stringify(sizes))
    } catch (e) {
      console.error(lang, slug, 'FAILED', e?.message || e)
    } finally {
      await app.close()
    }
  }
}
