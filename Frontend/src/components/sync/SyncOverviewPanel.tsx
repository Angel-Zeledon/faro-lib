'use client'
/**
 * The sync screen's one answer: is the stock current, and is anything waiting
 * for a person? A company with a database sync, a nightly stock file and an ERP
 * pushing deltas had three places to look; this reads `/inventory-sync/overview`
 * (backend/inventory_sync/health.py), which writes nothing.
 *
 * With no sync and no stock file source it renders nothing: the screen is then
 * exactly what it was before this panel existed.
 */
import { useEffect, useRef, useState } from 'react'
import { ApiError, getSyncOverview } from '@/lib/api'
import type { SyncAttention, SyncOverview } from '@/lib/api'
import Card from '@/components/ui/Card'
import { stockReasonParams } from '@/lib/fileDropReason'
import { useErrorDetail } from '@/components/ui/States'
import { useLanguage } from '@/contexts/LanguageContext'
import { localeFor } from '@/lib/numberLocale'
import { codeOr } from '@/lib/errorMessage'

const C = { border: 'var(--border)', text: 'var(--text)', muted: 'var(--muted)',
            red: '#C0504D', amber: '#B7791F', green: '#2F855A' }
const btn: React.CSSProperties = {
  all: 'unset', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4,
  padding: '4px 10px', borderRadius: 8, fontSize: 12, fontWeight: 600,
  border: `1px solid ${C.border}`, color: C.text, whiteSpace: 'nowrap',
}
const small: React.CSSProperties = { margin: 0, fontSize: 12, color: C.muted, lineHeight: 1.5 }

const STATE_COLOR: Record<string, string> = { fresh: C.green, waiting: C.muted, attention: C.amber, blocked: C.red }
const SEVERITY_COLOR: Record<string, string> = { critical: C.red, action: C.amber, warning: C.amber, info: C.muted }
// Refreshed while the screen is open: a file can land at any minute.
const POLL_MS = 60_000

export default function SyncOverviewPanel({ refreshKey, onOpenFile, onOpenProfile }: {
  refreshKey: number
  onOpenFile: (fileId: string) => void
  onOpenProfile: (profileId: string) => void
}) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const errorRef = useRef(errorDetail)
  errorRef.current = errorDetail
  const [ov, setOv] = useState<SyncOverview | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showSources, setShowSources] = useState(false)

  useEffect(() => {
    let alive = true
    const load = () => getSyncOverview({ silent: true })
      .then(r => { if (alive) { setOv(r); setError(null) } })
      .catch(e => {
        if (!alive) return
        // A user scoped to some warehouses is refused the company-wide view by
        // design (wscope.require_company_wide): no panel, not an error.
        if (e instanceof ApiError && e.status === 403) { setOv(null); setError(null); return }
        setError(errorRef.current(e))
      })
    void load()
    const id = setInterval(load, POLL_MS)
    return () => { alive = false; clearInterval(id) }
  }, [refreshKey])

  const when = (iso: string | null | undefined) =>
    iso ? new Date(iso).toLocaleString(localeFor(lang), { dateStyle: 'medium', timeStyle: 'short' }) : t('isync.never')
  const codeText = (code: string | null | undefined, params?: Record<string, unknown> | null) => {
    if (!code) return ''
    const p = stockReasonParams(code, params, t)
    for (const key of [`filedrop.code.${code}`, `isync.code.${code}`, `errors.${code}`]) {
      const s = t(key, p)
      if (s !== key) return s
    }
    // An unknown code is never printed: one generic sentence stands in.
    return t('errors.unknown_issue')
  }

  // This summary carries only the codes, not each row's values, so a label's
  // trailing "({value})" has nothing to be filled with: it is dropped.
  const rejectLabels = (codes?: string[] | null): string => Array.from(new Set((codes || [])
    .map(c => codeOr(t, 'isync.reject.', c, 'errors.unknown_issue').replace(/\s*\([^()]*\{[^()]*\)/g, '')))).join(', ')

  // A failed read is said out loud, never shown as "all good".
  if (error && !ov) return <Card padding={14}><p role="alert" style={{ ...small, color: C.red }}>{t('isync.ov_error')} {error}</p></Card>
  if (!ov || ov.state === 'none') return null

  const describe = (a: SyncAttention): string => {
    switch (a.kind) {
      case 'held_file': return t('isync.ov_held', { file: a.file_name || '', source: a.source_name || '', reason: codeText(a.code, a.params) })
      case 'sync_blocked': return t('isync.ov_blocked', { name: a.name || '', reason: codeText(a.code) })
      case 'source_error': return t('isync.ov_source_error', { name: a.name || '', reason: codeText(a.code) })
      case 'stale': return t('isync.ov_stale', { name: a.name || '', when: when(a.data_as_of) })
      case 'rows_rejected': return t('isync.ov_rejected', { name: a.name || '', n: a.count ?? 0, codes: rejectLabels(a.codes) })
    }
  }
  const action = (a: SyncAttention) => {
    if (a.kind === 'held_file' && a.file_id)
      return <button type="button" style={btn} onClick={() => onOpenFile(a.file_id!)}>{t('isync.ov_open_file')}</button>
    if (a.profile_id)
      return <button type="button" style={btn} onClick={() => onOpenProfile(a.profile_id!)}>{t('isync.ov_open_sync')}</button>
    return null
  }

  return (
    <Card padding={16}>
      <div aria-label={t('isync.ov_title')} style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', alignItems: 'baseline' }}>
        <h2 style={{ margin: 0, fontSize: 14, fontWeight: 700 }}>
          {t('isync.ov_title')}:{' '}
          <span style={{ color: STATE_COLOR[ov.state] || C.text }}>{t(`isync.ov_state.${ov.state}`)}</span>
        </h2>
        <span style={small}>
          {ov.data_as_of ? t('isync.ov_as_of', { when: when(ov.data_as_of) }) : null}
        </span>
      </div>
      <p style={{ ...small, marginTop: 4 }}>{t(`isync.ov_hint.${ov.state}`)}</p>

      {ov.attention.length > 0 && (
        <ul style={{ listStyle: 'none', margin: '10px 0 0', padding: 0, display: 'flex', flexDirection: 'column', gap: 6 }}>
          {ov.attention.map((a, i) => (
            <li key={`${a.kind}-${a.file_id || a.profile_id || a.source_id || i}`}
                style={{ display: 'flex', justifyContent: 'space-between', gap: 10, alignItems: 'center', flexWrap: 'wrap',
                         padding: '8px 10px', borderRadius: 8, borderLeft: `3px solid ${SEVERITY_COLOR[a.severity] || C.muted}`,
                         background: 'var(--surface, rgba(0,0,0,0.02))' }}>
              <span style={{ fontSize: 12.5, minWidth: 0, overflowWrap: 'anywhere' }}>
                <strong style={{ color: SEVERITY_COLOR[a.severity] }}>{t(`isync.ov_kind.${a.kind}`)}</strong>{' · '}{describe(a)}
              </span>
              {action(a)}
            </li>
          ))}
        </ul>
      )}

      {ov.sources.length > 0 && (
        <div style={{ marginTop: 10 }}>
          <button type="button" style={{ ...btn, border: 'none', padding: 0, color: C.muted }} aria-expanded={showSources}
                  onClick={() => setShowSources(v => !v)}>
            {showSources ? '▾' : '▸'} {t('isync.ov_sources', { n: ov.sources.length })}
          </button>
          {showSources && (
            <div style={{ overflowX: 'auto', marginTop: 6 }}>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12.5 }}>
                <tbody>
                  {ov.sources.map(s => (
                    <tr key={s.id} style={{ borderTop: `1px solid ${C.border}` }}>
                      <td style={{ padding: '6px 8px 6px 0', overflowWrap: 'anywhere' }}>
                        <strong>{s.name}</strong>
                        <div style={small}>{t(`isync.ov_origin.${s.origin}`)}{s.origin_name && s.origin_name !== s.name ? ` · ${s.origin_name}` : ''}</div>
                      </td>
                      <td style={{ padding: '6px 8px' }}>
                        <span style={{ fontWeight: 700, color: s.state === 'fresh' ? C.green : s.state === 'stale' ? C.red : C.muted }}>
                          {t(`isync.ov_src_state.${s.state}`) === `isync.ov_src_state.${s.state}` ? s.state : t(`isync.ov_src_state.${s.state}`)}
                        </span>
                        {s.data_as_of && <div style={small}>{t('isync.ov_as_of', { when: when(s.data_as_of) })}</div>}
                      </td>
                      <td style={{ padding: '6px 8px', color: C.muted }}>
                        {s.last_run
                          ? t('isync.ov_last_run', { when: when(s.last_run.at), created: s.last_run.created,
                                                     updated: s.last_run.updated, rejected: s.last_run.rejected })
                          : t('isync.ov_no_run')}
                        {s.files_7d && Object.keys(s.files_7d).length > 0 && (
                          <div style={small}>{t('isync.ov_files_7d', {
                            list: Object.entries(s.files_7d).map(([k, n]) => `${n} ${t(`filedrop.file_status.${k}`)}`).join(', ') })}</div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
      {error && <p role="alert" style={{ ...small, color: C.red, marginTop: 8 }}>{t('isync.ov_error')} {error}</p>}
    </Card>
  )
}
