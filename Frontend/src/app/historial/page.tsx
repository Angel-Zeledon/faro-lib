'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { Archive, ArchiveRestore, Check, ChevronLeft, ChevronRight, History, Pencil, RotateCcw, Search, Target, X } from 'lucide-react'
import { archiveSession, getSessionLibrary, patchSession, restoreSession, retryTraining } from '@/lib/api'
import type { SessionLibraryQuery } from '@/lib/api'
import type { SessionStatus, SessionSummary } from '@/lib/types'
import { EmptyState, ErrorState, LoadingState, SkeletonTable } from '@/components/ui/States'
import Card from '@/components/ui/Card'
import ResponsiveTable, { type Column, type RowActionsContext } from '@/components/ui/ResponsiveTable'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useLanguage } from '@/contexts/LanguageContext'
import { getUser } from '@/lib/auth'
import { fmtNum, localeFor } from '@/lib/numberLocale'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import { trainingFailureText } from '@/lib/trainingFailure'
import { useTenantFacts, has } from '@/hooks/useTenantFacts'
import type { StatusTone } from '@/components/mobile'

// The sessions library. Every session the tenant ever trained is here, for as
// long as the account exists: nothing expires, and "archive" hides a run from
// the working list without erasing it (it can be restored). Search, filters,
// sort and paging run on the server, so hundreds of runs stay quick.

const PAGE_SIZE = 25

/** Run status on the phone cards — the same reading as the desktop badge. */
const STATUS_TONE: Record<string, StatusTone> = {
  COMPLETED: 'success', FAILED: 'danger', CANCELLED: 'danger', RUNNING: 'warning', QUEUED: 'warning',
}

const C = {
  surface: 'var(--surface)', border: 'var(--border)',
  text: 'var(--text)', dim: 'var(--dim)', muted: 'var(--muted)',
  accent: 'var(--accent)',
}

const STATUS_COLORS: Record<string, { bg: string; fg: string }> = {
  COMPLETED: { bg: 'rgba(16,185,129,0.12)', fg: '#2E8B62' },
  FAILED:    { bg: 'rgba(192,80,77,0.12)',  fg: '#C0504D' },
  CANCELLED: { bg: 'rgba(192,80,77,0.08)',  fg: '#D07878' },
  RUNNING:   { bg: 'rgba(183,121,31,0.12)', fg: '#B7791F' },
  QUEUED:    { bg: 'rgba(183,121,31,0.08)', fg: '#B7791F' },
}
const DEFAULT_STATUS_COLOR = { bg: 'rgba(148,163,184,0.12)', fg: 'var(--dim)' }

function StatusBadge({ status }: { status: SessionStatus }) {
  const { t } = useLanguage()
  const c = STATUS_COLORS[status] ?? DEFAULT_STATUS_COLOR
  return (
    <span style={{
      fontSize: 11, fontWeight: 700, padding: '3px 10px', borderRadius: 20,
      background: c.bg, color: c.fg, whiteSpace: 'nowrap',
    }}>
      {t(`sessions.status_${status}`)}
    </span>
  )
}

function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span style={{
      fontSize: 10, fontWeight: 700, padding: '2px 7px', borderRadius: 10, marginLeft: 6,
      background: 'rgba(148,163,184,0.16)', color: 'var(--dim)', whiteSpace: 'nowrap',
      verticalAlign: 'middle',
    }}>{children}</span>
  )
}

// Explicit resets, not `all: unset`: that also wipes the focus ring. Pair with
// className="tap" so the button is 44px below 1280.
const iconBtnStyle: React.CSSProperties = {
  appearance: 'none', background: 'transparent', border: 0, margin: 0, font: 'inherit',
  boxSizing: 'border-box', cursor: 'pointer', padding: 5, borderRadius: 6,
  color: 'var(--dim)', display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
}

const fieldStyle: React.CSSProperties = {
  padding: '7px 10px', borderRadius: 8, border: `1px solid ${C.border}`,
  background: C.surface, color: C.text, fontSize: 13, minHeight: 34, boxSizing: 'border-box',
}

type Scope = 'active' | 'archived' | 'all'
type StatusFilter = 'all' | 'COMPLETED' | 'FAILED' | 'IN_PROGRESS' | 'DRAFT'
const STATUS_GROUPS: Record<StatusFilter, string[] | undefined> = {
  all: undefined,
  COMPLETED: ['COMPLETED'],
  FAILED: ['FAILED', 'CANCELLED'],
  IN_PROGRESS: ['QUEUED', 'RUNNING'],
  DRAFT: ['DRAFT', 'DATASET_LOADED', 'INSPECTED', 'COLUMNS_CONFIGURED', 'FEATURES_CONFIGURED', 'MODELS_CONFIGURED'],
}
type SortKey = 'newest' | 'oldest' | 'name' | 'accuracy' | 'accuracy_low'
const SORTS: Record<SortKey, Pick<SessionLibraryQuery, 'sort' | 'order'>> = {
  newest: { sort: 'created_at', order: 'desc' },
  oldest: { sort: 'created_at', order: 'asc' },
  name: { sort: 'name', order: 'asc' },
  accuracy: { sort: 'accuracy', order: 'desc' },
  accuracy_low: { sort: 'accuracy', order: 'asc' },
}

export default function SessionsHistoryPage() {
  const { t, lang } = useLanguage()
  // Comparing a forecast with reality only means something once there are two
  // finished runs to tell apart (docs/simplicity-audit.md R3).
  const canCompareReality = has(useTenantFacts().completedSessions, 2)
  const router   = useRouter()
  const confirm  = useConfirm()
  const user     = getUser()
  const canEdit  = user?.role === 'admin' || user?.role === 'analyst'

  const [items,     setItems]     = useState<SessionSummary[]>([])
  const [total,     setTotal]     = useState(0)
  const [loading,   setLoading]   = useState(true)
  const [error,     setError]     = useState<unknown>(null)
  // Filters (server-side). `search` is what the box shows, `q` what was sent.
  const [search,    setSearch]    = useState('')
  const [q,         setQ]         = useState('')
  const [scope,     setScope]     = useState<Scope>('active')
  const [statusF,   setStatusF]   = useState<StatusFilter>('all')
  const [sortKey,   setSortKey]   = useState<SortKey>('newest')
  const [page,      setPage]      = useState(0)
  // Inline rename state — one row at a time.
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editName,  setEditName]  = useState('')
  const [editInSheet, setEditInSheet] = useState(false)
  const [saving,    setSaving]    = useState(false)
  const phone = useBreakpoint() === 'phone'
  // The failed run being re-queued, so its button cannot be pressed twice.
  const [retryingId, setRetryingId] = useState<string | null>(null)

  // Typing waits a beat before it hits the server, and goes back to page one.
  useEffect(() => {
    const h = setTimeout(() => { setQ(search); setPage(0) }, 300)
    return () => clearTimeout(h)
  }, [search])

  const reqSeq = useRef(0)
  const load = useCallback(async (initial = false) => {
    const seq = ++reqSeq.current
    if (initial) setLoading(true)
    setError(null)
    try {
      const r = await getSessionLibrary({
        skip: page * PAGE_SIZE, limit: PAGE_SIZE, q, archived: scope,
        status: STATUS_GROUPS[statusF], ...SORTS[sortKey],
      })
      if (seq !== reqSeq.current) return   // a newer request owns the screen
      setItems(r.items)
      setTotal(r.total)
      // The last page emptied (an archive, a narrower filter): step back.
      if (r.items.length === 0 && r.total > 0 && page > 0) setPage(p => p - 1)
    } catch (e: unknown) {
      if (seq === reqSeq.current) setError(e)
    } finally {
      if (seq === reqSeq.current && initial) setLoading(false)
    }
  }, [page, q, scope, statusF, sortKey])

  useEffect(() => { load(true) }, [load])

  // `inSheet`: the rename input lives in the detail sheet (always on a phone,
  // and when started from the sheet on a tablet), so the name cell must not
  // mount a second one behind it.
  const startRename = (s: SessionSummary, inSheet = false) => {
    setEditingId(s.session_id)
    setEditName(s.name)
    setEditInSheet(inSheet)
  }

  const cancelRename = () => { setEditingId(null); setEditName(''); setEditInSheet(false) }

  const saveRename = async () => {
    if (!editingId || saving) return
    const name = editName.trim()
    const current = items.find(i => i.session_id === editingId)
    if (!name || !current || name === current.name) { cancelRename(); return }
    setSaving(true)
    try {
      // The API interceptor already toasts failures (403 for viewers, etc.).
      await patchSession(editingId, { name })
      setItems(prev => prev.map(i => (i.session_id === editingId ? { ...i, name } : i)))
      cancelRename()
    } catch {
      // Keep the editor open so the user can retry or cancel.
    } finally {
      setSaving(false)
    }
  }

  // Archiving is deliberate (a confirmation that says what it does and does
  // not do) and recorded in the activity log by the server. Nothing is erased.
  const archive = async (s: SessionSummary) => {
    const okToArchive = await confirm({
      title: t('sessions.archive_title'),
      message: t('sessions.archive_msg', { name: s.name }),
      confirmLabel: t('sessions.archive_action'),
    })
    if (!okToArchive) return false
    try {
      await archiveSession(s.session_id)
    } catch { return false }   // the interceptor already told the user why
    load()
    return true
  }

  const restore = async (s: SessionSummary) => {
    try {
      await restoreSession(s.session_id)
    } catch { return false }   // e.g. at the plan's ceiling: the message says so
    load()
    return true
  }

  // A failed run goes back in the queue as it was: same settings, same file.
  // It counts as one of the day's trainings, hence the confirmation. A refusal
  // (the day's trainings spent, the data gate, no longer FAILED) is toasted by
  // the API interceptor from the backend's error code.
  const retry = async (s: SessionSummary) => {
    if (retryingId) return
    const okToRetry = await confirm({
      title: t('sessions.retry_title'),
      message: t('sessions.retry_msg', { name: s.name }),
      confirmLabel: t('sessions.retry_action'),
    })
    if (!okToRetry) return
    setRetryingId(s.session_id)
    try {
      await retryTraining(s.session_id)
    } catch {
      return   // the interceptor already told the user why
    } finally {
      setRetryingId(null)
    }
    // The row shows its new state at once; the reload then brings the server's.
    setItems(prev => prev.map(i => (i.session_id === s.session_id
      ? { ...i, status: 'QUEUED' as SessionStatus, failure_reason: null } : i)))
    load()
  }

  const openResults = (s: SessionSummary) => {
    if (s.status !== 'COMPLETED') return
    router.push(`/pronosticos?session=${encodeURIComponent(s.session_id)}`)
  }
  const openAccuracy = (s: SessionSummary) =>
    router.push(`/precision?session=${encodeURIComponent(s.session_id)}`)

  const fmtDate = (iso: string) => {
    const d = new Date(iso)
    return isNaN(d.getTime()) ? '—' : d.toLocaleDateString(localeFor(lang), {
      year: 'numeric', month: 'short', day: 'numeric',
    })
  }

  const granularityLabel = (g: string | null) => {
    if (!g) return '—'
    const key = `sessions.granularity_${g.toLowerCase()}`
    const label = t(key)
    return label === key ? g : label
  }

  const accuracyLabel = (s: SessionSummary) =>
    s.accuracy == null ? '—' : `${fmtNum(Math.max(0, s.accuracy) * 100, { maximumFractionDigits: 1 })}%`
  // Two names and a "+N": the full list is in the tooltip and the phone sheet.
  const modelsLabel = (s: SessionSummary, full = false) =>
    !s.models || !s.models.length ? '—'
      : full || s.models.length <= 2 ? s.models.join(', ')
      : `${s.models.slice(0, 2).join(', ')} +${s.models.length - 2}`

  const filtersActive = q.trim() !== '' || statusF !== 'all' || scope !== 'active'
  const lastPage = Math.max(0, Math.ceil(total / PAGE_SIZE) - 1)
  const from = total === 0 ? 0 : page * PAGE_SIZE + 1
  const to = Math.min(total, page * PAGE_SIZE + items.length)

  const resetFilters = () => {
    setSearch(''); setQ(''); setScope('active'); setStatusF('all'); setPage(0)
  }

  const toolbar = (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
      <label style={{ position: 'relative', flex: '1 1 220px', maxWidth: 360 }}>
        <Search size={14} aria-hidden="true"
                style={{ position: 'absolute', left: 10, top: 10, color: C.dim }} />
        <input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder={t('sessions.search_placeholder')}
          aria-label={t('sessions.search_placeholder')}
          style={{ ...fieldStyle, width: '100%', paddingLeft: 30 }}
        />
      </label>
      <select value={statusF} aria-label={t('sessions.filter_status')}
              onChange={e => { setStatusF(e.target.value as StatusFilter); setPage(0) }} style={fieldStyle}>
        <option value="all">{t('sessions.filter_status_all')}</option>
        <option value="COMPLETED">{t('sessions.status_COMPLETED')}</option>
        <option value="IN_PROGRESS">{t('sessions.filter_status_in_progress')}</option>
        <option value="FAILED">{t('sessions.filter_status_failed')}</option>
        <option value="DRAFT">{t('sessions.filter_status_draft')}</option>
      </select>
      <select value={scope} aria-label={t('sessions.filter_scope')}
              onChange={e => { setScope(e.target.value as Scope); setPage(0) }} style={fieldStyle}>
        <option value="active">{t('sessions.scope_active')}</option>
        <option value="archived">{t('sessions.scope_archived')}</option>
        <option value="all">{t('sessions.scope_all')}</option>
      </select>
      <select value={sortKey} aria-label={t('sessions.sort_label')}
              onChange={e => { setSortKey(e.target.value as SortKey); setPage(0) }} style={fieldStyle}>
        <option value="newest">{t('sessions.sort_newest')}</option>
        <option value="oldest">{t('sessions.sort_oldest')}</option>
        <option value="name">{t('sessions.sort_name')}</option>
        <option value="accuracy">{t('sessions.sort_accuracy_high')}</option>
        <option value="accuracy_low">{t('sessions.sort_accuracy_low')}</option>
      </select>
    </div>
  )

  const pager = total > PAGE_SIZE && (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10,
                  fontSize: 12, color: C.dim, flexWrap: 'wrap' }}>
      <span data-testid="sessions-range">{t('sessions.pager_range', { from, to, total })}</span>
      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
        <button className="btn-secondary" style={{ ...fieldStyle, cursor: page === 0 ? 'not-allowed' : 'pointer', opacity: page === 0 ? 0.5 : 1 }}
                disabled={page === 0} onClick={() => setPage(p => Math.max(0, p - 1))}
                aria-label={t('sessions.pager_prev')}>
          <ChevronLeft size={14} aria-hidden="true" />
        </button>
        <span>{t('sessions.pager_page', { page: page + 1, pages: lastPage + 1 })}</span>
        <button className="btn-secondary" style={{ ...fieldStyle, cursor: page >= lastPage ? 'not-allowed' : 'pointer', opacity: page >= lastPage ? 0.5 : 1 }}
                disabled={page >= lastPage} onClick={() => setPage(p => Math.min(lastPage, p + 1))}
                aria-label={t('sessions.pager_next')}>
          <ChevronRight size={14} aria-hidden="true" />
        </button>
      </span>
    </div>
  )

  // One definition, three layouts (components/ui/ResponsiveTable): every
  // column on desktop; name, status, dataset, date and accuracy on a tablet
  // (the rest one tap away, the name pinned); a card on a phone.
  const columns: Column<SessionSummary>[] = [
    {
      id: 'name', header: t('sessions.col_name'), priority: 1, card: 'title', sticky: true,
      style: { fontWeight: 600, minWidth: 180 },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.name' : undefined }),
      cardCell: s => s.name,
      cell: s => editingId === s.session_id && !editInSheet ? (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}
              onClick={e => e.stopPropagation()}>
          <input
            autoFocus
            value={editName}
            onChange={e => setEditName(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter') saveRename()
              if (e.key === 'Escape') cancelRename()
            }}
            aria-label={t('sessions.rename_action')}
            disabled={saving}
            style={{
              background: 'transparent', border: `1px solid ${C.accent}`,
              borderRadius: 6, padding: '4px 8px', fontSize: 13,
              color: C.text, width: 200, outline: 'none',
            }}
          />
          <button onClick={saveRename} disabled={saving}
                  title={t('sessions.rename_save')} className="tap" style={{ ...iconBtnStyle, color: '#2E8B62' }}>
            <Check size={14} />
          </button>
          <button onClick={cancelRename} disabled={saving}
                  title={t('sessions.rename_cancel')} className="tap" style={iconBtnStyle}>
            <X size={14} />
          </button>
        </span>
      ) : (
        <>
          {s.name}
          {s.is_backtest && <Tag>{t('sessions.tag_backtest')}</Tag>}
          {s.archived_at && <Tag>{t('sessions.tag_archived')}</Tag>}
        </>
      ),
    },
    {
      id: 'status', header: t('sessions.col_status'), priority: 1, card: 'status',
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.status' : undefined }),
      cardCell: s => t(`sessions.status_${s.status}`),
      cell: s => (
        <>
          <StatusBadge status={s.status} />
          {/* A bare "Fallida" left the buyer with nothing to act on:
              the reason was in the job all along. */}
          {s.status === 'FAILED' && s.failure_reason && (
            <div style={{ marginTop: 4, fontSize: 11, color: C.dim, maxWidth: 280,
                          whiteSpace: 'normal', lineHeight: 1.35 }}>
              <span style={{ color: C.muted }}>
                {t('sessions.failure_detail_label')}{' '}
              </span>
              {trainingFailureText(s.failure_reason, t)}
            </div>
          )}
        </>
      ),
    },
    {
      id: 'dataset', header: t('sessions.col_dataset'), priority: 2, card: 'subtitle',
      style: { color: C.muted, whiteSpace: 'nowrap' },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.dataset' : undefined }),
      cardCell: s => `${s.dataset_filename ?? s.dataset_name ?? '—'} · ${fmtDate(s.created_at)}${s.archived_at ? ` · ${t('sessions.tag_archived')}` : ''}`,
      cell: s => s.dataset_filename ?? s.dataset_name ?? '—',
    },
    {
      id: 'created', header: t('sessions.col_created'), priority: 2,
      style: { color: C.muted, whiteSpace: 'nowrap' },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.created' : undefined }),
      cell: s => fmtDate(s.created_at),
    },
    {
      id: 'horizon', header: t('sessions.col_horizon'), priority: 3,
      style: { color: C.muted },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.horizon' : undefined }),
      cell: s => s.horizon ?? '—',
    },
    {
      id: 'granularity', header: t('sessions.col_granularity'), priority: 3,
      style: { color: C.muted },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.granularity' : undefined }),
      cell: s => granularityLabel(s.granularity),
    },
    {
      id: 'skus', header: t('sessions.col_skus'), priority: 3, card: 'valueCaption',
      style: { color: C.muted },
      cellProps: (_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.skus' : undefined }),
      cardCell: s => s.accuracy != null ? t('sessions.col_accuracy') : t('sessions.col_skus'),
      cell: s => s.sku_count ?? '—',
    },
    {
      id: 'accuracy', header: t('sessions.col_accuracy'), priority: 2, card: 'value',
      style: { color: C.text, fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' },
      cellProps: () => ({ title: t('sessions.accuracy_hint') }),
      cardCell: s => s.accuracy != null ? accuracyLabel(s) : (s.sku_count ?? '—'),
      cell: s => accuracyLabel(s),
    },
    {
      id: 'models', header: t('sessions.col_models'), priority: 3,
      style: { color: C.muted, maxWidth: 150, whiteSpace: 'normal', fontSize: 12 },
      cellProps: s => ({ title: modelsLabel(s, true) }),
      cell: s => modelsLabel(s),
    },
  ]

  // The row's buttons: the pinned last cell on a tablet or desktop, under the
  // card on a phone (components/ui/ResponsiveTable `rowActions`).
  const rowActions = (s: SessionSummary, idx: number, { tier, openDetail }: RowActionsContext) => {
    const isEditing = editingId === s.session_id
    const archived = !!s.archived_at
    return (
      <>
          {s.status === 'COMPLETED' && canCompareReality && (
            <button className="tap" onClick={() => openAccuracy(s)} title={t('sessions.compare_reality')}
                    aria-label={t('sessions.compare_reality')} style={iconBtnStyle}>
              <Target size={14} />
            </button>
          )}
          {canEdit && !isEditing && s.status === 'FAILED' && !archived && (
            <button className="tap" onClick={() => retry(s)}
                    disabled={retryingId === s.session_id}
                    title={t('sessions.retry_action')}
                    aria-label={t('sessions.retry_action')}
                    aria-busy={retryingId === s.session_id}
                    style={{
                      ...iconBtnStyle,
                      opacity: retryingId === s.session_id ? 0.4 : 1,
                      cursor: retryingId === s.session_id ? 'progress' : 'pointer',
                    }}>
              <RotateCcw size={14} />
            </button>
          )}
          {canEdit && !isEditing && (
            <>
              <button className="tap" data-voice-opens onClick={() => {
                        // A phone card has no room for an inline input: rename in the sheet.
                        if (tier === 'phone') { startRename(s, true); openDetail() } else startRename(s)
                      }}
                      data-tour={idx === 0 ? 'ses.rename' : undefined}
                      title={t('sessions.rename_action')}
                      aria-label={t('sessions.rename_action')} style={iconBtnStyle}>
                <Pencil size={14} />
              </button>
              {archived ? (
                <button className="tap" onClick={() => restore(s)}
                        title={t('sessions.restore_action')}
                        aria-label={t('sessions.restore_action')} style={iconBtnStyle}>
                  <ArchiveRestore size={14} />
                </button>
              ) : (
                <button
                  className="tap"
                  onClick={() => archive(s)}
                  data-tour={idx === 0 ? 'ses.delete' : undefined}
                  disabled={s.status === 'RUNNING' || s.status === 'QUEUED'}
                  title={s.status === 'RUNNING' || s.status === 'QUEUED'
                    ? t('sessions.archive_running_hint')
                    : t('sessions.archive_action')}
                  aria-label={t('sessions.archive_action')}
                  style={{
                    ...iconBtnStyle,
                    opacity: s.status === 'RUNNING' || s.status === 'QUEUED' ? 0.4 : 1,
                    cursor: s.status === 'RUNNING' || s.status === 'QUEUED' ? 'not-allowed' : 'pointer',
                  }}
                >
                  <Archive size={14} />
                </button>
              )}
            </>
          )}
      </>
    )
  }

  // The detail sheet (phone card tap, tablet "Ver detalle"): every column, the
  // failure reason, and what a run can be asked to do as full-width buttons.
  const renderDetail = (d: SessionSummary, { close }: { close: () => void }) => {
    const renaming = editingId === d.session_id
    const inFlight = d.status === 'RUNNING' || d.status === 'QUEUED'
    const row = (label: string, value: React.ReactNode) => (
      <div style={{
        display: 'flex', justifyContent: 'space-between', gap: 12, padding: '10px 0',
        borderBottom: `1px solid ${C.border}`, fontSize: 14,
      }}>
        <span style={{ color: C.dim, flexShrink: 0 }}>{label}</span>
        <span style={{ color: C.text, textAlign: 'right', minWidth: 0, overflowWrap: 'anywhere' }}>{value}</span>
      </div>
    )
    const footer = !renaming ? (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, width: '100%' }}>
        {d.status === 'COMPLETED' && (
          <button className="mobile-btn mobile-btn-primary" style={{ flex: 'none', width: '100%' }}
                  onClick={() => openResults(d)}>
            {t('sessions.view_results')}
          </button>
        )}
        {d.status === 'COMPLETED' && canCompareReality && (
          <button className="mobile-btn mobile-btn-secondary" style={{ flex: 'none', width: '100%' }}
                  onClick={() => openAccuracy(d)}>
            <Target size={16} aria-hidden="true" /> {t('sessions.compare_reality')}
          </button>
        )}
        {canEdit && d.status === 'FAILED' && !d.archived_at && (
          <button className="mobile-btn mobile-btn-primary" style={{ flex: 'none', width: '100%' }}
                  disabled={retryingId === d.session_id}
                  aria-busy={retryingId === d.session_id}
                  onClick={() => retry(d)}>
            <RotateCcw size={16} aria-hidden="true" /> {t('sessions.retry_action')}
          </button>
        )}
        {canEdit && (
          <div style={{ display: 'flex', gap: 8 }}>
            <button className="mobile-btn mobile-btn-secondary" data-voice-opens onClick={() => startRename(d, true)}>
              <Pencil size={16} aria-hidden="true" /> {t('sessions.rename_action')}
            </button>
            {d.archived_at ? (
              <button className="mobile-btn mobile-btn-secondary"
                      onClick={async () => { if (await restore(d)) close() }}>
                <ArchiveRestore size={16} aria-hidden="true" /> {t('sessions.restore_action')}
              </button>
            ) : (
              <button className="mobile-btn mobile-btn-secondary" disabled={inFlight}
                      onClick={async () => { if (await archive(d)) close() }}>
                <Archive size={16} aria-hidden="true" /> {t('sessions.archive_action')}
              </button>
            )}
          </div>
        )}
        {canEdit && inFlight && (
          <div style={{ fontSize: 12.5, color: C.dim }}>{t('sessions.archive_running_hint')}</div>
        )}
      </div>
    ) : (
      <div style={{ display: 'flex', gap: 8, width: '100%' }}>
        <button className="mobile-btn mobile-btn-secondary" onClick={cancelRename} disabled={saving}>
          {t('sessions.rename_cancel')}
        </button>
        <button className="mobile-btn mobile-btn-primary" onClick={saveRename} disabled={saving || !editName.trim()}>
          <Check size={16} aria-hidden="true" /> {t('sessions.rename_save')}
        </button>
      </div>
    )
    return {
      title: d.name,
      footer,
      body: (
        <div>
          {renaming && (
            <label style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 12, fontSize: 13, color: C.muted }}>
              {t('sessions.rename_action')}
              <input
                autoFocus
                value={editName}
                onChange={e => setEditName(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter') saveRename() }}
                enterKeyHint="done"
                disabled={saving}
                className="form-input"
                style={{ fontSize: 16, minHeight: 44, boxSizing: 'border-box', width: '100%' }}
              />
            </label>
          )}
          {row(t('sessions.col_status'), <StatusBadge status={d.status} />)}
          {d.archived_at && row(t('sessions.tag_archived'), fmtDate(d.archived_at))}
          {d.is_backtest && row(t('sessions.tag_backtest'),
            t('sessions.backtest_periods', { n: d.backtest_holdout_periods ?? '—' }))}
          {d.status === 'FAILED' && d.failure_reason && (
            <div style={{
              padding: '10px 0', borderBottom: `1px solid ${C.border}`, fontSize: 13,
              color: C.dim, lineHeight: 1.45, overflowWrap: 'anywhere',
            }}>
              <span style={{ color: C.muted }}>{t('sessions.failure_detail_label')} </span>
              {trainingFailureText(d.failure_reason, t)}
            </div>
          )}
          {row(t('sessions.col_dataset'), d.dataset_filename ?? d.dataset_name ?? '—')}
          {row(t('sessions.col_created'), fmtDate(d.created_at))}
          {row(t('sessions.col_horizon'), d.horizon ?? '—')}
          {row(t('sessions.col_granularity'), granularityLabel(d.granularity))}
          {row(t('sessions.col_skus'), d.sku_count ?? '—')}
          {row(t('sessions.col_accuracy'), accuracyLabel(d))}
          {row(t('sessions.col_models'), modelsLabel(d, true))}
        </div>
      ),
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

      {/* The top bar already names the screen: only the one-line purpose. */}
      <p style={{ margin: 0, fontSize: 12, color: C.dim }}>{t('sessions.page_subtitle')}</p>

      <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.5 }}>{t('sessions.permanent_note')}</div>

      {toolbar}

      {loading ? (
        <Card padding={8}>
          <LoadingState label={t('common.loading')}>
            <SkeletonTable rows={6} columns={phone ? 1 : 8} />
          </LoadingState>
        </Card>
      ) : error ? (
        <ErrorState error={error} onRetry={() => load(true)} />
      ) : items.length === 0 ? (
        filtersActive ? (
          <EmptyState
            icon={<Search size={22} />}
            title={t('sessions.no_matches_title')}
            body={t('sessions.no_matches_hint')}
            actions={[{ label: t('sessions.clear_filters'), onClick: resetFilters }]}
          />
        ) : (
          <EmptyState
            icon={<History size={22} />}
            title={t('sessions.empty_title')}
            body={t('sessions.empty_hint')}
            actions={[{ label: t('hoy.empty_cta_primary'), href: '/ventas' }]}
          />
        )
      ) : (
        <>
          {(() => {
            const list = (
              <ResponsiveTable
                rows={items}
                getKey={s => s.session_id}
                columns={columns}
                caption={t('sessions.page_title')}
                hintKey="historial"
                statusTone={s => STATUS_TONE[s.status] ?? 'neutral'}
                onRowOpen={s => { if (editingId !== s.session_id) openResults(s) }}
                rowActions={rowActions}
                actionsCellProps={(_s, idx) => ({ 'data-tour': idx === 0 ? 'ses.actions' : undefined })}
                renderDetail={renderDetail}
                onDetailClose={cancelRename}
                rowProps={(s, idx) => ({
                  'data-voice-scope': s.name,
                  'data-tour': idx === 0 ? 'ses.row' : undefined,
                  'data-archived': s.archived_at ? 'true' : undefined,
                  title: s.status === 'COMPLETED' ? t('sessions.view_results') : undefined,
                  style: {
                    cursor: s.status === 'COMPLETED' && editingId !== s.session_id ? 'pointer' : 'default',
                    opacity: s.archived_at ? 0.72 : 1,
                  },
                })}
              />
            )
            return phone ? list : <Card padding={0} overflow="auto">{list}</Card>
          })()}
          {pager}
        </>
      )}
    </div>
  )
}
