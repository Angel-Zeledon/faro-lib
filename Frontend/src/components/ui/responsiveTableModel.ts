/**
 * The pure column model behind `ResponsiveTable`: which columns a tier shows,
 * what the row detail lists, and how a row becomes a card. No React, so
 * `tests/responsive_table.mjs` runs it in plain node.
 */
import type { ReactNode } from 'react'
import type { Tier } from '@/lib/breakpoints'

export type CardRole = 'title' | 'subtitle' | 'value' | 'valueCaption' | 'status' | 'meta' | 'hidden'
/** Plain attributes a screen may add to a `<tr>` / `<td>`: data, aria, title and style. No handlers. */
export type AttrMap = {
  title?: string
  style?: React.CSSProperties
  [k: `data-${string}`]: string | undefined
  [k: `aria-${string}`]: string | undefined
}

export type ColumnAlign = 'left' | 'right' | 'center'

export interface Column<T> {
  id: string
  header: ReactNode
  cell: (row: T, index: number) => ReactNode
  align?: ColumnAlign
  /** 1 always shows on tablet, 2 only when the table is at least 900 px wide, 3 only on desktop. */
  priority: 1 | 2 | 3
  /** Pin to the left edge while scrolling sideways (tablet). Default: the first visible column. */
  sticky?: boolean
  width?: number | string
  /** Role on the phone card. A column with no role stays off the card (it is in the detail sheet). */
  card?: CardRole
  /** What the phone card shows instead of `cell` (plain text for a badge label, a merged line…). */
  cardCell?: (row: T, index: number) => ReactNode
  /** Never hidden at any tier. A `card: 'status'` column is pinned without saying so. */
  pinned?: boolean
  /** Extra cell style (desktop markup parity with the table it replaces). */
  style?: React.CSSProperties
  /** Extra attributes for the cell: `data-*`, `aria-*`, `title`. No handlers. */
  cellProps?: (row: T, index: number) => AttrMap
}

/** Below this container width, priority-2 columns are hidden on tablet too. */
export const TABLET_P2_MIN_WIDTH = 900

const isPinned = <T,>(c: Column<T>) => !!c.pinned || c.card === 'status'

/**
 * Columns drawn as table cells. Desktop: all. Phone and tablet: priority 1,
 * priority 2 once the container is measured and at least 900 px (a width of 0
 * means "not measured yet" and hides priority 2, so a tablet never paints the
 * wide layout first), and always the pinned and status columns.
 */
export function visibleColumns<T>(columns: Column<T>[], tier: Tier, width: number): Column<T>[] {
  if (tier === 'desktop') return columns
  const maxPriority = tier === 'tablet' && width >= TABLET_P2_MIN_WIDTH ? 2 : 1
  return columns.filter(c => isPinned(c) || c.priority <= maxPriority)
}

export function hiddenColumns<T>(columns: Column<T>[], tier: Tier, width: number): Column<T>[] {
  const shown = new Set(visibleColumns(columns, tier, width))
  return columns.filter(c => !shown.has(c))
}

/**
 * What the row detail lists. Phone: every column (the card only carries a few),
 * tablet: the columns the table dropped, desktop: nothing. Row buttons are not
 * columns (`rowActions`), so they never appear here.
 */
export function detailColumns<T>(columns: Column<T>[], tier: Tier, width: number): Column<T>[] {
  if (tier === 'desktop') return []
  return tier === 'phone' ? columns : hiddenColumns(columns, tier, width)
}

export interface CardModel {
  title: ReactNode
  subtitle?: ReactNode
  value?: ReactNode
  valueCaption?: ReactNode
  status?: ReactNode
  /** Columns shown as small "label: value" lines under the title. */
  meta: { id: string; header: ReactNode; value: ReactNode }[]
}

/**
 * One row to one card. Exactly one title: the first `title` column, or the
 * first column when none is marked. Extra columns marked for the same slot
 * fall to `meta` rather than overwriting it.
 */
export function cardFromColumns<T>(columns: Column<T>[], row: T, index = 0): CardModel {
  const usable = columns
  const titleCol = usable.find(c => c.card === 'title') ?? usable[0]
  const model: CardModel = { title: titleCol ? (titleCol.cardCell ?? titleCol.cell)(row, index) : null, meta: [] }
  const taken = new Set<string>(titleCol ? ['title'] : [])
  for (const c of usable) {
    if (c === titleCol) continue
    const role = c.card ?? 'hidden'
    if (role === 'hidden') continue
    const value = (c.cardCell ?? c.cell)(row, index)
    if (role !== 'meta' && role !== 'title' && !taken.has(role)) {
      taken.add(role)
      model[role] = value
    } else {
      model.meta.push({ id: c.id, header: c.header, value })
    }
  }
  return model
}
