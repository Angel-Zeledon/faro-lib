'use client'
import type { ElementType } from 'react'
import {
  TrendingUp, Package, MessagesSquare, Users, User,
  ShoppingCart, Truck, Upload, ClipboardList, History, Database,
  FlaskConical, ListChecks, MessageSquare, Target, Clock, Code2, ServerCog,
  ScrollText, Settings, ScanLine, ClipboardCheck, FileCheck2, Network, Scale, Mail,
  RefreshCw, Factory, Handshake, Tags,
} from 'lucide-react'
import { has, moduleOn, UNKNOWN_FACTS, type TenantFacts } from '@/lib/tenantFacts'

// ── Screen registry ───────────────────────────────────────────────────────────
//
// Every app screen, once. The sidebar used to list all of them (18 entries in
// five groups), which made the daily screens hard to find among the ones a
// buyer opens twice a year. Now the sidebar carries only the daily screens and
// each secondary screen names the sidebar entry it lives under (`parent`), so:
//   · the sidebar and the phone tab bar highlight that parent while you are on
//     the secondary screen (/escenarios lights up Pronósticos);
//   · the desktop top bar shows a breadcrumb back to it ("Configuración ›
//     Usuarios") and the phone header shows a back arrow;
//   · the command palette still lists every screen (components/command).
// No route was removed or renamed — users have shared these URLs.

export interface Screen {
  href:       string
  labelKey:   string
  Icon:       ElementType
  /** Hidden from non-admins wherever it is listed (there are no plan locks). */
  adminOnly?: boolean
  /** The primary entry (sidebar / tab bar) this screen is reached from. */
  parent?:    string
  /** Presentation rule for a screen that is only EMPTY until the tenant uses
   *  it: drawn in the sidebar, tab strips and settings hub once this holds for
   *  what the tenant already has (lib/tenantFacts). The screen works without
   *  it and says itself how to start, so voice mode still offers it
   *  (`canReach`): "abre el plan de demanda" opens it before the first version
   *  exists. Unknown counts must answer true (`has` does). */
  drawnWhen?: (facts: TenantFacts) => boolean
  /** A DECISION about who the screen is for, not an empty state: the owner's
   *  (/mensajes for a company of one) or a gate the role check does not
   *  cover (/instalacion for a non-operator). Neither drawn nor offered to
   *  voice mode while it fails. Never a lock either — the route stays
   *  reachable by URL and from the command palette, and the screen you are on
   *  is always drawn. Unknown counts must answer true. */
  visibleWhen?: (facts: TenantFacts) => boolean
}

export const SETTINGS_HREF = '/configuracion'

export const SCREENS: Screen[] = [
  // ── Daily screens: the sidebar ─────────────────────────────────────────────
  { href: '/compras',               labelKey: 'nav.hoy',             Icon: ShoppingCart },
  { href: '/pedidos',               labelKey: 'nav.orders',          Icon: ClipboardList },
  { href: '/inventario',            labelKey: 'nav.inventory',       Icon: Package },
  { href: '/proveedores',           labelKey: 'nav.suppliers',       Icon: Truck,        drawnWhen: f => has(f.suppliers) },
  { href: '/pronosticos',           labelKey: 'nav.skus',            Icon: TrendingUp },
  { href: '/asistente',             labelKey: 'nav.analyst',         Icon: MessagesSquare },
  { href: SETTINGS_HREF,            labelKey: 'nav.config',          Icon: Settings },

  // ── Under Inventario ───────────────────────────────────────────────────────
  // Kept flat as /configurar-inventario rather than nested under /inventario,
  // so it can never inherit a layout that screen does not want.
  { href: '/configurar-inventario', labelKey: 'nav.inventory_setup', Icon: ListChecks,   parent: '/inventario' },
  // Counted with the phone, from Inventario's menu and the command palette. Not
  // a sidebar entry: it is a task done now and then, not a daily screen.
  { href: '/conteo-fisico',         labelKey: 'count.page_title',    Icon: ScanLine,     parent: '/inventario' },
  // Inventory kept in step with the customer's own database (a connected
  // SQL / MongoDB source). Reached from Inventario and from a database source.
  { href: '/sincronizacion',        labelKey: 'nav.inventory_sync',  Icon: RefreshCw,    parent: '/inventario' },

  // ── Under Pronósticos: the analysis tabs (ANALYSIS_TABS below) ─────────────
  { href: '/escenarios',            labelKey: 'nav.scenarios',       Icon: FlaskConical, parent: '/pronosticos', drawnWhen: f => has(f.completedSessions) },
  { href: '/historial',             labelKey: 'nav.sessions',        Icon: History,      parent: '/pronosticos', drawnWhen: f => has(f.completedSessions, 2) },
  // Forecast vs. reality: how past forecasts turned out against what sold.
  // Reached from Pronósticos and Historial, not one of the analysis tabs. It
  // must be registered: an unregistered route has no parent, so the rail fell
  // back to whichever screen was visited before it.
  { href: '/precision',             labelKey: 'precision.page_title', Icon: Target,      parent: '/pronosticos', drawnWhen: f => has(f.completedSessions) },
  // Frozen demand plan versions and their sign-off (a record and a
  // measurement; it moves no purchase recommendation). Drawn only for a tenant
  // that already keeps versions (owner's review, 2026-11-03): it overlapped
  // Consenso (both freeze an approved version and measure it against sales)
  // and only Consenso's version reaches purchasing, so a buyer approving a
  // plan here and seeing no order change was confused, not helped. The route,
  // its data and the command palette entry stay — and voice mode reaches it
  // (owner, 2026-11-13: "abre el plan de demanda" must open it before the
  // first version exists; the screen says how to save one).
  { href: '/plan-de-demanda',       labelKey: 'nav.demand_plan',     Icon: FileCheck2,   parent: '/pronosticos', drawnWhen: f => has(f.completedSessions) && has(f.demandPlans) },
  // S&OP consensus: functions adjust the statistical forecast, an approver
  // publishes one agreed version, and only that version reaches planning.
  // Several areas proposing is the point, so a company of one does not see it
  // (a decision: voice mode does not open it either). Before the first
  // forecast it is only empty.
  { href: '/consenso',              labelKey: 'nav.consensus',       Icon: Scale,        parent: '/pronosticos', drawnWhen: f => has(f.completedSessions), visibleWhen: f => has(f.teammates) },

  // ── Under Pedidos ──────────────────────────────────────────────────────────
  // What the orders added up to. It reads purchase orders only, so it moved
  // from the forecast tabs to sit next to the orders it counts (2026-11-03).
  { href: '/impacto',               labelKey: 'nav.roi',             Icon: Target,       parent: '/pedidos', drawnWhen: f => has(f.completedSessions) },

  // ── Under Configuración (the /configuracion hub lists them) ────────────────
  // Also the plan and its payment ("Uso y límites" › "Plan y pago"). The
  // /facturacion route is deliberately NOT registered here: it repeated that
  // same card as a second screen. It stays alive only as the page Stripe,
  // PayPal and ONVO send the buyer back to ("confirming your payment"), so it
  // is neither drawn nor offered to voice mode (owner, 2026-11-13).
  { href: '/mi-cuenta',             labelKey: 'nav.account',         Icon: User,         parent: SETTINGS_HREF },
  { href: '/usuarios',              labelKey: 'nav.users',           Icon: Users,        parent: SETTINGS_HREF, adminOnly: true },
  // "Mis ventas" (load and train) and "Fuentes de datos" (the files and
  // connections) are two screens since 2026-11-03, each with its own entry.
  { href: '/ventas',                labelKey: 'nav.data',            Icon: Upload,       parent: SETTINGS_HREF },
  { href: '/archivos',              labelKey: 'data.page_title',     Icon: Database,     parent: SETTINGS_HREF },
  // Who must approve which purchase orders. A row in the hub, never in the
  // sidebar; it only matters to a tenant that wants the workflow.
  { href: '/aprobaciones',          labelKey: 'nav.po_approval',     Icon: ClipboardCheck, parent: SETTINGS_HREF, adminOnly: true },
  // A holding and its subsidiaries: consolidated read-only views for whoever was
  // granted access, and the link / grant administration for admins. NOT
  // adminOnly: the person who reads the views is usually not an administrator.
  { href: '/organizacion',          labelKey: 'nav.organization',    Icon: Network,      parent: SETTINGS_HREF },
  // Recurring management reports by email. Admins and analysts define them; a
  // viewer who opens the URL is told it is not for them.
  { href: '/reportes-programados',  labelKey: 'nav.scheduled_reports', Icon: Mail,        parent: SETTINGS_HREF },
  { href: '/automatizacion',        labelKey: 'nav.automation',      Icon: Clock,        parent: SETTINGS_HREF, adminOnly: true },
  // NOT adminOnly: an analyst is exactly who wires a customer's own system up
  // to the public API, and the page only ever acts with the key the reader
  // pastes into it — never with their session.
  { href: '/api',                   labelKey: 'nav.api',             Icon: Code2,        parent: SETTINGS_HREF, drawnWhen: f => has(f.apiKeys) },
  // adminOnly hides it from an analyst; the INSTANCE tab inside it is gated
  // again by INSTANCE_ADMIN_EMAILS, because `admin` is a role inside a tenant
  // and the deployment's credentials are not a tenant's to read.
  { href: '/instalacion',           labelKey: 'nav.installation',    Icon: ServerCog,    parent: SETTINGS_HREF, adminOnly: true, visibleWhen: f => f.isInstanceOperator !== false },
  // The other half of the bell, which only carries what needs a decision.
  // Reached from the bell's "see all" link and from Configuración.
  // Drawn only for a company with teammates (owner confirmed 2026-11-10).
  { href: '/actividad',             labelKey: 'nav.activity',        Icon: ScrollText,   parent: SETTINGS_HREF, visibleWhen: f => has(f.teammates) },

  // ── Optional modules (backend/modules/): drawn only for a company that
  // switched them on in Configuración › Módulos opcionales. ───────────────────
  { href: '/calidad-y-merma',       labelKey: 'nav.module_quality',     Icon: Factory,   visibleWhen: f => moduleOn(f, 'quality') },
  { href: '/compras-estrategicas',  labelKey: 'nav.module_procurement', Icon: Handshake, visibleWhen: f => moduleOn(f, 'procurement') },
  { href: '/precios-y-margenes',    labelKey: 'nav.module_pricing',     Icon: Tags,      visibleWhen: f => moduleOn(f, 'pricing') },

  // ── No parent: reached from the top bar's messages icon (and "Más") ────────
  // Drawn only for a company with teammates (owner confirmed 2026-11-10).
  { href: '/mensajes',              labelKey: 'nav.messages',        Icon: MessageSquare, visibleWhen: f => has(f.teammates) },
]

/** The sidebar's daily screens, in order (owner, 2026-11-10: the assistant
 *  second, Pronósticos under it). Configuración is pinned separately at the
 *  foot of the rail (SETTINGS_ITEM). */
const PRIMARY = ['/compras', '/asistente', '/pronosticos', '/pedidos', '/inventario', '/proveedores']

/** Standalone tools that belong to no single flow (a what-if, an upload, the
 *  inbox, the activity log). The desktop sidebar lists them under the daily
 *  screens; each lights itself when open. */
const TOOLS = ['/ventas', '/archivos', '/escenarios', '/mensajes', '/actividad',
  '/calidad-y-merma', '/compras-estrategicas', '/precios-y-margenes']

const byHref = (href: string) => SCREENS.find(s => s.href === href)!

export const NAV: Screen[] = PRIMARY.map(byHref)
export const TOOLS_NAV: Screen[] = TOOLS.map(byHref)
export const SETTINGS_ITEM: Screen = byHref(SETTINGS_HREF)

/** Pronósticos and the analysis screens reached from it, shown as one tab
 *  strip at the top of all of them (components/layout/SectionTabs.tsx). */
export const ANALYSIS_TABS: Screen[] =
  ['/pronosticos', '/escenarios', '/historial', '/plan-de-demanda', '/consenso'].map(byHref)

/** Pedidos and what the orders added up to. */
export const ORDERS_TABS: Screen[] = ['/pedidos', '/impacto'].map(byHref)

/** Every tab strip; the first entry of each is the sidebar screen it hangs off. */
export const SECTION_GROUPS: Screen[][] = [ANALYSIS_TABS, ORDERS_TABS]

/** True when `href` is drawn as a tab of a strip (no breadcrumb, no back arrow). */
export const isSectionTab = (href: string) => SECTION_GROUPS.some(g => g.some(tab => tab.href === href))

/** Role and the screen's `visibleWhen` and `drawnWhen` rules decide whether an
 *  entry is DRAWN (there are no plan locks and nothing is ever blocked: see
 *  Screen.visibleWhen). Without `facts` the rules are skipped, i.e. the entry
 *  is shown. */
export function canSee(
  screen: Screen, role: string | undefined | null, facts: TenantFacts = UNKNOWN_FACTS,
): boolean {
  if (!canReach(screen, role, facts)) return false
  return screen.drawnWhen ? screen.drawnWhen(facts) : true
}

/** Whether voice mode may open the screen (the list it sends with every
 *  request, and the one its local resolver matches): the role and the
 *  `visibleWhen` decision, but not `drawnWhen` — a screen that is only empty
 *  works, and says how to start. */
export function canReach(
  screen: Screen, role: string | undefined | null, facts: TenantFacts = UNKNOWN_FACTS,
): boolean {
  if (screen.adminOnly && role !== 'admin') return false
  return screen.visibleWhen ? screen.visibleWhen(facts) : true
}

/** `canReach` by path, for a shortcut that lives outside the nav (the top
 *  bar's Mensajes icon and overflow entry): it obeys the same owner decision
 *  as the nav entry, so a one-user company sees no Mensajes anywhere. An
 *  unregistered path is not this registry's to refuse. */
export function canReachHref(
  href: string, role: string | undefined | null, facts: TenantFacts = UNKNOWN_FACTS,
): boolean {
  const screen = SCREENS.find(s => s.href === href)
  return screen ? canReach(screen, role, facts) : true
}

/** The screens voice mode may open, in registry order. */
export function reachableScreens(
  role: string | undefined | null, facts: TenantFacts = UNKNOWN_FACTS,
): Screen[] {
  return SCREENS.filter(s => canReach(s, role, facts))
}

/** `canSee`, except the screen the user is standing on is always drawn, so a
 *  hidden entry reached by URL never leaves the navigation without a "you are
 *  here". */
export function drawn(
  screen: Screen, role: string | undefined | null, facts: TenantFacts, path: string,
): boolean {
  return routeMatches(screen.href, path) || canSee(screen, role, facts)
}

const routeMatches = (href: string, path: string) => path === href || path.startsWith(`${href}/`)

/** The registered screen `path` belongs to (sub-routes included). */
export function screenFor(path: string): Screen | undefined {
  return SCREENS.find(s => routeMatches(s.href, path))
}

/** True when `path` is this entry's route, one of its sub-routes, or a
 *  secondary screen that lives under it. */
export function navItemMatches(item: Screen, path: string): boolean {
  if (routeMatches(item.href, path)) return true
  return screenFor(path)?.parent === item.href
}

/** The primary entries (sidebar / tab bar), Configuración included. */
const PRIMARY_HREFS = [...PRIMARY, ...TOOLS, SETTINGS_HREF]

/** The primary entry `path` itself belongs to, or null on a secondary screen. */
export function primaryFor(path: string): string | null {
  return PRIMARY_HREFS.find(h => routeMatches(h, path)) ?? null
}

/**
 * Which primary entry to light up. On a primary screen, that screen. On a
 * secondary one (no menu entry of its own), the screen's registered parent —
 * /sincronizacion lights Inventario — and only for a screen with no parent,
 * the primary the user came from.
 *
 * The origin used to win over the parent. It is remembered for the whole tab,
 * so a sync opened from the assistant's answer lit "Asistente IA", and
 * /conteo-fisico after the dashboard lit "Panel de compras": the rail named a
 * place the user was not in.
 */
export function activePrimary(path: string, origin: string | null): string | null {
  return primaryFor(path) ?? screenFor(path)?.parent ?? origin ?? null
}

const ORIGIN_KEY = 'stockai_nav_origin'

/** Remember the last primary screen visited (per tab, sessionStorage). */
export function rememberOrigin(path: string): string | null {
  const primary = primaryFor(path)
  try {
    if (primary) sessionStorage.setItem(ORIGIN_KEY, primary)
    return primary ?? sessionStorage.getItem(ORIGIN_KEY)
  } catch {
    return primary
  }
}
