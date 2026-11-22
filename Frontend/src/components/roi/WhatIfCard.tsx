'use client'
// "Had you bought what StockAI recommends, what would have happened?" — the
// company's own last N months replayed with StockAI's policy and with a stated
// simple rule, set against what its own stock record shows it did.
//
// It is a SIMULATION and says so before any number: the rest of /impacto only
// shows recorded facts, and this card must never be read as one of them. Every
// figure comes with where it came from (the "how it was computed" list), and a
// value the record cannot show is rendered as such, never as a zero.
import { useCallback, useEffect, useState } from 'react'
import { FlaskConical, AlertTriangle } from 'lucide-react'
import Card, { CardHeader } from '@/components/ui/Card'
import Table, { Th, Td } from '@/components/ui/Table'
import Spinner from '@/components/ui/Spinner'
import { MobileList, MobileCard } from '@/components/mobile'
import { useLanguage } from '@/contexts/LanguageContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { activeCurrency, formatMoney } from '@/lib/currency'
import { getROIWhatIf } from '@/lib/api'
import type { WhatIfGrain, WhatIfReport, WhatIfTotals } from '@/lib/types'
import { errorOr } from '@/lib/userFacingError'

const C = {
  card: 'var(--surface-2)', border: 'var(--border)', text: 'var(--text)',
  muted: 'var(--muted)', dim: 'var(--dim)', indigo: 'var(--accent)', amber: '#B7791F',
}

const MONTH_OPTIONS = [3, 6, 12] as const
const SKU_ROWS = 10

type T = (k: string, p?: Record<string, unknown>) => string

// Counts are written in the same locale as the money next to them. They used
// the BROWSER's locale, so one table read "3260", "42.288" and "₡11 001": es-ES
// does not group four digits and uses a dot, while the tenant's es-CR money
// groups with a space.
function fmtUnits(n: number): string {
  return Math.round(n).toLocaleString(activeCurrency().locale)
}

function fmtPct(fraction: number): string {
  return `${(fraction * 100).toLocaleString(activeCurrency().locale, {
    minimumFractionDigits: 1, maximumFractionDigits: 1,
  })}%`
}

function fmtDay(iso: string, lang: string): string {
  const locale = lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR'
  return new Date(`${iso}T12:00:00`).toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' })
}

/** "1 día" / "12 días" / "3 semanas" in the planning grain. */
function buckets(t: T, grain: WhatIfGrain, n: number): string {
  return n === 1 ? t(`roi.what_if.unit_${grain}_one`) : t(`roi.what_if.unit_${grain}`, { n: fmtUnits(n) })
}

/** A catalogue total of buckets is summed over products: two products out of
 *  stock on the same day are two product-days. Labelled "days" it read as
 *  impossible — 243 days with lost sales inside a 180-day window. */
function productBuckets(t: T, grain: WhatIfGrain, n: number): string {
  return n === 1 ? t(`roi.what_if.unit_${grain}_sku_one`) : t(`roi.what_if.unit_${grain}_sku`, { n: fmtUnits(n) })
}

/** A money total that only covers some SKUs is a floor: "≥", same convention
 *  as the recap's managed value. */
function money(value: number | null, pricedSkus: number, skus: number): string {
  if (value == null) return '—'
  return pricedSkus < skus ? `≥ ${formatMoney(value)}` : formatMoney(value)
}

/** How often each side placed orders, said next to the numbers it explains.
 *  StockAI follows each supplier's declared order cadence; with none declared
 *  it reviews every bucket, which is why it can show hundreds of order lines
 *  and little stock against a monthly rule — the reader must not have to open
 *  "how it was computed" to learn that. */
function cadenceNote(t: T, r: WhatIfReport): string {
  const a = r.assumptions!
  const grain = r.grain!
  const rv = a.review_buckets
  const total = r.skus_simulated ?? 0
  const period = buckets(t, grain, a.rule_period_buckets)
  const bucket = t(`roi.what_if.bucket_${grain}`)
  if (rv.undeclared_skus >= total) return t('roi.what_if.cadence_none', { bucket, period })
  if (rv.undeclared_skus > 0) {
    return t('roi.what_if.cadence_some', { n: rv.undeclared_skus, total, bucket, period })
  }
  return rv.min === rv.max
    ? t('roi.what_if.cadence_all_same', { every: buckets(t, grain, rv.min), period })
    : t('roi.what_if.cadence_all', { min: buckets(t, grain, rv.min), max: buckets(t, grain, rv.max), period })
}

interface Row { label: string; values: string[] }

function rowsFor(t: T, grain: WhatIfGrain, sides: WhatIfTotals[]): Row[] {
  const notObservable = t('roi.what_if.not_observable')
  return [
    { label: t('roi.what_if.row_stockout'),
      values: sides.map(s => s.stockout_buckets == null ? notObservable : productBuckets(t, grain, s.stockout_buckets)) },
    { label: t('roi.what_if.row_lost_units'),
      values: sides.map(s => s.units_short == null ? notObservable : fmtUnits(s.units_short)) },
    { label: t('roi.what_if.row_lost_value'),
      values: sides.map(s => s.units_short == null ? notObservable
        : money(s.lost_sales_value, s.lost_sales_value_skus, s.skus)) },
    { label: t('roi.what_if.row_fill'),
      values: sides.map(s => s.fill_rate == null ? notObservable : fmtPct(s.fill_rate)) },
    { label: t('roi.what_if.row_empty'),
      values: sides.map(s => productBuckets(t, grain, s.empty_buckets)) },
    { label: t('roi.what_if.row_avg_stock'),
      values: sides.map(s => fmtUnits(s.avg_inventory)) },
    { label: t('roi.what_if.row_capital'),
      values: sides.map(s => money(s.capital_tied_up, s.capital_skus, s.skus)) },
    { label: t('roi.what_if.row_orders'),
      values: sides.map(s => t('roi.what_if.orders_value', { lines: fmtUnits(s.orders_placed), units: fmtUnits(s.units_ordered) })) },
  ]
}

function Comparison({ title, note, headers, rows, dataTour }: {
  title: string; note: string; headers: string[]; rows: Row[]; dataTour?: string
}) {
  const { t } = useLanguage()
  const narrow = useIsNarrow()
  return (
    <section data-tour={dataTour} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: C.text }}>{title}</div>
      <p style={{ margin: 0, fontSize: 12, color: C.muted, lineHeight: 1.6 }}>{note}</p>
      {narrow ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {rows.map(r => (
            <div key={r.label} style={{ padding: '10px 12px', borderRadius: 10, background: C.card }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: C.text, marginBottom: 6 }}>{r.label}</div>
              {r.values.map((v, i) => (
                <div key={headers[i]} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, fontSize: 13, padding: '3px 0' }}>
                  <span style={{ color: C.dim }}>{headers[i]}</span>
                  <span style={{ color: C.text, fontWeight: i === 0 ? 700 : 500, textAlign: 'right' }}>{v}</span>
                </div>
              ))}
            </div>
          ))}
        </div>
      ) : (
        <Table size="lg">
          <thead>
            <tr style={{ background: C.card }}>
              <Th size="lg">{t('roi.what_if.col_metric')}</Th>
              {headers.map(h => <Th key={h} size="lg">{h}</Th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.label}>
                <Td size="lg" style={{ fontWeight: 600 }}>{r.label}</Td>
                {r.values.map((v, i) => (
                  <Td key={headers[i]} size="lg" mono={/\d/.test(v) && v.length < 24}
                      style={{ fontWeight: i === 0 ? 700 : 400, color: /\d/.test(v) ? C.text : C.dim }}>
                    {v}
                  </Td>
                ))}
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </section>
  )
}

function HowItWasComputed({ r }: { r: WhatIfReport }) {
  const { t } = useLanguage()
  const a = r.assumptions!
  const grain = r.grain!
  const pct = (x: number) => `${Math.round(x * 1000) / 10}`
  const lines: string[] = [
    t('roi.what_if.how_demand', { dataset: r.dataset_name ?? '—' }),
    t('roi.what_if.how_walk_forward', { lookback: buckets(t, grain, a.lookback_buckets) }),
    t('roi.what_if.how_product_days', { unit: t(`roi.what_if.unit_${grain}_sku`, { n: 2 }) }),
    a.forecast.skus_from_backtest > 0
      ? t('roi.what_if.how_forecast_backtest', {
          n: a.forecast.skus_from_backtest, name: a.forecast.backtest_session_name ?? '—',
          m: a.forecast.skus_trailing_average,
        })
      : t('roi.what_if.how_forecast_trailing'),
    t('roi.what_if.how_lead_time', {
      min: fmtUnits(a.lead_time_days.min), max: fmtUnits(a.lead_time_days.max),
      median: fmtUnits(a.lead_time_days.median),
    }),
    t('roi.what_if.how_service_level', { min: pct(a.service_level.min), max: pct(a.service_level.max) }),
  ]
  if (a.lead_time_days.defaulted_skus > 0 || a.service_level.defaulted_skus > 0) {
    lines.push(t('roi.what_if.how_defaults', {
      n: Math.max(a.lead_time_days.defaulted_skus, a.service_level.defaulted_skus),
      days: a.lead_time_days.default, level: pct(a.service_level.default),
    }))
  }
  lines.push(
    t('roi.what_if.how_starting_stock', {
      recorded: a.starting_stock.stock_record, assumed: a.starting_stock.assumed_order_up_to,
    }),
    t('roi.what_if.how_rule', { period: buckets(t, grain, a.rule_period_buckets) }),
    t('roi.what_if.how_lost'),
    t('roi.what_if.how_prices', {
      cost: a.unit_cost_skus, price: a.sale_price_skus, total: r.skus_simulated ?? 0,
    }),
  )
  if ((r.skus_with_sales ?? 0) > (r.skus_simulated ?? 0)) {
    lines.push(t('roi.what_if.how_scope', { n: r.skus_simulated, total: r.skus_with_sales }))
  }
  return (
    <details data-tour="roi.what_if_how" style={{
      padding: '12px 14px', borderRadius: 10,
      background: 'color-mix(in srgb, var(--accent) 4%, transparent)',
      border: '1px solid color-mix(in srgb, var(--accent) 18%, transparent)',
    }}>
      <summary style={{ cursor: 'pointer', fontSize: 12.5, fontWeight: 700, color: C.indigo }}>
        {t('roi.what_if.how_title')}
      </summary>
      <ul style={{ margin: '10px 0 0', paddingLeft: 18, fontSize: 12, color: C.muted, lineHeight: 1.7 }}>
        {lines.map(l => <li key={l}>{l}</li>)}
      </ul>
    </details>
  )
}

function SkuTable({ r }: { r: WhatIfReport }) {
  const { t } = useLanguage()
  const narrow = useIsNarrow()
  const rows = (r.skus ?? []).slice(0, SKU_ROWS)
  if (!rows.length) return null
  const name = (s: { sku: string; display_name: string | null }) =>
    s.display_name ? `${s.sku} · ${s.display_name}` : s.sku
  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: C.text }}>{t('roi.what_if.skus_title')}</div>
      {narrow ? (
        <MobileList ariaLabel={t('roi.what_if.skus_title')}>
          {rows.map(s => (
            <MobileCard
              key={s.sku}
              title={name(s)}
              subtitle={t('roi.what_if.sku_mobile_subtitle', {
                a: fmtUnits(s.stockai.units_short ?? 0), b: fmtUnits(s.simple_rule.units_short ?? 0),
              })}
              value={fmtUnits(s.stockai.avg_inventory)}
            />
          ))}
        </MobileList>
      ) : (
        <Table>
          <thead>
            <tr style={{ background: C.card }}>
              {[t('roi.what_if.col_sku'), t('roi.what_if.col_lost_stockai'), t('roi.what_if.col_lost_rule'),
                t('roi.what_if.col_stock_stockai'), t('roi.what_if.col_stock_rule')].map(h => <Th key={h}>{h}</Th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map(s => (
              <tr key={s.sku}>
                <Td>{name(s)}</Td>
                <Td mono>{fmtUnits(s.stockai.units_short ?? 0)}</Td>
                <Td mono>{fmtUnits(s.simple_rule.units_short ?? 0)}</Td>
                <Td mono>{fmtUnits(s.stockai.avg_inventory)}</Td>
                <Td mono>{fmtUnits(s.simple_rule.avg_inventory)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </section>
  )
}

function StatusMessage({ r, months }: { r: WhatIfReport; months: number }) {
  const { t } = useLanguage()
  let text: string
  if (r.status === 'insufficient_history') {
    text = (r.max_months ?? 0) > 0
      ? t('roi.what_if.status_insufficient', { months, max: r.max_months })
      : t('roi.what_if.status_insufficient_none')
  } else if (r.status === 'no_session') {
    text = t('roi.what_if.status_no_session')
  } else if (r.status === 'dataset_missing') {
    text = t('roi.what_if.status_dataset_missing')
  } else {
    text = t('roi.what_if.status_unreadable')
  }
  return (
    <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', fontSize: 13, color: C.muted, lineHeight: 1.6 }}>
      <AlertTriangle size={16} color={C.amber} style={{ flexShrink: 0, marginTop: 2 }} /> {text}
    </div>
  )
}

export default function WhatIfCard() {
  const { t, lang } = useLanguage()
  const narrow = useIsNarrow()
  const [months, setMonths] = useState<number>(6)
  const [report, setReport] = useState<WhatIfReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async (m: number) => {
    setLoading(true)
    setError(null)
    try {
      setReport(await getROIWhatIf(m))
    } catch (e: unknown) {
      setReport(null)
      setError(errorOr(e, t('roi.what_if.error')))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => { load(months) }, [load, months])

  const picker = (
    <div role="group" aria-label={t('roi.what_if.months_label')} style={{ display: 'flex', gap: 4 }}>
      {MONTH_OPTIONS.map(m => (
        <button
          key={m}
          type="button"
          aria-pressed={months === m}
          onClick={() => setMonths(m)}
          disabled={loading}
          style={{
            padding: narrow ? '8px 10px' : '4px 10px', borderRadius: 8, fontSize: 12, fontWeight: 600,
            minHeight: narrow ? 40 : undefined, cursor: loading ? 'default' : 'pointer',
            border: `1px solid ${months === m ? C.indigo : C.border}`,
            background: months === m ? 'color-mix(in srgb, var(--accent) 12%, transparent)' : 'transparent',
            color: months === m ? C.indigo : C.muted,
          }}
        >
          {t('roi.what_if.months_option', { n: m })}
        </button>
      ))}
    </div>
  )

  const ok = report?.status === 'ok' && report.grain && report.stockai && report.simple_rule
  const grain = report?.grain ?? 'daily'
  const heads = {
    stockai: t('roi.what_if.col_stockai'), rule: t('roi.what_if.col_rule'), actual: t('roi.what_if.col_actual'),
  }

  return (
    <Card padding={0} overflow="hidden" data-tour="roi.what_if">
      <CardHeader
        icon={<FlaskConical size={14} color={C.indigo} />}
        title={t('roi.what_if.title')}
        subtitle={ok && report?.window
          ? t('roi.what_if.subtitle', { from: fmtDay(report.window.from, lang), to: fmtDay(report.window.to, lang) })
          : undefined}
        actions={narrow ? undefined : picker}
        style={{ background: C.card, flexWrap: 'wrap' }}
      />
      <div style={{ padding: narrow ? '14px 14px 18px' : '18px 22px 22px', display: 'flex', flexDirection: 'column', gap: 18 }}>
        {narrow && picker}
        <p style={{ margin: 0, fontSize: 12.5, color: C.muted, lineHeight: 1.7 }}>
          {t('roi.what_if.simulation_notice')}
        </p>

        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13, color: C.dim, padding: '12px 0' }}>
            <Spinner /> {t('roi.what_if.loading')}
          </div>
        ) : error ? (
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13, color: '#C0504D' }}>
            <AlertTriangle size={14} /> {error}
          </div>
        ) : report && !ok ? (
          <StatusMessage r={report} months={months} />
        ) : report && ok ? (
          <>
            {report.actual ? (
              <Comparison
                dataTour="roi.what_if_actual"
                title={t('roi.what_if.basis_actual_title', { n: report.actual_skus })}
                note={t('roi.what_if.basis_actual_note')}
                headers={[heads.stockai, heads.actual, heads.rule]}
                rows={rowsFor(t, grain, [report.actual.stockai, report.actual.observed, report.actual.simple_rule])}
              />
            ) : (
              <p style={{ margin: 0, fontSize: 12, color: C.dim, lineHeight: 1.6 }}>
                {t('roi.what_if.basis_rule_only_note')}
              </p>
            )}
            <Comparison
              dataTour="roi.what_if_rule"
              title={t('roi.what_if.basis_rule_title', { n: report.stockai!.skus })}
              note={`${t('roi.what_if.basis_rule_note')} ${cadenceNote(t, report)}`}
              headers={[heads.stockai, heads.rule]}
              rows={rowsFor(t, grain, [report.stockai!, report.simple_rule!])}
            />
            <SkuTable r={report} />
            <HowItWasComputed r={report} />
          </>
        ) : null}
      </div>
    </Card>
  )
}
