// ResponsiveTable: the pure column model (which columns show at which tier,
// what the row detail lists, how a row becomes a card), in plain node.
//
//   node Frontend/tests/responsive_table.mjs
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

const { visibleColumns, hiddenColumns, detailColumns, cardFromColumns, TABLET_P2_MIN_WIDTH } = await import(
  pathToFileURL(resolve(here, '../src/components/ui/responsiveTableModel.ts')).href)

const col = (id, extra = {}) => ({ id, header: id, cell: r => r[id], priority: 1, ...extra })
const COLUMNS = [
  col('name', { card: 'title', priority: 1 }),
  col('sku', { card: 'subtitle', priority: 2 }),
  col('stock', { card: 'value', priority: 1 }),
  col('unit', { card: 'valueCaption', priority: 3 }),
  col('signal', { card: 'status', priority: 3 }),
  col('supplier', { card: 'meta', priority: 2 }),
  col('notes', { priority: 3 }),
  col('menu', { priority: 3, pinned: true }),
]
const ids = cs => cs.map(c => c.id).join(',')
const ROW = { name: 'Widget', sku: 'W-1', stock: 12, unit: 'uds', signal: 'OK', supplier: 'Acme', notes: 'n', menu: 'm' }

const CASES = [
  ['desktop shows every column', () => ids(visibleColumns(COLUMNS, 'desktop', 1440)) === ids(COLUMNS)],
  ['tablet >= 900 shows priority 1 and 2 plus status/action',
    () => ids(visibleColumns(COLUMNS, 'tablet', 1000)) === 'name,sku,stock,signal,supplier,menu'],
  ['tablet < 900 drops priority 2 as well',
    () => ids(visibleColumns(COLUMNS, 'tablet', TABLET_P2_MIN_WIDTH - 1)) === 'name,stock,signal,menu'],
  ['tablet at exactly 900 keeps priority 2',
    () => visibleColumns(COLUMNS, 'tablet', 900).some(c => c.id === 'sku')],
  ['unmeasured container (0) hides priority 2 until measured',
    () => ids(visibleColumns(COLUMNS, 'tablet', 0)) === 'name,stock,signal,menu'],
  ['phone keeps priority 1 plus pinned', () => ids(visibleColumns(COLUMNS, 'phone', 360)) === 'name,stock,signal,menu'],
  ['a status column with no card role is still never hidden', () => {
    const cols = [col('a', { card: 'title' }), col('st', { priority: 3, pinned: true })]
    return ids(visibleColumns(cols, 'tablet', 800)) === 'a,st' && ids(visibleColumns(cols, 'phone', 360)) === 'a,st'
  }],
  ['a priority-3 card:status column stays visible on tablet', () =>
    visibleColumns(COLUMNS, 'tablet', 1000).some(c => c.id === 'signal' && c.priority === 3)],
  ['status and pinned columns are never hidden at any tier/width', () => {
    for (const tier of ['phone', 'tablet', 'desktop']) for (const w of [0, 320, 699, 899, 900, 1279, 1440]) {
      const vis = ids(visibleColumns(COLUMNS, tier, w))
      if (!vis.includes('signal') || !vis.includes('menu')) return false
    }
    return true
  }],
  ['visible + hidden partition the columns', () => {
    const v = visibleColumns(COLUMNS, 'tablet', 800), h = hiddenColumns(COLUMNS, 'tablet', 800)
    return v.length + h.length === COLUMNS.length && !v.some(c => h.includes(c))
  }],
  ['every hidden column appears in the tablet detail model', () => {
    const d = ids(detailColumns(COLUMNS, 'tablet', 800))
    return hiddenColumns(COLUMNS, 'tablet', 800).every(c => d.includes(c.id))
  }],
  ['phone detail lists every column', () =>
    ids(detailColumns(COLUMNS, 'phone', 360)) === ids(COLUMNS)],
  ['desktop has no detail columns', () => detailColumns(COLUMNS, 'desktop', 1440).length === 0],
  ['card has exactly one title', () => {
    const c = cardFromColumns(COLUMNS, ROW)
    return c.title === 'Widget' && c.subtitle === 'W-1' && c.value === 12 && c.valueCaption === 'uds'
      && c.status === 'OK' && JSON.stringify(c.meta.map(m => m.id)) === '["supplier"]'
  }],
  ['two title columns: first wins, the other goes to meta', () => {
    const cols = [col('a', { card: 'title' }), col('b', { card: 'title' })]
    const c = cardFromColumns(cols, { a: 'A', b: 'B' })
    return c.title === 'A' && c.meta.map(m => m.id).join() === 'b'
  }],
  ['no title role: the first column becomes the title', () => {
    const cols = [col('a'), col('b', { card: 'subtitle' })]
    const c = cardFromColumns(cols, { a: 'A', b: 'B' })
    return c.title === 'A' && c.subtitle === 'B'
  }],
  ['cardCell replaces cell on the card only', () => {
    const cols = [col('a', { card: 'title', cardCell: () => 'card-a' }), col('b', { card: 'value', cardCell: () => 'card-b' })]
    const c = cardFromColumns(cols, { a: 'A', b: 'B' })
    return c.title === 'card-a' && c.value === 'card-b' && cols[0].cell({ a: 'A' }) === 'A'
  }],
  ['a pinned column with no role stays off the card but in the phone detail', () => {
    const cols = [col('a', { card: 'title' }), col('p', { pinned: true })]
    const c = cardFromColumns(cols, { a: 'A', p: 'P' })
    return c.meta.length === 0 && ids(detailColumns(cols, 'phone', 360)) === 'a,p'
  }],
]

let failed = 0
for (const [name, fn] of CASES) {
  let ok = false
  try { ok = !!fn() } catch (e) { console.error('  threw:', e.message) }
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}`)
  if (!ok) failed++
}
if (failed) { console.error(`\n${failed} failed`); process.exit(1) }
console.log(`\nall ${CASES.length} passed`)
