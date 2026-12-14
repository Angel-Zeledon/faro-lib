// Renders the recommendation explanation the backend now ships as a stable code
// plus parameters (`explanation_code` / `explanation_params`) into the user's
// language.
//
// It used to arrive as a hardcoded Spanish sentence assembled in
// `backend/inventory/service.py`, which broke CLAUDE.md twice over: Spanish
// string literals in backend logic, and copy that could only be changed with a
// backend deploy. The backend still owns the REASONING (which clause applies to
// which provenance); this module owns the wording.
//
// The clause that matters: when the lead time's source is 'default', the
// sentence must say we assumed it — not that the user configured it.

import type { RuleScope, ValueSource } from './inventoryDefaults'

type Translate = (key: string, params?: Record<string, unknown>) => string

export interface ExplanationParams {
  current_stock?: number
  daily_demand?: number
  /** null means coverage runs past the forecast horizon — a real state, not a
   *  missing value, and it has its own clause. */
  coverage_days?: number | null
  lead_time_days?: number
  lead_time_source?: ValueSource
  lead_time_rule_scope?: RuleScope | null
  reorder_point?: number
  /** How often the buyer orders from this supplier, in days. 0 or absent
   *  (older payloads) and the sentence says nothing about it. */
  review_period_days?: number
  /** Where the cadence came from: `user` (declared), `learned` (the buyer's
   *  own orders) or `default` (assumed weekly — the sentence says so). */
  review_period_source?: string
  /** lead time + review period: how long the order actually has to last,
   *  which is what the reorder point is built from once a cadence exists. */
  protection_interval_days?: number
  /** Units on the shelf that expire before they can sell (FEFO). Present only
   *  when some do: the sentence then says "of which N expire before they
   *  sell", and `coverage_days` is what the rest (`usable_stock`) lasts. */
  expiring_before_sale?: number
  usable_stock?: number
  /** The shelf alone would order, but `incoming_due` units land within the
   *  protection interval and bring the position to OK: the sentence ends by
   *  naming them instead of a bare full stop. */
  covered_by_incoming?: boolean
  incoming_due?: number
  signal?: string
}

/** Day count that agrees in number, via the i18n catalog (es: "1 día" / "N días"). */
function days(t: Translate, n: number): string {
  const rounded = Math.round(n)
  return rounded === 1
    ? t('explain.day_one')
    : t('explain.day_many', { n: rounded.toLocaleString() })
}

/** The clause describing where the lead time came from. One key per provenance
 *  value, so the five cases can be worded independently — 'default' in
 *  particular is an admission, not a variant of "configured". */
function leadClause(t: Translate, p: ExplanationParams): string {
  const source: ValueSource = p.lead_time_source || 'default'
  const d = days(t, p.lead_time_days ?? 0)
  if (source === 'supplier_rule') {
    // State the precedence explicitly: the buyer must be able to tell why this
    // SKU got this number (the lesson carried over from the event multipliers).
    const scope = t(`explain.scope_${p.lead_time_rule_scope || 'supplier'}`)
    return t('explain.lead_supplier_rule', { days: d, scope })
  }
  return t(`explain.lead_${source}`, { days: d })
}

/**
 * The full sentence. `code` is the backend's `explanation_code`; `fallback` is
 * its English `explanation` text, used only when the catalog has no mapping
 * (an older/newer backend shipping a code this build does not know).
 */
export function renderExplanation(
  t: Translate,
  code: string | null | undefined,
  params: ExplanationParams | null | undefined,
  fallback?: string | null,
): string {
  if (!code || !params) return fallback || ''

  // `t` returns the raw key when the catalog has no entry. Rendering
  // "explain.base" at the user is worse than rendering the backend's English
  // sentence, so probe one key and bail out to the fallback if the copy block
  // is not in this build's catalog yet.
  if (t('explain.base') === 'explain.base') return fallback || ''

  if (code === 'inventory_explain_no_demand') {
    return t('explain.no_demand', {
      stock: (params.current_stock ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 }),
    })
  }

  // Two codes, one sentence. The backend emits `_review` only when the
  // supplier has a declared order cadence, because then the order has to
  // cover until the NEXT one arrives, not just until this one does — and a
  // reorder point that grew for that reason has to say so, or the number
  // changes with no explanation.
  const REORDER_CODES = ['inventory_explain_reorder', 'inventory_explain_reorder_review']
  if (!REORDER_CODES.includes(code)) return fallback || ''

  const coverage = params.coverage_days != null
    ? t('explain.coverage_lasts', { days: days(t, params.coverage_days) })
    : t('explain.coverage_beyond_horizon')

  const expiring = params.expiring_before_sale ?? 0
  const base = t(expiring > 0 ? 'explain.base_expiring' : 'explain.base', {
    stock: (params.current_stock ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 }),
    expiring: expiring.toLocaleString(undefined, { maximumFractionDigits: 0 }),
    demand: (params.daily_demand ?? 0).toLocaleString(undefined, {
      minimumFractionDigits: 1, maximumFractionDigits: 1,
    }),
    coverage,
    lead: leadClause(t, params),
    reorder: (params.reorder_point ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 }),
  })

  // Where the cadence came from: declared on the supplier, learned from the
  // buyer's own orders, or assumed (weekly) — an assumption must read as one.
  const cadenceKey = params.review_period_source === 'default'
    ? 'explain.review_period_assumed'
    : params.review_period_source === 'learned'
      ? 'explain.review_period_learned'
      : 'explain.review_period'
  const cadence = (params.review_period_days ?? 0) > 0
    ? t(cadenceKey, {
        review: days(t, params.review_period_days as number),
        protection: days(t, params.protection_interval_days as number),
      })
    : ''

  if (params.signal === 'PEDIR_YA') return base + cadence + t('explain.suffix_order_now')
  if (params.signal === 'PEDIR_PRONTO') return base + cadence + t('explain.suffix_order_soon')
  if (params.covered_by_incoming && (params.incoming_due ?? 0) > 0) {
    return base + t('explain.suffix_covered_by_incoming', {
      incoming: (params.incoming_due as number).toLocaleString(undefined, { maximumFractionDigits: 0 }),
    })
  }
  return base + t('explain.suffix_end')
}
