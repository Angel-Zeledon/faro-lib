// Viewer-role captures for the help center's "tutorial-compras" section, as the
// seeded read-only user bodega@faro.app. Run from Frontend/:
//   node scripts/docs-shots/tutorial-compras-viewer.mjs
// Pedidos is not captured for this role: since 2026-10-23 a viewer is not
// offered "Log arrival" or "Send order" at all, so there is no refusal to show.
import { openApp, capture, ptOf, say } from './lib.mjs'
const T = {
  es: { ok: 'Entendido', urgent: 'Urgente — actúa hoy', ro: 'Tu rol no puede generar órdenes' },
  en: { ok: 'Got it', urgent: 'Urgent — act today', ro: 'Your role cannot generate orders' },
}
T.pt = ptOf(T.es)
const sizes = {}
for (const lang of process.argv[2] ? [process.argv[2]] : ['es', 'en']) {
  const t = T[lang]
  const v = await openApp({ lang, email: 'bodega@faro.app', password: 'demo1234' })
  await v.go('/compras', { wait: 3000 })
  await v.page.getByRole('button', { name: t.ok, exact: true }).click().catch(() => {})
  await v.page.getByText(t.urgent).first().waitFor({ timeout: 150000 })
  await v.page.waitForTimeout(2500)
  const ro = v.page.getByText(t.ro).first()
  await ro.locator('xpath=ancestor::div[2]').evaluate(el => el.setAttribute('data-ro-card', '1'))
  sizes[`${lang}/panel-de-compras-07-solo-lectura`] = await capture(v.page, lang, 'panel-de-compras-07-solo-lectura', { selector: '[data-ro-card]' })
  await v.close()
}
console.log(JSON.stringify(sizes))
