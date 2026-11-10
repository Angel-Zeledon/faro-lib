// Rendering of the advice the backend builds (backend/advice/): an item is a
// `text_code` + `params` this module turns into the reader's language, or — when
// the model reworded it and every figure checked out — the model's own text.
//
// The backend never sends a sentence in the reader's language for the rule
// version: it sends the code, and the catalogue owns the wording (CLAUDE.md,
// Language). Its English `text` is only the fallback for a code this build's
// catalogue does not know yet, so a newer backend never puts a raw key on screen.

import type { AdviceItem, AdviceReason } from '@/lib/types'
import { fmtNum, localeFor } from '@/lib/numberLocale'

type Translate = (key: string, params?: Record<string, unknown>) => string

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

function tOr(t: Translate, key: string, fallback: string, params?: Record<string, unknown>) {
  const text = t(key, params)
  return text === key ? fallback : text
}

/** Dates as people write them in `lang`, numbers with its separators. Money
 *  arrives already formatted in the company's currency and is left alone. */
export function formatAdviceParams(
  params: Record<string, unknown> | null | undefined, lang: string,
): Record<string, unknown> {
  const out: Record<string, unknown> = {}
  const thisYear = new Date().getFullYear()
  for (const [k, v] of Object.entries(params ?? {})) {
    if (typeof v === 'string' && ISO_DATE.test(v)) {
      const d = new Date(`${v}T12:00:00`)
      out[k] = d.toLocaleDateString(localeFor(lang), {
        day: 'numeric', month: 'long',
        ...(d.getFullYear() !== thisYear ? { year: 'numeric' } : {}),
      })
    } else if (typeof v === 'number') {
      out[k] = fmtNum(v)
    } else {
      out[k] = v ?? ''
    }
  }
  return out
}

/** The sentence for one advice item. */
export function adviceItemText(t: Translate, item: AdviceItem, lang: string): string {
  if (item.source === 'ai' && item.ai_text) return item.ai_text
  return tOr(t, `advice.${item.text_code}`, item.text, formatAdviceParams(item.params, lang))
}

/** The button label of an item's action. */
export function adviceActionLabel(t: Translate, code: string): string {
  return tOr(t, `advice.action.${code}`, code.replace(/_/g, ' '))
}

/** Why the rule-based version is showing, in words. A company's own provider
 *  reports its error code, which the catalogue already words as
 *  `errors.llm_<code>`. */
export function adviceReasonText(t: Translate, reason: AdviceReason | null | undefined): string {
  if (!reason) return ''
  if (reason === 'not_configured' || reason === 'llm_error' || reason === 'unverified') {
    return t(`advice.reason.${reason}`)
  }
  const problem = tOr(t, `errors.llm_${reason}`, '')
  return problem ? t('advice.reason.provider', { problem }) : t('advice.reason.llm_error')
}

/** One line of a product's explanation (`advice.sku.<code>`). */
export function skuLineText(
  t: Translate, line: { code: string; params: Record<string, unknown>; text: string }, lang: string,
): string {
  return tOr(t, `advice.sku.${line.code}`, line.text, formatAdviceParams(line.params, lang))
}
