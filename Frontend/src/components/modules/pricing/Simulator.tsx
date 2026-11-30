'use client'
// What-if: a price typed by the person, run through the product's own
// elasticity. Warnings are shown, never vetoes: the person decides.
import { useState } from 'react'
import { simulatePricing, type PricingOverview, type PricingSimulation } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import Button from '@/components/ui/Button'
import { InlineError } from '@/components/ui/States'
import { C, Chip, Field, Muted, input, useFmt } from './shared'

export default function Simulator({ overview }: { overview: PricingOverview }) {
  const { t } = useLanguage()
  const f = useFmt()
  const [form, setForm] = useState({ sku: '', price: '', elasticity: '', days: '30' })
  const [result, setResult] = useState<PricingSimulation | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const analysed = overview.analysis?.status === 'ok'

  const run = async () => {
    setBusy(true); setError(null)
    try {
      setResult(await simulatePricing({
        sku: form.sku.trim(), new_price: Number(form.price),
        elasticity: form.elasticity.trim() === '' ? null : Number(form.elasticity),
        horizon_days: Number(form.days) || 30,
      }))
    } catch (e) { setResult(null); setError(e) } finally { setBusy(false) }
  }

  if (!analysed) return <Muted>{t('pricing.rec_needs_analysis')}</Muted>
  const days = result?.horizon_days ?? 30
  const row = (label: string, now: number | null | undefined, next: number | null | undefined,
               lo?: number | null, hi?: number | null, d = 0) => (
    <tr>
      <td style={{ padding: '6px 10px', color: C.muted }}>{label}</td>
      <td style={{ padding: '6px 10px', textAlign: 'right' }}>{f.num(now, d)}</td>
      <td style={{ padding: '6px 10px', textAlign: 'right' }}><strong>{f.num(next, d)}</strong></td>
      <td style={{ padding: '6px 10px', textAlign: 'right' }}>
        {f.signed(next != null && now != null ? next - now : null, d)}
        {lo != null && hi != null && (
          <div style={{ fontSize: 11.5, color: C.muted }}>{t('pricing.range', { low: f.signed(lo, d), high: f.signed(hi, d) })}</div>
        )}
      </td>
    </tr>
  )

  return (
    <div data-tour="pricing.simulator" style={{ display: 'grid', gap: 14 }}>
      <Muted>{t('pricing.sim_intro')}</Muted>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10 }}>
        <Field label={t('pricing.col_sku')}>
          <input style={input} value={form.sku} onChange={e => setForm({ ...form, sku: e.target.value })} />
        </Field>
        <Field label={t('pricing.sim_new_price')}>
          <input style={input} type="number" min="0" step="0.01" value={form.price}
            onChange={e => setForm({ ...form, price: e.target.value })} />
        </Field>
        <Field label={t('pricing.sim_horizon')}>
          <input style={input} type="number" min="1" max="365" value={form.days}
            onChange={e => setForm({ ...form, days: e.target.value })} />
        </Field>
        <Field label={t('pricing.sim_elasticity')} hint={t('pricing.sim_elasticity_hint')}>
          <input style={input} type="number" max="-0.01" min="-10" step="0.1" value={form.elasticity}
            onChange={e => setForm({ ...form, elasticity: e.target.value })} />
        </Field>
      </div>
      <div><Button variant="primary" size="sm" loading={busy} onClick={run}
        disabled={!form.sku.trim() || !(Number(form.price) > 0)}>{t('pricing.sim_run')}</Button></div>
      {error ? <InlineError error={error} onDismiss={() => setError(null)} /> : null}
      {result && (
        <div style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: 14, display: 'grid', gap: 10 }}>
          <div style={{ fontSize: 13 }}>
            {t('pricing.sim_summary', { change: f.pct(result.change_pct), e: f.num(result.elasticity),
              source: t(`pricing.sim_source.${result.elasticity_source ?? 'sku'}`), days })}
          </div>
          <table style={{ borderCollapse: 'collapse', fontSize: 13 }}>
            <thead><tr style={{ fontSize: 11, textTransform: 'uppercase', color: C.dim }}>
              <th /><th style={{ textAlign: 'right', padding: '4px 10px' }}>{t('pricing.sim_now')}</th>
              <th style={{ textAlign: 'right', padding: '4px 10px' }}>{t('pricing.sim_after')}</th>
              <th style={{ textAlign: 'right', padding: '4px 10px' }}>{t('pricing.sim_change')}</th>
            </tr></thead>
            <tbody>
              {row(t('pricing.sim_units', { days }), result.current.units, result.expected.units,
                result.delta_if_elasticity_low?.units, result.delta_if_elasticity_high?.units)}
              {row(t('pricing.sim_revenue', { days }), result.current.revenue, result.expected.revenue,
                result.delta_if_elasticity_low?.revenue, result.delta_if_elasticity_high?.revenue)}
              {row(t('pricing.sim_margin', { days }), result.current.margin, result.expected.margin,
                result.delta_if_elasticity_low?.margin, result.delta_if_elasticity_high?.margin)}
              {row(t('pricing.sim_coverage'), result.coverage_days_now, result.coverage_days_new, null, null, 0)}
            </tbody>
          </table>
          <div style={{ fontSize: 12, color: C.dim }}>
            {t('pricing.sim_basis', { price: f.num(result.inputs.current_price), cost: f.num(result.inputs.unit_cost),
              demand: f.num(result.inputs.units_per_day, 1) })}
          </div>
          {result.warnings.length > 0 && (
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {result.warnings.map(w => <Chip key={w} tone="warn">{t(`pricing.warning.${w}`)}</Chip>)}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
