'use client'
import { useEffect, useState } from 'react'
import { ClipboardCheck } from 'lucide-react'
import { getDecisionQuality } from '@/lib/api'
import type { DecisionQualityReading, DecisionQualityResponse } from '@/lib/api'
import Card from '@/components/ui/Card'
import { EmptyState, InlineError, LoadingState, SkeletonTable } from '@/components/ui/States'
import { useLanguage } from '@/contexts/LanguageContext'
import { fmtNum, localeFor } from '@/lib/numberLocale'

// "Did the decisions work?" — every ordered SKU on a purchase order, scored
// once the order is complete. All the rules live in
// backend/inventory/decision_outcomes.py; this screen only shows them.

const WINDOWS = [90, 180, 365] as const
type Breakdown = 'abc' | 'supplier' | 'sku' | 'month'

const pct = (x: number | null | undefined) =>
  x == null ? '—' : `${fmtNum(x * 100, { maximumFractionDigits: 0 })}%`

const isoDaysAgo = (days: number) => {
  const d = new Date()
  d.setDate(d.getDate() - days)
  return d.toISOString().slice(0, 10)
}

function Tile({ label, value, detail, hint, tone }: {
  label: string; value: string; detail: string; hint: string; tone?: string
}) {
  return (
    <Card padding={14} style={tone ? { borderLeft: `4px solid ${tone}` } : undefined}>
      <div title={hint} style={{ fontSize: 11, color: 'var(--dim)', marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 17, fontWeight: 700, color: 'var(--text)', fontVariantNumeric: 'tabular-nums' }}>{value}</div>
      <div style={{ fontSize: 12, color: 'var(--dim)', marginTop: 4, lineHeight: 1.5 }}>{detail}</div>
    </Card>
  )
}

export default function DecisionQualityPanel() {
  const { t, lang } = useLanguage()
  const [days, setDays] = useState<number>(180)
  const [data, setData] = useState<DecisionQualityResponse | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const [breakdown, setBreakdown] = useState<Breakdown>('abc')

  useEffect(() => {
    let stale = false
    setLoading(true); setError(null)
    getDecisionQuality(isoDaysAgo(days))
      .then(d => { if (!stale) setData(d) })
      .catch(e => { if (!stale) { setError(e); setData(null) } })
      .finally(() => { if (!stale) setLoading(false) })
    return () => { stale = true }
  }, [days])

  const fmtDate = (iso: string) => {
    const d = new Date(iso.length <= 10 ? `${iso}T00:00:00` : iso)
    return isNaN(d.getTime()) ? '—' : d.toLocaleDateString(localeFor(lang), { day: 'numeric', month: 'short', year: 'numeric' })
  }
  const fmtMonth = (key: string) => {
    const d = new Date(`${key}-01T00:00:00`)
    return isNaN(d.getTime()) ? key : d.toLocaleDateString(localeFor(lang), { month: 'short', year: 'numeric' })
  }
  const since = (iso: string | null) =>
    iso ? t('precision.dq_since', { date: fmtDate(iso) }) : t('precision.dq_since_not_yet')

  const note: React.CSSProperties = { fontSize: 12.5, color: 'var(--dim)', lineHeight: 1.55 }
  const selectStyle: React.CSSProperties = {
    padding: '6px 10px', borderRadius: 8, border: '1px solid var(--border)',
    background: 'var(--surface)', color: 'var(--text)', fontSize: 12, maxWidth: '100%', minWidth: 0,
  }

  const intro = (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', justifyContent: 'space-between' }}>
      <p style={{ margin: 0, ...note, maxWidth: 640 }}>{t('precision.dq_intro')}</p>
      <label style={{ fontSize: 12, color: 'var(--dim)' }}>{t('precision.dq_window')}{' '}
        <select value={days} onChange={e => setDays(Number(e.target.value))} style={selectStyle}
                data-testid="decision-quality-window">
          {WINDOWS.map(w => <option key={w} value={w}>{t('precision.dq_window_days', { n: w })}</option>)}
        </select>
      </label>
    </div>
  )

  if (loading) {
    return <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>{intro}
      <LoadingState label={t('common.loading')}><SkeletonTable rows={4} columns={5} /></LoadingState></div>
  }
  if (error != null || !data) {
    return <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>{intro}<InlineError error={error} /></div>
  }

  const s = data.summary
  const ms = data.measuring_since
  if (s.decisions === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        {intro}
        <EmptyState icon={<ClipboardCheck size={22} />} title={t('precision.dq_empty_title')}
                    body={t('precision.dq_empty_body')} />
      </div>
    )
  }

  const serviceShort = s.service.achieved_rate != null && s.service.promised_rate != null
    && s.service.achieved_rate_where_promised != null
    && s.service.achieved_rate_where_promised < s.service.promised_rate

  const rows: (DecisionQualityReading & { label: string; key: string })[] = (() => {
    switch (breakdown) {
      case 'abc':
        return data.by_abc.map(r => ({ ...r, key: r.abc_class ?? '-', label: r.abc_class ? t('precision.dq_class', { c: r.abc_class }) : t('precision.dq_not_recorded') }))
      case 'supplier':
        return data.by_supplier.map(r => ({ ...r, key: r.supplier ?? '-', label: r.supplier ?? t('precision.dq_no_supplier') }))
      case 'sku':
        return data.by_sku.map(r => ({ ...r, key: r.sku, label: r.display_name ? `${r.display_name} · ${r.sku}` : r.sku }))
      default:
        return data.trend.map(r => ({ ...r, key: r.month, label: fmtMonth(r.month) }))
    }
  })()

  const th: React.CSSProperties = { padding: '8px 12px', fontWeight: 600, whiteSpace: 'nowrap' }
  const td: React.CSSProperties = { padding: '8px 12px' }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }} data-testid="decision-quality">
      {intro}

      <div style={{ ...note }} data-testid="decision-quality-counts">
        {t('precision.dq_counts', { n: s.decisions, complete: s.complete, open: s.open })}
        {s.overdue > 0 && <> {t('precision.dq_overdue', { n: s.overdue })}</>}
        {s.without_context > 0 && <> {t('precision.dq_without_context', { n: s.without_context, days: data.context_lookback_days })}</>}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
        <Tile
          label={t('precision.dq_service_title')}
          value={pct(s.service.achieved_rate)}
          tone={serviceShort ? '#B7791F' : undefined}
          hint={t('precision.dq_service_hint')}
          detail={[
            s.service.measured > 0
              ? t('precision.dq_service_detail', { ok: s.service.measured - s.service.stockouts, n: s.service.measured })
              : t('precision.dq_service_none'),
            s.service.promised_rate != null
              ? t('precision.dq_service_promised', { promised: pct(s.service.promised_rate), achieved: pct(s.service.achieved_rate_where_promised), n: s.service.promised_measured })
              : '',
            s.service.unmeasured > 0 ? t('precision.dq_service_unmeasured', { n: s.service.unmeasured }) : '',
          ].filter(Boolean).join(' ')}
        />
        <Tile
          label={t('precision.dq_cover_title')}
          value={s.cover.median_weeks != null ? t('precision.dq_weeks', { n: fmtNum(s.cover.median_weeks, { maximumFractionDigits: 1 }) }) : '—'}
          hint={t('precision.dq_cover_hint')}
          detail={s.cover.measured > 0
            ? t('precision.dq_cover_detail', { over: s.cover.overstocked, n: s.cover.measured })
            : t('precision.dq_cover_none')}
        />
        <Tile
          label={t('precision.dq_on_time_title')}
          value={pct(s.on_time.rate)}
          hint={t('precision.dq_on_time_hint', { grace: data.grace_days })}
          detail={s.on_time.measured > 0
            ? [t('precision.dq_on_time_detail', { ok: s.on_time.on_time, n: s.on_time.measured }),
               s.on_time.mean_days_late != null ? t('precision.dq_on_time_late', { days: fmtNum(s.on_time.mean_days_late, { maximumFractionDigits: 1 }) }) : '']
                .filter(Boolean).join(' ')
            : t('precision.dq_on_time_none')}
        />
      </div>

      <Card padding={14}>
        <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text)', marginBottom: 6 }}>{t('precision.dq_since_title')}</div>
        <ul data-testid="decision-quality-since" style={{ margin: 0, paddingLeft: 18, ...note }}>
          <li>{t('precision.dq_since_plan')} {since(ms.plan_of_the_day)}</li>
          <li>{t('precision.dq_since_promise')} {since(ms.promised_service_level)}</li>
          <li>{t('precision.dq_since_arrival')} {since(ms.stock_on_arrival)}</li>
        </ul>
        <div style={{ ...note, marginTop: 6 }}>{t('precision.dq_since_note')}</div>
      </Card>

      <Card padding={0}>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, justifyContent: 'space-between', alignItems: 'center', padding: '10px 16px', borderBottom: '1px solid var(--border)' }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)' }}>{t('precision.dq_breakdown_title')}</div>
          <div role="tablist" style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
            {(['abc', 'supplier', 'sku', 'month'] as const).map(id => (
              <button key={id} role="tab" aria-selected={breakdown === id} onClick={() => setBreakdown(id)}
                      data-testid={`decision-quality-by-${id}`}
                      style={{
                        all: 'unset', cursor: 'pointer', padding: '5px 12px', borderRadius: 7,
                        fontSize: 11.5, fontWeight: 600,
                        background: breakdown === id ? 'color-mix(in srgb, var(--accent) 12%, transparent)' : 'transparent',
                        color: breakdown === id ? 'var(--accent)' : 'var(--dim)',
                      }}>
                {t(`precision.dq_by_${id}`)}
              </button>
            ))}
          </div>
        </div>
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ color: 'var(--dim)', textAlign: 'right' }}>
                <th style={{ ...th, padding: '8px 16px', textAlign: 'left' }}>{t(`precision.dq_col_${breakdown}`)}</th>
                <th style={th}>{t('precision.dq_col_decisions')}</th>
                <th style={th}>{t('precision.dq_col_stockouts')}</th>
                <th style={th}>{t('precision.dq_col_achieved')}</th>
                <th style={th}>{t('precision.dq_col_promised')}</th>
                <th style={th}>{t('precision.dq_col_cover')}</th>
                <th style={th}>{t('precision.dq_col_overstocked')}</th>
                <th style={{ ...th, padding: '8px 16px' }}>{t('precision.dq_col_on_time')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.key} style={{ textAlign: 'right', borderTop: '1px solid var(--border)', fontVariantNumeric: 'tabular-nums' }}>
                  <td style={{ ...td, padding: '8px 16px', textAlign: 'left', fontWeight: 600, color: 'var(--text)', overflowWrap: 'anywhere' }}>{r.label}</td>
                  <td style={td}>{r.decisions}{r.open > 0 && <span style={{ color: 'var(--dim)' }}> ({t('precision.dq_open_short', { n: r.open })})</span>}</td>
                  <td style={td}>{r.service.measured > 0 ? `${r.service.stockouts}/${r.service.measured}` : '—'}</td>
                  <td style={td}>{pct(r.service.achieved_rate)}</td>
                  <td style={td}>{pct(r.service.promised_rate)}</td>
                  <td style={td}>{r.cover.median_weeks != null ? t('precision.dq_weeks', { n: fmtNum(r.cover.median_weeks, { maximumFractionDigits: 1 }) }) : '—'}</td>
                  <td style={td}>{r.cover.measured > 0 ? `${r.cover.overstocked}/${r.cover.measured}` : '—'}</td>
                  <td style={{ ...td, padding: '8px 16px' }}>{pct(r.on_time.rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <div style={{ fontSize: 11, color: 'var(--dim)', lineHeight: 1.55 }}>{t('precision.dq_rules_note', { grace: data.grace_days })}</div>
    </div>
  )
}
