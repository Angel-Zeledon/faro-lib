'use client'
// The landing's chrome — nav bar, mobile sheet and footer — shared by the home
// page and the public subpages. Moved from LandingPage.tsx; on the home page it
// renders exactly as before.
//
// Links in the catalogue are `#anchor` (a home-page section) or `/slug` (a
// subpage). On the home page an anchor stays an anchor; anywhere else it
// becomes `/#anchor`, unless that page renders the same section itself
// (`localAnchors`) — the closing band is on every page, so "Contacto" never
// leaves the page it is clicked on.
import Link, { useLocalHref } from '@/components/landing/SiteLink'
import NextLink from 'next/link'
import { usePathname } from 'next/navigation'
import { useCallback, useEffect, useState } from 'react'
import { Menu, Search, X } from 'lucide-react'
import { appHref } from '@/lib/siteUrls'
import { useLanguage } from '@/contexts/LanguageContext'
import { LANDING } from '@/i18n/landing'
import { LEGAL } from '@/i18n/legal'
import { DOCS_CHROME } from '@/i18n/docs/chrome'
import { sectionOf } from '@/i18n/docs/tree'
import { DocsSearch } from '@/components/docs/DocsSearch'
import { DOCS_SEARCH_CSS } from '@/components/docs/docsCss'
import { GUIDES } from '@/i18n/landingGuides'
import { GUIDE_ORDER, GUIDE_PATHS, LEARN_HUB_PATH } from '@/components/landing/contentPaths'
import { LEARN } from '@/i18n/landingLearn'
import { LEGAL_HUB_PATH, LEGAL_ORDER, LEGAL_PATHS } from '@/components/landing/legalPaths'
import { BrandMark } from '@/components/brand/BrandMark'
import { learningHref } from '@/lib/learningSite'
import { T } from '@/components/landing/theme'
import { CONTACT_EMAIL, CONTACT_PHONE_HREF, CONTACT_PHONE_LABEL } from '@/components/landing/contact'
import { counterpartPath, localizeHref, siteLangOfPath } from '@/components/landing/sitePaths'
import { LANGS, LANG_NAME } from '@/i18n/lang'
import { contentLang } from '@/i18n/lang'
import type { Lang } from '@/i18n/translations'

export interface ChromeProps {
  // True only on `/`. Decides whether `#anchor` links stay on the page.
  onHome: boolean
  // Section ids this (non-home) page renders itself.
  localAnchors?: string[]
  // The help center draws its own search box; its nav does not repeat it.
  hideSearch?: boolean
}

export function landingHref(href: string, { onHome, localAnchors = [] }: ChromeProps): string {
  if (!href.startsWith('#') || onHome) return href
  return localAnchors.includes(href.slice(1)) ? href : `/${href}`
}

// A link to a subpage goes through Next's router (no full reload); anchors and
// `/#anchor` stay plain anchors so the browser handles the jump. Either way the
// href is the one for the page's language (`/#motor` is `/en#motor` in English).
function LandingLink({ href, className, onClick, children, current }: {
  href: string; className?: string; onClick?: () => void; children: React.ReactNode; current?: boolean
}) {
  const local = useLocalHref()
  if (href.startsWith('/') && !href.startsWith('/#')) {
    return (
      <Link href={href} className={className} onClick={onClick} aria-current={current ? 'page' : undefined}>
        {children}
      </Link>
    )
  }
  return <a href={local(href)} className={className} onClick={onClick}>{children}</a>
}

// Two letters, not a dropdown with flags. A flag is a country and this is a
// language — Spanish is not Spain here, and English is not the United States.
//
// Each letter is a link to the same page in that language (/precios and
// /en/pricing): the language of a public page is its URL, so a shared link
// opens in the language it was shared in. The click also stores the choice as
// the app's default, which is all it remembers — nothing redirects a visitor
// by it. On a page with no counterpart it switches the language in place.
function LangToggle({ lang, setLang }: { lang: Lang; setLang: (l: Lang) => void }) {
 const pathname = usePathname() ?? '/'
 const remember = (code: Lang) => {
  try { localStorage.setItem('lang', code) } catch { /* storage blocked */ }
 }
 return (
  <div role="group" aria-label="Language" className="lp-lang">
   {LANGS.map(code => {
    const target = counterpartPath(pathname, code)
    // A public page with no version in this language (a legal page or the
    // help center in Portuguese): no button, rather than one that does nothing.
    if (target === null && siteLangOfPath(pathname) !== null) return null
    if (target === null) {
     return (
      <button
       key={code}
       type="button"
       onClick={() => setLang(code)}
       aria-pressed={lang === code}
       className={lang === code ? 'is-on' : undefined}
      >{code.toUpperCase()}</button>
     )
    }
    return (
     <NextLink
      key={code}
      href={target}
      hrefLang={code}
      lang={code}
      onClick={() => remember(code)}
      aria-current={lang === code ? 'true' : undefined}
      aria-label={LANG_NAME[code]}
      className={lang === code ? 'is-on' : undefined}
     >{code.toUpperCase()}</NextLink>
    )
   })}
  </div>
 )
}

export function Nav(props: ChromeProps) {
 const { lang, setLang } = useLanguage()
 const pathname = usePathname()
 const L = LANDING[lang]
 // '/capacitacion' is the training site, on its own domain in production (learningHref).
 const NAV_LINKS = L.nav.links.map(([href, label]) => [href === '/capacitacion' ? learningHref() : localizeHref(landingHref(href, props), lang), label] as const)
 // The item for the section you are in stays lit below its own page too:
 // /docs/compras/pedidos lights "Ayuda", /industrias/retail lights "Industrias".
 const isCurrent = (href: string) => !!pathname && (pathname === href || pathname.startsWith(`${href}/`))

 // Below 900px the inline link row does not fit and is hidden. It used to be
 // hidden with nothing in its place, so a phone had no way to reach Precios,
 // Industrias or any other section short of scrolling the whole page — 22,000px
 // of it. The button and sheet below only ever exist at that width.
 const [menuOpen, setMenuOpen] = useState(false)

 // Search across the help center (every screen, notice and concept, the API),
 // from any public page (owner's request, 2026-11-03). The same dialog and the
 // same index as /docs; the index is fetched only when it is first opened.
 const [searchOpen, setSearchOpen] = useState(false)
 const openSearch = useCallback(() => { setMenuOpen(false); setSearchOpen(true) }, [])
 useEffect(() => {
  if (props.hideSearch) return
  const onKey = (e: KeyboardEvent) => {
   const typing = e.target instanceof HTMLElement && (e.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))
   if ((e.key === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
    e.preventDefault()
    openSearch()
   }
  }
  window.addEventListener('keydown', onKey)
  return () => window.removeEventListener('keydown', onKey)
 }, [props.hideSearch, openSearch])
 const docsC = DOCS_CHROME[contentLang(lang)]

 // The bar is solid (theme.ts .nav-shell); once the page moves it only gains
 // a bottom rule, so it reads as separate from the content scrolling under it.
 const [scrolled, setScrolled] = useState(false)
 useEffect(() => {
  const onScroll = () => setScrolled(window.scrollY > 8)
  onScroll()
  window.addEventListener('scroll', onScroll, { passive: true })
  return () => window.removeEventListener('scroll', onScroll)
 }, [])

 // A fixed sheet over a scrolling page: freeze the page while it is open, or
 // the content slides behind it under a thumb that meant to scroll the menu.
 useEffect(() => {
 if (!menuOpen) return
 const prev = document.body.style.overflow
 document.body.style.overflow = 'hidden'
 const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setMenuOpen(false) }
 window.addEventListener('keydown', onKey)
 return () => {
 document.body.style.overflow = prev
 window.removeEventListener('keydown', onKey)
 }
 }, [menuOpen])

 return (
 <header>
 <nav aria-label={L.nav.ariaLabel} className={`nav-shell${scrolled || menuOpen ? ' is-scrolled' : ''}`}>
 <a href={props.onHome ? '#top' : localizeHref('/', lang)} aria-label="StockAI" className="nav-brand" style={{ display: 'flex', alignItems: 'center', textDecoration: 'none' }}>
 <BrandMark size={36} />
 </a>
 <div className="nav-links">
 {NAV_LINKS.map(([href, label]) => (
 <LandingLink key={href} href={href} className="nav-link" current={isCurrent(href)}>{label}</LandingLink>
 ))}
 </div>
 <div className="nav-cta">
 {!props.hideSearch && (
  <button type="button" className="nav-search" onClick={openSearch} aria-label={L.nav.search} title={L.nav.search}>
   <Search size={17} aria-hidden="true" />
  </button>
 )}
 <LangToggle lang={lang} setLang={setLang} />
 <Link href={appHref('/login')} className="nav-tap">
 {L.nav.signIn}
 </Link>
 <Link href={appHref('/signup')} className="nav-signup">
 {L.nav.signUp}
 </Link>
 </div>

 {/* Only rendered at all below 900px — see .nav-burger in the stylesheet. */}
 <button
 type="button"
 className="nav-burger"
 aria-label={L.nav.menu}
 aria-expanded={menuOpen}
 onClick={() => setMenuOpen(v => !v)}
 >
 {menuOpen ? <X size={20} /> : <Menu size={20} />}
 </button>
 </nav>

 {menuOpen && (
 <div className="nav-sheet" onClick={() => setMenuOpen(false)}>
 <div className="nav-sheet-inner" onClick={e => e.stopPropagation()}>
 {NAV_LINKS.map(([href, label]) => (
 <LandingLink key={href} href={href} onClick={() => setMenuOpen(false)} current={isCurrent(href)}>{label}</LandingLink>
 ))}
 <div className="nav-sheet-sep" />
 {/* On the narrowest phones the bar has no room for the language toggle,
     so it lives here too — switching language must never be lost. */}
 <div className="nav-sheet-lang"><LangToggle lang={lang} setLang={setLang} /></div>
 <Link href={appHref('/login')} onClick={() => setMenuOpen(false)}>{L.nav.signIn}</Link>
 <Link
 href={appHref('/signup')}
 onClick={() => setMenuOpen(false)}
 className="nav-sheet-cta"
 >
 {L.nav.signUp}
 </Link>
 </div>
 </div>
 )}
 {searchOpen && (
  <>
   <style>{DOCS_SEARCH_CSS}</style>
   <DocsSearch
    C={docsC}
    lang={contentLang(lang)}
    onClose={() => setSearchOpen(false)}
    sectionTitle={id => docsC.sections[sectionOf(id)].title}
   />
  </>
 )}
 </header>
 )
}

export function Footer(props: ChromeProps) {
 const { lang: uiLang } = useLanguage()
 const lang = contentLang(uiLang)
 const L = LANDING[lang]
 return (
 <footer className="footer-shell" style={{ background: T.bg2, borderTop: `1px solid ${T.border}`, padding: '56px 48px 40px' }}>
 <div style={{ maxWidth: 1120, margin: '0 auto' }}>
 <div className="footer-grid" style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr 1fr 1fr 1fr 1fr', gap: 40, marginBottom: 40 }}>
 <div>
 <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
 <BrandMark size={30} />
 </div>
 <p style={{ fontSize: 13.5, color: T.muted, lineHeight: 1.6, margin: 0, maxWidth: 34 + 'ch' }}>
 {L.footer.tagline}
 </p>
 </div>
 <div>
 <div className="foot-head">{L.footer.product}</div>
 {L.footerLinks.product.map(([href, label]) => (
 <LandingLink key={href} href={landingHref(href, props)} className="foot-link">{label}</LandingLink>
 ))}
 </div>
 <div>
 <div className="foot-head">{L.footer.company}</div>
 {L.footerLinks.company.map(([href, label]) => (
 <LandingLink key={label} href={landingHref(href, props)} className="foot-link">{label}</LandingLink>
 ))}
 </div>
 <div>
 <div className="foot-head">{DOCS_CHROME[lang].footerHead}</div>
 {DOCS_CHROME[lang].footerLinks.map(([href, label]) => (
 <LandingLink key={href} href={href} className="foot-link">{label}</LandingLink>
 ))}
 <div className="foot-head" style={{ marginTop: 20 }}>{GUIDES[lang].footerHead}</div>
 {GUIDE_ORDER.map(k => (
 <LandingLink key={k} href={GUIDE_PATHS[k]} className="foot-link">{GUIDES[lang].items[k].label}</LandingLink>
 ))}
 <LandingLink href={LEARN_HUB_PATH} className="foot-link">{LEARN[lang].hub.label}</LandingLink>
 </div>
 <div>
 <div className="foot-head">{LEGAL[lang].footerHead}</div>
 {LEGAL_ORDER.map(k => (
 <LandingLink key={k} href={LEGAL_PATHS[k]} className="foot-link">{LEGAL[lang].docs[k].label}</LandingLink>
 ))}
 <LandingLink href={LEGAL_HUB_PATH} className="foot-link">{LEGAL[lang].hub.allLink}</LandingLink>
 </div>
 <div style={{ minWidth: 0 }}>
 <div className="foot-head">{L.footer.contact}</div>
 <a href={`mailto:${CONTACT_EMAIL}`} className="foot-link" style={{ wordBreak: 'break-word' }}>{CONTACT_EMAIL}</a>
 <a href={CONTACT_PHONE_HREF} className="foot-link">{CONTACT_PHONE_LABEL}</a>
 </div>
 </div>
 <div className="footer-bottom" style={{ borderTop: `1px solid ${T.border}`, paddingTop: 24, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
 <div style={{ fontSize: 12.5, color: T.dim }}>{L.footer.rights}</div>
 <div style={{ fontSize: 12.5, color: T.dim }}>{L.footer.madeIn}</div>
 </div>
 </div>
 </footer>
 )
}
