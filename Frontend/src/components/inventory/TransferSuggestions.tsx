'use client'
// Transfer suggestion cards for /hoy (feature 5.4): stock exists in the
// network, just in the wrong place — approving creates the transfer
// (in_transit) instead of adding a purchase to the cart.
//
// Prop-driven on purpose: the suggestions ride in on the morning briefing
// (computed server-side alongside it), so this component fires ZERO requests
// of its own — /hoy used to re-run the heaviest inventory endpoint just to
// render these cards.
import { useState } from 'react'
import { createTransfer } from '@/lib/api'
import type { WarehouseStatusItem } from '@/lib/types'
import { useLanguage } from '@/contexts/LanguageContext'
import { coverageUnitLabel } from '@/lib/period'
import { transferReasonText } from '@/lib/transferReason'
import { ArrowLeftRight } from 'lucide-react'

const C = {
  surface: 'var(--surface)', border: 'var(--border)',
  text: 'var(--text)', dim: 'var(--dim)', indigo: 'var(--accent)', green: '#2E8B62',
}

const VISIBLE_AT_FIRST = 3

export function TransferSuggestions({ suggestions, canApprove }: {
  suggestions: WarehouseStatusItem[]
  /** False for a viewer: approving POSTs a transfer, which their role is
   *  refused. The suggestion itself still shows — knowing the stock is in the
   *  wrong warehouse is worth reading whoever you are. */
  canApprove: boolean
}) {
  const { t } = useLanguage()
  const [busyKey, setBusyKey] = useState<string | null>(null)
  // What became of each one approved here: on its way, or waiting for somebody
  // to approve it (the stock has not moved yet, so it is not in transit).
  const [done, setDone] = useState<Map<string, 'sent' | 'waiting'>>(new Map())
  // A distributor with several warehouses can get a dozen of these; only the
  // first few show so the urgent purchases below stay within reach.
  const [showAll, setShowAll] = useState(false)

  if (suggestions.length === 0) return null

  async function approve(row: WarehouseStatusItem) {
    const ts = row.transfer_suggestion
    if (!ts) return
    const key = `${row.sku}|${row.warehouse}`
    setBusyKey(key)
    try {
      const made = await createTransfer(ts.from_warehouse, row.warehouse, [{ sku: row.sku, qty: ts.qty }])
      setDone(prev => new Map(prev).set(key, made.status === 'pending_approval' ? 'waiting' : 'sent'))
    } finally { setBusyKey(null) }
  }

  return (
    <section style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 24 }}>
      <h2 style={{ margin: 0, fontSize: 13, fontWeight: 700, color: C.text,
                   display: 'flex', alignItems: 'center', gap: 7 }}>
        <ArrowLeftRight size={15} color={C.indigo} />
        {t('hoy.transfers_title').replace('{n}', String(suggestions.length))}
      </h2>
      <p style={{ margin: 0, fontSize: 11.5, color: C.dim }}>{t('hoy.transfers_sub')}</p>
      {(showAll ? suggestions : suggestions.slice(0, VISIBLE_AT_FIRST)).map(row => {
        const ts = row.transfer_suggestion!
        const key = `${row.sku}|${row.warehouse}`
        const outcome = done.get(key)
        // Plain-text recommendation, deliberately NOT an alert: the lane makes
        // this a "here's the better option" line, not a warning.
        const reason = ts.reason_code
          ? transferReasonText({ reason_code: ts.reason_code, params: ts.params! }, t)
          : null
        return (
          <div key={key} data-voice-scope={row.display_name || row.sku} style={{
            display: 'flex', alignItems: 'center', gap: 12, padding: '10px 14px',
            borderRadius: 10, background: C.surface,
            border: `1px solid ${C.border}`, borderLeft: `4px solid ${C.indigo}`,
          }}>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 600, color: C.text }}>
                {row.display_name || row.sku}
              </div>
              <div style={{ fontSize: 11.5, color: C.dim }}>
                {/* null = donor has no measurable demand ("ample coverage") —
                    same null convention as coverage_days across the API. */}
                {(ts.donor_coverage_days_after == null
                  ? t('hoy.transfers_line_ample')
                  : t('hoy.transfers_line')
                      .replace('{days}', String(ts.donor_coverage_days_after))
                      .replace('{unit}', coverageUnitLabel(
                        ts.coverage_unit, ts.donor_coverage_days_after, t)))
                  .replace('{qty}', String(ts.qty))
                  .replace(/\{from\}/g, ts.from_warehouse)
                  .replace('{to}', row.warehouse)}
              </div>
              {reason && (
                <div title={reason} style={{
                  fontSize: 11.5, color: C.dim, marginTop: 2,
                  display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden',
                }}>
                  {reason}
                </div>
              )}
            </div>
            {outcome ? (
              <span style={{ fontSize: 12, fontWeight: 700, color: C.green }}>
                {t(outcome === 'waiting' ? 'transfers.status_pending_approval' : 'hoy.transfers_done')}
              </span>
            ) : !canApprove ? null : (
              <button onClick={() => approve(row)} disabled={busyKey === key}
                      style={{ all: 'unset', cursor: 'pointer', padding: '6px 14px',
                               borderRadius: 8, background: 'color-mix(in srgb, var(--accent) 12%, transparent)',
                               color: C.indigo, fontSize: 12, fontWeight: 700 }}>
                {t('hoy.transfers_approve')}
              </button>
            )}
          </div>
        )
      })}
      {suggestions.length > VISIBLE_AT_FIRST && (
        <button type="button" onClick={() => setShowAll(v => !v)} aria-expanded={showAll}
                style={{ all: 'unset', cursor: 'pointer', alignSelf: 'flex-start', padding: '4px 2px',
                         fontSize: 12, fontWeight: 600, color: C.indigo }}>
          {showAll
            ? t('hoy.transfers_show_fewer')
            : t('hoy.transfers_show_more', { n: suggestions.length - VISIBLE_AT_FIRST })}
        </button>
      )}
    </section>
  )
}
