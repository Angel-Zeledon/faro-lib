'use client'
/**
 * The tab strip across the top of Pronósticos and the three analysis screens
 * that live under it (Escenarios, Impacto, Historial).
 *
 * Those three used to be sidebar entries of their own. Nobody opens them to
 * get the day's buying done — they open them to understand a forecast — so
 * the sidebar now carries Pronósticos alone and this strip moves between the
 * four. It sits between the top bar and the page, rendered by AppShell, so the
 * four screens did not have to be rewritten to carry it and it reads the same
 * on desktop and on a phone.
 *
 * On a phone it steps aside while a screen shows an in-page detail view with
 * its own back arrow (one SKU on /pronosticos), where a second row of
 * navigation would compete with that arrow.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useLanguage } from '@/contexts/LanguageContext'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import type { Tier } from '@/lib/breakpoints'
import { useMobileHeaderOverride } from '@/components/mobile/MobileHeaderContext'
import { ANALYSIS_TABS, SECTION_GROUPS, drawn, type Screen } from './navItems'
import { useTenantFacts } from '@/hooks/useTenantFacts'
import { getUser } from '@/lib/auth'

/** Height the strip takes, exported so a screen sized to the viewport
 *  (/pronosticos on desktop) can subtract it. */
export const SECTION_TABS_HEIGHT = 41
/** A finger needs 44px: the strip is that tall on a phone and a tablet. */
export const SECTION_TABS_HEIGHT_TOUCH = 44
export const sectionTabsHeight = (tier: Tier) => (tier === 'desktop' ? SECTION_TABS_HEIGHT : SECTION_TABS_HEIGHT_TOUCH)

const onRoute = (href: string, path: string) => path === href || path.startsWith(`${href}/`)

/** The strip's tabs for this path: the analysis screens the tenant has data
 *  for (plus the one open). Fewer than two is not a strip — a lone
 *  "Pronósticos" tab is chrome without a choice, so nothing is drawn. */
export function useSectionTabs(): Screen[] {
  const path  = usePathname()
  const facts = useTenantFacts()
  const group = SECTION_GROUPS.find(g => g.some(tab => onRoute(tab.href, path)))
  if (!group) return []
  const role = getUser()?.role
  const tabs = group.filter(tab => drawn(tab, role, facts, path))
  return tabs.length >= 2 ? tabs : []
}

/** Which edges of a horizontal scroller have more content past them. */
function useScrollEdges(deps: unknown[]) {
  const ref = useRef<HTMLElement>(null)
  const [edges, setEdges] = useState({ start: false, end: false })
  const measure = useCallback(() => {
    const el = ref.current
    if (!el) return
    const start = el.scrollLeft > 1
    const end = el.scrollLeft + el.clientWidth < el.scrollWidth - 1
    setEdges(prev => (prev.start === start && prev.end === end ? prev : { start, end }))
  }, [])
  useEffect(() => {
    measure()
    const el = ref.current
    if (!el || typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    // The strip's width does not change when a tab is added or its label
    // changes language: watch the tabs themselves.
    for (const child of Array.from(el.children)) ro.observe(child)
    return () => ro.disconnect()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [measure, ...deps])
  return { ref, edges, measure }
}

export default function SectionTabs() {
  const path   = usePathname()
  const { t }  = useLanguage()
  const tier   = useBreakpoint()
  const narrow = tier === 'phone'
  const touch  = tier !== 'desktop'
  const header = useMobileHeaderOverride()
  const tabs   = useSectionTabs()
  const { ref, edges, measure } = useScrollEdges([tabs.length, tier])

  // The active tab scrolls into view, so a strip wider than the screen never
  // opens with the current page past the edge.
  useEffect(() => {
    const el = ref.current?.querySelector<HTMLElement>('[aria-current="page"]')
    el?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }, [path, ref, tabs.length])

  if (tabs.length === 0) return null
  if (narrow && (header?.onBack || header?.backHref)) return null

  const fade = (side: 'left' | 'right'): React.CSSProperties => ({
    position: 'absolute', top: 0, bottom: 0, [side]: 0, width: 24, pointerEvents: 'none', zIndex: 1,
    background: `linear-gradient(to ${side === 'left' ? 'right' : 'left'}, var(--surface), transparent)`,
  })

  return (
    <div style={{ position: 'relative', flexShrink: 0, minWidth: 0 }}>
    {touch && edges.start && <span aria-hidden="true" data-edge-fade="start" style={fade('left')} />}
    {touch && edges.end && <span aria-hidden="true" data-edge-fade="end" style={fade('right')} />}
    <nav
      ref={ref}
      onScroll={touch ? measure : undefined}
      aria-label={t(tabs[0]?.href === ANALYSIS_TABS[0].href ? 'nav.analysis_tabs' : 'nav.orders_tabs')}
      className="section-tabs"
      data-scroll-x=""
      style={{
        display: 'flex', alignItems: 'stretch', gap: narrow ? 0 : 4,
        height: sectionTabsHeight(tier), boxSizing: 'border-box', flexShrink: 0,
        padding: narrow ? '0 4px' : touch ? '0 12px' : '0 20px',
        background: 'var(--surface)', borderBottom: '1px solid var(--border)',
        overflowX: 'auto', scrollbarWidth: 'none',
      }}
    >
      {tabs.map(({ href, labelKey, Icon }) => {
        const active = onRoute(href, path)
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? 'page' : undefined}
            className="tap-feedback"
            style={{
              display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7,
              padding: narrow ? '0 6px' : '0 12px',
              minHeight: touch ? 44 : undefined, minWidth: touch ? 44 : undefined,
              ...(narrow ? { flex: '1 0 auto' } : { flexShrink: 0 }),
              fontSize: 13, fontWeight: active ? 650 : 500, whiteSpace: 'nowrap',
              textDecoration: 'none',
              color: active ? 'var(--text)' : 'var(--muted)',
              // The indicator sits on the strip's own bottom rule, so the
              // active tab reads as the open page of the four.
              boxShadow: active ? 'inset 0 -2px 0 var(--accent)' : 'none',
              transition: 'color var(--dur-2) var(--ease-out), box-shadow var(--dur-2) var(--ease-out)',
            }}
          >
            {!narrow && <Icon size={14} strokeWidth={active ? 2.2 : 1.8} color={active ? 'var(--accent)' : 'currentColor'} aria-hidden="true" />}
            {t(labelKey)}
          </Link>
        )
      })}
    </nav>
    </div>
  )
}
