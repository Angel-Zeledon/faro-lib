'use client'
import { useEffect, useState } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { isAuthenticated, tryRefresh } from '@/lib/auth'
import Spinner from '@/components/ui/Spinner'
import { SUBPAGE_PATHS } from '@/components/landing/subpagePaths'
import { LEGAL_PUBLIC_PATHS } from '@/components/landing/legalPaths'
import { CONTENT_PUBLIC_PATHS } from '@/components/landing/contentPaths'
import { EN_PUBLIC_PATHS, PT_PUBLIC_PATHS } from '@/components/landing/sitePaths'

// The landing's public subpages are listed too. ConditionalShell already keeps
// them out of the app shell (and so out of this guard); naming them here means
// they stay public even if that ever changes.
const PUBLIC_PATHS = ['/login', '/signup', '/verify-email', '/forgot-password', '/reset-password', '/prueba', '/auth/callback', ...Object.values(SUBPAGE_PATHS), ...LEGAL_PUBLIC_PATHS, ...CONTENT_PUBLIC_PATHS, '/desarrolladores', '/docs',
  // The supplier's confirmation page: a link in a message, no account. With the
  // slash: `/proveedores` (the suppliers screen) is NOT public.
  '/proveedor/',
  // The customer's read-only portal page: a link in a message, no account.
  '/cliente/',
  // The unsubscribe link at the foot of a scheduled report: a link in an email,
  // possibly to an address with no account.
  '/reportes-programados/baja',
  // The approval decision page: a link in a message, no sign-in (the link is the credential).
  '/aprobar/',
  // The training site: lessons and the certification exam are public; the
  // team view checks the session itself and offers the sign-in.
  '/capacitacion']

export default function AuthGuard({ children }: { children: React.ReactNode }) {
  const router   = useRouter()
  const pathname = usePathname()
  const [ready,  setReady] = useState(false)

  useEffect(() => {
    // The English public site is matched exactly (EN_PUBLIC_PATHS), not by
    // the /en prefix: a future app screen whose name starts with "en" must
    // not become public by accident.
    const isPublic = PUBLIC_PATHS.some(p => pathname.startsWith(p)) || EN_PUBLIC_PATHS.includes(pathname) || PT_PUBLIC_PATHS.includes(pathname)
    if (isPublic) {
      setReady(true)
      return
    }
    if (!isAuthenticated()) {
      // Expired access token ≠ logged out: renew silently with the refresh
      // token before falling back to /login. A tab without a refresh token
      // (opened from a link) asks another tab to renew for it; failing that it
      // goes to /login WITHOUT clearing the shared token, so the other tabs
      // keep their session.
      let cancelled = false
      tryRefresh().then(ok => {
        if (cancelled) return
        if (ok) setReady(true)
        else router.replace('/login')
      })
      return () => { cancelled = true }
    }
    setReady(true)
  }, [pathname, router])

  if (!ready) {
    return (
      <div style={{
        height: '100vh', display: 'flex',
        alignItems: 'center', justifyContent: 'center',
        // Follows the theme: this is the very first paint of every guarded
        // route, so a hardcoded near-black here was a black flash before
        // every screen for a light-theme user.
        background: 'var(--bg)',
      }}>
        <Spinner size={20} />
      </div>
    )
  }

  return <>{children}</>
}
