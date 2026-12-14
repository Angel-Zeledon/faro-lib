/**
 * The three layout tiers, one source of truth for JavaScript and CSS.
 *
 *   phone    0   to 699 px
 *   tablet   700 to 1279 px
 *   desktop  1280 px and up
 *
 * The same numbers appear in the media queries of the "Responsive: tokens"
 * block in globals.css; change both together.
 */
export const PHONE_MAX = 699
export const TABLET_MAX = 1279

export type Tier = 'phone' | 'tablet' | 'desktop'

export const MEDIA = {
  // Range syntax, so a fractional width (699.5) belongs to exactly one tier.
  phone: `(width < ${PHONE_MAX + 1}px)`,
  tablet: `(width >= ${PHONE_MAX + 1}px) and (width < ${TABLET_MAX + 1}px)`,
  desktop: `(width >= ${TABLET_MAX + 1}px)`,
  /** A finger, not a mouse: no hover, coarse pointer. */
  touch: '(hover: none) and (pointer: coarse)',
} as const

export function tierFor(width: number): Tier {
  if (width <= PHONE_MAX) return 'phone'
  if (width <= TABLET_MAX) return 'tablet'
  return 'desktop'
}
