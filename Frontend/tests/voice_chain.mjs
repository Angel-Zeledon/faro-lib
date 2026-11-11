// Voice mode — consecutive actions and app settings (owner, 2026-11-10: "en
// /inventario, «ve a configuración y ponme el modo dark»"). Dependency-free:
//
//   node Frontend/tests/voice_chain.mjs
//
// Covers splitCommand() (where a sentence is cut, and where it must NOT be:
// names with "y"/"and"/"e" in them), the zero-token setting intents in es/en/pt
// and the shape of a chained plan: each part resolved on the screen the
// previous one left.
import { registerHooks, createRequire } from 'node:module'
import { readFileSync, existsSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { dirname, resolve } from 'node:path'

const here = dirname(fileURLToPath(import.meta.url))
const require = createRequire(import.meta.url)
const ts = require('typescript')

registerHooks({
  resolve(specifier, context, next) {
    if (specifier.startsWith('.') && context.parentURL?.endsWith('.ts') && !/\.[cm]?[jt]s$/.test(specifier)) {
      const file = resolve(dirname(fileURLToPath(context.parentURL)), specifier + '.ts')
      if (existsSync(file)) return { url: pathToFileURL(file).href, shortCircuit: true }
    }
    return next(specifier, context)
  },
  load(url, context, next) {
    if (url.endsWith('.ts')) {
      const source = ts.transpileModule(readFileSync(fileURLToPath(url), 'utf8'), {
        compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022, verbatimModuleSyntax: false },
      }).outputText
      return { format: 'module', source, shortCircuit: true }
    }
    return next(url, context)
  },
})

const lib = pathToFileURL(resolve(here, '../src/lib/voice')).href
const { resolveLocally, splitCommand } = await import(`${lib}/localIntent.ts`)
const { LOCAL_CONFIDENCE, MAX_CHAIN_PARTS, SETTINGS_PATH } = await import(`${lib}/contract.ts`)
const { VOCABULARY } = await import(`${lib}/vocabulary.ts`)

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

const SCREENS = {
  es: [
    { p: '/compras', n: 'Panel de compras' }, { p: '/pedidos', n: 'Pedidos' }, { p: '/inventario', n: 'Inventario' },
    { p: '/proveedores', n: 'Proveedores' }, { p: '/configuracion', n: 'Configuración' },
    { p: '/mi-cuenta', n: 'Mi cuenta' }, { p: '/pronosticos', n: 'Pronósticos' },
  ],
  en: [
    { p: '/compras', n: 'Purchasing panel' }, { p: '/pedidos', n: 'Orders' }, { p: '/inventario', n: 'Inventory' },
    { p: '/proveedores', n: 'Suppliers' }, { p: '/configuracion', n: 'Settings' }, { p: '/mi-cuenta', n: 'My account' },
  ],
  pt: [
    { p: '/compras', n: 'Painel de compras' }, { p: '/pedidos', n: 'Pedidos' }, { p: '/inventario', n: 'Estoque' },
    { p: '/proveedores', n: 'Fornecedores' }, { p: '/configuracion', n: 'Configurações' },
    { p: '/mi-cuenta', n: 'Minha conta' },
  ],
}

// What /inventario shows (es), and what /proveedores shows after navigating.
const INVENTARIO = [
  { r: 'e1', k: 'link', n: 'Inventario' }, { r: 'e2', k: 'link', n: 'Configuración' },
  { r: 'e3', k: 'search', n: 'Buscar producto' }, { r: 'e4', k: 'heading', n: 'Granos y Cereales' },
  { r: 'e5', k: 'button', n: 'Editar', c: 'Arroz Diana 500g' }, { r: 'e6', k: 'button', n: 'Exportar CSV' },
]
const PROVEEDORES = [
  { r: 'e1', k: 'link', n: 'Proveedores' }, { r: 'e2', k: 'search', n: 'Buscar proveedor' },
  { r: 'e3', k: 'button', n: 'Nuevo proveedor' }, { r: 'e4', k: 'heading', n: 'Distribuidora Sur' },
]

const results = []
const check = (name, fn) => {
  let ok = false
  let got = ''
  try { const r = fn(); ok = r === true || (r && r.ok === true); got = r && r.got ? r.got : '' } catch (e) { got = String(e) }
  results.push({ name, ok, got })
}

// ── 1. Where a sentence is cut ──────────────────────────────────────────────
const SPLIT = [
  ['es', 've a configuración y ponme el modo dark', ['ve a configuración', 'ponme el modo dark']],
  ['es', 've a pedidos y luego abre proveedores', ['ve a pedidos', 'abre proveedores']],
  ['es', 'abre inventario, después baja hasta el final', ['abre inventario', 'baja hasta el final']],
  ['es', 'busca arroz y también exporta', ['busca arroz', 'exporta']],
  ['es', 've a proveedores entonces busca Acme', ['ve a proveedores', 'busca Acme']],
  ['es', 've a pedidos y dime cuánto vendí', ['ve a pedidos', 'dime cuánto vendí']],
  ['es', 've a inventario y luego por favor abre pedidos', ['ve a inventario', 'por favor abre pedidos']],
  // A model's `rest` is cut the same way (VoiceProvider.runSentence): one
  // press per button, each run on the screen the previous one left.
  ['es', 'pulsa «Nueva fuente de datos» y luego pulsa «Base de datos»',
    ['pulsa «Nueva fuente de datos»', 'pulsa «Base de datos»']],
  ['en', 'press «New Data Source» and then press «Database»', ['press «New Data Source»', 'press «Database»']],
  ['pt', 'clique em «Nova fonte de dados» e depois clique em «Banco de dados»',
    ['clique em «Nova fonte de dados»', 'clique em «Banco de dados»']],
  ['en', 'go to settings and switch to dark mode', ['go to settings', 'switch to dark mode']],
  ['en', 'open orders and then go to suppliers', ['open orders', 'go to suppliers']],
  ['en', 'go to inventory then scroll down', ['go to inventory', 'scroll down']],
  ['en', 'open suppliers after that search for Acme', ['open suppliers', 'search for Acme']],
  ['pt', 'vá para configurações e coloque o modo escuro', ['vá para configurações', 'coloque o modo escuro']],
  ['pt', 'abra pedidos e depois vá para fornecedores', ['abra pedidos', 'vá para fornecedores']],
  ['pt', 'abra o estoque então desce', ['abra o estoque', 'desce']],
  // Names and lists that contain the connector: never cut.
  ['es', 've a Granos y Cereales', ['ve a Granos y Cereales']],
  ['es', 'busca aceite y arroz', ['busca aceite y arroz']],
  ['es', 'aprueba el aceite y el arroz', ['aprueba el aceite y el arroz']],
  ['es', 'escribe veinte y cinco en cantidad', ['escribe veinte y cinco en cantidad']],
  ['es', 'busca Pan y Miel', ['busca Pan y Miel']],
  ['en', 'search for salt and pepper', ['search for salt and pepper']],
  ['en', 'show me Black and Decker drills', ['show me Black and Decker drills']],
  ['pt', 'busque arroz e feijão', ['busque arroz e feijão']],
  ['pt', 'abra Grãos e Cereais', ['abra Grãos e Cereais']],
  // Nothing before the connector: not a cut.
  ['es', 'y luego abre pedidos', ['y luego abre pedidos']],
  // Accents and case kept: the part is a slice of what was said.
  ['es', 'Ve a Configuración y escribe Ñandú Á', ['Ve a Configuración', 'escribe Ñandú Á']],
]
for (const [lang, u, want] of SPLIT) {
  check(`split [${lang}] "${u}"`, () => {
    const got = splitCommand(u, lang)
    return { ok: same(got, want), got: JSON.stringify(got) }
  })
}
check(`split: at most ${MAX_CHAIN_PARTS} parts, the last keeps the remainder`, () => {
  const got = splitCommand('ve a pedidos y abre proveedores y baja y sube y abre inventario y exporta', 'es')
  return {
    ok: got.length === MAX_CHAIN_PARTS && got[3] === 'sube y abre inventario y exporta',
    got: JSON.stringify(got),
  }
})
check('split: an empty command is one empty-safe part', () => same(splitCommand('   ', 'es'), ['']))
check('split: every language has connectors and starters', () =>
  ['es', 'en', 'pt'].every(l => VOCABULARY[l].chainConnectors.length && VOCABULARY[l].chainStarters.length))

// ── 2. App settings, zero tokens ────────────────────────────────────────────
const set = (key, value) => ({ op: 'setting', key, value })
const go = { op: 'navigate', path: SETTINGS_PATH }
const SETTINGS = [
  ['es', 'ponme el modo dark', [set('theme', 'dark')]],
  ['es', 'modo oscuro', [set('theme', 'dark')]],
  ['es', 'activa el modo noche', [set('theme', 'dark')]],
  ['es', 'pon el tema claro por favor', [set('theme', 'light')]],
  ['es', 'modo día', [set('theme', 'light')]],
  ['es', 'cambia el tema', [set('theme', 'toggle')]],
  ['es', 'cambia el theme', [set('theme', 'toggle')]],
  ['es', 've a cambiar el theme', [go, set('theme', 'toggle')]],
  ['es', 'llévame a poner el modo oscuro', [go, set('theme', 'dark')]],
  ['es', 'pon la app en inglés', [set('language', 'en')]],
  ['es', 'cambia el idioma a portugués', [set('language', 'pt')]],
  ['es', 'háblame en español', [set('language', 'es')]],
  ['es', 'cambia el idioma', [set('language', 'next')]],
  ['es', 'llévame a cambiar el idioma', [go, set('language', 'next')]],
  ['es', '¿me pones el modo oscuro?', [set('theme', 'dark')]],
  ['en', 'switch to Spanish', [set('language', 'es')]],
  ['en', 'dark mode', [set('theme', 'dark')]],
  ['en', 'turn on light mode', [set('theme', 'light')]],
  ['en', 'change the theme', [set('theme', 'toggle')]],
  ['en', 'change the language to Portuguese', [set('language', 'pt')]],
  ['en', 'take me to change the language', [go, set('language', 'next')]],
  ['pt', 'mude para inglês', [set('language', 'en')]],
  ['pt', 'ative o modo escuro', [set('theme', 'dark')]],
  ['pt', 'coloque o tema claro', [set('theme', 'light')]],
  ['pt', 'mude o idioma', [set('language', 'next')]],
  ['pt', 'troque o tema', [set('theme', 'toggle')]],
  ['pt', 'me leve para mudar o tema', [go, set('theme', 'toggle')]],
]
for (const [lang, u, want] of SETTINGS) {
  check(`setting [${lang}] "${u}"`, () => {
    const res = resolveLocally(u, lang, INVENTARIO, SCREENS[lang])
    return { ok: !!res && res.confidence >= LOCAL_CONFIDENCE && same(res.steps, want), got: JSON.stringify(res) }
  })
}
// Not settings: a word of the setting vocabulary inside another command.
const NOT_SETTINGS = [
  ['es', 'claro', r => r?.answer === 'yes'],
  ['es', 'busca dark chocolate', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', 'escribe inglés en notas', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', 'inglés', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', 'oscuro', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', '¿cuál es el idioma?', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', 'pon el modo oscuro en inglés', r => !r?.steps?.some(s => s.op === 'setting')],
  ['es', 've a configuración', r => same(r?.steps, [{ op: 'navigate', path: '/configuracion' }])],
  ['en', 'switch to suppliers', r => same(r?.steps, [{ op: 'navigate', path: '/proveedores' }])],
  ['pt', 'sim', r => r?.answer === 'yes'],
]
for (const [lang, u, ok] of NOT_SETTINGS) {
  check(`not a setting [${lang}] "${u}"`, () => {
    const res = resolveLocally(u, lang, INVENTARIO, SCREENS[lang])
    return { ok: ok(res), got: JSON.stringify(res) }
  })
}
check('setting: with no settings screen offered it applies in place', () => {
  const res = resolveLocally('ve a cambiar el tema', 'es', INVENTARIO, SCREENS.es.filter(s => s.p !== '/mi-cuenta'))
  return { ok: same(res?.steps, [set('theme', 'toggle')]), got: JSON.stringify(res) }
})

// ── 3. Chained plans: each part on the screen the previous one left ─────────
/** Resolve every part as the provider does: part 1 on `first`, the rest on
 *  whatever screen the previous navigate opened. */
function chain(u, lang, first, screensByPath) {
  let els = first
  return splitCommand(u, lang).map(part => {
    const res = resolveLocally(part, lang, els, SCREENS[lang])
    const nav = res?.steps?.find(s => s.op === 'navigate')
    if (nav) els = screensByPath[nav.path.split('?')[0]] ?? []
    return res && res.confidence >= LOCAL_CONFIDENCE ? res.steps : null
  })
}
check('chain: on /inventario "ve a configuración y ponme el modo dark"', () => {
  const got = chain('ve a configuración y ponme el modo dark', 'es', INVENTARIO, {})
  return { ok: same(got, [[{ op: 'navigate', path: '/configuracion' }], [set('theme', 'dark')]]), got: JSON.stringify(got) }
})
check('chain: "ve a proveedores y busca Distribuidora" types in THAT screen\'s box', () => {
  const got = chain('ve a proveedores y busca Distribuidora', 'es', INVENTARIO, { '/proveedores': PROVEEDORES })
  return {
    ok: same(got, [[{ op: 'navigate', path: '/proveedores' }], [{ op: 'fill', ref: 'e2', text: 'Distribuidora' }]]),
    got: JSON.stringify(got),
  }
})
check('chain: "pon la app en inglés y ve a proveedores" still reads part 2 in Spanish', () => {
  const got = chain('pon la app en inglés y ve a proveedores', 'es', INVENTARIO, {})
  return { ok: same(got, [[set('language', 'en')], [{ op: 'navigate', path: '/proveedores' }]]), got: JSON.stringify(got) }
})
check('chain: "go to settings and switch to dark mode"', () => {
  const got = chain('go to settings and switch to dark mode', 'en', [], {})
  return { ok: same(got, [[{ op: 'navigate', path: '/configuracion' }], [set('theme', 'dark')]]), got: JSON.stringify(got) }
})
check('chain: "vá para configurações e coloque o modo escuro"', () => {
  const got = chain('vá para configurações e coloque o modo escuro', 'pt', [], {})
  return { ok: same(got, [[{ op: 'navigate', path: '/configuracion' }], [set('theme', 'dark')]]), got: JSON.stringify(got) }
})
check('chain: a part nothing on the new screen fits is not confident (the LLM decides)', () => {
  const got = chain('ve a proveedores y aprueba el pedido del aceite', 'es', INVENTARIO, { '/proveedores': PROVEEDORES })
  return { ok: same(got[0], [{ op: 'navigate', path: '/proveedores' }]) && got[1] === null, got: JSON.stringify(got) }
})
check('chain: a heading named "Granos y Cereales" is still one scroll target', () => {
  const got = chain('baja hasta Granos y Cereales', 'es', INVENTARIO, {})
  return { ok: same(got, [[{ op: 'scroll', ref: 'e4' }]]), got: JSON.stringify(got) }
})

const failed = results.filter(r => !r.ok)
for (const f of failed) console.log('FAIL', f.name, f.got ? `→ got ${f.got}` : '')
console.log(`${results.length - failed.length}/${results.length} passed`)
process.exit(failed.length ? 1 : 0)
