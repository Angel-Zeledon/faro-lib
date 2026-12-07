'use client'
// "Liquidación": dead capital priced for clearance. Read-only — it shows the
// floor price the company's minimum margin allows, the deepest discount that
// keeps it and what selling everything there would bring back; a markdown only
// where the product has demand and a clear elasticity. Nothing is written.
import { Fragment, useCallback, useEffect, useState } from 'react'
import { getPricingClearance, type PricingClearance } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import SignalBadge from '@/components/ui/SignalBadge'
import { ErrorState, LoadingState } from '@/components/ui/States'
import { C, Chip, Field, Muted, Scroll, input, num, tableCss, td, th, useFmt } from './shared'

const WINDOWS = [60, 90, 180] as const
const HORIZONS = [4, 8, 12] as const

export default function Clearance() {
  const { t } = useLanguage()
  const f = useFmt()
  const [windowDays, setWindowDays] = useState<number>(90)
  const [weeks, setWeeks] = useState<number>(8)
  const [data, setData] = useState<PricingClearance | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [open, setOpen] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null); setData(null)
    getPricingClearance(windowDays, weeks).then(setData).catch(setError)
  }, [windowDays, weeks])
  useEffect(() => { load() }, [load])

  const sourceLabel = (s: string | null) => t(`pricing.baseline_source.${s ?? 'none'}`)

  return (
    <div data-tour="pricing.clearance" style={{ display: 'grid', gap: 14 }}>
      <Muted>{t('pricing.clr_intro')}</Muted>
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <Field label={t('pricing.clr_window')}>
          <select style={input} value={windowDays} onChange={e => setWindowDays(Number(e.target.value))}>
            {WINDOWS.map(d => <option key={d} value={d}>{t('pricing.clr_window_days', { days: d })}</option>)}
          </select>
        </Field>
        <Field label={t('pricing.clr_horizon')}>
          <select style={input} value={weeks} onChange={e => setWeeks(Number(e.target.value))}>
            {HORIZONS.map(w => <option key={w} value={w}>{t('pricing.clr_weeks', { weeks: w })}</option>)}
          </select>
        </Field>
      </div>

      {error ? <ErrorState error={error} onRetry={load} /> : !data ? <LoadingState /> : (
        <>
          {data.analysis === null && data.analysis_status === null && <Muted>{t('pricing.clr_no_analysis')}</Muted>}
          {data.analysis === null && data.analysis_status !== null && (
            <Muted>{t(`pricing.analysis_status.${data.analysis_status}`)} {t('pricing.clr_analysis_failed')}</Muted>
          )}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 10 }}>
            {[
              [t('pricing.clr_total_capital'), f.num(data.total_capital_at_cost)],
              [t('pricing.clr_total_recovery'), f.num(data.total_recovery_at_floor)],
              [t('pricing.clr_with_markdown'), `${data.with_markdown} / ${data.sku_count}`],
              [t('pricing.clr_unpriced'), String(data.unpriced_sku_count)],
            ].map(([label, value]) => (
              <div key={label} style={{ border: `1px solid ${C.border}`, borderRadius: 8, padding: '10px 12px', background: C.card }}>
                <div style={{ fontSize: 11.5, color: C.dim }}>{label}</div>
                <div style={{ fontSize: 17, fontWeight: 600, fontVariantNumeric: 'tabular-nums' }}>{value}</div>
              </div>
            ))}
          </div>
          {Object.keys(data.holds).length > 0 && (
            <div style={{ fontSize: 12.5, color: C.muted }}>
              <strong>{t('pricing.rec_no_suggestion')}</strong>{' '}
              {Object.entries(data.holds).map(([code, n]) => `${t(`pricing.code.${code}`)}: ${n}`).join(' · ')}
            </div>
          )}
          {data.items.length === 0 ? (
            <>
              <Muted>{t('pricing.clr_empty', { days: data.window_days })}</Muted>
              {data.excluded_no_history > 0 && <Muted>{t('pricing.clr_no_history', { n: data.excluded_no_history })}</Muted>}
            </>
          ) : (
            <Scroll>
              <table style={tableCss}>
                <thead><tr>
                  <th style={th}>{t('pricing.col_sku')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.col_units')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.clr_col_capital')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.col_current')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.clr_col_floor')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.clr_col_max_discount')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.clr_col_recovery')}</th>
                  <th style={th}>{t('pricing.clr_col_markdown')}</th>
                </tr></thead>
                <tbody>
                  {data.items.map(r => {
                    const md = r.markdown
                    const e = r.elasticity
                    return (
                      <Fragment key={r.sku}>
                        <tr>
                          <td style={td}>
                            <strong>{r.sku}</strong>
                            {r.display_name && <div style={{ fontSize: 11.5, color: C.muted }}>{r.display_name}</div>}
                            <div style={{ display: 'flex', gap: 6, alignItems: 'center', marginTop: 3, flexWrap: 'wrap' }}>
                              {r.signal && <SignalBadge signal={r.signal} />}
                              <span style={{ fontSize: 11.5, color: C.dim }}>
                                {t(r.days_still_exact ? 'pricing.clr_days_still' : 'pricing.clr_days_still_floor', { days: r.days_still })}
                              </span>
                            </div>
                          </td>
                          <td style={{ ...td, ...num }}>{f.num(r.current_stock, 0)}</td>
                          <td style={{ ...td, ...num }}>
                            {r.capital_at_cost === null
                              ? <Chip tone="warn">{t('pricing.code.no_unit_cost')}</Chip>
                              : f.num(r.capital_at_cost)}
                          </td>
                          <td style={{ ...td, ...num }}>{f.num(r.current_price)}</td>
                          <td style={{ ...td, ...num }}>{f.num(r.floor_price)}</td>
                          <td style={{ ...td, ...num }}>
                            {r.max_discount_pct === null ? '—' : `${f.num(r.max_discount_pct, 1)}%`}
                            {r.price_below_floor && <div style={{ fontSize: 11.5, color: C.bad }}>{t('pricing.clr_below_floor')}</div>}
                          </td>
                          <td style={{ ...td, ...num }}>
                            {f.num(r.recovery_at_floor)}
                            {r.recovery_vs_capital !== null && (
                              <div style={{ fontSize: 11.5, color: r.recovery_vs_capital >= 0 ? C.good : C.bad }}>
                                {t('pricing.clr_vs_capital', { amount: f.signed(r.recovery_vs_capital) })}
                              </div>
                            )}
                          </td>
                          <td style={td}>
                            {md ? (
                              <button type="button" onClick={() => setOpen(open === r.sku ? null : r.sku)}
                                style={{ background: 'none', border: 0, color: C.accent, cursor: 'pointer', padding: 0, fontSize: 13, textAlign: 'left' }}>
                                <strong>{f.num(md.recommended_price)}</strong> ({f.pct(md.change_pct)})
                                <div style={{ fontSize: 11.5 }}>{t(`pricing.code.${md.code}`)}</div>
                              </button>
                            ) : (
                              <div style={{ fontSize: 12.5, color: C.muted }}>
                                <button type="button" onClick={() => setOpen(open === r.sku ? null : r.sku)}
                                  style={{ background: 'none', border: 0, color: C.accent, cursor: 'pointer', padding: 0, fontSize: 12.5, textAlign: 'left' }}>
                                  {t(`pricing.code.${r.hold_code ?? 'no_elasticity'}`)}
                                </button>
                                {r.hold_code !== 'no_unit_cost' && <div style={{ fontSize: 11.5, color: C.dim }}>{t('pricing.clr_no_promise')}</div>}
                              </div>
                            )}
                          </td>
                        </tr>
                        {open === r.sku && (
                          <tr><td colSpan={8} style={{ ...td, background: C.card, fontSize: 12.5, color: C.muted }}>
                            <div style={{ display: 'grid', gap: 4 }}>
                              {md && <div>{t('pricing.clr_detail_horizon', { days: data.target_coverage_days })}</div>}
                              {md && <div>{t('pricing.clr_detail_pace', {
                                price: f.num(md.recommended_price), units: f.num(md.units_per_day, 1),
                                low: f.num(md.units_per_day_low, 1), high: f.num(md.units_per_day_high, 1),
                                days: f.num(md.days_to_clear, 0) })}</div>}
                              {md && md.code === 'target_not_reached' && (
                                <div>{t('pricing.clr_detail_step', { pct: f.num(data.max_step_pct, 0) })}</div>)}
                              {md?.extrapolated && <div style={{ color: C.warn }}>{t('pricing.detail_extrapolated')}</div>}
                              {r.baseline_units_per_day !== null && (
                                <div>{t('pricing.clr_detail_now', {
                                  units: f.num(r.baseline_units_per_day, 1), source: sourceLabel(r.baseline_source) })}</div>)}
                              {e.elasticity !== null && (
                                <div>{t('pricing.detail_elasticity', {
                                  e: f.num(e.elasticity), low: f.num(e.ci_low), high: f.num(e.ci_high) })} ({t(`pricing.source.${e.source ?? 'none'}`)})</div>)}
                              <div>{t('pricing.detail_sources', {
                                price: t(`pricing.price_source.${r.price_source ?? 'none'}`),
                                demand: sourceLabel(r.baseline_source) })}</div>
                            </div>
                          </td></tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </Scroll>
          )}
        </>
      )}
    </div>
  )
}
