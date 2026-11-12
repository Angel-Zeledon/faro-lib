/**
 * Where to go after signing in, when somebody was sent to /login from a page
 * that needs a session — today only the OAuth consent page, /autorizar, which
 * an AI app (claude.ai, ChatGPT) opens in a browser that may be signed out.
 *
 * Deliberately narrow: only /autorizar is honoured. A general `?next=` would be
 * an open redirect the day somebody loosens the check, and nothing else needs
 * it yet. The path is also kept in sessionStorage so the social and company
 * sign-ins, which leave the site and come back to /auth/callback, return there
 * too.
 */
const NEXT_KEY = 'stockai_post_login_next'

const ALLOWED = /^\/autorizar(\?[^#\s]*)?$/

export function safeNextPath(raw: string | null | undefined): string | null {
  if (!raw) return null
  return ALLOWED.test(raw) ? raw : null
}

export function loginUrlReturningTo(path: string): string {
  return `/login?next=${encodeURIComponent(path)}`
}

export function rememberNext(path: string | null): void {
  try {
    if (path) sessionStorage.setItem(NEXT_KEY, path)
    else sessionStorage.removeItem(NEXT_KEY)
  } catch { /* storage blocked: the password login still uses ?next= */ }
}

/** The remembered path, once: reading it forgets it. */
export function takeNext(): string | null {
  try {
    const v = safeNextPath(sessionStorage.getItem(NEXT_KEY))
    sessionStorage.removeItem(NEXT_KEY)
    return v
  } catch { return null }
}
