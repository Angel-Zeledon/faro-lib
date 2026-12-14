'use client'
import { useEffect, useState } from 'react'
import { MEDIA, tierFor, type Tier } from '@/lib/breakpoints'

/**
 * The current layout tier. `desktop` on the server and on the first client
 * render (same rule as `useIsNarrow`: reading `window` during render would
 * break SSR hydration); the real tier arrives one paint later. Anything that
 * must be right on the first paint belongs in CSS (see the utilities in
 * globals.css), not here.
 */
export function useBreakpoint(): Tier {
  const [tier, setTier] = useState<Tier>('desktop')

  useEffect(() => {
    if (typeof window === 'undefined') return
    const apply = () => setTier(tierFor(window.innerWidth))
    apply()
    // Two change events cover every tier boundary; the resize listener the
    // first version also had was redundant.
    const queries = [MEDIA.phone, MEDIA.desktop]
      .map(q => window.matchMedia?.(q))
      .filter((m): m is MediaQueryList => !!m)
    for (const m of queries) m.addEventListener?.('change', apply)
    return () => { for (const m of queries) m.removeEventListener?.('change', apply) }
  }, [])

  return tier
}

export default useBreakpoint
