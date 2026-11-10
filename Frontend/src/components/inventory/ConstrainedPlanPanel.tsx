'use client'
/**
 * The constrained purchase plan: the Panel's recommendations fitted, in one
 * optimisation, to the purchase budget, MOQs, case packs, price breaks,
 * supplier minimum orders, containers and joint replenishment
 * (`GET /inventory/purchase-plan`).
 *
 * Everything shown is computed by the server, including which constraint bound
 * and what it cost. The panel changes nothing on its own: the plan is solved on
 * demand (the solve is gated and can answer "busy"), and "use in the cart" is
 * an explicit buyer action that sets the quantities of the lines already in the
 * cart — the Panel's recommended quantity on each card stays as it was.
 */
import { useState } from 'react'
import { Boxes, ChevronDown, ChevronRight, AlertTriangle } from 'lucide-react'
import { getPurchasePlan } from '@/lib/api'
import type { PurchasePlanBinding, PurchasePlanLine, PurchasePlanReason, PurchasePlanResponse } from '@/lib/types'
import { useErrorDetail } from '@/components/ui/States'
import { useLanguage } from '@/contexts/LanguageContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { formatMoney } from '@/lib/currency'
import { fmtNum } from '@/lib/numberLocale'

const C = { border: 'var(--border)', text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)', amber: '#B7791F' }

export default function ConstrainedPlanPanel({ sessionId, cartSkus, canApply, onApply }: {
  sessionId?: string | null
  /** SKUs currently in the cart: only those can take a planned quantity. */
  cartSkus: Set<string>
  canApply: boolean
  /** Sets each line's quantity in the cart (the buyer's explicit action). */
  onApply: (lines: { sku: string; qty: number }[]) => void
}) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const narrow = useIsNarrow()
  const [plan, setPlan] = useState<PurchasePlanResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState(true)
  const [applied, setApplied] = useState<{ updated: number; missing: number } | null>(null)

  const money = (n: number | null | undefined) => formatMoney(n)
  const num = (n: number | null | undefined) => (n == null ? '—' : fmtNum(n))

  const reasonLabel: Record<PurchasePlanReason, () => string> = {
    moq: () => t('plan.reason_moq'),
    case_pack: () => t('plan.reason_case_pack'),
    price_break: () => t('plan.reason_price_break'),
    supplier_minimum: () => t('plan.reason_supplier_minimum'),
    container_fill: () => t('plan.reason_container_fill'),
    joint_replenishment: () => t('plan.reason_joint_replenishment'),
    budget: () => t('plan.reason_budget'),
    cost_unknown: () => t('plan.reason_cost_unknown'),
    uncovered: () => t('plan.reason_uncovered'),
  }

  function bindingSentence(b: PurchasePlanBinding): string {
    const p = { products: b.products, units: num(b.units), value: money(b.value) }
    switch (b.constraint) {
      case 'budget':
        return t('plan.binding_budget', {
          ya: b.stays?.PEDIR_YA ?? 0, pronto: b.stays?.PEDIR_PRONTO ?? 0, ...p })
      case 'supplier_minimum': return t('plan.binding_supplier_minimum', p)
      case 'container':
        return t('plan.binding_container', {
          count: (b.suppliers ?? []).reduce((s, x) => s + (x.containers ?? 0), 0),
          cost: money((b.suppliers ?? []).reduce((s, x) => s + (x.shipment_cost ?? 0), 0)),
        })
      case 'moq': return t('plan.binding_moq', p)
      case 'case_pack': return t('plan.binding_case_pack', p)
      case 'price_break': return t('plan.binding_price_break', { saving: money(b.saving ?? 0) })
      case 'joint_replenishment':
        return t('plan.binding_joint', {
          products: b.products, shipments: b.shipments_saved ?? 0, saved: money(b.shipment_cost_saved ?? 0) })
      case 'container_fill': return t('plan.binding_container_fill', p)
    }
  }

  function warningSentence(w: { code: string; params: Record<string, unknown> }): string {
    switch (w.code) {
      case 'cost_unknown_in_budget': return t('plan.warn_cost_unknown_in_budget', { count: Number(w.params.count ?? 0) })
      case 'supplier_minimum_value_unpriced': return t('plan.warn_minimum_unpriced', { supplier: String(w.params.supplier ?? '') })
      case 'container_missing_size': return t('plan.warn_container_missing_size', { supplier: String(w.params.supplier ?? ''), count: Number(w.params.count ?? 0) })
      case 'budget_currency_not_applied': return t('plan.warn_budget_currency', { currency: String(w.params.currency ?? '') })
      case 'budget_cost_center_not_applied': return t('plan.warn_budget_cost_center')
      case 'constraints_not_applied': return t('plan.unsolved')
      default: return w.code
    }
  }

  async function compute() {
    if (!sessionId) return
    setBusy(true); setError(null); setApplied(null)
    try {
      setPlan(await getPurchasePlan(sessionId))
      setOpen(true)
    } catch (e) {
      setError(errorDetail(e))
    } finally { setBusy(false) }
  }

  function apply() {
    if (!plan) return
    const lines = plan.lines.filter(l => l.kind === 'need' || l.planned_qty > 0)
    const inCart = lines.filter(l => cartSkus.has(l.sku) && l.planned_qty > 0)
    onApply(inCart.map(l => ({ sku: l.sku, qty: l.planned_qty })))
    setApplied({ updated: inCart.length, missing: lines.filter(l => l.planned_qty > 0 && !cartSkus.has(l.sku)).length })
  }

  const shown: PurchasePlanLine[] = plan
    ? plan.lines.filter(l => l.planned_qty > 0 || l.uncovered_qty > 0 || l.reasons.length > 0)
    : []

  const btn: React.CSSProperties = {
    all: 'unset', cursor: busy ? 'default' : 'pointer', boxSizing: 'border-box', display: 'inline-flex',
    alignItems: 'center', gap: 5, padding: narrow ? '0 14px' : '5px 12px', minHeight: narrow ? 44 : undefined,
    borderRadius: narrow ? 10 : 7, fontSize: narrow ? 14 : 12, fontWeight: 600, opacity: busy ? 0.5 : 1,
    border: `1px solid ${C.border}`, color: C.text,
  }
  const cell: React.CSSProperties = { padding: '6px 8px', borderBottom: `1px solid ${C.border}`, fontSize: 12.5, verticalAlign: 'top' }

  return (
    <section aria-label={t('plan.title')} data-tour="hoy.constrained_plan" style={{
      border: `1px solid ${C.border}`, borderRadius: 12, padding: narrow ? 14 : '12px 16px', marginBottom: 16, minWidth: 0,
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Boxes size={15} aria-hidden="true" style={{ color: C.muted }} />
        <h2 style={{ margin: 0, fontSize: 14, fontWeight: 700, color: C.text, flex: 1 }}>{t('plan.title')}</h2>
        {plan && (
          <button type="button" style={{ ...btn, border: 'none', padding: 4 }} onClick={() => setOpen(o => !o)}
                  aria-expanded={open} aria-label={t('plan.toggle')}>
            {open ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
          </button>
        )}
        <button type="button" style={btn} onClick={compute} disabled={busy || !sessionId}>
          {busy ? t('plan.computing') : plan ? t('plan.recompute') : t('plan.compute')}
        </button>
      </div>
      <p style={{ margin: '6px 0 0', fontSize: 12, color: C.dim, lineHeight: 1.5 }}>{t('plan.subtitle')}</p>
      {error && <p role="alert" style={{ margin: '8px 0 0', fontSize: 12.5, color: C.amber }}>{error}</p>}

      {plan && open && (
        <div style={{ marginTop: 10 }}>
          {plan.warnings.length > 0 && (
            <ul style={{ margin: '0 0 8px', padding: 0, listStyle: 'none' }}>
              {plan.warnings.map((w, i) => (
                <li key={i} style={{ fontSize: 12.5, color: C.amber, display: 'flex', gap: 6, alignItems: 'flex-start' }}>
                  <AlertTriangle size={13} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />{warningSentence(w)}
                </li>
              ))}
            </ul>
          )}
          {shown.length === 0 ? (
            // "Nothing to order" is only true when every product could be
            // judged. A product with no stock on record is not "fine", it is
            // unknown — the same panel used to tell a company with no stock at
            // all that there was nothing to buy.
            <p style={{ margin: 0, fontSize: 12.5, color: C.muted }}>
              {(plan.summary.products_without_stock ?? 0) > 0
                ? t('plan.nothing_unknown', { n: plan.summary.products_without_stock ?? 0,
                                              total: plan.summary.products ?? 0 })
                : t('plan.nothing')}
            </p>
          ) : (
            <>
              {plan.binding.length > 0 && (
                <ul style={{ margin: '0 0 10px', paddingLeft: 18, fontSize: 12.5, color: C.text, lineHeight: 1.6 }}>
                  {plan.binding.map(b => <li key={b.constraint}>{bindingSentence(b)}</li>)}
                </ul>
              )}
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 520 }}>
                  <thead>
                    <tr style={{ textAlign: 'left', color: C.muted, fontSize: 11.5 }}>
                      <th style={cell}>{t('plan.col_product')}</th>
                      <th style={cell}>{t('plan.col_supplier')}</th>
                      <th style={{ ...cell, textAlign: 'right' }}>{t('plan.col_panel')}</th>
                      <th style={{ ...cell, textAlign: 'right' }}>{t('plan.col_plan')}</th>
                      <th style={{ ...cell, textAlign: 'right' }}>{t('plan.col_value')}</th>
                      <th style={cell}>{t('plan.col_why')}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {shown.map(l => (
                      <tr key={l.key}>
                        <td style={cell}>
                          <div style={{ fontWeight: 600 }}>{l.display_name || l.sku}</div>
                          <div style={{ fontSize: 11, color: C.dim, fontFamily: 'monospace' }}>{l.sku}</div>
                        </td>
                        <td style={cell}>{l.supplier ?? '—'}</td>
                        <td style={{ ...cell, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                          {l.kind === 'soon' ? '—' : num(l.recommended_qty)}
                        </td>
                        <td style={{ ...cell, textAlign: 'right', fontVariantNumeric: 'tabular-nums', fontWeight: 600 }}>
                          {num(l.planned_qty)}
                        </td>
                        <td style={{ ...cell, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                          {l.value == null ? '—' : money(l.value)}
                        </td>
                        <td style={{ ...cell, color: C.muted }}>
                          {l.kind === 'soon' && l.early_days != null && (
                            <div>{t('plan.soon_tag', { days: fmtNum(l.early_days) })}</div>
                          )}
                          {l.uncovered_qty > 0 && (
                            <div style={{ color: C.amber }}>{t('plan.uncovered', { units: num(l.uncovered_qty) })}</div>
                          )}
                          {l.reasons.filter(r => r !== 'budget' || l.uncovered_qty <= 0).map(r => reasonLabel[r]?.() ?? r).join(' · ')}
                          {l.reasons.includes('budget') && l.uncovered_qty > 0 && <span> · {reasonLabel.budget()}</span>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', marginTop: 10 }}>
                <span style={{ fontSize: 12.5, color: C.text, flex: 1 }}>
                  {t('plan.total', { value: money(plan.summary.value) })}
                </span>
                {canApply && plan.status === 'optimal' && (
                  <button type="button" style={{ ...btn, background: 'var(--accent)', borderColor: 'var(--accent)', color: '#fff' }}
                          onClick={apply}>
                    {t('plan.apply')}
                  </button>
                )}
              </div>
              {applied && (
                <p role="status" style={{ margin: '6px 0 0', fontSize: 12, color: C.muted }}>
                  {t('plan.applied', { updated: applied.updated })}
                  {applied.missing > 0 && ` ${t('plan.applied_missing', { count: applied.missing })}`}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </section>
  )
}
