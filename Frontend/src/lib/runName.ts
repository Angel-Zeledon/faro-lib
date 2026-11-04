import { localeFor } from '@/lib/numberLocale'

type T = (key: string, params?: Record<string, string | number>) => string

/**
 * Default name of a training run when the person typed none: "Sales as of
 * <last date of the data>" in their language, falling back to today's date when
 * the file's last date is unknown. This becomes the run's persisted name, so it
 * goes through i18n here (the backend holds no Spanish).
 */
export function defaultRunName(t: T, lang: string, lastDate?: string | null): string {
  const parsed = lastDate ? new Date(lastDate) : null
  const when = parsed && Number.isFinite(parsed.getTime()) ? parsed : new Date()
  const date = when.toLocaleDateString(localeFor(lang), {
    day: 'numeric', month: 'short', year: 'numeric',
    // A date-only string parses as UTC midnight: format it in UTC so it does
    // not slip to the day before in a negative-offset timezone.
    timeZone: parsed && lastDate && /^\d{4}-\d{2}-\d{2}/.test(lastDate) ? 'UTC' : undefined,
  })
  return t('qs.default_run_name', { date })
}

/** The words the backend appends to a coarser sibling run's name ("name · Semana"). */
export function granularityLabels(t: T): Record<'daily' | 'weekly' | 'monthly', string> {
  return {
    daily: t('planning.daily'), weekly: t('planning.weekly'), monthly: t('planning.monthly'),
  }
}
