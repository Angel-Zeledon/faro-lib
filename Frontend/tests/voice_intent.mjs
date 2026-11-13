// Voice mode — the zero-token resolver and the LLM pre-ranker, against real
// utterances in es/en/pt. Dependency-free: run with plain `node`:
//
//   node Frontend/tests/voice_intent.mjs
//
// The modules are TypeScript; a module hook transpiles them on import with
// the TypeScript compiler already in node_modules (no build, no bundler).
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
const { resolveLocally } = await import(`${lib}/localIntent.ts`)
const { rankForLlm } = await import(`${lib}/rank.ts`)
const { LOCAL_CONFIDENCE } = await import(`${lib}/contract.ts`)
const { VOCABULARY } = await import(`${lib}/vocabulary.ts`)
const { phraseKey } = await import(`${lib}/scorer.ts`)
const speech = pathToFileURL(resolve(here, '../src/components/voice/speech.ts')).href
const { pickVoice, splitForSpeech } = await import(speech)

// ── Fixture: a /compras-like screen ─────────────────────────────────────────
const E = [
  { r: 'e1', k: 'link', n: 'Panel de compras' },
  { r: 'e2', k: 'link', n: 'Pedidos' },
  { r: 'e3', k: 'link', n: 'Proveedores' },
  { r: 'e4', k: 'heading', n: 'Panel de compras' },
  { r: 'e5', k: 'search', n: 'Buscar producto o SKU' },
  { r: 'e6', k: 'tab', n: 'Pendientes', v: 'on' },
  { r: 'e7', k: 'tab', n: 'Aprobadas' },
  { r: 'e8', k: 'tab', n: 'Rechazadas' },
  { r: 'e9', k: 'select', n: 'Periodo', v: 'Semanal', o: ['Diario', 'Semanal', 'Mensual'] },
  { r: 'e10', k: 'select', n: 'Bodega', v: 'Central', o: ['Central', 'Norte', 'Sur'] },
  { r: 'e11', k: 'button', n: 'Aprobar todo' },
  { r: 'e12', k: 'heading', n: 'Pedir ya' },
  { r: 'e13', k: 'button', n: 'Aprobar', c: 'Aceite Vegetal 1L' },
  { r: 'e14', k: 'button', n: 'Rechazar', c: 'Aceite Vegetal 1L' },
  { r: 'e15', k: 'button', n: 'Aprobar', c: 'Arroz Diana 500g' },
  { r: 'e16', k: 'button', n: 'Rechazar', c: 'Arroz Diana 500g' },
  { r: 'e17', k: 'button', n: 'Aprobar', c: 'Azúcar Manuelita 1kg', h: 1 },
  { r: 'e18', k: 'button', n: 'Rechazar', c: 'Azúcar Manuelita 1kg', h: 1 },
  { r: 'e19', k: 'heading', n: 'Pedir pronto', h: 1 },
  { r: 'e20', k: 'input', n: 'Cantidad a pedir', c: 'Arroz Diana 500g', v: '120' },
  { r: 'e21', k: 'button', n: 'Generar orden de compra', d: 1 },
  { r: 'e22', k: 'checkbox', n: 'Solo urgentes', v: 'off' },
  { r: 'e23', k: 'button', n: 'Exportar CSV' },
  { r: 'e24', k: 'heading', n: 'Picos de demanda', h: 1 },
  { r: 'e25', k: 'button', n: 'Calcular plan' },
  { r: 'e26', k: 'switch', n: 'Mostrar costos', v: 'off' },
]
const SCREENS_ES = [
  { p: '/compras', n: 'Panel de compras' }, { p: '/asistente', n: 'Asistente IA' },
  { p: '/pronosticos', n: 'Pronósticos' }, { p: '/pedidos', n: 'Pedidos' },
  { p: '/inventario', n: 'Inventario' }, { p: '/proveedores', n: 'Proveedores' },
  { p: '/configuracion', n: 'Configuración' }, { p: '/configurar-inventario', n: 'Configurar inventario' },
  { p: '/historial', n: 'Historial' }, { p: '/escenarios', n: 'Escenarios' }, { p: '/mi-cuenta', n: 'Mi cuenta' },
  { p: '/usuarios', n: 'Usuarios' }, { p: '/ventas', n: 'Mis ventas' },
]
const SCREENS_EN = [
  { p: '/compras', n: 'Purchasing Panel' }, { p: '/pedidos', n: 'Orders' }, { p: '/inventario', n: 'Inventory' },
  { p: '/proveedores', n: 'Suppliers' }, { p: '/pronosticos', n: 'Forecasts' }, { p: '/configuracion', n: 'Settings' },
  { p: '/historial', n: 'History' }, { p: '/usuarios', n: 'Users' }, { p: '/mi-cuenta', n: 'My account' },
]
const SCREENS_PT = [
  { p: '/compras', n: 'Painel de compras' }, { p: '/pedidos', n: 'Pedidos' }, { p: '/inventario', n: 'Estoque' },
  { p: '/proveedores', n: 'Fornecedores' }, { p: '/pronosticos', n: 'Previsões' }, { p: '/configuracion', n: 'Configurações' },
  { p: '/historial', n: 'Histórico' },
]
const EN_ELEMENTS = [
  { r: 'e1', k: 'search', n: 'Search product or SKU' },
  { r: 'e2', k: 'tab', n: 'Pending', v: 'on' },
  { r: 'e3', k: 'tab', n: 'Approved' },
  { r: 'e4', k: 'select', n: 'Period', o: ['Daily', 'Weekly', 'Monthly'] },
  { r: 'e5', k: 'button', n: 'Approve', c: 'Vegetable Oil 1L' },
  { r: 'e6', k: 'button', n: 'Reject', c: 'Vegetable Oil 1L' },
  { r: 'e7', k: 'button', n: 'Approve', c: 'Rice 500g' },
  { r: 'e8', k: 'button', n: 'Reject', c: 'Rice 500g' },
  { r: 'e9', k: 'heading', n: 'Order now' },
  { r: 'e10', k: 'button', n: 'Generate purchase order', d: 1 },
  { r: 'e11', k: 'input', n: 'Order quantity', c: 'Rice 500g' },
]
const PT_ELEMENTS = [
  { r: 'e1', k: 'search', n: 'Pesquisar produto ou SKU' },
  { r: 'e2', k: 'tab', n: 'Pendentes', v: 'on' },
  { r: 'e3', k: 'tab', n: 'Aprovadas' },
  { r: 'e4', k: 'select', n: 'Período', o: ['Diário', 'Semanal', 'Mensal'] },
  { r: 'e5', k: 'button', n: 'Aprovar', c: 'Óleo Vegetal 1L' },
  { r: 'e6', k: 'button', n: 'Rejeitar', c: 'Óleo Vegetal 1L' },
  { r: 'e7', k: 'button', n: 'Aprovar', c: 'Arroz Tio João 1kg' },
  { r: 'e8', k: 'button', n: 'Rejeitar', c: 'Arroz Tio João 1kg' },
  { r: 'e9', k: 'heading', n: 'Pedir agora' },
  { r: 'e10', k: 'input', n: 'Quantidade', c: 'Arroz Tio João 1kg' },
]

const FIX = {
  es: { els: E, screens: SCREENS_ES },
  en: { els: EN_ELEMENTS, screens: SCREENS_EN },
  pt: { els: PT_ELEMENTS, screens: SCREENS_PT },
}

// expect:
//   { step }          → confident (>= LOCAL_CONFIDENCE) and exactly this one step
//   { stop: true }    / { answer: 'yes'|'no' }
//   { hush: true }    → stop SPEAKING only (never also `stop`)
//   { question: true } → a request for information: no steps, sent to /voice/ask
//   { low: true }     → not confident (null or < LOCAL_CONFIDENCE): the LLM decides
//   notRef: 'eN'      → whatever comes back never targets this (disabled) ref
const CASES = [
  // stop / answers
  ['es', 'para', { stop: true }],
  ['es', 'Detente.', { stop: true }],
  ['es', 'apaga la voz', { stop: true }],
  ['en', 'stop', { stop: true }],
  ['pt', 'pare', { stop: true }],
  ['es', 'Sí', { answer: 'yes' }],
  ['es', 'sí, hazlo', { answer: 'yes' }],
  ['es', 'dale', { answer: 'yes' }],
  ['es', 'confirma por favor', { answer: 'yes' }],
  ['en', 'yes please', { answer: 'yes' }],
  ['pt', 'sim', { answer: 'yes' }],
  ['es', 'no', { answer: 'no' }],
  ['es', 'Cancela', { answer: 'no' }],
  ['en', 'nope', { answer: 'no' }],
  ['pt', 'não', { answer: 'no' }],
  // navigation
  ['es', 've a proveedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['es', 'Abre Pronósticos', { step: { op: 'navigate', path: '/pronosticos' } }],
  ['es', 'muéstrame el historial', { step: { op: 'navigate', path: '/historial' } }],
  ['es', 'proveedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['es', 'llévame a configuración de inventario', { step: { op: 'navigate', path: '/configurar-inventario' } }],
  ['es', 'ir a mis ventas por favor', { step: { op: 'navigate', path: '/ventas' } }],
  ['es', 've a provedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['en', 'go to suppliers', { step: { op: 'navigate', path: '/proveedores' } }],
  ['en', 'open my account', { step: { op: 'navigate', path: '/mi-cuenta' } }],
  ['en', 'show me the forecasts', { step: { op: 'navigate', path: '/pronosticos' } }],
  ['pt', 'vá para fornecedores', { step: { op: 'navigate', path: '/proveedores' } }],
  ['pt', 'abra o estoque', { step: { op: 'navigate', path: '/inventario' } }],
  // back
  ['es', 'atrás', { step: { op: 'back' } }],
  ['es', 'regresa', { step: { op: 'back' } }],
  ['en', 'go back', { step: { op: 'back' } }],
  ['pt', 'voltar', { step: { op: 'back' } }],
  // scroll
  ['es', 'baja', { step: { op: 'scroll', to: 'down' } }],
  ['es', 'más abajo', { step: { op: 'scroll', to: 'down' } }],
  ['es', 'sube un poco', { step: { op: 'scroll', to: 'up' } }],
  ['es', 've al inicio', { step: { op: 'scroll', to: 'top' } }],
  ['es', 'baja hasta abajo', { step: { op: 'scroll', to: 'bottom' } }],
  ['es', 'al final de la página', { step: { op: 'scroll', to: 'bottom' } }],
  ['en', 'scroll down', { step: { op: 'scroll', to: 'down' } }],
  ['en', 'go to the top', { step: { op: 'scroll', to: 'top' } }],
  ['pt', 'desce', { step: { op: 'scroll', to: 'down' } }],
  ['pt', 'rola para cima', { step: { op: 'scroll', to: 'up' } }],
  ['es', 'baja hasta picos de demanda', { step: { op: 'scroll', ref: 'e24' } }],
  ['es', 've a la sección pedir pronto', { step: { op: 'scroll', ref: 'e19' } }],
  ['es', 'sube hasta pedir ya', { step: { op: 'scroll', ref: 'e12' } }],
  ['es', 'oye, ve a inventario por favor', { step: { op: 'navigate', path: '/inventario' } }],
  ['es', 'rechazar azúcar', { step: { op: 'click', ref: 'e18' } }],
  ['en', 'orders', { step: { op: 'navigate', path: '/pedidos' } }],
  ['en', 'scroll to order now', { step: { op: 'scroll', ref: 'e9' } }],
  // click with context
  ['es', 'aprueba el aceite vegetal', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'aprobar aceite vegetal', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'rechaza el arroz', { step: { op: 'click', ref: 'e16' } }],
  ['es', 'haz clic en aprobar del azúcar', { step: { op: 'click', ref: 'e17' } }],
  ['es', 'pulsa aprobar todo', { step: { op: 'click', ref: 'e11' } }],
  ['es', 'calcular plan', { step: { op: 'click', ref: 'e25' } }],
  ['es', 'exportar csv', { step: { op: 'click', ref: 'e23' } }],
  ['es', 'abre la pestaña aprobadas', { step: { op: 'click', ref: 'e7' } }],
  ['es', 'marca solo urgentes', { step: { op: 'click', ref: 'e22' } }],
  ['es', 'aprueba el primero', { step: { op: 'click', ref: 'e13' } }],
  ['es', 'aprueba el último', { step: { op: 'click', ref: 'e17' } }],
  ['en', 'approve the vegetable oil', { step: { op: 'click', ref: 'e5' } }],
  ['en', 'click reject on rice', { step: { op: 'click', ref: 'e8' } }],
  ['pt', 'aprove o óleo vegetal', { step: { op: 'click', ref: 'e5' } }],
  ['pt', 'clique em rejeitar do arroz', { step: { op: 'click', ref: 'e8' } }],
  // ambiguity: several equal "Aprobar" buttons and no product named
  ['es', 'aprobar', { low: true }],
  ['es', 'pulsa rechazar', { low: true }],
  ['en', 'approve', { low: true }],
  // disabled: never targeted, never confident
  ['es', 'genera la orden de compra', { low: true, notRef: 'e21' }],
  ['es', 'pulsa generar orden de compra', { low: true, notRef: 'e21' }],
  ['en', 'click generate purchase order', { low: true, notRef: 'e10' }],
  // fill / search
  ['es', 'busca aceite', { step: { op: 'fill', ref: 'e5', text: 'aceite' } }],
  ['es', 'busca el Arroz Diana', { step: { op: 'fill', ref: 'e5', text: 'Arroz Diana' } }],
  ['es', 'escribe diez en cantidad a pedir', { step: { op: 'fill', ref: 'e20', text: '10' } }],
  ['es', 'pon 250 en la cantidad', { step: { op: 'fill', ref: 'e20', text: '250' } }],
  ['es', 'cambia la cantidad a veinte y cinco', { step: { op: 'fill', ref: 'e20', text: '25' } }],
  ['en', 'search for rice', { step: { op: 'fill', ref: 'e1', text: 'rice' } }],
  ['en', 'type 40 in order quantity', { step: { op: 'fill', ref: 'e11', text: '40' } }],
  ['pt', 'pesquise óleo', { step: { op: 'fill', ref: 'e1', text: 'óleo' } }],
  ['pt', 'digite trinta na quantidade', { step: { op: 'fill', ref: 'e10', text: '30' } }],
  // select
  ['es', 'selecciona mensual en periodo', { step: { op: 'select', ref: 'e9', option: 'Mensual' } }],
  ['es', 'elige la bodega norte', { step: { op: 'select', ref: 'e10', option: 'Norte' } }],
  ['es', 'elige diario', { step: { op: 'select', ref: 'e9', option: 'Diario' } }],
  ['es', 'cambia el periodo a mensual', { step: { op: 'select', ref: 'e9', option: 'Mensual' } }],
  ['en', 'set period to monthly', { step: { op: 'select', ref: 'e4', option: 'Monthly' } }],
  ['en', 'choose weekly', { step: { op: 'select', ref: 'e4', option: 'Weekly' } }],
  ['pt', 'selecione mensal', { step: { op: 'select', ref: 'e4', option: 'Mensal' } }],
  // nothing to do with the screen — asked as questions, so /voice/ask answers
  // them (it may say it only knows the business), never /voice/resolve
  ['es', 'qué tiempo hace en Bogotá', { question: true }],
  ['en', 'tell me a joke', { question: true }],
  // questions: answered out loud, zero /voice/resolve tokens
  ['es', '¿Qué tengo que pedir hoy?', { question: true }],
  ['es', 'cuánto stock queda de aceite vegetal', { question: true }],
  ['es', 'cuántos pedidos tengo atrasados', { question: true }],
  ['es', 'dime cuánto vendí la semana pasada', { question: true }],
  ['es', 'oye, ¿hay algo urgente?', { question: true }],
  ['es', 'cuál es el proveedor más caro', { question: true }],
  ['es', 'por qué el arroz está en rojo', { question: true }],
  ['es', 'me puedes decir cuándo llega la OC 5', { question: true }],
  ['es', 'quiero saber cuánto aceite me queda', { question: true }],
  ['es', 'muéstrame cuánto vendí este mes', { question: true }],
  ['es', 'explícame el pronóstico del arroz', { question: true }],
  ['es', 'cuándo se me acaba el azúcar', { question: true }],
  ['en', 'What should I order today?', { question: true }],
  ['en', 'how many orders are late', { question: true }],
  ['en', 'tell me how much rice is left', { question: true }],
  ['en', 'which supplier is the cheapest', { question: true }],
  ['en', 'is there anything urgent', { question: true }],
  ['en', 'why is rice red', { question: true }],
  ['en', 'show me how much we sold this month', { question: true }],
  ['pt', 'O que eu preciso pedir hoje?', { question: true }],
  ['pt', 'quanto estoque tem de óleo', { question: true }],
  ['pt', 'quantos pedidos estão atrasados', { question: true }],
  ['pt', 'me diga quando chega o pedido', { question: true }],
  ['pt', 'qual é o fornecedor mais barato', { question: true }],
  ['pt', 'por que o arroz está vermelho', { question: true }],
  // navigation (or another action) asked as a question stays an action
  ['es', '¿me llevas a pedidos?', { step: { op: 'navigate', path: '/pedidos' } }],
  ['es', '¿puedes abrir proveedores?', { step: { op: 'navigate', path: '/proveedores' } }],
  ['es', '¿me abres el historial?', { step: { op: 'navigate', path: '/historial' } }],
  ['es', '¿puedes bajar?', { step: { op: 'scroll', to: 'down' } }],
  ['es', '¿puedes buscar aceite?', { step: { op: 'fill', ref: 'e5', text: 'aceite' } }],
  ['en', 'can you open orders?', { step: { op: 'navigate', path: '/pedidos' } }],
  ['en', 'could you take me to suppliers?', { step: { op: 'navigate', path: '/proveedores' } }],
  ['pt', 'pode abrir os fornecedores?', { step: { op: 'navigate', path: '/proveedores' } }],
  ['pt', 'me leva para pedidos?', { step: { op: 'navigate', path: '/pedidos' } }],
  // "quiero que …" asks for something to be DONE: the bare "que" after the
  // preamble is a conjunction, not "qué" (owner, 2026-11-11: this one was
  // answered as a question and nothing ran). The model plans it.
  ['es', 'Quiero que te conectes a una base de datos Postgres.', { low: true }],
  ['es', 'necesito que me ayudes a crear un proveedor', { low: true }],
  ['pt', 'quero que você conecte o banco de dados', { low: true }],
  // ...while an accented "qué" after the same preamble is still a question.
  ['es', 'quiero qué me digas cuánto aceite queda', { question: true }],
  // "How/where do I <task>?" is an action (owner, 2026-11-11): never sent to
  // /voice/ask — the model plans it and starts the task. Found by replaying
  // what the browser really sends (voice_eval.py --real): all seven went to
  // /voice/ask and were answered in words instead.
  ['es', '¿cómo conecto mi base de datos?', { low: true, notQuestion: true }],
  ['es', '¿dónde subo mis ventas?', { low: true, notQuestion: true }],
  ['es', '¿cómo creo un proveedor?', { low: true, notQuestion: true }],
  ['es', '¿cómo registro una recepción?', { low: true, notQuestion: true }],
  ['es', '¿dónde invito a un usuario?', { low: true, notQuestion: true }],
  ['es', 'oye, ¿cómo puedo cambiar mi contraseña?', { low: true, notQuestion: true }],
  ['en', 'how do I connect my database?', { low: true, notQuestion: true }],
  ['en', 'where can I invite a teammate?', { low: true, notQuestion: true }],
  ['pt', 'como eu conecto meu banco de dados?', { low: true, notQuestion: true }],
  ['pt', 'onde cadastro um fornecedor?', { low: true, notQuestion: true }],
  // ...while "how/where" about the DATA stays a question.
  ['es', '¿dónde quedó mi pedido?', { question: true }],
  ['es', '¿cómo va el arroz?', { question: true }],
  ['es', '¿dónde está la orden 5?', { question: true }],
  ['en', 'how much rice is left?', { question: true }],
  ['en', 'where is order 5?', { question: true }],
  ['pt', 'como está o estoque de arroz?', { question: true }],
  // Wanting to SEE it, before a question word, opens the screen that shows it
  // (owner, 2026-11-13): "quiero ver / ver / déjame ver / llévame a ver /
  // abre … + cuánto/qué". The device cannot tell which screen from a figure,
  // so the model plans it. Found by voice_eval.py --real: both were answered
  // aloud and nothing opened.
  ['es', 'quiero ver cuánto ahorramos con las órdenes', { low: true, notQuestion: true }],
  ['es', 'ver qué ha pasado en la cuenta', { low: true, notQuestion: true }],
  ['es', '¿quiero ver cuánto ahorramos?', { low: true, notQuestion: true }],
  ['es', 'oye, quiero ver qué pedidos están atrasados', { low: true, notQuestion: true }],
  ['es', 'déjame ver cuántas órdenes están atrasadas', { low: true, notQuestion: true }],
  ['es', 'llévame a ver cuánto ahorramos', { low: true, notQuestion: true }],
  ['es', 'abre qué tengo que pedir hoy', { low: true, notQuestion: true }],
  ['en', 'I want to see how much we saved', { low: true, notQuestion: true }],
  ['en', 'let me see what is late', { low: true, notQuestion: true }],
  ['en', 'see what I should order today?', { low: true, notQuestion: true }],
  ['pt', 'quero ver quanto economizamos', { low: true, notQuestion: true }],
  ['pt', 'ver o que aconteceu na conta', { low: true, notQuestion: true }],
  ['pt', 'deixa eu ver quantos pedidos estão atrasados', { low: true, notQuestion: true }],
  // ...while SHOW ME / TELL ME + a question word asks for the figure, out
  // loud ("muéstrame cuánto vendí este mes" above stays a question too), and
  // so does "quiero saber".
  ['es', 'enséñame cuánto ahorramos', { question: true }],
  ['es', 'quiero saber cuánto ahorramos', { question: true }],
  ['en', 'tell me how much we saved', { question: true }],
  ['pt', 'me mostra quanto vendi', { question: true }],
  ['pt', 'me diga quanto economizamos', { question: true }],
  // hush (stop speaking, voice stays on) vs stop (voice mode off)
  ['es', 'cállate', { hush: true }],
  ['es', 'Silencio.', { hush: true }],
  ['es', 'basta', { hush: true }],
  ['es', 'ya', { hush: true }],
  ['es', 'oye, cállate ya', { hush: true }],
  ['es', 'deja de hablar', { hush: true }],
  ['en', 'shut up', { hush: true }],
  ['en', 'be quiet', { hush: true }],
  ['en', 'stop talking', { hush: true }],
  ['pt', 'cala a boca', { hush: true }],
  ['pt', 'chega de falar', { hush: true }],
  ['pt', 'chega', { hush: true }],
  ['es', 'shut up', { hush: true }],
  ['es', 'deja de escuchar', { stop: true }],
  ['en', 'turn off voice', { stop: true }],
  ['pt', 'desliga a voz', { stop: true }],
]

// ── Per-item context on other screens ───────────────────────────────────────
// Rows and cards carry data-voice-scope={item name} (uiMap.ts), so a repeated
// button ("Editar", "Registrar llegada") arrives with the item as `c`. Labels
// are the real ones from translations.ts; where the app's aria-label already
// names the item (suppliers' "Editar: X"), the fixture does too.
const row = (label, ctx, more = {}) => ({ k: 'button', n: label, c: ctx, ...more })
const withRefs = list => list.map((e, i) => ({ r: `e${i + 1}`, ...e }))
const OC = ['OC-000004', 'OC-000005', 'OC-000012']

// /pedidos: OC-000004 pending, OC-000005 overdue, OC-000012 received.
const pedidos = (labels) => withRefs([
  { k: 'heading', n: labels.title },
  { k: 'tab', n: labels.tabAll, v: 'on' },
  { k: 'tab', n: labels.tabUnpaid },
  { k: 'button', n: labels.manual },
  row(labels.receive, OC[0]), row(labels.send, OC[0]), row(labels.more, OC[0]),
  row(labels.confirm, OC[1]), row(labels.send, OC[1]), row(labels.more, OC[1]),
  row(labels.send, OC[2]), row(labels.more, OC[2]),
])
const PEDIDOS = {
  es: pedidos({ title: 'Pedidos', tabAll: 'Todos', tabUnpaid: 'Sin pagar', manual: 'Nuevo pedido manual',
    receive: 'Registrar llegada', confirm: 'Confirmar llegada', send: 'Enviar pedido', more: 'Más acciones' }),
  en: pedidos({ title: 'Orders', tabAll: 'All', tabUnpaid: 'Unpaid', manual: 'New manual order',
    receive: 'Log arrival', confirm: 'Confirm arrival', send: 'Send order', more: 'More actions' }),
  pt: pedidos({ title: 'Pedidos', tabAll: 'Todos', tabUnpaid: 'Não pagos', manual: 'Novo pedido manual',
    receive: 'Registrar chegada', confirm: 'Confirmar chegada', send: 'Enviar pedido', more: 'Mais ações' }),
}
// e5/e6/e7 = OC-000004, e8/e9/e10 = OC-000005, e11/e12 = OC-000012

// /proveedores desktop rows.
const proveedores = (labels, names) => withRefs([
  { k: 'search', n: labels.search },
  { k: 'button', n: labels.add },
  ...names.flatMap(n => [
    row(`${labels.pb}: ${n}`, n), row(`${labels.edit}: ${n}`, n), row(`${labels.del}: ${n}`, n),
  ]),
])
const PROVEEDORES = {
  es: proveedores({ search: 'Buscar proveedor', add: 'Nuevo proveedor', pb: 'Escalas de precio', edit: 'Editar', del: 'Eliminar' },
    ['Granos del Valle', 'Acme Distribuciones', 'Lácteos del Norte']),
  en: proveedores({ search: 'Search supplier', add: 'New supplier', pb: 'Price breaks', edit: 'Edit', del: 'Delete' },
    ['Granos del Valle', 'Acme Distribution', 'Northern Dairy']),
  pt: proveedores({ search: 'Pesquisar fornecedor', add: 'Novo fornecedor', pb: 'Faixas de preço', edit: 'Editar', del: 'Excluir' },
    ['Grãos do Vale', 'Acme Distribuidora', 'Laticínios do Norte']),
}
// e3/e4/e5 = first supplier, e6/e7/e8 = second, e9/e10/e11 = third

// /inventario full table: icon buttons named by their title only — the
// product reaches them only through the row's data-voice-scope.
const inventario = (labels, products) => withRefs([
  { k: 'search', n: labels.search },
  { k: 'button', n: labels.export },
  ...products.flatMap(([p, qty]) => [
    row(labels.calc, p), row(qty, p), row(labels.sim, p), row(labels.edit, p), row(labels.del, p),
  ]),
])
const INVENTARIO = {
  es: inventario({ search: 'Buscar SKU o producto', export: 'Exportar', calc: 'Ver cómo se calculó',
    sim: 'Simular escenarios', edit: 'Editar', del: 'Eliminar' },
  [['Aceite Vegetal 1L', '120'], ['Arroz Diana 500g', '80'], ['Frijol Rojo 1kg', '45']]),
  en: inventario({ search: 'Search SKU or product', export: 'Export', calc: 'See how this was calculated',
    sim: 'Simulate scenarios', edit: 'Edit', del: 'Delete' },
  [['Vegetable Oil 1L', '120'], ['Rice 500g', '80'], ['Red Beans 1kg', '45']]),
  pt: inventario({ search: 'Pesquisar SKU ou produto', export: 'Exportar', calc: 'Ver como foi calculado',
    sim: 'Simular cenários', edit: 'Editar', del: 'Excluir' },
  [['Óleo Vegetal 1L', '120'], ['Arroz Tio João 1kg', '80'], ['Feijão Carioca 1kg', '45']]),
}
// product 1 = e3..e7, product 2 = e8..e12, product 3 = e13..e17 (calc, qty, sim, edit, delete)

const click = ref => ({ step: { op: 'click', ref } })
const SCOPED_CASES = [
  // /pedidos — the OC number is the row's context
  [PEDIDOS, 'es', 'registra la llegada de la OC-000004', click('e5')],
  [PEDIDOS, 'es', 'registrar llegada OC cuatro', click('e5')],
  [PEDIDOS, 'es', 'envía el pedido OC-000005', click('e9')],
  [PEDIDOS, 'es', 'confirma la llegada de la OC-000005', click('e8')],
  [PEDIDOS, 'es', 'más acciones de la OC-000012', click('e12')],
  [PEDIDOS, 'es', 'pulsa enviar pedido de la OC 12', click('e11')],
  [PEDIDOS, 'es', 'enviar pedido', { low: true }],
  [PEDIDOS, 'en', 'log arrival for OC-000004', click('e5')],
  [PEDIDOS, 'en', 'send order OC 5', click('e9')],
  [PEDIDOS, 'en', 'send order', { low: true }],
  [PEDIDOS, 'pt', 'registre a chegada da OC-000004', click('e5')],
  [PEDIDOS, 'pt', 'enviar o pedido OC-000012', click('e11')],
  // /proveedores — "Editar: X" / "Eliminar: X" per row
  [PROVEEDORES, 'es', 'edita granos del valle', click('e4')],
  [PROVEEDORES, 'es', 'elimina acme', click('e8')],
  [PROVEEDORES, 'es', 'escalas de precio de lácteos del norte', click('e9')],
  [PROVEEDORES, 'es', 'editar', { low: true }],
  [PROVEEDORES, 'en', 'edit acme', click('e7')],
  [PROVEEDORES, 'en', 'delete granos del valle', click('e5')],
  [PROVEEDORES, 'pt', 'exclua laticínios do norte', click('e11')],
  [PROVEEDORES, 'pt', 'editar grãos do vale', click('e4')],
  // /inventario — the product lives only in the row's context
  [INVENTARIO, 'es', 'edita el arroz diana', click('e11')],
  [INVENTARIO, 'es', 'elimina el frijol rojo', click('e17')],
  [INVENTARIO, 'es', 'simular escenarios del aceite vegetal', click('e5')],
  [INVENTARIO, 'es', 'pulsa editar del aceite', click('e6')],
  [INVENTARIO, 'es', 'eliminar', { low: true }],
  [INVENTARIO, 'en', 'edit the rice', click('e11')],
  [INVENTARIO, 'en', 'delete red beans', click('e17')],
  [INVENTARIO, 'en', 'simulate scenarios for vegetable oil', click('e5')],
  [INVENTARIO, 'pt', 'edite o feijão carioca', click('e16')],
  [INVENTARIO, 'pt', 'exclua o óleo vegetal', click('e7')],
]

let passed = 0
const failures = []
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)

const ALL_CASES = [
  ...CASES.map(([lang, utterance, expect]) => [FIX[lang], lang, utterance, expect]),
  ...SCOPED_CASES.map(([fix, lang, utterance, expect]) => [{ els: fix[lang], screens: FIX[lang].screens }, lang, utterance, expect]),
]

for (const [{ els, screens }, lang, utterance, expect] of ALL_CASES) {
  const res = resolveLocally(utterance, lang, els, screens)
  let ok = true
  let why = ''
  if (expect.stop) { ok = !!res?.stop && !res.hush; why = 'expected stop (and not hush)' }
  else if (expect.hush) { ok = !!res?.hush && !res.stop && res.steps.length === 0; why = 'expected hush (and not stop)' }
  else if (expect.question) {
    ok = res?.question === true && res.steps.length === 0 && !res.stop && !res.hush
    why = 'expected a question with no steps'
  }
  else if (expect.answer) { ok = res?.answer === expect.answer; why = `expected answer ${expect.answer}` }
  else if (expect.low) {
    ok = (!res || res.confidence < LOCAL_CONFIDENCE) && !(expect.notQuestion && res?.question)
    why = expect.notQuestion ? 'expected the model to plan it (not a question, not local)'
      : 'expected low confidence or null'
  } else {
    ok = !!res && res.confidence >= LOCAL_CONFIDENCE && res.steps.length === 1 && same(res.steps[0], expect.step)
    why = `expected ${JSON.stringify(expect.step)} with confidence >= ${LOCAL_CONFIDENCE}`
  }
  if (ok && expect.notRef && res) {
    ok = !res.steps.some(s => s.ref === expect.notRef)
    why = `disabled ${expect.notRef} must never be targeted`
  }
  // Never a disabled ref, whatever the case expects.
  if (ok && res) {
    const disabled = new Set(els.filter(e => e.d === 1).map(e => e.r))
    if (res.steps.some(s => s.ref && disabled.has(s.ref))) { ok = false; why = 'returned a disabled ref' }
  }
  if (ok) passed++
  else failures.push(`[${lang}] "${utterance}": ${why}; got ${JSON.stringify(res)}`)
}

// ── rankForLlm ──────────────────────────────────────────────────────────────
const RANK = []
const many = Array.from({ length: 200 }, (_, i) => ({ r: `x${i + 1}`, k: 'button', n: `Acción ${i + 1}`, ...(i % 3 ? { h: 1 } : {}) }))
const withTarget = [...many.slice(0, 150), { r: 'tgt', k: 'button', n: 'Aprobar', c: 'Aceite Vegetal 1L', h: 1 }, ...many.slice(150)]
RANK.push(['the match comes first', () => rankForLlm('aprueba el aceite vegetal', withTarget, 60)[0].r === 'tgt'])
RANK.push(['at most max', () => rankForLlm('aprueba', withTarget, 60).length === 60])
RANK.push(['default max is MAX_LLM_ELEMENTS', () => rankForLlm('hola', withTarget).length === 60])
RANK.push(['visible before hidden in the filler', () => {
  const out = rankForLlm('zzz', withTarget, 100)
  const firstHidden = out.findIndex(e => e.h === 1)
  return firstHidden > 0 && out.slice(firstHidden).every(e => e.h === 1)
}])
RANK.push(['stable: same input, same output', () => same(rankForLlm('aprobar arroz', E, 10), rankForLlm('aprobar arroz', E, 10))])
RANK.push(['the named product outranks its siblings', () => {
  const out = rankForLlm('rechaza el arroz', E, 5).map(e => e.r)
  return out[0] === 'e16'
}])
RANK.push(['nothing lost when everything fits', () => rankForLlm('x', E, 100).length === E.length])
RANK.push(['an option word ranks its select', () => rankForLlm('mensual', E, 3).some(e => e.r === 'e9')])

// ── Vocabulary sanity ───────────────────────────────────────────────────────
// Hush and stop must never share a phrase: "silencio" switching the
// microphone off is exactly the bug this split exists to prevent.
const keys = list => new Set(list.map(p => phraseKey(p)))
const allHush = new Set(Object.values(VOCABULARY).flatMap(v => [...keys(v.hush)]))
const allStop = new Set(Object.values(VOCABULARY).flatMap(v => [...keys(v.stop)]))
const allYesNo = new Set(Object.values(VOCABULARY).flatMap(v => [...keys(v.yes), ...keys(v.no)]))
RANK.push(['hush and stop share no phrase', () => [...allHush].every(k => !allStop.has(k))])
RANK.push(['hush shares no phrase with yes/no', () => [...allHush].every(k => !allYesNo.has(k))])

// ── Speech: voice choice and sentence queue ────────────────────────────────
const voice = (name, lang, isDefault = false) => ({ name, lang, default: isDefault })
const VOICES = [
  voice('Microsoft Sabina - Spanish (Mexico)', 'es-MX', true),
  voice('Google español', 'es-ES'),
  voice('Microsoft Elvira Online (Natural) - Spanish (Spain)', 'es-ES'),
  voice('Microsoft Dalia Online (Natural) - Spanish (Mexico)', 'es-MX'),
  voice('Google US English', 'en-US'),
  voice('Microsoft David - English (United States)', 'en-US', true),
  voice('Google português do Brasil', 'pt-BR'),
  voice('Joana', 'pt_PT'),
]
RANK.push(['voice: natural beats google beats default; Latin America beats Spain', () =>
  pickVoice('es', VOICES)?.name === 'Microsoft Dalia Online (Natural) - Spanish (Mexico)'])
RANK.push(['voice: google beats the platform default', () => pickVoice('en', VOICES)?.name === 'Google US English'])
RANK.push(['voice: pt-BR found', () => pickVoice('pt', VOICES)?.lang === 'pt-BR'])
RANK.push(['voice: any voice of the language when nothing better', () =>
  pickVoice('pt', [voice('Joana', 'pt_PT')])?.name === 'Joana'])
RANK.push(['voice: none for the language is null', () => pickVoice('pt', VOICES.slice(0, 6)) === null])
RANK.push(['voice: es-CR preferred within a tier', () =>
  pickVoice('es', [voice('A', 'es-ES'), voice('B', 'es-CR'), voice('C', 'es-MX')])?.name === 'B'])
const LONG = 'Tienes 12 productos para pedir hoy. El más urgente es el aceite vegetal de un litro, que se acaba en dos días, ' +
  'y le sigue el arroz Diana, con tres días de cobertura, mientras que el azúcar Manuelita aguanta una semana y media, ' +
  'así que puede esperar al pedido del viernes sin problema alguno para la operación. ¿Quieres que abra Compras?'
RANK.push(['split: one chunk per sentence', () => same(splitForSpeech('Hola. ¿Qué tal? Bien!'), ['Hola.', '¿Qué tal?', 'Bien!'])])
RANK.push(['split: every chunk under 200 chars', () => splitForSpeech(LONG).every(c => c.length <= 180)])
RANK.push(['split: no word lost', () =>
  splitForSpeech(LONG).join(' ').replace(/\s+/g, ' ') === LONG.replace(/\s+/g, ' ')])
RANK.push(['split: empty text says nothing', () => splitForSpeech('   ').length === 0])
// Walked in the browser: a rules answer was spoken as "quedan 26 (1." / "2 días)".
RANK.push(['split: decimals and S.A. are never cut', () => {
  const chunks = splitForSpeech('Aceite: quedan 26 (1.2 días), pedir 255 a Andina S.A. Harina: quedan 151 (3.2 días).')
  return chunks.some(c => c.includes('(1.2 días)')) && chunks.some(c => c.includes('(3.2 días)'))
    && chunks.some(c => c.includes('S.A.')) && !chunks.some(c => /(\(\d\.|S\.)$/.test(c))
}])
RANK.push(['split: an abbreviation does not end a sentence', () => same(
  splitForSpeech('Habla con el Sr. Pérez, aprox. 40 unidades. Listo.'),
  ['Habla con el Sr. Pérez, aprox. 40 unidades.', 'Listo.'])])

for (const [name, fn] of RANK) {
  let ok = false
  try { ok = fn() } catch (e) { ok = false }
  if (ok) passed++
  else failures.push(`rank: ${name}`)
}

const total = ALL_CASES.length + RANK.length
for (const f of failures) console.log('FAIL', f)
console.log(`${passed}/${total} passed`)
process.exit(failures.length ? 1 : 0)
