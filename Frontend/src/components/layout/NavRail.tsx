'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { Menu, Search } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useSidebar } from '@/contexts/SidebarContext'
import { useSkuSearch } from '@/contexts/SkuSearchContext'
import { useTenantFacts } from '@/hooks/useTenantFacts'
import { useAttentionCounts } from '@/hooks/useAttention'
import { useDmUnread } from '@/lib/dmUnread'
import { getUser } from '@/lib/auth'
import { BrandMark } from '@/components/brand/BrandMark'
import { NAV, drawn, activePrimary, rememberOrigin, type Screen } from './navItems'
import AttentionDot from './AttentionDot'
import Sidebar from './Sidebar'

/**
 * The tablet's navigation: a 72 px rail down the left edge (700 to 1279 px).
 *
 * A warehouse tablet gets the daily screens as icon-over-label buttons, a
 * search button, and "Más", which opens the full sidebar as a 280 px drawer
 * over the page. The page keeps every pixel the rail does not take (a 220 px
 * sidebar at 768 left 548).
 *
 * The labels are the short ones the phone tab bar uses: 72 px holds about 11
 * characters at 12 px. A phone has the bottom bar instead, a desktop the
 * sidebar; AppShell picks one by tier and `.nav-rail` (globals.css) is also
 * display:none outside the tablet range, so the first paint reserves the right
 * space before the tier is known.
 */
const SHORT_LABEL: Record<string, string> = {
  '/compras': 'mobile.tab_panel',
  '/asistente': 'mobile.tab_assistant',
}

export default function NavRail() {
  const path = usePathname()
  const { t } = useLanguage()
  const { drawerOpen, openDrawer, closeDrawer } = useSidebar()
  const search = useSkuSearch()
  const facts = useTenantFacts()
  const attention = useAttentionCounts()
  const unread = useDmUnread()

  const role = getUser()?.role
  const items = NAV.filter(item => drawn(item, role, facts, path))

  // Which entry to light: the same rule as the sidebar (a secondary screen
  // lights the entry it lives under). Anything the rail does not carry
  // (Configuración, Mensajes, Mis ventas ...) lights "Más".
  const [origin, setOrigin] = useState<string | null>(null)
  useEffect(() => { setOrigin(rememberOrigin(path)) }, [path])
  const lit = activePrimary(path, origin)
  const moreLit = !!lit && !items.some(i => i.href === lit)

  // Leaving the tablet range (rotating a window, a desktop resize) unmounts
  // the rail; the drawer must not stay open behind it.
  useEffect(() => () => closeDrawer(), [closeDrawer])

  const itemBox: React.CSSProperties = {
    all: 'unset', boxSizing: 'border-box', cursor: 'pointer', position: 'relative',
    width: '100%', height: 56, flexShrink: 0,
    display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 3,
    textDecoration: 'none', borderRadius: 8,
  }
  const labelStyle: React.CSSProperties = {
    maxWidth: '100%', padding: '0 2px', boxSizing: 'border-box',
    fontSize: 12, lineHeight: 1.1, letterSpacing: '-0.01em',
    overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
  }

  const renderItem = (item: Screen) => {
    const { href, labelKey, Icon } = item
    const active = lit === href
    const waiting = href === '/pedidos' ? attention.orders : href === '/proveedores' ? attention.suppliers : 0
    return (
      <Link
        key={href}
        href={href}
        aria-current={active ? 'page' : undefined}
        className={`rail-item tap-feedback ${active ? 'rail-item-active' : ''}`}
        style={{
          ...itemBox,
          background: active ? 'var(--sidebar-active-bg)' : 'transparent',
          color: active ? 'var(--sidebar-text-active)' : 'var(--sidebar-text)',
          fontWeight: active ? 600 : 400,
        }}
      >
        <Icon size={24} strokeWidth={active ? 2.2 : 1.8} aria-hidden="true" />
        <span style={labelStyle}>{t(SHORT_LABEL[href] ?? labelKey)}</span>
        {waiting > 0 && (
          <span style={{ position: 'absolute', top: 3, left: 'calc(50% + 8px)' }}>
            <AttentionDot count={waiting} />
          </span>
        )}
      </Link>
    )
  }

  return (
    <>
      <nav
        data-nav-rail=""
        aria-label={t('shell.rail_label')}
        className="nav-rail"
        style={{
          width: 'calc(72px + var(--safe-left))', minWidth: 'calc(72px + var(--safe-left))',
          boxSizing: 'border-box', flexDirection: 'column', alignItems: 'center', gap: 4,
          padding: '10px 4px 8px', paddingLeft: 'calc(4px + var(--safe-left))',
          background: 'var(--sidebar-bg)', borderRight: '1px solid var(--sidebar-border)',
          overflowY: 'auto', overflowX: 'hidden',
        }}
      >
        <BrandMark size={34} outline style={{ marginBottom: 6, flexShrink: 0 }} />

        <button
          type="button"
          onClick={search.open}
          aria-label={t('shell.search_label')}
          className="rail-item tap-feedback"
          style={{ ...itemBox, height: 44, color: 'var(--sidebar-text)', border: '1px solid var(--sidebar-border)', marginBottom: 6 }}
        >
          <Search size={20} aria-hidden="true" />
        </button>

        {items.map(renderItem)}

        <div style={{ flex: 1, minHeight: 8 }} />

        <button
          type="button"
          onClick={() => (drawerOpen ? closeDrawer() : openDrawer())}
          aria-haspopup="dialog"
          aria-expanded={drawerOpen}
          aria-label={unread > 0 ? `${t('mobile.tab_more')} · ${t('mobile.unread_count', { n: unread })}` : t('shell.more_aria')}
          aria-current={moreLit ? 'page' : undefined}
          className={`rail-item tap-feedback ${moreLit ? 'rail-item-active' : ''}`}
          style={{
            ...itemBox,
            background: moreLit || drawerOpen ? 'var(--sidebar-active-bg)' : 'transparent',
            color: moreLit || drawerOpen ? 'var(--sidebar-text-active)' : 'var(--sidebar-text)',
            fontWeight: moreLit ? 600 : 400,
          }}
        >
          <span style={{ position: 'relative', display: 'flex' }}>
            <Menu size={24} strokeWidth={moreLit ? 2.2 : 1.8} aria-hidden="true" />
            {unread > 0 && (
              <span aria-hidden="true" style={{
                position: 'absolute', top: -5, right: -10,
                minWidth: 17, height: 17, borderRadius: 9, padding: '0 4px', boxSizing: 'border-box',
                background: 'var(--accent)', color: '#fff', border: '2px solid var(--sidebar-bg)',
                fontSize: 12, fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center',
              }}>{unread > 99 ? '99+' : unread}</span>
            )}
          </span>
          <span style={labelStyle}>{t('mobile.tab_more')}</span>
        </button>
      </nav>
      <Sidebar variant="drawer" />
    </>
  )
}
