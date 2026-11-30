'use client'
/**
 * A supplier's electronic invoice (XML: Mexico CFDI, Brazil NF-e, Chile DTE) as
 * the reception of a purchase order.
 *
 * Upload one or more files, read the DRAFT (what arrived, at which invoiced
 * price, how it differs from the order, which lines matched nothing) and, only
 * when a person presses "Confirm", book it. Nothing moves before that. The
 * match is shown with how sure it is: a supplier found by name, a SKU found by
 * description and an order picked as "best fit" all say so.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { FileCode, X } from 'lucide-react'
import {
  confirmEInvoice, discardEInvoice, getEInvoice, importEInvoices, listEInvoices,
} from '@/lib/api'
import type { EInvoiceDraft, EInvoiceImportResult, EInvoiceLine, EInvoiceListItem } from '@/lib/api'
import { translateErrorParts } from '@/lib/errorMessage'
import { useErrorDetail } from '@/components/ui/States'
import { useLanguage } from '@/contexts/LanguageContext'
import { getUser } from '@/lib/auth'

const C = {
  surface: 'var(--surface)', border: 'var(--border)', text: 'var(--text)',
  dim: 'var(--dim)', amber: '#B7791F', red: '#C0504D', green: '#2F855A',
}

const smallBtn: React.CSSProperties = {
  all: 'unset', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4,
  padding: '5px 12px', borderRadius: 7, fontSize: 12, fontWeight: 600,
  border: `1px solid ${C.border}`, color: C.text,
}
const primaryBtn: React.CSSProperties = {
  ...smallBtn, background: 'var(--accent)', color: '#fff', border: '1px solid var(--accent)',
}
const th: React.CSSProperties = { textAlign: 'left', padding: '6px 8px', fontSize: 11, color: C.dim, fontWeight: 600 }
const td: React.CSSProperties = { padding: '6px 8px', fontSize: 12, color: C.text, verticalAlign: 'top' }

const num = (v: number | null | undefined) =>
  v === null || v === undefined ? '-' : v.toLocaleString(undefined, { maximumFractionDigits: 4 })

export default function EInvoiceDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const canWrite = getUser()?.role !== 'viewer'
  const fileRef = useRef<HTMLInputElement>(null)
  const [drafts, setDrafts] = useState<EInvoiceListItem[]>([])
  const [results, setResults] = useState<EInvoiceImportResult[]>([])
  const [draft, setDraft] = useState<EInvoiceDraft | null>(null)
  const [poChoice, setPoChoice] = useState<string | undefined>(undefined)
  const [received, setReceived] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<{ reference: string; prices: number } | null>(null)

  const loadDrafts = useCallback(() => {
    listEInvoices('draft').then(setDrafts).catch(() => setDrafts([]))
  }, [])
  useEffect(() => { loadDrafts() }, [loadDrafts])

  const open = useCallback(async (id: string, po?: string) => {
    setBusy(true); setError(null); setDone(null)
    try {
      const d = await getEInvoice(id, po)
      setDraft(d); setPoChoice(po); setReceived({})
    } catch (e: unknown) { setError(errorDetail(e)) }
    finally { setBusy(false) }
  }, [errorDetail])

  const upload = async (files: FileList | null) => {
    if (!files || files.length === 0) return
    setBusy(true); setError(null); setResults([]); setDone(null)
    try {
      const r = await importEInvoices(Array.from(files))
      setResults(r.results)
      loadDrafts()
      const okOnes = r.results.filter(x => x.invoice_id)
      if (okOnes.length === 1 && r.results.length === 1 && okOnes[0].invoice_id) {
        await open(okOnes[0].invoice_id)
      }
    } catch (e: unknown) { setError(errorDetail(e)) }
    finally { setBusy(false); if (fileRef.current) fileRef.current.value = '' }
  }

  const confirm = async () => {
    if (!draft) return
    setBusy(true); setError(null)
    try {
      const overrides = Object.entries(received)
        .filter(([, v]) => v !== '' && !Number.isNaN(Number(v)))
        .map(([k, v]) => ({ line_no: Number(k), qty: Number(v) }))
      const r = await confirmEInvoice(draft.id, {
        po_log_id: poChoice ?? draft.po?.po_log_id,
        received: overrides.length ? overrides : undefined,
      })
      setDone({ reference: r.reference, prices: r.prices_recorded.length })
      setDraft(null); loadDrafts(); onDone()
    } catch (e: unknown) { setError(errorDetail(e)) }
    finally { setBusy(false) }
  }

  const discard = async () => {
    if (!draft) return
    setBusy(true); setError(null)
    try { await discardEInvoice(draft.id); setDraft(null); loadDrafts() }
    catch (e: unknown) { setError(errorDetail(e)) }
    finally { setBusy(false) }
  }

  const errText = (er: NonNullable<EInvoiceImportResult['error']>) =>
    translateErrorParts({ status: 422, code: er.code, params: er.params, fieldErrors: [] }, lang)

  const qtyBadge = (l: EInvoiceLine) => {
    if (!l.receivable || !l.qty_status) return null
    if (l.qty_status === 'exact') return <span style={{ color: C.green }}>{t('einvoice.qty_exact')}</span>
    const label = l.qty_status === 'short' ? 'einvoice.qty_short' : 'einvoice.qty_over'
    return <span style={{ color: l.qty_status === 'over' ? C.red : C.amber, fontWeight: 600 }}>
      {t(label, { diff: num(Math.abs(l.qty_diff ?? 0)) })}
    </span>
  }
  const priceBadge = (l: EInvoiceLine) => {
    if (!l.receivable) return null
    if (l.price_status === 'above' || l.price_status === 'below') {
      const pct = Math.abs((l.price_diff_pct ?? 0) * 100).toFixed(1)
      return <span style={{ color: l.price_status === 'above' ? C.red : C.green, fontWeight: 600 }}>
        {t(l.price_status === 'above' ? 'einvoice.price_above' : 'einvoice.price_below', { pct })}
      </span>
    }
    if (l.price_status === 'not_comparable') return <span style={{ color: C.dim }}>{t('einvoice.price_not_comparable')}</span>
    if (l.price_status === 'unknown') return <span style={{ color: C.dim }}>{t('einvoice.price_unknown')}</span>
    return <span style={{ color: C.green }}>{t('einvoice.price_same')}</span>
  }

  return (
    <div onClick={onClose} style={{
      position: 'fixed', inset: 0, zIndex: 200, background: 'rgba(0,0,0,0.55)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20,
    }}>
      <div role="dialog" aria-modal="true" aria-label={t('einvoice.title')}
           onClick={e => e.stopPropagation()}
           style={{ width: '100%', maxWidth: 980, maxHeight: '88vh', overflowY: 'auto',
                    background: C.surface, border: `1px solid ${C.border}`,
                    borderRadius: 14, padding: 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 4 }}>
          <FileCode size={16} aria-hidden="true" />
          <span style={{ fontSize: 15, fontWeight: 700, color: C.text }}>{t('einvoice.title')}</span>
          <button onClick={onClose} aria-label={t('common.close')}
                  style={{ all: 'unset', cursor: 'pointer', marginLeft: 'auto', color: C.dim }}>
            <X size={16} />
          </button>
        </div>
        <p style={{ margin: '0 0 14px', fontSize: 12, color: C.dim }}>{t('einvoice.intro')}</p>
        {error && <p role="alert" style={{ margin: '0 0 10px', fontSize: 12, color: C.red }}>{error}</p>}

        {done && (
          <p role="status" style={{ margin: '0 0 12px', fontSize: 12.5, color: C.green, fontWeight: 600 }}>
            {t('einvoice.done', { reference: done.reference })}
            {done.prices > 0 ? ` ${t('einvoice.done_prices', { count: done.prices })}` : ''}
          </p>
        )}

        {!draft && (
          <>
            {canWrite && (
              <div style={{ marginBottom: 12 }}>
                <input ref={fileRef} type="file" multiple accept=".xml,text/xml,application/xml"
                       aria-label={t('einvoice.pick_files')} disabled={busy}
                       onChange={e => upload(e.target.files)}
                       style={{ fontSize: 12, color: C.text }} />
              </div>
            )}
            {results.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 14 }}>
                {results.map((r, i) => (
                  <div key={i} style={{ display: 'flex', gap: 8, fontSize: 12, alignItems: 'center' }}>
                    <span style={{ color: C.text, fontWeight: 600 }}>{r.filename}</span>
                    {r.error
                      ? <span role="alert" style={{ color: C.red }}>{errText(r.error)}</span>
                      : <button type="button" style={smallBtn} onClick={() => r.invoice_id && open(r.invoice_id)}>
                          {t('einvoice.review')}
                        </button>}
                  </div>
                ))}
              </div>
            )}
            <div style={{ fontSize: 12, fontWeight: 700, color: C.text, marginBottom: 6 }}>{t('einvoice.pending_title')}</div>
            {drafts.length === 0
              ? <p style={{ fontSize: 12, color: C.dim }}>{t('einvoice.pending_empty')}</p>
              : drafts.map(d => (
                <div key={d.id} style={{ display: 'flex', gap: 10, alignItems: 'center', fontSize: 12,
                                         padding: '6px 0', borderBottom: `1px solid ${C.border}` }}>
                  <span style={{ flex: 1, color: C.text }}>
                    {d.invoice_number ?? '-'} · {d.supplier_name ?? '-'} · {d.format.toUpperCase()}
                  </span>
                  <button type="button" style={smallBtn} onClick={() => open(d.id)}>{t('einvoice.review')}</button>
                </div>
              ))}
          </>
        )}

        {draft && (
          <>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 18, fontSize: 12, color: C.dim, marginBottom: 10 }}>
              <span>{t('einvoice.invoice')}: <b style={{ color: C.text }}>{draft.invoice.invoice_number ?? '-'}</b>
                {' '}({draft.invoice.format.toUpperCase()}{draft.invoice.currency ? `, ${draft.invoice.currency}` : ''})</span>
              <span>{t('einvoice.issuer')}: <b style={{ color: C.text }}>{draft.invoice.supplier_name ?? '-'}</b>
                {draft.invoice.supplier_tax_id ? ` · ${draft.invoice.supplier_tax_id}` : ''}</span>
              <span>{t('einvoice.supplier')}: {draft.supplier
                ? <b style={{ color: draft.supplier.needs_confirmation ? C.amber : C.green }}>
                    {draft.supplier.name} ({t(`einvoice.method_${draft.supplier.method}`)})</b>
                : <b style={{ color: C.amber }}>{t('einvoice.supplier_unknown')}</b>}</span>
            </div>

            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12, color: C.dim, marginBottom: 10, maxWidth: 420 }}>
              {t('einvoice.order')}
              <select value={poChoice ?? draft.po?.po_log_id ?? ''}
                      onChange={e => e.target.value && open(draft.id, e.target.value)}
                      style={{ padding: '6px 8px', borderRadius: 7, border: `1px solid ${C.border}`,
                               background: 'var(--surface-2)', color: C.text, fontSize: 12.5 }}>
                {!draft.po && <option value="">{t('einvoice.order_none')}</option>}
                {(draft.candidates ?? []).map(c => (
                  <option key={c.po_log_id} value={c.po_log_id}>
                    {c.reference} - {t('einvoice.order_fit', { count: c.matched_lines })}
                  </option>
                ))}
              </select>
            </label>
            {draft.po && draft.po.method !== 'reference' && (
              <p style={{ margin: '0 0 10px', fontSize: 12, color: C.amber }}>
                {t(draft.po.method === 'best_fit' ? 'einvoice.order_best_fit' : 'einvoice.order_chosen')}
              </p>
            )}
            {!draft.po && <p style={{ margin: '0 0 10px', fontSize: 12, color: C.amber }}>{t('einvoice.no_order')}</p>}

            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead>
                  <tr style={{ borderBottom: `1px solid ${C.border}` }}>
                    <th style={th}>{t('einvoice.col_item')}</th>
                    <th style={th}>{t('einvoice.col_sku')}</th>
                    <th style={th}>{t('einvoice.col_invoiced')}</th>
                    <th style={th}>{t('einvoice.col_pending')}</th>
                    <th style={th}>{t('einvoice.col_receive')}</th>
                    <th style={th}>{t('einvoice.col_price')}</th>
                    <th style={th}>{t('einvoice.col_order_price')}</th>
                    <th style={th}>{t('einvoice.col_diff')}</th>
                  </tr>
                </thead>
                <tbody>
                  {draft.lines.map(l => (
                    <tr key={l.line_no} data-testid={`einvoice-line-${l.line_no}`}
                        style={{ borderBottom: `1px solid ${C.border}`, opacity: l.receivable ? 1 : 0.75 }}>
                      <td style={td}>
                        <div style={{ fontWeight: 600 }}>{l.description ?? '-'}</div>
                        <div style={{ color: C.dim }}>{l.code ?? ''}</div>
                      </td>
                      <td style={td}>
                        {l.sku ?? <span style={{ color: C.amber }}>{t(`einvoice.unmatched_${l.unmatched_reason ?? 'not_in_order'}`)}</span>}
                        {l.sku && l.match_method === 'description' && (
                          <div style={{ color: l.needs_review ? C.amber : C.dim }}>
                            {t('einvoice.by_description', { pct: Math.round((l.match_confidence ?? 0) * 100) })}
                          </div>
                        )}
                      </td>
                      <td style={td}>{num(l.invoiced_qty)}</td>
                      <td style={td}>{l.receivable ? num(l.po_pending) : '-'}</td>
                      <td style={td}>
                        {l.receivable && canWrite ? (
                          <input type="number" min={0} step="any"
                                 aria-label={t('einvoice.col_receive')}
                                 value={received[l.line_no] ?? String(l.invoiced_qty ?? 0)}
                                 onChange={e => setReceived(p => ({ ...p, [l.line_no]: e.target.value }))}
                                 style={{ width: 80, padding: '3px 6px', borderRadius: 6, fontSize: 12,
                                          border: `1px solid ${C.border}`, background: 'var(--surface-2)', color: C.text }} />
                        ) : '-'}
                      </td>
                      <td style={td}>{num(l.invoiced_unit_price)}</td>
                      <td style={td}>{l.receivable ? num(l.po_unit_cost) : '-'}</td>
                      <td style={td}>{qtyBadge(l)}{l.receivable && <br />}{priceBadge(l)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {draft.summary && (
              <p style={{ margin: '10px 0 0', fontSize: 12, color: C.dim }}>
                {t('einvoice.summary', {
                  matched: draft.summary.matched, total: draft.summary.lines,
                  unmatched: draft.summary.unmatched,
                })}
              </p>
            )}
            <p style={{ margin: '6px 0 0', fontSize: 12, color: C.dim }}>{t('einvoice.confirm_note')}</p>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
              <button type="button" onClick={() => setDraft(null)} style={smallBtn}>{t('einvoice.back')}</button>
              {canWrite && (
                <>
                  <button type="button" disabled={busy} onClick={discard} style={{ ...smallBtn, color: C.red }}>
                    {t('einvoice.discard')}
                  </button>
                  <button type="button" disabled={busy || !draft.can_confirm} onClick={confirm}
                          style={{ ...primaryBtn, opacity: busy || !draft.can_confirm ? 0.5 : 1 }}>
                    {t('einvoice.confirm')}
                  </button>
                </>
              )}
            </div>
          </>
        )}

        {!draft && (
          <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 16 }}>
            <button type="button" onClick={onClose} style={smallBtn}>{t('common.close')}</button>
          </div>
        )}
      </div>
    </div>
  )
}
