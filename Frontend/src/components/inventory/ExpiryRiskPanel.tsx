'use client'
/**
 * Stock that will expire before it sells (shelf life), on Inventario.
 *
 * A slim bar that says how many lots are at risk and how much money that is;
 * opened, it lists them (worst first) and lets an analyst record a lot by hand
 * (opening balances; receptions record theirs on the reception form). The
 * server does the arithmetic (first-expired-first-out against the forecast);
 * this renders its answer. A company with no lots sees a one-line invitation,
 * never a zero that looks like a verdict.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { CalendarClock } from 'lucide-react'

import { useLanguage } from '@/contexts/LanguageContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { createLot, deleteLot, getExpiryRisk, listSkuStockRows } from '@/lib/api'
import { getUser } from '@/lib/auth'
import { formatMoney } from '@/lib/currency'
import { localeFor } from '@/lib/numberLocale'
import type { ExpiryRiskResponse } from '@/lib/types'
import { useErrorDetail } from '@/components/ui/States'
import { useConfirm } from '@/components/ui/ConfirmDialog'

const C = { border: 'var(--border)', text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)', red: '#C0504D', amber: '#B7791F' }

export default function ExpiryRiskPanel() {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const confirm = useConfirm()
  const narrow = useIsNarrow()
  const role = getUser()?.role
  const canEdit = role === 'admin' || role === 'analyst'
  const [data, setData] = useState<ExpiryRiskResponse | null>(null)
  const [open, setOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [form, setForm] = useState({ sku: '', lot_code: '', expiry_date: '', quantity: '' })
  const [saving, setSaving] = useState(false)
  // Warehouses the typed SKU is stocked in. With several the lot must name one
  // (the server will not guess); with one it is implied.
  const [warehouses, setWarehouses] = useState<string[]>([])
  const [warehouse, setWarehouse] = useState('')

  // Adding a lot and removing one each reload, and the answer is slow (it runs
  // against the forecast). Without this, the reload started by "add" could land
  // after the one started by "remove" and paint the removed lot back (seen once
  // in prod QA F98). Only the newest request may set the panel.
  const latestLoad = useRef(0)
  const load = useCallback(() => {
    const req = ++latestLoad.current
    getExpiryRisk()
      .then(d => { if (req === latestLoad.current) { setData(d); setError(null) } })
      .catch(() => { if (req === latestLoad.current) setData(null) })
  }, [])
  useEffect(() => { load() }, [load])

  useEffect(() => {
    const sku = form.sku.trim()
    setWarehouse('')
    if (!sku) { setWarehouses([]); return }
    let stale = false
    const timer = setTimeout(() => {
      listSkuStockRows(sku)
        .then(rows => { if (!stale) setWarehouses((rows ?? []).map(r => r.warehouse).filter((w): w is string => !!w)) })
        .catch(() => { if (!stale) setWarehouses([]) })
    }, 300)
    return () => { stale = true; clearTimeout(timer) }
  }, [form.sku])
  const needsWarehouse = warehouses.length > 1

  const loc = localeFor(lang)
  const num = (n: number) => n.toLocaleString(loc, { maximumFractionDigits: 1 })

  async function save() {
    setSaving(true); setError(null)
    try {
      await createLot({
        sku: form.sku.trim(), warehouse: needsWarehouse ? warehouse : undefined, lot_code: form.lot_code.trim() || undefined,
        expiry_date: form.expiry_date, quantity: Number(form.quantity),
      })
      setForm({ sku: '', lot_code: '', expiry_date: '', quantity: '' })
      load()
    } catch (e: unknown) {
      setError(errorDetail(e) || t('common.error'))
    } finally { setSaving(false) }
  }

  async function remove(lotId: string) {
    const ok = await confirm({
      title: t('expiry.remove_title'), message: t('expiry.remove_body'),
      confirmLabel: t('expiry.remove'), danger: true,
    })
    if (!ok) return
    try { await deleteLot(lotId); load() } catch (e: unknown) { setError(errorDetail(e) || t('common.error')) }
  }

  // No answer (company-wide view needed, or the call failed): show nothing
  // rather than a bar that cannot say anything.
  if (!data) return null
  const s = data.summary
  const input: React.CSSProperties = {
    minHeight: narrow ? 44 : 32, padding: '0 8px', borderRadius: 7, border: `1px solid ${C.border}`,
    background: 'var(--surface)', color: C.text, fontSize: narrow ? 16 : 12,
  }

  return (
    <div data-testid="expiry-risk-panel" style={{ border: `1px solid ${C.border}`, borderRadius: 8, margin: narrow ? '0 0 12px' : '10px 16px', background: 'var(--surface-2)' }}>
      <button type="button" aria-expanded={open} onClick={() => setOpen(o => !o)}
        style={{ all: 'unset', cursor: 'pointer', boxSizing: 'border-box', width: '100%', padding: '10px 14px', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <CalendarClock size={14} color={s.lot_count > 0 ? C.red : C.dim} aria-hidden="true" />
        <span style={{ fontSize: 12.5, fontWeight: 700, color: C.text }}>{t('expiry.title')}</span>
        <span style={{ fontSize: 12, color: s.lot_count > 0 ? C.red : C.dim }}>
          {data.tracked_skus === 0
            ? t('expiry.none_tracked')
            : s.lot_count === 0
              ? t('expiry.nothing_at_risk')
              : t('expiry.summary', {
                  lots: s.lot_count, units: num(s.units_at_risk),
                  value: formatMoney(s.value_at_risk),
                })}
        </span>
      </button>
      {open && (
        <div style={{ padding: '0 14px 12px', display: 'flex', flexDirection: 'column', gap: 10 }}>
          <p style={{ margin: 0, fontSize: 12, color: C.dim, lineHeight: 1.5 }}>{t('expiry.intro')}</p>
          {s.unpriced_lot_count > 0 && (
            <p style={{ margin: 0, fontSize: 12, color: C.amber }}>{t('expiry.unpriced', { n: s.unpriced_lot_count })}</p>
          )}
          {data.items.length > 0 && (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr>
                    {['expiry.col_product', 'expiry.col_lot', 'expiry.col_expires', 'expiry.col_left', 'expiry.col_at_risk', 'expiry.col_value'].map(k => (
                      <th key={k} style={{ textAlign: 'left', padding: '6px 8px', color: C.dim, fontSize: 10, textTransform: 'uppercase', letterSpacing: '0.05em', borderBottom: `1px solid ${C.border}` }}>{t(k)}</th>
                    ))}
                    {canEdit && <th aria-hidden="true" style={{ borderBottom: `1px solid ${C.border}` }} />}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map(i => (
                    <tr key={i.lot_id} style={{ borderBottom: `1px solid ${C.border}` }}>
                      <td style={{ padding: '6px 8px', color: C.text }}>{i.display_name || i.sku}<div style={{ fontSize: 10, color: C.dim, fontFamily: 'monospace' }}>{i.sku}</div></td>
                      <td style={{ padding: '6px 8px', color: C.muted }}>{i.lot_code || '—'}</td>
                      <td style={{ padding: '6px 8px', color: i.expired ? C.red : C.text }}>
                        {i.expiry_date}
                        <div style={{ fontSize: 10.5, color: i.expired ? C.red : C.dim }}>
                          {i.expired ? t('expiry.expired') : t('expiry.days_left', { n: i.days_left })}
                        </div>
                      </td>
                      <td style={{ padding: '6px 8px', fontVariantNumeric: 'tabular-nums' }}>{num(i.quantity_left)}</td>
                      <td style={{ padding: '6px 8px', fontVariantNumeric: 'tabular-nums', fontWeight: 700, color: C.red }}>{num(i.at_risk)}</td>
                      <td style={{ padding: '6px 8px', fontVariantNumeric: 'tabular-nums' }}>
                        {i.value_at_risk == null ? t('expiry.no_cost') : formatMoney(i.value_at_risk)}
                      </td>
                      {canEdit && (
                        <td style={{ padding: '6px 8px' }}>
                          <button type="button" onClick={() => remove(i.lot_id)} style={{ all: 'unset', cursor: 'pointer', color: C.dim, fontSize: 11, textDecoration: 'underline' }}>
                            {t('expiry.remove')}
                          </button>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {canEdit && (
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <input style={{ ...input, width: narrow ? '100%' : 140 }} name="lot_sku" value={form.sku} placeholder={t('expiry.col_product')} aria-label={t('expiry.col_product')}
                onChange={e => setForm(f => ({ ...f, sku: e.target.value }))} />
              <input style={{ ...input, width: narrow ? '100%' : 110 }} name="lot_code" value={form.lot_code} placeholder={t('expiry.col_lot')} aria-label={t('expiry.col_lot')}
                onChange={e => setForm(f => ({ ...f, lot_code: e.target.value }))} />
              {needsWarehouse && (
                <select style={input} name="lot_warehouse" value={warehouse} aria-label={t('expiry.col_warehouse')}
                  onChange={e => setWarehouse(e.target.value)}>
                  <option value="">{t('expiry.col_warehouse')}</option>
                  {warehouses.map(w => <option key={w} value={w}>{w}</option>)}
                </select>
              )}
              <input style={input} type="date" name="lot_expiry" value={form.expiry_date} aria-label={t('expiry.col_expires')}
                onChange={e => setForm(f => ({ ...f, expiry_date: e.target.value }))} />
              <input style={{ ...input, width: narrow ? '100%' : 90 }} type="number" min={0} step="any" inputMode="decimal" name="lot_qty" value={form.quantity}
                placeholder={t('expiry.col_quantity')} aria-label={t('expiry.col_quantity')}
                onChange={e => setForm(f => ({ ...f, quantity: e.target.value }))} />
              <button type="button" onClick={save} disabled={saving || (needsWarehouse && !warehouse) || !form.sku.trim() || !form.expiry_date || !(Number(form.quantity) > 0)}
                style={{ ...input, cursor: 'pointer', fontWeight: 600, padding: '0 14px', background: 'var(--accent)', color: '#fff', border: 'none' }}>
                {saving ? t('common.saving') : t('expiry.add_lot')}
              </button>
            </div>
          )}
          {error && <div role="alert" style={{ fontSize: 12, color: C.red }}>{error}</div>}
        </div>
      )}
    </div>
  )
}
