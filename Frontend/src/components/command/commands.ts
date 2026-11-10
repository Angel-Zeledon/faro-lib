import {
  ShoppingCart, ClipboardList, Package, Boxes, Truck, TrendingUp, Database,
  History, MessagesSquare, FlaskConical, Plug, Settings, Users, KeyRound,
  Upload, Plus, SunMoon, Languages, LifeBuoy, MessageSquare, ListChecks, ScrollText,
  Clock, Code2, ServerCog, User, ScanLine, FileCheck2, Scale, RefreshCw, Mic, type LucideIcon,
} from 'lucide-react'
import { siteHref } from '@/lib/siteUrls'
import type { InventoryStatusItem } from '@/lib/types'
import { nextLang } from '@/i18n/lang'
import type { Lang } from '@/i18n/translations'

/**
 * The Ctrl-K palette's command registry.
 *
 * Everything a command needs is data, so adding one is a single line in
 * `COMMANDS` (plus its i18n keys) — no branching anywhere else. Two kinds of
 * command exist: `href` ones, which the palette routes to, and `run` ones,
 * which get the small context below and do their work in place.
 */

export interface CommandContext {
  navigate:    (href: string) => void
  toggleTheme: () => void
  lang:        Lang
  setLang:     (l: Lang) => void
  /** Voice mode on/off (components/voice). Absent outside the signed-in shell. */
  toggleVoice?: () => void
}

export interface Command {
  id: string
  /** 'navigate' groups under "Ir a…", 'action' under "Acciones". */
  group: 'navigate' | 'action'
  /** i18n key for the label the user reads. */
  labelKey: string
  /**
   * i18n key holding a comma-separated synonym list ("ordenes, oc, compras").
   * Never rendered — it only widens what the user can type to reach the
   * command, so the Spanish stays in the locale layer with the rest of the
   * copy instead of being hardcoded here.
   */
  aliasKey?: string
  Icon: LucideIcon
  /** Backend `Feature` value gating this command; absent = always available. */
  adminOnly?: boolean
  /** Hidden for viewers, who cannot perform mutating actions. */
  writerOnly?: boolean
  href?: string
  run?: (ctx: CommandContext) => void
}

export const COMMANDS: Command[] = [
  // ── Go to ──────────────────────────────────────────────────────────────────
  { id: 'go.hoy',          group: 'navigate', href: '/compras',                 labelKey: 'nav.hoy',           aliasKey: 'cmd.alias.hoy',        Icon: ShoppingCart },
  { id: 'go.orders',       group: 'navigate', href: '/pedidos',             labelKey: 'nav.orders',        aliasKey: 'cmd.alias.orders',     Icon: ClipboardList },
  { id: 'go.skus',         group: 'navigate', href: '/pronosticos',                labelKey: 'nav.skus',          aliasKey: 'cmd.alias.skus',       Icon: Package },
  { id: 'go.inventory',    group: 'navigate', href: '/inventario',           labelKey: 'nav.inventory',     aliasKey: 'cmd.alias.inventory',  Icon: Boxes },
  { id: 'go.suppliers',    group: 'navigate', href: '/proveedores', labelKey: 'nav.suppliers',     aliasKey: 'cmd.alias.suppliers',  Icon: Truck },
  { id: 'go.roi',          group: 'navigate', href: '/impacto',       labelKey: 'nav.roi',           aliasKey: 'cmd.alias.roi',        Icon: TrendingUp },
  { id: 'go.data',         group: 'navigate', href: '/archivos',                labelKey: 'nav.data',          aliasKey: 'cmd.alias.data',       Icon: Database },
  { id: 'go.sessions',     group: 'navigate', href: '/historial',            labelKey: 'nav.sessions',      aliasKey: 'cmd.alias.sessions',   Icon: History },
  { id: 'go.analyst',      group: 'navigate', href: '/asistente',             labelKey: 'nav.analyst',       aliasKey: 'cmd.alias.analyst',    Icon: MessagesSquare },
  { id: 'go.scenarios',    group: 'navigate', href: '/escenarios',           labelKey: 'nav.scenarios',     aliasKey: 'cmd.alias.scenarios',  Icon: FlaskConical },
  { id: 'go.demand_plan',  group: 'navigate', href: '/plan-de-demanda',      labelKey: 'nav.demand_plan',   aliasKey: 'cmd.alias.demand_plan', Icon: FileCheck2 },
  { id: 'go.consensus',    group: 'navigate', href: '/consenso',             labelKey: 'nav.consensus',     aliasKey: 'cmd.alias.consensus',   Icon: Scale },
  // The palette lists EVERY screen, including the ones the sidebar now
  // reaches through Pronósticos, Inventario or Configuración: it is the power
  // user's shortcut past the hubs. It must still hide what role hides
  // (adminOnly, same rule as components/layout/navItems.ts) — a palette entry
  // to a screen the nav withholds is a back door, not a shortcut.
  { id: 'go.messages',     group: 'navigate', href: '/mensajes',             labelKey: 'nav.messages',      aliasKey: 'cmd.alias.messages',   Icon: MessageSquare },
  { id: 'go.inventory_setup', group: 'navigate', href: '/configurar-inventario', labelKey: 'nav.inventory_setup', aliasKey: 'cmd.alias.inventory_setup', Icon: ListChecks },
  { id: 'go.stock_count', group: 'navigate', href: '/conteo-fisico', labelKey: 'count.page_title', aliasKey: 'cmd.alias.stock_count', Icon: ScanLine, writerOnly: true },
  { id: 'go.inventory_sync', group: 'navigate', href: '/sincronizacion', labelKey: 'nav.inventory_sync', aliasKey: 'cmd.alias.inventory_sync', Icon: RefreshCw, writerOnly: true },
  { id: 'go.activity',    group: 'navigate', href: '/actividad',            labelKey: 'nav.activity',      aliasKey: 'cmd.alias.activity',   Icon: ScrollText },
  { id: 'go.config',       group: 'navigate', href: '/configuracion',        labelKey: 'nav.config',        aliasKey: 'cmd.alias.config',     Icon: Settings },
  { id: 'go.account',      group: 'navigate', href: '/mi-cuenta',            labelKey: 'nav.account',       aliasKey: 'cmd.alias.account',    Icon: User },
  { id: 'go.users',        group: 'navigate', href: '/usuarios',             labelKey: 'nav.users',                                           Icon: Users,        adminOnly: true },
  { id: 'go.automation',   group: 'navigate', href: '/automatizacion',       labelKey: 'nav.automation',    aliasKey: 'cmd.alias.automation', Icon: Clock,        adminOnly: true },
  { id: 'go.api',          group: 'navigate', href: '/api',                  labelKey: 'nav.api',                                             Icon: Code2 },
  { id: 'go.installation', group: 'navigate', href: '/instalacion',          labelKey: 'nav.installation',                                    Icon: ServerCog,    adminOnly: true },

  // ── Do ─────────────────────────────────────────────────────────────────────
  { id: 'act.upload',    group: 'action', href: '/ventas',   labelKey: 'cmd.upload_sales',    aliasKey: 'cmd.alias.upload',       Icon: Upload,    writerOnly: true },
  // The manual-PO modal is local state on /pedidos, so the intent travels in
  // the URL; the page opens the modal and cleans the query string up.
  { id: 'act.new_order', group: 'action', href: '/pedidos?new=1', labelKey: 'cmd.create_order',    aliasKey: 'cmd.alias.create_order', Icon: Plus,      writerOnly: true },
  { id: 'act.theme',     group: 'action',                         labelKey: 'cmd.toggle_theme',    aliasKey: 'cmd.alias.theme',        Icon: SunMoon,   run: c => c.toggleTheme() },
  { id: 'act.voice',     group: 'action',                         labelKey: 'cmd.voice_mode',      aliasKey: 'cmd.alias.voice',        Icon: Mic,       run: c => c.toggleVoice?.() },
  { id: 'act.language',  group: 'action',                         labelKey: 'cmd.toggle_language', aliasKey: 'cmd.alias.language',     Icon: Languages, run: c => c.setLang(nextLang(c.lang)) },
  // The help center is on the landing (maybe another origin): a new tab, not a route.
  { id: 'act.help',      group: 'action',                         labelKey: 'help.center',         aliasKey: 'cmd.alias.help',         Icon: LifeBuoy,  run: () => { window.open(siteHref('/docs'), '_blank', 'noopener') } },
]

/** What this user may reach. Role only: there are no locked features left. */
export function visibleCommands(role?: string): Command[] {
  return COMMANDS.filter(c => {
    if (c.adminOnly && role !== 'admin') return false
    if (c.writerOnly && role === 'viewer') return false
    return true
  })
}

// ── Ranking ──────────────────────────────────────────────────────────────────
// Commands and SKUs compete in one list, so their scores share a scale. The
// rule that matters: a SKU code the user typed out beats every command, and a
// SKU whose code merely *contains* the query does not. That keeps "ped" on
// Pedidos while "PED-4471" still lands on the product.

// Accent-insensitive: nobody types "pronostico" with the accent in a hurry,
// and half the SKU catalogs in the region carry them.
const DIACRITICS = /[\u0300-\u036f]/g
const norm = (s: string) =>
  s.toLowerCase().trim().normalize('NFD').replace(DIACRITICS, '')

/** `t` echoes the key back when a translation is missing; a key is not a
 *  synonym, so an unresolved alias list is simply no aliases. */
function aliasesOf(cmd: Command, t: (k: string) => string): string[] {
  if (!cmd.aliasKey) return []
  const raw = t(cmd.aliasKey)
  if (raw === cmd.aliasKey) return []
  return norm(raw).split(',').map(a => a.trim()).filter(Boolean)
}

export function scoreCommand(cmd: Command, query: string, t: (k: string) => string): number {
  const q = norm(query)
  if (!q) return 0
  const label = norm(t(cmd.labelKey))
  if (label === q) return 900
  if (label.startsWith(q)) return 700
  // Word-start inside a multi-word label ("Nueva orden" ← "orden").
  if (label.split(/\s+/).some(w => w.startsWith(q))) return 550
  const aliases = aliasesOf(cmd, t)
  if (aliases.some(a => a === q || a.startsWith(q))) return 500
  if (label.includes(q) || aliases.some(a => a.includes(q))) return 300
  return 0
}

export function scoreSku(item: InventoryStatusItem, query: string): number {
  const q = norm(query)
  if (!q) return 0
  const sku  = norm(item.sku)
  const name = norm(item.display_name ?? '')
  if (sku === q) return 1000
  // A four-character head of a code is someone typing a code; one or two
  // letters is someone on their way to a word, and words are what commands
  // are made of — so short prefixes score below a command's 700.
  if (sku.startsWith(q)) return q.length >= 4 ? 800 : 650
  if (name.startsWith(q)) return 600
  if (sku.includes(q) || name.includes(q)) return 400
  const other = [item.category, item.brand, item.barcode, item.supplier]
  if (other.some(v => v && norm(v).includes(q))) return 200
  return 0
}
