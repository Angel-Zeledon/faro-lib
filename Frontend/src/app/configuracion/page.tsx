'use client'
/**
 * /configuracion — the settings home.
 *
 * The sidebar used to list eighteen screens, and the owner's reading of it was
 * right: a menu that size hides the five screens a buyer opens every day among
 * the ones opened twice a year. The sidebar now carries the daily screens and
 * this one entry; everything else that is "set up once, look at sometimes"
 * lives here, one click further, each row linking to the screen that already
 * existed. Nothing here edits anything — it is an index, so no screen had to be
 * rewritten and every old URL still works.
 *
 * Layout: ONE column, one width, on desktop and phone alike. Each section is a
 * small heading over a single card; every row in every card is the same height
 * with the same icon tile, so nothing staggers. The earlier card grid mixed
 * cards of one and three rows and a "Legal" card of a different shape, which
 * read as misaligned boxes.
 *
 * Which rows are drawn follows the same presentation rules as the sidebar
 * (components/layout/navItems.ts `visibleWhen`, fed by hooks/useTenantFacts):
 * a row for something the tenant has no use for yet is left out, never locked —
 * the screens stay reachable by URL and from the command palette.
 */
import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { ChevronRight, Search, Sparkles, User, X } from 'lucide-react'
import { COMMANDS } from '@/components/command/commands'
import { getUser, type AuthUser } from '@/lib/auth'
import { roleLabel } from '@/lib/enumLabels'
import { useLanguage } from '@/contexts/LanguageContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { SCREENS, canSee, type Screen } from '@/components/layout/navItems'
import { useTenantFacts, type TenantFacts } from '@/hooks/useTenantFacts'
import LegalLinks from '@/components/legal/LegalLinks'
import InboundEmailCard from '@/components/inbound/InboundEmailCard'
import AuditStreamCard from '@/components/audit/AuditStreamCard'
import OptionalModulesCard from '@/components/settings/OptionalModulesCard'

interface Row { screen: Screen; descKey: string }
interface Section { id: string; titleKey: string; rows: Row[] }

const screen = (href: string) => SCREENS.find(s => s.href === href)!

// Order is deliberate: who works here, what goes in, what runs on its own,
// what already happened, and the deployment itself last (operators only).
const SECTIONS: Section[] = [
  { id: 'team', titleKey: 'hub.team_title', rows: [
    { screen: screen('/usuarios'), descKey: 'hub.users_desc' },
    { screen: screen('/aprobaciones'), descKey: 'hub.po_approval_desc' },
    { screen: screen('/organizacion'), descKey: 'hub.organization_desc' },
  ] },
  { id: 'data', titleKey: 'hub.data_title', rows: [
    { screen: screen('/ventas'),                descKey: 'hub.sales_desc' },
    { screen: screen('/archivos'),              descKey: 'hub.files_desc' },
    { screen: screen('/configurar-inventario'), descKey: 'hub.inventory_setup_desc' },
  ] },
  { id: 'connect', titleKey: 'hub.connect_title', rows: [
    { screen: screen('/automatizacion'), descKey: 'hub.automation_desc' },
    { screen: screen('/reportes-programados'), descKey: 'hub.scheduled_reports_desc' },
    { screen: screen('/api'),            descKey: 'hub.api_desc' },
  ] },
  { id: 'activity', titleKey: 'hub.activity_title', rows: [
    { screen: screen('/actividad'), descKey: 'activity.subtitle' },
  ] },
  { id: 'installation', titleKey: 'hub.installation_title', rows: [
    { screen: screen('/instalacion'), descKey: 'hub.installation_desc' },
  ] },
]

const ACCOUNT_HREF = '/mi-cuenta'

/** True only when every count is known and zero: nothing connected yet. */
const nothingConnected = (f: TenantFacts) =>
  [f.apiKeys, f.webhooks, f.schedules].every(n => n === 0)

// One size for every row, so no card is taller than its neighbour by accident.
const ROW_MIN_HEIGHT = 68

/** Lower-case, accents off: "facturacion" finds "Facturación". */
const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

interface Hit { href: string; Icon: Screen['Icon']; title: string; description: string; score: number }

export default function SettingsHubPage() {
  const { t }  = useLanguage()
  const narrow = useIsNarrow()
  // Read after mount: the cached identity lives in localStorage, which does
  // not exist while the page renders on the server.
  const [user, setUser] = useState<AuthUser | null>(null)
  useEffect(() => { setUser(getUser()) }, [])
  const facts = useTenantFacts('connect')

  const sections = SECTIONS
    .map(s => ({
      ...s,
      rows: s.rows
        .filter(r => canSee(r.screen, user?.role, facts))
        // Nothing connected yet: say in one line that this is optional.
        .map(r => r.screen.href === '/automatizacion' && nothingConnected(facts)
          ? { ...r, descKey: 'hub.connect_optional_desc' }
          : r),
    }))
    .filter(s => s.rows.length > 0)

  const name = user ? (user.full_name || user.email.split('@')[0]) : ''

  // Word search (owner's request, 2026-11-03): every row of this hub, and every
  // other screen the reader may open, matched on its name, its one-line
  // description and the palette's aliases ("roi, ahorro" for Impacto), so
  // "cobro", "whatsapp" or "llave" finds the screen without knowing its name.
  const [q, setQ] = useState('')
  const hits = useMemo<Hit[]>(() => {
    const terms = fold(q).split(/\s+/).filter(Boolean)
    if (!terms.length) return []
    const descOf = new Map<string, string>()
    for (const s of SECTIONS) for (const r of s.rows) descOf.set(r.screen.href, r.descKey)
    descOf.set(ACCOUNT_HREF, 'hub.account_desc')
    const entries: Omit<Hit, 'score'>[] = SCREENS
      .filter(sc => canSee(sc, user?.role, facts))
      .map(sc => ({
        href: sc.href, Icon: sc.Icon, title: t(sc.labelKey),
        // A screen outside this hub says where it lives instead.
        description: descOf.has(sc.href) ? t(descOf.get(sc.href)!)
          : sc.parent ? t('hub.search_in', { place: t(SCREENS.find(p => p.href === sc.parent)?.labelKey ?? '') })
          : t('hub.search_in_menu'),
      }))
    if (user?.role === 'admin' || user?.role === 'analyst') {
      entries.push({ href: '/modelo-ia', Icon: Sparkles, title: t('aiProvider.page_title'), description: t('hub.ai_model_desc') })
    }
    const out: Hit[] = []
    for (const e of entries) {
      const cmd = COMMANDS.find(c => c.href === e.href)
      const alias = cmd?.aliasKey ? t(cmd.aliasKey) : ''
      const ft = fold(e.title), fd = fold(e.description), fa = fold(alias === cmd?.aliasKey ? '' : alias)
      let score = 0
      let ok = true
      for (const term of terms) {
        const inT = ft.includes(term), inA = fa.includes(term), inD = fd.includes(term)
        if (!inT && !inA && !inD) { ok = false; break }
        score += (inT ? 6 : 0) + (inA ? 3 : 0) + (inD ? 1 : 0)
      }
      if (ok) out.push({ ...e, score })
    }
    return out.sort((a, b) => b.score - a.score)
  }, [q, user, facts, t])
  const searching = q.trim().length > 0

  return (
    <div style={{ width: '100%', maxWidth: 720, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 24 }}>
      {/* The top bar already says "Configuración" (a phone's app bar too):
          only the one-line purpose here, on desktop. */}
      {!narrow && (
        <p style={{ margin: 0, fontSize: 13, color: 'var(--muted)', lineHeight: 1.5 }}>
          {t('hub.subtitle')}
        </p>
      )}

      <div role="search" style={{
        display: 'flex', alignItems: 'center', gap: 10, padding: '0 12px', minHeight: 44,
        background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12,
        marginTop: narrow ? 0 : -12,
      }}>
        <Search size={16} aria-hidden="true" style={{ color: 'var(--dim)', flexShrink: 0 }} />
        <input
          type="text"
          value={q}
          onChange={e => setQ(e.target.value)}
          onKeyDown={e => { if (e.key === 'Escape') setQ('') }}
          placeholder={t('hub.search_placeholder')}
          aria-label={t('hub.search_label')}
          autoComplete="off"
          style={{ all: 'unset', flex: 1, minWidth: 0, fontSize: narrow ? 16 : 14, color: 'var(--text)', padding: '10px 0' }}
        />
        {searching && (
          <button type="button" onClick={() => setQ('')} aria-label={t('hub.search_clear')} title={t('hub.search_clear')}
            style={{ all: 'unset', cursor: 'pointer', display: 'flex', color: 'var(--dim)', padding: 6 }}>
            <X size={15} aria-hidden="true" />
          </button>
        )}
      </div>

      {searching ? (
        <HubSection id="search" title={t('hub.search_results')}>
          {hits.length === 0 ? (
            <p role="status" style={{ margin: 0, padding: '16px', fontSize: 13.5, color: 'var(--muted)', lineHeight: 1.5 }}>
              {t('hub.search_empty')}
            </p>
          ) : hits.map((h, i) => {
            const Icon = h.Icon
            return (
              <HubRow
                key={h.href}
                href={h.href}
                icon={<Icon size={ICON_SIZE} strokeWidth={ICON_STROKE} aria-hidden="true" />}
                title={h.title}
                description={h.description}
                last={i === hits.length - 1}
              />
            )
          })}
        </HubSection>
      ) : (<>

      <HubSection id="account" title={t('hub.account_title')}>
        <HubRow
          href={ACCOUNT_HREF}
          icon={<User size={ICON_SIZE} strokeWidth={ICON_STROKE} aria-hidden="true" />}
          title={name || t('nav.account')}
          description={user ? `${user.email} · ${roleLabel(t, user.role)}` : t('hub.account_desc')}
          last
        />
      </HubSection>

      {sections.map(s => (
        <HubSection key={s.id} id={s.id} title={t(s.titleKey)}>
          {s.rows.map(({ screen: sc, descKey }, i) => {
            const Icon = sc.Icon
            return (
              <HubRow
                key={sc.href}
                href={sc.href}
                icon={<Icon size={ICON_SIZE} strokeWidth={ICON_STROKE} aria-hidden="true" />}
                title={t(sc.labelKey)}
                description={t(descKey)}
                last={i === s.rows.length - 1}
              />
            )
          })}
          {/* Sales by e-mail: the address is a credential, so only an admin
              sees the card (the endpoints refuse everybody else too). */}
          {s.id === 'data' && user?.role === 'admin' && (
            <div style={{ borderTop: '1px solid var(--border)' }}>
              <InboundEmailCard />
            </div>
          )}
          {/* Continuous audit export to the SIEM: admin only, like the trail itself. */}
          {s.id === 'connect' && user?.role === 'admin' && (
            <div style={{ borderTop: '1px solid var(--border)' }}>
              <AuditStreamCard />
            </div>
          )}
        </HubSection>
      ))}

      {/* Which AI model the company's assistant runs on. Admins edit it,
          analysts read it; a viewer has nothing to do there (the API refuses). */}
      {(user?.role === 'admin' || user?.role === 'analyst') && (
        <HubSection id="ai" title={t('hub.ai_title')}>
          <HubRow
            href="/modelo-ia"
            icon={<Sparkles size={ICON_SIZE} strokeWidth={ICON_STROKE} aria-hidden="true" />}
            title={t('aiProvider.page_title')}
            description={t('hub.ai_model_desc')}
            last
          />
        </HubSection>
      )}

      {/* Optional modules (backend/modules/): off until an administrator switches
          one on; everyone sees which ones the company uses. */}
      <HubSection id="modules" title={t('modules.section_title')}>
        <OptionalModulesCard />
      </HubSection>

      <HubSection id="legal" title={t('legal.group')}>
        <div style={{ padding: '6px 8px', minHeight: ROW_MIN_HEIGHT - 12, display: 'flex', alignItems: 'center' }}>
          <LegalLinks />
        </div>
      </HubSection>
      </>)}
    </div>
  )
}

// One icon size and weight for the whole screen (components/ui/icons.ts: 18-22
// inside tiles, default-to-light stroke).
const ICON_SIZE = 18
const ICON_STROKE = 1.7

function HubSection({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={`hub-${id}`} style={{ minWidth: 0 }}>
      <h2 id={`hub-${id}`} style={{
        margin: '0 4px 8px', fontSize: 12, fontWeight: 700, color: 'var(--dim)',
        textTransform: 'uppercase', letterSpacing: '0.06em',
      }}>
        {title}
      </h2>
      <div style={{
        background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12,
        overflow: 'hidden',
      }}>
        {children}
      </div>
    </section>
  )
}

function HubRow({ href, icon, title, description, last }: {
  href: string
  icon: React.ReactNode
  title: string
  description: string
  last?: boolean
}) {
  return (
    <Link href={href} className="hub-row tap-feedback" style={{
      display: 'flex', alignItems: 'center', gap: 14, textDecoration: 'none',
      minHeight: ROW_MIN_HEIGHT, boxSizing: 'border-box', padding: '12px 16px',
      color: 'var(--text)',
      borderBottom: last ? 'none' : '1px solid var(--border)',
    }}>
      <span aria-hidden="true" style={{
        width: 36, height: 36, borderRadius: 9, flexShrink: 0,
        background: 'var(--accent-dim)', color: 'var(--accent)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
      }}>
        {icon}
      </span>
      <span style={{ flex: 1, minWidth: 0 }}>
        <span style={{ display: 'block', fontSize: 14, fontWeight: 600, lineHeight: 1.3, overflowWrap: 'anywhere' }}>
          {title}
        </span>
        <span style={{ display: 'block', marginTop: 2, fontSize: 13, color: 'var(--muted)', lineHeight: 1.4, overflowWrap: 'anywhere' }}>
          {description}
        </span>
      </span>
      <ChevronRight size={16} color="var(--dim)" aria-hidden="true" style={{ flexShrink: 0 }} />
    </Link>
  )
}
