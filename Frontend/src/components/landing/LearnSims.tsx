'use client'
// The four simulators of "Aprende". Each one computes with the same rule the
// engine applies (see the header of i18n/landingLearn.ts for where each rule
// lives); the data are invented and every simulator says so.
import { useMemo, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { LEARN, type LearnSimKey } from '@/i18n/landingLearn'
import { LearnChart, LearnSlider, normal, seeded } from '@/components/landing/learnChart'

const ACCENT = 'var(--lp-accent)'
const BEAM = 'var(--lp-beam)'
const MUTED = 'var(--lp-dim)'
const RED = 'var(--lp-red)'
const AMBER = 'var(--lp-amber)'

function useSimCopy(key: LearnSimKey) {
  const { lang } = useLanguage()
  return { S: LEARN[lang].sims[key], badge: LEARN[lang].ui.simBadge, lang }
}

function fmt(lang: string, v: number, digits = 0) {
  return v.toLocaleString(lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR', {
    minimumFractionDigits: digits, maximumFractionDigits: digits,
  })
}

function SimFrame({ title, lead, badge, note, children }: {
  title: string; lead: string; badge: string; note: string; children: React.ReactNode
}) {
  return (
    <section className="ln-sim" aria-label={title}>
      <div className="ln-sim-head">
        <h3 className="ln-sim-title">{title}</h3>
        <span className="ln-sim-badge">{badge}</span>
      </div>
      <p className="ln-sim-lead">{lead}</p>
      {children}
      <p className="ln-sim-note">{note}</p>
    </section>
  )
}

function Stat({ value, label }: { value: string; label: string }) {
  return <div className="ln-stat"><b>{value}</b><span>{label}</span></div>
}

const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length)
const variance = (xs: number[]) => { const m = mean(xs); return mean(xs.map(x => (x - m) ** 2)) }

// ── 1. A time series: level, trend, weekly season, noise ────────────────────
function SeriesSim() {
  const { S, badge, lang } = useSimCopy('series')
  const L = S.labels
  const [level, setLevel] = useState(40)
  const [trend, setTrend] = useState(3)
  const [season, setSeason] = useState(40)
  const [noise, setNoise] = useState(15)
  const N = 56
  const { sales, signal, strength, cv } = useMemo(() => {
    const rand = seeded(7)
    const z = Array.from({ length: N }, () => normal(rand))
    // Weekly shape: weekends heavier, centred on zero so the level stays the level.
    const shape = [-0.35, -0.3, -0.2, -0.05, 0.2, 0.45, 0.25]
    const signal: number[] = []
    const sales: number[] = []
    const seasonal: number[] = []
    const resid: number[] = []
    for (let i = 0; i < N; i++) {
      const base = level * (1 + (trend / 100) * (i / 7))
      const s = base * (season / 100) * shape[i % 7] * 2
      const e = base * (noise / 100) * z[i]
      signal.push(base + s)
      seasonal.push(s)
      resid.push(e)
      sales.push(Math.max(0, base + s + e))
    }
    // The engine's test: 1 - var(resid) / var(seasonal + resid) (FC/data/quality.py).
    const sr = seasonal.map((v, i) => v + resid[i])
    const strength = Math.max(0, 1 - variance(resid) / Math.max(1e-9, variance(sr)))
    const cv = Math.sqrt(variance(sales)) / Math.max(1e-9, Math.abs(mean(sales)))
    return { sales, signal, strength, cv }
  }, [level, trend, season, noise])
  const verdict = cv >= 1.5 ? L.volatile : strength > 0.3 ? L.seasonal : L.stable
  return (
    <SimFrame title={S.title} lead={S.lead} badge={badge} note={S.note}>
      <LearnChart n={N} ariaLabel={S.chartLabel} yMin={0}
        bars={{ values: sales, color: BEAM, label: L.sales }}
        lines={[{ values: signal, color: ACCENT, label: L.signal, width: 2.4 }]} />
      <div className="ln-controls">
        <LearnSlider label={L.level} value={level} min={10} max={100} step={5} onChange={setLevel} format={v => `${v} ${L.units}`} />
        <LearnSlider label={L.trend} value={trend} min={-10} max={10} step={1} onChange={setTrend} format={v => `${v > 0 ? '+' : ''}${v}%`} />
        <LearnSlider label={L.season} value={season} min={0} max={100} step={5} onChange={setSeason} format={v => `${v}%`} />
        <LearnSlider label={L.noise} value={noise} min={0} max={80} step={5} onChange={setNoise} format={v => `${v}%`} />
      </div>
      <div className="ln-readout">
        <Stat value={fmt(lang, strength, 2)} label={L.strength} />
        <Stat value={fmt(lang, cv, 2)} label={L.cv} />
        <Stat value={verdict} label={L.label} />
      </div>
    </SimFrame>
  )
}

// ── 2. Intermittent demand: moving average vs Croston (SBA, alpha 0.1) ──────
function crostonSba(xs: number[], alpha = 0.1): (number | null)[] {
  // FC/models/croston.py: sizes and intervals smoothed separately, rate z/p × (1 − α/2).
  let z: number | null = null
  let p: number | null = null
  let q = 1
  return xs.map(x => {
    if (x > 0) {
      if (z == null || p == null) { z = x; p = q } else { z = z + alpha * (x - z); p = p + alpha * (q - p) }
      q = 1
    } else {
      q += 1
    }
    return z != null && p != null ? (z / p) * (1 - alpha / 2) : null
  })
}

function IntermittentSim() {
  const { S, badge, lang } = useSimCopy('intermittent')
  const L = S.labels
  const [prob, setProb] = useState(15)
  const [size, setSize] = useState(6)
  const [seed, setSeed] = useState(3)
  const N = 60
  const { sales, avg, croston, zeros } = useMemo(() => {
    const rand = seeded(seed * 101 + 9)
    const sales = Array.from({ length: N }, () =>
      rand() < prob / 100 ? Math.max(1, Math.round(size * (0.5 + rand()))) : 0)
    const avg = sales.map((_, i) => (i < 13 ? null : mean(sales.slice(i - 13, i + 1))))
    return { sales, avg, croston: crostonSba(sales), zeros: sales.filter(v => v === 0).length / N }
  }, [prob, size, seed])
  const rate = croston[N - 1] ?? 0
  return (
    <SimFrame title={S.title} lead={S.lead} badge={badge} note={S.note}>
      <LearnChart n={N} ariaLabel={S.chartLabel} yMin={0}
        bars={{ values: sales, color: BEAM, label: L.sales }}
        lines={[
          { values: avg, color: MUTED, label: L.avg, dashed: true },
          { values: croston, color: ACCENT, label: L.croston, width: 2.6 },
        ]} />
      <div className="ln-controls">
        <LearnSlider label={L.prob} value={prob} min={3} max={70} step={1} onChange={setProb} format={v => `${v}%`} />
        <LearnSlider label={L.size} value={size} min={1} max={20} step={1} onChange={setSize} />
        <button type="button" className="btn-ghost" onClick={() => setSeed(s => s + 1)}
                style={{ alignSelf: 'end', justifySelf: 'start' }}>{L.resample}</button>
      </div>
      <div className="ln-readout">
        <Stat value={`${fmt(lang, zeros * 100)}%`} label={L.zeros} />
        <Stat value={zeros >= 0.4 ? L.yes : L.no} label={L.intermittent} />
        <Stat value={fmt(lang, rate * 15, 1)} label={L.lead} />
      </div>
    </SimFrame>
  )
}

// ── 3. The band: empirical quantiles of backtest errors per step ahead ──────
function quantile(sorted: number[], q: number) {
  if (sorted.length === 0) return 0
  const pos = (sorted.length - 1) * q
  const lo = Math.floor(pos)
  const hi = Math.ceil(pos)
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo)
}

function UncertaintySim() {
  const { S, badge, lang } = useSimCopy('uncertainty')
  const L = S.labels
  const [noise, setNoise] = useState(25)
  const HIST = 56
  const H = 14
  const out = useMemo(() => {
    const rand = seeded(11)
    // A product whose level wanders (so errors grow with distance) plus daily noise.
    const series: number[] = []
    let lvl = 50
    for (let i = 0; i < HIST + 120; i++) {
      // The level drifts more than a day jumps: that drift is what makes a
      // forecast further away miss by more, so the band visibly opens.
      lvl = Math.max(5, lvl + normal(rand) * (noise / 10))
      series.push(Math.max(0, lvl + normal(rand) * lvl * (noise / 300)))
    }
    const past = series.slice(0, 120)
    const hist = series.slice(120)
    // The "model": the mean of the last 14 days. Tested at every origin of the
    // past, errors are kept per step ahead (FC/evaluation/conformal.py does the
    // same with the winning model's out-of-fold errors).
    const errs: number[][] = Array.from({ length: H }, () => [])
    for (let o = 14; o + H <= past.length; o++) {
      const f = mean(past.slice(o - 14, o))
      for (let h = 0; h < H; h++) errs[h].push(past[o + h] - f)
    }
    const point = mean(hist.slice(-14))
    const qs = errs.map(e => { const s = [...e].sort((a, b) => a - b); return [quantile(s, 0.05), quantile(s, 0.95)] })
    const pad = (arr: (number | null)[]) => [...Array(HIST).fill(null), ...arr]
    const fc = pad(Array(H).fill(point))
    fc[HIST - 1] = hist[HIST - 1]
    return {
      hist: [...hist, ...Array(H).fill(null)],
      fc,
      lower: pad(qs.map(([lo]) => Math.max(0, point + lo))),
      upper: pad(qs.map(([, hi]) => point + hi)),
      w1: qs[0][1] - qs[0][0],
      w14: qs[H - 1][1] - qs[H - 1][0],
    }
  }, [noise])
  return (
    <SimFrame title={S.title} lead={S.lead} badge={badge} note={S.note}>
      <LearnChart n={HIST + H} ariaLabel={S.chartLabel} yMin={0} xMarker={HIST - 1}
        bands={[{ lower: out.lower, upper: out.upper, color: ACCENT, label: L.band }]}
        lines={[
          { values: out.hist, color: MUTED, label: L.history, width: 1.8 },
          { values: out.fc, color: ACCENT, label: L.forecast, width: 2.6 },
        ]} />
      <div className="ln-controls">
        <LearnSlider label={L.noise} value={noise} min={5} max={60} step={5} onChange={setNoise} format={v => `${v}%`} />
      </div>
      <div className="ln-readout">
        <Stat value={`${fmt(lang, out.w1)} ${L.units}`} label={L.width1} />
        <Stat value={`${fmt(lang, out.w14)} ${L.units}`} label={L.width14} />
      </div>
    </SimFrame>
  )
}

// ── 4. Safety stock and reorder point ───────────────────────────────────────
// backend/inventory/service.py: z from the service level; SS combines the
// demand term and the lead-time term in quadrature; both over the protection
// interval L + R (R = the 7-day review period StockAI assumes when a supplier
// has no cadence of its own); ROP = d·(L+R) + SS.
function zFor(p: number) {
  // Acklam's rational approximation of the inverse normal (|error| < 1.2e-9).
  const a = [-39.6968302866538, 220.946098424521, -275.928510446969, 138.357751867269, -30.6647980661472, 2.50662827745924]
  const b = [-54.4760987982241, 161.585836858041, -155.698979859887, 66.8013118877197, -13.2806815528857]
  const c = [-0.00778489400243029, -0.322396458041136, -2.40075827716184, -2.54973253934373, 4.37466414146497, 2.93816398269878]
  const d = [0.00778469570904146, 0.32246712907004, 2.445134137143, 3.75440866190742]
  const pl = 0.02425
  if (p < pl) { const q = Math.sqrt(-2 * Math.log(p)); return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1) }
  if (p > 1 - pl) { const q = Math.sqrt(-2 * Math.log(1 - p)); return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1) }
  const q = p - 0.5; const r = q * q
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
}

// backend/inventory/defaults.py DEFAULT_REVIEW_PERIOD_DAYS.
const REVIEW_DAYS = 7

function BuyingSim() {
  const { S, badge, lang } = useSimCopy('buying')
  const L = S.labels
  const [demand, setDemand] = useState(10)
  const [sd, setSd] = useState(4)
  const [lead, setLead] = useState(12)
  const [leadSd, setLeadSd] = useState(2)
  const [service, setService] = useState(95)
  const z = zFor(service / 100)
  const protection = lead + REVIEW_DAYS
  const ss = Math.sqrt((z * sd * Math.sqrt(protection)) ** 2 + (z * demand * leadSd) ** 2)
  const rop = demand * protection + ss
  const days = 40
  // Independent of the cushion, so moving the service level visibly moves the
  // two dashed lines instead of rescaling the whole picture with them.
  const start = demand * (lead + 25)
  const stock = Array.from({ length: days }, (_, i) => Math.max(0, start - demand * i))
  return (
    <SimFrame title={S.title} lead={S.lead} badge={badge} note={S.note}>
      <LearnChart n={days} ariaLabel={S.chartLabel} yMin={0}
        lines={[{ values: stock, color: MUTED, label: L.stock, width: 2.2 }]}
        rules={[{ value: rop, color: AMBER, label: L.rop }, { value: ss, color: RED, label: L.ss }]} />
      <div className="ln-controls">
        <LearnSlider label={L.service} value={service} min={80} max={99.5} step={0.5} onChange={setService} format={v => `${fmt(lang, v, 1)}%`} />
        <LearnSlider label={L.demand} value={demand} min={1} max={50} step={1} onChange={setDemand} />
        <LearnSlider label={L.sd} value={sd} min={0} max={30} step={1} onChange={setSd} />
        <LearnSlider label={L.lead} value={lead} min={1} max={60} step={1} onChange={setLead} />
        <LearnSlider label={L.leadSd} value={leadSd} min={0} max={15} step={1} onChange={setLeadSd} />
      </div>
      <div className="ln-readout">
        <Stat value={fmt(lang, z, 2)} label={L.z} />
        <Stat value={`${fmt(lang, ss)} ${L.units}`} label={L.ss} />
        <Stat value={`${fmt(lang, rop)} ${L.units}`} label={L.rop} />
      </div>
    </SimFrame>
  )
}

export function LearnSim({ sim }: { sim: LearnSimKey }) {
  switch (sim) {
    case 'series': return <SeriesSim />
    case 'intermittent': return <IntermittentSim />
    case 'uncertainty': return <UncertaintySim />
    case 'buying': return <BuyingSim />
  }
}
