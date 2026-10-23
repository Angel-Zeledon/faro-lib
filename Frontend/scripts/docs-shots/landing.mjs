// The landing's screen tour and the help center's `shot` blocks: one capture
// per screen, in both languages, from the seeded demo tenant.
//
//   cd Frontend && node scripts/docs-shots/landing.mjs [es|en] [key ...]
//
// Writes Frontend/public/shot-<key>.png and shot-<key>-en.png at 1600x1000,
// device scale 2 (3200x2000), the size the landing and the PDF manual expect.
import { openApp, settle } from './lib.mjs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const PUBLIC = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'public')

// key -> where it is, and what to do before the capture (a tab to open).
const SCREENS = {
  panel: { path: '/compras' },
  inventory: { path: '/inventario' },
  pedidos: { path: '/pedidos' },
  mensajes: { path: '/mensajes' },
  ventas: { path: '/ventas' },
  configurar: { path: '/configurar-inventario' },
  proveedores: { path: '/proveedores' },
  scorecard: { path: '/proveedores/scorecard' },
  forecast: { path: '/pronosticos' },
  pattern: { path: '/pronosticos?view=tech', tab: /^(Cómo se vende|How it sells)$/ },
  escenarios: { path: '/escenarios' },
  impacto: { path: '/impacto' },
  asistente: { path: '/asistente' },
  historial: { path: '/historial' },
  usuarios: { path: '/usuarios' },
  cuenta: { path: '/mi-cuenta' },
  automatizacion: { path: '/automatizacion' },
  api: { path: '/api' },
  instalacion: { path: '/instalacion' },
  sync: { path: '/sincronizacion' },
}

const args = process.argv.slice(2)
const langs = args.filter(a => a === 'es' || a === 'en')
const keys = args.filter(a => a !== 'es' && a !== 'en')
for (const lang of langs.length ? langs : ['es', 'en']) {
  const app = await openApp({ lang, width: 1600, height: 1000 })
  for (const key of keys.length ? keys : Object.keys(SCREENS)) {
    const s = SCREENS[key]
    try {
      await app.go(s.path, { wait: 2500 })
      if (s.tab) {
        let tab = app.page.getByRole('tab', { name: s.tab }).first()
        if (!(await tab.count())) tab = app.page.getByRole('button', { name: s.tab }).first()
        if (await tab.count()) { await tab.click(); await settle(app.page, 2000) }
        else console.warn(`${lang}/${key}: tab not found`)
      }
      const file = join(PUBLIC, `shot-${key}${lang === 'en' ? '-en' : ''}.png`)
      await app.page.screenshot({ path: file })
      console.log(`${lang}/${key} ok`)
    } catch (e) {
      console.warn(`${lang}/${key} FAILED: ${e.message.split('\n')[0]}`)
    }
  }
  await app.close()
}
