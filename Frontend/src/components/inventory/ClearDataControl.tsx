'use client'
/**
 * "Clear stock" / "Clear suppliers" after a bad upload, and its undo.
 *
 * Admin only (the server says so too: require_verified_admin). The dialog asks
 * for the company's name, typed — a misclick cannot empty a company — and says
 * plainly what is and is not touched. The most recent clear of this kind that
 * has not been undone stays on screen with its "Undo" button, so the way back
 * survives a reload, not only a toast.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { RotateCcw, Trash2 } from 'lucide-react'
import { clearData, listDataCleanups, restoreDataCleanup, type CleanupKind, type DataCleanup } from '@/lib/api'
import { getUser } from '@/lib/auth'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import { localeFor } from '@/lib/numberLocale'
import { errorOr } from '@/lib/userFacingError'

export default function ClearDataControl({ kind, onChanged, undoOnly = false, onPendingChange }: {
  kind: CleanupKind
  onChanged: () => void
  /** Told whether a clear of this kind is waiting to be undone, so the screen
   *  around it does not describe the emptied data as never having existed. */
  onPendingChange?: (pending: boolean) => void
  /** Only the pending undo, never the clear button: for a screen that has just
   *  been emptied and shows its empty state, where the undo must still be
   *  reachable but there is nothing left to clear. */
  undoOnly?: boolean
}) {
  const { t, lang } = useLanguage()
  const { addToast } = useToast()
  const isAdmin = getUser()?.role === 'admin'
  const [company, setCompany] = useState<string | null>(null)
  const [last, setLast] = useState<DataCleanup | null>(null)
  const [open, setOpen] = useState(false)
  const [typed, setTyped] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)

  const load = useCallback(() => {
    if (!isAdmin) return
    listDataCleanups({ silent: true })
      .then(d => {
        setCompany(d.company_name)
        setLast(d.items.find(i => i.kind === kind && !i.restored_at) ?? null)
      })
      .catch(() => { /* the button still works; the server re-checks everything */ })
  }, [isAdmin, kind])
  useEffect(() => { load() }, [load])
  useEffect(() => { onPendingChange?.(last !== null) }, [last, onPendingChange])
  useEffect(() => { if (open) setTimeout(() => inputRef.current?.focus(), 0) }, [open])

  if (!isAdmin) return null
  if (undoOnly && !last) return null

  const norm = (s: string | null) => (s ?? '').trim().replace(/\s+/g, ' ').toLocaleLowerCase()
  const matches = company !== null && norm(typed) === norm(company)

  async function doClear() {
    setBusy(true); setError(null)
    try {
      const done = await clearData(kind, typed)
      setOpen(false); setTyped('')
      setLast(done)
      addToast(t(`cleanup.${kind}.done_title`), t(`cleanup.${kind}.done_body`, { n: done.row_count }), 'success')
      onChanged()
    } catch (e: any) {
      setError(errorOr(e, t('common.error')))
    } finally { setBusy(false) }
  }

  async function doRestore() {
    if (!last) return
    setBusy(true); setError(null)
    try {
      const r = await restoreDataCleanup(last.id)
      setLast(null)
      addToast(
        t('cleanup.restored_title'),
        r.skipped_count ? t('cleanup.restored_with_skips', { n: r.restored_count ?? 0, skipped: r.skipped_count })
                        : t('cleanup.restored_body', { n: r.restored_count ?? 0 }),
        'success',
      )
      onChanged()
    } catch (e: any) {
      setError(errorOr(e, t('common.error')))
    } finally { setBusy(false) }
  }

  const when = last ? new Date(last.created_at).toLocaleString(localeFor(lang), { dateStyle: 'medium', timeStyle: 'short' }) : ''

  return (
    <>
      {last && (
        <div role="status" style={{
          ...(undoOnly ? { marginBottom: 24, textAlign: 'left' as const } : {}),
          display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap', padding: '10px 14px',
          borderRadius: 10, border: '1px solid var(--border)', background: 'var(--surface)', fontSize: 13,
        }}>
          <span style={{ flex: 1, minWidth: 200, color: 'var(--text)' }}>
            {t(`cleanup.${kind}.undo_banner`, { n: last.row_count, when })}
          </span>
          <button type="button" onClick={doRestore} disabled={busy} className="confirm-btn" style={{
            display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8,
            border: '1px solid var(--border)', background: 'transparent', color: 'var(--text)',
            fontSize: 12.5, fontWeight: 600, cursor: busy ? 'wait' : 'pointer',
          }}>
            <RotateCcw size={13} aria-hidden="true" />{t('cleanup.undo')}
          </button>
        </div>
      )}

      {!undoOnly && <button type="button" onClick={() => { setOpen(true); setError(null) }} className="confirm-btn" style={{
        display: 'inline-flex', alignItems: 'center', gap: 6, padding: '7px 12px', borderRadius: 8,
        border: '1px solid var(--border)', background: 'transparent', color: '#B94A4A',
        fontSize: 12.5, fontWeight: 600, cursor: 'pointer', alignSelf: 'flex-start',
      }}>
        <Trash2 size={13} aria-hidden="true" />{t(`cleanup.${kind}.button`)}
      </button>}

      {open && (
        <div role="dialog" aria-modal="true" aria-label={t(`cleanup.${kind}.title`)} className="modal-backdrop-enter"
             onClick={() => !busy && setOpen(false)}
             onKeyDown={e => { if (e.key === 'Escape' && !busy) setOpen(false) }}
             style={{
               position: 'fixed', inset: 0, zIndex: 10000, background: 'rgba(0,0,0,0.55)', backdropFilter: 'blur(3px)',
               display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20,
             }}>
          <div onClick={e => e.stopPropagation()} className="modal-panel-enter" style={{
            background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 14, padding: 24,
            width: '100%', maxWidth: 460, boxShadow: '0 24px 60px -20px rgba(0,0,0,0.5)',
          }}>
            <h3 style={{ margin: '0 0 8px', fontSize: 16, fontWeight: 700, color: 'var(--text)' }}>{t(`cleanup.${kind}.title`)}</h3>
            <p style={{ margin: '0 0 10px', fontSize: 13.5, lineHeight: 1.55, color: 'var(--dim)' }}>{t(`cleanup.${kind}.body`)}</p>
            <p style={{ margin: '0 0 14px', fontSize: 13.5, lineHeight: 1.55, color: 'var(--dim)' }}>{t('cleanup.undo_note')}</p>
            <label style={{ display: 'block', fontSize: 13, fontWeight: 600, color: 'var(--text)', marginBottom: 6 }}>
              {t('cleanup.type_name', { name: company ?? '' })}
            </label>
            <input ref={inputRef} value={typed} onChange={e => setTyped(e.target.value)} name="cleanup-confirm"
                   autoComplete="off" spellCheck={false} aria-label={t('cleanup.type_name', { name: company ?? '' })}
                   onKeyDown={e => { if (e.key === 'Enter' && matches && !busy) doClear() }}
                   style={{ width: '100%', boxSizing: 'border-box', padding: '9px 12px', borderRadius: 9,
                            border: '1px solid var(--border)', background: 'var(--bg)', color: 'var(--text)', fontSize: 13.5 }} />
            {error && <p role="alert" style={{ margin: '10px 0 0', fontSize: 12.5, color: '#B94A4A' }}>{error}</p>}
            <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', marginTop: 18, flexWrap: 'wrap' }}>
              <button type="button" onClick={() => setOpen(false)} disabled={busy} className="confirm-btn" style={{
                padding: '9px 16px', borderRadius: 9, cursor: 'pointer', background: 'transparent',
                border: '1px solid var(--border)', color: 'var(--text)', fontSize: 13, fontWeight: 600,
              }}>{t('common.cancel')}</button>
              <button type="button" onClick={doClear} disabled={!matches || busy} className="confirm-btn" style={{
                padding: '9px 16px', borderRadius: 9, border: 'none', fontSize: 13, fontWeight: 600, color: '#fff',
                background: '#B94A4A', opacity: !matches || busy ? 0.5 : 1, cursor: !matches || busy ? 'not-allowed' : 'pointer',
              }}>{t(`cleanup.${kind}.confirm`)}</button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
