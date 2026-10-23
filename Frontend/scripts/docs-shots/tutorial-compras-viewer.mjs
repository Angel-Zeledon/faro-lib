// Viewer-role captures for the help center's "tutorial-compras" section, as the
// seeded read-only user bodega@faro.app. Run from Frontend/:
//   node scripts/docs-shots/tutorial-compras-viewer.mjs
// It clicks "Everything arrived" on one order, which the server refuses for a
// viewer: the capture is that refusal, and nothing is saved.
import { openApp, capture } from './lib.mjs'
const T = {
  es: { ok: 'Entendido', urgent: 'Urgente — actúa hoy', ro: 'Tu rol no puede generar órdenes', log: 'Registrar llegada', all: 'Llegó todo completo' },
  en: { ok: 'Got it', urgent: 'Urgent — act today', ro: 'Your role cannot generate orders', log: 'Log arrival', all: 'Everything arrived' },
}
const sizes = {}
for (const lang of ['es', 'en']) {
  const t = T[lang]
  const v = await openApp({ lang, email: 'bodega@faro.app', password: 'demo1234' })
  await v.go('/compras', { wait: 3000 })
  await v.page.getByRole('button', { name: t.ok, exact: true }).click().catch(() => {})
  await v.page.getByText(t.urgent).first().waitFor({ timeout: 150000 })
  await v.page.waitForTimeout(2500)
  const ro = v.page.getByText(t.ro).first()
  await ro.locator('xpath=ancestor::div[2]').evaluate(el => el.setAttribute('data-ro-card', '1'))
  sizes[`${lang}/panel-de-compras-07-solo-lectura`] = await capture(v.page, lang, 'panel-de-compras-07-solo-lectura', { selector: '[data-ro-card]' })
  await v.go('/pedidos', { wait: 3000 })
  await v.page.getByText('OC-000001').first().waitFor({ timeout: 150000 })
  await v.page.getByRole('button', { name: t.log, exact: true }).first().click()
  const dlg = v.page.locator('[role=dialog][aria-labelledby="po-reception-title"]')
  await dlg.locator('table').waitFor({ timeout: 30000 })
  await dlg.getByRole('button', { name: t.all }).click()   // refused for a viewer: nothing is saved
  await v.page.waitForTimeout(2500)
  console.log(lang, 'dialog text:', (await dlg.innerText()).split('\n').slice(-4).join(' | '))
  sizes[`${lang}/pedidos-08-solo-lectura`] = await capture(v.page, lang, 'pedidos-08-solo-lectura', { selector: '[role=dialog][aria-labelledby="po-reception-title"]' })
  await v.close()
}
console.log(JSON.stringify(sizes))
