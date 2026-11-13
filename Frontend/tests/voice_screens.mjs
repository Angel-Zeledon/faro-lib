// Voice mode — which screens it may open, against what the navigation draws.
// Dependency-free:
//
//   node Frontend/tests/voice_screens.mjs
//
// Owner, 2026-11-13: "abre el plan de demanda" failed on a company with no
// demand plan yet, because voice offered only the screens the nav draws and
// the nav waits for a first version. A screen hidden only because it is EMPTY
// (`drawnWhen` in components/layout/navItems.ts) works and says how to start,
// so voice opens it. A screen hidden by a DECISION (`visibleWhen`: the owner's
// "Mensajes only with teammates", the instance-operator gate) or by the role
// (`adminOnly`) stays out of voice too.
//
// The lists below are exact on purpose: a new rule on a screen changes one of
// them, and the test makes whoever adds it say which kind of hiding it is.
import { registerHooks, createRequire } from 'node:module'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const src = resolve(here, '../src')
const require = createRequire(import.meta.url)
const ts = require('typescript')

const asTs = file => ['.ts', '.tsx', '/index.ts'].map(ext => file + ext).find(existsSync)

// navItems.ts imports its icons from lucide-react; only their names matter here.
const ICONS = 'data:text/javascript,' + encodeURIComponent(
  'const Icon = () => null; export default new Proxy({}, { get: () => Icon });' +
  readFileSync(asTs(resolve(src, 'components/layout/navItems')), 'utf8')
    .match(/import \{([^}]*)\} from 'lucide-react'/)[1]
    .split(',').map(s => s.trim()).filter(Boolean)
    .map(name => `export const ${name} = Icon;`).join(''))

registerHooks({
  resolve(specifier, context, next) {
    if (specifier === 'lucide-react') return { url: ICONS, shortCircuit: true }
    let file = null
    if (specifier.startsWith('@/')) file = asTs(resolve(src, specifier.slice(2)))
    else if (specifier.startsWith('.') && /\.tsx?$/.test(context.parentURL ?? '') && !/\.[cm]?[jt]sx?$/.test(specifier)) {
      file = asTs(resolve(dirname(fileURLToPath(context.parentURL)), specifier))
    }
    if (file) return { url: pathToFileURL(file).href, shortCircuit: true }
    return next(specifier, context)
  },
  load(url, context, next) {
    if (url.endsWith('.ts') || url.endsWith('.tsx')) {
      const source = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false },
      }).outputText
      return { format: 'module', source, shortCircuit: true }
    }
    return next(url, context)
  },
})

const nav = await import(pathToFileURL(resolve(src, 'components/layout/navItems.ts')).href)
const { SCREENS, canSee, canReach, reachableScreens, canReachHref } = nav
const { UNKNOWN_FACTS } = await import(pathToFileURL(resolve(src, 'lib/tenantFacts.ts')).href)
const { resolveLocally } = await import(pathToFileURL(resolve(src, 'lib/voice/localIntent.ts')).href)
const { LOCAL_CONFIDENCE } = await import(pathToFileURL(resolve(src, 'lib/voice/contract.ts')).href)

let failures = 0
let passed = 0
const check = (name, ok, detail = '') => {
  if (ok) passed++
  else { failures++; console.error(`FAIL ${name}${detail ? `: ${detail}` : ''}`) }
}
const same = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort())
const hrefs = list => list.map(s => s.href)

// A company that has just signed up: one user, nothing trained, nothing saved.
const NEW_COMPANY = {
  suppliers: 0, completedSessions: 0, teammates: 0, demandPlans: 0,
  apiKeys: 0, webhooks: 0, schedules: 0, isInstanceOperator: false,
}
// The same company with a team, forecasts, suppliers, plans and keys.
const BUSY_COMPANY = {
  suppliers: 12, completedSessions: 4, teammates: 3, demandPlans: 2,
  apiKeys: 1, webhooks: 1, schedules: 1, isInstanceOperator: true,
}

// ── Every hidden-by-rule screen is classified ───────────────────────────────
// Empty-state screens: the nav waits for them to be used; voice does not.
const EMPTY_STATE = ['/proveedores', '/escenarios', '/historial', '/precision', '/plan-de-demanda',
  '/consenso', '/impacto', '/api']
// Decisions: neither the nav nor voice, while the rule fails.
const DECISION = ['/consenso', '/instalacion', '/actividad', '/mensajes']

check('drawnWhen is exactly the empty-state screens',
  same(SCREENS.filter(s => s.drawnWhen).map(s => s.href), EMPTY_STATE),
  JSON.stringify(SCREENS.filter(s => s.drawnWhen).map(s => s.href)))
check('visibleWhen is exactly the decisions',
  same(SCREENS.filter(s => s.visibleWhen).map(s => s.href), DECISION),
  JSON.stringify(SCREENS.filter(s => s.visibleWhen).map(s => s.href)))

// ── A new one-user company ─────────────────────────────────────────────────
for (const role of ['admin', 'analyst', 'viewer']) {
  const drawn = SCREENS.filter(s => canSee(s, role, NEW_COMPANY)).map(s => s.href)
  const voice = hrefs(reachableScreens(role, NEW_COMPANY))
  // The nav hides the empty screens...
  for (const p of ['/proveedores', '/escenarios', '/historial', '/precision', '/plan-de-demanda', '/impacto', '/api']) {
    check(`[${role}] new company: the nav does not draw ${p}`, !drawn.includes(p))
    // ...and voice opens them all the same.
    check(`[${role}] new company: voice reaches ${p}`, voice.includes(p))
  }
  // The owner's decisions hold for voice too.
  for (const p of ['/mensajes', '/actividad', '/consenso', '/instalacion']) {
    check(`[${role}] new company: voice does not reach ${p}`, !voice.includes(p))
  }
  // Voice never offers less than the nav draws.
  check(`[${role}] new company: everything drawn is reachable`, drawn.every(p => voice.includes(p)),
    JSON.stringify(drawn.filter(p => !voice.includes(p))))
}

// The role still decides: admin-only screens never reach an analyst or a viewer.
for (const role of ['analyst', 'viewer', undefined]) {
  const voice = hrefs(reachableScreens(role, BUSY_COMPANY))
  for (const p of SCREENS.filter(s => s.adminOnly).map(s => s.href)) {
    check(`[${role}] voice does not reach admin-only ${p}`, !voice.includes(p))
  }
}
check('admin of a new company reaches /usuarios', hrefs(reachableScreens('admin', NEW_COMPANY)).includes('/usuarios'))

// A company that has everything: the nav and voice agree on every screen.
for (const role of ['admin', 'analyst', 'viewer']) {
  const drawn = SCREENS.filter(s => canSee(s, role, BUSY_COMPANY)).map(s => s.href)
  check(`[${role}] busy company: voice offers exactly what the nav draws`,
    same(drawn, hrefs(reachableScreens(role, BUSY_COMPANY))))
}

// Unknown counts fail open, for both.
check('unknown facts: an admin reaches every screen',
  reachableScreens('admin', UNKNOWN_FACTS).length === SCREENS.length)
check('unknown facts: the nav draws every screen for an admin',
  SCREENS.every(s => canSee(s, 'admin', UNKNOWN_FACTS)))

// canSee is canReach plus the empty-state rule, never more permissive.
for (const facts of [NEW_COMPANY, BUSY_COMPANY, UNKNOWN_FACTS]) {
  for (const role of ['admin', 'analyst', 'viewer']) {
    for (const s of SCREENS) {
      if (canSee(s, role, facts) && !canReach(s, role, facts)) {
        check(`[${role}] ${s.href}: drawn but not reachable`, false)
      }
    }
  }
}

// ── What the local resolver then does with the list ────────────────────────
// The names as the Spanish UI shows them (translations.ts), for the screens
// that matter here.
const NAMES_ES = {
  '/compras': 'Panel de compras', '/pedidos': 'Pedidos', '/inventario': 'Inventario',
  '/proveedores': 'Proveedores', '/pronosticos': 'Pronósticos', '/escenarios': 'Escenarios',
  '/plan-de-demanda': 'Plan de demanda', '/impacto': 'Impacto', '/mensajes': 'Mensajes',
}
const toUi = list => list.filter(s => NAMES_ES[s.href]).map(s => ({ p: s.href, n: NAMES_ES[s.href] }))
const voiceEs = toUi(reachableScreens('admin', NEW_COMPANY))
const navEs = toUi(SCREENS.filter(s => canSee(s, 'admin', NEW_COMPANY)))

const go = (utterance, screens) => {
  const r = resolveLocally(utterance, 'es', [], screens)
  return r && r.confidence >= LOCAL_CONFIDENCE && r.steps.length === 1 && r.steps[0].op === 'navigate'
    ? r.steps[0].path : null
}
check('"abre el plan de demanda" opens it on a company with no plan',
  go('abre el plan de demanda', voiceEs) === '/plan-de-demanda', String(go('abre el plan de demanda', voiceEs)))
check('...which the nav-drawn list could not (the defect)', go('abre el plan de demanda', navEs) !== '/plan-de-demanda')
check('"ve a escenarios" opens it before the first forecast', go('ve a escenarios', voiceEs) === '/escenarios')
check('"abre proveedores" opens it with no supplier yet', go('abre proveedores', voiceEs) === '/proveedores')
check('"abre mensajes" does not open Mensajes for a company of one', go('abre mensajes', voiceEs) !== '/mensajes')

// ── Shortcuts outside the nav obey the same decision ───────────────────────
// The top bar's Mensajes icon and overflow entry (MessagesBadge,
// TopBarOverflowMenu) were drawn for a company of one, against the owner's
// rule; the model even clicked that icon in the eval.
check('top bar: no Mensajes for a company of one', canReachHref('/mensajes', 'admin', NEW_COMPANY) === false)
check('top bar: Mensajes with teammates', canReachHref('/mensajes', 'viewer', BUSY_COMPANY) === true)
check('top bar: Mensajes while the facts are unknown (fails open)', canReachHref('/mensajes', 'admin', UNKNOWN_FACTS) === true)
check('top bar: an unregistered path is not refused', canReachHref('/no-such-screen', 'viewer', NEW_COMPANY) === true)

if (failures) {
  console.error(`\n${failures} failed, ${passed} passed`)
  process.exit(1)
}
console.log(`${passed}/${passed} passed`)
