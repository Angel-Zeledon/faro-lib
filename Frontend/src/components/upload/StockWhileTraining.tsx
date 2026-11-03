'use client'
/**
 * Upload the stock right where the sales went in (owner's request, 2026-11-03).
 *
 * Sales alone give a forecast; without the stock the semáforo cannot say what
 * to order and every product reads "Falta cargar su stock". The person is
 * waiting for the training anyway, so this offers the stock import there:
 * open and inviting when the company has no stock at all, folded into one line
 * when it already has some (to refresh it). The importer is the same one
 * Configurar inventario uses, so the file is checked, previewed and mapped the
 * same way and nothing is written before the person confirms.
 */
import { useEffect, useState } from 'react'
import { Package, ChevronDown } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { getStockRowCount } from '@/lib/api'
import StockImportWizard from '@/components/inventory/StockImportWizard'

export default function StockWhileTraining() {
  const { t } = useLanguage()
  const [count, setCount] = useState<number | null>(null)
  const [open, setOpen] = useState(false)
  const [imported, setImported] = useState(false)

  useEffect(() => {
    let alive = true
    getStockRowCount()
      .then(n => { if (alive) { setCount(n); setOpen(n === 0) } })
      .catch(() => { if (alive) setCount(null) })
    return () => { alive = false }
  }, [])

  // Unknown (the count failed): say nothing rather than guess.
  if (count === null) return null
  const empty = count === 0 && !imported

  return (
    <section style={{
      marginTop: 22, textAlign: 'left', borderRadius: 12,
      border: `1px solid ${empty ? 'var(--accent)' : 'var(--border)'}`,
      background: empty ? 'var(--accent-dim, #eef2ff)' : 'var(--surface)',
    }}>
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open} style={{
        all: 'unset', cursor: 'pointer', boxSizing: 'border-box', width: '100%',
        display: 'flex', alignItems: 'flex-start', gap: 10, padding: '12px 14px',
      }}>
        <Package size={18} aria-hidden="true" style={{ color: 'var(--accent)', flexShrink: 0, marginTop: 1 }} />
        <span style={{ flex: 1 }}>
          <span style={{ display: 'block', fontSize: 14, fontWeight: 700, color: 'var(--text)' }}>
            {t(imported ? 'qs.stock_done_title' : empty ? 'qs.stock_missing_title' : 'qs.stock_refresh_title')}
          </span>
          <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5, marginTop: 2 }}>
            {t(imported ? 'qs.stock_done_body' : empty ? 'qs.stock_missing_body' : 'qs.stock_refresh_body', { n: count.toLocaleString() })}
          </span>
        </span>
        <ChevronDown size={16} aria-hidden="true" style={{ color: 'var(--dim)', transform: open ? 'rotate(180deg)' : undefined, transition: 'transform .2s', marginTop: 2 }} />
      </button>
      {open && (
        <div style={{ padding: '0 14px 14px' }}>
          <StockImportWizard onImported={() => {
            setImported(true)
            getStockRowCount().then(setCount).catch(() => {})
          }} />
        </div>
      )}
    </section>
  )
}
