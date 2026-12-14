'use client'
import { useCallback, useState } from 'react'
import { ChevronRight } from 'lucide-react'
import Table, { Th, Td, Tr, type TableSize } from '@/components/ui/Table'
import ScrollX from '@/components/ui/ScrollX'
import BottomSheet from '@/components/mobile/BottomSheet'
import { MobileTableCards, StatusBadge, type StatusTone } from '@/components/mobile/MobileList'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import { useLanguage } from '@/contexts/LanguageContext'
import {
  cardFromColumns, detailColumns, hiddenColumns, visibleColumns,
  type Column,
} from '@/components/ui/responsiveTableModel'

export type { Column, CardRole } from '@/components/ui/responsiveTableModel'

/**
 * One column definition, three layouts.
 *
 * - phone (< 700): a list of cards built from each column's `card` role. A tap
 *   runs `onRowOpen`, or opens a sheet that lists every column.
 * - tablet (700-1279): a table with the low-priority columns dropped, the first
 *   column pinned while the rest scrolls sideways, and a 44 px "Ver detalle"
 *   button on any row that lost columns. The button opens the same sheet, with
 *   just the dropped fields. Priority 2 also drops when the table is narrower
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
 * Status and action columns are never dropped. Wrap it in a `Card` yourself on
 * tablet and desktop; the phone list draws its own border.
 */
export interface ResponsiveTableProps<T> {
  rows: T[]
  getKey: (row: T) => string
  columns: Column<T>[]
  /** Clicking a row (desktop, tablet) or tapping its card (phone). */
  onRowOpen?: (row: T) => void
  /** Row buttons: their own cell on the table, the footer of the detail sheet. */
  rowActions?: (row: T, index: number) => React.ReactNode
  /** Shown instead of the table when there are no rows. */
  empty?: React.ReactNode
  size?: TableSize
  /** Accessible name of the table or list; also the table's `<caption>` (visually hidden). */
  caption?: string
  selection?: {
    selected: ReadonlySet<string>
    onToggle: (key: string) => void
    /** Header checkbox. Omit for no select-all. */
    onToggleAll?: () => void
    /** Accessible name of a row's checkbox. */
    rowLabel?: (row: T) => string
  }
  /** Attributes and style for each `<tr>` (data-*, `title`, opacity …). */
  rowProps?: (row: T, index: number) => React.HTMLAttributes<HTMLTableRowElement> & Record<string, unknown>
  /** Replaces the detail sheet's footer (default: `rowActions`). */
  detailFooter?: (row: T, close: () => void) => React.ReactNode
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

export default function ResponsiveTable<T>({
  rows, getKey, columns, onRowOpen, rowActions, empty, size = 'md', caption, selection,
  rowProps, rowHover, detailFooter, statusTone, hintKey, minWidth,
}: ResponsiveTableProps<T>) {
  const { t } = useLanguage()
  const tier = useBreakpoint()
  const [width, setWidth] = useState(0)
  const [detailKey, setDetailKey] = useState<string | null>(null)
  const onWidth = useCallback((w: number) => setWidth(w), [])

  if (rows.length === 0 && empty !== undefined) return <>{empty}</>

  const detailIndex = detailKey === null ? -1 : rows.findIndex(r => getKey(r) === detailKey)
  const detailRow = detailIndex >= 0 ? rows[detailIndex] : null
  const closeDetail = () => setDetailKey(null)
  const effWidth = tier === 'phone' ? 0 : width

  const detail = (() => {
    if (!detailRow) return null
    const fields = detailColumns(columns, tier, effWidth)
    const titleSource = columns.find(c => c.card === 'title') ?? columns.find(c => !c.action)
    const title = (titleSource && textOf(titleSource.cell(detailRow, detailIndex))) || t('responsive.row_detail')
    const footer = detailFooter ? detailFooter(detailRow, closeDetail)
      : rowActions ? <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>{rowActions(detailRow, detailIndex)}</div> : undefined
    return (
      <BottomSheet open onClose={closeDetail} title={title} footer={footer}>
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
      </BottomSheet>
    )
  })()

  // ── Phone: cards ──────────────────────────────────────────────────────────
  if (tier === 'phone') {
    return (
      <>
        <MobileTableCards
          rows={rows}
          getKey={getKey}
          ariaLabel={caption}
          toCard={row => {
            const index = rows.indexOf(row)
            const c = cardFromColumns(columns, row, index)
            const key = getKey(row)
            const status = c.status === undefined || c.status === null ? undefined
              : { label: c.status, tone: statusTone?.(row) ?? ('neutral' as StatusTone) }
            const subtitle = c.subtitle
            return {
              title: c.title,
              subtitle: subtitle,
              value: c.value,
              valueCaption: c.valueCaption,
              status,
              selected: selection?.selected.has(key),
              children: c.meta.length > 0 ? (
                <span style={{ display: 'flex', flexWrap: 'wrap', gap: '2px 12px', fontSize: 12.5, color: 'var(--muted)' }}>
                  {c.meta.map(m => <span key={m.id}><span style={{ color: 'var(--dim)' }}>{m.header}: </span>{m.value}</span>)}
                </span>
              ) : undefined,
              onClick: () => {
                if (onRowOpen) onRowOpen(row)
                else if (selection && !detailColumns(columns, tier, 0).length) selection.onToggle(key)
                else setDetailKey(key)
              },
            }
          }}
        />
        {detail}
      </>
    )
  }

  // ── Tablet and desktop: a table ───────────────────────────────────────────
  const tablet = tier === 'tablet'
  const shown = visibleColumns(columns, tier, effWidth)
  const dropped = tablet ? hiddenColumns(columns, tier, effWidth).filter(c => !c.action) : []
  const hasActions = !!rowActions
  const stickyId = tablet ? (shown.find(c => c.sticky) ?? shown[0])?.id : undefined
  const checkW = selection ? CHECK_COL : 0

  const stickyStyle = (): React.CSSProperties => ({
    position: 'sticky', left: checkW, zIndex: 1, background: 'var(--surface)',
  })

  const table = (
    <Table size={size} minWidth={tablet ? undefined : minWidth} scroll={!tablet} aria-label={caption}>
      {caption && <caption style={{
        position: 'absolute', width: 1, height: 1, overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap',
      }}>{caption}</caption>}
      <thead>
        <tr>
          {selection && (
            <Th style={{ width: CHECK_COL, ...(tablet ? { position: 'sticky', left: 0, zIndex: 1, background: 'var(--surface)' } : {}) }}>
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
                style={{ ...(c.width !== undefined ? { width: c.width } : {}), ...(c.id === stickyId ? stickyStyle() : {}) }}>
              {c.header}
            </Th>
          ))}
          {dropped.length > 0 && <Th size={size} aria-label={t('responsive.row_detail')} style={{ width: 56 }} />}
          {hasActions && <Th size={size} />}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => {
          const key = getKey(row)
          const extra = rowProps?.(row, index) ?? {}
          const { style: extraStyle, onClick: extraClick, ...restProps } = extra as React.HTMLAttributes<HTMLTableRowElement>
          const rowName = textOf((columns.find(c => c.card === 'title') ?? columns[0])?.cell(row, index))
          return (
            <Tr
              key={key}
              hoverable={rowHover}
              {...restProps}
              onClick={e => { extraClick?.(e); if (!e.defaultPrevented) onRowOpen?.(row) }}
              style={extraStyle}
            >
              {selection && (
                <Td onClick={e => e.stopPropagation()}
                    style={tablet ? { position: 'sticky', left: 0, zIndex: 1, background: 'var(--surface)' } : undefined}>
                  <input type="checkbox" aria-label={selection.rowLabel?.(row) ?? rowName}
                         checked={selection.selected.has(key)} onChange={() => selection.onToggle(key)}
                         style={{ width: 20, height: 20 }} />
                </Td>
              )}
              {shown.map(c => (
                <Td key={c.id} align={c.align} size={size} nowrap={c.nowrap}
                    {...(c.cellProps?.(row, index) ?? {})}
                    onClick={c.action ? (e: React.MouseEvent) => e.stopPropagation() : undefined}
                    className={c.id === stickyId ? 'rt-sticky' : undefined}
                    style={{ ...c.style, ...(c.id === stickyId ? stickyStyle() : {}) }}>
                  {c.cell(row, index)}
                </Td>
              ))}
              {dropped.length > 0 && (
                <Td size={size} align="right" onClick={e => e.stopPropagation()}>
                  <button type="button" className="tap-feedback rt-detail-btn"
                          onClick={() => setDetailKey(key)}
                          aria-label={rowName ? t('responsive.row_detail_for', { name: rowName }) : t('responsive.row_detail')}
                          style={{
                            all: 'unset', boxSizing: 'border-box', cursor: 'pointer', minWidth: 44, minHeight: 44,
                            display: 'inline-flex', alignItems: 'center', justifyContent: 'center', color: 'var(--accent)',
                          }}>
                    <ChevronRight size={18} aria-hidden="true" />
                  </button>
                </Td>
              )}
              {hasActions && (
                <Td size={size} align="right" nowrap onClick={e => e.stopPropagation()}>
                  {rowActions!(row, index)}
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
      {tablet ? <ScrollX hintKey={hintKey} onWidth={onWidth}>{table}</ScrollX> : table}
      {detail}
    </>
  )
}
