// Responsive chart helpers (lib/chartResponsive.ts), in plain node.
//
//   node Frontend/tests/chart_responsive.mjs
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

const { responsiveEcharts, svgAxisTicks, MIN_FONT } = await import(pathToFileURL(resolve(here, '../src/lib/chartResponsive.ts')).href)

let failed = 0
function check(name, ok, extra = '') {
  if (!ok) failed++
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : '  ' + extra}`)
}

const base = () => ({
  legend: { data: ['a', 'b'] },
  tooltip: { trigger: 'axis' },
  grid: { left: 10 },
  xAxis: { type: 'category', data: Array.from({ length: 60 }, (_, i) => `d${i}`), axisLabel: { fontSize: 9 } },
  yAxis: { type: 'value', axisLabel: { fontSize: 8 } },
  series: [{ type: 'line', data: [] }],
})

for (const tier of ['phone', 'tablet', 'desktop']) {
  const input = base()
  const snapshot = JSON.stringify(input)
  const out = responsiveEcharts(input, tier, { unit: 'units' })
  check(`${tier}: input is not mutated`, JSON.stringify(input) === snapshot)
  check(`${tier}: x label font >= 12`, out.xAxis.axisLabel.fontSize >= MIN_FONT, out.xAxis.axisLabel.fontSize)
  check(`${tier}: y label font >= 12`, out.yAxis.axisLabel.fontSize >= MIN_FONT)
  check(`${tier}: unit on y axis`, out.yAxis.name === 'units')
  check(`${tier}: containLabel`, out.grid.containLabel === true)
  const cap = { phone: 5, tablet: 8, desktop: Infinity }[tier]
  if (cap !== Infinity) {
    const step = out.xAxis.axisLabel.interval + 1
    const shown = Math.ceil(60 / step)
    check(`${tier}: at most ${cap} x labels (shown ${shown})`, shown <= cap, shown)
  }
  const touch = tier !== 'desktop'
  check(`${tier}: tooltip triggerOn`, touch ? (out.tooltip.triggerOn === 'click' && out.tooltip.confine === true) : out.tooltip.triggerOn !== 'click')
}
const phone = responsiveEcharts(base(), 'phone', { unit: 'u' })
check('phone: legend scroll at bottom', phone.legend.type === 'scroll' && phone.legend.bottom === 0)
check('tablet: legend untouched', responsiveEcharts(base(), 'tablet', { unit: 'u' }).legend.type === undefined)
// array-form axes and tiny series
const arr = responsiveEcharts({ ...base(), yAxis: [{ type: 'value' }, { type: 'value' }] }, 'phone', { unit: 'u' })
check('array yAxis: unit on first, fonts >= 12', arr.yAxis[0].name === 'u' && arr.yAxis.every(a => a.axisLabel.fontSize >= 12))
const few = responsiveEcharts({ ...base(), xAxis: { type: 'category', data: ['a', 'b', 'c'] } }, 'phone', { unit: 'u' })
check('few categories: every label shown', few.xAxis.axisLabel.interval === 0)

for (const n of [2, 4, 6]) {
  const t = svgAxisTicks(0, 1000, n)
  check(`svgAxisTicks n=${n}: within [2, ${n}], covers range`, t.length >= 2 && t.length <= n && t[0] <= 0 && t[t.length - 1] >= 1000, JSON.stringify(t))
}
const odd = svgAxisTicks(3.2, 97.9, 5)
check('svgAxisTicks nice values, ascending', odd.length <= 5 && odd.every((v, i) => i === 0 || v > odd[i - 1]), JSON.stringify(odd))
check('svgAxisTicks flat range', svgAxisTicks(5, 5, 4).length >= 1)

// 4: sweep category length 1..365
{
  let bad = []
  for (const [tier, cap] of [['phone', 5], ['tablet', 8]]) {
    for (let n = 1; n <= 365; n++) {
      const o = responsiveEcharts({ xAxis: { data: Array.from({ length: n }, (_, i) => i) }, yAxis: {} }, tier, { unit: 'u' })
      const shown = Math.ceil(n / (o.xAxis.axisLabel.interval + 1))
      if (shown > cap) bad.push(`${tier}:${n}->${shown}`)
    }
  }
  check('sweep 1..365: phone <= 5, tablet <= 8 (untyped xAxis = category)', bad.length === 0, bad.slice(0, 5).join(' '))
}
{
  const o = responsiveEcharts({ xAxis: { type: 'category', data: Array.from({ length: 60 }, (_, i) => i), axisLabel: { interval: 29 } }, yAxis: {} }, 'phone', {})
  check('caller stricter interval is kept', o.xAxis.axisLabel.interval === 29)
  const d = responsiveEcharts({ dataset: { source: [] }, xAxis: { type: 'category' }, yAxis: {} }, 'phone', {})
  check('dataset-fed category axis: interval auto', d.xAxis.axisLabel.interval === 'auto')
}
{
  const pie = responsiveEcharts({ series: [{ type: 'pie', data: [] }], legend: {} }, 'phone', { unit: 'u' })
  check('pie (no axes): no axes invented, containLabel set', pie.xAxis === undefined && pie.yAxis === undefined && pie.grid.containLabel === true)
  const ax = responsiveEcharts({ xAxis: [{ type: 'category', data: Array.from({ length: 40 }, (_, i) => i) }, { type: 'value' }], yAxis: {} }, 'tablet', {})
  check('array xAxis: each axis handled', Math.ceil(40 / (ax.xAxis[0].axisLabel.interval + 1)) <= 8 && ax.xAxis[1].splitNumber <= 8 && ax.xAxis[1].axisLabel.fontSize >= 12)
  const hbar = responsiveEcharts({ xAxis: { type: 'value' }, yAxis: { type: 'category', data: ['a'] } }, 'phone', { unit: 'u' })
  check('horizontal bars: unit not put on category y axis', hbar.yAxis.name === undefined)
  const two = responsiveEcharts({ yAxis: [{ type: 'category' }, { type: 'value' }, { type: 'value' }] }, 'phone', { unit: 'u' })
  check('unit on first value y axis only', two.yAxis[0].name === undefined && two.yAxis[1].name === 'u' && two.yAxis[2].name === undefined)
  const named = responsiveEcharts({ yAxis: { type: 'value', name: 'Mine' } }, 'phone', { unit: 'u' })
  check('existing y name not overwritten', named.yAxis.name === 'Mine')
}
{
  const isNice = step => { const m = step / Math.pow(10, Math.floor(Math.log10(step))); return [1, 2, 5].some(x => Math.abs(m - x) < 1e-6) }
  let bad = []
  for (const [lo, hi] of [[0, 1000], [3.2, 97.9], [-50, 50], [-1234, -3], [0, 0.07], [12, 13]]) {
    for (const n of [2, 3, 4, 5, 6]) {
      const t = svgAxisTicks(lo, hi, n)
      const steps = t.slice(1).map((v, i) => v - t[i])
      if (t.length > Math.max(n, 3) || t[0] > lo || t[t.length - 1] < hi || !steps.every(st => Math.abs(st - steps[0]) < 1e-9 && isNice(st))) bad.push(`${lo}..${hi} n=${n}: ${JSON.stringify(t)}`)
    }
  }
  check('svgAxisTicks: 1/2/5 steps, covers negative and fractional ranges, <= max(n,3)', bad.length === 0, bad.slice(0, 3).join(' | '))
  check('svgAxisTicks min==max, negative', JSON.stringify(svgAxisTicks(-7, -7, 4)) === '[-7]')
  check('svgAxisTicks reversed args', svgAxisTicks(10, 0, 4)[0] <= 0)
}

if (failed) { console.log(`${failed} check(s) failed`); process.exit(1) }
console.log('all chart responsive checks passed')
