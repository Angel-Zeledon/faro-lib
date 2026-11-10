'use client'
/**
 * What-if scenario builder + comparison (PENDIENTES #7).
 *
 * The user assembles typed rules, simulates them against the session's forecast
 * and reads BASE vs SCENARIO side by side. Nothing is computed in the browser:
 * every number comes from `/sessions/{id}/scenarios/preview|run`, which reuses
 * the same semáforo the rest of the app shows.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import Link from 'next/link'
import { FlaskConical, Plus, Play, Save, Trash2, X, ChevronLeft } from 'lucide-react'
import {
  createScenario, deleteScenario, getInventoryStatus, listScenarios, previewScenario, runScenario,
} from '@/lib/api'
import { formatMoney } from '@/lib/currency'
import { coverageUnitLabel } from '@/lib/period'
import type {
  Scenario, ScenarioChangeRow, ScenarioRule, ScenarioRuleType, ScenarioRunResult, InventorySignal,
  InventoryStatusItem,
} from '@/lib/types'
import { useAutoSession } from '@/hooks/useAutoSession'
import Card from '@/components/ui/Card'
import Table, { Th, Td } from '@/components/ui/Table'
import Input, { FieldLabel, Select } from '@/components/ui/Input'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/States'
import SignalBadge from '@/components/ui/SignalBadge'
import { getUser } from '@/lib/auth'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import {
  BottomSheet, MobileCard, MobileList, MobileSection, StickyActionBar, signalTone,
} from '@/components/mobile'
import { SIGNAL_STYLES } from '@/components/ui/SignalBadge'
import ScreenExplainer from '@/components/ui/ScreenExplainer'
import ScopePicker, { type ScopeOption } from '@/components/ui/ScopePicker'
import ScenarioDemandChart from '@/components/scenarios/ScenarioDemandChart'

const C = {
  surface: 'var(--surface)', border: 'var(--border)',
  text: 'var(--text)', dim: 'var(--dim)', muted: 'var(--muted)',
  accent: 'var(--accent)',
}

const RULE_TYPES: ScenarioRuleType[] = [
  'demand_multiplier', 'promo', 'supplier_delay', 'safety_stock',
]

/** Fresh rule of a given type, pre-filled with the most common answer. */
function blankRule(type: ScenarioRuleType): ScenarioRule {
  switch (type) {
    case 'demand_multiplier': return { type, multiplier: 1.4 }
    case 'promo':             return { type, multiplier: 1.5, date_from: '', date_to: '' }
    case 'supplier_delay':    return { type, extra_days: 7 }
    case 'safety_stock':      return { type, service_level: 0.99 }
  }
}

/** Strip the empty optional fields so the backend never sees `sku: ''`. */
function cleanRule(rule: ScenarioRule): ScenarioRule {
  const out: ScenarioRule = { type: rule.type }
  if (rule.multiplier    !== undefined) out.multiplier    = rule.multiplier
  if (rule.extra_days    !== undefined) out.extra_days    = rule.extra_days
  if (rule.service_level !== undefined) out.service_level = rule.service_level
  if (rule.sku?.trim())       out.sku       = rule.sku.trim()
  if (rule.category?.trim())  out.category  = rule.category.trim()
  if (rule.supplier?.trim())  out.supplier  = rule.supplier.trim()
  if (rule.date_from)         out.date_from = rule.date_from
  if (rule.date_to)           out.date_to   = rule.date_to
  return out
}

const fmtNum = (n: number) =>
  new Intl.NumberFormat('es', { maximumFractionDigits: 0, useGrouping: 'always' }).format(n)
// The tenant's currency, like every other money figure in the app. This page
// used to hardcode '$', so a Costa Rican buyer comparing scenarios read
// "$1986" for an amount the inventory screen showed as ₡1 986 — the same
// number, off by an exchange rate, in the panel meant to justify a purchase.
const fmtMoney = (n: number) => formatMoney(n)
/** Per-period demand to one decimal — a buyer cannot act on the fourth. The
 *  row's `*_daily_demand` is per PERIOD of the run (a week on a weekly run);
 *  label it with `demandLabel`, never as daily. */
const fmtDemand = (n: number | null | undefined) =>
  n == null ? '—' : new Intl.NumberFormat('es', { maximumFractionDigits: 1 }).format(n)
const fmtDelta = (n: number, money = false) => {
  const body = money ? fmtMoney(Math.abs(n)) : fmtNum(Math.abs(n))
  if (n === 0) return '—'
  return `${n > 0 ? '+' : '−'}${body}`
}
/** More units / more urgency reads as a warning, less as a relief. */
const deltaColor = (n: number) =>
  n === 0 ? C.dim : n > 0 ? 'var(--signal-order-now-fg)' : 'var(--signal-ok-fg)'

const btnStyle: React.CSSProperties = {
  all: 'unset', cursor: 'pointer', display: 'inline-flex', alignItems: 'center',
  gap: 7, padding: '8px 14px', borderRadius: 8, fontSize: 13, fontWeight: 600,
}

// ── Scope options ────────────────────────────────────────────────────────────
//
// What a rule can target, read from the session's own inventory status: the
// products the forecast covers, and the categories / suppliers on the stock
// rows (the backend matches those two against stock rows, so that is the only
// list that can match). Owner's request, 2026-11-03: the product used to be
// typed by hand, and a code typed slightly wrong silently reached nothing.

type ScopeKind = 'sku' | 'category' | 'supplier'
interface ScopeLists { status: 'loading' | 'ready' | 'failed'; sku: ScopeOption[]; category: ScopeOption[]; supplier: ScopeOption[] }
const EMPTY_SCOPES: ScopeLists = { status: 'loading', sku: [], category: [], supplier: [] }
const ScopeContext = createContext<ScopeLists>(EMPTY_SCOPES)

function buildScopeLists(items: InventoryStatusItem[], t: (k: string) => string): ScopeLists {
  const skus = new Map<string, ScopeOption>()
  const cats = new Set<string>()
  const sups = new Set<string>()
  for (const it of items) {
    if (it.has_forecast && !skus.has(it.sku)) {
      const name = it.display_name?.trim()
      const hint = [name ? it.sku : '', it.has_stock ? '' : t('skus.list_needs_stock')].filter(Boolean).join(' · ')
      skus.set(it.sku, { value: it.sku, label: name || it.sku, hint: hint || undefined })
    }
    if (it.has_stock) {
      if (it.category?.trim()) cats.add(it.category.trim())
      if (it.supplier?.trim()) sups.add(it.supplier.trim())
    }
  }
  const byLabel = (a: ScopeOption, b: ScopeOption) => a.label.localeCompare(b.label)
  const plain = (set: Set<string>) => Array.from(set).map(v => ({ value: v, label: v })).sort(byLabel)
  return { status: 'ready', sku: Array.from(skus.values()).sort(byLabel), category: plain(cats), supplier: plain(sups) }
}

function ScopeField({ kind, value, onChange, touch, id }: {
  kind: ScopeKind
  value: string
  onChange: (v: string) => void
  touch?: boolean
  id?: string
}) {
  const { t } = useLanguage()
  const lists = useContext(ScopeContext)
  const allLabel = t(`scenarios.scope_all_${kind}`)
  // Without the list (the status call failed) the field falls back to typing:
  // the backend refuses, by name, a value that reaches nothing.
  if (lists.status === 'failed') {
    return (
      <Input id={id} value={value} placeholder={allLabel} onChange={e => onChange(e.target.value)}
        size={touch ? undefined : 'sm'} tone="bg" style={touch ? TOUCH_FIELD : undefined} />
    )
  }
  const options = lists[kind]
  return (
    <ScopePicker
      value={value}
      onChange={onChange}
      options={options}
      allLabel={allLabel}
      placeholder={lists.status === 'loading' ? t('common.loading') : allLabel}
      ariaLabel={t(`scenarios.field_${kind}`)}
      noMatchLabel={options.length ? t('scenarios.picker_no_match') : t(`scenarios.picker_none_${kind}`)}
      moreLabel={n => t('scenarios.picker_more', { n })}
    />
  )
}

// ── Rule editor ──────────────────────────────────────────────────────────────

function RuleEditor({ rule, onChange, onRemove, tourAnchor }: {
  rule: ScenarioRule
  onChange: (r: ScenarioRule) => void
  onRemove: () => void
  /** Set on the first row only — a tour anchor has to be unique in the DOM. */
  tourAnchor?: string
}) {
  const { t } = useLanguage()
  const set = (patch: Partial<ScenarioRule>) => onChange({ ...rule, ...patch })
  const isDemand = rule.type === 'demand_multiplier' || rule.type === 'promo'

  return (
    <Card data-tour={tourAnchor} data-voice-scope={t(`scenarios.type_${rule.type}`)} radius={10} padding={12} style={{ marginBottom: 10, background: 'var(--bg)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 6 }}>
        <Select
          value={rule.type}
          onChange={e => onChange(blankRule(e.target.value as ScenarioRuleType))}
          aria-label={t('scenarios.rule_type')}
          size="sm" tone="bg"
          style={{ flex: 1, fontWeight: 600 }}
        >
          {RULE_TYPES.map(type => (
            <option key={type} value={type}>{t(`scenarios.type_${type}`)}</option>
          ))}
        </Select>
        <button
          onClick={onRemove}
          title={t('scenarios.remove_rule')}
          aria-label={t('scenarios.remove_rule')}
          style={{ all: 'unset', cursor: 'pointer', color: C.dim, display: 'flex', padding: 8 }}
        >
          <X size={15} />
        </button>
      </div>
      <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.5, marginBottom: 10 }}>
        {t(`scenarios.help_${rule.type}`)}
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10 }}>
        {isDemand && (
          <>
            <div data-tour={tourAnchor ? 'sc.multiplier' : undefined}>
              <FieldLabel variant="eyebrow" htmlFor={`mult-${rule.type}`}>{t('scenarios.field_multiplier')}</FieldLabel>
              {/* step="any": the browser measures steps FROM `min`, so step
                  0.05 with min 0.01 made the valid ladder 0.01, 0.06, 0.11 …
                  and the app's OWN default of 1.4 came up invalid — the browser
                  offered "1.36 y 1.41". A demand multiplier has no natural
                  increment anyway. */}
              <Input
                id={`mult-${rule.type}`} type="number" step="any" min="0.01" max="10"
                value={rule.multiplier ?? ''}
                onChange={e => set({ multiplier: Number(e.target.value) })}
                size="sm" tone="bg"
              />
            </div>
            <div>
              <FieldLabel variant="eyebrow">{t('scenarios.field_sku')}</FieldLabel>
              <ScopeField kind="sku" value={rule.sku ?? ''}
                onChange={v => set({ sku: v, category: '' })} />
            </div>
            {/* The scope/date anchors sit on the SECOND field of each pair, so the
                tour card — which opens below the highlight — never hides the
                other half of the pair the step is talking about. */}
            <div data-tour={tourAnchor ? 'sc.scope' : undefined}>
              <FieldLabel variant="eyebrow">{t('scenarios.field_category')}</FieldLabel>
              <ScopeField kind="category" value={rule.category ?? ''}
                onChange={v => set({ category: v, sku: '' })} />
            </div>
            <div>
              <FieldLabel variant="eyebrow">{t('scenarios.field_date_from')}</FieldLabel>
              <Input
                type="date" value={rule.date_from ?? ''}
                onChange={e => set({ date_from: e.target.value })}
                size="sm" tone="bg"
              />
            </div>
            <div data-tour={tourAnchor ? 'sc.dates' : undefined}>
              <FieldLabel variant="eyebrow">{t('scenarios.field_date_to')}</FieldLabel>
              <Input
                type="date" value={rule.date_to ?? ''}
                onChange={e => set({ date_to: e.target.value })}
                size="sm" tone="bg"
              />
            </div>
          </>
        )}

        {rule.type === 'supplier_delay' && (
          <>
            <div>
              <FieldLabel variant="eyebrow">{t('scenarios.field_extra_days')}</FieldLabel>
              <Input
                type="number" min="0" max="365" step="1"
                value={rule.extra_days ?? ''}
                onChange={e => set({ extra_days: Number(e.target.value) })}
                size="sm" tone="bg"
              />
            </div>
            <div>
              <FieldLabel variant="eyebrow">{t('scenarios.field_supplier')}</FieldLabel>
              <ScopeField kind="supplier" value={rule.supplier ?? ''}
                onChange={v => set({ supplier: v })} />
            </div>
          </>
        )}

        {rule.type === 'safety_stock' && (
          <div>
            <FieldLabel variant="eyebrow">{t('scenarios.field_service_level')}</FieldLabel>
            <Select
              value={String(rule.service_level ?? 0.95)}
              onChange={e => set({ service_level: Number(e.target.value) })}
              size="sm" tone="bg"
            >
              {[0.90, 0.95, 0.97, 0.99].map(level => (
                <option key={level} value={level}>{Math.round(level * 100)}%</option>
              ))}
            </Select>
          </div>
        )}
      </div>

      {isDemand && (
        <div style={{ fontSize: 11, color: C.dim, marginTop: 8 }}>
          {t('scenarios.scope_hint')}
        </div>
      )}
    </Card>
  )
}

// ── Comparison ───────────────────────────────────────────────────────────────

function CompareTable({ result }: { result: ScenarioRunResult }) {
  const { t } = useLanguage()
  const rows: { labelKey: string; key: keyof ScenarioRunResult['delta']; money?: boolean }[] = [
    { labelKey: 'scenarios.metric_units',      key: 'total_units_to_order' },
    { labelKey: 'scenarios.metric_value',      key: 'estimated_purchase_value', money: true },
    { labelKey: 'scenarios.metric_skus',       key: 'skus_to_order' },
    { labelKey: 'scenarios.metric_order_now',  key: 'order_now' },
    { labelKey: 'scenarios.metric_order_soon', key: 'order_soon' },
    { labelKey: 'scenarios.metric_overstock',  key: 'overstock' },
  ]
  return (
    /* Rows are separated by a rule ABOVE, so the header carries no hairline of
       its own — two rules would stack into a 2px line under it. */
    <Table minWidth={420}>
        <thead>
          <tr>
            <Th divider={false} />
            <Th align="right" divider={false}>{t('scenarios.col_base')}</Th>
            <Th align="right" divider={false}>{t('scenarios.col_scenario')}</Th>
            <Th align="right" divider={false}>{t('scenarios.col_delta')}</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map(({ labelKey, key, money }) => {
            const base = result.base[key]
            const scenario = result.scenario[key]
            const delta = result.delta[key]
            return (
              <tr key={key}>
                <Td divider="top" style={{ color: C.muted }}>{t(labelKey)}</Td>
                <Td align="right" divider="top">{money ? fmtMoney(base) : fmtNum(base)}</Td>
                <Td align="right" divider="top" style={{ fontWeight: 600 }}>
                  {money ? fmtMoney(scenario) : fmtNum(scenario)}
                </Td>
                <Td align="right" divider="top" style={{ fontWeight: 700, color: deltaColor(delta) }}>
                  {fmtDelta(delta, money)}
                </Td>
              </tr>
            )
          })}
        </tbody>
    </Table>
  )
}

/** "Demanda por semana" — the column's unit is the run's period, which the
 *  result states (`coverage_unit`); a result from before it did reads as days. */
function demandLabel(result: ScenarioRunResult, t: (k: string, p?: Record<string, unknown>) => string): string {
  return t('scenarios.col_demand', { unit: coverageUnitLabel(result.coverage_unit, 1, t) })
}

function ChangesTable({ rows, demandHeader }: { rows: ScenarioChangeRow[]; demandHeader: string }) {
  const { t } = useLanguage()
  // 12.5px body type is this table's own: six columns of "before to after"
  // pairs need the half pixel back to stay on one line.
  const CELL: React.CSSProperties = { fontSize: 12.5 }
  return (
    <Table minWidth={720}>
        <thead>
          <tr>
            <Th divider={false}>{t('scenarios.col_sku')}</Th>
            <Th divider={false}>{t('scenarios.col_signal')}</Th>
            <Th align="right" divider={false}>{t('scenarios.col_qty')}</Th>
            <Th align="right" divider={false}>{t('scenarios.col_delta')}</Th>
            <Th align="right" divider={false}>{demandHeader}</Th>
            <Th align="right" divider={false}>{t('scenarios.col_lead_time')}</Th>
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={row.sku}>
              <Td divider="top" nowrap style={CELL}>
                <div style={{ fontWeight: 600 }}>{row.display_name || row.sku}</div>
                {row.display_name && (
                  <div style={{ fontSize: 11, color: C.dim }}>{row.sku}</div>
                )}
              </Td>
              <Td divider="top" nowrap style={CELL}>
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                  <SignalBadge signal={row.base_signal} />
                  <span style={{ color: C.dim }}>→</span>
                  <SignalBadge signal={row.scenario_signal} />
                </span>
              </Td>
              <Td align="right" divider="top" nowrap style={CELL}>
                {fmtNum(row.base_qty)} → <strong>{fmtNum(row.scenario_qty)}</strong>
              </Td>
              <Td align="right" divider="top" nowrap style={{ ...CELL, fontWeight: 700, color: deltaColor(row.delta_qty) }}>
                {fmtDelta(row.delta_qty)}
              </Td>
              <Td align="right" divider="top" nowrap style={{ ...CELL, color: C.muted }}>
                {/* One decimal, like every other demand figure in the app. The
                    raw value carries four ("78.8147 → 110.3406"), which sat next
                    to whole-unit quantities in the same row. */}
                {fmtDemand(row.base_daily_demand)} → {fmtDemand(row.scenario_daily_demand)}
              </Td>
              <Td align="right" divider="top" nowrap style={{ ...CELL, color: C.muted }}>
                {row.base_lead_time_days ?? '—'} → {row.scenario_lead_time_days ?? '—'}
              </Td>
            </tr>
          ))}
        </tbody>
    </Table>
  )
}

// ── Result: reading, comparison tiles, detail ────────────────────────────────

/** Percent for a service level that arrives as a fraction (0.95) or a percent. */
const pctOf = (level: number) => Math.round(level <= 1 ? level * 100 : level)

/** One assumption as a short chip: what changes, by how much, and for what. */
function ruleChip(rule: ScenarioRule, t: (k: string, p?: Record<string, unknown>) => string) {
  const label = t(`scenarios.type_${rule.type}`)
  let detail = ''
  if (rule.type === 'demand_multiplier' || rule.type === 'promo') {
    detail = `×${rule.multiplier ?? 1}`
    if (rule.date_from || rule.date_to) detail += ` (${rule.date_from || '…'} – ${rule.date_to || '…'})`
  } else if (rule.type === 'supplier_delay') {
    detail = `+${rule.extra_days ?? 0} ${t('scenarios.unit_days')}`
  } else if (rule.type === 'safety_stock') {
    detail = `${pctOf(rule.service_level ?? 0.95)}%`
  }
  const scope = rule.sku || rule.category || rule.supplier || t('scenarios.scope_all')
  return { label, detail, scope }
}

/** The result in plain words, written from the deltas the backend returned. */
function Reading({ result }: { result: ScenarioRunResult }) {
  const { t } = useLanguage()
  const d = result.delta
  const lines: string[] = []
  if (d.total_units_to_order !== 0) {
    lines.push(t(d.total_units_to_order > 0 ? 'scenarios.reading_buy_more' : 'scenarios.reading_buy_less', {
      units: fmtNum(Math.abs(d.total_units_to_order)),
      value: fmtMoney(Math.abs(d.estimated_purchase_value)),
    }))
  }
  if (d.order_now !== 0) {
    lines.push(t(d.order_now > 0 ? 'scenarios.reading_urgent_more' : 'scenarios.reading_urgent_less', {
      n: fmtNum(Math.abs(d.order_now)),
    }))
  }
  if (d.overstock !== 0) {
    lines.push(t(d.overstock > 0 ? 'scenarios.reading_over_more' : 'scenarios.reading_over_less', {
      n: fmtNum(Math.abs(d.overstock)),
    }))
  }
  // Zero evaluated products is not "no change": there was nothing to compare.
  if (result.base.skus_evaluated === 0) {
    lines.length = 0
    lines.push(t('scenarios.reading_no_stock'))
  } else if (!lines.length) {
    // A change that only reached stock-less products is not "nothing changes".
    lines.push(t((result.without_stock_count ?? 0) > 0 ? 'scenarios.reading_only_without_stock' : 'scenarios.reading_none'))
  }

  return (
    <div style={{
      borderLeft: '3px solid var(--accent)', background: 'var(--accent-dim)',
      borderRadius: 8, padding: '12px 14px',
    }}>
      <div style={{ fontSize: 12, fontWeight: 700, color: C.accent, marginBottom: 6 }}>
        {t('scenarios.reading_title')}
      </div>
      <ul style={{ margin: 0, padding: 0, listStyle: 'none', display: 'flex', flexDirection: 'column', gap: 5 }}>
        {lines.map(line => (
          <li key={line} style={{ fontSize: 13.5, lineHeight: 1.55, color: C.text }}>{line}</li>
        ))}
      </ul>
    </div>
  )
}

/** Plan vs scenario for one metric: two bars on the same scale, then the gap. */
function MetricTile({ label, unit, base, scenario, money }: {
  label: string
  unit: string
  base: number
  scenario: number
  money?: boolean
}) {
  const { t } = useLanguage()
  const delta = scenario - base
  const top = Math.max(base, scenario, 1)
  const show = (n: number) => (money ? fmtMoney(n) : fmtNum(n))
  const bar = (value: number, color: string) => (
    <div style={{ height: 6, borderRadius: 3, background: 'var(--surface-3)', overflow: 'hidden' }}>
      <div style={{ width: `${(value / top) * 100}%`, height: '100%', background: color, borderRadius: 3 }} />
    </div>
  )
  return (
    <div style={{
      background: 'var(--surface-2)', border: `1px solid ${C.border}`, borderRadius: 10,
      padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 8, minWidth: 0,
    }}>
      <div style={{ fontSize: 12, color: C.muted }}>{label}</div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 6, flexWrap: 'wrap' }}>
        <span style={{ fontSize: 18, fontWeight: 700, color: C.text, lineHeight: 1.2 }}>{show(scenario)}</span>
        {unit && <span style={{ fontSize: 11.5, color: C.dim }}>{unit}</span>}
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
        {bar(base, 'var(--border-strong)')}
        {bar(scenario, 'var(--accent)')}
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '2px 8px', flexWrap: 'wrap', fontSize: 11.5, color: C.dim }}>
        <span>{t('scenarios.col_base')}: {show(base)}</span>
        <span style={{ fontWeight: 700, color: deltaColor(delta) }}>
          {delta === 0 ? t('scenarios.no_change') : fmtDelta(delta, money)}
        </span>
      </div>
    </div>
  )
}

/** Products the scenario changed whose stock is not loaded: their forecast
 *  moved, but with no stock the semáforo cannot say what to order, so they are
 *  in none of the figures. Without this a ×3 on a product read "nothing
 *  changes" when the product simply had no stock row. */
function WithoutStockNotice({ result }: { result: ScenarioRunResult }) {
  const { t } = useLanguage()
  const total = result.without_stock_count ?? 0
  const rows = result.without_stock ?? []
  if (!total) return null
  const names = rows.map(r => r.display_name || r.sku)
  return (
    <div role="status" style={{
      borderLeft: '3px solid var(--signal-order-soon-fg)', background: 'var(--surface-2)',
      borderRadius: 8, padding: '12px 14px', display: 'flex', flexDirection: 'column', gap: 6,
    }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: C.text }}>
        {t('scenarios.without_stock_title', { n: fmtNum(total) })}
      </div>
      <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.55 }}>{t('scenarios.without_stock_body')}</div>
      {names.length > 0 && (
        <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.5 }}>
          {names.join(', ')}
          {total > names.length && ` ${t('scenarios.without_stock_more', { n: fmtNum(total - names.length) })}`}
        </div>
      )}
      <Link href="/inventario" style={{ fontSize: 12.5, fontWeight: 600, color: C.accent, alignSelf: 'flex-start' }}>
        {t('scenarios.without_stock_cta')}
      </Link>
    </div>
  )
}

function ResultPanel({ result, busy }: { result: ScenarioRunResult; busy: boolean }) {
  const { t } = useLanguage()
  const { base, scenario } = result
  return (
    <>
      <Card padding={18} data-tour="sc.compare" style={{ opacity: busy ? 0.55 : 1, transition: 'opacity .15s' }}>
        <div style={{
          display: 'flex', alignItems: 'baseline', justifyContent: 'space-between',
          gap: 8, marginBottom: 12, flexWrap: 'wrap',
        }}>
          <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: 0 }}>
            {t('scenarios.compare_title')}
          </h2>
          <span style={{ fontSize: 11.5, color: C.dim }}>
            {t('scenarios.series_adjusted', { n: result.applied.series_adjusted })}
            {' · '}
            {t('scenarios.applied_service', { pct: pctOf(result.applied.service_level) })}
          </span>
        </div>

        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 11.5, color: C.dim, marginBottom: 6 }}>{t('scenarios.assumptions_title')}</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {result.rules.map((rule, i) => {
              const chip = ruleChip(rule, t)
              return (
                <span key={i} style={{
                  display: 'inline-flex', flexDirection: 'column', gap: 1, padding: '5px 10px',
                  border: `1px solid ${C.border}`, borderRadius: 8, fontSize: 12, color: C.text,
                }}>
                  <span style={{ fontWeight: 600 }}>{chip.label} {chip.detail}</span>
                  <span style={{ fontSize: 11, color: C.dim }}>{chip.scope}</span>
                </span>
              )
            })}
          </div>
        </div>

        <Reading result={result} />
        <div style={{ marginTop: 10 }}><WithoutStockNotice result={result} /></div>

        <div style={{
          display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
          gap: 10, margin: '14px 0 4px',
        }}>
          <MetricTile
            label={t('scenarios.metric_value')} unit="" money
            base={base.estimated_purchase_value} scenario={scenario.estimated_purchase_value}
          />
          <MetricTile
            label={t('scenarios.metric_units')} unit={t('scenarios.unit_units')}
            base={base.total_units_to_order} scenario={scenario.total_units_to_order}
          />
          <MetricTile
            label={t('scenarios.tile_urgent')} unit={t('scenarios.unit_products')}
            base={base.order_now} scenario={scenario.order_now}
          />
          <MetricTile
            label={t('scenarios.tile_overstock')} unit={t('scenarios.unit_products')}
            base={base.overstock} scenario={scenario.overstock}
          />
        </div>
        <div style={{ display: 'flex', gap: 14, fontSize: 11.5, color: C.dim, margin: '8px 0 2px' }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
            <i style={{ width: 10, height: 6, borderRadius: 3, background: 'var(--border-strong)' }} />
            {t('scenarios.col_base')}
          </span>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
            <i style={{ width: 10, height: 6, borderRadius: 3, background: 'var(--accent)' }} />
            {t('scenarios.col_scenario')}
          </span>
        </div>

        <details style={{ marginTop: 12 }}>
          <summary style={{ fontSize: 12.5, color: C.muted, cursor: 'pointer', padding: '6px 0' }}>
            {t('scenarios.detail_toggle')}
          </summary>
          <div style={{ marginTop: 6 }}>
            <CompareTable result={result} />
          </div>
        </details>
      </Card>

      {(result.series?.length ?? 0) > 0 && (
        <Card padding={18} style={{ opacity: busy ? 0.55 : 1, transition: 'opacity .15s' }}>
          <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 4px' }}>{t('scenarios.series_title')}</h2>
          <p style={{ fontSize: 12.5, color: C.dim, margin: '0 0 12px', lineHeight: 1.5 }}>{t('scenarios.series_sub')}</p>
          <ScenarioDemandChart series={result.series ?? []} />
        </Card>
      )}
      <Card padding={18} data-tour="sc.changes" style={{ opacity: busy ? 0.55 : 1, transition: 'opacity .15s' }}>
        <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 8px' }}>
          {t('scenarios.changes_title')}
        </h2>
        {result.changes.length === 0 ? (
          <p style={{ fontSize: 13, color: C.dim, margin: 0 }}>
            {t('scenarios.changes_empty')}
          </p>
        ) : (
          <ChangesTable rows={result.changes} demandHeader={demandLabel(result, t)} />
        )}
      </Card>
    </>
  )
}

/** Before anything has been simulated: what this screen gives you, and a way in. */
function Starter({ onPick, disabled }: { onPick: (rules: ScenarioRule[]) => void; disabled: boolean }) {
  const { t } = useLanguage()
  const presets: { key: string; rules: ScenarioRule[] }[] = [
    { key: 'demand',  rules: [{ type: 'demand_multiplier', multiplier: 1.4 }] },
    { key: 'delay',   rules: [{ type: 'supplier_delay', extra_days: 7 }] },
    { key: 'service', rules: [{ type: 'safety_stock', service_level: 0.99 }] },
  ]
  return (
    <Card padding="28px 24px" style={{ textAlign: 'center' }}>
      <div style={{
        width: 44, height: 44, borderRadius: 12, margin: '0 auto 12px',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        background: 'color-mix(in srgb, var(--accent) 12%, transparent)', color: C.accent,
      }}>
        <FlaskConical size={20} />
      </div>
      <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 6px' }}>
        {t('scenarios.empty_title')}
      </h2>
      <p style={{ fontSize: 13, color: C.muted, lineHeight: 1.6, margin: '0 auto 16px', maxWidth: 440 }}>
        {t('scenarios.empty_body')}
      </p>
      <div style={{ fontSize: 11.5, color: C.dim, marginBottom: 8 }}>{t('scenarios.presets_title')}</div>
      <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
        {presets.map(p => (
          <button
            key={p.key}
            className="sim-btn"
            disabled={disabled}
            onClick={() => onPick(p.rules)}
            style={{
              ...btnStyle, border: `1px solid ${C.border}`, color: C.text, background: 'var(--surface-2)',
              opacity: disabled ? 0.6 : 1, cursor: disabled ? 'not-allowed' : 'pointer',
            }}
          >
            {t(`scenarios.preset_${p.key}`)}
          </button>
        ))}
      </div>
    </Card>
  )
}

// ── Page ─────────────────────────────────────────────────────────────────────

export default function ScenariosPage() {
  const { t }       = useLanguage()
  const { addToast, undoable } = useToast()
  const user        = getUser()
  const canEdit     = user?.role === 'admin' || user?.role === 'analyst'
  const {
    sessionId, setSessionId, completedSessions,
    loading: sessionsLoading, error: sessionsError,
  } = useAutoSession()

  const [rules,   setRules]   = useState<ScenarioRule[]>([blankRule('demand_multiplier')])
  const [result,  setResult]  = useState<ScenarioRunResult | null>(null)
  const [running, setRunning] = useState(false)
  const [error,   setError]   = useState<unknown>(null)

  const [saved,    setSaved]    = useState<Scenario[]>([])
  const [name,     setName]     = useState('')
  const [saving,   setSaving]   = useState(false)
  const narrow = useIsNarrow()

  const reloadSaved = useCallback((sid: string) => {
    if (!sid) { setSaved([]); return }
    listScenarios(sid, { silent: true }).then(setSaved).catch(() => setSaved([]))
  }, [])

  useEffect(() => { reloadSaved(sessionId) }, [sessionId, reloadSaved])

  const [scopeItems, setScopeItems] = useState<InventoryStatusItem[] | null | 'failed'>(null)
  useEffect(() => {
    if (!sessionId) { setScopeItems(null); return }
    let alive = true
    setScopeItems(null)
    getInventoryStatus(sessionId, 0.95, { silent: true })
      .then(r => { if (alive) setScopeItems(r.items) })
      .catch(() => { if (alive) setScopeItems('failed') })
    return () => { alive = false }
  }, [sessionId])
  const scopeLists = useMemo<ScopeLists>(() => (
    scopeItems === 'failed' ? { ...EMPTY_SCOPES, status: 'failed' }
      : scopeItems === null ? EMPTY_SCOPES
      : buildScopeLists(scopeItems, t)
  ), [scopeItems, t])
  // A different session means a different forecast: the old comparison would be
  // stale numbers under a new title.
  useEffect(() => { setResult(null) }, [sessionId])

  const cleanRules = useMemo(() => rules.map(cleanRule), [rules])

  const simulate = async (toRun: ScenarioRule[] = cleanRules) => {
    if (!sessionId) return
    setRunning(true); setError(null)
    try {
      setResult(await previewScenario(sessionId, toRun, { silent: true }))
    } catch (e: unknown) {
      setError(e)
      setResult(null)
    } finally {
      setRunning(false)
    }
  }

  const usePreset = (preset: ScenarioRule[]) => {
    setRules(preset)
    void simulate(preset.map(cleanRule))
  }

  /** Resolves true when the scenario was stored (the phone's save sheet
   *  closes on it; the desktop ignores the value). */
  const save = async (): Promise<boolean> => {
    if (!sessionId) return false
    if (!name.trim()) { addToast(t('scenarios.save_title'), t('scenarios.name_required'), 'error'); return false }
    setSaving(true)
    try {
      await createScenario(sessionId, name.trim(), cleanRules)
      addToast(t('scenarios.saved'), t('scenarios.saved_body'), 'success')
      setName('')
      reloadSaved(sessionId)
      return true
    } catch { /* the interceptor already toasted the reason */ return false }
    finally { setSaving(false) }
  }

  const load = async (scenario: Scenario) => {
    setRules(scenario.rules.length ? scenario.rules : [blankRule('demand_multiplier')])
    setName(scenario.name)
    setRunning(true); setError(null)
    try {
      setResult(await runScenario(scenario.session_id, scenario.id, { silent: true }))
    } catch (e: unknown) {
      setError(e); setResult(null)
    } finally {
      setRunning(false)
    }
  }

  // A saved scenario is a handful of parameters the user can retype, and the
  // list is right there — a modal asking "are you sure?" bought nothing. The
  // row goes, the DELETE waits out the undo window, and "Deshacer" simply
  // cancels it.
  const remove = (scenario: Scenario) => {
    const index = saved.findIndex(s => s.id === scenario.id)
    undoable({
      title:     t('scenarios.deleted'),
      message:   scenario.name,
      undoLabel: t('common.undo'),
      apply:  () => setSaved(prev => prev.filter(s => s.id !== scenario.id)),
      revert: () => setSaved(prev => {
        if (prev.some(s => s.id === scenario.id)) return prev
        const next = [...prev]
        next.splice(index < 0 ? next.length : index, 0, scenario)
        return next
      }),
      commit: () => deleteScenario(scenario.id),
      onCommitError: () => { addToast(t('scenarios.delete_failed'), scenario.name, 'error'); reloadSaved(sessionId) },
    })
  }

  if (sessionsError) return <ErrorState error={sessionsError} />
  if (sessionsLoading && !completedSessions.length) return <LoadingState />
  if (!sessionsLoading && !completedSessions.length) {
    return (
      <EmptyState
        icon={<FlaskConical size={22} />}
        title={t('scenarios.title')}
        body={t('scenarios.no_sessions')}
        actions={[{ label: t('hoy.empty_cta_primary'), href: '/ventas' }]}
      />
    )
  }

  if (narrow) {
    return (
      <ScopeContext.Provider value={scopeLists}>
      <ScenariosMobile
        sessionId={sessionId}
        onSession={setSessionId}
        sessions={completedSessions.map(s => ({ id: s.session_id, name: s.name }))}
        canEdit={canEdit}
        rules={rules}
        onRules={setRules}
        result={result}
        running={running}
        error={error}
        onSimulate={() => simulate()}
        saved={saved}
        name={name}
        onName={setName}
        saving={saving}
        onSave={save}
        onLoad={load}
        onRemove={remove}
      />
      </ScopeContext.Provider>
    )
  }

  return (
    <ScopeContext.Provider value={scopeLists}>
    <div className="sim-page"style={{ padding: '22px 28px', maxWidth: 1240, margin: '0 auto' }}>
      {/* Header + session picker */}
      <div style={{
        display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between',
        gap: 16, flexWrap: 'wrap', marginBottom: 18,
      }}>
        <div style={{ minWidth: 0, flex: '1 1 320px' }}>
          {/* The top bar already names the screen. */}
          <p style={{ fontSize: 13, color: C.dim, margin: '6px 0 0', maxWidth: 640, lineHeight: 1.55 }}>
            {t('scenarios.subtitle')}
          </p>
            <ScreenExplainer screen="scenarios" />
        </div>
        <div data-tour="sc.session" className="sim-session">
          <FieldLabel variant="eyebrow" htmlFor="scenario-session">{t('scenarios.session_label')}</FieldLabel>
          <Select
            id="scenario-session"
            value={sessionId}
            onChange={e => setSessionId(e.target.value)}
            size="sm" tone="bg"
            style={{ width: '100%', minWidth: 220 }}
          >
            {completedSessions.map(s => (
              <option key={s.session_id} value={s.session_id}>{s.name}</option>
            ))}
          </Select>
        </div>
      </div>

      <div className="sim-grid">
        {/* Assumptions */}
        <div className="sim-build" data-tour="sc.builder">
          <Card padding={18}>
            <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 12px' }}>
              {t('scenarios.builder_title')}
            </h2>

            {rules.length === 0 && (
              <p style={{ fontSize: 13, color: C.dim, margin: '0 0 12px' }}>
                {t('scenarios.builder_empty')}
              </p>
            )}

            {rules.map((rule, i) => (
              <RuleEditor
                key={i}
                tourAnchor={i === 0 ? 'sc.rule' : undefined}
                rule={rule}
                onChange={next => setRules(rules.map((r, j) => (j === i ? next : r)))}
                onRemove={() => setRules(rules.filter((_, j) => j !== i))}
              />
            ))}

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 4 }}>
              <button
                data-tour="sc.add_rule"
                className="sim-btn"
                onClick={() => setRules([...rules, blankRule('demand_multiplier')])}
                style={{ ...btnStyle, border: `1px solid ${C.border}`, color: C.muted }}
              >
                <Plus size={14} /> {t('scenarios.add_rule')}
              </button>
              <button
                data-tour="sc.run"
                className="sim-btn"
                onClick={() => void simulate()}
                disabled={running || !sessionId || !rules.length}
                style={{
                  ...btnStyle, background: C.accent, color: '#fff', flex: '1 1 auto', justifyContent: 'center',
                  opacity: running || !sessionId || !rules.length ? 0.6 : 1,
                  cursor: running || !sessionId || !rules.length ? 'not-allowed' : 'pointer',
                }}
              >
                <Play size={14} />
                {running ? t('scenarios.running') : result ? t('scenarios.rerun') : t('scenarios.run')}
              </button>
            </div>
          </Card>
        </div>

        {/* Result */}
        <div className="sim-result" style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          {error ? (
            <ErrorState error={error} onRetry={() => void simulate()} />
          ) : running && !result ? (
            <LoadingState label={t('scenarios.running')} />
          ) : !result ? (
            <Starter onPick={usePreset} disabled={running || !sessionId} />
          ) : (
            <ResultPanel result={result} busy={running} />
          )}
        </div>

        {/* Saved scenarios */}
        <div className="sim-extras" style={{ display: 'flex', flexDirection: 'column', gap: 16, minWidth: 0 }}>
          {canEdit && (
            <Card padding={18} data-tour="sc.save">
              <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 12px' }}>
                {t('scenarios.save_title')}
              </h2>
              <div style={{ display: 'flex', gap: 8 }}>
                <Input
                  value={name}
                  onChange={e => setName(e.target.value)}
                  placeholder={t('scenarios.save_name_placeholder')}
                  aria-label={t('scenarios.save_title')}
                  size="sm" tone="bg"
                />
                <button
                  className="sim-btn"
                  onClick={() => { void save() }}
                  disabled={saving || !rules.length}
                  style={{
                    ...btnStyle, border: `1px solid ${C.border}`, color: C.text,
                    opacity: saving || !rules.length ? 0.6 : 1,
                    cursor: saving || !rules.length ? 'not-allowed' : 'pointer',
                  }}
                >
                  <Save size={14} /> {saving ? t('scenarios.saving') : t('scenarios.save')}
                </button>
              </div>
              {!rules.length && (
                <p style={{ fontSize: 12, color: C.dim, margin: '8px 0 0' }}>
                  {t('scenarios.no_rules_hint')}
                </p>
              )}
            </Card>
          )}

          <Card padding={18} data-tour="sc.saved">
            <h2 style={{ fontSize: 15, fontWeight: 700, color: C.text, margin: '0 0 12px' }}>
              {t('scenarios.saved_list_title')}
            </h2>
            {saved.length === 0 ? (
              <p style={{ fontSize: 13, color: C.dim, margin: 0 }}>
                {t('scenarios.saved_list_empty')}
              </p>
            ) : saved.map(scenario => (
              <div
                key={scenario.id}
                data-voice-scope={scenario.name}
                style={{
                  display: 'flex', alignItems: 'center', gap: 8,
                  padding: '8px 0', borderTop: `1px solid ${C.border}`,
                }}
              >
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{
                    fontSize: 13, fontWeight: 600, color: C.text,
                    overflow: 'hidden', overflowWrap: 'anywhere',
                  }}>
                    {scenario.name}
                  </div>
                  <div style={{ fontSize: 11.5, color: C.dim }}>
                    {t('scenarios.rules_count', { n: scenario.rules.length })}
                  </div>
                </div>
                <button
                  className="sim-btn"
                  onClick={() => load(scenario)}
                  style={{ ...btnStyle, padding: '5px 10px', fontSize: 12, border: `1px solid ${C.border}`, color: C.muted }}
                >
                  {t('scenarios.load')}
                </button>
                {canEdit && (
                  <button
                    onClick={() => remove(scenario)}
                    title={t('scenarios.delete')}
                    aria-label={t('scenarios.delete')}
                    style={{ all: 'unset', cursor: 'pointer', color: C.dim, display: 'flex', padding: 10, margin: -6 }}
                  >
                    <Trash2 size={14} />
                  </button>
                )}
              </div>
            ))}
          </Card>
        </div>
      </div>
    </div>
    </ScopeContext.Provider>
  )
}

// ── Phone layout ─────────────────────────────────────────────────────────────
//
// The desktop builder is a 420px column of inline rule editors next to two
// tables (420px and 720px minimum). On a 360px phone that measured 536px wide.
// Here the same state is laid out as an app screen:
//
//   · each rule is a card with a one-line summary ("×1.4 · Todos los
//     productos"); tapping it opens the rule in a sheet
//   · adding a rule is a two-step sheet — first what to test (the four types,
//     each with its explanation), then its values — so a buyer never faces a
//     type dropdown and six fields at once
//   · "Simular" is pinned above the tab bar, with "Guardar" beside it
//   · the comparison and the most-affected products are cards; a product's
//     full before/after row opens in a sheet
//   · a saved scenario opens a sheet to load or delete it
//
// Every number still comes from the same preview/run endpoints, through the
// same handlers as the desktop; nothing here computes a result.

/** Inputs at 16px (iOS does not zoom into them) and a 44px target. */
const TOUCH_FIELD: React.CSSProperties = { fontSize: 16, minHeight: 44, boxSizing: 'border-box', width: '100%' }

function ruleSummary(rule: ScenarioRule, t: (k: string, p?: Record<string, string | number>) => string): string {
  const scope = rule.sku?.trim() || rule.category?.trim() || t('scenarios.scope_all')
  switch (rule.type) {
    case 'demand_multiplier':
    case 'promo': {
      const parts = [`×${rule.multiplier ?? '—'}`, scope]
      if (rule.date_from || rule.date_to) parts.push(`${rule.date_from || '…'} → ${rule.date_to || '…'}`)
      return parts.join(' · ')
    }
    case 'supplier_delay':
      return `${t('scenarios.mobile_extra_days', { n: rule.extra_days ?? 0 })} · ${rule.supplier?.trim() || t('scenarios.scope_all')}`
    case 'safety_stock':
      return `${t('scenarios.field_service_level')} ${Math.round((rule.service_level ?? 0.95) * 100)}%`
  }
}

function RuleFieldsMobile({ rule, onChange }: { rule: ScenarioRule; onChange: (r: ScenarioRule) => void }) {
  const { t } = useLanguage()
  const set = (patch: Partial<ScenarioRule>) => onChange({ ...rule, ...patch })
  const isDemand = rule.type === 'demand_multiplier' || rule.type === 'promo'
  const field = (id: string, label: string, control: React.ReactNode) => (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, minWidth: 0 }}>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      {control}
    </div>
  )
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <p style={{ margin: 0, fontSize: 14, color: C.muted, lineHeight: 1.5 }}>{t(`scenarios.help_${rule.type}`)}</p>
      {isDemand && (
        <>
          {field('m-mult', t('scenarios.field_multiplier'), (
            <Input id="m-mult" type="number" inputMode="decimal" step="any" min="0.01" max="10"
              value={rule.multiplier ?? ''} onChange={e => set({ multiplier: Number(e.target.value) })}
              tone="bg" style={TOUCH_FIELD} />
          ))}
          {field('m-sku', t('scenarios.field_sku'), (
            <ScopeField id="m-sku" kind="sku" touch value={rule.sku ?? ''}
              onChange={v => set({ sku: v, category: '' })} />
          ))}
          {field('m-cat', t('scenarios.field_category'), (
            <ScopeField id="m-cat" kind="category" touch value={rule.category ?? ''}
              onChange={v => set({ category: v, sku: '' })} />
          ))}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 10 }}>
            {field('m-from', t('scenarios.field_date_from'), (
              <Input id="m-from" type="date" value={rule.date_from ?? ''}
                onChange={e => set({ date_from: e.target.value })} tone="bg" style={TOUCH_FIELD} />
            ))}
            {field('m-to', t('scenarios.field_date_to'), (
              <Input id="m-to" type="date" value={rule.date_to ?? ''}
                onChange={e => set({ date_to: e.target.value })} tone="bg" style={TOUCH_FIELD} />
            ))}
          </div>
          <p style={{ margin: 0, fontSize: 13, color: C.dim }}>{t('scenarios.scope_hint')}</p>
        </>
      )}
      {rule.type === 'supplier_delay' && (
        <>
          {field('m-days', t('scenarios.field_extra_days'), (
            <Input id="m-days" type="number" inputMode="numeric" min="0" max="365" step="1"
              value={rule.extra_days ?? ''} onChange={e => set({ extra_days: Number(e.target.value) })}
              tone="bg" style={TOUCH_FIELD} />
          ))}
          {field('m-sup', t('scenarios.field_supplier'), (
            <ScopeField id="m-sup" kind="supplier" touch value={rule.supplier ?? ''}
              onChange={v => set({ supplier: v })} />
          ))}
        </>
      )}
      {rule.type === 'safety_stock' && field('m-sl', t('scenarios.field_service_level'), (
        <Select id="m-sl" value={String(rule.service_level ?? 0.95)}
          onChange={e => set({ service_level: Number(e.target.value) })} tone="bg" style={TOUCH_FIELD}>
          {[0.90, 0.95, 0.97, 0.99].map(level => (
            <option key={level} value={level}>{Math.round(level * 100)}%</option>
          ))}
        </Select>
      ))}
    </div>
  )
}

interface RuleSheetState {
  /** Index in `rules` being edited; null while adding a new one. */
  index: number | null
  step: 1 | 2
  draft: ScenarioRule
}

function ScenariosMobile({
  sessionId, onSession, sessions, canEdit, rules, onRules, result, running, error, onSimulate,
  saved, name, onName, saving, onSave, onLoad, onRemove,
}: {
  sessionId: string
  onSession: (id: string) => void
  sessions: { id: string; name: string }[]
  canEdit: boolean
  rules: ScenarioRule[]
  onRules: (r: ScenarioRule[]) => void
  result: ScenarioRunResult | null
  running: boolean
  error: unknown
  onSimulate: () => Promise<void>
  saved: Scenario[]
  name: string
  onName: (v: string) => void
  saving: boolean
  onSave: () => Promise<boolean>
  onLoad: (s: Scenario) => Promise<void>
  onRemove: (s: Scenario) => void
}) {
  const { t } = useLanguage()
  const [sheet,     setSheet]     = useState<RuleSheetState | null>(null)
  const [saveOpen,  setSaveOpen]  = useState(false)
  const [savedPick, setSavedPick] = useState<Scenario | null>(null)
  const [change,    setChange]    = useState<ScenarioChangeRow | null>(null)
  const resultsRef = useRef<HTMLDivElement>(null)

  // A simulation answers below the fold; bring it into view when it lands,
  // the way a native screen scrolls to what just changed.
  const showResults = () => {
    window.setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60)
  }
  const simulate = async () => { await onSimulate(); showResults() }
  const load = async (s: Scenario) => { setSavedPick(null); await onLoad(s); showResults() }

  const commitRule = () => {
    if (!sheet) return
    onRules(sheet.index === null
      ? [...rules, sheet.draft]
      : rules.map((r, j) => (j === sheet.index ? sheet.draft : r)))
    setSheet(null)
  }
  const removeRule = () => {
    if (sheet?.index == null) return
    onRules(rules.filter((_, j) => j !== sheet.index))
    setSheet(null)
  }

  const metricRows: { labelKey: string; key: keyof ScenarioRunResult['delta']; money?: boolean }[] = [
    { labelKey: 'scenarios.metric_units',      key: 'total_units_to_order' },
    { labelKey: 'scenarios.metric_value',      key: 'estimated_purchase_value', money: true },
    { labelKey: 'scenarios.metric_skus',       key: 'skus_to_order' },
    { labelKey: 'scenarios.metric_order_now',  key: 'order_now' },
    { labelKey: 'scenarios.metric_order_soon', key: 'order_soon' },
    { labelKey: 'scenarios.metric_overstock',  key: 'overstock' },
  ]

  const detailLine = (label: string, value: React.ReactNode, color?: string) => (
    <div style={{
      display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12,
      padding: '11px 0', borderBottom: `1px solid ${C.border}`, fontSize: 14,
    }}>
      <span style={{ color: C.dim }}>{label}</span>
      <span style={{ color: color ?? C.text, fontWeight: 600, textAlign: 'right', minWidth: 0 }}>{value}</span>
    </div>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18, minWidth: 0 }}>
      <div>
        <p style={{ fontSize: 13.5, color: C.dim, margin: 0, lineHeight: 1.5 }}>{t('scenarios.subtitle')}</p>
        <ScreenExplainer screen="scenarios" />
      </div>

      <div data-tour="sc.session" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        <FieldLabel htmlFor="scenario-session-m">{t('scenarios.session_label')}</FieldLabel>
        <Select id="scenario-session-m" value={sessionId} onChange={e => onSession(e.target.value)} tone="bg" style={TOUCH_FIELD}>
          {sessions.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
        </Select>
      </div>

      {/* Rules */}
      <MobileSection title={t('scenarios.builder_title')}>
        <div data-tour="sc.builder" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          {rules.length === 0 ? (
            <p style={{ fontSize: 14, color: C.dim, margin: 0 }}>{t('scenarios.builder_empty')}</p>
          ) : (
            <MobileList ariaLabel={t('scenarios.builder_title')}>
              {rules.map((rule, i) => (
                <MobileCard
                  key={i}
                  title={t(`scenarios.type_${rule.type}`)}
                  subtitle={ruleSummary(rule, t)}
                  onClick={() => setSheet({ index: i, step: 2, draft: rule })}
                />
              ))}
            </MobileList>
          )}
          <button
            data-tour="sc.add_rule"
            className="mobile-btn mobile-btn-secondary"
            style={{ flex: 'none', width: '100%' }}
            onClick={() => setSheet({ index: null, step: 1, draft: blankRule('demand_multiplier') })}
          >
            <Plus size={16} aria-hidden="true" /> {t('scenarios.add_rule')}
          </button>
        </div>
      </MobileSection>

      {/* Results */}
      <div ref={resultsRef} style={{ scrollMarginTop: 12, display: 'flex', flexDirection: 'column', gap: 18 }}>
        {error ? (
          <ErrorState error={error} onRetry={simulate} />
        ) : running && !result ? (
          <LoadingState label={t('scenarios.running')} />
        ) : !result ? (
          <EmptyState icon={<FlaskConical size={22} />} title={t('scenarios.compare_title')} body={t('scenarios.builder_empty')} compact />
        ) : (
          <>
            <Reading result={result} />
            <WithoutStockNotice result={result} />

            <MobileSection
              title={t('scenarios.compare_title')}
              description={t('scenarios.series_adjusted', { n: result.applied.series_adjusted })}
            >
              <div data-tour="sc.compare">
                <MobileList ariaLabel={t('scenarios.compare_title')}>
                  {metricRows.map(({ labelKey, key, money }) => {
                    const base = result.base[key], scenario = result.scenario[key], delta = result.delta[key]
                    const f = (n: number) => (money ? fmtMoney(n) : fmtNum(n))
                    return (
                      <MobileCard
                        key={key}
                        title={t(labelKey)}
                        subtitle={`${t('scenarios.col_base')} ${f(base)} → ${f(scenario)}`}
                        value={<span style={{ color: deltaColor(delta) }}>{fmtDelta(delta, money)}</span>}
                        valueCaption={t('scenarios.col_delta')}
                      />
                    )
                  })}
                </MobileList>
              </div>
            </MobileSection>

            {(result.series?.length ?? 0) > 0 && (
              <MobileSection title={t('scenarios.series_title')} description={t('scenarios.series_sub')}>
                <ScenarioDemandChart series={result.series ?? []} />
              </MobileSection>
            )}
            <MobileSection title={t('scenarios.changes_title')}>
              <div data-tour="sc.changes">
                {result.changes.length === 0 ? (
                  <p style={{ fontSize: 14, color: C.dim, margin: 0 }}>{t('scenarios.changes_empty')}</p>
                ) : (
                  <MobileList ariaLabel={t('scenarios.changes_title')}>
                    {result.changes.map(row => (
                      <MobileCard
                        key={row.sku}
                        title={row.display_name || row.sku}
                        subtitle={`${row.display_name ? `${row.sku} · ` : ''}${fmtNum(row.base_qty)} → ${fmtNum(row.scenario_qty)}`}
                        status={{ label: t(SIGNAL_STYLES[(row.scenario_signal ?? 'SIN_DATOS') as InventorySignal]?.labelKey ?? 'inventory.signal_sin_datos'), tone: signalTone(row.scenario_signal) }}
                        value={<span style={{ color: deltaColor(row.delta_qty) }}>{fmtDelta(row.delta_qty)}</span>}
                        onClick={() => setChange(row)}
                      />
                    ))}
                  </MobileList>
                )}
              </div>
            </MobileSection>
          </>
        )}
      </div>

      {/* Saved */}
      <MobileSection title={t('scenarios.saved_list_title')}>
        <div data-tour="sc.saved">
          {saved.length === 0 ? (
            <p style={{ fontSize: 14, color: C.dim, margin: 0 }}>{t('scenarios.saved_list_empty')}</p>
          ) : (
            <MobileList ariaLabel={t('scenarios.saved_list_title')}>
              {saved.map(s => (
                <MobileCard
                  key={s.id}
                  title={s.name}
                  subtitle={t('scenarios.rules_count', { n: s.rules.length })}
                  onClick={() => setSavedPick(s)}
                />
              ))}
            </MobileList>
          )}
        </div>
      </MobileSection>

      <StickyActionBar>
        {canEdit && (
          <button
            data-tour="sc.save"
            className="mobile-btn mobile-btn-secondary"
            style={{ flex: '0 0 auto' }}
            onClick={() => setSaveOpen(true)}
            disabled={!rules.length}
          >
            <Save size={16} aria-hidden="true" /> {t('scenarios.save')}
          </button>
        )}
        <button
          data-tour="sc.run"
          className="mobile-btn mobile-btn-primary"
          onClick={simulate}
          disabled={running || !sessionId}
        >
          <Play size={16} aria-hidden="true" />
          {running ? t('scenarios.running') : result ? t('scenarios.rerun') : t('scenarios.run')}
        </button>
      </StickyActionBar>

      {/* Rule sheet: step 1 picks what to test, step 2 sets its values. */}
      <BottomSheet
        open={!!sheet}
        onClose={() => setSheet(null)}
        title={sheet?.step === 1 ? t('scenarios.mobile_pick_type') : sheet ? t(`scenarios.type_${sheet.draft.type}`) : ''}
        footer={sheet?.step === 2 ? (
          <div style={{ display: 'flex', gap: 8, width: '100%' }}>
            {sheet.index === null ? (
              <button className="mobile-btn mobile-btn-secondary" style={{ flex: '0 0 auto' }}
                      onClick={() => setSheet({ ...sheet, step: 1 })}>
                <ChevronLeft size={16} aria-hidden="true" /> {t('mobile.back')}
              </button>
            ) : (
              <button className="mobile-btn mobile-btn-secondary" style={{ flex: '0 0 auto', color: 'var(--signal-order-now-fg)' }}
                      onClick={removeRule}>
                <Trash2 size={16} aria-hidden="true" /> {t('scenarios.remove_rule')}
              </button>
            )}
            <button className="mobile-btn mobile-btn-primary" onClick={commitRule}>
              {sheet.index === null ? t('scenarios.add_rule') : t('scenarios.mobile_done')}
            </button>
          </div>
        ) : undefined}
      >
        {sheet && (
          <div style={{ paddingBottom: 8 }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: C.dim, letterSpacing: '0.04em', textTransform: 'uppercase', marginBottom: 10 }}>
              {t('scenarios.mobile_step', { n: sheet.step })}
            </div>
            {sheet.step === 1 ? (
              <MobileList ariaLabel={t('scenarios.rule_type')}>
                {RULE_TYPES.map(type => (
                  <MobileCard
                    key={type}
                    title={t(`scenarios.type_${type}`)}
                    subtitle={t(`scenarios.help_${type}`)}
                    selected={sheet.draft.type === type}
                    onClick={() => setSheet({
                      ...sheet, step: 2,
                      draft: sheet.draft.type === type ? sheet.draft : blankRule(type),
                    })}
                  />
                ))}
              </MobileList>
            ) : (
              <>
                <RuleFieldsMobile rule={sheet.draft} onChange={draft => setSheet({ ...sheet, draft })} />
                {sheet.index !== null && (
                  <button
                    onClick={() => setSheet({ ...sheet, step: 1 })}
                    style={{
                      all: 'unset', cursor: 'pointer', marginTop: 12, minHeight: 44,
                      display: 'flex', alignItems: 'center', fontSize: 14, fontWeight: 600, color: C.accent,
                    }}
                  >
                    {t('scenarios.mobile_change_type')}
                  </button>
                )}
              </>
            )}
          </div>
        )}
      </BottomSheet>

      {/* Save */}
      <BottomSheet
        open={saveOpen}
        onClose={() => setSaveOpen(false)}
        title={t('scenarios.save_title')}
        footer={
          <button
            className="mobile-btn mobile-btn-primary"
            style={{ width: '100%' }}
            disabled={saving || !rules.length}
            onClick={async () => { if (await onSave()) setSaveOpen(false) }}
          >
            <Save size={16} aria-hidden="true" /> {saving ? t('scenarios.saving') : t('scenarios.save')}
          </button>
        }
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, paddingBottom: 8 }}>
          <Input
            value={name}
            onChange={e => onName(e.target.value)}
            placeholder={t('scenarios.save_name_placeholder')}
            aria-label={t('scenarios.save_title')}
            enterKeyHint="done"
            tone="bg"
            style={TOUCH_FIELD}
          />
          <p style={{ margin: 0, fontSize: 13, color: C.dim }}>{t('scenarios.rules_count', { n: rules.length })}</p>
        </div>
      </BottomSheet>

      {/* A saved scenario: load it or delete it. */}
      <BottomSheet
        open={!!savedPick}
        onClose={() => setSavedPick(null)}
        title={savedPick?.name ?? ''}
        footer={savedPick ? (
          <div style={{ display: 'flex', gap: 8, width: '100%' }}>
            {canEdit && (
              <button className="mobile-btn mobile-btn-secondary" style={{ flex: '0 0 auto', color: 'var(--signal-order-now-fg)' }}
                      onClick={() => { const s = savedPick; setSavedPick(null); onRemove(s) }}>
                <Trash2 size={16} aria-hidden="true" /> {t('scenarios.delete')}
              </button>
            )}
            <button className="mobile-btn mobile-btn-primary" onClick={() => load(savedPick)}>
              <Play size={16} aria-hidden="true" /> {t('scenarios.load')}
            </button>
          </div>
        ) : undefined}
      >
        {savedPick && (
          <MobileList ariaLabel={t('scenarios.builder_title')}>
            {savedPick.rules.map((rule, i) => (
              <MobileCard key={i} title={t(`scenarios.type_${rule.type}`)} subtitle={ruleSummary(rule, t)} />
            ))}
          </MobileList>
        )}
      </BottomSheet>

      {/* One product's full before/after row. */}
      <BottomSheet open={!!change} onClose={() => setChange(null)} title={change ? (change.display_name || change.sku) : ''}>
        {change && (
          <div style={{ paddingBottom: 8 }}>
            {change.display_name && detailLine(t('scenarios.col_sku'), change.sku)}
            {detailLine(t('scenarios.col_signal'), (
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                <SignalBadge signal={change.base_signal} />
                <span style={{ color: C.dim }}>→</span>
                <SignalBadge signal={change.scenario_signal} />
              </span>
            ))}
            {detailLine(t('scenarios.col_qty'), `${fmtNum(change.base_qty)} → ${fmtNum(change.scenario_qty)}`)}
            {detailLine(t('scenarios.col_delta'), fmtDelta(change.delta_qty), deltaColor(change.delta_qty))}
            {detailLine(result ? demandLabel(result, t) : t('scenarios.col_demand', { unit: coverageUnitLabel(undefined, 1, t) }), `${fmtDemand(change.base_daily_demand)} → ${fmtDemand(change.scenario_daily_demand)}`)}
            {detailLine(t('scenarios.col_lead_time'), `${change.base_lead_time_days ?? '—'} → ${change.scenario_lead_time_days ?? '—'}`)}
          </div>
        )}
      </BottomSheet>
    </div>
  )
}
