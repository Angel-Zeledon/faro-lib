/**
 * Responsive helpers for charts: an ECharts option transform and a tick
 * generator for the hand-written SVG charts. Pure, no React, so they run in
 * plain node (tests/chart_responsive.mjs).
 */
import type { Tier } from './breakpoints'

/** Smallest axis / legend label, in px, on every tier. */
export const MIN_FONT = 12

/** Most x labels shown per tier (desktop is not capped). */
export const MAX_X_LABELS: Record<Tier, number> = { phone: 5, tablet: 8, desktop: Infinity }

type Obj = Record<string, any>

const asArray = <T,>(v: T | T[] | undefined): T[] => (v == null ? [] : Array.isArray(v) ? v : [v])

function withFont(axis: Obj): Obj {
  const label = axis.axisLabel ?? {}
  return { ...axis, axisLabel: { ...label, fontSize: Math.max(MIN_FONT, label.fontSize ?? MIN_FONT) } }
}

/** `interval` for a category axis so that at most `max` labels are drawn. */
function categoryInterval(count: number, max: number): number {
  if (count <= max) return 0
  // ECharts shows every (interval + 1)th label.
  return Math.ceil(count / max) - 1
}

/**
 * Returns a new option tuned for the tier. Never mutates the input.
 *  - tooltip opens on tap and stays inside the chart on touch tiers
 *  - axis labels are at least 12 px
 *  - x labels are thinned to at most 5 (phone) / 8 (tablet)
 *  - the y axis carries the unit
 *  - the grid contains the labels
 *  - on a phone the legend scrolls at the bottom
 */
export function responsiveEcharts(option: Obj, tier: Tier, opts: { unit?: string } = {}): Obj {
  const touch = tier !== 'desktop'
  const out: Obj = { ...option }

  out.tooltip = touch
    ? { ...(option.tooltip ?? {}), triggerOn: 'click', confine: true }
    : option.tooltip

  out.grid = Array.isArray(option.grid)
    ? option.grid.map((g: Obj) => ({ ...g, containLabel: true }))
    : { ...(option.grid ?? {}), containLabel: true }

  const cap = MAX_X_LABELS[tier]
  const xs = asArray<Obj>(option.xAxis).map(axis => {
    const a = withFont(axis)
    if (!Number.isFinite(cap)) return a
    const type = axis.type ?? 'category' // ECharts default
    if (type === 'category') {
      const data: unknown[] | undefined = axis.data
      const prev = axis.axisLabel?.interval
      if (Array.isArray(data)) {
        const ours = categoryInterval(data.length, cap)
        // Keep a caller's stricter (larger) numeric interval.
        a.axisLabel.interval = typeof prev === 'number' ? Math.max(prev, ours) : ours
      } else if (data == null && option.dataset != null && typeof prev !== 'number') {
        a.axisLabel.interval = 'auto' // length unknown: let ECharts thin the labels
      }
    } else {
      a.splitNumber = Math.min(axis.splitNumber ?? cap, cap)
    }
    return a
  })
  if (option.xAxis != null) out.xAxis = Array.isArray(option.xAxis) ? xs : xs[0]

  // The unit goes on the first value-type y axis (not a category axis, as in
  // horizontal bars), and never replaces a name the caller set.
  const unitAt = asArray<Obj>(option.yAxis).findIndex(
    a => (a.type ?? 'value') !== 'category' && a.name == null,
  )
  const firstValue = asArray<Obj>(option.yAxis).findIndex(a => (a.type ?? 'value') !== 'category')
  const ys = asArray<Obj>(option.yAxis).map((axis, i) => {
    const a = withFont(axis)
    if (opts.unit && i === firstValue && i === unitAt) a.name = opts.unit
    return a
  })
  if (option.yAxis != null) out.yAxis = Array.isArray(option.yAxis) ? ys : ys[0]

  if (option.legend != null) {
    const legends = asArray<Obj>(option.legend).map(l => {
      const base = { ...l, textStyle: { ...(l.textStyle ?? {}), fontSize: Math.max(MIN_FONT, l.textStyle?.fontSize ?? MIN_FONT) } }
      return tier === 'phone' ? { ...base, type: 'scroll', bottom: 0, top: 'auto' } : base
    })
    out.legend = Array.isArray(option.legend) ? legends : legends[0]
  }
  return out
}

/**
 * "Nice" tick values for a hand-written SVG axis: at most `n` ticks (at least
 * 2 unless the range is flat), on 1/2/5 x 10^k steps, covering [min, max].
 */
export function svgAxisTicks(min: number, max: number, n: number): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return []
  if (max < min) [min, max] = [max, min]
  if (max === min) return [min]
  const count = Math.max(2, Math.floor(n))
  const raw = (max - min) / (count - 1)
  const mag = Math.pow(10, Math.floor(Math.log10(raw)))
  let step = mag
  for (const m of [1, 2, 5, 10]) {
    step = m * mag
    const first = Math.floor(min / step) * step
    const last = Math.ceil(max / step) * step
    if (Math.round((last - first) / step) + 1 <= count) break
  }
  const first = Math.floor(min / step) * step
  const last = Math.ceil(max / step) * step
  const ticks: number[] = []
  for (let v = first; v <= last + step / 2; v += step) {
    ticks.push(Number(v.toFixed(10)))
  }
  // Safety net: never more than max(n, 3) ticks.
  const limit = Math.max(count, 3)
  if (ticks.length <= limit) return ticks
  const every = Math.ceil(ticks.length / limit)
  return ticks.filter((_, i) => i % every === 0)
}
