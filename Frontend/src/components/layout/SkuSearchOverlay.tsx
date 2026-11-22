'use client'
import { useState, useEffect, useMemo, useCallback, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { Search, X, Package, AlertTriangle, CornerDownLeft, ArrowUp, ArrowDown, ChevronRight } from 'lucide-react'
import { getSessions, getInventoryStatus, getSkuIntelligence, listInventoryStock } from '@/lib/api'
import type { CoverageUnit, InventoryStatusItem, InventorySignal, InventoryStock, SkuIntelligenceData } from '@/lib/types'
import { coverageUnitShort, formatCoverage } from '@/lib/period'
import Spinner from '@/components/ui/Spinner'
import SignalBadge, { SIGNAL_ORDER } from '@/components/ui/SignalBadge'
import { useSkuSearch } from '@/contexts/SkuSearchContext'
import { useLanguage } from '@/contexts/LanguageContext'
import { useTheme } from '@/contexts/ThemeContext'
import { useWarehouses } from '@/components/inventory/WarehouseControls'
import { getUser } from '@/lib/auth'
import { planningSessions } from '@/lib/planningSessions'
import { visibleCommands, scoreCommand, scoreSku, type Command } from '@/components/command/commands'
import { useVoice } from '@/components/voice/VoiceProvider'
import { errorOr } from '@/lib/userFacingError'


// ── Signal presentation ──────────────────────────────────────────────────────
// Single source: components/ui/SignalBadge (icon + label + accessible colour).

function fmtNum(n: number | null | undefined, d = 0) {
  if (n == null || isNaN(n)) return '—'
  return n.toLocaleString(undefined, { minimumFractionDigits: d, maximumFractionDigits: d })
}

// ── Mini forecast sparkline — last 14 historical points + next 7 forecast ────

function MiniForecastChart({ historical, forecast }: {
  historical: { date: string; value: number }[]
  forecast:   { date: string; value: number }[]
}) {
  const width = 100, height = 68
  const histVals  = historical.slice(-14).map(p => p.value)
  const fcastVals = forecast.slice(0, 7).map(p => p.value)
  const all = [...histVals, ...fcastVals]
  if (all.length < 2) return null

  const min = Math.min(...all), max = Math.max(...all)
  const range = max - min || 1
  const n = all.length
  const xs = all.map((_, i) => (i / (n - 1)) * width)
  const ys = all.map(v => height - ((v - min) / range) * (height - 8) - 4)

  const histCount = histVals.length
  const histPath = xs
    .slice(0, histCount)
    .map((x, i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${ys[i].toFixed(1)}`)
    .join(' ')
  const fcastPath = histCount > 0
    ? xs
        .slice(histCount - 1)
        .map((x, i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${ys[histCount - 1 + i].toFixed(1)}`)
        .join(' ')
    : ''

  return (
    <svg width={width} height={height} style={{ display: 'block', overflow: 'visible' }}>
      {histPath && (
        <path d={histPath} fill="none" stroke="var(--accent)" strokeWidth={1.75} strokeLinecap="round" strokeLinejoin="round" />
      )}
      {fcastVals.length > 0 && fcastPath && (
        <path d={fcastPath} fill="none" stroke="#2E8B62" strokeWidth={1.75} strokeDasharray="3,3" strokeLinecap="round" strokeLinejoin="round" />
      )}
    </svg>
  )
}

// ── Result row ────────────────────────────────────────────────────────────────

function ResultRow({ item, active, onClick, onMouseEnter }: {
  item: InventoryStatusItem
  active: boolean
  onClick: () => void
  onMouseEnter: () => void
}) {
  const { t } = useLanguage()
  return (
    <button
      onClick={onClick}
      onMouseEnter={onMouseEnter}
      style={{
        all: 'unset', cursor: 'pointer', display: 'block', width: '100%', boxSizing: 'border-box',
        padding: '9px 14px',
        background: active ? 'var(--surface-2)' : 'transparent',
        borderLeft: `3px solid ${active ? 'var(--accent)' : 'transparent'}`,
        borderBottom: '1px solid var(--border)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          <Package size={13} style={{ flexShrink: 0, color: 'var(--dim)' }} />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 12.5, fontWeight: 600, overflow: 'hidden', overflowWrap: 'anywhere', }}>
              {item.display_name || item.sku}
            </div>
            <div style={{ fontSize: 10.5, color: 'var(--dim)', overflow: 'hidden', overflowWrap: 'anywhere', }}>
              {item.sku}
            </div>
          </div>
        </div>
        <SignalBadge signal={item.signal} style={{ fontSize: 9, flexShrink: 0 }} />
      </div>
    </button>
  )
}

// ── Command row ───────────────────────────────────────────────────────────────

function CommandRow({ cmd, active, onClick, onMouseEnter }: {
  cmd: Command
  active: boolean
  onClick: () => void
  onMouseEnter: () => void
}) {
  const { t } = useLanguage()
  const { Icon } = cmd
  return (
    <button
      onClick={onClick}
      onMouseEnter={onMouseEnter}
      style={{
        all: 'unset', cursor: 'pointer', display: 'flex', width: '100%', boxSizing: 'border-box',
        alignItems: 'center', gap: 9, padding: '9px 14px',
        background: active ? 'var(--surface-2)' : 'transparent',
        borderLeft: `3px solid ${active ? 'var(--accent)' : 'transparent'}`,
        borderBottom: '1px solid var(--border)',
      }}
    >
      <Icon size={13} style={{ flexShrink: 0, color: active ? 'var(--accent)' : 'var(--dim)' }} />
      <span style={{ fontSize: 12.5, fontWeight: 600, overflow: 'hidden', overflowWrap: 'anywhere', }}>
        {t(cmd.labelKey)}
      </span>
      {cmd.href && (
        <span style={{ marginLeft: 'auto', fontSize: 10.5, color: 'var(--dim)', display: 'flex', alignItems: 'center', gap: 2 }}>
          {cmd.href.split('?')[0]}
          <ChevronRight size={11} />
        </span>
      )}
    </button>
  )
}

// ── Main overlay ──────────────────────────────────────────────────────────────

/** One navigable line: either a command or a SKU. Headers are drawn between
 *  entries at render time, so they never consume an arrow-key position. */
type Entry =
  | { kind: 'command'; key: string; cmd: Command }
  | { kind: 'sku';     key: string; item: InventoryStatusItem }


export default function SkuSearchOverlay() {
  const { isOpen, close, toggle } = useSkuSearch()
  const { t, lang, setLang } = useLanguage()
  const { toggle: toggleTheme } = useTheme()
  const { toggle: toggleVoice } = useVoice()
  const router = useRouter()
  const role = getUser()?.role

  const [sessionId,   setSessionId]   = useState<string | null>(null)
  const [items,        setItems]      = useState<InventoryStatusItem[] | null>(null)
  // Coverage is in the run's period (weeks on a weekly run); it printed "{n}d".
  const [coverageUnit, setCoverageUnit] = useState<CoverageUnit | undefined>(undefined)
  const [loadingList,  setLoadingList] = useState(false)
  const [listError,    setListError]  = useState<string | null>(null)

  const [query,        setQuery]      = useState('')
  const [activeIndex,  setActiveIndex] = useState(0)
  const [selectedSku,  setSelectedSku] = useState<string | null>(null)

  const [intel,        setIntel]      = useState<SkuIntelligenceData | null>(null)
  const [intelLoading, setIntelLoading] = useState(false)
  const [intelError,   setIntelError] = useState<string | null>(null)

  // Per-warehouse stock breakdown (multi-warehouse tenants only).
  const { multi } = useWarehouses()
  const [stockRows, setStockRows] = useState<InventoryStock[] | null>(null)

  const inputRef = useRef<HTMLInputElement>(null)
  const listRef  = useRef<HTMLDivElement>(null)
  // Where the keyboard was before Ctrl-K, so Esc puts it back.
  const returnFocusRef = useRef<HTMLElement | null>(null)

  // ── Global Ctrl/Cmd-K shortcut (always listening, regardless of open state) ─
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const isK = e.key === 'k' || e.key === 'K'
      if (isK && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        toggle()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [toggle])

  // ── Reset transient state whenever the overlay opens ─────────────────────────
  useEffect(() => {
    if (isOpen) {
      setQuery('')
      setActiveIndex(0)
      setSelectedSku(null)
      setIntel(null)
      setIntelError(null)
      returnFocusRef.current = document.activeElement as HTMLElement | null
      // Autofocus after the panel has mounted.
      const id = setTimeout(() => inputRef.current?.focus(), 30)
      return () => {
        clearTimeout(id)
        // Hand the keyboard back to whatever had it. After a command that
        // navigated, that element is gone — then focus just stays at the
        // document root rather than jumping somewhere arbitrary.
        const el = returnFocusRef.current
        returnFocusRef.current = null
        if (el && document.contains(el)) el.focus()
      }
    }
  }, [isOpen])

  // ── Escape closes the detail view first, then the overlay ────────────────────
  useEffect(() => {
    if (!isOpen) return
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        if (selectedSku) setSelectedSku(null)
        else close()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [isOpen, selectedSku, close])

  // ── Lazily resolve the latest completed session on first open ────────────────
  useEffect(() => {
    if (!isOpen || sessionId || items) return
    setLoadingList(true)
    setListError(null)
    getSessions()
      .then(list => {
        const completed = planningSessions(list)
        if (completed.length === 0) {
          setListError(t('search.no_session'))
          setLoadingList(false)
          return
        }
        setSessionId(completed[0].session_id)
      })
      .catch(() => {
        setListError(t('search.error_loading_sessions'))
        setLoadingList(false)
      })
  }, [isOpen, sessionId, items, t])

  // ── Load the full per-SKU inventory status list for that session ─────────────
  useEffect(() => {
    if (!sessionId) return
    setLoadingList(true)
    setListError(null)
    getInventoryStatus(sessionId)
      .then(res => { setItems(res.items); setCoverageUnit(res.coverage_unit) })
      .catch(() => setListError(t('search.error_loading_items')))
      .finally(() => setLoadingList(false))
  }, [sessionId, t])

  // ── Commands available to this role ────────────────────────────────────────
  const commands = useMemo(() => visibleCommands(role), [role])

  // ── Ranking ────────────────────────────────────────────────────────────────
  // Commands and SKUs are scored on one scale and then shown as two blocks,
  // whichever block owns the best match first. So "ped" opens on Pedidos while
  // "PED-4471" opens on the product, and the other block is one arrow away.
  const entries = useMemo<Entry[]>(() => {
    const q = query.trim()

    if (!q) {
      // Cold open: what you can do, then what needs you today.
      const suggested = [...commands]
        .sort((a, b) => (a.group === b.group ? 0 : a.group === 'action' ? -1 : 1))
        .slice(0, 6)
      const priority = (items ?? [])
        .slice()
        .sort((a, b) => SIGNAL_ORDER.indexOf(a.signal) - SIGNAL_ORDER.indexOf(b.signal))
        .slice(0, 6)
      return [
        ...suggested.map((cmd): Entry => ({ kind: 'command', key: cmd.id, cmd })),
        ...priority.map((item): Entry => ({ kind: 'sku', key: item.sku, item })),
      ]
    }

    const cmdHits = commands
      .map(cmd => ({ cmd, score: scoreCommand(cmd, q, t) }))
      .filter(x => x.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 6)

    const skuHits = (items ?? [])
      .map(item => ({ item, score: scoreSku(item, q) }))
      .filter(x => x.score > 0)
      .sort((a, b) =>
        b.score - a.score ||
        SIGNAL_ORDER.indexOf(a.item.signal) - SIGNAL_ORDER.indexOf(b.item.signal))
      .slice(0, 20)

    const cmdRows = cmdHits.map(({ cmd }): Entry => ({ kind: 'command', key: cmd.id, cmd }))
    const skuRows = skuHits.map(({ item }): Entry => ({ kind: 'sku', key: item.sku, item }))
    const bestCmd = cmdHits[0]?.score ?? 0
    const bestSku = skuHits[0]?.score ?? 0
    return bestSku > bestCmd ? [...skuRows, ...cmdRows] : [...cmdRows, ...skuRows]
  }, [query, commands, items, t])

  useEffect(() => { setActiveIndex(0) }, [query])

  // Arrow keys must be able to walk past the bottom of the visible panel.
  useEffect(() => {
    listRef.current?.querySelector(`[data-entry-index="${activeIndex}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  }, [activeIndex, entries])

  const selectedItem = items?.find(i => i.sku === selectedSku) ?? null

  const selectSku = useCallback((sku: string) => {
    setSelectedSku(sku)
  }, [])

  // ── Mini-forecast fetch for the selected SKU ──────────────────────────────────
  useEffect(() => {
    if (!selectedSku || !sessionId) { setIntel(null); return }
    setIntelLoading(true)
    setIntelError(null)
    getSkuIntelligence(sessionId, selectedSku)
      .then(setIntel)
      .catch((e: unknown) => setIntelError(errorOr(e, t('search.error_loading_forecast'))))
      .finally(() => setIntelLoading(false))
  }, [selectedSku, sessionId, t])

  // ── Per-warehouse stock rows — fetched once, on the first SKU selection ──────
  // Raw inventory_stock rows are per (sku, warehouse); one fetch covers every
  // SKU the user drills into during this overlay session (never per keystroke).
  useEffect(() => {
    if (!selectedSku || !multi || stockRows) return
    listInventoryStock()
      .then(setStockRows)
      .catch(() => setStockRows([]))
  }, [selectedSku, multi, stockRows])

  const warehouseBreakdown = useMemo(() => {
    if (!multi || !selectedSku || !stockRows) return null
    const rows = stockRows.filter(r => r.sku === selectedSku && r.warehouse)
    // Only meaningful when the SKU is actually held in more than one warehouse.
    if (rows.length < 2) return null
    return [...rows].sort((a, b) => (b.current_stock ?? 0) - (a.current_stock ?? 0))
  }, [multi, selectedSku, stockRows])

  // ── Running a command ─────────────────────────────────────────────────────
  const runCommand = useCallback((cmd: Command) => {
    close()
    if (cmd.href) { router.push(cmd.href); return }
    cmd.run?.({ navigate: (href: string) => router.push(href), toggleTheme, lang, setLang, toggleVoice })
  }, [close, router, toggleTheme, lang, setLang, toggleVoice])

  const activate = useCallback((entry: Entry) => {
    if (entry.kind === 'command') runCommand(entry.cmd)
    else selectSku(entry.item.sku)
  }, [runCommand, selectSku])

  // ── List keyboard navigation (only while no SKU is selected) ──────────────────
  const onInputKeyDown = useCallback((e: React.KeyboardEvent<HTMLInputElement>) => {
    if (selectedSku) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIndex(i => Math.min(i + 1, entries.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIndex(i => Math.max(i - 1, 0))
    } else if (e.key === 'Home') {
      e.preventDefault()
      setActiveIndex(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      setActiveIndex(Math.max(entries.length - 1, 0))
    } else if (e.key === 'Enter') {
      e.preventDefault()
      const hit = entries[activeIndex]
      if (hit) activate(hit)
    }
  }, [selectedSku, entries, activeIndex, activate])

  if (!isOpen) return null

  return (
    // The palette covers the whole app, so with no entrance the screen simply
    // blinks to something else. The veil fades in to place it as a layer on
    // top. Closing stays instant — nothing may delay a click already made.
    <div
      onClick={close}
      className="modal-backdrop-enter"
      style={{
        position: 'fixed', inset: 0, zIndex: 300,
        background: 'rgba(8,9,13,0.55)',
        display: 'flex', alignItems: 'flex-start', justifyContent: 'center',
        padding: '10vh 16px 16px',
      }}
    >
      {/* The panel drops 6px as it arrives, which reads as a surface settling
          over the page instead of a route swapping underneath it. It is
          shorter than the veil so the layer lands before its contents do. */}
      <div
        onClick={e => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={t('cmd.placeholder')}
        className="palette-enter"
        style={{
          width: '100%', maxWidth: 640,
          background: 'var(--surface)',
          border: '1px solid var(--border)',
          borderRadius: 12,
          boxShadow: '0 20px 60px rgba(0,0,0,0.4)',
          overflow: 'hidden',
          display: 'flex', flexDirection: 'column',
          maxHeight: '76vh',
        }}
      >
        {/* Search input */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: 10, padding: '12px 16px',
          borderBottom: '1px solid var(--border)', flexShrink: 0,
        }}>
          <Search size={15} style={{ color: 'var(--dim)', flexShrink: 0 }} />
          <input
            ref={inputRef}
            type="search"
            name="sku_search"
            aria-label={t('cmd.placeholder')}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={onInputKeyDown}
            placeholder={t('cmd.placeholder')}
            style={{
              flex: 1, background: 'transparent', border: 'none', outline: 'none',
              fontSize: 14, color: 'var(--fg)',
            }}
          />
          {loadingList && <Spinner size={13} />}
          <button
            onClick={close}
            title={t('search.close_title')}
            aria-label={t('search.close_title')}
            style={{ all: 'unset', cursor: 'pointer', color: 'var(--dim)', display: 'flex', flexShrink: 0 }}
          >
            <X size={15} aria-hidden="true" />
          </button>
        </div>

        {selectedItem ? (
          <SkuDetail
            item={selectedItem}
            coverageUnit={coverageUnit}
            intel={intel}
            loading={intelLoading}
            error={intelError}
            warehouseBreakdown={warehouseBreakdown}
            onBack={() => setSelectedSku(null)}
          />
        ) : (
          <div ref={listRef} style={{ overflowY: 'auto', flex: 1, minHeight: 0 }}>
            {entries.length === 0 ? (
              <div style={{ padding: '28px 16px', textAlign: 'center', color: 'var(--dim)', fontSize: 12.5 }}>
                {query ? t('search.no_results') : t('cmd.empty_hint')}
              </div>
            ) : (
              entries.map((entry, i) => (
                <div key={`${entry.kind}:${entry.key}`} data-entry-index={i}>
                  {(i === 0 || entries[i - 1].kind !== entry.kind) && (
                    <div style={{ padding: '8px 16px 2px', fontSize: 10.5, color: 'var(--dim)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                      {entry.kind === 'command'
                        ? t('cmd.section_commands')
                        : query ? t('cmd.section_products') : t('search.suggestions_label')}
                    </div>
                  )}
                  {entry.kind === 'command' ? (
                    <CommandRow
                      cmd={entry.cmd}
                      active={i === activeIndex}
                      onClick={() => runCommand(entry.cmd)}
                      onMouseEnter={() => setActiveIndex(i)}
                    />
                  ) : (
                    <ResultRow
                      item={entry.item}
                      active={i === activeIndex}
                      onClick={() => selectSku(entry.item.sku)}
                      onMouseEnter={() => setActiveIndex(i)}
                    />
                  )}
                </div>
              ))
            )}

            {/* The SKU half can fail on its own (no trained session yet, a
                dead request) without taking the commands down with it. */}
            {listError && (
              <div style={{ padding: '10px 16px', color: 'var(--dim)', fontSize: 11.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                <AlertTriangle size={13} style={{ flexShrink: 0, color: '#B7791F' }} />
                {listError}
              </div>
            )}
            {!items && !listError && loadingList && (
              <div style={{ padding: '10px 16px', color: 'var(--dim)', fontSize: 11.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                <Spinner size={12} /> {t('search.loading')}
              </div>
            )}
          </div>
        )}

        {/* Footer hints */}
        <div style={{
          display: 'flex', alignItems: 'center', gap: 14, padding: '8px 16px',
          borderTop: '1px solid var(--border)', flexShrink: 0,
          fontSize: 10.5, color: 'var(--dim)',
        }}>
          {!selectedItem && (
            <>
              <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}><ArrowUp size={10} /><ArrowDown size={10} /> {t('search.hint_navigate')}</span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 4 }}><CornerDownLeft size={10} /> {t('search.hint_select')}</span>
            </>
          )}
          <span style={{ marginLeft: 'auto' }}>{t('search.hint_close')}: Esc</span>
        </div>
      </div>
    </div>
  )
}

// ── Detail panel ──────────────────────────────────────────────────────────────

function SkuDetail({ item, coverageUnit, intel, loading, error, warehouseBreakdown, onBack }: {
  item: InventoryStatusItem
  coverageUnit: CoverageUnit | undefined
  intel: SkuIntelligenceData | null
  loading: boolean
  error: string | null
  warehouseBreakdown: InventoryStock[] | null
  onBack: () => void
}) {
  const { t } = useLanguage()
  return (
    <div style={{ overflowY: 'auto', flex: 1, minHeight: 0, padding: '14px 16px' }}>
      <button
        onClick={onBack}
        style={{
          all: 'unset', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 4,
          fontSize: 11, color: 'var(--dim)', marginBottom: 10,
        }}
      >
        ← {t('search.back_to_results')}
      </button>

      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10, marginBottom: 12 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: 15, fontWeight: 700, overflow: 'hidden', overflowWrap: 'anywhere', }}>
            {item.display_name || item.sku}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--dim)' }}>{item.sku}</div>
        </div>
        <SignalBadge signal={item.signal} size="md" style={{ flexShrink: 0 }} />
      </div>

      {/* Stats row */}
      <div style={{
        display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 0,
        border: '1px solid var(--border)', borderRadius: 8, overflow: 'hidden', marginBottom: 14,
      }}>
        <div style={{ padding: '9px 10px', textAlign: 'center', borderRight: '1px solid var(--border)' }}>
          <div style={{ fontSize: 15, fontWeight: 700 }}>{fmtNum(item.current_stock)}</div>
          <div style={{ fontSize: 10, color: 'var(--dim)', marginTop: 1 }}>{t('search.stat_current_stock')}</div>
        </div>
        <div style={{ padding: '9px 10px', textAlign: 'center', borderRight: '1px solid var(--border)' }}>
          <div style={{ fontSize: 15, fontWeight: 700 }}>
            {item.coverage_days != null ? `${formatCoverage(item.coverage_days)} ${coverageUnitShort(coverageUnit, t)}` : '—'}
          </div>
          <div style={{ fontSize: 10, color: 'var(--dim)', marginTop: 1 }}>{t('search.stat_coverage_days')}</div>
        </div>
        <div style={{ padding: '9px 10px', textAlign: 'center' }}>
          <div style={{ fontSize: 15, fontWeight: 700 }}>
            {item.recommended_qty != null && item.recommended_qty > 0 ? fmtNum(item.recommended_qty) : '—'}
          </div>
          <div style={{ fontSize: 10, color: 'var(--dim)', marginTop: 1 }}>{t('search.stat_recommended_qty')}</div>
        </div>
      </div>

      {/* Per-warehouse stock breakdown — only for SKUs held in ≥2 warehouses */}
      {warehouseBreakdown && (
        <div style={{ fontSize: 10.5, color: 'var(--dim)', margin: '-8px 2px 14px' }}>
          {t('search.warehouse_breakdown_label')}:{' '}
          {warehouseBreakdown.map(r => `${r.warehouse}: ${fmtNum(r.current_stock)}`).join(' · ')}
        </div>
      )}

      {/* Mini forecast */}
      <div style={{ border: '1px solid var(--border)', borderRadius: 8, padding: '10px 12px' }}>
        <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--dim)', marginBottom: 8 }}>
          {t('search.mini_forecast_label')}
        </div>
        {loading ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, color: 'var(--dim)', fontSize: 11.5 }}>
            <Spinner size={13} /> {t('search.loading')}
          </div>
        ) : error ? (
          <div style={{ color: '#C0504D', fontSize: 11.5 }}>{error}</div>
        ) : intel && (intel.historical.length > 0 || intel.forecast.length > 0) ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <MiniForecastChart historical={intel.historical} forecast={intel.forecast} />
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11 }}>
              <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <span style={{ width: 10, height: 2, background: 'var(--accent)', display: 'inline-block' }} />
                {t('search.legend_historical')}
              </span>
              <span style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                <span style={{ width: 10, height: 2, background: '#2E8B62', display: 'inline-block' }} />
                {t('search.legend_forecast')}
              </span>
              {intel.model && <span style={{ color: 'var(--dim)' }}>{t('search.model_label')}: {intel.model}</span>}
            </div>
          </div>
        ) : (
          <div style={{ color: 'var(--dim)', fontSize: 11.5 }}>{t('search.no_forecast_data')}</div>
        )}
      </div>
    </div>
  )
}
