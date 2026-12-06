'use client'
import { useCallback, useEffect, useRef, useState } from 'react'

import { procPriceGaps, type ProcPriceGaps } from '@/lib/api'
import { formatMoney } from '@/lib/currency'
import { useLanguage } from '@/contexts/LanguageContext'
import { ErrorState, LoadingState } from '@/components/ui/States'
import { C, Card, Muted, Scroll, fieldStyle, num, price, td, th } from './shared'

export default function GapsTab() {
  const { t } = useLanguage()
  const [months, setMonths] = useState(12)
  const [data, setData] = useState<ProcPriceGaps | null>(null)
  const [error, setError] = useState<unknown>(null)
  // Only the answer for the window on screen may land: switching 12 -> 3 months
  // quickly let the slower 12-month answer arrive last and sit under "3".
  const live = useRef(0)
  const load = useCallback(() => {
    const mine = ++live.current
    setError(null)
    procPriceGaps(months)
      .then(d => { if (mine === live.current) setData(d) })
      .catch(e => { if (mine === live.current) setError(e) })
  }, [months])
  useEffect(() => { load() }, [load])

  if (error) return <ErrorState error={error} onRetry={load} />

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <Muted style={{ margin: 0 }}>{t('procurement.gaps.intro')}</Muted>
      <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted, width: 180 }}>
        {t('procurement.gaps.months')}
        <select value={months} onChange={e => { setData(null); setMonths(Number(e.target.value)) }} style={fieldStyle}>
          {[3, 6, 12, 24, 36].map(m => <option key={m} value={m}>{m}</option>)}
        </select>
      </label>
      {!data ? <LoadingState /> : (
        <>
          {data.gaps.length > 0 && (
            <p role="status" style={{ margin: 0, fontSize: 14, fontWeight: 700, color: C.good }}>
              {t('procurement.gaps.total', { amount: formatMoney(data.total_savings) })}
            </p>
          )}
          {data.unconverted_lines > 0 && <Muted style={{ margin: 0 }}>{t('procurement.gaps.unconverted_n', { n: data.unconverted_lines })}</Muted>}
          {data.gaps.length === 0 && <Card><Muted style={{ margin: 0 }}>{t('procurement.gaps.empty')}</Muted></Card>}
          {data.gaps.map(g => (
            <Card key={g.sku} data-tour="proc.gaps">
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'baseline', marginBottom: 8 }}>
                <span style={{ fontSize: 15, fontWeight: 700, color: C.text }}>{g.sku}</span>
                <span style={{ fontSize: 13, color: C.muted }}>{g.name}</span>
                <span style={{ marginLeft: 'auto', fontSize: 13, fontWeight: 600, color: C.warn }}>
                  {t('procurement.gaps.summary', { pct: num(g.gap_pct, 1), amount: formatMoney(g.savings) })}
                </span>
              </div>
              <Scroll>
                <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 420 }}>
                  <thead><tr>
                    <th style={th}>{t('procurement.gaps.col_where')}</th>
                    <th style={th}>{t('procurement.gaps.col_price')}</th>
                    <th style={th}>{t('procurement.gaps.col_qty')}</th>
                  </tr></thead>
                  <tbody>
                    {g.groups.map((r, i) => (
                      <tr key={i} style={i === 0 ? { background: 'rgba(46,139,98,0.10)' } : undefined}>
                        <td style={td}>{[r.supplier, r.warehouse].filter(Boolean).join(' · ') || '—'}
                          {i === 0 && <span style={{ marginLeft: 6, fontSize: 11, color: C.good, fontWeight: 700 }}>{t('procurement.gaps.best_tag')}</span>}
                        </td>
                        <td style={td}>{price(r.avg_price)}</td>
                        <td style={td}>{num(r.qty)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Scroll>
            </Card>
          ))}
        </>
      )}
    </div>
  )
}
