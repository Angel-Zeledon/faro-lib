'use client'
import { useCallback, useEffect, useRef, useState } from 'react'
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
 * - `data-scrolled="true"` is set once the content has moved, so sticky
 *   children can draw a shadow (see ResponsiveTable).
 */
export interface ScrollXProps {
  children: React.ReactNode
  /** Stable id of this scroller; enables the once-per-session hint. */
  hintKey?: string
  className?: string
  style?: React.CSSProperties
  /** Gets the live container width, for callers that adapt to it. */
  onWidth?: (width: number) => void
}

const HINT_PREFIX = 'scrollx-hint:'

function hintSeen(key: string): boolean {
  try { return sessionStorage.getItem(HINT_PREFIX + key) === '1' } catch { return true }
}
function markHintSeen(key: string) {
  try { sessionStorage.setItem(HINT_PREFIX + key, '1') } catch { /* private mode: show again, harmless */ }
}

export default function ScrollX({ children, hintKey, className, style, onWidth }: ScrollXProps) {
  const { t } = useLanguage()
  const rootRef = useRef<HTMLDivElement>(null)
  const scrollerRef = useRef<HTMLDivElement>(null)
  const [canLeft, setCanLeft] = useState(false)
  const [canRight, setCanRight] = useState(false)
  const [hint, setHint] = useState(false)
  const onWidthRef = useRef(onWidth)
  onWidthRef.current = onWidth

  const measure = useCallback(() => {
    const el = scrollerRef.current
    if (!el) return
    // 1px slack: fractional scroll positions on zoomed screens.
    setCanLeft(el.scrollLeft > 1)
    setCanRight(el.scrollLeft + el.clientWidth < el.scrollWidth - 1)
  }, [])

  useEffect(() => {
    const el = scrollerRef.current
    if (!el) return
    measure()
    onWidthRef.current?.(el.clientWidth)
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(() => { measure(); onWidthRef.current?.(el.clientWidth) })
    ro.observe(el)
    // The content (a table) changing size does not resize the scroller.
    for (const child of Array.from(el.children)) ro.observe(child)
    return () => ro.disconnect()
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
