'use client'
import { usePathname } from 'next/navigation'
import { Moon, Sun } from 'lucide-react'
import { BrandMark } from '@/components/brand/BrandMark'
import { AuthPanel } from '@/components/auth/AuthPanel'
import { TipsPanel } from '@/components/auth/TipsPanel'
import { useTheme } from '@/contexts/ThemeContext'
import { useLanguage } from '@/contexts/LanguageContext'
import '@/components/mobile/mobileForms.css'
import { LANGS, LANG_LABEL, LANG_NAME } from '@/i18n/lang'

// Persistent stage for /login, /signup and /prueba (the trial account): the form on the left, the product's
// own morning list on the right. Because this layout wraps both routes, the
// panel stays MOUNTED across a /login ↔ /signup navigation and only the form
// changes.
//
// It replaced a lighthouse scene (the product used to be called Faro). A
// buyer opening the login should see what the app does for them, not a
// metaphor for a name it no longer has.
//
// Follows the app theme: every colour on the form side is an `--a-*` token
// (globals.css, "Auth split") redefined under [data-theme="dark"]. The theme
// and language can be switched from here, before signing in — the same two
// choices the app offers inside, stored the same way.
//
// Scoped to /login and /signup on purpose: verify-email, forgot-password and
// reset-password keep their own full-screen treatment.
const SCENE_ROUTES = ['/login', '/signup', '/prueba']

// Phones: every auth form gets 16px fields (iOS Safari otherwise zooms the
// page into a 13–14px input on focus and never zooms back) and 44px tap
// targets — rules in components/mobile/mobileForms.css, phone width only.
// `display: contents` so the wrapper adds no box: the routes below lay
// themselves out exactly as before.
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="m-form m-auth" style={{ display: 'contents' }}>
      <AuthStage>{children}</AuthStage>
    </div>
  )
}

function AuthStage({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const { theme, toggle } = useTheme()
  const { lang, setLang, t } = useLanguage()
  const showScene = SCENE_ROUTES.some(p => pathname === p || pathname.startsWith(p + '/'))

  if (!showScene) return <>{children}</>

  const dark = theme === 'dark'

  return (
    // position:fixed — ConditionalShell wraps auth routes in a flex box with no
    // width:100%, so an in-flow child would shrink to its content instead of
    // covering the viewport.
    <div className="auth-split">
      <div className="auth-split-form">
        <header className="auth-split-head">
          <BrandMark size={36} />
          <div className="auth-split-tools">
            {/* All three languages in view (owner, 2026-11-10). A single
                button that cycled ES → EN → PT showed only the NEXT one, so
                Portuguese was two clicks away and looked missing. */}
            <div className="auth-lang" role="group" aria-label={t('auth.language')}>
              {LANGS.map(l => (
                <button
                  key={l} type="button" className="auth-tool"
                  aria-pressed={lang === l} aria-label={LANG_NAME[l]} lang={l}
                  onClick={() => setLang(l)}
                >
                  {LANG_LABEL[l]}
                </button>
              ))}
            </div>
            <button
              type="button" className="auth-tool"
              onClick={toggle}
              aria-label={dark ? t('auth.theme_light') : t('auth.theme_dark')}
            >
              {dark ? <Sun size={15} /> : <Moon size={15} />}
            </button>
          </div>
        </header>
        {/* Only this column scrolls: a form taller than a short phone screen
            must stay reachable (on a 640px phone the signup button once sat
            at y=792 with no way to scroll to it). */}
        <main className="auth-split-body">{children}</main>
        <footer className="auth-split-foot">© {new Date().getFullYear()} StockAI</footer>
      </div>
      {/* Signing in or signing up: tips for using the product (owner team,
          2026-10-01 — signup too). The trial page keeps the pitch. */}
      {pathname === '/login' || pathname === '/signup' ? <TipsPanel /> : <AuthPanel />}
    </div>
  )
}
