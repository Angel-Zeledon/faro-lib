'use client'
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'

/**
 * The sanctioned horizontal scroller. Wrap anything that may be wider than its
 * container (a table, a chart, a row of chips) in this instead of a bare
 * `overflow-x: auto` div: it carries the same scrolling behaviour plus an
 * affordance, so nobody has to guess that there is more to the right.
 *
 * - `data-scroll-x` marks it for the responsive suite, which treats a scroller
 *   inside one as intentional rather than as a layout cut.
 * - Left and right gradient fades show only while there is more to scroll in
 *   that direction (`data-can-left` / `data-can-right`, styled in globals.css).
 * - `hintKey` adds a "Desliza para ver más →" line the first time that
 *   scroller overflows in a session, and hides it on the first scroll.
 *   Without a key there is no hint.
 * - While the content overflows, the scroller is a labelled, focusable
 *   `region`, so a keyboard user can focus it and scroll with the arrow keys.
 * - `data-scrolled="true"` is set once the content has moved, so sticky
 *   children can draw a shadow (see ResponsiveTable).
 */
export interface ScrollXProps {
  children: React.ReactNode
  /** Stable id of this scroller; enables the once-per-session hint. */
  hintKey?: string
  className?: string
  style?: React.CSSProperties
  /** Accessible name of the scrollable region (default: a generic one). */
  label?: string
  /** Gets the live container width, for callers that adapt to it. */
  onWidth?: (width: number) => void
}

// Measuring before paint avoids a flash of the wrong layout; on the server there is nothing to measure.
const useIsoLayoutEffect = typeof window === 'undefined' ? useEffect : useLayoutEffect

const HINT_PREFIX = 'scrollx-hint:'

function hintSeen(key: string): boolean {
  try { return sessionStorage.getItem(HINT_PREFIX + key) === '1' } catch { return true }
}
function markHintSeen(key: string) {
  try { sessionStorage.setItem(HINT_PREFIX + key, '1') } catch { /* private mode: show again, harmless */ }
}

export default function ScrollX({ children, hintKey, className, style, label, onWidth }: ScrollXProps) {
  const { t } = useLanguage()
  const rootRef = useRef<HTMLDivElement>(null)
  const scrollerRef = useRef<HTMLDivElement>(null)
  const [canLeft, setCanLeft] = useState(false)
  const [canRight, setCanRight] = useState(false)
  const [overflowing, setOverflowing] = useState(false)
  const [hint, setHint] = useState(false)
  const onWidthRef = useRef(onWidth)
  onWidthRef.current = onWidth

  const measure = useCallback(() => {
    const el = scrollerRef.current
    if (!el) return
    // 1px slack: fractional scroll positions on zoomed screens.
    setCanLeft(el.scrollLeft > 1)
    setCanRight(el.scrollLeft + el.clientWidth < el.scrollWidth - 1)
    setOverflowing(el.scrollWidth > el.clientWidth + 1)
  }, [])

  useIsoLayoutEffect(() => {
    const el = scrollerRef.current
    if (!el) return
    const run = () => { measure(); onWidthRef.current?.(el.clientWidth) }
    run()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(run)
    const watched = new Set<Element>()
    // The content (a table) changing size does not resize the scroller, and
    // the content itself may be swapped (rows loaded, a column added): follow
    // the direct children as they come and go.
    const watchChildren = () => {
      for (const child of Array.from(el.children)) {
        if (!watched.has(child)) { watched.add(child); ro.observe(child) }
      }
      for (const old of Array.from(watched)) {
        if (!el.contains(old)) { watched.delete(old); ro.unobserve(old) }
      }
    }
    ro.observe(el)
    watchChildren()
    const mo = typeof MutationObserver === 'undefined' ? null : new MutationObserver(() => { watchChildren(); run() })
    mo?.observe(el, { childList: true, subtree: true })
    return () => { ro.disconnect(); mo?.disconnect() }
  }, [measure])

  // Offer the hint once per session, the first time there is something to reveal.
  useEffect(() => {
    if (hintKey && canRight && !hint && !hintSeen(hintKey)) {
      markHintSeen(hintKey)
      setHint(true)
    }
  }, [hintKey, canRight, hint])

  const onScroll = () => {
    measure()
    if (hint) setHint(false)
  }

  return (
    <div
      ref={rootRef}
      data-scroll-x=""
      data-can-left={canLeft ? 'true' : undefined}
      data-can-right={canRight ? 'true' : undefined}
      data-scrolled={canLeft ? 'true' : undefined}
      className={className ? `scroll-x ${className}` : 'scroll-x'}
      style={style}
    >
      <div
        ref={scrollerRef}
        className="scroll-x-scroller"
        onScroll={onScroll}
        {...(overflowing ? { role: 'region', tabIndex: 0, 'aria-label': label ?? t('responsive.scroll_region') } : {})}
        style={{ overflowX: 'auto', overscrollBehaviorX: 'contain' }}
      >
        {children}
      </div>
      <span className="scroll-x-fade scroll-x-fade-left" aria-hidden="true" />
      <span className="scroll-x-fade scroll-x-fade-right" aria-hidden="true" />
      {hint && <div className="scroll-x-hint" role="note">{t('responsive.scroll_hint')}</div>}
    </div>
  )
}
