'use client'
/**
 * What a product's alert means and what to do about it, at the top of its
 * expanded row in Inventario (owner, 2026-11-03: "a product in alert cannot be
 * clicked, nothing says why, and I cannot order it from there").
 *
 * The sentence is built from the same numbers the row shows (coverage, lead
 * time, quantity), so it can never disagree with the semáforo. "Crear pedido"
 * records the recommendation through the same path the Panel de compras uses
 * (log-po with the line's decision), so the order counts as a StockAI
 * recommendation and lands in Pedidos like any other.
 */
import { useState } from 'react'
import Link from 'next/link'
import { ShoppingCart, TrendingUp, Edit2 } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import { logPOGeneration } from '@/lib/api'
import { formatPoNumber } from '@/lib/poNumber'
import { coverageUnitShort } from '@/lib/period'
import { getUser } from '@/lib/auth'
import type { CoverageUnit, InventoryStatusItem } from '@/lib/types'

const fmt0 = (n: number | null | undefined) =>
  n == null ? '—' : Math.round(n).toLocaleString()

export function alertReasonKey(signal: string): string {
  switch (signal) {
    case 'PEDIR_YA':     return 'inventory.why_order_now'
    case 'PEDIR_PRONTO': return 'inventory.why_order_soon'
    case 'SOBRESTOCK':   return 'inventory.why_overstock'
    case 'OK':           return 'inventory.why_ok'
    default:             return 'inventory.why_no_data'
  }
}

export default function RowActions({ item, sessionId, coverageUnit, onOrdered, onEdit }: {
  item: InventoryStatusItem
  sessionId: string
  coverageUnit?: CoverageUnit
  onOrdered?: () => void
  onEdit?: (item: InventoryStatusItem) => void
}) {
  const { t } = useLanguage()
  const { addToast } = useToast()
  const role = getUser()?.role
  const canOrder = role === 'admin' || role === 'analyst'
  const [busy, setBusy] = useState(false)
  const [ordered, setOrdered] = useState<string | null>(null)
  const qty = Math.round(item.recommended_qty ?? 0)

  // Nothing left to order because an order is already on its way: the
  // generic sentence said "if you don't order today you run out… we suggest
  // ordering 0 units" (demo walk, 2026-11-03). Say what is true instead.
  const coveredByIncoming = qty === 0 && (item.incoming_qty ?? 0) > 0
    && (item.signal === 'PEDIR_YA' || item.signal === 'PEDIR_PRONTO')
  const reasonKey = coveredByIncoming
    ? (item.signal === 'PEDIR_YA' ? 'inventory.why_covered_late' : 'inventory.why_covered')
    : alertReasonKey(item.signal)
  const reason = t(reasonKey, {
    coverage: fmt0(item.coverage_days),
    unit: coverageUnitShort(coverageUnit, t),
    lead: fmt0(item.lead_time_days),
    qty: fmt0(qty),
    incoming: fmt0(item.incoming_qty ?? 0),
  })

  const order = async () => {
    setBusy(true)
    try {
      const po = await logPOGeneration(sessionId, [{
        sku: item.sku, display_name: item.display_name, supplier: item.supplier,
        supplier_id: item.supplier_id ?? null, signal: item.signal,
        recommended_qty: qty, final_qty: qty, status: 'approved',
        unit_cost: item.unit_cost ?? null,
      }])
      const number = formatPoNumber(po.po_number)
      setOrdered(number)
      addToast(t('inventory.row_order_done_title', { po: number }), t('inventory.row_order_done_body', { qty: fmt0(qty), name: item.display_name || item.sku }), 'success')
      onOrdered?.()
    } catch { /* the request layer already toasted the reason */ }
    finally { setBusy(false) }
  }

  const btn: React.CSSProperties = {
    display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8,
    fontSize: 12.5, fontWeight: 600, cursor: 'pointer', textDecoration: 'none',
    border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)',
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10, padding: '12px 0 4px' }}>
      <div style={{ fontSize: 13, lineHeight: 1.55, color: 'var(--text)', maxWidth: 760 }}>
        <strong>{t('inventory.why_title')}</strong> {reason}
        {(item.incoming_qty ?? 0) > 0 && !coveredByIncoming && <> {t('inventory.why_incoming', { incoming: fmt0(item.incoming_qty) })}</>}
      </div>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        {canOrder && qty > 0 && (ordered ? (
          <Link href="/pedidos" style={{ ...btn, borderColor: 'var(--accent)', color: 'var(--accent)' }}>
            <ShoppingCart size={14} aria-hidden="true" /> {t('inventory.row_order_see', { po: ordered })}
          </Link>
        ) : (
          <button type="button" onClick={order} disabled={busy}
            style={{ ...btn, background: 'var(--accent)', color: '#fff', border: 'none', opacity: busy ? 0.6 : 1 }}>
            <ShoppingCart size={14} aria-hidden="true" />
            {busy ? t('inventory.row_order_busy') : t('inventory.row_order', { qty: fmt0(qty) })}
          </button>
        ))}
        <Link href={`/pronosticos?session=${encodeURIComponent(sessionId)}&sku=${encodeURIComponent(item.sku)}`} style={btn}>
          <TrendingUp size={14} aria-hidden="true" /> {t('inventory.row_see_forecast')}
        </Link>
        {canOrder && onEdit && item.has_stock && (
          <button type="button" onClick={() => onEdit(item)} style={btn}>
            <Edit2 size={14} aria-hidden="true" /> {t('inventory.row_edit')}
          </button>
        )}
      </div>
    </div>
  )
}
