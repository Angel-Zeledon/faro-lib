'use client'
import { useCallback, useEffect, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import Table, { Th, Td, Tr, type TableSize } from '@/components/ui/Table'
import ScrollX from '@/components/ui/ScrollX'
import BottomSheet from '@/components/mobile/BottomSheet'
import { MobileList, MobileCard, type StatusTone } from '@/components/mobile/MobileList'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import type { Tier } from '@/lib/breakpoints'
import { useLanguage } from '@/contexts/LanguageContext'
import {
  cardFromColumns, detailColumns, hiddenColumns, visibleColumns,
  type AttrMap, type Column,
} from '@/components/ui/responsiveTableModel'

export type { Column, CardRole, AttrMap } from '@/components/ui/responsiveTableModel'

/**
 * One column definition, three layouts.
 *
 * - phone (< 700): a list of cards built from each column's `card` role, with
 *   `rowActions` under each card. A tap opens the detail sheet (`renderDetail`
 *   or a list of every column); with neither, it runs `onRowOpen`.
 * - tablet (700-1279): a table with the low-priority columns dropped, the first
 *   column and the row actions pinned while the rest scrolls sideways, and a
 *   44 px "Ver detalle" button on any row that lost columns. The button opens
 *   the same sheet (`renderDetail`, or just the dropped fields). Priority 2 also drops when the table is narrower
 *   than 900 px.
 * - desktop: every column, the geometry of `components/ui/Table.tsx`.
 *
 * ```tsx
 * <ResponsiveTable
 *   rows={items}
 *   getKey={s => s.id}
 *   columns={[
 *     { id: 'name', header: LABELS.name, cell: s => s.name, priority: 1, card: 'title' },
 *     { id: 'date', header: LABELS.date, cell: s => fmtDate(s.date), priority: 2, card: 'subtitle' },
 *     { id: 'status', header: LABELS.status, cell: s => <Badge … />, priority: 1, card: 'status' },
 *     { id: 'note', header: LABELS.note, cell: s => s.note, priority: 3 },
 *   ]}
 *   onRowOpen={s => router.push(`/x/${s.id}`)}
 *   empty={<EmptyState … />}
 * />
 * ```
 *
 * Status and `pinned` columns are never dropped. Row buttons are `rowActions`,
 * never a column. Wrap it in a `Card` yourself on
 * tablet and desktop; the phone list draws its own border.
 */
/** What a row's buttons may need to know: the layout, and a way to open the detail sheet. */
export interface RowActionsContext {
  tier: Tier
  /** Open this row's detail sheet (phone and tablet). */
  openDetail: () => void
}

export interface ResponsiveTableProps<T> {
  rows: T[]
  getKey: (row: T) => string
  columns: Column<T>[]
  /** Clicking a row, or Enter/Space on a focused row (tablet, desktop). Also a phone tap when there is no detail sheet. */
  onRowOpen?: (row: T) => void
  /**
   * Row buttons, the table's single action model: the pinned last cell on
   * tablet and desktop, under the card on phone, the footer of the default
   * detail sheet. Give icon buttons the `tap` class so they are 44 px below 1280.
   */
  rowActions?: (row: T, index: number, ctx: RowActionsContext) => React.ReactNode
  /** `data-*` / `aria-*` for the pinned actions `<td>` (e.g. a tour anchor). */
  actionsCellProps?: (row: T, index: number) => AttrMap
  /**
   * Custom content for the detail sheet, which this component owns on phone
   * and tablet (screens do not branch on tier). Omit it and the sheet lists the
   * columns the layout does not show, with `rowActions` as its footer.
   */
  renderDetail?: (row: T, ctx: { close: () => void; index: number }) => {
    title?: React.ReactNode
    body: React.ReactNode
    footer?: React.ReactNode
  }
  /** The detail sheet was dismissed (drag, backdrop, Esc, ×). Not called for `ctx.close()`. */
  onDetailClose?: () => void
  /** Shown instead of the table when there are no rows. */
  empty?: React.ReactNode
  size?: TableSize
  /** Accessible name of the list (phone) and the table's visually hidden `<caption>`. */
  caption?: string
  selection?: {
    selected: ReadonlySet<string>
    onToggle: (key: string) => void
    /** Header checkbox. Omit for no select-all. */
    onToggleAll?: () => void
    /** Accessible name of a row's checkbox (default: the row's title text). On phone each card gets a 44 px toggle. */
    rowLabel?: (row: T) => string
  }
  /** `data-*`, `aria-*`, `title` and `style` for each `<tr>`. */
  rowProps?: (row: T, index: number) => AttrMap
  /** Tint a row on hover. Off by default: most tables only change the cursor. */
  rowHover?: boolean
  /** Phone card tone for the `status` role, when the column renders plain text. */
  statusTone?: (row: T) => StatusTone
  /** Stable id for the "Desliza para ver más" hint of the tablet scroller. */
  hintKey?: string
  /** Minimum width of the table on desktop before it scrolls (as `Table.minWidth`). */
  minWidth?: number
}

const CHECK_COL = 44

function textOf(node: React.ReactNode): string | undefined {
  return typeof node === 'string' || typeof node === 'number' ? String(node) : undefined
}

/** A click or key that started on a control inside the row is that control's, not the row's. */
function fromInnerControl(e: React.SyntheticEvent): boolean {
  const t = e.target as HTMLElement
  return t !== e.currentTarget && !!t.closest('button, a, input, select, textarea, label, [role="button"]')
}

export default function ResponsiveTable<T>({
  rows, getKey, columns, onRowOpen, rowActions, actionsCellProps, renderDetail, onDetailClose, empty, size = 'md',
  caption, selection, rowProps, rowHover, statusTone, hintKey, minWidth,
}: ResponsiveTableProps<T>) {
  const { t } = useLanguage()
  const tier = useBreakpoint()
  const [width, setWidth] = useState(0)
  const [detailKey, setDetailKey] = useState<string | null>(null)
  const onWidth = useCallback((w: number) => setWidth(w), [])

  // A sheet left open while the window grows to desktop would float over a
  // table that has no way to show it.
  useEffect(() => {
    if (tier === 'desktop' && detailKey !== null) { setDetailKey(null); onDetailClose?.() }
  }, [tier, detailKey, onDetailClose])

  if (rows.length === 0 && empty !== undefined) return <>{empty}</>

  const detailIndex = detailKey === null ? -1 : rows.findIndex(r => getKey(r) === detailKey)
  const detailRow = detailIndex >= 0 ? rows[detailIndex] : null
  const closeDetail = () => setDetailKey(null)
  const effWidth = tier === 'phone' ? 0 : width

  // The row's name as text: the card title, else the first column. Used for the
  // sheet title and the accessible names of its buttons and checkbox.
  const titleCol = columns.find(c => c.card === 'title') ?? columns[0]
  const nameOf = (row: T, index: number) =>
    titleCol ? textOf((titleCol.cardCell ?? titleCol.cell)(row, index)) : undefined

  const detail = (() => {
    if (!detailRow) return null
    const custom = renderDetail?.(detailRow, { close: closeDetail, index: detailIndex })
    const title = custom?.title ?? nameOf(detailRow, detailIndex) ?? t('responsive.row_detail')
    const fields = detailColumns(columns, tier, effWidth)
    const body = custom?.body ?? (
      <dl style={{ margin: 0 }}>
        {fields.map(c => (
          <div key={c.id} style={{
            display: 'flex', justifyContent: 'space-between', gap: 12, padding: '10px 0',
            borderBottom: '1px solid var(--border)', fontSize: 14,
          }}>
            <dt style={{ color: 'var(--dim)', flexShrink: 0 }}>{c.header}</dt>
            <dd style={{ margin: 0, color: 'var(--text)', textAlign: 'right', minWidth: 0, overflowWrap: 'anywhere' }}>
              {c.cell(detailRow, detailIndex)}
            </dd>
          </div>
        ))}
      </dl>
    )
    const footer = custom?.footer ?? (rowActions
      ? <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {rowActions(detailRow, detailIndex, { tier, openDetail: () => setDetailKey(getKey(detailRow)) })}
        </div>
      : undefined)
    return (
      <BottomSheet open onClose={() => { closeDetail(); onDetailClose?.() }} title={title} footer={footer}>
        {body}
      </BottomSheet>
    )
  })()

  // ── Phone: cards ──────────────────────────────────────────────────────────
  if (tier === 'phone') {
    if (rows.length === 0) return null
    return (
      <>
        <MobileList ariaLabel={caption}>
          {rows.map((row, index) => {
            const c = cardFromColumns(columns, row, index)
            const key = getKey(row)
            return (
              <MobileCard
                key={key}
                title={c.title}
                subtitle={c.subtitle}
                value={c.value}
                valueCaption={c.valueCaption}
                status={c.status === undefined || c.status === null ? undefined
                  : { label: c.status, tone: statusTone?.(row) ?? 'neutral' }}
                selected={selection?.selected.has(key)}
                actions={rowActions?.(row, index, { tier, openDetail: () => setDetailKey(key) })}
                select={selection ? {
                  checked: selection.selected.has(key),
                  onChange: () => selection.onToggle(key),
                  label: selection.rowLabel?.(row) ?? nameOf(row, index),
                } : undefined}
                onClick={() => {
                  if (renderDetail || !onRowOpen) setDetailKey(key)
                  else onRowOpen(row)
                }}
              >
                {c.meta.length > 0 ? (
                  <span style={{ display: 'flex', flexWrap: 'wrap', gap: '2px 12px', fontSize: 12.5, color: 'var(--muted)' }}>
                    {c.meta.map(m => <span key={m.id}><span style={{ color: 'var(--dim)' }}>{m.header}: </span>{m.value}</span>)}
                  </span>
                ) : undefined}
              </MobileCard>
            )
          })}
        </MobileList>
        {detail}
      </>
    )
  }

  // ── Tablet and desktop: a table ───────────────────────────────────────────
  const tablet = tier === 'tablet'
  const shown = visibleColumns(columns, tier, effWidth)
  const dropped = tablet ? hiddenColumns(columns, tier, effWidth) : []
  const stickyId = tablet ? (shown.find(c => c.sticky) ?? shown[0])?.id : undefined
  const checkW = selection ? CHECK_COL : 0
  const rowClass = [rowHover ? 'rt-hover' : '', onRowOpen ? 'rt-row-open' : ''].filter(Boolean).join(' ') || undefined
  const stickyLeft: React.CSSProperties = { left: checkW }
  const pinEnd = tablet ? 'rt-sticky rt-sticky-end' : undefined

  // "Ver detalle": its own column when there are no row actions, otherwise it
  // shares the pinned actions cell (one cell of padding less in a tight table).
  const detailButton = (key: string, rowName: string | undefined) => (
    <button type="button" className="tap-feedback rt-detail-btn"
            onClick={() => setDetailKey(key)}
            aria-label={rowName ? t('responsive.row_detail_for', { name: rowName }) : t('responsive.row_detail')}>
      <ChevronRight size={18} aria-hidden="true" />
    </button>
  )

  const table = (
    <Table size={size} minWidth={tablet ? undefined : minWidth} scroll={!tablet}>
      {caption && <caption style={{
        position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap',
      }}>{caption}</caption>}
      <thead>
        <tr>
          {selection && (
            <Th className={tablet ? 'rt-sticky rt-no-shadow' : undefined}
                style={{ width: CHECK_COL, ...(tablet ? { left: 0 } : {}) }}>
              {selection.onToggleAll && (
                <input type="checkbox" aria-label={t('responsive.select_all')}
                       checked={rows.length > 0 && rows.every(r => selection.selected.has(getKey(r)))}
                       onChange={selection.onToggleAll}
                       style={{ width: 20, height: 20 }} />
              )}
            </Th>
          )}
          {shown.map(c => (
            <Th key={c.id} align={c.align} size={size}
                className={c.id === stickyId ? 'rt-sticky' : undefined}
                style={{ ...(c.width !== undefined ? { width: c.width } : {}), ...(c.id === stickyId ? stickyLeft : {}) }}>
              {c.header}
            </Th>
          ))}
          {dropped.length > 0 && !rowActions && <Th size={size} aria-label={t('responsive.row_detail')} style={{ width: 56 }} />}
          {rowActions && <Th size={size} className={pinEnd} style={tablet ? { right: 0 } : undefined} />}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => {
          const key = getKey(row)
          const { style: rowStyle, ...rowAttrs } = rowProps?.(row, index) ?? {}
          const rowName = nameOf(row, index)
          return (
            <Tr
              key={key}
              hoverable={rowHover}
              className={rowClass}
              tabIndex={onRowOpen ? 0 : undefined}
              onClick={onRowOpen ? e => { if (!fromInnerControl(e)) onRowOpen(row) } : undefined}
              onKeyDown={onRowOpen ? e => {
                if ((e.key === 'Enter' || e.key === ' ') && !fromInnerControl(e) && e.target === e.currentTarget) {
                  e.preventDefault()   // Space would scroll the page
                  onRowOpen(row)
                }
              } : undefined}
              style={rowStyle}
              {...rowAttrs}
            >
              {selection && (
                <Td onClick={e => e.stopPropagation()} className={tablet ? 'rt-sticky rt-no-shadow' : undefined}
                    style={tablet ? { left: 0 } : undefined}>
                  <input type="checkbox" aria-label={selection.rowLabel?.(row) ?? rowName}
                         checked={selection.selected.has(key)} onChange={() => selection.onToggle(key)}
                         style={{ width: 20, height: 20 }} />
                </Td>
              )}
              {shown.map(c => (
                <Td key={c.id} align={c.align} size={size}
                    {...(c.cellProps?.(row, index) ?? {})}
                    className={c.id === stickyId ? 'rt-sticky' : undefined}
                    style={{ ...c.style, ...(c.id === stickyId ? stickyLeft : {}) }}>
                  {c.cell(row, index)}
                </Td>
              ))}
              {dropped.length > 0 && !rowActions && (
                <Td size={size} align="right" onClick={e => e.stopPropagation()}>
                  {detailButton(key, rowName)}
                </Td>
              )}
              {rowActions && (
                <Td size={size} align="right" className={pinEnd}
                    {...(actionsCellProps?.(row, index) ?? {})}
                    style={{ whiteSpace: 'nowrap', ...(tablet ? { right: 0 } : {}) }}
                    onClick={e => e.stopPropagation()}>
                  {dropped.length > 0 && detailButton(key, rowName)}
                  {rowActions(row, index, { tier, openDetail: () => setDetailKey(key) })}
                </Td>
              )}
            </Tr>
          )
        })}
      </tbody>
    </Table>
  )

  return (
    <>
      {tablet ? <ScrollX hintKey={hintKey} label={caption} onWidth={onWidth}>{table}</ScrollX> : table}
      {detail}
    </>
  )
}
