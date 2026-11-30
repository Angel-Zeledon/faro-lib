'use client'
// Two small SVG charts for the quality module. No chart library: the data is a
// short series and a bar list, and both must read in either theme.
import { fmtNum } from '@/lib/numberLocale'

export function TrendChart({ points, target, label }: {
  points: { period: string; value: number }[]
  target: number | null
  label: string
}) {
  if (points.length < 2) return null
  const W = 640, H = 160, P = { l: 40, r: 10, t: 10, b: 24 }
  const vals = points.map(p => p.value)
  const max = Math.max(...vals, target ?? 0) * 1.1 || 1
  const x = (i: number) => P.l + (i / (points.length - 1)) * (W - P.l - P.r)
  const y = (v: number) => H - P.b - (v / max) * (H - P.t - P.b)
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)},${y(p.value).toFixed(1)}`).join(' ')
  const ticks = [0, max / 2, max]
  const first = points[0].period, last = points[points.length - 1].period
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} style={{ width: '100%', height: 'auto', maxHeight: 200 }}>
      {ticks.map(v => (
        <g key={v}>
          <line x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} stroke="var(--border)" strokeWidth={1} />
          <text x={P.l - 6} y={y(v) + 4} textAnchor="end" fontSize={10} fill="var(--muted)">{fmtNum(v, { maximumFractionDigits: 1 })}%</text>
        </g>
      ))}
      {target != null && target <= max && (
        <line x1={P.l} x2={W - P.r} y1={y(target)} y2={y(target)} stroke="#B7791F" strokeWidth={1.2} strokeDasharray="5 4" />
      )}
      <path d={path} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" />
      {points.length <= 60 && points.map((p, i) => <circle key={i} cx={x(i)} cy={y(p.value)} r={2.5} fill="var(--accent)" />)}
      <text x={P.l} y={H - 6} fontSize={10} fill="var(--muted)">{first}</text>
      <text x={W - P.r} y={H - 6} fontSize={10} fill="var(--muted)" textAnchor="end">{last}</text>
    </svg>
  )
}

export function ShareBars({ rows }: { rows: { name: string; share: number; note?: string }[] }) {
  return (
    <div style={{ display: 'grid', gap: 8 }}>
      {rows.map(r => (
        <div key={r.name} style={{ display: 'grid', gridTemplateColumns: 'minmax(90px, 160px) 1fr 52px', gap: 10, alignItems: 'center', fontSize: 13 }}>
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={r.name}>{r.name}</span>
          <div style={{ background: 'var(--surface-2)', borderRadius: 4, height: 10, overflow: 'hidden' }}>
            <div style={{ width: `${Math.max(2, r.share * 100)}%`, height: '100%', background: 'var(--accent)' }} />
          </div>
          <span style={{ color: 'var(--muted)', textAlign: 'right' }}>{fmtNum(r.share * 100, { maximumFractionDigits: 0 })}%</span>
        </div>
      ))}
    </div>
  )
}
