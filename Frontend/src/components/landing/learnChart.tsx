'use client'
// A small SVG chart for the "Aprende" simulators: lines, bars and a shaded
// band over a shared x axis, in the landing's own colours (light and dark).
// No charting library: the simulators redraw on every slider move and need
// nothing more than this.

export interface ChartLine { values: (number | null)[]; color: string; width?: number; dashed?: boolean; label: string }
export interface ChartBand { lower: (number | null)[]; upper: (number | null)[]; color: string; label: string }
export interface ChartBars { values: number[]; color: string; label: string }
export interface ChartRule { value: number; color: string; label: string }

export function LearnChart({
  n, lines = [], bands = [], bars, rules = [], yMin, yMax, height = 240, ariaLabel, xMarker,
}: {
  n: number
  lines?: ChartLine[]
  bands?: ChartBand[]
  bars?: ChartBars
  rules?: ChartRule[]
  yMin?: number
  yMax?: number
  height?: number
  ariaLabel: string
  /** An index after which the chart is "the future" (shaded background). */
  xMarker?: number
}) {
  const W = 640
  const H = height
  const pad = { l: 8, r: 8, t: 10, b: 10 }
  const all: number[] = []
  lines.forEach(l => l.values.forEach(v => v != null && all.push(v)))
  bands.forEach(b => { b.lower.forEach(v => v != null && all.push(v)); b.upper.forEach(v => v != null && all.push(v)) })
  bars?.values.forEach(v => all.push(v))
  rules.forEach(r => all.push(r.value))
  const lo = yMin ?? Math.min(0, ...all)
  const hi = yMax ?? Math.max(1, ...all) * 1.08
  const x = (i: number) => pad.l + (i / Math.max(1, n - 1)) * (W - pad.l - pad.r)
  const y = (v: number) => H - pad.b - ((v - lo) / Math.max(1e-9, hi - lo)) * (H - pad.t - pad.b)

  const path = (vals: (number | null)[]) => {
    let d = ''
    let pen = false
    vals.forEach((v, i) => {
      if (v == null) { pen = false; return }
      d += `${pen ? 'L' : 'M'}${x(i).toFixed(1)},${y(v).toFixed(1)} `
      pen = true
    })
    return d
  }
  const area = (lower: (number | null)[], upper: (number | null)[]) => {
    const idx = lower.map((v, i) => (v != null && upper[i] != null ? i : -1)).filter(i => i >= 0)
    if (idx.length < 2) return ''
    const top = idx.map(i => `${x(i).toFixed(1)},${y(upper[i] as number).toFixed(1)}`)
    const bottom = [...idx].reverse().map(i => `${x(i).toFixed(1)},${y(lower[i] as number).toFixed(1)}`)
    return `M${top.join(' L')} L${bottom.join(' L')} Z`
  }
  const barW = Math.max(2, (W - pad.l - pad.r) / Math.max(1, n) * 0.7)

  return (
    <figure className="ln-chart">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={ariaLabel} preserveAspectRatio="none">
        {xMarker != null && (
          <rect x={x(xMarker)} y={pad.t} width={W - pad.r - x(xMarker)} height={H - pad.t - pad.b}
                fill="var(--lp-accent-bg)" />
        )}
        <line x1={pad.l} x2={W - pad.r} y1={y(Math.max(lo, 0))} y2={y(Math.max(lo, 0))}
              stroke="var(--lp-border-strong)" strokeWidth={1} />
        {bands.map(b => <path key={b.label} d={area(b.lower, b.upper)} fill={b.color} opacity={0.22} />)}
        {bars && bars.values.map((v, i) => (
          <rect key={i} x={x(i) - barW / 2} y={y(Math.max(v, 0))} width={barW}
                height={Math.max(0, y(0) - y(Math.max(v, 0)))} fill={bars.color} opacity={0.75} rx={1.5} />
        ))}
        {rules.map(r => (
          <line key={r.label} x1={pad.l} x2={W - pad.r} y1={y(r.value)} y2={y(r.value)}
                stroke={r.color} strokeWidth={2} strokeDasharray="6 5" />
        ))}
        {lines.map(l => (
          <path key={l.label} d={path(l.values)} fill="none" stroke={l.color} strokeWidth={l.width ?? 2.2}
                strokeDasharray={l.dashed ? '6 5' : undefined} strokeLinejoin="round" strokeLinecap="round"
                vectorEffect="non-scaling-stroke" />
        ))}
      </svg>
      <figcaption className="ln-legend">
        {[...(bars ? [{ label: bars.label, color: bars.color, kind: 'bar' }] : []),
          ...bands.map(b => ({ label: b.label, color: b.color, kind: 'band' })),
          ...lines.map(l => ({ label: l.label, color: l.color, kind: l.dashed ? 'dash' : 'line' })),
          ...rules.map(r => ({ label: r.label, color: r.color, kind: 'dash' }))].map(item => (
          <span key={item.label} className="ln-key">
            <i className={`ln-swatch is-${item.kind}`} style={{ background: item.kind === 'dash' ? 'none' : item.color, borderColor: item.color }} />
            {item.label}
          </span>
        ))}
      </figcaption>
    </figure>
  )
}

/** A labelled range input with its current value printed beside it. */
export function LearnSlider({ label, value, min, max, step, onChange, format }: {
  label: string; value: number; min: number; max: number; step: number
  onChange: (v: number) => void; format?: (v: number) => string
}) {
  return (
    <label className="ln-slider">
      <span className="ln-slider-head">
        <span>{label}</span>
        <output>{format ? format(value) : value}</output>
      </span>
      <input type="range" min={min} max={max} step={step} value={value}
             onChange={e => onChange(Number(e.target.value))} />
    </label>
  )
}

/** Deterministic pseudo-random numbers, so a chart does not jump on re-render. */
export function seeded(seed: number) {
  let s = seed >>> 0
  return () => {
    s = (s + 0x6D2B79F5) >>> 0
    let t = s
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

/** A standard normal draw from two uniforms (Box–Muller). */
export function normal(rand: () => number) {
  const u = Math.max(1e-12, rand())
  const v = rand()
  return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v)
}

export const LEARN_CHART_CSS = `
.ln-sim { margin: 26px 0 8px; border: 1px solid var(--lp-border); border-radius: 16px; background: var(--lp-bg); padding: 22px 22px 18px; max-width: 760px; }
.ln-sim-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 6px; }
.ln-sim-title { font-family: var(--font-brand), system-ui, sans-serif; font-size: 17px; font-weight: 600; color: var(--lp-text); margin: 0; }
.ln-sim-badge { font-size: 11.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); }
.ln-sim-lead { font-size: 14.5px; color: var(--lp-body); line-height: 1.6; margin: 0 0 14px; }
.ln-chart { margin: 0; }
.ln-chart svg { width: 100%; height: auto; display: block; border-radius: 10px; background: var(--lp-surface); }
.ln-legend { display: flex; flex-wrap: wrap; gap: 6px 16px; margin-top: 10px; font-size: 12.5px; color: var(--lp-muted); }
.ln-key { display: inline-flex; align-items: center; gap: 7px; }
.ln-swatch { display: inline-block; width: 16px; height: 4px; border-radius: 2px; border: 0 solid; }
.ln-swatch.is-bar { height: 10px; width: 10px; }
.ln-swatch.is-band { height: 10px; opacity: 0.4; }
.ln-swatch.is-dash { height: 0; border-top-width: 2px; border-style: dashed; }
.ln-controls { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px 22px; margin-top: 18px; }
.ln-slider { display: flex; flex-direction: column; gap: 6px; font-size: 13.5px; color: var(--lp-body); }
.ln-slider-head { display: flex; justify-content: space-between; gap: 10px; }
.ln-slider output { font-weight: 700; color: var(--lp-text); font-variant-numeric: tabular-nums; }
.ln-slider input { width: 100%; accent-color: var(--lp-accent); }
.ln-readout { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-top: 16px; }
.ln-stat { border: 1px solid var(--lp-border); border-radius: 12px; padding: 10px 12px; }
.ln-stat b { display: block; font-size: 20px; color: var(--lp-text); font-variant-numeric: tabular-nums; }
.ln-stat span { font-size: 12.5px; color: var(--lp-muted); }
.ln-sim-note { font-size: 13px; color: var(--lp-muted); line-height: 1.6; margin: 14px 0 0; }
@media (max-width: 640px) { .ln-sim { padding: 16px 14px 14px; } }
`
