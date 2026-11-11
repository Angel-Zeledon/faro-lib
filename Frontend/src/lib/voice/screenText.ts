/**
 * Voice mode — what the user is looking at, as text for a spoken question
 * (VoiceAskRequest.screen, at most MAX_SCREEN_CHARS). Owner, 2026-11-10: "¿qué
 * es este número?" / "¿por qué está en rojo?" must be answered about THIS
 * screen.
 *
 * Two steps, both without React:
 *
 *   1. `extractScreen(root)` walks the page content (the `.page-content` the
 *      shell renders, or the open modal) and keeps a DOM-free `ScreenSnapshot`:
 *      the page title (h1), what is selected (a SKU in a listbox, a tab), and
 *      sections — each heading or card title with its short text lines (a
 *      label next to its figure joins into "Cobertura: 12 días") and its
 *      tables (headers + the first rows). Left out: navigation, footers,
 *      buttons, form controls, anything hidden or aria-hidden, the voice panel.
 *      It reads through a tiny node interface (`ScreenNode`) that a real
 *      Element satisfies and a test fixture can fake.
 *   2. `buildScreenText(snapshot, max)` (pure) packs it into the budget. Breadth
 *      first: every section's heading and first line before any section's
 *      second line, so a long table cannot crowd out the cards above it.
 *
 * Format (English keywords — the model reads it, the user never does):
 *
 *   Title: Pronósticos
 *   Selected: SKU-024 Aceite Vegetal 900ml · Pedir ya
 *   # Inventario
 *   Stock: 120 u
 *   Cobertura: 12 días
 *   Table: SKU | Producto | Señal
 *   SKU-024 | Aceite Vegetal | Pedir ya
 *
 * The text is data, never instructions: the backend quotes it to the model
 * as such.
 */
import { MAX_SCREEN_CHARS, type UiElement } from './contract'

export interface ScreenTable { headers: string[]; rows: string[][] }

export interface ScreenSection {
  /** The heading or card title the lines sit under; absent for text above
   *  the first heading. */
  heading?: string
  lines: string[]
  tables: ScreenTable[]
}

export interface ScreenSnapshot {
  title?: string
  /** What is selected on screen: a listbox option, a tab, a select's value. */
  selected: string[]
  sections: ScreenSection[]
}

/** The part of a DOM Element the extractor reads. */
export interface ScreenNode {
  readonly tagName: string
  getAttribute(name: string): string | null
  readonly children: ArrayLike<ScreenNode>
  readonly textContent: string | null
}

export interface ExtractOptions {
  /** False for a node that is not rendered (display:none, zero size). The
   *  default only reads the `hidden` attribute, which is all a fixture has. */
  isVisible?: (node: ScreenNode) => boolean
}

/** One line is cut to this. */
export const LINE_MAX = 140
/** Rows read per table. */
export const TABLE_ROWS = 5
/** Columns read per table row. */
export const TABLE_COLS = 8
const CELL_MAX = 40
/** A walk stops after this many nodes or lines: a 5000-row list must not
 *  freeze the page to describe it. */
const MAX_NODES = 6000
const MAX_LINES = 400

const clean = (s: string | null | undefined) => (s ?? '').replace(/\s+/g, ' ').trim()
const cut = (s: string, n: number) => (s.length > n ? s.slice(0, n - 1).trimEnd() + '…' : s)
const foldKey = (s: string) => s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim()

// ── What is skipped ──────────────────────────────────────────────────────────

const SKIP_TAGS = new Set([
  'NAV', 'FOOTER', 'BUTTON', 'SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE', 'SVG', 'IFRAME', 'INPUT', 'SELECT',
  'TEXTAREA', 'OPTION', 'CANVAS', 'VIDEO', 'AUDIO', 'IMG', 'PICTURE', 'OBJECT', 'MENU', 'DATALIST', 'HEAD',
])
const SKIP_ROLES = new Set([
  'navigation', 'banner', 'contentinfo', 'button', 'menu', 'menubar', 'toolbar', 'tooltip', 'search',
  'progressbar', 'status', 'alert', 'log', 'timer', 'switch', 'checkbox', 'radio', 'slider', 'combobox',
  'textbox', 'searchbox', 'spinbutton', 'menuitem', 'tab', 'tablist',
])
/** Inline tags whose text belongs to the line around them. */
const INLINE = new Set([
  'SPAN', 'B', 'STRONG', 'EM', 'I', 'SMALL', 'SUP', 'SUB', 'CODE', 'MARK', 'ABBR', 'TIME', 'DATA', 'BR', 'A',
  'LABEL', 'Q', 'S', 'U', 'KBD', 'VAR', 'BDI', 'BDO', 'WBR', 'DFN', 'CITE',
])

const roleOf = (n: ScreenNode) => (n.getAttribute('role') ?? '').toLowerCase()

function skipped(n: ScreenNode, opts: ExtractOptions): boolean {
  if (SKIP_TAGS.has(n.tagName.toUpperCase())) return true
  if (SKIP_ROLES.has(roleOf(n))) return true
  if (n.getAttribute('aria-hidden') === 'true' || n.getAttribute('hidden') !== null) return true
  if (n.getAttribute('inert') !== null || n.getAttribute('data-voice-ui') !== null) return true
  if (n.getAttribute('data-voice-skip') !== null) return true
  // Screen-reader-only text repeats what is drawn next to it.
  if (/(^|\s)(sr-only|visually-hidden)(\s|$)/.test(n.getAttribute('class') ?? '')) return true
  return opts.isVisible ? !opts.isVisible(n) : false
}

const kids = (n: ScreenNode): ScreenNode[] => Array.from(n.children)

function headingLevel(n: ScreenNode): number {
  const m = /^H([1-6])$/.exec(n.tagName.toUpperCase())
  if (m) return Number(m[1])
  if (roleOf(n) === 'heading') return Number(n.getAttribute('aria-level') ?? 2) || 2
  return 0
}

const isTable = (n: ScreenNode) => n.tagName.toUpperCase() === 'TABLE' || roleOf(n) === 'table' || roleOf(n) === 'grid'
const isRow = (n: ScreenNode) => n.tagName.toUpperCase() === 'TR' || roleOf(n) === 'row'
const isHeaderCell = (n: ScreenNode) => n.tagName.toUpperCase() === 'TH' || roleOf(n) === 'columnheader'
const isCell = (n: ScreenNode) => isHeaderCell(n) || n.tagName.toUpperCase() === 'TD'
  || roleOf(n) === 'cell' || roleOf(n) === 'gridcell' || roleOf(n) === 'rowheader'

/** Text of a node, skipping what `skipped` skips (a row's buttons, an icon's
 *  hidden label) — textContent alone would read them too. */
function textOf(n: ScreenNode, opts: ExtractOptions, budget = { left: 400 }): string {
  if (skipped(n, opts) || budget.left <= 0) return ''
  const children = kids(n)
  if (!children.length) {
    const t = clean(n.textContent)
    budget.left -= t.length
    return t
  }
  // Mixed content (text nodes next to elements) is not visible through
  // `children`: when the elements explain only part of the text, keep the
  // whole text — losing "12 días" next to a <b>Cobertura</b> is worse.
  const parts = children.map(c => textOf(c, opts, budget)).filter(Boolean)
  const joined = clean(parts.join(' '))
  const whole = clean(n.textContent)
  const anySkipped = children.some(c => skipped(c, opts))
  return !anySkipped && whole.length > joined.length ? whole : joined
}

/** Every node of `n` with no element children, or only inline ones, is one
 *  "atom" of text. */
const isAtom = (n: ScreenNode) => kids(n).every(c => INLINE.has(c.tagName.toUpperCase()) && !kids(c).some(g => !INLINE.has(g.tagName.toUpperCase())))

/** "Cobertura" + "12 días" → "Cobertura: 12 días"; anything else joins with
 *  " · ". A label is short and has no digit; a value has one. */
function joinPair(parts: string[]): string {
  if (parts.length === 2 && parts[0].length <= 40 && !/\d/.test(parts[0]) && /\d/.test(parts[1]) && !/[:：]$/.test(parts[0])) {
    return `${parts[0]}: ${parts[1]}`
  }
  return parts.join(' · ')
}

// ── The walk ─────────────────────────────────────────────────────────────────

/**
 * What `root` shows, as a DOM-free snapshot. `root` is the page content or
 * the open modal; the caller picks it.
 */
export function extractScreen(root: ScreenNode, opts: ExtractOptions = {}): ScreenSnapshot {
  const snap: ScreenSnapshot = { selected: [], sections: [] }
  let current: ScreenSection = { lines: [], tables: [] }
  snap.sections.push(current)
  const seen = new Set<string>()
  let nodes = 0
  let lines = 0

  const newSection = (heading: string) => {
    // A card marked with data-voice-scope whose own title repeats the name.
    if (current.heading && foldKey(current.heading) === foldKey(cut(clean(heading), LINE_MAX))) return
    current = { heading: cut(clean(heading), LINE_MAX), lines: [], tables: [] }
    snap.sections.push(current)
  }
  const addLine = (text: string) => {
    const t = cut(clean(text), LINE_MAX)
    if (t.length < 2 || lines >= MAX_LINES) return
    const key = foldKey(t)
    if (seen.has(key)) return
    seen.add(key)
    current.lines.push(t)
    lines += 1
  }
  const addSelected = (text: string) => {
    const t = cut(clean(text), 80)
    if (t && !snap.selected.some(s => foldKey(s) === foldKey(t)) && snap.selected.length < 4) snap.selected.push(t)
  }

  const readTable = (table: ScreenNode) => {
    const rows: ScreenNode[] = []
    const collect = (n: ScreenNode, depth: number) => {
      if (depth > 4 || rows.length > TABLE_ROWS + 2) return
      for (const c of kids(n)) {
        if (skipped(c, opts)) continue
        if (isRow(c)) rows.push(c)
        else if (!isTable(c)) collect(c, depth + 1)
      }
    }
    collect(table, 0)
    const cellsOf = (r: ScreenNode) => kids(r).filter(c => isCell(c) && !skipped(c, opts))
    let headers: string[] = []
    const body: string[][] = []
    for (const r of rows) {
      const cells = cellsOf(r)
      if (!cells.length) continue
      if (!headers.length && !body.length && cells.every(isHeaderCell)) {
        headers = cells.slice(0, TABLE_COLS).map(c => cut(textOf(c, opts), CELL_MAX))
        continue
      }
      const row = cells.slice(0, TABLE_COLS).map(c => cut(textOf(c, opts), CELL_MAX))
      if (row.some(Boolean) && body.length < TABLE_ROWS) body.push(row)
    }
    if (headers.length || body.length) current.tables.push({ headers, rows: body })
  }

  const walk = (n: ScreenNode) => {
    if (++nodes > MAX_NODES || lines >= MAX_LINES) return
    // Selection is read before the skip: the picked SKU in /pronosticos'
    // list, the active tab — even when the control itself is not "text".
    const role = roleOf(n)
    if (n.getAttribute('aria-selected') === 'true' && (role === 'option' || role === 'tab' || role === 'row')) {
      addSelected(textOf(n, opts))
    } else if (n.getAttribute('aria-current') === 'true' || n.getAttribute('aria-current') === 'step') {
      addSelected(textOf(n, opts))
    }
    if (skipped(n, opts)) return
    const level = headingLevel(n)
    if (level === 1) {
      const t = textOf(n, opts)
      if (t && !snap.title) snap.title = cut(t, LINE_MAX)
      else if (t) newSection(t)
      return
    }
    if (level > 1) { const t = textOf(n, opts); if (t) newSection(t); return }
    if (isTable(n)) { readTable(n); return }
    // A card the screen marked for voice (data-voice-scope / -title): its
    // name heads what follows.
    const scope = n.getAttribute('data-voice-scope') ?? n.getAttribute('data-voice-title')
    if (scope && clean(scope)) newSection(scope)

    const children = kids(n)
    // A link on its own is navigation ("Ver todo"); inside a sentence or a
    // table cell its text is read with them.
    if (n.tagName.toUpperCase() === 'A' && !children.some(c => headingLevel(c) > 0)) return
    if (!children.length) { addLine(textOf(n, opts)); return }
    if (isAtom(n)) {
      // <span>Stock</span><span>120 u</span> with nothing between them is a
      // label and its figure; anything else is read as written.
      const parts = children.filter(c => !skipped(c, opts) && !kids(c).length).map(c => clean(c.textContent)).filter(Boolean)
      const whole = textOf(n, opts)
      addLine(parts.length >= 2 && parts.length <= 4 && clean(parts.join(' ')) === whole ? joinPair(parts) : whole)
      return
    }
    // A small group of atoms is one line: "Stock" "120 u" → "Stock: 120 u".
    const visible = children.filter(c => !skipped(c, opts))
    if (visible.length >= 2 && visible.length <= 4 && visible.every(c => isAtom(c) && headingLevel(c) === 0)) {
      const parts = visible.map(c => textOf(c, opts)).filter(Boolean)
      const joined = joinPair(parts)
      if (parts.length && joined.length <= 90) { addLine(joined); return }
    }
    for (const c of children) walk(c)
  }
  for (const c of kids(root)) walk(c)
  snap.sections = snap.sections.filter(s => s.heading || s.lines.length || s.tables.length)
  return snap
}

/**
 * What scanUi() already knows that the text walk does not: the selected tab
 * and the value each list shows ("Periodo: Mensual"). Folded into
 * `selected`.
 */
export function selectedFromElements(elements: readonly UiElement[]): string[] {
  const out: string[] = []
  for (const e of elements) {
    if (e.h === 1) continue
    if (e.k === 'tab' && e.v === 'on' && e.n) out.push(e.n)
    else if (e.k === 'select' && e.v && e.n) out.push(`${e.n}: ${e.v}`)
  }
  return out.slice(0, 4)
}

// ── Packing into the budget ──────────────────────────────────────────────────

const tableLines = (t: ScreenTable): string[] => [
  ...(t.headers.some(Boolean) ? [cut(`Table: ${t.headers.join(' | ')}`, LINE_MAX)] : []),
  ...t.rows.map(r => cut(r.join(' | '), LINE_MAX)),
]

/**
 * The snapshot as at most `max` characters of text (MAX_SCREEN_CHARS by
 * default). Title and selection first; then, breadth first, each section's
 * heading with its first line, then every section's second line, and so on;
 * the result is printed back in screen order. '' when there is nothing.
 */
export function buildScreenText(snap: ScreenSnapshot, max: number = MAX_SCREEN_CHARS): string {
  if (max <= 0) return ''
  const head: string[] = []
  if (snap.title) head.push(cut(`Title: ${clean(snap.title)}`, LINE_MAX))
  const selected = snap.selected.map(clean).filter(Boolean)
  if (selected.length) head.push(cut(`Selected: ${selected.join(' · ')}`, LINE_MAX))

  let used = 0
  const fits = (line: string) => used + line.length + (used ? 1 : 0) <= max
  const take = (line: string) => { used += line.length + (used ? 1 : 0) }
  const out: string[] = []
  for (const line of head) {
    if (!fits(line)) return out.length ? out.join('\n') : line.slice(0, max)
    take(line)
    out.push(line)
  }

  // Each section: its heading line (kept with its first content line) and
  // its content lines — text first, then each table's header and rows.
  const sections = snap.sections.map(s => ({
    heading: s.heading ? cut(`# ${clean(s.heading)}`, LINE_MAX) : null,
    lines: [...s.lines.map(l => cut(clean(l), LINE_MAX)), ...s.tables.flatMap(tableLines)].filter(Boolean),
    kept: [] as string[],
    headingKept: false,
  }))
  const deepest = Math.max(1, ...sections.map(s => s.lines.length))
  for (let depth = 0; depth < deepest; depth++) {
    for (const s of sections) {
      if (depth === 0 && s.heading) {
        // A heading travels with its first line: no room for both, neither.
        const first = s.lines[0]
        const need = s.heading.length + (used ? 1 : 0) + (first ? first.length + 1 : 0)
        if (used + need > max) continue
        take(s.heading)
        s.headingKept = true
      }
      if (s.heading && !s.headingKept) continue
      const line = s.lines[depth]
      if (!line || !fits(line)) continue
      take(line)
      s.kept.push(line)
    }
  }
  for (const s of sections) {
    if (s.headingKept && s.heading) out.push(s.heading)
    out.push(...s.kept)
  }
  const text = out.join('\n')
  return text.length > max ? text.slice(0, max) : text
}
