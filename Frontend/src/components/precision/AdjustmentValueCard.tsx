'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import { SlidersHorizontal } from 'lucide-react'
import { getAdjustmentValueAdded } from '@/lib/api'
import type { AdjustmentValueAdded, ValueAddedGroup } from '@/lib/types'
import Card from '@/components/ui/Card'
import { InlineError } from '@/components/ui/States'
import { useLanguage } from '@/contexts/LanguageContext'
import { fmtNum } from '@/lib/numberLocale'
import BiasWords from '@/components/precision/BiasWords'

const COLOR: Record<ValueAddedGroup['verdict'], string> = {
  improved: 'var(--accent)', worsened: '#B7791F', neutral: 'var(--muted)',
  too_little: 'var(--muted)', no_data: 'var(--muted)',
}

type T = (k: string, p?: Record<string, string | number>) => string

const abs0 = (x: number) => fmtNum(Math.abs(x), { maximumFractionDigits: 0 })
const pct1 = (x: number | null | undefined) =>
  x == null || !Number.isFinite(x) ? '—' : `${fmtNum(x * 100, { maximumFractionDigits: 1 })}%`

/** One sentence about a group, from the backend's verdict (never re-derived here). */
function sentence(t: T, g: ValueAddedGroup): string {
  switch (g.verdict) {
    case 'improved':
      return t('forecast_adj.value_improved', { pct: abs0(g.improvement_pct ?? 0) })
    case 'worsened':
      // No ratio when the model alone was exact: the adjustment still cost something.
      return g.improvement_pct == null
        ? t('forecast_adj.value_worsened_exact')
        : t('forecast_adj.value_worsened', { pct: abs0(g.improvement_pct) })
    case 'neutral':
      return t('forecast_adj.value_neutral')
    default:
      return t('forecast_adj.value_too_little', { n: g.n_points })
  }
}

/** The headline for every status the endpoint returns other than `ok`. An
 *  unknown status reads as an unreadable file: never a blank, never a verdict. */
function statusLine(t: T, d: AdjustmentValueAdded): string {
  const n = d.n_adjustments
  switch (d.status) {
    case 'no_adjustments': return t('forecast_adj.value_none')
    case 'no_data_yet': return t('forecast_adj.value_waiting', { n })
    case 'no_forecast': return t('forecast_adj.value_no_forecast', { n })
    case 'dataset_not_found': return t('forecast_adj.value_dataset_not_found', { n })
    case 'no_rows': return t('forecast_adj.value_no_rows', { n })
    default: return t('forecast_adj.value_unreadable', { n })
  }
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 11, color: 'var(--dim)' }}>{label}</div>
      <div style={{ fontSize: 15, fontWeight: 700, color: 'var(--text)', fontVariantNumeric: 'tabular-nums' }}>{value}</div>
    </div>
  )
}

/**
 * Forecast value added: once real sales arrived, did the adjusted forecast run
 * closer to them than the model's own? Aggregate first, then per person and per
 * reason. Nothing is computed here (ForecastingCore does it); every status the
 * endpoint can answer has its own sentence.
 *
 * `datasetId` is the sales file the page compares with (undefined = automatic),
 * `unit` the run's period name ("weeks"), or null while it is not known.
 */
export default function AdjustmentValueCard({ sessionId, datasetId, unit, fmtDate }: {
  sessionId: string
  datasetId?: string
  unit: string | null
  fmtDate: (iso: string) => string
}) {
  const { t } = useLanguage()
  const [d, setD] = useState<AdjustmentValueAdded | null>(null)
  const [error, setError] = useState<unknown>(null)
  const latestLoad = useRef(0)

  const load = useCallback(() => {
    const reqId = ++latestLoad.current
    setD(null); setError(null)
    getAdjustmentValueAdded(sessionId, datasetId, { silent: true })
      .then(r => { if (reqId === latestLoad.current) setD(r) })
      .catch(e => { if (reqId === latestLoad.current) setError(e) })
  }, [sessionId, datasetId])
  useEffect(() => { load() }, [load])
  useEffect(() => () => { latestLoad.current = -1 }, [])

  const title = (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 11, color: 'var(--dim)', marginBottom: 4 }}>
      <SlidersHorizontal size={12} aria-hidden="true" />{t('forecast_adj.value_title')}
    </div>
  )

  if (error != null) {
    return (
      <Card padding={14} data-testid="adjustment-value" data-status="error">
        {title}
        <InlineError error={error} onRetry={load} />
      </Card>
    )
  }
  if (!d) {
    return (
      <Card padding={14} data-testid="adjustment-value" data-status="loading">
        {title}
        <div role="status" aria-busy="true" style={{ fontSize: 12.5, color: 'var(--dim)' }}>{t('common.loading')}</div>
      </Card>
    )
  }

  const agg = d.status === 'ok' ? d.aggregate : null
  if (!agg) {
    return (
      <Card padding={14} data-testid="adjustment-value" data-status={d.status}
            style={{ borderLeft: '4px solid var(--muted)' }}>
        {title}
        <div style={{ fontSize: 13, color: d.status === 'no_adjustments' ? 'var(--dim)' : 'var(--text)', lineHeight: 1.5 }}>
          {statusLine(t, d)}
        </div>
      </Card>
    )
  }

  const graded = d.n_adjustments_graded ?? d.n_adjustments
  return (
    <Card padding={14} data-testid="adjustment-value" data-status="ok"
          style={{ borderLeft: `4px solid ${COLOR[agg.verdict]}` }}>
      {title}
      <div data-testid="adjustment-value-verdict" style={{ fontSize: 14, fontWeight: 700, color: 'var(--text)', lineHeight: 1.4 }}>
        {sentence(t, agg)}
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 20, marginTop: 8 }}>
        <Figure label={t('forecast_adj.value_model_wape')} value={pct1(agg.base_wape)} />
        <Figure label={t('forecast_adj.value_adjusted_wape')} value={pct1(agg.adjusted_wape)} />
      </div>
      <div style={{ fontSize: 12.5, color: 'var(--dim)', lineHeight: 1.55, marginTop: 6 }}>
        {t('forecast_adj.value_detail', { n: agg.n_points, better: agg.better_points, worse: agg.worse_points })}
        {agg.base_bias != null && agg.adjusted_bias != null && (
          <div data-testid="adjustment-bias">
            {t('forecast_adj.value_bias')} <BiasWords bias={agg.base_bias} /> → <BiasWords bias={agg.adjusted_bias} />
          </div>
        )}
        {d.period && (
          <div data-testid="adjustment-period">
            {unit
              ? t('forecast_adj.value_period_unit', {
                  unit, first: fmtDate(d.period.first), last: fmtDate(d.period.last), file: d.source?.name ?? '—' })
              : t('forecast_adj.value_period', {
                  first: fmtDate(d.period.first), last: fmtDate(d.period.last), file: d.source?.name ?? '—' })}
          </div>
        )}
        {graded < d.n_adjustments && (
          <div>{t('forecast_adj.value_graded', { graded, n: d.n_adjustments })}</div>
        )}
      </div>
      {(d.by_user.length > 1 || d.by_reason.length > 1) && (
        <div style={{ display: 'grid', gap: 12, gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', marginTop: 10 }}>
          {d.by_user.length > 1 && (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 12, display: 'flex', flexDirection: 'column', gap: 3 }}>
              {d.by_user.map(u => (
                <li key={u.user} style={{ color: 'var(--text)', overflowWrap: 'anywhere' }}>
                  <strong>{u.name || '—'}</strong> <span style={{ color: 'var(--dim)' }}>{sentence(t, u)}</span>
                  {u.base_bias != null && u.adjusted_bias != null && (
                    <div style={{ fontSize: 11 }}><BiasWords bias={u.base_bias} /> → <BiasWords bias={u.adjusted_bias} /></div>
                  )}
                </li>
              ))}
            </ul>
          )}
          {d.by_reason.length > 1 && (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, fontSize: 12, display: 'flex', flexDirection: 'column', gap: 3 }}>
              {d.by_reason.map(r => (
                <li key={r.reason} style={{ color: 'var(--text)' }}>
                  <strong>{t(`forecast_adj.reason.${r.reason}`)}</strong> <span style={{ color: 'var(--dim)' }}>{sentence(t, r)}</span>
                  {r.base_bias != null && r.adjusted_bias != null && (
                    <div style={{ fontSize: 11 }}><BiasWords bias={r.base_bias} /> → <BiasWords bias={r.adjusted_bias} /></div>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      <div style={{ fontSize: 11, color: 'var(--dim)', marginTop: 6 }}>{t('forecast_adj.value_note')}</div>
    </Card>
  )
}
