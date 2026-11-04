'use client'
/**
 * "Find my sales" on a database connection (owner's request, 2026-11-03).
 *
 * Reading sales from a database used to mean writing the SQL by hand: a join
 * of invoice lines to their header, a sum per day, a ledger filtered to its
 * sale movements. The backend (datasources/sales_suggest.py) reads the tables
 * and proposes the query, each with the columns it read and why; "Usar" drops
 * it into the editor and runs it, so the person sees the rows before
 * importing with the editor's own button. Nothing is saved or imported here.
 */
import { useState } from 'react'
import { Sparkles, ChevronDown } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { suggestSalesQueries, type SalesProposal } from '@/lib/api'

const C = {
  border: 'var(--border)', text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)',
  accent: 'var(--accent)', surface: 'var(--surface)',
}

function partsLine(p: SalesProposal, t: (k: string, x?: Record<string, string | number>) => string): string {
  const get = (k: string) => p.reasons.find(r => r.startsWith(`${k}:`))?.slice(k.length + 1)
  const bits = [
    get('date') && t('salesai.part_date', { col: get('date')! }),
    get('sku') && t('salesai.part_sku', { col: get('sku')! }),
    get('qty') && t('salesai.part_qty', { col: get('qty')! }),
    get('store') && t('salesai.part_store', { col: get('store')! }),
  ].filter(Boolean)
  return bits.join(' · ')
}

export default function SalesAssistant({ sourceId, onUse }: {
  sourceId: string
  /** Put this SQL in the editor and run it. */
  onUse: (sql: string) => void
}) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [found, setFound] = useState<{ proposals: SalesProposal[]; tables_read: number } | null>(null)
  const [open, setOpen] = useState<number | null>(null)

  const search = async () => {
    setBusy(true); setErr(null)
    try { setFound(await suggestSalesQueries(sourceId)) }
    catch (e) { setErr(errorDetail(e)) }
    finally { setBusy(false) }
  }

  const tables = (p: SalesProposal) => p.tables.map(x => x.replace(/^\./, '')).join(' + ')

  return (
    <section style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: '12px 14px', marginBottom: 12, background: C.surface }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
        <Sparkles size={15} aria-hidden="true" style={{ color: C.accent }} />
        <div style={{ flex: 1, minWidth: 220 }}>
          <div style={{ fontSize: 13.5, fontWeight: 700, color: C.text }}>{t('salesai.title')}</div>
          <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5 }}>{t('salesai.body')}</div>
        </div>
        <button type="button" onClick={search} disabled={busy} style={{
          padding: '7px 14px', borderRadius: 8, border: 'none', background: C.accent, color: '#fff',
          fontWeight: 600, fontSize: 12.5, cursor: busy ? 'wait' : 'pointer', opacity: busy ? 0.7 : 1,
        }}>{busy ? t('salesai.searching') : found ? t('salesai.search_again') : t('salesai.search')}</button>
      </div>
      {busy && <div style={{ fontSize: 12, color: C.dim, marginTop: 8 }}>{t('salesai.searching_note')}</div>}
      {err && <div role="alert" style={{ fontSize: 12.5, color: 'var(--danger)', marginTop: 8 }}>{err}</div>}
      {found && !busy && (
        found.proposals.length === 0 ? (
          <div style={{ fontSize: 12.5, color: C.muted, marginTop: 10 }}>{t('salesai.none', { n: found.tables_read })}</div>
        ) : (
          <ol style={{ listStyle: 'none', margin: '10px 0 0', padding: 0, display: 'flex', flexDirection: 'column', gap: 8 }}>
            {found.proposals.map((p, i) => (
              <li key={p.sql} style={{ border: `1px solid ${i === 0 ? C.accent : C.border}`, borderRadius: 8, padding: '10px 12px' }}>
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 8, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 13, color: C.text }}>{t(`salesai.kind_${p.kind}`)}</strong>
                  <span style={{ fontSize: 12, color: C.dim, fontFamily: 'monospace' }}>{tables(p)}</span>
                  {i === 0 && <span style={{ fontSize: 11, fontWeight: 700, color: C.accent }}>{t('salesai.best')}</span>}
                </div>
                <div style={{ fontSize: 12.5, color: C.muted, marginTop: 3, lineHeight: 1.5 }}>{partsLine(p, t)}</div>
                <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                  <button type="button" onClick={() => onUse(p.sql)} style={{
                    padding: '6px 12px', borderRadius: 7, border: 'none', background: C.accent, color: '#fff',
                    fontWeight: 600, fontSize: 12, cursor: 'pointer',
                  }}>{t('salesai.use')}</button>
                  <button type="button" onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i} style={{
                    all: 'unset', cursor: 'pointer', fontSize: 12, color: C.muted, display: 'inline-flex', alignItems: 'center', gap: 4,
                  }}>
                    {t('salesai.see_sql')} <ChevronDown size={12} style={{ transform: open === i ? 'rotate(180deg)' : undefined }} />
                  </button>
                </div>
                {open === i && (
                  <pre style={{ margin: '8px 0 0', padding: 10, borderRadius: 6, background: 'var(--surface-2)', fontSize: 11.5,
                                whiteSpace: 'pre-wrap', wordBreak: 'break-word', color: C.text }}>{p.sql}</pre>
                )}
              </li>
            ))}
          </ol>
        )
      )}
      {found && !busy && found.proposals.length > 0 && (
        <div style={{ fontSize: 12, color: C.dim, marginTop: 8, lineHeight: 1.5 }}>{t('salesai.after_use')}</div>
      )}
    </section>
  )
}
