'use client'
import { useState, useEffect, useRef, useCallback } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import Link from 'next/link'
import { ChevronRight, ChevronLeft, Search } from 'lucide-react'
import { getSessions } from '@/lib/api'
import type { SessionInfo } from '@/lib/types'
import AlertBell from '@/components/alerts/AlertBell'
import MessagesBadge from '@/components/messages/MessagesBadge'
import TrainingPill from './TrainingPill'
import TourLauncher from '@/components/tour/TourLauncher'
import VoiceToggle from '@/components/voice/VoiceToggle'
import TopBarOverflowMenu from './TopBarOverflowMenu'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import { useSkuSearch } from '@/contexts/SkuSearchContext'
import { useMobileHeaderOverride } from '@/components/mobile/MobileHeaderContext'
import { SCREENS, isSectionTab, screenFor } from './navItems'
import type { LocalNotice } from '@/components/alerts/types'
import { useToast } from '@/contexts/ToastContext'
import { usePlanning } from '@/contexts/PlanningContext'
import { useLanguage } from '@/contexts/LanguageContext'

// Titles resolved via i18n so they follow the language toggle.
const PAGE_TITLE_KEYS: Record<string, string> = {
  // Two screens since 2026-11-03, each named for itself.
  '/archivos':      'data.page_title',
  '/ventas':        'topbar.title_data',
  '/asistente':     'topbar.title_analyst',
  '/configuracion': 'nav.config',
  // Same words as the Configuración hub card that leads here, so the bar
  // confirms where the click went ("Configuración › Usuarios").
  '/mi-cuenta':     'nav.account',
  '/usuarios':      'nav.users',
  '/automatizacion': 'nav.automation',
  '/api':           'nav.api',
  '/instalacion':   'nav.installation',
  '/modelo-ia':     'aiProvider.page_title',
  '/actividad':     'nav.activity',
  '/configurar-inventario': 'nav.inventory_setup',
  '/conteo-fisico': 'count.page_title',
  '/sincronizacion': 'nav.inventory_sync',
  '/escenarios':    'nav.scenarios',
  '/impacto':       'nav.roi',
  '/pronosticos':   'skus.page_title',
  '/pedidos':       'orders.page_title',
  '/mensajes':      'messages.page_title',
  '/historial':     'sessions.page_title',
  // Not a registered screen (reached from Pronósticos): without this the bar
  // would fall back to the brand.
  '/proveedores/scorecard': 'scorecard.title',
  // Not a registered screen either: only where a checkout sends the buyer
  // back (the plan itself lives in Mi cuenta). Named so the bar is not blank.
  '/facturacion':   'nav.billing',
  '/precision':     'precision.page_title',
}

// Granularity label of the active session, reusing the planning vocabulary.
const GRAIN_KEY: Record<string, string> = {
  daily: 'planning.daily', weekly: 'planning.weekly', monthly: 'planning.monthly',
}

// The page owns its session picker (deep links `/pronosticos?session=<id>` and
// compare mode can point at a session other than the tenant's active one), so
// a global badge here would contradict what that page is actually showing.
const PATHS_WITH_OWN_SESSION_PICKER = ['/pronosticos']

export default function TopBar() {
  const path    = usePathname()
  const { t }   = useLanguage()
  const tier    = useBreakpoint()
  const narrow  = tier === 'phone'
  const tablet  = tier === 'tablet'
  const router  = useRouter()
  const search  = useSkuSearch()
  const headerOverride = useMobileHeaderOverride()
  // A secondary screen names the sidebar entry it lives under: a breadcrumb
  // on desktop, a back arrow on a phone. Only on the screen's own route — a
  // deeper sub-route already has its own way back.
  const screen  = screenFor(path)
  // The analysis screens are tabs of Pronósticos and carry their own tab strip
  // (SectionTabs): a breadcrumb back to Pronósticos would say it twice.
  const parent  = screen?.parent && screen.href === path
    && !isSectionTab(path)
    ? SCREENS.find(s => s.href === screen.parent) ?? null
    : null
  // The bar owns "where am I": the route's title map, then the screen's own
  // sidebar label, and the brand only on a route that is not a screen.
  const title   = PAGE_TITLE_KEYS[path] ? t(PAGE_TITLE_KEYS[path])
    : screen ? t(screen.labelKey) : 'StockAI'
  const { addToast } = useToast()
  // Active-session badge source of truth.
  //
  // This used to read a dedicated ActiveSessionContext, whose setter was never
  // called anywhere — activeSessionId stayed null forever and the badge never
  // rendered. That context has been deleted rather than wired up: PlanningContext
  // already holds `active_session_id` straight from the server-side resolver
  // (`planning_service.resolve_active_session`), which is the very session every
  // screen loads its numbers from. A second client-side "active session" store
  // would have to be pushed from each page and could drift from the resolver;
  // reading the resolver's answer cannot.
  const planning = usePlanning()?.planning ?? null

  const [time,        setTime]        = useState('')
  const [notifs,      setNotifs]      = useState<LocalNotice[]>([])
  const [sessions,    setSessions]    = useState<SessionInfo[]>([])

  const prevStatus  = useRef<Map<string, string>>(new Map())
  const initDone    = useRef(false)
  const timeoutRef  = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    const tick = () => setTime(new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }))
    tick()
    const id = setInterval(tick, 10000)
    return () => clearInterval(id)
  }, [])

  const poll = useCallback(async (): Promise<boolean> => {
    try {
      const list: SessionInfo[] = await getSessions({ background: true })
      setSessions(list)
      const fresh: LocalNotice[] = []

      list.forEach(s => {
        const prev = prevStatus.current.get(s.session_id)
        prevStatus.current.set(s.session_id, s.status)
        if (!initDone.current || prev === s.status) return

        if (s.status === 'COMPLETED' && prev !== 'COMPLETED') {
          addToast(t('topbar.notif_complete_title'), `"${s.name}" ${t('topbar.notif_complete_body')}`, 'success')
          fresh.push({ id: `${s.session_id}-done-${Date.now()}`, title: t('topbar.notif_complete_title'), body: `"${s.name}" ${t('topbar.notif_complete_body')}`, type: 'success', time: new Date(), read: false })
        } else if (s.status === 'FAILED' && prev !== 'FAILED') {
          addToast(t('topbar.notif_failed_title'), `"${s.name}" ${t('topbar.notif_failed_body')}`, 'error')
          fresh.push({ id: `${s.session_id}-fail-${Date.now()}`, title: t('topbar.notif_failed_title'), body: `"${s.name}" ${t('topbar.notif_failed_body')}`, type: 'error', time: new Date(), read: false })
        }
      })

      initDone.current = true
      if (fresh.length) setNotifs(prev => [...fresh, ...prev].slice(0, 30))

      return list.some(s => s.status === 'RUNNING' || s.status === 'QUEUED')
    } catch {
      return false
    }
  }, [addToast, t])

  useEffect(() => {
    let cancelled = false
    async function schedule() {
      if (cancelled) return
      const active = await poll()
      if (cancelled) return
      timeoutRef.current = setTimeout(schedule, active ? 5000 : 30000)
    }
    schedule()
    return () => {
      cancelled = true
      if (timeoutRef.current) clearTimeout(timeoutRef.current)
    }
  }, [poll])

  // The bell itself lives in components/alerts/AlertBell: it owns the durable,
  // server-side alert history (`GET /alerts` — what the 08:00 UTC loop sent,
  // failed deliveries included) and takes these in-session training notices as
  // a second, clearly separate source. They are not the same thing: these are
  // gone on reload and have no server record.
  const markLocalRead = useCallback(
    () => setNotifs(prev => prev.map(n => ({ ...n, read: true }))), [])
  const clearLocal = useCallback(() => setNotifs([]), [])

  // Resolve the badge against the list this bar already polls — no extra fetch.
  // Stays null when the tenant has no completed session, when planning has not
  // loaded yet, or when the id is not in the polled page, so the badge simply
  // does not render instead of showing a placeholder.
  const activeSession = planning?.active_session_id && !PATHS_WITH_OWN_SESSION_PICKER.includes(path)
    ? sessions.find(s => s.session_id === planning.active_session_id) ?? null
    : null
  // Granularity only matters when the tenant actually has siblings of the same
  // upload (daily/weekly/monthly): "demo1" and "demo1 · weekly" are different
  // plans whose coverage numbers are counted in different units.
  const grain = (planning?.available_periods.length ?? 0) > 1 ? activeSession?.granularity : null
  const grainLabel = grain ? t(GRAIN_KEY[grain] ?? '') : ''
  // Coarser family siblings are created with the machine-appended English
  // suffix " · <granularity>" (family_service). Drop it from the display name
  // when the localized chip is already saying the same thing.
  // Newer runs carry the label in the language they were created in, older
  // ones the English identifier; either is dropped.
  const suffixes = grain ? [` · ${grain}`, ` · ${grainLabel}`] : []
  const matched = activeSession && grainLabel
    ? suffixes.find(sfx => activeSession.name.endsWith(sfx)) : undefined
  const sessionLabel = activeSession && matched
    ? activeSession.name.slice(0, -matched.length)
    : activeSession?.name ?? ''

  // Narrow screens: the desktop bar measured 409–461px on a 360px phone, so
  // the bell and "report a problem" sat past the right edge and the clock
  // wrapped onto two lines. Here it is title + "⋯" + bell, every control
  // 44px: the clock goes (the phone shows the time already), the active-session
  // crumb goes (it only links to /historial, reachable from the nav), and the
  // secondary actions move into the overflow menu — none of them removed.
  if (narrow) {
    // Title: a screen's own override, then the desktop title map, then the
    // nav label for the route (so /inventario reads "Inventario", not the
    // brand), then the brand.
    const mobileTitle = headerOverride?.title
      ?? (PAGE_TITLE_KEYS[path] ? t(PAGE_TITLE_KEYS[path]) : screen ? t(screen.labelKey) : 'StockAI')
    // Back: a screen's in-page detail view, a nested route
    // (/proveedores/scorecard → /proveedores), or a screen that lives under
    // a hub (/usuarios → /configuracion, like a phone's own settings). The
    // analysis screens are tabs of Pronósticos and switch with the tab strip
    // instead. Top-level screens have the tab bar.
    const segments = path.split('/').filter(Boolean)
    const isAnalysisTab = isSectionTab(path)
    const parentHref = segments.length > 1
      ? `/${segments.slice(0, -1).join('/')}`
      : parent && !isAnalysisTab ? parent.href : null
    const onBack = headerOverride?.onBack
      ?? (headerOverride?.backHref ? () => router.push(headerOverride.backHref!) : null)
      ?? (parentHref ? () => router.push(parentHref) : null)
    return (
      <header style={{
        height: 'calc(52px + env(safe-area-inset-top, 0px))',
        paddingTop: 'env(safe-area-inset-top, 0px)',
        boxSizing: 'border-box',
        display: 'flex', alignItems: 'center', gap: 2,
        paddingLeft: onBack ? 0 : 16, paddingRight: 4,
        borderBottom: '1px solid var(--border)',
        background: 'var(--surface)',
        flexShrink: 0, position: 'relative', zIndex: 20, minWidth: 0,
      }}>
        {onBack && (
          <button
            type="button"
            onClick={onBack}
            aria-label={t('mobile.back')}
            className="tap-feedback"
            style={{
              all: 'unset', boxSizing: 'border-box', cursor: 'pointer', flexShrink: 0,
              width: 44, height: 44, marginLeft: 2, borderRadius: 10,
              display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--text)',
            }}
          >
            <ChevronLeft size={24} aria-hidden="true" />
          </button>
        )}
        <h1 key={mobileTitle} className="mobile-title-enter" style={{
          flex: 1, minWidth: 0, margin: 0,
          fontSize: 17, fontWeight: 700, color: 'var(--text)', letterSpacing: '-0.01em',
          overflow: 'hidden', overflowWrap: 'anywhere',
        }}>
          {mobileTitle}
        </h1>
        {/* The command palette had no visible way in on a phone (Ctrl K only). */}
        <button
          type="button"
          onClick={search.open}
          aria-label={t('shell.search_label')}
          className="tap-feedback"
          style={{
            all: 'unset', boxSizing: 'border-box', cursor: 'pointer', flexShrink: 0,
            width: 44, height: 44, borderRadius: 10,
            display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--muted)',
          }}
        >
          <Search size={20} aria-hidden="true" />
        </button>
        <TopBarOverflowMenu />
        <VoiceToggle compact />
        <AlertBell
          localNotices={notifs}
          onLocalRead={markLocalRead}
          onClearLocal={clearLocal}
        />
      </header>
    )
  }

  return (
    <header style={{
      height: 52,
      display: 'flex', alignItems: 'center', justifyContent: 'space-between',
      gap: 12,
      padding: tablet ? '0 12px 0 16px' : '0 24px',
      borderBottom: '1px solid var(--border)',
      background: 'var(--surface)',
      flexShrink: 0, position: 'relative', zIndex: 20, minWidth: 0,
    }}>

      {/* Title + breadcrumb */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, flex: tablet ? '0 1 auto' : undefined }}>
        {parent && (
          <>
            <Link
              href={parent.href}
              style={{
                fontSize: 14, fontWeight: 500, color: 'var(--muted)', textDecoration: 'none', letterSpacing: '-0.01em',
                // A finger's target on a tablet: the whole bar height, not the 19px of the text.
                display: 'inline-flex', alignItems: 'center', minHeight: tablet ? 44 : undefined,
              }}
            >
              {t(parent.labelKey)}
            </Link>
            <ChevronRight size={13} color="var(--border-strong)" aria-hidden="true" />
          </>
        )}
        <h1 style={{ fontSize: 14, fontWeight: 700, color: 'var(--text)', letterSpacing: '-0.01em' }}>
          {title}
        </h1>
        {activeSession && (
          <>
            <ChevronRight size={13} color="var(--border-strong)" />
            {/* Status indicator, not a control. Planning always uses the newest
                completed run (planning_service.resolve_active_session) and no
                screen switches it, so the link only opens the history to see
                earlier runs — its title must not promise a switch there. */}
            <Link
              href="/historial"
              title={t('topbar.active_session_title')}
              style={{
                display: 'flex', alignItems: 'center', gap: 6,
                textDecoration: 'none', color: 'inherit',
                minHeight: tablet ? 44 : undefined,
              }}
            >
              <span style={{ fontSize: 12, color: 'var(--muted)', fontWeight: 500, maxWidth: 180, overflow: 'hidden', overflowWrap: 'anywhere', }}>
                {sessionLabel}
              </span>
              {grainLabel && (
                <span style={{
                  fontSize: tablet ? 12 : 10, fontWeight: 600, color: 'var(--dim)',
                  border: '1px solid var(--border)', borderRadius: 4, padding: '1px 5px',
                  whiteSpace: 'nowrap',
                }}>
                  {grainLabel}
                </span>
              )}
            </Link>
          </>
        )}
      </div>

      <div style={{ display: 'flex', alignItems: 'center', gap: tablet ? 4 : 16, flex: tablet ? 1 : undefined, justifyContent: 'flex-end', minWidth: 0 }}>
        {/* The search field: a button that opens the command palette (every
            product and every screen). It was reachable only by Ctrl K, which
            nobody can find and no tablet has. */}
        <button
          type="button"
          onClick={search.open}
          aria-label={t('shell.search_label')}
          className="tap-feedback"
          style={{
            all: 'unset', boxSizing: 'border-box', cursor: 'pointer',
            display: 'flex', alignItems: 'center', gap: 8,
            height: tablet ? 44 : 32, padding: '0 10px', borderRadius: 8,
            flex: tablet ? '1 1 auto' : undefined, maxWidth: tablet ? 360 : undefined, minWidth: 0,
            marginRight: tablet ? 4 : 0,
            border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--muted)',
            fontSize: 13,
          }}
        >
          <Search size={tablet ? 18 : 14} aria-hidden="true" style={{ flexShrink: 0 }} />
          <span style={{ flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', textAlign: 'left' }}>
            {t('shell.search_label')}
          </span>
          {!tablet && (
            <kbd style={{
              flexShrink: 0, fontFamily: 'inherit', fontSize: 11, lineHeight: 1, color: 'var(--dim)',
              border: '1px solid var(--border)', borderRadius: 4, padding: '2px 5px',
            }}>{t('shell.search_hint')}</kbd>
          )}
        </button>

        {/* The planning-period selector used to sit here, labelled "Ver por".
            It reads as a view toggle and is nothing of the sort: it decides
            which trained sibling feeds the purchasing panel, inventory AND the
            daily alert emails, it is stored per TENANT, and only an admin may
            change it. It now lives in Settings, where an account-wide setting
            belongs, and the screens state which grain they are using.

            The global SKU search left too: /skus and /inventory each have
            their own search box, so this was a third way to do the same thing
            from a bar that should only carry what is true everywhere. */}

        {!tablet && (
          <span style={{ fontSize: 12, color: 'var(--dim)', fontVariantNumeric: 'tabular-nums' }}>
            {time}
          </span>
        )}

        {/* Training in progress / just finished — server-driven, see TrainingContext */}
        <TrainingPill />

        {/* Unread direct messages — renders nothing on plans without messaging.
            On a tablet, messages and the tour sit in the "⋯" menu instead. */}
        {!tablet && <MessagesBadge />}

        {/* Voice mode on/off (also Ctrl+Shift+Space and the palette). */}
        <VoiceToggle compact={tablet} />

        {/* Replay the guided tour. Only appears on screens that have one, so
            it is never a dead control, and it is how someone who dismissed the
            tour on their first visit gets it back. */}
        {!tablet && <TourLauncher />}

        {tablet && <TopBarOverflowMenu />}

        {/* Notification bell — durable alert history + this session's notices */}
        <AlertBell
          localNotices={notifs}
          onLocalRead={markLocalRead}
          onClearLocal={clearLocal}
        />

      </div>
    </header>
  )
}
