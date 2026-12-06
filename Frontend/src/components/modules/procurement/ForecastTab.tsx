'use client'
import { useState } from 'react'

import { procPriceForecast, type ProcPriceForecast } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import Spinner from '@/components/ui/Spinner'
import { InlineError } from '@/components/ui/States'
import { C, Card, Muted, buttonStyle, fieldStyle, num, price } from './shared'

/** History points and the forecast band drawn as one inline SVG (no chart library). */
function Spark({ d }: { d: ProcPriceForecast }) {
  const W = 560, H = 160, P = 10
  const hist = d.history.map(h => ({ t: new Date(h.at).getTime(), y: h.price }))
  if (hist.length === 0) return null
  const lastT = hist[hist.length - 1].t
  const fut = d.forecast.map(f => ({ t: lastT + f.horizon_days * 86400000, ...f }))
  const ts = [...hist.map(h => h.t), ...fut.map(f => f.t)]
  const ys = [...hist.map(h => h.y), ...fut.flatMap(f => [f.low, f.high])]
  const t0 = Math.min(...ts), t1 = Math.max(...ts), y0 = Math.min(...ys), y1 = Math.max(...ys)
  const x = (v: number) => P + ((v - t0) / Math.max(t1 - t0, 1)) * (W - 2 * P)
  const y = (v: number) => H - P - ((v - y0) / Math.max(y1 - y0, 1e-9)) * (H - 2 * P)
  const line = hist.map((h, i) => `${i ? 'L' : 'M'}${x(h.t)},${y(h.y)}`).join(' ')
  const band = [...fut.map(f => `${x(f.t)},${y(f.high)}`), ...[...fut].reverse().map(f => `${x(f.t)},${y(f.low)}`)].join(' ')
  const center = [`${x(lastT)},${y(hist[hist.length - 1].y)}`, ...fut.map(f => `${x(f.t)},${y(f.price)}`)].join(' ')
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" style={{ maxWidth: W, display: 'block' }}>
      <polygon points={band} fill="var(--accent)" opacity="0.15" />
      <path d={line} fill="none" stroke="var(--text)" strokeWidth="1.6" />
      {hist.map((h, i) => <circle key={i} cx={x(h.t)} cy={y(h.y)} r="2.2" fill="var(--text)" />)}
      <polyline points={center} fill="none" stroke="var(--accent)" strokeWidth="1.8" strokeDasharray="5 4" />
    </svg>
  )
}

export default function ForecastTab() {
  const { t } = useLanguage()
  const [sku, setSku] = useState('')
  const [data, setData] = useState<ProcPriceForecast | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)

  const run = async () => {
    if (!sku.trim()) return
    setBusy(true); setError(null); setData(null)
    try { setData(await procPriceForecast(sku.trim())) } catch (e) { setError(e) } finally { setBusy(false) }
  }
  const tone = data?.trend === 'up' ? C.bad : data?.trend === 'down' ? C.good : C.muted

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <Muted style={{ margin: 0 }}>{t('procurement.forecast.intro')}</Muted>
      <form data-tour="proc.forecast" onSubmit={e => { e.preventDefault(); void run() }} style={{ display: 'flex', gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
          {t('procurement.forecast.sku')}
          <input value={sku} onChange={e => setSku(e.target.value)} maxLength={200} style={{ ...fieldStyle, width: 220 }} />
        </label>
        <button type="submit" style={buttonStyle(true, busy || !sku.trim())} disabled={busy || !sku.trim()}>
          {busy ? <Spinner /> : null} {t('procurement.forecast.run')}
        </button>
      </form>
      {error != null && <InlineError error={error} onDismiss={() => setError(null)} />}
      {data && (
        <Card>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'baseline' }}>
            <span style={{ fontSize: 15, fontWeight: 700, color: C.text }}>{data.sku}</span>
            <span style={{ fontSize: 13, color: C.muted }}>{data.name}</span>
            <span style={{ marginLeft: 'auto', fontSize: 14, fontWeight: 700, color: tone }}>{t(`procurement.forecast.trend.${data.trend}`)}</span>
          </div>
          <p style={{ fontSize: 13.5, color: C.text, margin: '8px 0 4px' }}>
            {t('procurement.forecast.change', { amount: price(data.change_per_30_days), pct: data.change_pct_per_30_days == null ? '—' : num(data.change_pct_per_30_days, 1) })}
          </p>
          <Muted style={{ margin: '0 0 10px' }}>
            {t('procurement.forecast.based_on', { n: data.n_observations, days: Math.round(data.span_days), price: price(data.last_price) })}
          </Muted>
          <Spark d={data} />
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, marginTop: 10 }}>
            {data.forecast.map(f => (
              <div key={f.horizon_days}>
                <div style={{ fontSize: 12, color: C.dim }}>{t('procurement.forecast.horizon', { n: f.horizon_days })}</div>
                <div style={{ fontSize: 16, fontWeight: 700, color: C.text }}>{price(f.price)}</div>
                <div style={{ fontSize: 12, color: C.muted }}>{t('procurement.forecast.range', { low: price(f.low), high: price(f.high) })}</div>
              </div>
            ))}
          </div>
          <Muted style={{ margin: '12px 0 0', fontSize: 12.5 }}>{t('procurement.forecast.note')}</Muted>
        </Card>
      )}
    </div>
  )
}
