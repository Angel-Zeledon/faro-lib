'use client'
/**
 * Planned promotions (tab "Promociones" of "Eventos y temporadas").
 *
 * A person plans a promotion; the server learns what it will do to demand from
 * the company's own past promotions and lifts the purchase recommendation for
 * those days. This panel only presents it: it never re-derives an uplift, it
 * renders what the promotion row carries (the learned figure, how many past
 * promotions stand behind it, or "as you typed" when there is no history) and,
 * once the dates have passed, the planned-vs-actual comparison.
 */
import { useCallback, useEffect, useState } from 'react'
import { Megaphone, Plus, RefreshCw, Trash2 } from 'lucide-react'
import {
  createPromotion, deletePromotion, evaluatePromotion, getPromotionSiblingEffects, listPromotions,
  listWarehouses, refreshPromotionUplift, updatePromotion,
} from '@/lib/api'
import type {
  Promotion, PromotionInput, PromotionMechanic, PromotionSiblingEffect, PromotionSiblingEffects, Warehouse,
} from '@/lib/types'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useLanguage } from '@/contexts/LanguageContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { getUser } from '@/lib/auth'
import { errorOr } from '@/lib/userFacingError'
import { localeFor } from '@/lib/numberLocale'

const C = {
  card: 'var(--surface-2)', border: 'var(--border)', text: 'var(--text)',
  muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)',
  amber: '#b0802f', green: '#3f9170', red: '#c0564d',
}

const MECHANICS: PromotionMechanic[] = ['discount_pct', 'price', 'two_for_one', 'display']
const today = () => new Date().toLocaleDateString('en-CA')   // the buyer's own calendar day

type Phase = 'paused' | 'planned' | 'active' | 'finished' | 'measured'

function phaseOf(p: Promotion): Phase {
  if (p.evaluated_at) return 'measured'
  if (!p.active) return 'paused'
  const t = today()
  if (p.end_date < t) return 'finished'
  return p.start_date > t ? 'planned' : 'active'
}

const x = (n: number) => `x${n.toFixed(2)}`

// Why a promoted SKU has nothing to report about its siblings (codes from the engine).
const SIB_REASON: Record<string, string> = {
  no_history: 'promotions.siblings_reason_no_history',
  fewer_than_two_promotions: 'promotions.siblings_reason_fewer_than_two_promotions',
  not_analysed: 'promotions.siblings_reason_not_analysed',
  no_siblings: 'promotions.siblings_reason_no_siblings',
  no_comparable_windows: 'promotions.siblings_reason_no_comparable_windows',
  no_consistent_effect: 'promotions.siblings_reason_no_consistent_effect',
}
// Why the history could not be read at all.
const SIB_UNAVAILABLE: Record<string, string> = {
  no_session: 'promotions.reason_no_session',
  no_dataset: 'promotions.reason_no_dataset',
  columns_missing: 'promotions.reason_columns_missing',
  unreadable: 'promotions.reason_unreadable',
  no_rows: 'promotions.reason_no_rows',
  no_skus_in_scope: 'promotions.siblings_reason_no_skus_in_scope',
}
const SIB_REL: Record<PromotionSiblingEffect['relation'], string> = {
  category: 'promotions.siblings_rel_category',
  supplier: 'promotions.siblings_rel_supplier',
  'category+supplier': 'promotions.siblings_rel_both',
}
// Focal SKUs shown one by one; the rest are counted.
const SIB_MAX_FOCAL = 5
const SIB_MAX_WINDOWS = 6

/**
 * Cannibalisation / halo evidence: what past promotions of these SKUs did to
 * the other products of their category or supplier. Advisory only — the server
 * never applies it to demand. Never silent: no evidence is said as such.
 */
function SiblingEffectsNote({ data, fmtDate }: {
  data: PromotionSiblingEffects
  fmtDate: (d: string) => string
}) {
  const { t } = useLanguage()
  const box: React.CSSProperties = { fontSize: 11.5, color: C.muted, display: 'flex', flexDirection: 'column', gap: 3 }
  if (data.status === 'unavailable') {
    const why = data.reason && SIB_UNAVAILABLE[data.reason] ? ` ${t(SIB_UNAVAILABLE[data.reason])}` : ''
    return (
      <div style={box} data-tour="inv.promo_siblings">
        <strong style={{ color: C.text }}>{t('promotions.siblings_title')}</strong>
        <span>{t('promotions.siblings_unavailable')}{why}</span>
      </div>
    )
  }
  const withEffects = data.focal.filter(f => f.status === 'effects')
  const without = data.focal.filter(f => f.status !== 'effects')
  // Promoted SKUs with no evidence that are not listed one by one (many of
  // them, or beyond the rows the server returns) are still counted.
  const hiddenWithout = Math.max(0, data.n_focal - data.n_with_effects - (without.length <= 3 ? without.length : 0))
  const range = (w: { start_date: string; end_date: string }) => `${fmtDate(w.start_date)} – ${fmtDate(w.end_date)}`
  return (
    <div style={box} data-tour="inv.promo_siblings">
      <strong style={{ color: C.text }}>{t('promotions.siblings_title')}</strong>
      {withEffects.slice(0, SIB_MAX_FOCAL).map(f => (
        <div key={f.sku} style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <span style={{ color: C.text }}>{t('promotions.siblings_lead', { focal: f.sku })}</span>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {f.effects.map(e => {
              const p = {
                sibling: e.sku, pct: Math.abs(e.change_pct).toFixed(0),
                relation: t(SIB_REL[e.relation]), k: e.n_consistent, n: e.n_windows,
              }
              return (
                <li key={e.sku} style={{ color: e.direction === 'cannibalized' ? C.amber : C.green }}>
                  {e.direction === 'cannibalized'
                    ? t('promotions.siblings_cannibalized', p)
                    : t('promotions.siblings_halo', p)}
                </li>
              )
            })}
          </ul>
          <span style={{ color: C.dim }}>
            {t('promotions.siblings_based_on', {
              windows: f.windows.slice(-SIB_MAX_WINDOWS).map(range).join(', '),
            })}
          </span>
        </div>
      ))}
      {without.length <= 3
        ? without.map(f => (
          <span key={f.sku}>
            {t('promotions.siblings_insufficient', {
              focal: f.sku, reason: f.reason && SIB_REASON[f.reason] ? t(SIB_REASON[f.reason]) : '',
            })}
          </span>
        ))
        : null}
      {hiddenWithout > 0 && (
        <span>{t('promotions.siblings_insufficient_many', { n: hiddenWithout })}</span>
      )}
      <span style={{ color: C.dim, fontStyle: 'italic' }}>{t('promotions.siblings_advisory')}</span>
    </div>
  )
}

export default function PromotionsPanel({ onChanged }: { onChanged?: () => void } = {}) {
  const { t, lang } = useLanguage()
  const confirm = useConfirm()
  const narrow = useIsNarrow()
  const role = getUser()?.role
  const canEdit = role === 'admin' || role === 'analyst'

  const [items, setItems] = useState<Promotion[] | null>(null)
  const [warehouses, setWarehouses] = useState<Warehouse[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)
  const blank = {
    name: '', mechanic: 'discount_pct' as PromotionMechanic, discount: '20', price: '',
    scope_type: 'sku' as 'sku' | 'category', scope: '', warehouse: '',
    start: today(), end: today(), multiplier: '1.5', note: '',
  }
  const [form, setForm] = useState(blank)
  // Evidence about other products for the promotion being typed (read-only).
  const [siblings, setSiblings] = useState<PromotionSiblingEffects | null>(null)
  const [siblingsState, setSiblingsState] = useState<'idle' | 'loading' | 'error'>('idle')

  useEffect(() => {
    const values = form.scope.split(',').map(s => s.trim()).filter(Boolean)
    if (!adding || values.length === 0) {
      setSiblings(null); setSiblingsState('idle'); return
    }
    let stale = false
    const timer = setTimeout(() => {
      setSiblingsState('loading')
      getPromotionSiblingEffects(form.scope_type, values)
        .then(r => { if (!stale) { setSiblings(r); setSiblingsState('idle') } })
        .catch(() => { if (!stale) { setSiblings(null); setSiblingsState('error') } })
    }, 700)
    return () => { stale = true; clearTimeout(timer) }
  }, [adding, form.scope, form.scope_type])

  const load = useCallback(() => {
    listPromotions().then(r => setItems(r.items)).catch(e => {
      setItems([])
      setError(errorOr(e, t('promotions.err_load')))
    })
  }, [t])

  useEffect(() => {
    load()
    listWarehouses().then(setWarehouses).catch(() => {})
  }, [load])

  const inputS: React.CSSProperties = {
    background: C.card, border: `1px solid ${C.border}`, borderRadius: 6, color: C.text,
    fontSize: 12, padding: '6px 9px', width: '100%', boxSizing: 'border-box',
    ...(narrow ? { fontSize: 16, minHeight: 44, borderRadius: 10 } : {}),
  }
  const btnS: React.CSSProperties = {
    cursor: 'pointer', border: `1px solid ${C.border}`, background: 'transparent', color: C.text,
    borderRadius: 6, fontSize: 11.5, fontWeight: 600, padding: '5px 10px',
    display: 'inline-flex', alignItems: 'center', gap: 5,
    ...(narrow ? { minHeight: 44, fontSize: 14, borderRadius: 10 } : {}),
  }
  const fmtDate = (d: string) =>
    new Date(d + 'T00:00:00').toLocaleDateString(localeFor(lang), { day: 'numeric', month: 'short', year: 'numeric' })

  async function run(id: string, fn: () => Promise<unknown>, fail: string) {
    setBusy(id); setError(null)
    try { await fn(); load(); onChanged?.() }
    catch (e) { setError(errorOr(e, fail)) }
    finally { setBusy(null) }
  }

  async function handleSave() {
    const values = form.scope.split(',').map(s => s.trim()).filter(Boolean)
    // A save that silently does nothing reads as a broken button: say what is missing.
    if (!form.name.trim() || !values.length || !form.start || !form.end) {
      setError(t('promotions.err_required')); return
    }
    const body: PromotionInput = {
      name: form.name.trim(), start_date: form.start, end_date: form.end,
      mechanic: form.mechanic, scope_type: form.scope_type, scope_values: values,
      typed_multiplier: parseFloat(form.multiplier) || 1,
      discount_pct: form.mechanic === 'discount_pct' ? parseFloat(form.discount) || null : null,
      promo_price: form.mechanic === 'price' ? parseFloat(form.price) || null : null,
      warehouse: form.warehouse || null, note: form.note.trim() || null,
    }
    setBusy('__new__'); setError(null)
    try {
      await createPromotion(body)
      setForm(blank); setAdding(false); load(); onChanged?.()
    } catch (e) { setError(errorOr(e, t('promotions.err_save'))) }
    finally { setBusy(null) }
  }

  async function handleDelete(p: Promotion) {
    const ok = await confirm({
      title: t('promotions.delete_title'), message: t('promotions.delete_body', { name: p.name }),
      confirmLabel: t('promotions.delete'), danger: true,
    })
    if (ok) await run(p.id, () => deletePromotion(p.id), t('promotions.err_delete'))
  }

  function upliftLine(p: Promotion): string {
    const snap = p.uplift_snapshot
    const entries = snap?.status !== 'learned' ? [] : (p.scope_type === 'sku'
      ? p.scope_values.map(v => snap.skus[v]).filter(Boolean)
      : Object.values(snap.categories))
    if (entries.length === 0) return t('promotions.uplift_typed', { uplift: x(p.typed_multiplier) })
    if (entries.length > 1) {
      const ups = entries.map(e => e.uplift)
      return t('promotions.uplift_many', {
        low: x(Math.min(...ups)), high: x(Math.max(...ups)),
        k: entries.length, n: p.scope_type === 'sku' ? p.scope_values.length : entries.length,
      })
    }
    const hit = entries[0]
    if ('source' in hit && hit.source === 'category') {
      return t('promotions.uplift_category', { uplift: x(hit.uplift) })
    }
    const range = hit.low != null && hit.high != null
    return t(range ? 'promotions.uplift_learned' : 'promotions.uplift_learned_no_range', {
      uplift: x(hit.uplift), n: hit.n_promotions,
      low: hit.low != null ? hit.low.toFixed(2) : '', high: hit.high != null ? hit.high.toFixed(2) : '',
    })
  }

  function dipLine(p: Promotion): string | null {
    const snap = p.uplift_snapshot
    if (snap?.status !== 'learned') return null
    const all = [...Object.values(snap.skus), ...Object.values(snap.categories)]
    const d = all.map(e => e.dip_factor).find(v => v != null && v < 1)
    return d != null ? t('promotions.dip', { pct: Math.round(d * 100) }) : null
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }} data-tour="inv.promotions">
      <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.6 }}>{t('promotions.intro')}</div>

      {error && <div role="alert" style={{ fontSize: 12, color: C.red }}>{error}</div>}

      {canEdit && !adding && (
        <div><button style={btnS} onClick={() => setAdding(true)}><Plus size={13} aria-hidden="true" />{t('promotions.plan_btn')}</button></div>
      )}

      {adding && (
        <div style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: 12, display: 'grid', gap: 8,
          gridTemplateColumns: narrow ? '1fr' : 'repeat(2, minmax(0, 1fr))' }}>
          <label style={{ gridColumn: '1 / -1' }}>{t('promotions.name')}
            <input style={inputS} value={form.name} maxLength={200} onChange={e => setForm({ ...form, name: e.target.value })} />
          </label>
          <label>{t('promotions.mechanic')}
            <select style={inputS} value={form.mechanic} onChange={e => setForm({ ...form, mechanic: e.target.value as PromotionMechanic })}>
              {MECHANICS.map(m => <option key={m} value={m}>{t(`promotions.mechanic_${m}`)}</option>)}
            </select>
          </label>
          {form.mechanic === 'discount_pct' && (
            <label>{t('promotions.discount_pct')}
              <input style={inputS} type="number" min={1} max={100} value={form.discount} onChange={e => setForm({ ...form, discount: e.target.value })} />
            </label>
          )}
          {form.mechanic === 'price' && (
            <label>{t('promotions.promo_price')}
              <input style={inputS} type="number" min={0} step="any" value={form.price} onChange={e => setForm({ ...form, price: e.target.value })} />
            </label>
          )}
          <label>{t('promotions.scope_type')}
            <select style={inputS} value={form.scope_type} onChange={e => setForm({ ...form, scope_type: e.target.value as 'sku' | 'category' })}>
              <option value="sku">{t('promotions.scope_sku')}</option>
              <option value="category">{t('promotions.scope_category')}</option>
            </select>
          </label>
          <label style={{ gridColumn: '1 / -1' }}>{t('promotions.scope_values')}
            <input style={inputS} value={form.scope} onChange={e => setForm({ ...form, scope: e.target.value })} />
          </label>
          {(siblings || siblingsState !== 'idle') && (
            <div style={{ gridColumn: '1 / -1', border: `1px dashed ${C.border}`, borderRadius: 8, padding: '8px 10px' }}>
              {siblingsState === 'loading' && <div style={{ fontSize: 11.5, color: C.dim }}>{t('promotions.siblings_loading')}</div>}
              {siblingsState === 'error' && <div role="alert" style={{ fontSize: 11.5, color: C.red }}>{t('promotions.siblings_err')}</div>}
              {siblingsState === 'idle' && siblings && <SiblingEffectsNote data={siblings} fmtDate={fmtDate} />}
            </div>
          )}
          <label>{t('promotions.warehouse')}
            <select style={inputS} value={form.warehouse} onChange={e => setForm({ ...form, warehouse: e.target.value })}>
              <option value="">{t('promotions.warehouse_all')}</option>
              {warehouses.map(w => <option key={w.id} value={w.name}>{w.name}</option>)}
            </select>
          </label>
          <label>{t('promotions.typed_multiplier')}
            <input style={inputS} type="number" min={0.1} max={50} step="0.1" value={form.multiplier} onChange={e => setForm({ ...form, multiplier: e.target.value })} />
          </label>
          <label>{t('promotions.start')}
            <input style={inputS} type="date" value={form.start} onChange={e => setForm({ ...form, start: e.target.value, end: form.end < e.target.value ? e.target.value : form.end })} />
          </label>
          <label>{t('promotions.end')}
            <input style={inputS} type="date" min={form.start} value={form.end} onChange={e => setForm({ ...form, end: e.target.value })} />
          </label>
          <label style={{ gridColumn: '1 / -1' }}>{t('promotions.note')}
            <input style={inputS} value={form.note} maxLength={1000} onChange={e => setForm({ ...form, note: e.target.value })} />
          </label>
          <div style={{ gridColumn: '1 / -1', display: 'flex', gap: 8 }}>
            <button style={{ ...btnS, background: C.accent, color: '#fff', borderColor: C.accent }} disabled={busy === '__new__'} onClick={handleSave}>
              {busy === '__new__' ? t('promotions.saving') : t('promotions.save')}
            </button>
            <button style={btnS} onClick={() => { setAdding(false); setForm(blank) }}>{t('promotions.cancel')}</button>
          </div>
        </div>
      )}

      {items && items.length === 0 && !adding && (
        <div style={{ fontSize: 12, color: C.dim }}>{t('promotions.empty')}</div>
      )}

      {(items ?? []).map(p => {
        const phase = phaseOf(p)
        const snap = p.uplift_snapshot
        const noHistory = snap?.status === 'no_history' ? snap.reason : null
        const out = p.outcome
        return (
          <div key={p.id} data-voice-scope={p.name} style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: '10px 14px', background: C.card, display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <Megaphone size={14} color={C.accent} aria-hidden="true" />
              <strong style={{ fontSize: 13 }}>{p.name}</strong>
              <span style={{ fontSize: 10.5, fontWeight: 700, padding: '1px 8px', borderRadius: 20, border: `1px solid ${C.border}`, color: phase === 'active' ? C.green : phase === 'finished' ? C.amber : C.dim }}>
                {t(`promotions.status_${phase}`)}
              </span>
              <span style={{ fontSize: 11.5, color: C.muted, marginLeft: 'auto' }}>{fmtDate(p.start_date)} – {fmtDate(p.end_date)}</span>
            </div>
            <div style={{ fontSize: 12, color: C.muted }}>
              {t(`promotions.mechanic_${p.mechanic}`)}
              {p.mechanic === 'discount_pct' && p.discount_pct != null ? ` ${p.discount_pct}%` : ''}
              {p.mechanic === 'price' && p.promo_price != null ? ` ${p.promo_price}` : ''}
              {' · '}{t(p.scope_type === 'sku' ? 'promotions.scope_sku' : 'promotions.scope_category')}: {p.scope_values.slice(0, 6).join(', ')}{p.scope_values.length > 6 ? ` +${p.scope_values.length - 6}` : ''}
              {p.warehouse ? ` · ${t('promotions.warehouse')}: ${p.warehouse}` : ''}
            </div>
            <div style={{ fontSize: 12, color: C.text }}>{upliftLine(p)}</div>
            {noHistory && <div style={{ fontSize: 11, color: C.dim }}>{t(`promotions.reason_${noHistory}`)}</div>}
            {dipLine(p) && <div style={{ fontSize: 11, color: C.dim }}>{dipLine(p)}</div>}
            {snap?.sibling_effects && phase !== 'measured' && (
              <SiblingEffectsNote data={snap.sibling_effects} fmtDate={fmtDate} />
            )}
            {p.note && <div style={{ fontSize: 11.5, color: C.dim }}>{p.note}</div>}

            {out && (
              <div style={{ borderTop: `1px solid ${C.border}`, paddingTop: 6, fontSize: 12 }}>
                <strong>{t('promotions.outcome_title')}</strong>
                {out.status === 'measured' && out.overall ? (
                  <div style={{ color: C.text }}>
                    {t('promotions.outcome_line', {
                      planned: out.overall.planned_uplift != null ? x(out.overall.planned_uplift) : '—',
                      actual: out.overall.actual_uplift != null ? x(out.overall.actual_uplift) : '—',
                      n: out.overall.n_skus,
                    })}
                    {out.overall.error_pct != null && (
                      <div style={{ color: C.muted }}>
                        {t(out.overall.error_pct >= 0 ? 'promotions.outcome_over' : 'promotions.outcome_under', { pct: Math.abs(out.overall.error_pct).toFixed(0) })}
                      </div>
                    )}
                  </div>
                ) : (
                  <div style={{ color: C.dim }}>{t('promotions.outcome_insufficient')}{out.reason ? ` (${t(`promotions.reason_${out.reason}`)})` : ''}</div>
                )}
              </div>
            )}

            {canEdit && phase !== 'measured' && (
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginTop: 2 }}>
                {phase === 'finished' && (
                  <button style={btnS} disabled={busy === p.id} onClick={() => run(p.id, () => evaluatePromotion(p.id), t('promotions.err_measure'))}>
                    {t('promotions.measure')}
                  </button>
                )}
                {phase !== 'finished' && (
                  <button style={btnS} disabled={busy === p.id} onClick={() => run(p.id, () => refreshPromotionUplift(p.id), t('promotions.err_save'))}>
                    <RefreshCw size={12} aria-hidden="true" />{t('promotions.refresh')}
                  </button>
                )}
                {phase !== 'finished' && (
                  <button style={btnS} disabled={busy === p.id} onClick={() => run(p.id, () => updatePromotion(p.id, { active: !p.active }), t('promotions.err_save'))}>
                    {t(p.active ? 'promotions.pause' : 'promotions.resume')}
                  </button>
                )}
                <button style={{ ...btnS, color: C.red }} disabled={busy === p.id} onClick={() => handleDelete(p)}>
                  <Trash2 size={12} aria-hidden="true" />{t('promotions.delete')}
                </button>
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
