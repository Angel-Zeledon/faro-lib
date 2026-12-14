'use client'
// SiteLink: on an English page (or for an English user) /cookies is /en/cookies.
import Link from '@/components/landing/SiteLink'
import { useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import { useLanguage } from '@/contexts/LanguageContext'
import { noticePending, recordNoticeSeen } from '@/lib/consent'
import { LEGAL_PATHS } from '@/components/landing/legalPaths'

/**
 * The first-visit notice about browser storage: one sentence, a link to
 * /cookies, and a way to close it. Remembered in localStorage
 * (`lib/consent.ts`), so it appears once per browser.
 *
 * It informs; it does not ask. Everything StockAI stores is necessary or
 * functional, which needs no consent, so there is no "accept all" here —
 * `lib/consent.ts` explains what changes if that ever stops being true.
 *
 * Placement: bottom-left card on a wide screen, a compact strip (about 56px) on a
 * phone. It sits above the bottom tab bar and any sticky action bar, and while
 * visible it reserves its own height at the end of the page.
 *
 * `suppress` keeps it off the sign-in and sign-up screens: there it covered
 * the submit button on a phone (measured at 360px), and /signup and /prueba
 * already link the privacy policy beside the button. It shows on the next
 * screen instead — still before anything optional could ever be stored.
 */
export default function StorageNotice({ suppress = false }: { suppress?: boolean }) {
  const { t } = useLanguage()
  const pathname = usePathname()
  // Hidden until mounted: the server cannot read localStorage, and rendering
  // it first and removing it after would flash it at everyone who closed it.
  const [open, setOpen] = useState(false)
  const [lift, setLift] = useState(0)
  const barRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (noticePending()) setOpen(true)
  }, [])

  useEffect(() => {
    if (!open || suppress) return
    // Lift above whatever is pinned to the bottom edge: the phone tab bar and a
    // page's sticky action bar. What counts is how far the highest one reaches up.
    const measure = () => {
      const vh = window.innerHeight
      let reach = 0
      // `[data-sticky-actions]` is the marker the screen tasks put on their sticky action bars.
      document.querySelectorAll('[data-mobile-tabbar], [data-sticky-actions]').forEach(el => {
        const r = el.getBoundingClientRect()
        if (r.width === 0 || r.height === 0 || r.top < vh / 2 || r.top >= vh) return
        reach = Math.max(reach, vh - r.top)
      })
      setLift(Math.round(reach))
    }
    measure()
    window.addEventListener('resize', measure)
    // The tab bar mounts with the app shell, possibly after this does (a
    // navigation from the landing into the app keeps this component mounted).
    const ids = [150, 600, 1500].map(ms => window.setTimeout(measure, ms))
    return () => { window.removeEventListener('resize', measure); ids.forEach(window.clearTimeout) }
  }, [open, suppress, pathname])

  const shown = open && !suppress

  // While visible, the notice reserves its own height at the end of the page
  // (`--storage-notice-h`, consumed by the Responsive: public pages block in
  // globals.css), so it never covers the last row or the last button.
  useEffect(() => {
    const root = document.documentElement
    if (!shown) return
    const el = barRef.current
    const apply = () => {
      const h = el ? Math.round(el.getBoundingClientRect().height) : 0
      root.style.setProperty('--storage-notice-h', `${h + 12}px`)
      root.setAttribute('data-storage-notice', '')
    }
    apply()
    // The bar's height changes with the language and when web fonts land.
    const ro = typeof ResizeObserver !== 'undefined' && el ? new ResizeObserver(apply) : null
    if (ro && el) ro.observe(el)
    window.addEventListener('resize', apply)
    return () => {
      ro?.disconnect()
      window.removeEventListener('resize', apply)
      root.style.removeProperty('--storage-notice-h')
      root.removeAttribute('data-storage-notice')
    }
  }, [shown])

  if (!shown) return null

  function close() {
    recordNoticeSeen()
    setOpen(false)
  }

  return (
    <div
      role="region"
      aria-label={t('legal.notice_label')}
      className="storage-notice"
      ref={barRef}
      style={{ bottom: `calc(${lift}px + 8px + var(--safe-bottom, 0px))` }}
    >
      <style dangerouslySetInnerHTML={{ __html: NOTICE_CSS }} />
      <p>
        {t('legal.notice_text')}{' '}
        <Link href={LEGAL_PATHS.cookies} target="_blank" rel="noopener" prefetch={false} onClick={close}>{t('legal.notice_more')}</Link>
      </p>
      <button type="button" onClick={close} className="storage-notice-ok">
        {t('legal.notice_ok')}
      </button>
    </div>
  )
}

const NOTICE_CSS = `
.storage-notice {
 position: fixed; right: 16px; z-index: 70; box-sizing: border-box;
 width: min(400px, calc(100vw - 32px));
 display: flex; align-items: center; gap: 14px;
 padding: 10px 10px 10px 16px; border-radius: 14px;
 background: var(--surface); color: var(--text); border: 1px solid var(--border);
 box-shadow: 0 12px 32px -12px rgba(9, 30, 33, 0.35);
 animation: storage-notice-in 320ms cubic-bezier(0.16, 1, 0.3, 1) both;
}
.storage-notice p { flex: 1; min-width: 0; margin: 0; font-size: 13.5px; line-height: 1.5; color: var(--text); }
.storage-notice a { color: var(--accent); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; white-space: nowrap; }
.storage-notice-ok {
 flex-shrink: 0; cursor: pointer; font: inherit; font-size: 13px; font-weight: 600;
 padding: 0 14px; min-height: 36px; border-radius: 9px; border: 1px solid var(--border);
 background: transparent; color: var(--text);
}
.storage-notice-ok:hover { border-color: var(--accent); color: var(--accent); }
.storage-notice button:focus-visible, .storage-notice a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
/* Below 1280px (phone and tablet): a compact bar of about 56px across the page, with a 44px
   button. The 400px card is for desktop only. */
@media (width < 1280px) {
 .storage-notice { left: 12px; right: 12px; width: auto; gap: 8px; padding: 4px 6px 4px 12px; border-radius: 12px; min-height: 56px; }
 .storage-notice p { font-size: 12px; line-height: 1.3; }
 .storage-notice a { white-space: normal; }
 .storage-notice-ok { min-height: var(--tap-min, 44px); min-width: var(--tap-min, 44px); padding: 0 10px; font-size: 13px; }
}
@keyframes storage-notice-in { from { opacity: 0; transform: translateY(8px) } to { opacity: 1; transform: none } }
@media (prefers-reduced-motion: reduce) { .storage-notice { animation: none; } }
`
