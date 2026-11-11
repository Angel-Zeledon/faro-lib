/**
 * Voice mode — the daily AI ceiling, as the client reads it.
 *
 * /voice/resolve, /voice/ask and /voice/transcribe may refuse with the
 * entitlement guard's answer once a company used its day of voice AI:
 *   · `voice_daily_limit_reached` (429) — params {limit, used, kind, resets_at},
 *     kind 'ai' (resolve/ask) or 'transcription';
 *   · the generic ceiling refusal — `PLAN_LIMIT_REACHED` (params {limit: <key>,
 *     current, max}) or a lower-case `limit_reached` — when the backend routes
 *     the voice ceiling through the shared guard instead.
 * Either way it is not a failure to retry: the client remembers it until it
 * resets (memory only) and stops calling that endpoint.
 *
 * Pure: no DOM, no React. Tested by Frontend/tests/voice_session.mjs.
 */

export type VoiceLimitKind = 'ai' | 'transcription'

export interface VoiceLimit {
  kind: VoiceLimitKind
  /** The daily ceiling, when the refusal said it. */
  limit: number | null
  /** Epoch ms when it resets: the refusal's `resets_at`, else next local midnight. */
  resetsAt: number
}

/** The part of an ApiError this reads (kept structural so tests need no class). */
export interface LimitErrorLike {
  status?: number
  code?: string
  params?: Record<string, unknown>
}

const num = (v: unknown): number | null => {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN
  return Number.isFinite(n) && n >= 0 ? Math.floor(n) : null
}

/** Next local midnight after `now`. */
export function nextMidnight(now: number): number {
  const d = new Date(now)
  d.setHours(24, 0, 0, 0)
  return d.getTime()
}

/**
 * The ceiling `err` reports, or null when it is some other error. `endpoint`
 * is the kind of the call that failed — used when the refusal does not say.
 */
export function readVoiceLimit(err: LimitErrorLike | null | undefined, endpoint: VoiceLimitKind, now: number): VoiceLimit | null {
  if (!err) return null
  const code = String(err.code ?? '')
  const lower = code.toLowerCase()
  const isVoice = lower === 'voice_daily_limit_reached'
  const isGeneric = lower === 'limit_reached' || lower === 'plan_limit_reached'
  if (!isVoice && !isGeneric) return null
  const p = err.params ?? {}
  let kind: VoiceLimitKind = endpoint
  if (p.kind === 'ai' || p.kind === 'transcription') kind = p.kind
  else if (typeof p.limit === 'string' && /transcri|stt/i.test(p.limit)) kind = 'transcription'
  // Voice refusal: `limit` is the number. Generic: `limit` names the ceiling
  // and `max` is the number.
  const limit = num(p.limit) ?? num(p.max)
  let resetsAt = NaN
  if (typeof p.resets_at === 'string' || typeof p.resets_at === 'number') resetsAt = new Date(p.resets_at).getTime()
  if (!Number.isFinite(resetsAt) || resetsAt <= now) resetsAt = nextMidnight(now)
  return { kind, limit, resetsAt }
}

/** Still limited at `now`? */
export const stillLimited = (l: VoiceLimit | null, now: number): l is VoiceLimit => !!l && now < l.resetsAt
