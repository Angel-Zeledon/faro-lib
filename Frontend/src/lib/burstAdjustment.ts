import { fmtNum, localeFor } from '@/lib/numberLocale'
import type { BurstAdjustment } from '@/lib/types'

type T = (key: string, params?: Record<string, unknown>) => string

/** One line about a forward-buy burst, with the dates and units written the way
 *  the interface language writes them. A burst that is only flagged (not
 *  applied) says what it WOULD become, not "from 280 to 280". */
export function burstLine(t: T, lang: string, a: BurstAdjustment): string {
  const day = (iso: string) => {
    const d = new Date(iso)
    return Number.isFinite(d.getTime())
      ? d.toLocaleDateString(localeFor(lang), {
          day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
        })
      : iso
  }
  const units = (n: number | undefined) => fmtNum(Math.round(n ?? 0))
  const flagged = a.state === 'pending' && a.applied === false
  return t(flagged ? 'runcorr.burst_pending_adjustment' : 'runcorr.burst_adjustment', {
    sku: a.sku,
    start: day(a.start),
    end: day(a.end),
    original_units: units(a.original_units),
    applied_units: units(a.applied_units ?? a.would_be_units),
    would_be_units: units(a.would_be_units),
  })
}
