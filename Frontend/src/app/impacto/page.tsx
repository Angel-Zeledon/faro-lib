'use client'
import { useState, useEffect, useCallback } from 'react'
import Link from 'next/link'
import { getInventoryROI, getROIMonthly, getROIMonthReport } from '@/lib/api'
import type { InventoryROISummary, ROIMonthlyRow, ROIMonthReport } from '@/lib/types'
import Spinner from '@/components/ui/Spinner'
import { TrendingUp, Package, ShoppingCart, Calendar, AlertTriangle } from 'lucide-react'
import Card, { CardHeader } from '@/components/ui/Card'
import Table, { Th, Td } from '@/components/ui/Table'
import { useLanguage } from '@/contexts/LanguageContext'
import { formatMoney } from '@/lib/currency'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { BottomSheet, MobileList, MobileCard } from '@/components/mobile'
import ScreenExplainer from '@/components/ui/ScreenExplainer'
import WhatIfCard from '@/components/roi/WhatIfCard'
import { errorOr } from '@/lib/userFacingError'

// ── Palette ───────────────────────────────────────────────────────────────────
const C = {
  surface: 'var(--surface)', card: 'var(--surface-2)', border: 'var(--border)',
  text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)',
  red: '#C0504D', amber: '#B7791F', green: '#2E8B62', indigo: 'var(--accent)',
}

// ── Helpers ───────────────────────────────────────────────────────────────────
// Map the active UI language to a concrete BCP-47 locale so dates render in the
// user's language instead of a hardcoded one. Anchored to Costa Rica for es.
function localeFor(lang: string): string {
  return lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR'
}

function fmtDate(iso: string | null, lang: string): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleDateString(localeFor(lang), { day: 'numeric', month: 'long', year: 'numeric' })
}

function fmtDateTime(iso: string, lang: string): string {
  return new Date(iso).toLocaleString(localeFor(lang), {
    day: 'numeric', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  })
}

function fmtUnits(n: number): string {
  return n.toLocaleString(undefined, { maximumFractionDigits: 0 })
}

// ── Sub-components ────────────────────────────────────────────────────────────

function HeroCard({ roi }: { roi: InventoryROISummary }) {
  const { t, lang } = useLanguage()
  const narrow = useIsNarrow()
  const hasValue = roi.ordered_value != null
  // Only some ordered lines carried a cost (or a rate): the sum is a floor.
  // Same "≥" the monthly recap and the supplier scorecard use.
  const isFloor = hasValue && roi.ordered_value_complete === false

  return (
    <Card radius={14} padding={narrow ? '20px 18px' : '28px 32px'} data-tour="roi.hero" style={{ borderTop: `4px solid ${C.indigo}` }}>
      <div style={{ fontSize: 11, fontWeight: 700, color: C.indigo, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 20 }}>
        {t('roi.hero_eyebrow')}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: 28 }}>
        {/* POs generated */}
        <div data-tour="roi.hero_orders">
          <div style={{ fontSize: 32, fontWeight: 900, color: C.indigo, lineHeight: 1 }}>
            {roi.total_pos_generated}
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginTop: 6 }}>
            {roi.total_pos_generated === 1 ? t('roi.po_generated_singular') : t('roi.po_generated_plural')}
          </div>
          {roi.first_po_at && (
            <div style={{ fontSize: 12, color: C.dim, marginTop: 4 }}>
              {t('roi.since_prefix')} {fmtDate(roi.first_po_at, lang)}
              {roi.active_days > 0 && (
                <span style={{ marginLeft: 6, padding: '2px 8px', borderRadius: 20, background: 'color-mix(in srgb, var(--accent) 10%, transparent)', color: C.indigo, fontSize: 11 }}>
                  {roi.active_days} {t('roi.active_days_suffix')}
                </span>
              )}
            </div>
          )}
        </div>

        {/* Urgent stockout risks actually acted on */}
        <div data-tour="roi.hero_risks">
          <div style={{ fontSize: 32, fontWeight: 900, color: C.red, lineHeight: 1 }}>
            {fmtUnits(roi.urgent_lines_ordered)}
          </div>
          <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginTop: 6 }}>
            {t('roi.urgent_lines_ordered')}
          </div>
          <div style={{ fontSize: 12, color: C.dim, marginTop: 4 }}>
            {t('roi.urgent_lines_ordered_detail')}
          </div>
        </div>

        {/* Value or units */}
        <div data-tour="roi.hero_value">
          {hasValue ? (
            <>
              <div style={{ fontSize: narrow ? 34 : 42, fontWeight: 900, color: C.green, lineHeight: 1, overflowWrap: 'anywhere' }}>
                {isFloor ? '≥ ' : ''}{formatMoney(roi.ordered_value ?? 0)}
              </div>
              <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginTop: 6 }}>
                {t('roi.purchases_managed')}
              </div>
              <div style={{ fontSize: 12, color: C.dim, marginTop: 4 }}>
                {isFloor ? t('roi.purchases_managed_floor_detail') : t('roi.purchases_managed_detail')}
              </div>
              {isFloor && roi.ordered_lines_without_cost > 0 && (
                <div style={{ fontSize: 12, color: 'var(--warning)', marginTop: 4 }}>
                  {t('roi.lines_without_cost', { n: roi.ordered_lines_without_cost })}
                </div>
              )}
              {isFloor && roi.ordered_lines_unconverted > 0 && (
                <div style={{ fontSize: 12, color: 'var(--warning)', marginTop: 4 }}>
                  {t('fx.po_unconverted', { n: roi.ordered_lines_unconverted })}
                </div>
              )}
            </>
          ) : (
            <>
              <div style={{ fontSize: 32, fontWeight: 900, color: C.amber, lineHeight: 1 }}>
                {fmtUnits(roi.total_units_ordered)}
              </div>
              <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginTop: 6 }}>
                {t('roi.total_units_ordered')}
              </div>
              <div style={{ fontSize: 12, color: C.dim, marginTop: 4 }}>
                {t('roi.add_unit_cost_hint')}
              </div>
            </>
          )}
        </div>
      </div>
    </Card>
  )
}

function AdoptionCard({ roi }: { roi: InventoryROISummary }) {
  const { t } = useLanguage()
  const narrow = useIsNarrow()
  // Only meaningful once we have decision data (cart-based POs).
  if (roi.adoption_rate == null || roi.total_suggested === 0) return null

  const pct = Math.round(roi.adoption_rate * 100)
  const color = pct >= 70 ? C.green : pct >= 40 ? C.amber : C.red

  return (
    <Card radius={14} padding={narrow ? '20px 18px' : '24px 28px'} data-tour="roi.adoption" style={{ borderTop: `4px solid ${color}` }}>
      <div style={{ fontSize: 11, fontWeight: 700, color, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 16 }}>
        {t('roi.adoption_eyebrow')}
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 28, flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontSize: 34, fontWeight: 900, color, lineHeight: 1 }}>{pct}%</div>
          <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginTop: 6 }}>
            {t('roi.adoption_rate_label')}
          </div>
        </div>
        <div style={{ flex: 1, minWidth: narrow ? 0 : 220, ...(narrow ? { flexBasis: '100%' } : {}) }}>
          <p style={{ margin: 0, fontSize: 14, color: C.muted, lineHeight: 1.6 }}>
            {t('roi.adoption_followed_prefix')} <strong style={{ color: C.text }}>{fmtUnits(roi.total_approved)}</strong> {t('roi.adoption_followed_of')}{' '}
            <strong style={{ color: C.text }}>{fmtUnits(roi.total_suggested)}</strong> {t('roi.adoption_followed_suffix')}
          </p>
          {/* Progress bar */}
          <div style={{ marginTop: 12, height: 8, borderRadius: 6, background: C.card, overflow: 'hidden' }}>
            <div style={{ width: `${pct}%`, height: '100%', background: color, transition: 'width 0.4s' }} />
          </div>
          {roi.total_rejected > 0 && (
            <div style={{ fontSize: 12, color: C.dim, marginTop: 8 }}>
              {fmtUnits(roi.total_rejected)} {t('roi.adoption_rejected_suffix')}
            </div>
          )}
        </div>
      </div>
    </Card>
  )
}

function fmtMonthLabel(month: string, lang: string): string {
  const [y, m] = month.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString(localeFor(lang), { month: 'long', year: 'numeric' })
}

// `text-transform: capitalize` uppercases every word, which turns the Spanish
// "junio de 2026" into "Junio De 2026". Spanish month names are lowercase and
// the preposition is not a title word, so only the first letter may change.
// A no-op in English, where toLocaleDateString already capitalizes the month.
function capitalizeFirst(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1)
}

function MonthlyEvolutionTable({ rows }: { rows: ROIMonthlyRow[] }) {
  const { t, lang } = useLanguage()
  const narrow = useIsNarrow()

  if (narrow) return <MonthlyEvolutionCards rows={rows} />

  return (
    <Card padding={0} overflow="hidden" data-tour="roi.monthly">
      <CardHeader
        icon={<TrendingUp size={14} color={C.indigo} />}
        title={t('roi.monthly_evolution_title')}
        style={{ background: C.card }}
      />
      <Table size="lg">
          <thead>
            <tr data-tour="roi.monthly_cols" style={{ background: C.card }}>
              {[
                t('roi.col_month'), t('roi.col_orders'), t('roi.col_urgent_lines_ordered'),
                t('roi.col_value_managed'), t('roi.col_adoption'), t('roi.col_capital_freed'),
              ].map(h => <Th key={h} size="lg">{h}</Th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, idx) => (
              /* The zebra stripe and the divider both live on the <tr>, so the
                 cells do not draw dividers of their own. */
              <tr key={row.month} style={{
                background: idx % 2 === 0 ? C.surface : C.card,
                borderBottom: `1px solid ${C.border}`,
              }}>
                <Td size="lg" divider={false} style={{ fontWeight: 600 }}>
                  {capitalizeFirst(fmtMonthLabel(row.month, lang))}
                </Td>
                <Td size="lg" divider={false}>{row.pos_count}</Td>
                <Td size="lg" divider={false} style={{ color: row.urgent_lines_ordered > 0 ? C.red : C.dim, fontWeight: row.urgent_lines_ordered > 0 ? 700 : 400 }}>
                  {row.urgent_lines_ordered}
                </Td>
                <Td size="lg" divider={false} mono style={{ color: C.green }}
                  title={leftOutText(row, t) || undefined}>
                  {monthValue(row)}
                </Td>
                <Td size="lg" divider={false}>
                  {row.adoption_rate != null ? `${Math.round(row.adoption_rate * 100)}%` : '—'}
                </Td>
                {/* mono is for figures: the pending sentence is prose and reads
                    as a glitch in the numeric face. */}
                <Td size="lg" divider={false} mono={row.capital_freed != null} style={{ color: row.capital_freed != null ? C.green : C.dim, fontWeight: row.capital_freed != null ? 600 : 400 }}>
                  {row.capital_freed != null
                    ? formatMoney(row.capital_freed)
                    /* Two different nulls. Saying "not enough history" to a
                       tenant whose dead stock just GREW is the column
                       reporting only good news. */
                    : row.capital_freed_status === 'grew'
                      ? t('roi.capital_freed_grew')
                      : t('roi.capital_freed_pending')}
                </Td>
              </tr>
            ))}
          </tbody>
      </Table>
    </Card>
  )
}

// A month whose orders left lines out of the sum (no unit cost, or no rate)
// shows its value as a floor.
function monthValue(row: ROIMonthlyRow): string {
  if (row.total_value == null) return '—'
  return `${row.total_value_complete === false ? '≥ ' : ''}${formatMoney(row.total_value)}`
}

// Which ordered lines a floor leaves out, both kinds, in one line. Empty when
// the value is whole (or unknown).
function leftOutText(
  row: { total_value: number | null; total_value_complete: boolean;
         lines_without_cost: number; lines_unconverted?: number },
  t: (key: string, params?: Record<string, unknown>) => string,
): string {
  if (row.total_value == null || row.total_value_complete !== false) return ''
  const parts: string[] = []
  if (row.lines_without_cost > 0) parts.push(t('roi.lines_without_cost', { n: row.lines_without_cost }))
  if ((row.lines_unconverted ?? 0) > 0) parts.push(t('fx.po_unconverted', { n: row.lines_unconverted ?? 0 }))
  return parts.join(' · ')
}

// Phones: six columns do not fit 360px. Each month is a card (the month, how
// many orders and stockouts, the value managed); tapping it opens a sheet with
// all six figures, in the table's column order.
function MonthlyEvolutionCards({ rows }: { rows: ROIMonthlyRow[] }) {
  const { t, lang } = useLanguage()
  const [open, setOpen] = useState<string | null>(null)
  const row = rows.find(r => r.month === open) ?? null
  const capitalFreed = (r: ROIMonthlyRow) => r.capital_freed != null
    ? formatMoney(r.capital_freed)
    : r.capital_freed_status === 'grew' ? t('roi.capital_freed_grew') : t('roi.capital_freed_pending')
  const line = (label: string, value: React.ReactNode, color?: string) => (
    <div style={{
      display: 'flex', justifyContent: 'space-between', gap: 12, padding: '11px 0',
      borderBottom: `1px solid ${C.border}`, fontSize: 14,
    }}>
      <span style={{ color: C.dim }}>{label}</span>
      <span style={{ color: color ?? C.text, fontWeight: 600, textAlign: 'right', minWidth: 0 }}>{value}</span>
    </div>
  )

  return (
    <section data-tour="roi.monthly" aria-labelledby="roi-monthly-title">
      <h2 id="roi-monthly-title" style={{
        display: 'flex', alignItems: 'center', gap: 8, margin: '0 0 10px',
        fontSize: 15, fontWeight: 700, color: C.text,
      }}>
        <TrendingUp size={15} color={C.indigo} aria-hidden="true" /> {t('roi.monthly_evolution_title')}
      </h2>
      <MobileList ariaLabel={t('roi.monthly_evolution_title')}>
        {rows.map(r => (
          <MobileCard
            key={r.month}
            title={capitalizeFirst(fmtMonthLabel(r.month, lang))}
            subtitle={t('roi.mobile_month_subtitle', { orders: r.pos_count, lines: r.urgent_lines_ordered })}
            value={monthValue(r)}
            onClick={() => setOpen(r.month)}
          />
        ))}
      </MobileList>
      <BottomSheet
        open={!!row}
        onClose={() => setOpen(null)}
        title={row ? capitalizeFirst(fmtMonthLabel(row.month, lang)) : ''}
      >
        {row && (
          <div style={{ paddingBottom: 8 }}>
            {line(t('roi.col_orders'), row.pos_count)}
            {line(t('roi.col_urgent_lines_ordered'), row.urgent_lines_ordered, row.urgent_lines_ordered > 0 ? C.red : C.dim)}
            {line(t('roi.col_value_managed'), (
              <>
                {monthValue(row)}
                {leftOutText(row, t) && (
                  <span style={{ display: 'block', fontSize: 11.5, fontWeight: 400, color: 'var(--warning)', marginTop: 2 }}>
                    {leftOutText(row, t)}
                  </span>
                )}
              </>
            ), C.green)}
            {line(t('roi.col_adoption'), row.adoption_rate != null ? `${Math.round(row.adoption_rate * 100)}%` : '—')}
            {line(t('roi.col_capital_freed'), capitalFreed(row), row.capital_freed != null ? C.green : C.dim)}
          </div>
        )}
      </BottomSheet>
    </section>
  )
}

// ── Monthly recap (feature 3.2) ───────────────────────────────────────────────
// Mirrors the monthly email exactly. A null metric is rendered as explicitly
// unavailable with the reason, never as a zero that could read as an outcome.

function RecapTile({ value, label, note, color, muted, dataTour }: {
  value: string; label: string; note: string; color: string; muted?: boolean
  /** `data-tour` anchor, so a guided-tour step can point at one tile. */
  dataTour?: string
}) {
  const narrow = useIsNarrow()
  return (
    <div data-tour={dataTour} style={{ padding: narrow ? '12px' : '16px 18px', background: C.card, borderRadius: 10, minWidth: 0 }}>
      <div style={{
        fontSize: muted ? 15 : narrow ? 22 : 30, fontWeight: muted ? 600 : 800,
        color, lineHeight: 1.15, wordBreak: 'break-word',
      }}>
        {value}
      </div>
      <div style={{ fontSize: 13, fontWeight: 600, color: C.text, marginTop: 6 }}>{label}</div>
      <div style={{ fontSize: 11, color: C.dim, marginTop: 4, lineHeight: 1.5 }}>{note}</div>
    </div>
  )
}

function MonthlyRecapCard({ report }: { report: ROIMonthReport }) {
  const { t, lang } = useLanguage()
  const narrow = useIsNarrow()
  const monthLabel = fmtMonthLabel(report.month, lang)

  const header = (
    <CardHeader
      icon={<Calendar size={14} color={C.indigo} />}
      title={`${t('recap.month_of')} ${monthLabel}`}
      style={{ background: C.card }}
    />
  )

  if (!report.has_sufficient_history) {
    return (
      /* The two branches are mutually exclusive, so the anchor still resolves
         to exactly one element. */
      <Card padding={0} overflow="hidden" data-tour="roi.recap">
        {header}
        <div style={{ padding: '28px 26px', textAlign: 'center' }}>
          <AlertTriangle size={26} color={C.amber} style={{ opacity: 0.7, marginBottom: 12 }} />
          <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginBottom: 8 }}>
            {t('recap.insufficient_title')}
          </div>
          {/* Names the month instead of saying "this month". This card always
              covers the month that just CLOSED (the same period the recap email
              sends), so on any day of August "este mes" pointed at August —
              while the evolution table directly below listed August with four
              orders. The sentence and the table contradicted each other for a
              reader who took the words literally. */}
          <p style={{ margin: '0 auto', maxWidth: 520, fontSize: 12.5, color: C.muted, lineHeight: 1.7 }}>
            {t('recap.insufficient_body', { month: monthLabel })}
          </p>
        </div>
      </Card>
    )
  }

  const headline = report.capital_freed != null
    ? `${formatMoney(report.capital_freed)} ${t('recap.headline_freed')}`
    // Same correction as the empty state above: the month is the closed one.
    : t('recap.headline_no_amount', { month: monthLabel })

  return (
    <Card padding={0} overflow="hidden" data-tour="roi.recap">
      {header}
      <div style={{ padding: narrow ? '16px 14px' : '20px 22px' }}>
        <p style={{ margin: '0 0 18px', fontSize: 15, fontWeight: 600, color: C.text }}>
          {headline}
        </p>

        {/* Phones: two tiles a row (one would make the recap five screens
            tall); the 220px floor would not fit two in 336px. */}
        <div style={{ display: 'grid', gridTemplateColumns: narrow ? 'repeat(2, minmax(0, 1fr))' : 'repeat(auto-fit, minmax(220px, 1fr))', gap: narrow ? 8 : 12 }}>
          <RecapTile
            dataTour="roi.recap_orders"
            value={`${report.orders_generated}`}
            label={report.orders_generated === 1
              ? t('recap.metric_orders_singular')
              : t('recap.metric_orders')}
            note={t('recap.metric_orders_note')}
            color={C.indigo}
          />

          {report.adoption_rate != null && (
            <RecapTile
              dataTour="roi.recap_adoption"
              value={`${Math.round(report.adoption_rate * 100)}%`}
              label={t('recap.metric_adoption')}
              note={t('recap.metric_adoption_note')
                .replace('{followed}', String(report.recommendations_followed))
                .replace('{shown}', String(report.recommendations_shown))}
              color={C.indigo}
            />
          )}

          {report.urgent_lines_ordered != null && (
            <RecapTile
              dataTour="roi.recap_risks"
              value={`${report.urgent_lines_ordered}`}
              label={t('recap.metric_urgent_lines')}
              note={t('recap.metric_urgent_lines_note')}
              color={C.red}
            />
          )}

          <RecapTile
            dataTour="roi.recap_capital"
            value={report.capital_freed != null ? formatMoney(report.capital_freed) : t('recap.unavailable')}
            label={t('recap.metric_capital')}
            note={report.capital_freed != null
              ? t('recap.metric_capital_note')
              : report.capital_freed_status === 'grew'
                ? t('recap.capital_grew')
                : t('recap.unavailable_capital')}
            color={report.capital_freed != null ? C.green : C.dim}
            muted={report.capital_freed == null}
          />

          <RecapTile
            dataTour="roi.recap_managed"
            value={report.managed_purchase_value == null
              ? t('recap.unavailable')
              /* Some ordered lines are left out of the sum (no unit cost, or
                 a foreign currency with no rate), so this is a floor. Same "≥"
                 convention the hero, the monthly table and /pedidos use. */
              : report.managed_purchase_value_complete
                ? formatMoney(report.managed_purchase_value)
                : `≥ ${formatMoney(report.managed_purchase_value)}`}
            label={t('recap.metric_managed')}
            note={report.managed_purchase_value == null
              ? t('recap.unavailable_managed')
              : report.managed_purchase_value_complete
                ? t('recap.metric_managed_note')
                : [t('recap.metric_managed_partial_note'),
                   leftOutText({
                     total_value: report.managed_purchase_value,
                     total_value_complete: report.managed_purchase_value_complete,
                     lines_without_cost: report.managed_purchase_lines_without_cost ?? 0,
                     lines_unconverted: report.managed_purchase_lines_unconverted ?? 0,
                   }, t)].filter(Boolean).join(' ')}
            color={report.managed_purchase_value != null ? C.text : C.dim}
            muted={report.managed_purchase_value == null}
          />
        </div>

        <div style={{
          marginTop: 18, padding: '14px 16px', borderRadius: 10,
          background: 'color-mix(in srgb, var(--accent) 4%, transparent)', border: '1px solid color-mix(in srgb, var(--accent) 18%, transparent)',
        }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: C.indigo, marginBottom: 6 }}>
            {t('recap.provenance_title')}
          </div>
          <p style={{ margin: 0, fontSize: 12, color: C.muted, lineHeight: 1.7 }}>
            {t('recap.provenance_body')}
          </p>
          <p style={{ margin: '8px 0 0', fontSize: 11, color: C.dim }}>
            {t('recap.email_note')}
          </p>
        </div>
      </div>
    </Card>
  )
}

function WhyItMattersCard() {
  const { t } = useLanguage()
  const narrow = useIsNarrow()
  return (
    <div data-tour="roi.why" style={{
      background: 'color-mix(in srgb, var(--accent) 4%, transparent)',
      border: `1px solid color-mix(in srgb, var(--accent) 18%, transparent)`,
      borderRadius: 12, padding: narrow ? '18px 16px' : '22px 26px',
    }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: C.indigo, marginBottom: 12 }}>
        {t('roi.why_matters_title')}
      </div>
      <p style={{ margin: 0, fontSize: 13, color: C.muted, lineHeight: 1.75 }}>
        {t('roi.why_matters_body')}
      </p>
      {/* The footnote on how adoption is counted lived here too; the adoption
          card already says it, right under the percentage. */}
    </div>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────
export default function ROIPage() {
  const { t, lang } = useLanguage()
  const narrow = useIsNarrow()
  const [roi,     setRoi]     = useState<InventoryROISummary | null>(null)
  const [monthly, setMonthly] = useState<ROIMonthlyRow[]>([])
  const [recap,   setRecap]   = useState<ROIMonthReport | null>(null)
  const [loading, setLoading] = useState(true)
  const [error,   setError]   = useState<string | null>(null)

  const load = useCallback(async (initial = false) => {
    if (initial) setLoading(true)
    setError(null)
    try {
      const [roiData, monthlyData, recapData] = await Promise.all([
        getInventoryROI(),
        getROIMonthly(),
        getROIMonthReport(),
      ])
      setRoi(roiData)
      setMonthly(monthlyData)
      setRecap(recapData)
    } catch (e: unknown) {
      setError(errorOr(e, t('roi.error_loading')))
    } finally {
      if (initial) setLoading(false)
    }
  }, [t])

  useEffect(() => { load(true) }, [load])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* The top bar already names the screen: only the one-line purpose. */}
      <p style={{ margin: 0, fontSize: 12, color: C.dim }}>{t('roi.page_subtitle')}</p>
      <ScreenExplainer screen="impact" />

      {/* Error */}
      {error && (
        <div style={{
          display: 'flex', alignItems: 'center', gap: 8,
          padding: '10px 14px', borderRadius: 8,
          background: 'rgba(192,80,77,0.07)', border: '1px solid rgba(192,80,77,0.2)',
          fontSize: 13, color: C.red,
        }}>
          <AlertTriangle size={13} style={{ flexShrink: 0 }} /> {error}
        </div>
      )}

      {loading ? (
        <div style={{ padding: 64, display: 'flex', justifyContent: 'center' }}>
          <Spinner />
        </div>
      ) : roi ? (
        <>
          {/* Section 0 — Last closed month, mirrors the monthly email */}
          {recap && <MonthlyRecapCard report={recap} />}

          {/* Section 1 — Hero counters */}
          <HeroCard roi={roi} />

          {/* Section 1b — Adoption (only with decision data) */}
          <AdoptionCard roi={roi} />

          {/* Section 2 — Monthly evolution */}
          <MonthlyEvolutionTable rows={monthly} />

          {/* Section 3 — What-if: the last months replayed (a simulation, labelled as one) */}
          <WhatIfCard />

          {/* Orders now live in /orders */}
          <Link href="/pedidos" data-tour="roi.orders" className="tap-feedback" style={{
            display: 'flex', alignItems: 'center', gap: 10,
            padding: '14px 18px', borderRadius: 12, textDecoration: 'none',
            ...(narrow ? { minHeight: 52, boxSizing: 'border-box' as const, fontSize: 15 } : {}),
            background: C.surface, border: `1px solid ${C.border}`,
            fontSize: 13, fontWeight: 600, color: C.indigo,
          }}>
            <ShoppingCart size={14} /> {t('roi.see_orders_link')}
          </Link>

          {/* Section 4 — Why it matters */}
          <WhyItMattersCard />

          {/* Empty state hint if no POs yet */}
          {roi.total_pos_generated === 0 && (
            <div style={{
              padding: '24px', borderRadius: 12, textAlign: 'center',
              background: C.card, border: `1px solid ${C.border}`,
            }}>
              <Package size={32} color={C.dim} style={{ margin: '0 auto 12px', opacity: 0.4 }} />
              <div style={{ fontSize: 14, fontWeight: 600, color: C.text, marginBottom: 6 }}>
                {t('roi.no_orders_registered')}
              </div>
              <div style={{ fontSize: 12, color: C.dim, marginBottom: 16 }}>
                {t('roi.no_orders_registered_hint')}
              </div>
              <Link href="/inventario" style={{
                display: 'inline-flex', alignItems: 'center', gap: 6,
                padding: '8px 16px', borderRadius: 8, fontSize: 12, fontWeight: 600,
                ...(narrow ? { minHeight: 44, boxSizing: 'border-box' as const, fontSize: 14 } : {}),
                background: 'color-mix(in srgb, var(--accent) 10%, transparent)', border: '1px solid color-mix(in srgb, var(--accent) 30%, transparent)',
                color: C.indigo, textDecoration: 'none',
              }}>
                <ShoppingCart size={13} /> {t('roi.go_to_inventory')}
              </Link>
            </div>
          )}

          {/* Last updated note */}
          {roi.last_po_at && (
            <div style={{ fontSize: 11, color: C.dim, textAlign: 'center', paddingBottom: 4 }}>
              {t('roi.last_order_registered_prefix')} {fmtDateTime(roi.last_po_at, lang)}
            </div>
          )}
        </>
      ) : null}
    </div>
  )
}
