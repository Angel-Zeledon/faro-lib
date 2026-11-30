'use client'
/**
 * "Keep sales up to date" on a database connection (owner's request, 2026-11-09).
 *
 * Before this, sales from a database reached a forecast only as a one-off copy
 * ("Usar como dataset"), and every refresh was a NEW dataset made from a full
 * re-read. The backend (backend/sales_sync/) now loads the saved query once into
 * ONE dataset and, every interval, re-reads only the last days and swaps them in,
 * so new sales, corrections and cancellations all arrive. New sales wake the
 * forecast (a re-forecast from the stored models).
 *
 * This card is the whole surface: start it, see whether it is up to date and why
 * not, run it now, change how often / how far back, pause or stop it.
 */
import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, CheckCircle2, AlertTriangle, PauseCircle } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/contexts/ToastContext'
import { translateErrorParts } from '@/lib/errorMessage'
import {
  ApiError, createSalesSync, deleteSalesSync, getDataSource, getSalesSync, runSalesSync,
  updateSalesSync, type SalesSync,
} from '@/lib/api'
import type { DataSource } from '@/lib/types'

const C = {
  border: 'var(--border)', border2: 'var(--border2, var(--border))', text: 'var(--text)',
  muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)', surface: 'var(--surface)',
  green: 'var(--green, #16a34a)', danger: 'var(--danger)', warn: 'var(--warning, #b45309)',
}

const INTERVALS = [60, 180, 360, 720, 1440] as const
const WINDOWS = [3, 7, 14, 30, 60, 90] as const

export default function SalesSyncCard({ sourceId, sourceName, hasSavedQuery, columns, canEdit, onDatasetCreated }: {
  sourceId: string
  sourceName: string
  /** The sync reads the SAVED query: without one there is nothing to start. */
  hasSavedQuery: boolean
  /** Columns of the result on screen, offered as the date column. */
  columns?: string[]
  canEdit: boolean
  /** The dataset the sync loads (or changes) is put in the sources list at once. */
  onDatasetCreated?: (ds: DataSource) => void
}) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const confirm = useConfirm()
  const { addToast } = useToast()
  const [sync, setSync] = useState<SalesSync | null | undefined>(undefined)
  const [busy, setBusy] = useState<'start' | 'run' | 'save' | 'stop' | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [loadErr, setLoadErr] = useState<string | null>(null)
  // Set-up choices (before a sync exists).
  const [dateCol, setDateCol] = useState('')
  const [askedColumns, setAskedColumns] = useState<string[] | null>(null)
  const [interval, setIntervalMin] = useState<number>(360)
  const [windowDays, setWindowDays] = useState<number>(14)
  const [reforecast, setReforecast] = useState(true)

  const load = useCallback(async () => {
    setLoadErr(null)
    try { setSync(await getSalesSync(sourceId)) }
    catch (e) { setLoadErr(errorDetail(e)); setSync(null) }
  }, [sourceId, errorDetail])
  useEffect(() => { void load() }, [load])

  const when = (iso: string | null) => iso
    ? new Date(iso).toLocaleString(lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es', {
      day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
    : '—'
  const day = (iso: string | null) => iso
    ? new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString(
      lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es', { day: 'numeric', month: 'short', year: 'numeric' })
    : '—'
  const everyLabel = (m: number) => t(`salessync.every_${m}`)

  const start = async () => {
    setBusy('start'); setErr(null)
    try {
      const created = await createSalesSync(sourceId, {
        date_column: dateCol || undefined, interval_minutes: interval, window_days: windowDays,
        reforecast_on_change: reforecast, name: t('salessync.dataset_name', { name: sourceName }),
      })
      setSync(created); setAskedColumns(null)
      try { onDatasetCreated?.(await getDataSource(created.dataset_id)) } catch { /* list refresh only */ }
      addToast(t('salessync.started_title'), t('salessync.started_body'), 'success')
    } catch (e) {
      // The headers did not say which column is the date: ask, with the
      // query's own columns, instead of failing.
      if (e instanceof ApiError && (e.code === 'sales_sync_date_column_unknown'
          || e.code === 'sales_sync_date_column_missing')) {
        const cols = String(e.params.columns || '').split(',').map(s => s.trim()).filter(Boolean)
        if (cols.length) setAskedColumns(cols)
      }
      setErr(errorDetail(e))
    } finally { setBusy(null) }
  }

  const runNow = async () => {
    setBusy('run'); setErr(null)
    try {
      const out = await runSalesSync(sourceId)
      setSync(out.sync)
      if (out.run.error) setErr(null)       // the failure is shown from the sync's own state
      else if (out.run.changed) {
        // The dataset's row count and the connection's card both moved.
        try { onDatasetCreated?.(await getDataSource(out.sync.dataset_id)) } catch { /* list refresh only */ }
        const woke = out.run.reforecast
        addToast(t('salessync.run_changed_title'),
          woke && (woke.woken > 0 || woke.created)
            ? t('salessync.run_changed_reforecast') : t('salessync.run_changed_body'), 'success')
      } else addToast(t('salessync.run_same_title'), t('salessync.run_same_body'), 'info')
    } catch (e) { setErr(errorDetail(e)) }
    finally { setBusy(null) }
  }

  const change = async (body: Parameters<typeof updateSalesSync>[1]) => {
    setBusy('save'); setErr(null)
    try { setSync(await updateSalesSync(sourceId, body)) }
    catch (e) { setErr(errorDetail(e)) }
    finally { setBusy(null) }
  }

  const stop = async () => {
    if (!(await confirm({
      title: t('salessync.stop_confirm_title'),
      message: t('salessync.stop_confirm_body'),
      confirmLabel: t('salessync.stop'),
      danger: true,
    }))) return
    setBusy('stop'); setErr(null)
    try { await deleteSalesSync(sourceId); setSync(null) }
    catch (e) { setErr(errorDetail(e)) }
    finally { setBusy(null) }
  }

  const select: React.CSSProperties = {
    padding: '6px 8px', borderRadius: 7, border: `1px solid ${C.border2}`, background: 'var(--bg, transparent)',
    color: C.text, fontSize: 12.5, minHeight: 32,
  }
  const btn = (primary = false): React.CSSProperties => ({
    padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5,
    border: primary ? 'none' : `1px solid ${C.border2}`,
    background: primary ? C.accent : 'transparent', color: primary ? '#fff' : C.muted,
    cursor: busy ? 'wait' : 'pointer', opacity: busy ? 0.7 : 1, minHeight: 34,
  })
  const label: React.CSSProperties = { display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: C.muted, fontWeight: 600 }

  if (sync === undefined) return null

  // ── Not synced yet: what it does, and the three choices. ──
  if (!sync) {
    const dateOptions = askedColumns ?? columns ?? []
    return (
      <section aria-labelledby={`salessync-${sourceId}`} style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: '12px 14px', marginBottom: 12, background: C.surface }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
          <RefreshCw size={15} aria-hidden="true" style={{ color: C.accent, marginTop: 2 }} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div id={`salessync-${sourceId}`} style={{ fontSize: 13.5, fontWeight: 700, color: C.text }}>{t('salessync.title')}</div>
            <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5 }}>{t('salessync.body')}</div>
          </div>
        </div>
        {loadErr && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{loadErr}</div>}
        {!hasSavedQuery ? (
          <div style={{ fontSize: 12.5, color: C.dim, marginTop: 10 }}>{t('salessync.needs_saved_query')}</div>
        ) : !canEdit ? (
          <div style={{ fontSize: 12.5, color: C.dim, marginTop: 10 }}>{t('salessync.viewer_note')}</div>
        ) : (
          <>
            <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 12, alignItems: 'flex-end' }}>
              <label style={label}>
                {t('salessync.date_column')}
                <select value={dateCol} onChange={e => setDateCol(e.target.value)} style={select}
                  aria-invalid={!!askedColumns && !dateCol}>
                  <option value="">{askedColumns ? t('salessync.choose_column') : t('salessync.detect_column')}</option>
                  {dateOptions.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
              </label>
              <label style={label}>
                {t('salessync.interval')}
                <select value={interval} onChange={e => setIntervalMin(Number(e.target.value))} style={select}>
                  {INTERVALS.map(m => <option key={m} value={m}>{everyLabel(m)}</option>)}
                </select>
              </label>
              <label style={label}>
                {t('salessync.window')}
                <select value={windowDays} onChange={e => setWindowDays(Number(e.target.value))} style={select}>
                  {WINDOWS.map(d => <option key={d} value={d}>{t('salessync.window_days', { n: d })}</option>)}
                </select>
              </label>
            </div>
            <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', marginTop: 10, fontSize: 12.5, color: C.text, cursor: 'pointer' }}>
              <input type="checkbox" checked={reforecast} onChange={e => setReforecast(e.target.checked)} style={{ marginTop: 2 }} />
              <span>{t('salessync.reforecast_label')}<br /><span style={{ color: C.dim, fontSize: 11.5 }}>{t('salessync.reforecast_hint')}</span></span>
            </label>
            <div style={{ fontSize: 11.5, color: C.dim, marginTop: 8, lineHeight: 1.5 }}>{t('salessync.window_hint')}</div>
            <div style={{ display: 'flex', gap: 8, marginTop: 12, alignItems: 'center', flexWrap: 'wrap' }}>
              <button type="button" onClick={start} disabled={!!busy || (!!askedColumns && !dateCol)} style={btn(true)}>
                {busy === 'start' ? t('salessync.starting') : t('salessync.start')}
              </button>
              {busy === 'start' && <span style={{ fontSize: 12, color: C.dim }}>{t('salessync.starting_note')}</span>}
            </div>
            {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
          </>
        )}
      </section>
    )
  }

  // ── Synced: is it up to date, and if not, why. ──
  const failing = sync.status !== 'ok'
  const lastError = sync.last_error_code
    ? translateErrorParts({ status: 400, code: sync.last_error_code, params: sync.last_error_params || {}, fieldErrors: [] })
      || sync.last_error_code
    : null
  const stats = (sync.last_stats || {}) as Record<string, unknown>
  const tone = !sync.enabled ? C.dim : failing ? (sync.status === 'blocked' ? C.danger : C.warn) : C.green
  const Icon = !sync.enabled ? PauseCircle : failing ? AlertTriangle : CheckCircle2
  const headline = !sync.enabled ? t('salessync.state_paused')
    : sync.status === 'blocked' ? t('salessync.state_blocked')
      : sync.status === 'error' ? t('salessync.state_error')
        : t('salessync.state_ok', { date: day(sync.latest_date) })

  return (
    <section aria-labelledby={`salessync-${sourceId}`} style={{ border: `1px solid ${failing && sync.enabled ? tone : C.border}`, borderRadius: 10, padding: '12px 14px', marginBottom: 12, background: C.surface }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
        <Icon size={16} aria-hidden="true" style={{ color: tone, marginTop: 2 }} />
        <div style={{ flex: 1, minWidth: 220 }}>
          <div id={`salessync-${sourceId}`} style={{ fontSize: 13.5, fontWeight: 700, color: C.text }}>{t('salessync.title_on')}</div>
          <div role="status" style={{ fontSize: 12.5, color: tone, fontWeight: 600, marginTop: 2 }}>{headline}</div>
          {lastError && sync.enabled && (
            <div role="alert" style={{ fontSize: 12.5, color: C.text, marginTop: 4, lineHeight: 1.5 }}>
              {lastError}{' '}
              <span style={{ color: C.dim }}>{sync.status === 'blocked' ? t('salessync.blocked_hint') : t('salessync.retry_hint', { when: when(sync.next_run_at) })}</span>
            </div>
          )}
          <dl style={{ display: 'grid', gridTemplateColumns: 'max-content 1fr', gap: '3px 12px', margin: '10px 0 0', fontSize: 12 }}>
            <dt style={{ color: C.dim }}>{t('salessync.last_ok')}</dt><dd style={{ margin: 0, color: C.text }}>{when(sync.last_ok_at)}</dd>
            <dt style={{ color: C.dim }}>{t('salessync.last_change')}</dt><dd style={{ margin: 0, color: C.text }}>{when(sync.last_changed_at)}</dd>
            {sync.enabled && sync.status !== 'blocked' && <><dt style={{ color: C.dim }}>{t('salessync.next_run')}</dt><dd style={{ margin: 0, color: C.text }}>{when(sync.next_run_at)}</dd></>}
            {typeof stats.total_rows === 'number' && <><dt style={{ color: C.dim }}>{t('salessync.rows')}</dt><dd style={{ margin: 0, color: C.text, fontVariantNumeric: 'tabular-nums' }}>{(stats.total_rows as number).toLocaleString()}</dd></>}
            <dt style={{ color: C.dim }}>{t('salessync.date_column')}</dt><dd style={{ margin: 0, color: C.text, fontFamily: 'monospace' }}>{sync.date_column}</dd>
            <dt style={{ color: C.dim }}>{t('salessync.filter')}</dt><dd style={{ margin: 0, color: C.text }}>{t(`salessync.filter_${sync.date_filter}`)}</dd>
          </dl>
        </div>
      </div>
      {canEdit && (
        <>
          <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 12, alignItems: 'flex-end' }}>
            <label style={label}>
              {t('salessync.interval')}
              <select value={sync.interval_minutes} disabled={!!busy} onChange={e => change({ interval_minutes: Number(e.target.value) })} style={select}>
                {INTERVALS.map(m => <option key={m} value={m}>{everyLabel(m)}</option>)}
              </select>
            </label>
            <label style={label}>
              {t('salessync.window')}
              <select value={sync.window_days} disabled={!!busy} onChange={e => change({ window_days: Number(e.target.value) })} style={select}>
                {Array.from(new Set<number>([...WINDOWS, sync.window_days])).sort((a, b) => a - b).map(d =>
                  <option key={d} value={d}>{t('salessync.window_days', { n: d })}</option>)}
              </select>
            </label>
            <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: 12.5, color: C.text, cursor: 'pointer', minHeight: 32 }}>
              <input type="checkbox" checked={sync.reforecast_on_change} disabled={!!busy}
                onChange={e => change({ reforecast_on_change: e.target.checked })} />
              {t('salessync.reforecast_short')}
            </label>
          </div>
          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            {sync.enabled && (
              <button type="button" onClick={runNow} disabled={!!busy || sync.running} style={btn(true)}>
                {busy === 'run' || sync.running ? t('salessync.running') : t('salessync.run_now')}
              </button>
            )}
            {/* A stopped sync (status blocked) is still "enabled": the way back is
                "Reanudar" (the hint above says so), which tells the server the
                cause was fixed. It used to offer only "Pausar" (prod QA 2026-11-29). */}
            {sync.enabled && sync.status === 'blocked' ? (
              <button type="button" onClick={() => change({ enabled: true })} disabled={!!busy} style={btn(true)}>
                {t('salessync.resume')}
              </button>
            ) : (
              <button type="button" onClick={() => change({ enabled: !sync.enabled })} disabled={!!busy} style={btn()}>
                {sync.enabled ? t('salessync.pause') : t('salessync.resume')}
              </button>
            )}
            <button type="button" onClick={stop} disabled={!!busy} style={{ ...btn(), color: C.danger }}>
              {t('salessync.stop')}
            </button>
          </div>
          {busy === 'run' && <div style={{ fontSize: 12, color: C.dim, marginTop: 6 }}>{t('salessync.running_note')}</div>}
        </>
      )}
      {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
    </section>
  )
}
