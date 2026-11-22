// One place that turns a failed API call into a sentence in the user's language.
//
// The backend sends English `detail` text plus (where it has been converted) a
// stable `error_code` + `error_params`. The user must never read either of them
// raw. Resolution order, first hit wins:
//
//   1. `errors.<code>`            — the code is in the catalogue (es + en)
//   2. Pydantic field failures    — rebuilt from `type` + `ctx`, not from `msg`
//   3. `errors.generic.<class>`   — a translated sentence per HTTP class
//
// There is deliberately no step 4 that shows `detail`: an English backend string
// in a Spanish screen (or a raw code anywhere) is the defect this file exists to
// prevent. `detail` stays on the ApiError for logs and for API consumers.
//
// This module has no React context, so the active language is pushed into it by
// `LanguageProvider` (`setErrorLanguage`) — the same pattern `explanationCopy.ts`
// uses of taking what it needs as arguments, but module-level so that
// `ApiError.message` (read by dozens of `catch (e) { e.message }` sites) is
// localized too.

import { translations, type Lang } from '@/i18n/translations'
import { modelLabel } from './modelLabel'

export interface FieldErrorLike {
  field: string
  type:  string
  ctx:   Record<string, unknown>
  msg:   string
}

export interface ErrorParts {
  status:      number            // 0 = the request never reached the server
  code:        string
  params:      Record<string, unknown>
  fieldErrors: FieldErrorLike[]
}

let activeLang: Lang = 'es'

/** Called by LanguageProvider whenever the app language is (re)resolved. */
export function setErrorLanguage(lang: Lang): void {
  activeLang = lang
}

export function getErrorLanguage(): Lang {
  return activeLang
}

type Dict = Record<string, string>

function lookup(key: string, lang: Lang): string | undefined {
  return (translations[lang] as Dict)[key] ?? (translations.es as Dict)[key]
}

function fill(text: string, params: Record<string, unknown>): string {
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const v = params[name]
    return v === undefined || v === null ? whole : String(v)
  })
}

/** Generic copy key for an HTTP status (0 = network). */
export function genericKeyForStatus(status: number): string {
  if (status === 0)   return 'errors.generic.network'
  if (status === 401) return 'errors.generic.unauthorized'
  if (status === 403) return 'errors.generic.forbidden'
  if (status === 404) return 'errors.generic.not_found'
  if (status === 409) return 'errors.generic.conflict'
  if (status === 413) return 'errors.generic.too_large'
  if (status === 422) return 'errors.generic.invalid'
  if (status === 429) return 'errors.generic.rate_limited'
  if (status >= 500)  return 'errors.generic.server'
  if (status >= 400)  return 'errors.generic.bad_request'
  return 'errors.generic.unknown'
}

/**
 * One Pydantic field failure as a sentence. Returns '' when the rule is not in
 * the catalogue (a brand-new Pydantic rule): the caller then falls through to
 * the generic sentence instead of printing Pydantic's English.
 */
function fieldErrorSentence(fe: FieldErrorLike, lang: Lang): string {
  const rule = lookup(`errors.validation.${fe.type}`, lang)
  if (!rule) return ''
  const ruleText = fill(rule, fe.ctx)
  // A `model_validator` failure is about the request as a whole (loc ["body"]):
  // there is no field to name, so the rule sentence has to stand alone.
  if (fe.field === 'body' || !fe.field) return ruleText
  const fieldLabel = fe.field ? lookup(`errors.field.${fe.field}`, lang) : undefined
  if (fieldLabel) return `${fieldLabel} ${ruleText}`
  return fe.field ? `${fe.field}: ${ruleText}` : ruleText
}

/**
 * Catalogue keys to try for a backend code, best first. Entitlement guards send
 * upper-case codes that are part of the public API contract (`PLAN_LIMIT_REACHED`,
 * `TRIAL_EXPIRED`), so they are lower-cased, and a ceiling resolves to one key
 * per limit (`errors.plan_limit_max_users`) so each reads as its own sentence.
 */
function catalogueKeys(code: string, params: Record<string, unknown>): string[] {
  if (!code) return []
  if (code === 'PLAN_LIMIT_REACHED' && typeof params.limit === 'string') {
    return [`errors.plan_limit_${params.limit}`]
  }
  // A feature the plan does not include: one sentence per feature, so each
  // names what it gives and "available on the Full plan" reads naturally.
  if (code === 'plan_feature_locked' && typeof params.feature === 'string') {
    return [`errors.plan_feature_locked_${params.feature}`, 'errors.plan_feature_locked']
  }
  // Any code that names its reason (a missing column, an unknown sign mode,
  // a session that cannot drive planning) gets one sentence per reason
  // first; the generic one only serves a reason the catalogue does not know.
  const base = code === code.toLowerCase()
    ? [`errors.${code}`]
    : [`errors.${code}`, `errors.${code.toLowerCase()}`]
  if (typeof params.reason === 'string' && /^[A-Za-z0-9_]+$/.test(params.reason)) {
    return [`errors.${code}.${params.reason}`, ...base]
  }
  return base
}

// A model id in an error ("for croston") is shown the way every other screen
// shows it: "Modelo 6 (Croston)". One numbering, lib/modelLabel.ts.
function withModelLabels(params: Record<string, unknown>, lang: Lang): Record<string, unknown> {
  if (typeof params.model !== 'string' || !params.model) return params
  const t = (k: string, p?: Record<string, unknown>) => fill(lookup(k, lang) ?? k, p ?? {})
  return { ...params, model: modelLabel(t, params.model) }
}

export function translateErrorParts(parts: ErrorParts, lang: Lang = activeLang): string {
  for (const key of catalogueKeys(parts.code, parts.params)) {
    const text = lookup(key, lang)
    if (text) return fill(text, withModelLabels(parts.params, lang))
  }
  if (parts.fieldErrors.length) {
    const sentences = parts.fieldErrors.map(fe => fieldErrorSentence(fe, lang)).filter(Boolean)
    if (sentences.length) return sentences.join(' ')
  }
  return lookup(genericKeyForStatus(parts.status), lang) ?? ''
}

// ── Shared "known key or a generic sentence" helpers ─────────────────────────
// Screens that receive a code from the backend (a rejection reason, a failure
// token, an event reason) must never print it raw. These take the `t` of
// `useLanguage()` so they stay pure and need no React context.

type TFn = (key: string, params?: Record<string, unknown>) => string

/** `t(key)` when the catalogue knows `key`, else `t(fallbackKey)`. Never the raw key. */
export function tOr(t: TFn, key: string, fallbackKey: string, params?: Record<string, unknown>): string {
  const text = t(key, params)
  return text === key ? t(fallbackKey, params) : text
}

/** A code → `<prefix><code>` when it is a clean identifier the catalogue knows, else the fallback. */
export function codeOr(t: TFn, prefix: string, code: unknown, fallbackKey: string,
                       params?: Record<string, unknown>): string {
  if (typeof code !== 'string' || !/^[A-Za-z0-9_.]+$/.test(code)) return t(fallbackKey, params)
  return tOr(t, `${prefix}${code}`, fallbackKey, params)
}

/**
 * A technical failure token (`timeout`, `connect_error`, `http_500`, a Python
 * class name such as `ReadTimeout`) as a short translated sentence. Anything
 * not recognised is the generic "unexpected error" sentence, never the token.
 */
export function failureTokenText(t: TFn, raw: string | null | undefined): string {
  const token = (raw ?? '').trim()
  if (!token) return t('errors.token.unexpected')
  const http = /^http[_ ]?(\d{3})$/i.exec(token)
  if (http) return t('errors.token.http', { status: http[1] })
  const low = token.toLowerCase()
  if (low.includes('timeout') || low.includes('timed out')) return t('errors.token.timeout')
  if (low.includes('connect') || low === 'readerror' || low.includes('network')
      || low.includes('dns') || low.includes('ssl') || low.includes('refused')) {
    return t('errors.token.connect')
  }
  return t('errors.token.unexpected')
}
