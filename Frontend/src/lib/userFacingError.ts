// A plain `Error` carries whatever text the thrower wrote — often a library or
// backend sentence nobody translated. Only two kinds of thrown value may reach
// the screen: an `ApiError` (its message is localized by `errorMessage.ts`) and
// this class, which marks a message the code composed itself from translated
// copy. Everything else is replaced by a generic sentence (`errorText`).

import { ApiError } from '@/lib/api'
import { translateErrorParts } from '@/lib/errorMessage'

export class UserFacingError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'UserFacingError'
  }
}

type TFn = (key: string, params?: Record<string, unknown>) => string

/** An `ApiError`/`UserFacingError` message, else the caller's own translated fallback. */
export function errorOr(e: unknown, fallback: string): string {
  return e instanceof ApiError || e instanceof UserFacingError ? e.message : fallback
}

/** Like `errorText` for code with no `t` at hand: the generic sentence in the active language. */
export function friendlyError(e: unknown): string {
  if (e instanceof ApiError || e instanceof UserFacingError) return e.message
  return translateErrorParts({ status: 1, code: '', params: {}, fieldErrors: [] })
}

/** The sentence a screen may show for a caught value; never a raw exception text. */
export function errorText(e: unknown, t: TFn): string {
  if (e instanceof ApiError || e instanceof UserFacingError) return e.message
  return t('errors.generic.unknown')
}
