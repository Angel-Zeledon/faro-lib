'use client'
// The training site's frame (learning.stockai.es, routes under /capacitacion):
// the public site's look (LandingStyles, the --lp-* tokens, light and dark),
// its own small header, and the StockAI sign-in state. No app sidebar: a
// visitor may have no account at all.
import Link from 'next/link'
import { Fragment, useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { LandingStyles } from '@/components/landing/primitives'
import { BrandMark } from '@/components/brand/BrandMark'
import { QUIZ } from '@/i18n/learningQuiz'
import { authLogout } from '@/lib/api'
import { clearAuth, getUser, isAuthenticated, type AuthUser } from '@/lib/auth'
import type { Lang } from '@/i18n/translations'

export const LEARN_HOME = '/capacitacion'
export const LEARN_EXAM = '/capacitacion/examen'
export const LEARN_VERIFY = '/capacitacion/certificado'
export const LEARN_TEAM = '/capacitacion/equipo'

export function useSiteCopy() {
  const { lang } = useLanguage()
  return { Q: QUIZ[lang], S: QUIZ[lang].site, lang }
}

/** `{name}` placeholders filled in from `vars`. */
export function fill(text: string, vars: Record<string, string | number>): string {
  return text.replace(/\{(\w+)\}/g, (m, k: string) => (k in vars ? String(vars[k]) : m))
}

/** `**bold**` in copy becomes <strong>; everything else stays text. */
export function RichText({ text }: { text: string }) {
  const parts = text.split(/\*\*([^*]+)\*\*/g)
  return <>{parts.map((p, i) => (i % 2 ? <strong key={i} style={{ color: 'var(--lp-text)' }}>{p}</strong> : <Fragment key={i}>{p}</Fragment>))}</>
}

export function formatDate(iso: string, lang: string, withTime = false): string {
  const locale = lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR'
  const d = new Date(iso)
  return withTime
    ? d.toLocaleString(locale, { dateStyle: 'long', timeStyle: 'short' })
    : d.toLocaleDateString(locale, { dateStyle: 'long' })
}

/** The StockAI account signed in on this browser, if any (null until mounted). */
export function useAccount(): { ready: boolean; user: AuthUser | null } {
  const [state, setState] = useState<{ ready: boolean; user: AuthUser | null }>({ ready: false, user: null })
  useEffect(() => { setState({ ready: true, user: isAuthenticated() ? getUser() : null }) }, [])
  return state
}

const SHELL_CSS = `
.ln-shell { min-height: 100vh; display: flex; flex-direction: column; background: var(--lp-bg); }
.ln-head { position: sticky; top: 0; z-index: 20; background: var(--lp-nav); border-bottom: 1px solid var(--lp-border); }
.ln-head-in { max-width: 1120px; margin: 0 auto; padding: 12px 16px; display: flex; align-items: center; gap: 18px; flex-wrap: wrap; }
.ln-brand { display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--lp-text); font-family: var(--font-brand), system-ui, sans-serif; font-weight: 700; font-size: 16px; }
.ln-nav { display: flex; gap: 4px; flex-wrap: wrap; flex: 1; }
.ln-nav a { text-decoration: none; color: var(--lp-body); font-size: 14px; font-weight: 600; padding: 7px 10px; border-radius: 8px; }
.ln-nav a:hover, .ln-nav a[aria-current="page"] { color: var(--lp-accent); background: var(--lp-accent-bg); }
.ln-tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; font-size: 13.5px; color: var(--lp-muted); }
.ln-tools select { font: inherit; color: var(--lp-text); background: var(--lp-bg); border: 1px solid var(--lp-border); border-radius: 8px; padding: 5px 8px; }
.ln-link { all: unset; cursor: pointer; color: var(--lp-accent); font-weight: 600; }
.ln-link:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 3px; border-radius: 4px; }
.ln-main { flex: 1; width: 100%; max-width: 1120px; margin: 0 auto; padding: 36px 16px 64px; }
.ln-foot { border-top: 1px solid var(--lp-border); color: var(--lp-muted); font-size: 13px; }
.ln-foot div { max-width: 1120px; margin: 0 auto; padding: 18px 16px; }
.ln-h1 { font-family: var(--font-brand), system-ui, sans-serif; font-size: clamp(28px, 4.4vw, 42px); line-height: 1.15; letter-spacing: -0.02em; color: var(--lp-text); margin: 0 0 14px; }
.ln-h2 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 22px; color: var(--lp-text); margin: 0 0 10px; }
.ln-lead { font-size: 16.5px; line-height: 1.65; color: var(--lp-body); max-width: 68ch; margin: 0 0 22px; }
.ln-p { font-size: 15px; line-height: 1.65; color: var(--lp-body); margin: 0 0 12px; }
.ln-card { border: 1px solid var(--lp-border); border-radius: 16px; background: var(--lp-bg); padding: 22px; }
.ln-field { display: grid; gap: 6px; margin-bottom: 14px; max-width: 420px; }
.ln-field label { font-size: 14px; font-weight: 600; color: var(--lp-text); }
.ln-field input { font: inherit; font-size: 15px; color: var(--lp-text); background: var(--lp-bg2); border: 1px solid var(--lp-border-strong); border-radius: 10px; padding: 10px 12px; }
.ln-field input:focus { outline: 2px solid var(--lp-accent); outline-offset: 1px; }
.ln-error { color: var(--lp-red); font-size: 14px; margin: 8px 0 0; }
.ln-ok { color: var(--lp-green); font-size: 14px; font-weight: 600; margin: 8px 0 0; }
.ln-row { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; }
.ln-list { margin: 0 0 16px; padding-left: 20px; color: var(--lp-body); font-size: 15px; line-height: 1.7; }
.ln-badge { display: inline-block; font-size: 11.5px; font-weight: 700; letter-spacing: 0.03em; text-transform: uppercase; border-radius: 999px; padding: 3px 9px; background: var(--lp-accent-bg); color: var(--lp-accent); }
.ln-badge.is-pass { background: var(--lp-green-bg); color: color-mix(in srgb, var(--lp-green) 70%, var(--lp-text)); }
button.btn-primary:disabled, button.btn-ghost:disabled { opacity: 0.55; cursor: default; }
/* Phones: the header is one compact block that scrolls away (sticky, it took a
   quarter of the screen and hid the question counter); the links scroll sideways. */
@media (max-width: 760px) {
  .ln-head { position: static; }
  .ln-head-in { gap: 8px 12px; padding: 10px 16px; }
  .ln-brand { font-size: 15px; }
  .ln-nav { order: 3; flex: 1 1 100%; flex-wrap: nowrap; overflow-x: auto; margin: 0 -16px; padding: 0 12px; scrollbar-width: none; }
  .ln-nav a { white-space: nowrap; font-size: 13.5px; }
  .ln-tools { flex: 1 1 auto; justify-content: flex-end; font-size: 13px; }
  .ln-main { padding: 24px 16px 48px; }
}
@media print { .ln-head, .ln-foot, .ln-noprint { display: none !important; } .ln-main { padding: 0; } }
`

export function LearningShell({ active, children }: { active?: 'home' | 'exam' | 'verify' | 'team'; children: React.ReactNode }) {
  const { S, lang } = useSiteCopy()
  const { setLang } = useLanguage()
  const { ready, user } = useAccount()

  const signOut = async () => {
    try { await authLogout() } catch { /* the token is dropped below either way */ }
    clearAuth()
    window.location.assign(LEARN_HOME)
  }
  const links: [typeof active, string, string][] = [
    ['home', LEARN_HOME, S.navLessons],
    ['exam', LEARN_EXAM, S.navExam],
    ['verify', LEARN_VERIFY, S.navVerify],
    ...(user?.role === 'admin' ? [['team', LEARN_TEAM, S.navTeam] as [typeof active, string, string]] : []),
  ]
  return (
    <div className="lp ln-shell">
      <LandingStyles />
      <style dangerouslySetInnerHTML={{ __html: SHELL_CSS }} />
      <header className="ln-head">
        <div className="ln-head-in">
          <Link href={LEARN_HOME} className="ln-brand"><BrandMark size={28} /> {S.brand}</Link>
          <nav className="ln-nav" aria-label={S.brand}>
            {links.map(([k, href, label]) => (
              <Link key={href} href={href} aria-current={active === k ? 'page' : undefined}>{label}</Link>
            ))}
          </nav>
          <div className="ln-tools">
            <select aria-label="Idioma / Language" value={lang} onChange={e => setLang(e.target.value as Lang)}>
              <option value="es" lang="es">Español</option>
              <option value="en" lang="en">English</option>
              <option value="pt" lang="pt">Português</option>
            </select>
            {ready && (user
              ? <>
                  <span>{fill(S.signedInAs, { name: user.full_name || user.email })}</span>
                  <button type="button" className="ln-link" onClick={signOut}>{S.signOut}</button>
                </>
              : <Link className="ln-link" href={`/login?next=${encodeURIComponent(active === 'team' ? LEARN_TEAM : LEARN_HOME)}`}>{S.signIn}</Link>)}
          </div>
        </div>
      </header>
      <main className="ln-main">{children}</main>
      <footer className="ln-foot"><div>© StockAI · {S.footer}</div></footer>
    </div>
  )
}
