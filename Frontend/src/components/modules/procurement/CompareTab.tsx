'use client'
import { useCallback, useEffect, useState } from 'react'

import { procComparison, type ProcComparison } from '@/lib/api'
import { formatMoney } from '@/lib/currency'
import { fmtNum } from '@/lib/numberLocale'
import { useLanguage } from '@/contexts/LanguageContext'
import { ErrorState, LoadingState } from '@/components/ui/States'
import { C, Card, Muted, Scroll, num, pct, price, td, th } from './shared'

export default function CompareTab() {
  const { t } = useLanguage()
  const [data, setData] = useState<ProcComparison | null>(null)
  const [error, setError] = useState<unknown>(null)
  const load = useCallback(() => { setError(null); procComparison().then(setData).catch(setError) }, [])
  useEffect(() => { load() }, [load])

  if (error) return <ErrorState error={error} onRetry={load} />
  if (!data) return <LoadingState />

  const rate = (v: number | null, ok: boolean) => (ok && v != null ? pct(v * 100, 0) : <span style={{ color: C.dim }}>{t('procurement.compare.not_measured')}</span>)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <Muted style={{ margin: 0 }}>{t('procurement.compare.intro')}</Muted>
      {data.skus.length === 0 ? (
        <Card><Muted style={{ margin: 0 }}>{t('procurement.compare.empty')}</Muted></Card>
      ) : (
        <>
          {data.total_savings_vs_last_paid > 0 && (
            <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 700, color: C.good }}>
              {t('procurement.compare.total_saving', { amount: formatMoney(data.total_savings_vs_last_paid) })}
            </p>
          )}
          {data.unmatched_lines > 0 && <Muted style={{ margin: 0 }}>{t('procurement.compare.unmatched_n', { n: data.unmatched_lines })}</Muted>}
          {data.skus.map(s => (
            <Card key={s.sku} data-tour="proc.compare">
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'baseline', marginBottom: 6 }}>
                <span style={{ fontSize: 15, fontWeight: 700, color: C.text }}>{s.sku}</span>
                <span style={{ fontSize: 13, color: C.muted }}>{s.name}</span>
              </div>
              <div style={{ fontSize: 12.5, color: C.muted, marginBottom: 8 }}>
                {s.ranked_by === 'landed' ? t('procurement.compare.ranked_landed') : s.ranked_by === 'unit_price' ? t('procurement.compare.ranked_unit') : ''}
                {s.last_paid_price != null && ` · ${t('procurement.compare.last_paid', { price: price(s.last_paid_price) })}`}
              </div>
              <Scroll>
                <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 640 }}>
                  <thead><tr>
                    <th style={th}>{t('procurement.compare.col_supplier')}</th>
                    <th style={th}>{t('procurement.compare.col_unit')}</th>
                    <th style={th}>{t('procurement.compare.col_landed')}</th>
                    <th style={th}>{t('procurement.compare.col_vs_best')}</th>
                    <th style={th}>{t('procurement.compare.col_lead')}</th>
                    <th style={th}>{t('procurement.compare.col_moq')}</th>
                    <th style={th}>{t('procurement.compare.col_on_time')}</th>
                    <th style={th}>{t('procurement.compare.col_fill')}</th>
                  </tr></thead>
                  <tbody>
                    {s.options.map(o => (
                      <tr key={o.quote_line_id} style={o.is_best ? { background: 'rgba(46,139,98,0.10)' } : undefined}>
                        <td style={td}>
                          <div style={{ fontWeight: 600 }}>{o.supplier}{o.is_best && <span style={{ marginLeft: 6, fontSize: 11, color: C.good, fontWeight: 700 }}>{t('procurement.compare.best')}</span>}</div>
                          {o.unconverted && <div style={{ fontSize: 11.5, color: C.warn }}>{t('procurement.compare.unconverted', { currency: o.currency })}</div>}
                        </td>
                        <td style={td}>{o.unit_price_base != null ? price(o.unit_price_base) : `${o.currency} ${fmtNum(o.unit_price, { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`}</td>
                        <td style={td}>{o.landed_unit_base != null ? price(o.landed_unit_base) : t('procurement.compare.no_shipment')}</td>
                        <td style={td}>{o.vs_best_pct == null ? '—' : o.is_best ? '—' : `+${pct(o.vs_best_pct)}`}</td>
                        <td style={td}>{o.delivery_days != null ? t('procurement.compare.days_n', { n: o.delivery_days }) : '—'}</td>
                        <td style={td}>{o.moq != null ? num(o.moq) : '—'}</td>
                        <td style={td}>{rate(o.on_time_rate, o.on_time_measurable)}</td>
                        <td style={td}>{rate(o.fill_rate, o.fill_measurable)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Scroll>
              <div style={{ marginTop: 8, fontSize: 13.5 }}>
                {s.savings_vs_last_paid == null ? (
                  <span style={{ color: C.dim }}>{t('procurement.compare.no_last_paid')}</span>
                ) : s.savings_vs_last_paid >= 0 ? (
                  <span style={{ color: C.good, fontWeight: 600 }}>{t('procurement.compare.saving_line', { amount: formatMoney(s.savings_vs_last_paid), pct: num(Math.abs(s.best_vs_last_paid_pct ?? 0), 1) })}</span>
                ) : (
                  <span style={{ color: C.warn, fontWeight: 600 }}>{t('procurement.compare.dearer_line', { pct: num(Math.abs(s.best_vs_last_paid_pct ?? 0), 1) })}</span>
                )}
              </div>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
