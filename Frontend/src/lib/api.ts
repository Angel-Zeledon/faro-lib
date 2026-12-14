import type {
  SessionInfo, DatasetMeta, DataProfile, ColumnOptions, InspectionResult,
  QualityReport, RunWarnings, ConfigSchema, ChooseColumnsBody, CanonicalColumnsBody,
  JobResponse, MetricsResponse, InventoryResponse, RoutingPlan, TrainingResults,
  ForecastSeries, DataHealthReport,
  Chat, ChatMessage, FavoriteMessage, MessagesPage, ChatSourceType,
  DataSource, DataPreview, EditableTable, SqlQueryResult, SqlEngine,
  SqlSslMode, ConnectionProbe, ParsedConnectionString, SchemaTables, SchemaColumns,
  InventoryStock, InventoryStatusResponse, InventoryDashboardSummary,
  InventoryEvent, Promotion, PromotionInput, PromotionMechanic, PromotionSiblingEffects, InventoryROISummary, POLogEntry, POLineDecision,
  CalendarCatalogResponse, CalendarSeedResult, EventMultiplier,
  Supplier, SkuSupplier, MorningBriefing, DeadCapitalResponse, OptimizationResponse, PurchasePlanResponse,
  SupplierCostInflationResponse, MarginErosionResponse, ForecastMoneyResponse,
  CostOfIgnoringResponse, WhyChangedResponse,
  ShrinkageReason, ShrinkageRecord,
  Warehouse, WarehouseStatusResponse, Transfer, TransferLane,
  PlanningState, PlanningPeriod, MeUser, HorizonPreview,
  SignalThresholdFactors, SignalThresholdScope, SignalThresholdRule,
  SignalThresholdsState, SignalThresholdsPreview,
} from './types'
import type {
  VoiceAskRequest, VoiceAskResponse, VoiceCapabilities, VoiceResolveRequest, VoiceResolveResponse,
  VoiceTranscribeResponse,
} from './voice/contract'
import { getToken, endSession, tryRefresh } from './auth'
import { translateErrorParts } from './errorMessage'

const BASE = '/api'

let _redirectingToLogin = false

// ── Centralised error interceptor (feature 2.6) ───────────────────────────────
// Every failing request used to be handled — or silently swallowed — screen by
// screen, so the same HTTP 403 could show up as a red inline box on one page,
// a raw "HTTP 403" on another, and nothing at all on a third. Everything now
// funnels through `request()` and comes out as an `ApiError` carrying a stable
// `kind`. The UI layer maps that kind to copy (`components/ui/States.tsx`) and
// to a standard toast (`components/layout/ApiErrorBridge.tsx`), so the wording
// for a permission failure lives in exactly one place.

export type ApiErrorKind =
  | 'session'     // 401 after a failed silent refresh — the user is logged out
  | 'permission'  // 403 — authenticated but the role is not allowed
  | 'notfound'    // 404 — the resource is gone or never existed
  | 'validation'  // 400 / 409 / 422 — the request itself was rejected
  | 'server'      // 5xx — the backend broke
  | 'network'     // fetch never completed: offline, DNS, CORS, backend down

/**
 * One failed field from a FastAPI/Pydantic 422. `type` is Pydantic's stable
 * machine name for the rule that failed ('greater_than', 'missing', …) and
 * `ctx` carries its bounds — together they let the UI build a Spanish sentence
 * instead of showing Pydantic's English `msg` verbatim.
 */
export interface FieldError {
  field: string
  type:  string
  ctx:   Record<string, unknown>
  msg:   string          // English original, used as a last-resort fallback
}

export class ApiError extends Error {
  readonly kind:   ApiErrorKind
  readonly status: number     // 0 when the request never reached the server
  readonly detail: string     // backend-provided reason (English fallback), '' when none
  readonly path:   string
  /** Per-field validation failures on a 422; empty for every other error. */
  readonly fieldErrors: FieldError[]
  // Stable machine error code from the backend's error envelope (`error_code`),
  // '' when the backend didn't send one. The UI maps it to a localized
  // (Spanish/English) `errors.<code>` string, interpolating `params`, and only
  // falls back to `detail` when the code is absent or unmapped. This is what
  // keeps backend errors English while the user still reads Spanish.
  readonly code:   string
  readonly params: Record<string, unknown>

  constructor(
    kind: ApiErrorKind, status: number, detail: string, path: string,
    code = '', params: Record<string, unknown> = {},
    fieldErrors: FieldError[] = [],
  ) {
    // `message` is what the user may read, in their language (see
    // errorMessage.ts) — dozens of `catch (e) { …e.message… }` call sites show
    // it verbatim, so it must never be the backend's English. The English
    // original stays on `detail` for logs.
    super(detail || `HTTP ${status}`)
    Object.defineProperty(this, 'message', {
      configurable: true,
      get: () => translateErrorParts({ status, code, params, fieldErrors })
        || detail || `HTTP ${status}`,
    })
    this.name   = 'ApiError'
    this.kind   = kind
    this.status = status
    this.detail = detail
    this.path   = path
    this.code   = code
    this.params = params
    this.fieldErrors = fieldErrors
  }
}

function kindForStatus(status: number): ApiErrorKind {
  if (status === 401) return 'session'
  if (status === 403) return 'permission'
  if (status === 404) return 'notfound'
  if (status === 400 || status === 409 || status === 422) return 'validation'
  if (status >= 500) return 'server'
  return 'validation'
}

/** Narrow an unknown catch value to an ApiError. */
export const isApiError = (e: unknown): e is ApiError => e instanceof ApiError

type ApiErrorNotifier = (err: ApiError) => void
let _notifier: ApiErrorNotifier | null = null

/**
 * Registered once by `ApiErrorBridge` so the non-React api layer can raise a
 * toast. Returns an unsubscribe so React strict-mode double-mounts don't leave
 * a stale notifier behind.
 */
export function setApiErrorNotifier(fn: ApiErrorNotifier): () => void {
  _notifier = fn
  return () => { if (_notifier === fn) _notifier = null }
}

function notify(err: ApiError, silent: boolean) {
  // A lost session already redirects to /login — a toast on a page that is
  // being torn down would only flash.
  if (silent || err.kind === 'session') return
  _notifier?.(err)
}

/**
 * Per-call interceptor overrides. `silent: true` suppresses the automatic
 * toast — used by callers that render the failure themselves (a full-screen
 * `ErrorState`) so the user isn't told the same thing twice.
 */
export interface RequestOpts {
  silent?: boolean
  /** Extra request headers — e.g. `Idempotency-Key` on PO creation, so a
   *  double tap or a retry after a dropped connection returns the order
   *  already written instead of creating a second one. */
  headers?: Record<string, string>
  /** The call is part of a sign-in step that holds no session yet (it carries
   *  its own one-time token): a 401 is an answer for the form, never an
   *  expired session to renew or a redirect to /login. */
  authFlow?: boolean
  /** A request a page makes on its own timer (a badge, a poll), not because a
   *  person did something. The server still checks the session, but does not
   *  count it as activity for the organization's idle timeout: otherwise a tab
   *  left open would keep the session alive forever. */
  background?: boolean
}

// FastAPI validation errors send `detail` as an array of {type, loc, msg, ...}
// instead of a string. Without this, `new Error(detail)` stringifies the array
// to "[object Object]" and the UI shows that literal text to the user.
function extractErrorMessage(err: unknown): string | undefined {
  const detail = (err as { detail?: unknown })?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((e: { loc?: unknown[]; msg?: string }) => {
        const field = Array.isArray(e?.loc) ? e.loc[e.loc.length - 1] : undefined
        return field ? `${field}: ${e.msg}` : e.msg
      })
      .filter(Boolean)
      .join('; ')
  }
  return (err as { error?: { message?: string } })?.error?.message
}

// The backend's AppError envelope adds `error_code` (a stable machine code) and
// `error_params` (the dynamic values) alongside `detail`. Pull them out so the
// UI can render the localized `errors.<code>` string instead of the English
// `detail`. Absent on plain FastAPI errors — the code stays '' and the UI
// simply falls back to `detail`.
/**
 * Pull the structured field failures out of a FastAPI 422 body. Keeping
 * Pydantic's `type` + `ctx` (instead of only its English `msg`) is what lets
 * `useErrorDetail` render "La cantidad no puede ser mayor que 1.000.000.000"
 * rather than "qty: Input should be less than or equal to 1000000000".
 */
function extractFieldErrors(err: unknown): FieldError[] {
  const detail = (err as { detail?: unknown })?.detail
  if (!Array.isArray(detail)) return []
  return detail.flatMap((e: { loc?: unknown[]; msg?: string; type?: string; ctx?: unknown }) => {
    if (typeof e?.type !== 'string') return []
    // loc looks like ['body', 'lines', 0, 'qty'] — the last string is the field.
    const parts = Array.isArray(e.loc) ? e.loc.filter(p => typeof p === 'string') : []
    const field = parts.length ? String(parts[parts.length - 1]) : ''
    return [{
      field,
      type: e.type,
      ctx: (e.ctx && typeof e.ctx === 'object' ? e.ctx : {}) as Record<string, unknown>,
      msg: typeof e.msg === 'string' ? e.msg : '',
    }]
  })
}

function extractErrorCode(err: unknown): string {
  const code = (err as { error_code?: unknown })?.error_code
  return typeof code === 'string' ? code : ''
}

function extractErrorParams(err: unknown): Record<string, unknown> {
  const params = (err as { error_params?: unknown })?.error_params
  return params && typeof params === 'object' ? (params as Record<string, unknown>) : {}
}

/** Build the ApiError for a non-2xx response whose body may be JSON. */
export async function apiErrorFromResponse(res: Response, path: string): Promise<ApiError> {
  const payload = await res.json().catch(() => ({ detail: res.statusText }))
  return new ApiError(
    kindForStatus(res.status), res.status, extractErrorMessage(payload) || '', path,
    extractErrorCode(payload), extractErrorParams(payload),
    extractFieldErrors(payload),
  )
}

function _doFetch(
  method: string, path: string, body?: unknown, extraHeaders?: Record<string, string>,
): Promise<Response> {
  const isForm = body instanceof FormData
  const token  = getToken()

  const headers: Record<string, string> = isForm ? {} : { 'Content-Type': 'application/json' }
  if (extraHeaders) Object.assign(headers, extraHeaders)
  if (token) headers['Authorization'] = `Bearer ${token}`

  return fetch(`${BASE}${path}`, {
    method,
    headers,
    body: isForm ? body : body !== undefined ? JSON.stringify(body) : undefined,
  })
}

// `rejectedToken` is the access token the server just refused. Whether that
// ends the session for every tab or only sends this one to /login is decided
// by `endSession` (a tab without a refresh token must not log out the others).
function _sessionLost(rejectedToken: string | null): never {
  if (!_redirectingToLogin) {
    _redirectingToLogin = true
    endSession(rejectedToken)
    window.location.href = '/login'
  }
  throw new Error('Session expired')
}

/**
 * Send `send()` and, on a 401, renew the shared access token (this tab's own
 * refresh token, or another tab's on its behalf) and retry ONCE. Used by every
 * authenticated fetch so none of them treats an expired token differently.
 */
async function withRenewal(send: () => Promise<Response>): Promise<Response> {
  const sentToken = getToken()
  let res = await send()
  if (res.status !== 401) return res
  if (!(await tryRefresh(sentToken))) _sessionLost(sentToken)
  const retryToken = getToken()
  res = await send()
  if (res.status === 401) _sessionLost(retryToken)
  return res
}

async function request<T = unknown>(
  method: string, path: string, body?: unknown, opts: RequestOpts = {},
): Promise<T> {
  const silent = opts.silent === true
  const sendHeaders = opts.background
    ? { ...opts.headers, 'X-StockAI-Background': '1' }
    : opts.headers

  let res: Response
  const sentToken = getToken()
  try {
    res = await _doFetch(method, path, body, sendHeaders)
  } catch {
    // fetch() only rejects when the request never completed: offline, DNS
    // failure, or the backend not listening. Any HTTP status resolves.
    const err = new ApiError('network', 0, '', path)
    notify(err, silent)
    throw err
  }

  if (res.status === 401) {
    // Auth endpoints return 401 for wrong credentials/tokens — surface that
    // error to the form instead of treating it as an expired session.
    if (path.startsWith('/auth/') || opts.authFlow) {
      const payload = await res.json().catch(() => ({ detail: res.statusText }))
      // `detail` stays whatever the backend said (English) — the auth screens
      // map the 401 to their own localized copy rather than rendering it.
      const err = new ApiError(
        'validation', 401, extractErrorMessage(payload) || '', path,
        extractErrorCode(payload), extractErrorParams(payload),
      )
      notify(err, silent)
      throw err
    }
    // Expired access token: renew silently with the refresh token and retry
    // once, so a 15-minute token never kicks the user back to /login mid-task.
    // `_sessionLost()` never returns — it ends the session and redirects.
    if (!(await tryRefresh(sentToken))) _sessionLost(sentToken)
    const retryToken = getToken()
    try {
      res = await _doFetch(method, path, body, sendHeaders)
    } catch {
      const err = new ApiError('network', 0, '', path)
      notify(err, silent)
      throw err
    }
    if (res.status === 401) _sessionLost(retryToken)
  }

  if (!res.ok) {
    const err = await apiErrorFromResponse(res, path)
    notify(err, silent)
    throw err
  }

  // 204 No Content has no body at all: res.json() would reject with a parse
  // error and surface as a fake failure to callers of DELETE endpoints.
  if (res.status === 204) return undefined as T

  // Backend wraps responses as { success, data, meta } — unwrap automatically
  const json = await res.json()
  return (json?.data !== undefined ? json.data : json) as T
}

// Binary file download — triggers browser save dialog
async function downloadBlob(path: string, filename: string): Promise<void> {
  const fetchBlob = () => {
    const token = getToken()
    return fetch(`${BASE}${path}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    })
  }
  const res = await withRenewal(fetchBlob)
  if (!res.ok) {
    const err = await apiErrorFromResponse(res, path)
    notify(err, false)
    throw err
  }
  const blob = await res.blob()
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

// POST variant: for downloads whose request carries a body (e.g. a SQL query
// too long for a URL). Same auth/refresh/error handling as downloadBlob.
async function downloadBlobPost(path: string, body: unknown, filename: string): Promise<void> {
  const fetchBlob = () => {
    const token = getToken()
    return fetch(`${BASE}${path}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify(body),
    })
  }
  const res = await withRenewal(fetchBlob)
  if (!res.ok) {
    const err = await apiErrorFromResponse(res, path)
    notify(err, false)
    throw err
  }
  const blob = await res.blob()
  const url  = URL.createObjectURL(blob)
  const a    = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

// ── Auth ──────────────────────────────────────────────────────────────────────
export const authSignup = (body: {
  email: string; password: string; full_name?: string; tenant_name: string
  /** E.164, required — purchase orders are delivered here for forwarding. */
  whatsapp_number: string
  /** The Terms + Privacy box. Anything but `true` is refused with `terms_not_accepted`. */
  accept_terms: boolean
}) =>
  request<{
    user: Record<string, unknown>; tenant: Record<string, unknown>
    /** False when no mail transport accepted the message. */
    email_sent: boolean
    /** Stable code for WHY it failed, localized by the UI. */
    email_error: string | null
    /** Present only when `email_sent` is false — the link is shown on screen
     *  rather than sending the user to an inbox that received nothing. */
    verify_url: string | null
  }>('POST', '/auth/signup', body)

export interface LoginSession {
  access_token:  string
  refresh_token: string
  token_type:    string
  expires_in:    number
  user: {
    id: string; email: string; full_name: string | null; role: string
    tenant_id: string
    /** Unverified users log in fine — only outward actions (invites,
     *  sending notifications) demand verification. */
    email_verified: boolean
  }
}

/** Password accepted, but the account is protected by a second step. */
export interface LoginMfaChallenge {
  mfa_required: true
  /** Opaque, single use, minutes long: it is the proof the password was right. */
  mfa_token: string
  methods: ('totp' | 'recovery_code')[]
  expires_in: number
}

/** The organization requires two-step sign-in and this person has not set it
 *  up yet: no session is issued until they do. */
export interface LoginMfaEnrollment {
  mfa_enrollment_required: true
  enrollment_token: string
  expires_in: number
}

export type LoginOutcome = LoginSession | LoginMfaChallenge | LoginMfaEnrollment

export const isLoginSession = (r: LoginOutcome): r is LoginSession => 'access_token' in r
export const isMfaChallenge = (r: LoginOutcome): r is LoginMfaChallenge => 'mfa_required' in r
export const isMfaEnrollment = (r: LoginOutcome): r is LoginMfaEnrollment => 'mfa_enrollment_required' in r

export const authLogin = (email: string, password: string) =>
  request<LoginOutcome>('POST', '/auth/login', { email, password })

/** Second step: the challenge token plus an authenticator or recovery code. */
export const authMfaVerify = (mfa_token: string, code: string) =>
  request<LoginSession>('POST', '/auth/mfa/verify', { mfa_token, code })

// ── Two-step sign-in management (backend/api/v1/mfa.py) ──────────────────────
export interface MfaStatus {
  enrolled: boolean
  pending: boolean
  recovery_codes_remaining: number
  required_by_tenant: boolean
  can_disable: boolean
}

export interface MfaEnrollStart {
  secret: string
  otpauth_uri: string
  issuer: string
  account: string
  digits: number
  period: number
}

export interface MfaPolicy {
  required: boolean
  enrolled_users: number
  total_users: number
  users: { id: string; email: string; full_name: string | null; role: string; enrolled: boolean }[]
}

export const getMfaStatus = () => request<MfaStatus>('GET', '/mfa/status', undefined, { silent: true })

/** `enrollmentToken` is what login hands a person the organization requires to
 *  enrol; without it the call uses the signed-in session. */
export const mfaEnrollBegin = (enrollmentToken?: string) =>
  request<MfaEnrollStart>('POST', '/mfa/enroll/begin',
    enrollmentToken ? { enrollment_token: enrollmentToken } : {},
    { silent: true, authFlow: !!enrollmentToken })

export const mfaEnrollConfirm = (code: string, enrollmentToken?: string) =>
  request<{ enrolled: boolean; recovery_codes: string[]; sign_in_again: boolean }>(
    'POST', '/mfa/enroll/confirm',
    enrollmentToken ? { code, enrollment_token: enrollmentToken } : { code },
    { silent: true, authFlow: !!enrollmentToken })

export const mfaDisable = (code: string) =>
  request<{ enrolled: boolean }>('POST', '/mfa/disable', { code }, { silent: true })

export const mfaRegenerateCodes = (code: string) =>
  request<{ recovery_codes: string[] }>('POST', '/mfa/recovery-codes/regenerate', { code }, { silent: true })

export const getMfaPolicy = () => request<MfaPolicy>('GET', '/mfa/policy', undefined, { silent: true })

export const setMfaPolicy = (required: boolean) =>
  request<{ required: boolean; sessions_ended: number }>('PUT', '/mfa/policy', { required }, { silent: true })

export const resetUserMfa = (userId: string) =>
  request<{ reset: string }>('POST', `/mfa/users/${encodeURIComponent(userId)}/reset`, undefined, { silent: true })

// ── Social sign-in (Google / Microsoft / Apple) ───────────────────────────────
// Off unless the instance operator enabled a provider; `providers` is then [].
export type SocialProvider = 'google' | 'microsoft' | 'apple'

export const getAuthProviders = () =>
  request<{ providers: SocialProvider[] }>('GET', '/auth/providers', undefined, { silent: true })

/** Where the browser goes to start a provider sign-in. A navigation, not a
 *  fetch: the provider's page has to take over the window. `terms` says the
 *  page the person clicked on stated the Terms and the Privacy Policy. */
// `/api/v1/...` rather than BASE: the browser-binding cookie the backend sets
// is scoped to `/api/v1/auth/oauth`, the path the provider calls back on.
export const socialStartUrl = (provider: SocialProvider, intent: 'login' | 'signup') =>
  `/api/v1/auth/oauth/${provider}/start?intent=${intent}&terms=1`

/** Trade the one-time code from /auth/callback for our own tokens. */
export const exchangeSocialCode = (code: string) =>
  request<{
    access_token: string; refresh_token: string; token_type: string; expires_in: number
    provider: SocialProvider; is_new_account: boolean
    user: {
      id: string; email: string; full_name: string | null; role: string
      tenant_id: string; email_verified: boolean
    }
  }>('POST', '/auth/oauth/exchange', { code }, { silent: true })

export interface LinkedIdentity {
  provider: SocialProvider
  email: string | null
  created_at: string | null
  last_used_at: string | null
}

export const getMyIdentities = () =>
  request<{ identities: LinkedIdentity[]; has_password: boolean; providers_enabled: SocialProvider[] }>(
    'GET', '/auth/identities', undefined, { silent: true },
  )

export const unlinkIdentity = (provider: SocialProvider) =>
  request<{ unlinked: string }>('DELETE', `/auth/identities/${provider}`, undefined, { silent: true })

/** A throwaway account from the landing: 24 hours, the `demo` tier, the demo
 *  run already queued. The password exists only in this response. */
export interface TrialAccount {
  email: string
  password: string
  expires_at: string
  hours: number
}

export const createTrialAccount = () =>
  request<TrialAccount>('POST', '/trial', undefined, { silent: true })

export const authVerifyEmail = (token: string) =>
  request<{ message: string }>('POST', '/auth/verify-email', { token })

/** Deliberately generic response — identical for unknown, verified and resent
 *  addresses, so it cannot be used to enumerate accounts. */
export const authResendVerification = (email: string) =>
  request<{ message: string }>('POST', '/auth/resend-verification', { email })

export const authForgotPassword = (email: string) =>
  request<{ message: string; expires_in_minutes: number }>('POST', '/auth/forgot-password', { email })

export const authForgotPasswordVerify = (email: string, code: string) =>
  request<{ reset_token: string }>('POST', '/auth/forgot-password/verify', { email, code })

export const authResetPassword = (token: string, new_password: string) =>
  request<{ message: string }>('POST', '/auth/reset-password', { token, new_password })

export const authLogout = () =>
  request<{ message: string }>('POST', '/auth/logout')

// ── Sessions ──────────────────────────────────────────────────────────────────
export const getSessions   = (opts?: RequestOpts) =>
  request<{ items: SessionInfo[]; total: number }>('GET', '/sessions', undefined, opts)
    .then(r => (Array.isArray(r) ? r : r.items) ?? [])
// Enriched history list: dataset name, horizon, SKU count, granularity.
export const getSessionSummaries = (
  skip = 0, limit = 100,
  f: { q?: string; status?: string; sort?: string } = {},
  opts?: RequestOpts,
) => {
  const p = new URLSearchParams({ skip: String(skip), limit: String(limit) })
  if (f.q) p.set('q', f.q)
  if (f.status) p.set('status', f.status)
  if (f.sort) p.set('sort', f.sort)
  return request<{ items: import('./types').SessionSummary[]; total: number }>(
    'GET', `/sessions/summary?${p.toString()}`, undefined, opts,
  )
}

/** The sessions library: search, filters, sort and paging are done server-side. */
export interface SessionLibraryQuery {
  skip?: number
  limit?: number
  q?: string
  status?: string[]
  datasetId?: string
  archived?: 'active' | 'archived' | 'all'
  createdFrom?: string
  createdTo?: string
  sort?: 'created_at' | 'updated_at' | 'name' | 'status' | 'horizon' | 'accuracy'
  order?: 'asc' | 'desc'
}
export const getSessionLibrary = (o: SessionLibraryQuery = {}) => {
  const qs = new URLSearchParams()
  qs.set('skip', String(o.skip ?? 0))
  qs.set('limit', String(o.limit ?? 25))
  if (o.q?.trim()) qs.set('q', o.q.trim())
  o.status?.forEach(s => qs.append('status', s))
  if (o.datasetId) qs.set('dataset_id', o.datasetId)
  if (o.archived) qs.set('archived', o.archived)
  if (o.createdFrom) qs.set('created_from', o.createdFrom)
  if (o.createdTo) qs.set('created_to', o.createdTo)
  if (o.sort) qs.set('sort', o.sort)
  if (o.order) qs.set('order', o.order)
  return request<{ items: import('./types').SessionSummary[]; total: number; skip: number; limit: number }>(
    'GET', `/sessions/summary?${qs.toString()}`,
  )
}
export const getSession    = (id: string)    => request<SessionInfo>('GET', `/sessions/${id}`)
export const createSession = (name?: string) =>
  request<SessionInfo>('POST', '/sessions', {
    name: name || `session-${new Date().toISOString().slice(0, 16).replace('T', '-')}`,
  })
export const patchSession  = (id: string, body: Record<string, unknown>) =>
  request<SessionInfo>('PATCH', `/sessions/${id}`, body)
/** Archives a session. Nothing is erased: it leaves the working list and can be
 *  restored. (The route keeps its DELETE verb for older clients.) */
export const archiveSession = (id: string) =>
  request<void>('DELETE', `/sessions/${id}`)
export const restoreSession = (id: string) =>
  request<SessionInfo>('POST', `/sessions/${id}/restore`)

// ── Datasets ──────────────────────────────────────────────────────────────────
export const uploadDataset = (fd: FormData) =>
  request<DatasetMeta>('POST', '/datasets', fd)

// Newest-first metadata of the tenant's uploaded datasets — powers the
// quick-start "use an existing dataset" tab.
export const listDatasets = (skip = 0, limit = 50) =>
  request<{ items: DatasetMeta[]; total: number }>('GET', `/datasets?skip=${skip}&limit=${limit}`)

export const attachDataset = (sessionId: string, dataset_id: string) =>
  request<SessionInfo>('POST', `/sessions/${sessionId}/dataset`, { dataset_id })

export const inspectSession = (id: string) =>
  request<InspectionResult>('GET', `/sessions/${id}/inspect`)

// ── Guided upload ─────────────────────────────────────────────────────────────
// What the guide makes of the ORIGINAL file given the answers so far. Read-only,
// so the wizard can call it after every answer. `mapping` is only sent once the
// person has chosen columns themselves: then it is judged, never replaced.
export const previewGuidedReading = (
  id: string, decisions: Record<string, unknown>, mapping?: Record<string, string | null> | null,
) => {
  const q = new URLSearchParams({ decisions: JSON.stringify(decisions) })
  if (mapping) q.set('mapping', JSON.stringify(mapping))
  return request<{ report: import('./types').GuidanceReport; applied: import('./types').GuidedRecord | null }>(
    'GET', `/sessions/${id}/guided-reading?${q.toString()}`)
}

// Applies the fixes into a NEW dataset (the original is never modified) and
// re-attaches the session to it. `revert` goes back to the original file.
export const applyGuidedReading = (
  id: string,
  body: { decisions: Record<string, unknown>; mapping?: Record<string, string | null> | null; revert?: boolean },
) =>
  request<{ report: import('./types').GuidanceReport; applied: import('./types').GuidedRecord | null; dataset_id: string }>(
    'POST', `/sessions/${id}/configure/guided-reading`, body)

export const getQuality     = (id: string) => request<QualityReport>('GET', `/sessions/${id}/quality`)
export const getRunWarnings = (id: string) => request<RunWarnings>('GET', `/sessions/${id}/warnings`)
export const getDataHealth  = (id: string, refresh = false) =>
  request<DataHealthReport>('GET', `/sessions/${id}/health${refresh ? '?refresh=true' : ''}`)

// ── Compat helpers (used by data/page) ───────────────────────────────────────
export const uploadFile = (_sessionId: string, fd: FormData) => uploadDataset(fd)
export const getProfile = (id: string) => inspectSession(id).then(r => r.profile)
export const getColumns = (id: string) => inspectSession(id).then(r => r.column_options)

// ── Configuration ─────────────────────────────────────────────────────────────
export const chooseColumns = (id: string, body: ChooseColumnsBody) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/configure/columns`, body)

export const chooseColumnsCanonical = (id: string, body: CanonicalColumnsBody) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/configure/columns`, body)

export const setFeatures = (id: string, body: Record<string, unknown>) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/configure/features`, body)

// ── Pre-training data gate ────────────────────────────────────────────────────
// What is wrong with this file and what the user may do about it. Evaluated
// against the CONFIRMED mapping, so this is the same verdict `POST /train`
// enforces — asking here and being refused there would be the worst of both.
export const getDataGate = (id: string, opts?: { silent?: boolean }) =>
  request<import('./types').DataGate>('GET', `/sessions/${id}/data-gate`, undefined, opts)

// {issue_type: option_code}. Validated against the live gate, so a stale choice
// for a finding this file no longer has is rejected rather than stored.
export const setRemediations = (id: string, remediations: Record<string, string>) =>
  request<{ remediations: Record<string, string> }>(
    'POST', `/sessions/${id}/configure/remediations`, { remediations },
  )

export const setModels = (
  id: string,
  selected_models: string[],
  hyperparameters?: Record<string, Record<string, unknown>>,
) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/configure/models`, {
    mode: 'selected',
    selected_models,
    hyperparameters: hyperparameters ?? {},
    auto_select_best: true,
    selection_metric: 'wape',
  })

export const setValidationConfig = (id: string, body: Record<string, unknown>) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/configure/validation`, body)

export const setForecastConfig = (id: string, body: Record<string, unknown>) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/config/forecast`, body)

export const setBusinessConfig = (id: string, body: Record<string, unknown>) =>
  request<{ ok: boolean }>('POST', `/sessions/${id}/config/business`, body)

export const getConfigSchema = (id: string) =>
  request<ConfigSchema>('GET', `/sessions/${id}/config-schema`)

export const getColumnsConfig     = (id: string) => request<Record<string, unknown>>('GET', `/sessions/${id}/configure/columns`)
export const getFeaturesConfig    = (id: string) => request<Record<string, unknown>>('GET', `/sessions/${id}/configure/features`)
export const getSavedModelsConfig = (id: string) => request<Record<string, unknown>>('GET', `/sessions/${id}/configure/models`)
// ── Training ──────────────────────────────────────────────────────────────────
// A training launch fans out into a granularity family (daily/weekly/monthly),
// one session + job per grain. `sessions` is finest-first; `sessions[0]` is the
// base (finest) grain and its `job_id` equals `base_job_id`. May be absent/empty
// for family-less responses, in which case the caller polls just `job_id`.
export interface TrainingFamilyMember {
  session_id:  string
  granularity: string
  job_id:      string
}
export interface TrainingFamily {
  family_id:   string
  base_job_id: string
  sessions:    TrainingFamilyMember[]
}

// Launch preferences from the Quick Start wizard: horizon in calendar days and
// the planning grain ('auto' = backend fans out into every viable grain).
export interface TrainLaunchOptions {
  user_horizon_days?: number
  user_granularity?: 'auto' | 'daily' | 'weekly' | 'monthly'
  /** The user's words for each granularity, used to name the sibling runs. */
  granularity_labels?: Partial<Record<'daily' | 'weekly' | 'monthly', string>>
}

export const startTraining = (id: string, opts?: TrainLaunchOptions) =>
  request<{ job_id: string; status: string; family?: TrainingFamily }>('POST', `/sessions/${id}/train`, opts)
// Re-queues a FAILED session as it was (same configuration and dataset); it
// does not re-plan the granularity family the way /train does.
export const retryTraining = (id: string) =>
  request<{ job_id: string; session_id: string; status: string }>('POST', `/sessions/${id}/retry`)

// One-click demo: seeds dataset + configs + stock and queues training
export const startDemoQuickstart = (opts?: TrainLaunchOptions & { name?: string }) =>
  request<{ session_id: string; job_id: string; dataset_id: string; stock_seeded: string[]; family?: TrainingFamily }>(
    'POST', '/demo/quickstart', opts,
  )

export const getJob = (job_id: string) =>
  request<JobResponse>('GET', `/jobs/${job_id}`)

// One training launch that is queued or running right now (a family of
// planning-period sessions). `percent` already averages every member.
export interface ActiveTrainingFamily {
  family_id:       string
  base_session_id: string
  base_job_id:     string
  name:            string
  status:          'QUEUED' | 'RUNNING'
  percent:         number
  step:            string | null
  message:         string | null
  members:         { job_id: string; session_id: string; granularity: string | null; status: string }[]
}

export const getActiveTraining = () =>
  request<{ families: ActiveTrainingFamily[] }>('GET', '/jobs/active')

export const getJobLogs = (job_id: string) =>
  request<{ job_id: string; lines: string[]; total: number }>('GET', `/jobs/${job_id}/logs`)

// ── Forecast vs. what actually sold ───────────────────────────────────────────
export interface RealizedPoint { date: string; forecast: number; actual: number }
export interface RealizedMetrics {
  n_points:       number
  wape:           number | null
  mape:           number | null
  /** (forecast - actual) / actual: positive = the forecast ran HIGH. */
  bias:           number | null
  total_forecast: number
  total_actual:   number
}
export interface RealizedVerdict {
  level:     'no_data' | 'too_little' | 'good' | 'fair' | 'poor'
  direction: 'over' | 'under' | 'balanced'
  wape:      number | null
  bias:      number | null
  n_points:  number
}
export type OverlapRelation =
  'covers' | 'partial' | 'ends_before_forecast' | 'starts_after_forecast' | 'unknown'
export interface OverlapReading {
  relation:     OverlapRelation
  overlap_from: string | null
  overlap_to:   string | null
  gap_days:     number | null
  compared_periods?: number
  forecast_periods?: number
}
export interface ComparisonCandidate {
  dataset_id: string
  name: string
  filename: string | null
  uploaded_at: string
  is_training_dataset: boolean
  uploaded_after_session: boolean
  first_date: string | null
  last_date: string | null
  /** why no range is known: columns_missing | no_rows | unreadable | not_probed */
  range_error: string | null
  overlap: OverlapReading | null
}
export interface ForecastVsActual {
  session_id:    string
  target_freq:   string | null
  forecast_from: string | null
  forecast_to:   string | null
  forecast_periods?: number
  candidates:    ComparisonCandidate[]
  is_backtest?:  boolean
  backtest_source_dataset_id?: string | null
  backtest_holdout_periods?:  number | null
  status:        'ok' | 'no_later_upload' | 'no_overlap' | 'no_matching_series' | 'columns_missing'
               | 'no_rows' | 'unreadable' | 'dataset_not_found' | 'no_forecast'
  source:        { dataset_id: string; name: string; uploaded_at: string; first_date: string | null; last_date: string | null; is_training_dataset?: boolean } | null
  overlap:       OverlapReading | null
  n_skus_total?: number
  result: null | {
    aggregate: RealizedMetrics & { n_skus: number; series: RealizedPoint[]; verdict: RealizedVerdict }
    skus:      (RealizedMetrics & { sku: string; points: RealizedPoint[] })[]
    skipped_points: number
  }
}

export const getForecastVsActual = (sessionId: string, datasetId?: string) =>
  request<ForecastVsActual>(
    'GET',
    `/sessions/${sessionId}/forecast-vs-actual${datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : ''}`,
  )

/** The latest automatic reading of how a session's forecast is doing against
 *  sales uploaded after it was made (null until a file reaches its window). */
export interface AccuracyTracking {
  session_id:      string
  dataset_id:      string | null
  status:          'degraded' | 'stable' | 'too_little' | 'no_baseline'
  baseline_wape:   number | null
  realised_wape:   number | null
  degradation_pct: number | null
  bias:            number | null
  threshold_pct:   number | null
  n_points:        number
  n_skus:          number
  compared_from:   string | null
  compared_to:     string | null
  alerted_at:      string | null
  computed_at:     string
}

export const getAccuracyTracking = (sessionId: string) =>
  request<AccuracyTracking | null>('GET', `/sessions/${sessionId}/accuracy-tracking`)

export interface RunDurationSummary {
  runs: number; median_seconds: number; p95_seconds: number; max_seconds: number
}
export interface RunDurations {
  window_runs: number; limit: number
  completed_runs: number; failed_runs: number; untimed_runs: number
  overall: RunDurationSummary | null
  by_size: Array<RunDurationSummary & { min_series: number; max_series: number | null }>
  by_granularity: Array<RunDurationSummary & { granularity: string }>
}

export const getRunDurations = (limit?: number) =>
  request<RunDurations>('GET', `/training/run-durations${limit ? `?limit=${limit}` : ''}`)

/** Train a back-test: the same setup on a copy of the data without its last
 *  periods. The new run's forecast then covers the periods that were held out. */
export const startBacktest = (sessionId: string, holdoutPeriods: number, name?: string, datasetName?: string) =>
  request<{
    session_id: string; dataset_id: string; compare_dataset_id: string
    cutoff: string; last_date: string; grain: string; holdout_periods: number
  }>('POST', `/sessions/${sessionId}/backtest`, { holdout_periods: holdoutPeriods, name, dataset_name: datasetName })

// ── Results ───────────────────────────────────────────────────────────────────
export const getMetrics = (id: string) =>
  request<MetricsResponse>('GET', `/sessions/${id}/metrics`)

export const getInventory = (id: string) =>
  request<InventoryResponse>('GET', `/sessions/${id}/inventory`)

/**
 * The whole stored training result in one call.
 *
 * `/metrics` and `/inventory` are slices of exactly this payload, so a screen
 * that needs a third slice (the policy backtest, the demand-risk bands) is
 * better off asking once than asking three times and downloading the metric
 * rows twice.
 */
export const getTrainingResults = (id: string) =>
  request<TrainingResults>('GET', `/sessions/${id}/results`)

// ── AI Analyst ────────────────────────────────────────────────────────────────
export const analystQuery = (
  sessionId: string,
  question: string,
  sku?: string,
  history?: { role: 'user' | 'assistant'; content: string }[],
) =>
  request<{ question: string; answer: string; sku: string | null; source: string; retrieved_count: number }>(
    'POST', `/sessions/${sessionId}/analyst/query`, { question, sku, history },
  )


// ── File drops: SFTP / S3 directories that feed a dataset (backend/file_drop/) ──
export type FileDropKind = 'sftp' | 's3' | 'url'
export interface FileDropSource {
  id: string; name: string; kind: FileDropKind
  config: Record<string, string | number | null>
  has_secret: boolean
  host_key_fingerprint: string | null; host_key_pinned_at: string | null
  target_dataset_id: string | null; file_pattern: string
  target_kind: FileDropTarget; sync_profile_id: string | null
  file_mode: 'snapshot' | 'partial'; expected_minutes: number
  interval_minutes: number; min_age_seconds: number; enabled: boolean
  status: 'new' | 'ok' | 'error' | 'blocked'
  last_checked_at: string | null; last_ok_at: string | null
  last_error_code: string | null; last_error_params: Record<string, unknown> | null
}
export interface FileDropFile {
  id: string; source_id: string; source_name: string; remote_name: string
  size_bytes: number; status: 'applying' | 'applied' | 'held' | 'rejected' | 'failed'
  reason_code: string | null; reason_params: Record<string, unknown> | null
  rows: number | null; moved: boolean; seen_at: string; decided_at: string | null
}
export interface FileDropInput {
  name: string; kind: FileDropKind
  config: Record<string, string | number>
  secrets: Record<string, string>
  target_dataset_id?: string | null; file_pattern?: string; interval_minutes?: number
  target_kind?: FileDropTarget; file_mode?: 'snapshot' | 'partial'; expected_minutes?: number
}
export type FileDropTarget = 'dataset' | 'stock'
/** What StockAI understood of a stock file (backend/inventory_sync/filesync.py analyze). */
export interface StockFileAnalysis {
  format: string | null; encoding: string | null; delimiter: string | null; sheet: string | null
  header_line: number | null; preamble_lines: number; headerless: boolean; container: string | null
  skipped: Record<string, number>; columns: string[]; rows: number
  mapping: Record<string, { column: string; confidence: number; label: 'high' | 'medium' | 'low'; reasons: string[] }>
  missing_required: string[]; decimal: 'dot' | 'comma' | 'ambiguous'; decimal_evidence: boolean
  dash_as_zero: boolean; warehouses: string[]; warehouse_count: number
  duplicates: number; negatives: number; preview: Record<string, unknown>[]
  issues: { code: string; severity: 'blocker' | 'confirm' | 'hold' | 'warning'; params: Record<string, string | number> }[]
}
/** A person's confirmation of what a held stock file means. */
export interface StockFileConfirm {
  mapping?: Record<string, string | null>; decimal?: 'dot' | 'comma'; dash_as_zero?: boolean
  default_warehouse?: string; allow_new_warehouses?: boolean
}
export type SyncOverviewState = 'none' | 'waiting' | 'fresh' | 'attention' | 'blocked'
export interface SyncAttention {
  kind: 'held_file' | 'sync_blocked' | 'source_error' | 'stale' | 'rows_rejected'
  severity: 'critical' | 'action' | 'warning' | 'info'
  code?: string | null; params?: Record<string, unknown> | null
  name?: string; source_id?: string | null; source_name?: string
  profile_id?: string; file_id?: string; file_name?: string; origin?: 'database' | 'file_drop' | 'push'
  data_as_of?: string | null; count?: number; codes?: string[]; run_id?: string; at?: string | null
}
export interface SyncOverviewSource {
  id: string; name: string; origin: 'database' | 'file_drop' | 'push'
  origin_name: string | null; source_id: string | null
  state: string; health: string | null; enabled: boolean; data_as_of: string | null; running: boolean
  expected_minutes: number | null
  last_run: { id: string; status: string; at: string; rows_read: number; created: number; updated: number
              unchanged: number; rejected: number; error_code: string | null; brake_overridden: boolean } | null
  files_7d: Record<string, number> | null
}
export interface SyncOverview {
  state: SyncOverviewState; attention: SyncAttention[]; sources: SyncOverviewSource[]
  data_as_of: string | null; generated_at?: string
}
export const getSyncOverview = (opts?: RequestOpts) =>
  request<SyncOverview>('GET', '/inventory-sync/overview', undefined, opts)
export interface FileDropTest {
  ok: boolean; files_seen: number; files_matching: number; sample: string[]; kind: FileDropKind
  host_key: { fingerprint: string; newly_pinned: boolean } | null
  least_privilege: string[]
}
export interface FileDropCheck {
  seen: number; waiting: number; applied: number; held: number; rejected: number
  failed: number; already_known: number; move_failed: number; error: string | null
}
export const listFileDropSources = (opts?: RequestOpts) =>
  request<FileDropSource[]>('GET', '/file-drop/sources', undefined, opts)
export const createFileDropSource = (body: FileDropInput) =>
  request<FileDropSource>('POST', '/file-drop/sources', body)
export const updateFileDropSource = (id: string, body: Partial<FileDropInput> & { enabled?: boolean }) =>
  request<FileDropSource>('PATCH', `/file-drop/sources/${id}`, body)
export const deleteFileDropSource = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/file-drop/sources/${id}`)
export const testFileDropSource = (id: string) =>
  request<FileDropTest>('POST', `/file-drop/sources/${id}/test`, {})
export const acceptFileDropHostKey = (id: string, fingerprint: string) =>
  request<FileDropSource>('POST', `/file-drop/sources/${id}/host-key`, { fingerprint })
export const checkFileDropSource = (id: string) =>
  request<FileDropCheck>('POST', `/file-drop/sources/${id}/check`, {})
export const listFileDropFiles = (limit = 50, opts?: RequestOpts) =>
  request<FileDropFile[]>('GET', `/file-drop/files?limit=${limit}`, undefined, opts)
export const decideFileDropFile = (id: string, action: 'apply' | 'reject', confirm?: StockFileConfirm) =>
  request<{ status: string; reason_code?: string | null; reason_params?: Record<string, unknown> }>('POST', `/file-drop/files/${id}/decision`, { action, ...(confirm || {}) })

// ── Data Sources ──────────────────────────────────────────────────────────────
export const listDataSources = (skip = 0, limit = 50) =>
  request<{ items: DataSource[]; total: number }>('GET', `/data-sources?skip=${skip}&limit=${limit}`)

export const getDataSource = (id: string) =>
  request<DataSource>('GET', `/data-sources/${id}`)

export const createFileSource = (fd: FormData) =>
  request<DataSource>('POST', '/data-sources/file', fd)

/** Connection fields shared by create and edit. Every field is optional on an
 *  edit (omitted = keep the stored value; the password is required again only
 *  when engine, host or port change). */
export interface SqlConnectionBody {
  host?: string; port?: number; database?: string
  username?: string; password?: string; engine?: SqlEngine
  ssl_mode?: SqlSslMode; ssl_ca?: string
  connect_timeout_s?: number; statement_timeout_s?: number
  connection_string?: string
  /** MongoDB only. */
  auth_source?: string
}

export const createSqlSource = (body: SqlConnectionBody & { name: string; description?: string }) =>
  request<DataSource>('POST', '/data-sources/sql', body)

export const parseConnectionString = (connection_string: string) =>
  // Shown inline next to the field it is about, so no toast as well.
  request<ParsedConnectionString>('POST', '/data-sources/sql/parse', { connection_string }, { silent: true })

export const replaceFileSource = (id: string, fd: FormData) =>
  request<DataSource>('POST', `/data-sources/${id}/file`, fd)

/** One way the sales assistant found to read this database's sales. */
export interface SalesProposal {
  kind: 'table' | 'invoice_lines' | 'ledger'
  sql: string
  score: number
  /** role:column pairs it read (date:fecha, sku:codigo, qty:unidades, store:...). */
  reasons: string[]
  tables: string[]
  /** Set when the proposal must not be used without the person's say-so: a
   *  kardex whose only exits are dispatches (`ledger_dispatch:<col>=<types>`). */
  needs_confirmation: 'dispatches_as_demand' | null
}
/** Where this database keeps its sales, and the query that imports them. Reads only. */
export const suggestSalesQueries = (id: string) =>
  request<{ proposals: SalesProposal[]; tables_read: number; tables_total: number }>(
    'GET', `/data-sources/${id}/sales-suggest`)

/** What adding rows did: new date+product rows added, covered days replaced or removed, repeated lines summed. */
export interface SalesAppendStats {
  previous_rows: number; incoming_rows: number; added: number; replaced: number
  /** Stored days swept out of the incoming range because the file has no row for them. */
  removed: number
  /** Repeated lines of one day and product folded into another (summed). */
  aggregated: number
  skipped_unreadable_date: number; total_rows: number; products_new: number
}
/** Add the file's sales to this source instead of replacing it (see `SalesAppendStats`). */
export const appendFileSource = (id: string, fd: FormData) =>
  request<DataSource & { append: SalesAppendStats }>('POST', `/data-sources/${id}/append`, fd)

export const updateSqlConfig = (id: string, body: SqlConnectionBody & { clear_ssl_ca?: boolean }) =>
  request<DataSource>('PATCH', `/data-sources/${id}/sql-config`, body)

export const testSqlConnection = (id: string) =>
  request<ConnectionProbe>('POST', `/data-sources/${id}/test-connection`)

export const executeSqlQuery = (id: string, sql: string, limit = 500, offset = 0) =>
  request<SqlQueryResult>('POST', `/data-sources/${id}/execute-query`, { sql, limit, offset })

export const getSqlSchema = (id: string, refresh = false) =>
  request<SchemaTables>('GET', `/data-sources/${id}/schema${refresh ? '?refresh=true' : ''}`, undefined, { silent: true })

export const getSqlTableColumns = (id: string, schema: string | null, table: string) =>
  request<SchemaColumns>('GET',
    `/data-sources/${id}/schema/columns?table=${encodeURIComponent(table)}&schema=${encodeURIComponent(schema ?? '')}`,
    undefined, { silent: true })

export const saveSqlQuery = (id: string, sql: string) =>
  request<DataSource>('PATCH', `/data-sources/${id}/query`, { sql })

export const materializeSqlSource = (id: string, body: { sql?: string; name?: string }) =>
  request<DataSource>('POST', `/data-sources/${id}/materialize`, body)

// ── Sales kept in step with the database (backend/sales_sync/) ────────────────
export interface SalesSync {
  id: string
  source_id: string
  dataset_id: string
  date_column: string
  interval_minutes: number
  window_days: number
  reforecast_on_change: boolean
  enabled: boolean
  status: 'ok' | 'error' | 'blocked'
  /** Where the window is cut: by the database, here (text dates), or here
   *  because the database refused the dated query. */
  date_filter: 'database' | 'local' | 'unsupported'
  latest_date: string | null
  last_run_at: string | null
  last_ok_at: string | null
  last_changed_at: string | null
  last_error_code: string | null
  last_error_params: Record<string, unknown> | null
  last_stats: Record<string, unknown> | null
  next_run_at: string | null
  running: boolean
}
export interface SalesSyncRun {
  error: string | null
  changed?: boolean
  window_rows_before?: number
  window_rows_after?: number
  latest_date?: string | null
  reforecast?: { woken: number; created: string | null }
}
export const getSalesSync = (sourceId: string) =>
  request<SalesSync | null>('GET', `/data-sources/${sourceId}/sales-sync`)
export const createSalesSync = (sourceId: string, body: {
  date_column?: string; interval_minutes?: number; window_days?: number
  reforecast_on_change?: boolean; name?: string
}) => request<SalesSync>('POST', `/data-sources/${sourceId}/sales-sync`, body)
export const updateSalesSync = (sourceId: string, body: Partial<Pick<SalesSync,
  'date_column' | 'interval_minutes' | 'window_days' | 'reforecast_on_change' | 'enabled'>>) =>
  request<SalesSync>('PATCH', `/data-sources/${sourceId}/sales-sync`, body)
export const deleteSalesSync = (sourceId: string) =>
  request<{ deleted: boolean; dataset_id: string }>('DELETE', `/data-sources/${sourceId}/sales-sync`)
export const runSalesSync = (sourceId: string) =>
  request<{ run: SalesSyncRun; sync: SalesSync }>('POST', `/data-sources/${sourceId}/sales-sync/run`)

export const exportSqlQueryXlsx = (id: string, sql: string, filename: string) =>
  downloadBlobPost(`/data-sources/${id}/export-query`, { sql, format: 'xlsx' }, filename)

export const exportSqlQueryCsv = (id: string, sql: string, filename: string) =>
  downloadBlobPost(`/data-sources/${id}/export-query`, { sql, format: 'csv' }, filename)

export const getDataSourcePreview = (id: string, rows = 100, sheet?: string) =>
  request<DataPreview>('GET', `/data-sources/${id}/preview?rows=${rows}${sheet ? `&sheet=${encodeURIComponent(sheet)}` : ''}`)

export const getEditableTable = (id: string) =>
  request<EditableTable>('GET', `/data-sources/${id}/edit-table`)

export const saveDatasetAsNew = (id: string, body: {
  name?: string; columns: string[]; rows: Record<string, unknown>[]
}) => request<DataSource>('POST', `/data-sources/${id}/save-as-new`, body)

export const renameDataSource = (id: string, name: string, description?: string) =>
  request<DataSource>('PATCH', `/data-sources/${id}`, { name, description })

export const deleteDataSource = (id: string) =>
  request<{ deleted: string }>('DELETE', `/data-sources/${id}`)

// ── AI Analyst Persistent Chats ───────────────────────────────────────────────
export const listChats   = (search?: string) =>
  request<Chat[]>('GET', `/analyst/chats${search ? `?search=${encodeURIComponent(search)}` : ''}`)

export const createChat  = (body: { session_id?: string; title?: string; data_sources?: string[] } = {}) =>
  request<Chat>('POST', '/analyst/chats', body)

export const updateChat  = (chatId: string, body: Partial<Pick<Chat, 'title' | 'is_favorite' | 'session_id' | 'data_sources'>>) =>
  request<Chat>('PATCH', `/analyst/chats/${chatId}`, body)

export const deleteChat  = (chatId: string) =>
  request<{ deleted: boolean }>('DELETE', `/analyst/chats/${chatId}`)

export const getChatMessages = (chatId: string, limit = 30, before?: string) =>
  request<MessagesPage>('GET', `/analyst/chats/${chatId}/messages?limit=${limit}${before ? `&before=${before}` : ''}`)

/** Star or unstar one of the signed-in user's own messages. */
export const starChatMessage = (messageId: string, starred: boolean) =>
  request<ChatMessage>('PATCH', `/analyst/messages/${messageId}/star`, { starred })

/** The messages the signed-in user starred, newest star first. */
export const listFavoriteMessages = () =>
  request<FavoriteMessage[]>('GET', '/analyst/favorites')

/**
 * Ask the assistant. `language` is the UI language the answer is written in;
 * the backend answers from the account's live data (backend/assistant/).
 */
export const sendChatMessage = (
  chatId: string,
  question: string,
  language: import('@/i18n/translations').Lang,
  sku?: string | null,
) =>
  request<{
    user_message: ChatMessage
    ai_message: ChatMessage
    /** Why the answer is the rule-based one, when it is. `provider_error` is
     *  set when the company's OWN AI provider failed (code + provider). */
    assistant?: {
      source: 'assistant' | 'rules'
      reason: string | null
      provider_error?: { provider: string | null; code: AiProviderErrorCode; params?: Record<string, unknown> } | null
    }
  }>(
    'POST', `/analyst/chats/${chatId}/messages`,
    { question, language, sku },
  )

/** First name, today's counts and suggested questions built from the
 *  account's own top risks (codes + params, rendered via `analyst.suggest.*`). */
export const getAssistantWelcome = () =>
  request<import('./types').AssistantWelcome>('GET', '/analyst/welcome')

export const getDataSourceTypes = () =>
  request<ChatSourceType[]>('GET', '/analyst/data-source-types')

// ── User Profile ─────────────────────────────────────────────────────────────
export const getMe = () =>
  request<MeUser>('GET', '/users/me')

export const updateMe = (body: { full_name?: string; whatsapp_number?: string }) =>
  request<Record<string, unknown>>('PATCH', '/users/me', body)

export const requestPasswordChange = (new_password: string) =>
  request<{
    message: string
    /** False when no mail transport accepted the code: the screen must say so. */
    email_sent: boolean
    /** Stable code for WHY it failed (`not_configured` / `transport_error`). */
    email_error: string | null
    /** The code's real lifetime (OTP_EXPIRE_MINUTES on the server). */
    expires_in_minutes: number
  }>('POST', '/users/me/change-password/request', { new_password })

export const confirmPasswordChange = (code: string, new_password: string) =>
  request<{ message: string }>('POST', '/users/me/change-password/confirm', { code, new_password })

// Start linking a WhatsApp number: stores it unverified and issues a 6-digit
// code. The backend delivers it over WhatsApp when Twilio is configured;
// otherwise (non-production only) it returns the code as `debug_code` so the
// in-app "type the code" flow works without a live round-trip. Re-calling acts
// as "resend" and is rate-limited (429 `whatsapp_code_resend_cooldown` with a
// `retry_after` param).
export const linkWhatsappNumber = (whatsapp_number: string) =>
  request<{ sent: boolean; debug_code?: string }>(
    'POST', '/users/me/whatsapp/link', { whatsapp_number },
  )

// Confirm the 6-digit code and mark the number verified.
export const confirmWhatsappNumber = (code: string) =>
  request<{ verified: boolean }>('POST', '/users/me/whatsapp/confirm', { code })

// ── Admin User Management ─────────────────────────────────────────────────────
export interface AdminUser {
  id: string
  email: string
  full_name: string | null
  role: string
  status: string
  email_verified: boolean
  created_at: string
  last_login_at: string | null
  tenant_id: string
  /** Warehouse ids the person is limited to. null = every warehouse. */
  warehouse_scope?: string[] | null
  /** Custom role (backend/auth/permissions.py). null = none: the built-in role alone decides. */
  custom_role_id?: string | null
}

export const listAdminUsers = (params?: {
  search?: string; status?: string; role?: string; limit?: number; offset?: number
}) => {
  const q = new URLSearchParams()
  if (params?.search) q.set('search', params.search)
  if (params?.status) q.set('status', params.status)
  if (params?.role)   q.set('role',   params.role)
  if (params?.limit  !== undefined) q.set('limit',  String(params.limit))
  if (params?.offset !== undefined) q.set('offset', String(params.offset))
  const qs = q.toString()
  return request<{ items: AdminUser[]; total: number }>('GET', `/users${qs ? `?${qs}` : ''}`)
}

export const createAdminUser = (body: { email: string; role: string; full_name?: string }) =>
  request<{
    user: AdminUser
    /** False when no mail transport accepted the invitation. */
    email_sent: boolean
    /** Stable code for WHY it failed (`not_configured` / `transport_error`). */
    email_error: string | null
  }>('POST', '/users', body)

export const updateAdminUser = (id: string, body: { full_name?: string; role?: string; email?: string }) =>
  request<AdminUser>('PATCH', `/users/${id}`, body)

export const deleteAdminUser = (id: string) =>
  request<{ deleted: string }>('DELETE', `/users/${id}`)

export const setUserStatus = (id: string, status: string) =>
  request<AdminUser>('PATCH', `/users/${id}/status`, { status })

/** Limit a person to some warehouses (ids), or lift the limit with null. */
export const setUserWarehouseScope = (id: string, warehouseIds: string[] | null) =>
  request<AdminUser>('PUT', `/users/${id}/warehouse-scope`, { warehouse_ids: warehouseIds })

// ── Enterprise single sign-on (OpenID Connect, one provider per tenant) ───────
// Off unless the instance operator enabled it; `enabled` is then false.
export interface SsoConfig {
  issuer: string
  client_id: string
  has_client_secret: boolean
  allowed_domains: string[]
  default_role: 'analyst' | 'viewer'
  enforce_sso: boolean
  groups_claim: string | null
  group_roles: Record<string, 'analyst' | 'viewer'>
  enabled: boolean
  updated_at: string | null
}

export const getSsoAvailability = () =>
  request<{ enabled: boolean }>('GET', '/auth/sso/availability', undefined, { silent: true })

/** Does this work e-mail sign in through a company provider? `protocol` is
 *  present only for a SAML tenant; absent means OpenID Connect. */
export const ssoDiscover = (email: string) =>
  request<{ available: boolean; enforced: boolean; protocol?: 'saml' }>(
    'POST', '/auth/sso/discover', { email }, { silent: true })

/** Where the browser goes to start a company sign-in: a navigation, not a
 *  fetch, because the provider's page has to take over the window. */
export const ssoStartUrl = (email: string) =>
  `/api/v1/auth/sso/start?email=${encodeURIComponent(email)}`

/** Same, for a SAML tenant (backend/auth/saml/). */
export const samlStartUrl = (email: string) =>
  `/api/v1/auth/saml/start?email=${encodeURIComponent(email)}`

export const getSsoConfig = () =>
  request<{
    instance_enabled: boolean
    secret_storage: boolean
    redirect_uri: string
    config: SsoConfig | null
  }>('GET', '/auth/sso/config')

export const saveSsoConfig = (body: {
  issuer: string
  client_id: string
  client_secret?: string | null
  allowed_domains: string[]
  default_role: 'analyst' | 'viewer'
  enforce_sso: boolean
  groups_claim: string | null
  group_roles: Record<string, 'analyst' | 'viewer'>
  enabled: boolean
}) => request<{ config: SsoConfig }>('PUT', '/auth/sso/config', body)

export const deleteSsoConfig = () =>
  request<{ removed: boolean }>('DELETE', '/auth/sso/config')

// ── Enterprise single sign-on over SAML 2.0 (configuration is served by the
// Python API; sign-in endpoints in the same service) ─────────────────────────────────
export interface SamlCertificate {
  fingerprint_sha256: string | null
  not_after: string | null
  expired: boolean | null
}
export interface SamlConfig {
  idp_entity_id: string
  sso_url: string
  certificates: SamlCertificate[]
  allowed_domains: string[]
  default_role: 'analyst' | 'viewer'
  enforce_sso: boolean
  email_attribute: string | null
  groups_attribute: string | null
  group_roles: Record<string, 'analyst' | 'viewer'>
  enabled: boolean
  /** An administrator has signed in through THIS provider (enforcement needs it). */
  admin_signed_in: boolean
  updated_at: string | null
}

export const getSamlConfig = () =>
  request<{
    instance_enabled: boolean
    sp: { entity_id: string; acs_url: string }
    config: SamlConfig | null
  }>('GET', '/auth/saml/config')

export const saveSamlConfig = (body: {
  /** Either the pasted metadata XML, or the three explicit fields; both absent keeps the stored provider. */
  metadata_xml?: string | null
  idp_entity_id?: string | null
  sso_url?: string | null
  certificates?: string[] | null
  allowed_domains: string[]
  default_role: 'analyst' | 'viewer'
  enforce_sso: boolean
  email_attribute: string | null
  groups_attribute: string | null
  group_roles: Record<string, 'analyst' | 'viewer'>
  enabled: boolean
}) => request<{ config: SamlConfig }>('PUT', '/auth/saml/config', body)

export const deleteSamlConfig = () =>
  request<{ removed: boolean }>('DELETE', '/auth/saml/config')

export const downloadSamlSpMetadata = () =>
  downloadBlob('/auth/saml/sp-metadata', 'stockai-saml-sp-metadata.xml')

// ── SCIM provisioning (admin side; the protocol itself is for the IdP) ──────
export interface ScimTokenInfo {
  id: string
  hint: string
  manage_admins: boolean
  created_at: string | null
  created_by: string | null
  last_used_at: string | null
}

export interface ScimEvent {
  id: string
  created_at: string | null
  operation: string
  resource_type: string
  resource_id: string | null
  email: string | null
  outcome: 'success' | 'error'
  http_status: number
  error_code: string | null
  changes: Record<string, unknown>
}

export interface ScimStatus {
  sso_configured: boolean
  sso_ready: boolean
  base_url: string
  token: ScimTokenInfo | null
  last_used_at: string | null
  last_change_at: string | null
  events: ScimEvent[]
}

export const getScimStatus = () => request<ScimStatus>('GET', '/auth/sso/scim')

/** Mints (or rotates) the token. The raw `token` is returned this once only. */
export const mintScimToken = (manage_admins: boolean) =>
  request<{ token: string; token_info: ScimTokenInfo; rotated: boolean; base_url: string }>(
    'POST', '/auth/sso/scim/token', { manage_admins })

export const updateScimToken = (manage_admins: boolean) =>
  request<{ token_info: ScimTokenInfo }>('PATCH', '/auth/sso/scim/token', { manage_admins })

export const revokeScimToken = () =>
  request<{ revoked: boolean }>('DELETE', '/auth/sso/scim/token')

// ── IP allowlist (admin; served by the Python API) ────────────
export interface IpAllowlistEntry {
  id: string
  cidr: string
  label: string
  created_by: string | null
  created_at: string | null
}

export interface IpAllowlistState {
  enabled: boolean
  entries: IpAllowlistEntry[]
  /** The address the server sees for this request, null when unreadable. */
  your_ip: string | null
  /** Whether the entries cover `your_ip`: what the lockout guard decides. */
  your_ip_covered: boolean
  max_entries: number
}

export const getIpAllowlist = () => request<IpAllowlistState>('GET', '/ip-allowlist')

export const addIpAllowlistEntry = (cidr: string, label: string) =>
  request<IpAllowlistState>('POST', '/ip-allowlist/entries', { cidr, label })

export const deleteIpAllowlistEntry = (id: string) =>
  request<{ deleted: string }>('DELETE', `/ip-allowlist/entries/${encodeURIComponent(id)}`)

export const setIpAllowlistEnabled = (enabled: boolean) =>
  request<IpAllowlistState>('PUT', '/ip-allowlist/policy', { enabled })
// ── Session and password policy (admin routes) ──────────────────────
export interface SessionPolicySettings {
  max_session_hours: number | null
  idle_timeout_minutes: number | null
  min_password_length: number | null
  require_mixed_case: boolean
  require_symbol: boolean
  password_max_age_days: number | null
  max_concurrent_sessions: number | null
  lockout_threshold: number | null
  lockout_minutes: number | null
}

export interface SessionPolicyLockedUser {
  user_id: string
  email: string
  full_name: string | null
  locked_until: string
  failed_attempts: number
}

export interface SessionPolicyView {
  policy: SessionPolicySettings
  /** True when nothing is enforced: everything behaves as before the feature. */
  is_default: boolean
  updated_at: string | null
  updated_by: string | null
  bounds: Record<string, { min: number; max: number }>
  defaults: {
    access_token_minutes: number
    refresh_token_days: number
    max_sessions_per_person: number
    min_password_length: number
    lockout_minutes: number
  }
  locked_users: SessionPolicyLockedUser[]
}

export const getSessionPolicy = () => request<SessionPolicyView>('GET', '/session-policy')

/** A REPLACEMENT: a field that is null (or false) is "not set". */
export const saveSessionPolicy = (policy: SessionPolicySettings) =>
  request<SessionPolicyView>('PUT', '/session-policy', policy)

export const resetSessionPolicy = () => request<SessionPolicyView>('DELETE', '/session-policy')

export const unlockSessionPolicyUser = (userId: string) =>
  request<{ user_id: string; unlocked: boolean }>(
    'POST', `/session-policy/unlock/${encodeURIComponent(userId)}`)

// ── Accuracy Tracking ─────────────────────────────────────────────────────────
export const getAccuracyReport = (sessionId: string, threshold?: number) =>
  request<import('./types').AccuracyReport>(
    'GET',
    `/sessions/${sessionId}/accuracy${threshold !== undefined ? `?threshold=${threshold}` : ''}`,
  )

export const uploadActuals = (sessionId: string, file: File) => {
  const fd = new FormData()
  fd.append('file', file)
  return request<{ matched_rows: number }>('POST', `/sessions/${sessionId}/reconcile`, fd)
}

// ── API Keys ──────────────────────────────────────────────────────────────────
// The role travels. It always could — the backend has validated it since keys
// existed — but this helper dropped it, so every key minted from the UI silently
// took the default: `viewer`. A read-only key cannot upload the nightly export
// or record a purchase order, which is the entire job an integration has, and
// the screen gave no hint that it had chosen for you.
// The choice is sent as `scope` ('read' | 'write'), the name the public API
// documents; the backend maps it to the role the key acts as.
export const createApiKey = (name: string, scope: import('./types').ApiKeyScope = 'read') =>
  request<{ key: string; name: string; role: string; scope: import('./types').ApiKeyScope }>(
    'POST', '/api-keys', { name, scope })

// A throwaway tenant to build an integration against (backend/sandbox/).
export interface SandboxInfo { id: string; created_at: string | null; expires_at: string | null }
export interface SandboxCreated {
  id: string; api_key: string; environment: 'sandbox'; expires_at: string; seeded: boolean
  login: { email: string; password: string }
}
export const listSandboxes = (opts?: RequestOpts) =>
  request<SandboxInfo[]>('GET', '/sandbox', undefined, opts)
export const createSandbox = () => request<SandboxCreated>('POST', '/sandbox', {})
export const deleteSandbox = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/sandbox/${id}`)

// ── Optional modules (backend/modules/): off unless the company switched them on ──
export type ModuleKey = 'quality' | 'procurement' | 'pricing'
export interface ModuleState { key: ModuleKey; route: string; enabled: boolean }
export const listModules = (opts?: RequestOpts) =>
  request<ModuleState[]>('GET', '/modules', undefined, opts)
export const setModule = (key: ModuleKey, enabled: boolean) =>
  request<ModuleState[]>('PUT', `/modules/${key}`, { enabled })

// ── Procurement module (backend/modules/procurement/) ──
export interface ProcQuoteLine {
  code: string | null; description: string | null; sku: string | null
  sku_name?: string | null
  match_method: string; match_confidence: number; ambiguous?: boolean
  quantity: number | null; unit_price: number; currency?: string | null
  delivery_days: number | null; moq: number | null; valid_until: string | null
  source?: string; confidence?: number
}
export interface ProcParsedQuote {
  kind: 'pdf' | 'excel' | 'csv'
  headers: string[] | null; mapping: Record<string, number> | null; fields: string[]
  header: { currency: string | null; valid_until: string | null; delivery_days: number | null } | null
  lines: ProcQuoteLine[]; skipped: number
  catalogue: { sku: string; name: string | null }[]
  warnings: { code: string; params: Record<string, unknown> }[]
}
export interface ProcQuoteSummary {
  id: string; supplier_name: string; quote_ref: string | null; currency: string | null
  source_filename: string | null; source_kind: string; valid_until: string | null
  shipment_cost: number | null; created_at: string; n_lines: number; n_unmatched: number
}
export interface ProcQuoteInput {
  supplier_name: string; quote_ref?: string | null; currency?: string | null
  source_filename?: string | null; source_kind?: string; valid_until?: string | null
  shipment_cost?: number | null; notes?: string | null
  /** One value per confirmation: a repeated save answers with the first quote. */
  client_token?: string
  lines: {
    code: string | null; description: string | null; sku: string | null
    match_method?: string; match_confidence?: number; quantity: number | null
    unit_price: number; delivery_days: number | null; moq: number | null; valid_until: string | null
  }[]
}
export interface ProcOption {
  quote_line_id: string; quote_id: string; supplier: string; quote_ref: string | null
  currency: string; unit_price: number; unit_price_base: number | null; unconverted: boolean
  quantity: number | null; moq: number | null; delivery_days: number | null
  landed_unit_base: number | null; valid_until: string | null
  on_time_rate: number | null; on_time_measurable: boolean
  fill_rate: number | null; fill_measurable: boolean
  rank: number | null; vs_best_pct: number | null; is_best: boolean
}
export interface ProcComparison {
  base_currency: string; unmatched_lines: number; total_savings_vs_last_paid: number
  skus: {
    sku: string; name: string | null; options: ProcOption[]; ranked_by: 'landed' | 'unit_price' | null
    best_quote_line_id: string | null; last_paid_price: number | null
    best_vs_last_paid_pct: number | null; savings_vs_last_paid: number | null
  }[]
}
export interface ProcPriceGaps {
  months: number; base_currency: string; total_savings: number; n_observations: number
  unconverted_lines: number
  gaps: {
    sku: string; name: string | null; gap_pct: number; savings: number; qty_bought: number
    best: { supplier: string | null; warehouse: string | null; avg_price: number }
    groups: { supplier: string | null; warehouse: string | null; avg_price: number; qty: number; n_receptions: number }[]
  }[]
}
export interface ProcPriceForecast {
  sku: string; name: string | null; base_currency: string; method: string
  n_observations: number; span_days: number; last_price: number
  change_per_30_days: number; change_pct_per_30_days: number | null
  trend: 'up' | 'down' | 'flat'; interval: string
  forecast: { horizon_days: number; price: number; low: number; high: number }[]
  history: { at: string; price: number; supplier: string }[]
}
export interface ProcBriefSku {
  sku: string; name: string | null; own_price: number | null; own_qty: number; own_value: number
  benchmark_price: number | null; benchmark_supplier: string | null; benchmark_source: 'paid' | 'quote' | null
  status: 'above_market' | 'competitive' | 'no_benchmark'; gap_pct: number | null
  target_price: number | null; walk_away_price: number | null; potential_saving: number | null
  trend: { trend: string; change_pct_per_30_days: number | null } | null
}
export interface ProcBrief {
  supplier: string; window_months: number; base_currency: string; walk_away_premium_pct: number; unconverted_lines: number
  volume: { value: number | null; qty: number; n_orders: number; n_skus: number; share_pct: number | null }
  performance: {
    on_time_rate: number | null; on_time_measurable: boolean; fill_rate: number | null
    fill_measurable: boolean; n_receptions: number | null
  } | null
  skus: ProcBriefSku[]
  findings: { code: string; params: Record<string, number | string | null> }[]
  text: string; narrative: string | null; narrative_status: string | null
}
export const procSuppliers = () => request<string[]>('GET', '/procurement/suppliers')
export const procParseQuote = (fd: FormData) =>
  request<ProcParsedQuote>('POST', '/procurement/quotes/parse', fd)
export const procSaveQuote = (body: ProcQuoteInput) =>
  request<{ id: string }>('POST', '/procurement/quotes', body)
export const procListQuotes = () => request<ProcQuoteSummary[]>('GET', '/procurement/quotes')
export const procDeleteQuote = (id: string) =>
  request<{ id: string }>('DELETE', `/procurement/quotes/${encodeURIComponent(id)}`)
export const procComparison = () => request<ProcComparison>('GET', '/procurement/comparison')
export const procPriceGaps = (months: number) =>
  request<ProcPriceGaps>('GET', `/procurement/price-gaps?months=${months}`)
export const procPriceForecast = (sku: string) =>
  request<ProcPriceForecast>('GET', `/procurement/price-forecast?sku=${encodeURIComponent(sku)}`)
export const procBrief = (supplier: string, narrative: boolean, lang: string) =>
  request<ProcBrief>('GET',
    `/procurement/negotiation-brief?supplier=${encodeURIComponent(supplier)}&narrative=${narrative}&lang=${lang}`)
// ── Pricing module (backend/modules/pricing/) ──
export interface PricingSettings {
  min_margin_pct: number; max_step_pct: number; target_coverage_days: number
  competitor_band_pct: number | null; write_sale_price: boolean; stored: boolean
}
export interface PricingEffective {
  elasticity: number | null; ci_low: number | null; ci_high: number | null
  source: 'sku' | 'category' | null; significant: boolean; code: string | null
  category_code?: string | null; n_obs?: number; n_skus?: number
  price_min?: number; price_max?: number; confidence?: number
}
export interface PricingOverview {
  analysis: { session_id: string; dataset_id: string; status: string; computed_at: string;
              meta: { first_date?: string; last_date?: string; n_skus_in_file?: number; n_skus_skipped?: number } } | null
  counts: { skus: number; estimated_own: number; estimated_category: number; significant: number;
            refused: Record<string, number> } | null
  settings: PricingSettings; open_recommendations: number; price_log_entries: number; competitor_skus: number
}
export interface PricingElasticityRow extends PricingEffective {
  sku: string; category_name: string | null; recent_units_per_day: number | null
  recent_price: number | null; price_last: number | null; n_distinct_prices: number | null
}
export interface PricingOutcome { units: number; revenue: number; margin: number | null }
export interface PricingRecResult {
  action: 'raise' | 'lower' | 'promotion' | 'hold'; code: string; recommended_price: number | null
  change_pct?: number; current?: PricingOutcome; expected?: PricingOutcome; delta?: PricingOutcome
  delta_if_elasticity_low?: PricingOutcome; delta_if_elasticity_high?: PricingOutcome
  extrapolated?: boolean; promotion_days?: number | null; horizon_days?: number
  coverage_days_now?: number | null; coverage_days_new?: number | null
  bounds?: { low: number; high: number; low_rule: string; high_rule: string }
}
export interface PricingInputs {
  sku: string; elasticity: PricingEffective; current_price: number | null; price_source: string | null
  unit_cost: number | null; below_cost: boolean; units_per_day: number | null
  baseline_units_per_day: number | null; baseline_source: string | null; baseline_price: number | null
  signal: string | null; dead_capital: boolean; current_stock: number | null; coverage_days: number | null
  category: string | null; display_name: string | null
  competitor: { low: number; high: number; median: number; n: number; newest: string; stale: boolean } | null
}
export interface PricingRecommendation {
  id: string; sku: string; status: string; action: string; current_price: number
  recommended_price: number; created_at: string; decided_at: string | null; sale_price_written: boolean
  payload: { inputs: PricingInputs; result: PricingRecResult }
}
export interface PricingPosition {
  our_price: number; low: number; high: number; median: number; n: number; newest: string; stale: boolean
  where: 'below_all' | 'within' | 'above_all'; gap_vs_low_pct: number; gap_vs_median_pct: number
}
export interface PricingCompetitorRow {
  sku: string; our_price: number | null; position: PricingPosition | null
  low: number; high: number; median: number; n: number; newest: string; stale: boolean
}
export interface PricingCompetitorPrice {
  id: string; sku: string; competitor: string; price: number; observed_on: string; url: string | null; source: string
}
export interface PricingPriceLogEntry {
  id: string; sku: string; price: number; previous_price: number | null; effective_date: string
  source: string; recommendation_id: string | null; note: string | null; created_at: string
}
export interface PricingSkuDetail {
  sku: string; inputs: PricingInputs; recommendation: PricingRecResult; position: PricingPosition | null
  own: { status: string; code?: string | null; elasticity: number | null; ci_low: number | null
         ci_high: number | null; n_obs?: number; price_min?: number; price_max?: number } | null
  competitor_prices: PricingCompetitorPrice[]; price_log: PricingPriceLogEntry[]
}
export interface PricingHistoryRun {
  from: string; to: string; price: number; units: number; days_with_sales: number; promo: boolean
}
export interface PricingSimulation {
  horizon_days: number; change_pct: number; elasticity: number; elasticity_source: string | null
  current: PricingOutcome; expected: PricingOutcome; delta: PricingOutcome
  delta_if_elasticity_low?: PricingOutcome; delta_if_elasticity_high?: PricingOutcome
  coverage_days_now: number | null; coverage_days_new: number | null; warnings: string[]
  inputs: { current_price: number; price_source: string | null; unit_cost: number | null
            units_per_day: number; baseline_source: string | null; signal: string | null; current_stock: number | null }
}
const PRICING = '/pricing'
export const getPricingOverview = (opts?: RequestOpts) =>
  request<PricingOverview>('GET', `${PRICING}/overview`, undefined, opts)
export const putPricingSettings = (body: Partial<PricingSettings> & { clear_competitor_band?: boolean }) =>
  request<PricingSettings>('PUT', `${PRICING}/settings`, body)
export const runPricingAnalysis = (session_id?: string) =>
  request<{ analysis: PricingOverview['analysis']; counts: PricingOverview['counts'] }>(
    'POST', `${PRICING}/analysis/run`, { session_id: session_id ?? null })
export const listPricingElasticity = (search = '', limit = 100, offset = 0) =>
  request<{ total: number; items: PricingElasticityRow[] }>(
    'GET', `${PRICING}/elasticity?search=${encodeURIComponent(search)}&limit=${limit}&offset=${offset}`)
export const getPricingSku = (sku: string) =>
  request<PricingSkuDetail>('GET', `${PRICING}/skus/${encodeURIComponent(sku)}`)
export const getPricingPriceHistory = (sku: string) =>
  request<{ status: string; runs: PricingHistoryRun[]; n_runs?: number }>(
    'GET', `${PRICING}/skus/${encodeURIComponent(sku)}/price-history`)
export const generatePricingRecommendations = () =>
  request<{ created: number; holds: Record<string, number>; skus_considered: number }>(
    'POST', `${PRICING}/recommendations/generate`, {})
export const listPricingRecommendations = (status = 'proposed') =>
  request<PricingRecommendation[]>('GET', `${PRICING}/recommendations?status=${status}`)
export const approvePricingRecommendation = (id: string) =>
  request<{ recommendation: PricingRecommendation; sale_price_written: boolean; sale_price_skipped_reason: string | null }>(
    'POST', `${PRICING}/recommendations/${id}/approve`, {})
export const dismissPricingRecommendation = (id: string) =>
  request<PricingRecommendation>('POST', `${PRICING}/recommendations/${id}/dismiss`, {})
export const simulatePricing = (body: { sku: string; new_price: number; elasticity?: number | null; horizon_days?: number }) =>
  request<PricingSimulation>('POST', `${PRICING}/simulate`, body)
export const listPricingPriceLog = (sku?: string) =>
  request<PricingPriceLogEntry[]>('GET', `${PRICING}/price-log${sku ? `?sku=${encodeURIComponent(sku)}` : ''}`)
export const recordPricingPrice = (body: { sku: string; price: number; effective_date?: string; note?: string }) =>
  request<PricingPriceLogEntry>('POST', `${PRICING}/price-log`, body)
export const listPricingCompetitors = () =>
  request<{ items: PricingCompetitorRow[]; stale_after_days: number }>('GET', `${PRICING}/competitors`)
export const addPricingCompetitor = (body: { sku: string; competitor: string; price: number; observed_on?: string; url?: string }) =>
  request<PricingCompetitorPrice>('POST', `${PRICING}/competitors`, body)
export const importPricingCompetitors = (fd: FormData) =>
  request<{ imported: number; rejected_count: number; rejected: { row: number; code: string }[] }>(
    'POST', `${PRICING}/competitors/import`, fd)
export interface PricingClearanceMarkdown {
  recommended_price: number; change_pct: number; code: string
  units_per_day: number; units_per_day_low: number; units_per_day_high: number
  days_to_clear: number | null; coverage_days_now: number | null; promotion_days: number | null
  extrapolated: boolean
}
export interface PricingClearanceRow {
  sku: string; display_name: string | null; category: string | null; supplier: string | null
  signal: string | null; days_still: number; days_still_exact: boolean
  current_stock: number; unit_cost: number | null
  current_price: number | null; price_source: string | null
  floor_price: number | null; capital_at_cost: number | null; recovery_at_floor: number | null
  recovery_vs_capital: number | null; max_discount_pct: number | null; price_below_floor: boolean
  baseline_units_per_day: number | null; baseline_source: string | null
  elasticity: { elasticity: number | null; ci_low: number | null; ci_high: number | null
                source: 'sku' | 'category' | null; significant: boolean }
  markdown: PricingClearanceMarkdown | null; hold_code: string | null
}
export interface PricingClearance {
  window_days: number; weeks: number; target_coverage_days: number
  min_margin_pct: number; max_step_pct: number
  analysis: { session_id: string; computed_at: string } | null
  /** The stored analysis's status when it is not usable ('no_price_column', …); null when none ran. */
  analysis_status: string | null
  items: PricingClearanceRow[]; sku_count: number; with_markdown: number; holds: Record<string, number>
  total_capital_at_cost: number; total_recovery_at_floor: number
  unpriced_sku_count: number; excluded_no_history: number
}
export const getPricingClearance = (windowDays: number, weeks: number) =>
  request<PricingClearance>('GET', `${PRICING}/clearance?window_days=${windowDays}&weeks=${weeks}`)

export const listApiKeys = (opts?: RequestOpts) =>
  request<import('./types').ApiKey[]>('GET', '/api-keys', undefined, opts)

export const revokeApiKey = (id: string) =>
  request<{ revoked: string }>('DELETE', `/api-keys/${id}`)

// ── Connected AI apps (OAuth for MCP connectors, backend/api/v1/oauth.py) ────
// What /autorizar shows before the person decides.
export interface OAuthRequestView {
  client_name:       string
  client_uri:        string | null
  redirect_host:     string
  tenant_name:       string | null
  user_role:         'admin' | 'analyst' | 'viewer'
  requested_level:   OAuthLevel
  can_write:         boolean
  feature_available: boolean
}
export type OAuthLevel = 'read' | 'write'
export interface OAuthGrant {
  id:            string
  user_id:       string
  user_email:    string | null
  user_name:     string | null
  client_name:   string
  redirect_host: string | null
  level:         OAuthLevel
  scope:         string
  created_at:    string
  last_used_at:  string | null
  is_own:        boolean
}
export const getOAuthRequest = (requestId: string) =>
  request<OAuthRequestView>('GET', `/oauth/authorize/requests/${encodeURIComponent(requestId)}`)
// The answer is where to send the browser: the app's redirect URI with the
// one-time code, or with error=access_denied.
export const decideOAuthRequest = (requestId: string, approve: boolean, level?: OAuthLevel) =>
  request<{ redirect_url: string }>('POST', '/oauth/authorize/decision',
    { request_id: requestId, approve, level })
export const listOAuthGrants = (opts?: RequestOpts) =>
  request<OAuthGrant[]>('GET', '/oauth/grants', undefined, opts)
export const revokeOAuthGrant = (id: string) =>
  request<{ revoked: string }>('DELETE', `/oauth/grants/${encodeURIComponent(id)}`)

// API-key calls this month (UTC), by day and by key. Admin only.
export const getApiKeyUsage = (month?: string) =>
  request<import('./types').ApiKeyUsage>(
    'GET', `/api-keys/usage${month ? `?month=${encodeURIComponent(month)}` : ''}`)

// ── Webhooks ──────────────────────────────────────────────────────────────────
export const createWebhook = (url: string, events: string[]) =>
  request<import('./types').CreatedWebhook>('POST', '/webhooks', { url, events })

export const listWebhooks = (opts?: RequestOpts) =>
  request<import('./types').Webhook[]>('GET', '/webhooks', undefined, opts)

export const deleteWebhook = (id: string) =>
  request<{ deleted: string }>('DELETE', `/webhooks/${id}`)

export const listWebhookEvents = () =>
  request<{ api_version: string; events: import('./types').WebhookEventInfo[] }>('GET', '/webhooks/events')

export const rotateWebhookSecret = (id: string) =>
  request<{ id: string; secret: string }>('POST', `/webhooks/${id}/rotate-secret`)

export const sendWebhookTest = (id: string) =>
  request<{ delivery_id: string }>('POST', `/webhooks/${id}/test`)

export const enableWebhook = (id: string) =>
  request<{ id: string; enabled: boolean }>('POST', `/webhooks/${id}/enable`)

export const listWebhookDeliveries = (id: string, opts?: RequestOpts) =>
  request<import('./types').WebhookDelivery[]>('GET', `/webhooks/${id}/deliveries`, undefined, opts)

// ── Audit stream (continuous export to the customer's SIEM) ───────────────────
export const getAuditStream = () =>
  request<import('./types').AuditStreamState>('GET', '/audit-stream')

export const putAuditStream = (body: { url?: string; batch_size?: number }) =>
  request<import('./types').AuditStreamState>('PUT', '/audit-stream', body)

export const deleteAuditStream = () =>
  request<{ deleted: boolean }>('DELETE', '/audit-stream')

export const enableAuditStream = () =>
  request<import('./types').AuditStreamState>('POST', '/audit-stream/enable')

export const disableAuditStream = () =>
  request<import('./types').AuditStreamState>('POST', '/audit-stream/disable')

export const rotateAuditStreamSecret = () =>
  request<{ secret: string }>('POST', '/audit-stream/rotate-secret')

export const replayAuditStream = (body: { cursor: string } | { since: string }) =>
  request<{ cursor: string; moved: boolean }>('POST', '/audit-stream/replay', body)

export const testAuditStream = () =>
  request<{ queued: boolean }>('POST', '/audit-stream/test')

export const listAuditStreamDeliveries = (limit = 20) =>
  request<import('./types').AuditStreamDelivery[]>('GET', `/audit-stream/deliveries?limit=${limit}`)

// ── Schedules ─────────────────────────────────────────────────────────────────
// "No schedule configured" is a legitimate state, not an error: ask silently
// and translate the 404 into `null` instead of letting it raise a toast.
export const getSchedule = (sessionId: string) =>
  request<import('./types').JobSchedule>('GET', `/sessions/${sessionId}/schedule`, undefined, { silent: true })
    .catch((e: unknown) => {
      if (isApiError(e) && e.kind === 'notfound') return null
      throw e
    })

// Every schedule this tenant has. The screen is per-session and opens on
// whichever session comes first, so without this an admin could not see that a
// retrain was already armed on another one.
export interface TenantTimezone { timezone: string; label: string; country: string | null }

// The clock a scheduled retrain is read in. The frequency picker names an hour
// ("cada lunes a las 6am"), so the screen has to say WHOSE 6am it is.
export const getTenantTimezone = () =>
  request<{ current: TenantTimezone; supported: TenantTimezone[] }>('GET', '/tenant/timezone')

export const setTenantTimezone = (timezone: string) =>
  request<{ current: TenantTimezone }>('PATCH', '/tenant/timezone', { timezone })

export interface ScheduleRun {
  id: string; session_id: string | null; session_name: string
  status: string; created_at: string
  started_at: string | null; completed_at: string | null; error: string | null
  /** Why a run did not train (`no_new_data`, `still_running`,
   *  `source_refresh_failed`, `launch_failed`, `training_cap_reached`); null on a run that started.
   *  Rendered through `schedule.run_reason.<code>`. */
  reason?: string | null
  reason_params?: Record<string, string | number>
}

// What the scheduler has actually done. `scheduled_jobs` keeps only the LAST
// run, so an intermittently failing schedule was invisible.
export const listScheduleHistory = (limit = 20) =>
  request<ScheduleRun[]>('GET', `/schedules/history?limit=${limit}`)

export const listSchedules = (opts?: RequestOpts) =>
  request<Array<import('./types').JobSchedule & { session_name: string }>>(
    'GET', '/schedules', undefined, opts,
  )

export const saveSchedule = (
  sessionId: string, cronExpr: string, enabled: boolean,
  retrainMode?: 'refit' | 'reforecast',
) =>
  request<import('./types').JobSchedule>('POST', `/sessions/${sessionId}/schedule`, {
    cron_expr: cronExpr, enabled,
    ...(retrainMode ? { retrain_mode: retrainMode } : {}),
  })

export const deleteSchedule = (sessionId: string) =>
  request<{ deleted: string }>('DELETE', `/sessions/${sessionId}/schedule`)

// ── Custom roles (permissions enforced on every request) ────
export interface CustomRole {
  id: string
  name: string
  description: string
  permissions: string[]
  created_by: string | null
  created_at: string
  updated_at: string
  user_count: number
}
export interface MyRoles {
  role: string
  restricted: boolean
  custom_role: { id: string; name: string | null } | null
  permissions: string[]
}
export const listCustomRoles = () =>
  request<{ roles: CustomRole[] }>('GET', '/roles', undefined, { silent: true })
export const listRolePermissions = () =>
  request<{ permissions: { name: string; description: string }[] }>('GET', '/roles/permissions', undefined, { silent: true })
export const createCustomRole = (body: { name: string; description?: string; permissions: string[] }) =>
  request<CustomRole>('POST', '/roles', body)
export const updateCustomRole = (id: string, body: { name?: string; description?: string; permissions?: string[] }) =>
  request<CustomRole>('PATCH', `/roles/${id}`, body)
export const deleteCustomRole = (id: string) =>
  request<{ deleted: string }>('DELETE', `/roles/${id}`)
export const assignCustomRole = (userId: string, customRoleId: string | null) =>
  request<{ user_id: string; custom_role: { id: string; name: string } | null }>(
    'PUT', `/users/${userId}/custom-role`, { custom_role_id: customRoleId })
export const getMyRoles = () => request<MyRoles>('GET', '/roles/me', undefined, { silent: true })

export const getUserPermissions = (id: string) =>
  request<{ user_id: string; permissions: string[]; all_permissions: string[] }>('GET', `/users/${id}/permissions`)

// ── Production / BOM ──────────────────────────────────────────────────────────
/** The English keys only — render them with `enumLabels.productTypeLabel`.
 *  This returned `{key: Spanish label}` until the backend stopped authoring
 *  copy for a screen that renders in two languages. */
export const getProductTypes = () =>
  request<import('./types').ProductType[]>('GET', '/inventory/product-types')

export const setProductType = (sku: string, productType: string) =>
  request<import('./types').InventoryStock>(
    'PATCH', `/inventory/stock/${encodeURIComponent(sku)}/product-type?product_type=${encodeURIComponent(productType)}`
  )

export const getBOM = (parentSku: string) =>
  request<import('./types').BomItem[]>('GET', `/inventory/bom/${encodeURIComponent(parentSku)}`)

export const upsertBOMItem = (
  parentSku: string, childSku: string,
  body: { quantity: number; unit?: string; notes?: string }
) =>
  request<import('./types').BomItem>(
    'PUT', `/inventory/bom/${encodeURIComponent(parentSku)}/${encodeURIComponent(childSku)}`, body
  )

// The five DELETEs below used a bare fetch that resolved on ANY status: a 401
// (expired token), 403 or 404 reported success, their callers' catch blocks
// could never run, and an expired token was never renewed. They go through
// `request` like everything else.
export const deleteBOMItem = (parentSku: string, childSku: string) =>
  request<void>('DELETE', `/inventory/bom/${encodeURIComponent(parentSku)}/${encodeURIComponent(childSku)}`)

export const getWhereUsed = (childSku: string) =>
  request<{ parent_sku: string; parent_name: string | null; quantity: number }[]>(
    'GET', `/inventory/bom/${encodeURIComponent(childSku)}/used-in`
  )

export const getProductionRequirements = (sessionId: string, horizonDays = 30) =>
  request<import('./types').ProductionPlan>(
    'GET', `/inventory/production-requirements?session_id=${sessionId}&horizon_days=${horizonDays}`
  )

// ── Inventory ─────────────────────────────────────────────────────────────────
export const listInventoryStock = () =>
  request<InventoryStock[]>('GET', '/inventory/stock')

/** How many stock rows the company has (one row read, the total counted). */
export const getStockRowCount = () =>
  request<{ total: number }>('GET', '/inventory/stock/page?limit=1', undefined, { silent: true })
    .then(r => Number(r?.total ?? 0))

/**
 * Every stock row of ONE SKU — one per warehouse it is held in — or null when
 * that cannot be established. The product editor needs it to know which row it
 * is writing: the all-warehouses view shows one line per SKU with the network
 * total, and a save that named no warehouse used to land on a row the SKU did
 * not have (docs/stability.md §1.decies).
 *
 * The page search is a substring match ordered by (sku, warehouse); when it is
 * cut short the SKU's own rows may sit past the cut, so a truncated answer
 * that could be missing some of them is "unknown", never "these are all".
 */
export const listSkuStockRows = async (sku: string): Promise<InventoryStock[] | null> => {
  const page = await request<{ items: InventoryStock[]; total: number }>(
    'GET', `/inventory/stock/page?limit=500&q=${encodeURIComponent(sku)}`, undefined, { silent: true })
  const items = page?.items ?? []
  const rows = items.filter(r => r.sku === sku)
  const truncated = Number(page?.total ?? 0) > items.length
  if (truncated && (rows.length === 0 || items[items.length - 1]?.sku === sku)) return null
  return rows
}

export const upsertInventoryStock = (sku: string, body: Partial<InventoryStock>) =>
  request<InventoryStock>('PUT', `/inventory/stock/${encodeURIComponent(sku)}`, body)

export const patchInventoryStock = (sku: string, body: Partial<InventoryStock>) =>
  request<InventoryStock>('PATCH', `/inventory/stock/${encodeURIComponent(sku)}`, body)

export const deleteInventoryStock = (sku: string) =>
  request<void>('DELETE', `/inventory/stock/${encodeURIComponent(sku)}`)

// ── Semáforo multipliers ──────────────────────────────────────────────────────
// Tenant rule ('global') plus per-supplier / per-category overrides. Reading is
// open to every role; saving and resetting need analyst or admin (403 else).
export const getSignalThresholds = (opts?: RequestOpts) =>
  request<SignalThresholdsState>('GET', '/inventory/signal-thresholds', undefined, opts)

export const saveSignalThresholds = (
  body: SignalThresholdFactors & { scope_type?: SignalThresholdScope; scope_value?: string | null },
) => request<SignalThresholdsState & { saved: SignalThresholdRule }>(
  'PUT', '/inventory/signal-thresholds', body)

export const resetSignalThresholds = (scopeType: SignalThresholdScope = 'global', scopeValue?: string | null) => {
  const qs = new URLSearchParams({ scope_type: scopeType })
  if (scopeValue) qs.set('scope_value', scopeValue)
  return request<SignalThresholdsState & { cleared: boolean }>(
    'DELETE', `/inventory/signal-thresholds?${qs.toString()}`)
}

/** Read-only: runs the real semáforo with the candidate values (or a reset)
 *  and reports how many products would change signal. Nothing is saved. */
export const previewSignalThresholds = (
  body: Partial<SignalThresholdFactors> & {
    scope_type?: SignalThresholdScope; scope_value?: string | null; reset?: boolean
  },
  opts?: RequestOpts,
) => request<SignalThresholdsPreview>('POST', '/inventory/signal-thresholds/preview', body, opts)

// ── Suggested service level per ABC class ────────────────────────────────────
// Read-only description, then one POST per class the person accepts. Nothing
// changes unless that POST is made (analyst or admin).
export const getServiceLevelClasses = (opts?: RequestOpts) =>
  request<import('./types').ServiceLevelClassesState>('GET', '/inventory/service-level-classes', undefined, opts)

export const applyServiceLevelClass = (abc: import('./types').AbcClass) =>
  request<import('./types').ServiceLevelClassApplied>('POST', '/inventory/service-level-classes/apply', { abc })

// What the company's service level means: per order cycle (default) or fill
// rate. Reading is open to every role; saving needs analyst or admin.
export const getServiceTarget = (opts?: RequestOpts) =>
  request<import('./types').ServiceTargetState>('GET', '/inventory/service-target', undefined, opts)

export const saveServiceTarget = (serviceTarget: import('./types').ServiceTarget) =>
  request<import('./types').ServiceTargetState>('PUT', '/inventory/service-target', { service_target: serviceTarget })

export const getInventoryStatus =(sessionId: string, serviceLevel = 0.95, opts?: RequestOpts) =>
  request<InventoryStatusResponse>(
    'GET',
    `/inventory/status?session_id=${sessionId}&service_level=${serviceLevel}`,
    undefined, opts,
  )

/** One server-side page of the status list. Rows are filtered by `signal` / `q`
 *  and ordered by `sort` on the server; `summary` is the same for every page of
 *  a filter and `page.total` is the filtered count. */
export const getInventoryStatusPage = (
  sessionId: string, params: import('./types').InventoryStatusPageParams,
  serviceLevel = 0.95, opts?: RequestOpts,
) => {
  const qs = new URLSearchParams({
    service_level: String(serviceLevel),
    limit: String(params.limit), offset: String(params.offset ?? 0),
    sort: params.sort ?? 'urgency',
  })
  // No session yet: ask for the stock rows themselves (SIN_DATOS, no
  // recommendation) instead of the 400 "no completed session".
  if (sessionId) qs.set('session_id', sessionId)
  else qs.set('without_forecast', 'true')
  if (params.order) qs.set('order', params.order)
  if (params.q && params.q.trim()) qs.set('q', params.q.trim())
  if (params.signal) qs.set('signal', params.signal)
  if (params.abc) qs.set('abc', params.abc)
  if (params.skus?.length) qs.set('skus', params.skus.join(','))
  return request<InventoryStatusResponse>('GET', `/inventory/status?${qs.toString()}`, undefined, opts)
}

export const getInventoryDashboardSummary = (sessionId: string) =>
  request<InventoryDashboardSummary>('GET', `/inventory/dashboard-summary?session_id=${sessionId}`)

export const getStockHistory = (sku: string, days = 30) =>
  request<{ sku: string; days: number; history: { stock: number; date: string }[] }>(
    'GET', `/inventory/stock/${encodeURIComponent(sku)}/history?days=${days}`,
  )

// ── Shrinkage (non-sale stock-outs) ───────────────────────────────────────────
export const createShrinkage = (body: {
  sku: string; quantity: number; reason: ShrinkageReason
  warehouse?: string; notes?: string; occurred_at?: string
}) => request<ShrinkageRecord>('POST', '/inventory/shrinkage', body)

export const listShrinkage = (sku?: string, limit = 50) =>
  request<ShrinkageRecord[]>('GET', `/inventory/shrinkage?limit=${limit}${sku ? `&sku=${encodeURIComponent(sku)}` : ''}`)

export const listShrinkageReasons = () =>
  request<ShrinkageReason[]>('GET', '/inventory/shrinkage/reasons')

// ── Inventory events ──────────────────────────────────────────────────────────
export const listInventoryEvents   = () =>
  request<InventoryEvent[]>('GET', '/inventory/events')
export const getUpcomingEvents     = (days = 60) =>
  request<InventoryEvent[]>('GET', `/inventory/events/upcoming?days=${days}`)
export const createInventoryEvent  = (body: Omit<InventoryEvent, 'id' | 'tenant_id' | 'created_at'>) =>
  request<InventoryEvent>('POST', '/inventory/events', body)
export const updateInventoryEvent  = (id: string, body: Partial<InventoryEvent>) =>
  request<InventoryEvent>('PATCH', `/inventory/events/${id}`, body)

// ── Planned promotions with a learned uplift ──────────────────────────────────
export const listPromotions = () =>
  request<{ items: Promotion[]; mechanics: PromotionMechanic[] }>('GET', '/promotions')
export const createPromotion = (body: PromotionInput) =>
  request<Promotion>('POST', '/promotions', body)
export const updatePromotion = (id: string, body: Partial<PromotionInput> & { active?: boolean }) =>
  request<Promotion>('PATCH', `/promotions/${encodeURIComponent(id)}`, body)
export const deletePromotion = (id: string) =>
  request<void>('DELETE', `/promotions/${encodeURIComponent(id)}`)
export const refreshPromotionUplift = (id: string) =>
  request<Promotion>('POST', `/promotions/${encodeURIComponent(id)}/refresh-uplift`)
export const evaluatePromotion = (id: string) =>
  request<Promotion>('POST', `/promotions/${encodeURIComponent(id)}/evaluate`)
/** Read-only: what past promotions of these SKUs (or categories) did to the
 *  other products of their category or supplier. Changes nothing. */
export const getPromotionSiblingEffects = (scopeType: 'sku' | 'category', values: string[]) => {
  const qs = new URLSearchParams({ scope_type: scopeType })
  values.forEach(v => qs.append('scope_values', v))
  return request<PromotionSiblingEffects>('GET', `/promotions/sibling-effects?${qs.toString()}`)
}

// ── Multiplicadores por product dentro de un event ────────────────────────
export const listEventMultipliers = (eventId: string) =>
  request<EventMultiplier[]>('GET', `/inventory/events/${eventId}/multipliers`)
export const setEventMultiplier = (
  eventId: string, scope: 'sku' | 'family' | 'category', scopeValue: string, multiplier: number,
) =>
  request<EventMultiplier>('PUT', `/inventory/events/${eventId}/multipliers`,
    { scope, scope_value: scopeValue, multiplier })
// Routed through `request` like its siblings so a failure arrives as an
// ApiError the i18n error layer can render, instead of a hardcoded sentence in
// one language.
export const deleteEventMultiplier = (eventId: string, overrideId: string) =>
  request<void>('DELETE', `/inventory/events/${eventId}/multipliers/${overrideId}`)

// ── LatAm commercial calendar (feature 3.4) ─────────────────────────────────
export const getCalendarCatalog = (country?: string) =>
  request<CalendarCatalogResponse>('GET', `/inventory/events/catalog${country ? `?country=${country}` : ''}`)
export const seedCalendarCatalog = (country?: string, years?: number[]) =>
  request<CalendarSeedResult>('POST', '/inventory/events/catalog/seed', { ...(country ? { country } : {}), years })
export const toggleCalendarEntry = (catalogKey: string, active: boolean) =>
  request<{ catalog_key: string; active: boolean; updated: number }>(
    'PATCH', `/inventory/events/catalog/${catalogKey}`, { active },
  )
export const deleteInventoryEvent  = (id: string) =>
  request<void>('DELETE', `/inventory/events/${id}`)

// ── Multi-warehouse (feature 5.4) ────────────────────────────────────────────
export const listWarehouses = () =>
  request<Warehouse[]>('GET', '/inventory/warehouses')
export const patchWarehouse = (name: string, demandShare: number | null) =>
  request<Warehouse>('PATCH', `/inventory/warehouses/${encodeURIComponent(name)}`,
    { demand_share: demandShare })
export const setWarehouseLegalEntity = (name: string, legalEntity: string | null) =>
  request<Warehouse>('PUT', `/inventory/warehouses/${encodeURIComponent(name)}/legal-entity`,
    { legal_entity: legalEntity })
export const getStatusByWarehouse = (sessionId: string) =>
  request<WarehouseStatusResponse>(
    'GET', `/inventory/status?session_id=${sessionId}&by_warehouse=true`)
export const listTransfers = (status?: string) =>
  request<Transfer[]>('GET', `/inventory/transfers${status ? `?status=${status}` : ''}`)
export const createTransfer = (fromWarehouse: string, toWarehouse: string,
                               items: { sku: string; qty: number }[], notes?: string) =>
  request<Transfer>('POST', '/inventory/transfers',
    { from_warehouse: fromWarehouse, to_warehouse: toWarehouse, items, notes: notes ?? null })
export const receiveTransfer = (transferId: string,
                                lines: { sku: string; received_qty: number }[] | null) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/receive`, { lines })
export const cancelTransfer = (transferId: string) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/cancel`)
export const closeTransfer = (transferId: string) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/close`)
export const approveTransfer = (transferId: string, comment?: string) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/approve`, { comment: comment ?? null })
export const rejectTransfer = (transferId: string, comment?: string) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/reject`, { comment: comment ?? null })
export const reverseTransfer = (transferId: string, reason: string) =>
  request<Transfer>('POST', `/inventory/transfers/${transferId}/reverse`, { reason })
export const createWarehouse = (name: string) =>
  request<Warehouse>('POST', '/inventory/warehouses', { name })

// Transfer lanes: how long a move between two warehouses takes and what it
// costs (PENDIENTES #2). Unconfigured pairs fall back to the backend default.
export const listTransferLanes = () =>
  request<TransferLane[]>('GET', '/inventory/warehouses/lanes')
export const upsertTransferLane = (lane: {
  from_warehouse: string; to_warehouse: string
  lead_time_days: number; cost_per_unit: number; fixed_cost: number
}) => request<TransferLane>('PUT', '/inventory/warehouses/lanes', lane)
export const deleteTransferLane = (fromWarehouse: string, toWarehouse: string) =>
  request<void>('DELETE', '/inventory/warehouses/lanes'
    + `?from_warehouse=${encodeURIComponent(fromWarehouse)}`
    + `&to_warehouse=${encodeURIComponent(toWarehouse)}`)

// ── PDF export ────────────────────────────────────────────────────────────────
//
// These downloads used to do a bare `fetch` and `throw new Error('HTTP ' + status)`,
// skipping `downloadBlob` above — which handles a 401 by refreshing the token
// and retrying, the way every other action in the app does. Access tokens live
// 15 minutes and the refresh is purely reactive, so reading the semáforo for
// twenty minutes (normal on that screen) and then pressing a download rendered
// the literal string "HTTP 401" in the error banner, with no hint that
// reloading would fix it.
export const downloadInventoryPDF = async (sessionId: string, serviceLevel = 0.95) =>
  downloadBlob(
    `/inventory/report/pdf?session_id=${sessionId}&service_level=${serviceLevel}`,
    `inventory_${new Date().toISOString().slice(0, 10)}.pdf`,
  )

export const downloadInventoryTemplate = async () =>
  downloadBlob('/inventory/template.csv', 'inventory_template.csv')

// ── Inventory ROI ─────────────────────────────────────────────────────────────
export const getInventoryROI = () =>
  request<InventoryROISummary>('GET', '/inventory/roi')

export const getROIMonthly = (months = 6) =>
  request<import('./types').ROIMonthlyRow[]>('GET', `/inventory/roi/monthly?months=${months}`)

// Omitting year/month asks the backend for the month that just closed — the
// same period the monthly recap email covers.
export const getROIMonthReport = (year?: number, month?: number) =>
  request<import('./types').ROIMonthReport>(
    'GET',
    year && month
      ? `/inventory/roi/month-report?year=${year}&month=${month}`
      : '/inventory/roi/month-report',
  )

// The last N months replayed with StockAI's policy and a simple rule, against
// what the company's own records show. Read-only; can take a few seconds.
export const getROIWhatIf = (months = 6) =>
  request<import('./types').WhatIfReport>('GET', `/inventory/roi/what-if?months=${months}`)

export const getPOHistory = (limit = 20, opts?: RequestOpts) =>
  request<POLogEntry[]>('GET', `/inventory/po-history?limit=${limit}`, undefined, opts)

/** The PO history filtered and paged on the server. `total` counts the filtered
 *  set; `awaiting_reception` counts every open order, whatever the filter. */
export interface POHistoryPage {
  items: POLogEntry[]; total: number; limit: number; offset: number
  awaiting_reception: number
}
export const getPOHistoryPage = (
  p: { limit?: number; offset?: number; status?: 'all' | 'unpaid' | 'paid' | 'cancelled'; q?: string } = {},
  opts?: RequestOpts,
) => {
  const qs = new URLSearchParams({ limit: String(p.limit ?? 50), offset: String(p.offset ?? 0) })
  if (p.status && p.status !== 'all') qs.set('status', p.status)
  if (p.q) qs.set('q', p.q)
  return request<POHistoryPage>('GET', `/inventory/po-history/page?${qs.toString()}`, undefined, opts)
}

// ── Purchase orders out to the ERP (backend/po_erp/) ───────────────────────────
export interface ErpFormat {
  key: string; label: string; extension: string; verified: boolean; unmapped_fields: string[]
}
export interface ErpDocumentLine {
  line_id: string; sku: string; name: string | null; quantity: number
  unit_cost: number | null; total: number | null
}
export interface ErpDocument {
  document_id: string; number: string
  supplier: { id: string | null; name: string | null; erp_code: string | null; mapped: boolean }
  currency: string | null; mixed_currency: boolean
  expected_date: string | null; erp_reference: string | null; acknowledged: boolean
  lines: ErpDocumentLine[]
}
export interface ErpOrder {
  id: string; number: string; state: string; created_at: string; documents: ErpDocument[]
}
export const getErpFormats = (opts?: RequestOpts) =>
  request<ErpFormat[]>('GET', '/purchase-orders/export/formats', undefined, opts)
export const getErpUnacknowledged = (opts?: RequestOpts) =>
  request<ErpOrder[]>('GET', '/purchase-orders/unacknowledged', undefined, opts)
export const downloadErpFile = (poIds: string[], format: string, extension: string) =>
  downloadBlob(
    `/purchase-orders/export/file?po_ids=${encodeURIComponent(poIds.join(','))}&format=${encodeURIComponent(format)}`,
    `purchase_orders_${format}.${extension}`)
// ── Supplier electronic invoices (XML) as a reception ─────────────────────────
export interface EInvoiceLine {
  line_no: number; code: string | null; description: string | null; unit: string | null
  invoiced_qty: number | null; invoiced_unit_price: number | null; line_total: number | null
  sku: string | null; po_item_id: string | null
  match_method: 'code' | 'description' | null; match_confidence: number | null
  needs_review: boolean
  po_ordered: number | null; po_pending: number | null; po_unit_cost: number | null
  qty_status: 'exact' | 'short' | 'over' | null; qty_diff: number | null
  price_status: 'same' | 'above' | 'below' | 'unknown' | 'not_comparable' | null
  price_diff_pct: number | null
  receivable: boolean
  unmatched_reason: 'no_order' | 'not_in_order' | 'several_warehouses' | null
}
export interface EInvoiceDraft {
  id: string; status: 'draft' | 'confirmed'
  invoice: {
    format: 'cfdi' | 'nfe' | 'dte'; invoice_number: string | null; issue_date: string | null
    currency: string | null; total: number | null
    supplier_tax_id: string | null; supplier_name: string | null; references: string[]
  }
  supplier?: { supplier_id: string; name: string; method: string; confidence: number
               needs_confirmation: boolean } | null
  po?: { po_log_id: string; reference: string; method: 'reference' | 'best_fit' | 'chosen'
         needs_confirmation: boolean } | null
  candidates?: { po_log_id: string; reference: string; matched_lines: number; selected: boolean }[]
  lines: EInvoiceLine[]
  summary?: { lines: number; matched: number; unmatched: number; qty_short: number
              qty_over: number; price_above: number; price_below: number; needs_review: number }
  can_confirm: boolean
}
export interface EInvoiceListItem {
  id: string; format: string; invoice_number: string | null; supplier_name: string | null
  issue_date: string | null; currency: string | null; total: number | null
  status: 'draft' | 'confirmed'
}
export interface EInvoiceImportResult {
  filename: string; invoice_id?: string; invoice_number?: string | null
  error?: { code: string; message: string; params: Record<string, unknown> }
}
export const importEInvoices = (files: File[]) => {
  const fd = new FormData()
  for (const f of files) fd.append('files', f)
  return request<{ results: EInvoiceImportResult[] }>('POST', '/inventory/einvoices/import', fd)
}
export const listEInvoices = (status?: 'draft' | 'confirmed') =>
  request<EInvoiceListItem[]>('GET', `/inventory/einvoices${status ? `?status=${status}` : ''}`)
export const getEInvoice = (id: string, poLogId?: string) =>
  request<EInvoiceDraft>('GET',
    `/inventory/einvoices/${id}${poLogId ? `?po_log_id=${encodeURIComponent(poLogId)}` : ''}`)
export const confirmEInvoice = (id: string, body: {
  po_log_id?: string; received?: { line_no: number; qty: number }[] }) =>
  request<{ reference: string; reception_status: string
            prices_recorded: { sku: string; from: number | null; to: number }[] }>(
    'POST', `/inventory/einvoices/${id}/confirm`, body)
export const discardEInvoice = (id: string) =>
  request<{ discarded: boolean }>('DELETE', `/inventory/einvoices/${id}`)

export const setErpReference = (poLogId: string, reference: string, supplierId: string | null) =>
  request<{ changed: boolean; reference: string }>(
    'POST', `/purchase-orders/${poLogId}/erp-reference`,
    { reference, supplier_id: supplierId })

// ── PO reception (cerrar el loop de purchase) ──────────────────────────────────
export const getPOItems = (poLogId: string) =>
  request<import('./types').POItemsResponse>('GET', `/inventory/po/${poLogId}/items`)

export const receivePO = (
  poLogId: string,
  body?: { lines?: { sku: string; received_qty: number; lot_code?: string; expiry_date?: string }[]; received_at?: string },
) =>
  request<import('./types').ReceptionResult>('POST', `/inventory/po/${poLogId}/receive`, body ?? {})

// ── PO approval (opt-in: nothing here is reached unless a rule exists) ───────
export const getPOApprovalSettings = (opts?: RequestOpts) =>
  request<import('./types').POApprovalSettings>('GET', '/inventory/po-approval/settings', undefined, opts)
export const createPOApprovalRule = (body: {
  threshold: number; warehouse?: string | null; supplier_id?: string | null; self_approve_below?: number | null
}) => request<import('./types').POApprovalRule>('POST', '/inventory/po-approval/rules', body)
export const updatePOApprovalRule = (id: string, body: Partial<{
  threshold: number; threshold_multiplier: number; warehouse: string | null; supplier_id: string | null
  self_approve_below: number | null; active: boolean
}>) => request<import('./types').POApprovalRule>('PATCH', `/inventory/po-approval/rules/${id}`, body)
export const deletePOApprovalRule = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/inventory/po-approval/rules/${id}`)
export const setPOApprover = (userId: string, canApprove: boolean) =>
  request<{ user_id: string; can_approve: boolean }>(
    'PUT', `/inventory/po-approval/approvers/${userId}`, { can_approve: canApprove })
// Delegation (a substitute approver for a date range). Served by the Python API.
export const listPOApprovalDelegations = (opts?: RequestOpts) =>
  request<{ items: import('./types').POApprovalDelegation[]; candidates: import('./types').POApprovalDelegationCandidate[] }>(
    'GET', '/inventory/po-approval/delegations', undefined, opts)
export const createPOApprovalDelegation = (body: {
  delegate_id: string; starts_on: string; ends_on: string; note?: string | null
}) => request<import('./types').POApprovalDelegation>('POST', '/inventory/po-approval/delegations', body)
export const revokePOApprovalDelegation = (id: string) =>
  request<import('./types').POApprovalDelegation & { changed: boolean }>(
    'POST', `/inventory/po-approval/delegations/${id}/revoke`, {})
// Cost centers and approval chains. Served by the Python API; if the
// request fails these answer 404 and the screen says so.
export const listCostCenters = (opts?: RequestOpts) =>
  request<{ items: import('./types').CostCenter[] }>('GET', '/cost-centers', undefined, opts)
export const createCostCenter = (body: { code: string; name: string; parent_id?: string | null }) =>
  request<import('./types').CostCenter>('POST', '/cost-centers', body)
export const updateCostCenter = (id: string, body: {
  code?: string; name?: string; parent_id?: string | null; active?: boolean
}) => request<import('./types').CostCenter & { changed: boolean }>('PATCH', `/cost-centers/${id}`, body)
export const getCostCenterSpend = (opts?: RequestOpts) =>
  request<import('./types').CostCenterSpend>('GET', '/cost-centers/spend', undefined, opts)
export const listApprovalChains = (opts?: RequestOpts) =>
  request<{ items: import('./types').ApprovalChain[]; candidates: import('./types').ChainCandidate[];
            max_levels: number; max_bands: number }>('GET', '/approval-chains', undefined, opts)
export type ApprovalChainBody = {
  name?: string; cost_center_id?: string | null; active?: boolean
  bands?: { min_amount: number; levels: import('./types').ChainLevel[] }[]
}
export const createApprovalChain = (body: ApprovalChainBody) =>
  request<import('./types').ApprovalChain>('POST', '/approval-chains', body)
export const updateApprovalChain = (id: string, body: ApprovalChainBody) =>
  request<import('./types').ApprovalChain & { changed: boolean }>('PATCH', `/approval-chains/${id}`, body)
export const setPOCostCenter = (poLogId: string, costCenterId: string | null) =>
  request<{ po_log_id: string; cost_center_id: string | null; changed: boolean }>(
    'PUT', `/inventory/po/${poLogId}/cost-center`, { cost_center_id: costCenterId })
export const getPOApprovalPending = (opts?: RequestOpts) =>
  request<{ is_approver: boolean; is_delegate?: boolean; items: import('./types').POApprovalPendingItem[] }>(
    'GET', '/inventory/po-approval/pending', undefined, opts)
export const getPOApproval = (poLogId: string) =>
  request<import('./types').POApproval>('GET', `/inventory/po/${poLogId}/approval`)
export const requestPOApproval = (poLogId: string, note?: string) =>
  request<import('./types').POApproval & { changed: boolean; notified: number }>(
    'POST', `/inventory/po/${poLogId}/approval/request`, note ? { note } : {})
export const approvePO = (poLogId: string, comment?: string) =>
  request<import('./types').POApproval & { changed: boolean }>(
    'POST', `/inventory/po/${poLogId}/approval/approve`, comment ? { comment } : {})
export const rejectPO = (poLogId: string, comment: string) =>
  request<import('./types').POApproval & { changed: boolean }>(
    'POST', `/inventory/po/${poLogId}/approval/reject`, { comment })

// ── Forecast adjustments ─────────────────────────────────────────────────────
export const getForecastAdjustments = (sessionId: string, sku?: string) =>
  request<{ reasons: import('./types').AdjustmentReason[]; items: import('./types').ForecastAdjustment[] }>(
    'GET', `/sessions/${sessionId}/adjustments${sku ? `?sku=${encodeURIComponent(sku)}` : ''}`)
export const createForecastAdjustment = (sessionId: string, body: {
  sku: string; start_date: string; end_date: string; mode: 'percent' | 'absolute'
  value: number; reason_code: import('./types').AdjustmentReason; reason_note?: string
}) => request<import('./types').ForecastAdjustment>('POST', `/sessions/${sessionId}/adjustments`, body)
// ── Spike exclusions (past one-offs removed from the baseline at the next training)
export const getSpikeEdits = (sessionId: string, sku?: string) =>
  request<{ reasons: import('./types').SpikeEditReason[]; items: import('./types').SpikeEdit[] }>(
    'GET', `/sessions/${sessionId}/spike-edits${sku ? `?sku=${encodeURIComponent(sku)}` : ''}`)
export const createSpikeEdit = (sessionId: string, body: {
  sku: string; start_date: string; end_date: string
  reason_code: import('./types').SpikeEditReason; reason_note?: string
}) => request<import('./types').SpikeEdit>('POST', `/sessions/${sessionId}/spike-edits`, body)
export const revertSpikeEdit = (spikeEditId: string) =>
  request<import('./types').SpikeEdit>('POST', `/spike-edits/${spikeEditId}/revert`, {})
// ── Forecast by analogy (a new product sells like others) ───────────────────
export const getSkuAnalogies = () =>
  request<{ limits: import('./types').AnalogyLimits; items: import('./types').SkuAnalogy[] }>(
    'GET', '/sku-analogies')
export const createSkuAnalogy = (body: {
  new_sku: string; reference_skus: string[]; scale_factor: number
  start_date?: string; note?: string
}) => request<import('./types').SkuAnalogy>('POST', '/sku-analogies', body)
export const getSkuAnalogySuggestions = (sku: string) =>
  request<import('./types').AnalogySuggestions>(
    'GET', `/sku-analogies/suggestions?sku=${encodeURIComponent(sku)}`)
export const revertSkuAnalogy = (analogyId: string) =>
  request<import('./types').SkuAnalogy>('POST', `/sku-analogies/${analogyId}/revert`, {})
// ── Committed demand (customer orders placed ahead of time) ─────────────────
export const getCommittedDemand = (opts?: { sku?: string; status?: import('./types').CommittedDemandStatus; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.sku) q.set('sku', opts.sku)
  if (opts?.status) q.set('status', opts.status)
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<{ statuses: import('./types').CommittedDemandStatus[]; items: import('./types').CommittedDemand[]; by_customer: import('./types').CommittedDemandCustomer[]; scope?: 'company' | 'warehouses' }>(
    'GET', `/committed-demand${qs ? `?${qs}` : ''}`)
}
export const createCommittedDemand = (body: import('./types').CommittedDemandInput) =>
  request<import('./types').CommittedDemand>('POST', '/committed-demand', body)
export const bulkCreateCommittedDemand = (rows: import('./types').CommittedDemandInput[]) =>
  request<{ created: number }>('POST', '/committed-demand/bulk', { rows })
export const updateCommittedDemand = (id: string, body: Partial<import('./types').CommittedDemandInput>) =>
  request<import('./types').CommittedDemand>('PATCH', `/committed-demand/${encodeURIComponent(id)}`, body)
export const setCommittedDemandStatus = (id: string, status: import('./types').CommittedDemandStatus) =>
  request<import('./types').CommittedDemand>('POST', `/committed-demand/${encodeURIComponent(id)}/status`, { status })
// Fulfillment outlook: served by the Python API.
export const getCommitmentOutlook = (opts?: { verdict?: import('./types').OutlookVerdict; sku?: string; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.verdict) q.set('verdict', opts.verdict)
  if (opts?.sku) q.set('sku', opts.sku)
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<import('./types').OutlookList>('GET', `/committed-demand/outlook${qs ? `?${qs}` : ''}`)
}
export const getCommitmentOutlookSummary = () =>
  request<import('./types').OutlookTenantSummary>('GET', '/committed-demand/outlook/summary')
export const getCommitmentOutlookDetail = (id: string) =>
  request<import('./types').OutlookDetail>('GET', `/committed-demand/${encodeURIComponent(id)}/outlook`)
// ── Customer portal (private read-only link for a corporate customer) ───────
export const listPortalCustomers = () =>
  request<import('./types').CustomerPortalCustomer[]>('GET', '/customer-portal/customers')
export const listPortalLinks = () =>
  request<import('./types').CustomerPortalLink[]>('GET', '/customer-portal/links')
export const createPortalLink = (body: { customer: string; language?: 'es' | 'en'; share_dates?: boolean; expires_in_days?: number }) =>
  request<import('./types').CustomerPortalCreated>('POST', '/customer-portal/links', body)
export const getPortalLink = (id: string) =>
  request<import('./types').CustomerPortalDetail>('GET', `/customer-portal/links/${encodeURIComponent(id)}`)
export const setPortalLinkSharing = (id: string, share_dates: boolean) =>
  request<{ link: import('./types').CustomerPortalLink; changed: boolean }>(
    'PATCH', `/customer-portal/links/${encodeURIComponent(id)}`, { share_dates })
export const revokePortalLink = (id: string) =>
  request<{ link: import('./types').CustomerPortalLink; changed: boolean }>(
    'POST', `/customer-portal/links/${encodeURIComponent(id)}/revoke`)
export const reopenPortalLink = (id: string) =>
  request<{ link: import('./types').CustomerPortalLink; changed: boolean }>(
    'POST', `/customer-portal/links/${encodeURIComponent(id)}/reopen`)
export const setPortalPromisedDate = (id: string, commitment_id: string, promised_date: string | null) =>
  request<{ commitment_id: string; promised_date: string | null }>(
    'PUT', `/customer-portal/links/${encodeURIComponent(id)}/promised-dates`, { commitment_id, promised_date })
// ── Stock allocation among committed customers (advisory, never moves stock) ─
export const getAllocationPriorities = () =>
  request<import('./types').AllocationPriorities>('GET', '/allocation/priorities')
export const saveAllocationPriorities = (body: { priorities?: { customer: string; tier: number | null }[]; fair_share_tiers?: number[] }) =>
  request<{ priorities: import('./types').AllocationPriority[]; fair_share_tiers: number[]; changed: number }>('PUT', '/allocation/priorities', body)
export const getAllocationOverview = () =>
  request<import('./types').AllocationOverview>('GET', '/allocation/overview')
export const previewAllocation = (body: import('./types').AllocationWhatIf) =>
  request<import('./types').AllocationPreview>('POST', '/allocation/preview', body)
export const applyAllocation = (body: import('./types').AllocationWhatIf & { result_hash: string }) =>
  request<{ run_id: string; sku: string; reservations: number; reserved: number; short: number; customers_short: number }>('POST', '/allocation/apply', body)
export const releaseAllocation = (sku: string) =>
  request<{ sku: string; released: number }>('POST', '/allocation/release', { sku })
export const getAllocationReservations = (sku?: string) =>
  request<{ items: import('./types').AllocationReservation[]; stale: number }>(
    'GET', `/allocation/reservations${sku ? `?sku=${encodeURIComponent(sku)}` : ''}`)
// ── Purchase budgets (a cap on purchasing spend) ────────────────────────────
export const listBudgets = (includeInactive = false) =>
  request<{ items: import('./types').PurchaseBudget[]; scope: 'company' | 'warehouses'; currency: string }>(
    'GET', `/inventory/budgets${includeInactive ? '?include_inactive=true' : ''}`)
export const createBudget = (body: import('./types').BudgetInput) =>
  request<import('./types').PurchaseBudget>('POST', '/inventory/budgets', body)
export const reviseBudget = (rootId: string, expectedRevision: number, changes: Partial<import('./types').BudgetInput>) =>
  request<import('./types').PurchaseBudget>(
    'PATCH', `/inventory/budgets/${encodeURIComponent(rootId)}`, { expected_revision: expectedRevision, ...changes })
export const getBudgetStatus = (budgetId?: string, opts?: RequestOpts) =>
  request<import('./types').BudgetStatus>(
    'GET', `/inventory/budget/status${budgetId ? `?budget_id=${encodeURIComponent(budgetId)}` : ''}`, undefined, opts)
export const getBudgetPlan = (budgetId?: string, sessionId?: string, opts?: RequestOpts) =>
  request<import('./types').BudgetPlan>(
    'POST', '/inventory/budget/plan', { budget_id: budgetId ?? null, session_id: sessionId ?? null }, opts)
export const checkBudgetOrder = (
  lines: { sku: string; qty: number; unit_cost: number | null; currency?: string | null; supplier?: string | null; supplier_id?: string | null }[],
  destinationWarehouse?: string,
  opts?: RequestOpts,
  costCenterId?: string,
) =>
  request<{ exceeded: import('./types').BudgetExceeded[] }>(
    'POST', '/inventory/budget/check',
    { lines, destination_warehouse: destinationWarehouse ?? null, cost_center_id: costCenterId ?? null }, opts)

// ── Blanket supply contracts (their releases become committed demand) ───────
export const getSupplyContracts = () =>
  request<{ statuses: import('./types').SupplyContractStatus[]; items: import('./types').SupplyContract[] }>('GET', '/supply-contracts')
export const getSupplyContract = (rootId: string) =>
  request<import('./types').SupplyContract>('GET', `/supply-contracts/${encodeURIComponent(rootId)}`)
export const previewSupplyContract = (terms: import('./types').SupplyContractTerms) =>
  request<{ releases: { sku: string; date: string; quantity: number }[]; lines: { sku: string; total_quantity: number }[] }>(
    'POST', '/supply-contracts/preview', terms)
export const createSupplyContract = (terms: import('./types').SupplyContractTerms, status: 'draft' | 'active') =>
  request<import('./types').SupplyContract>('POST', '/supply-contracts', { ...terms, status })
export const reviseSupplyContract = (rootId: string, terms: import('./types').SupplyContractTerms, expectedRevision: number) =>
  request<import('./types').SupplyContract>('POST', `/supply-contracts/${encodeURIComponent(rootId)}/revisions`,
    { ...terms, expected_revision: expectedRevision })
export const setSupplyContractStatus = (rootId: string, status: 'active' | 'closed' | 'cancelled', expectedRevision: number) =>
  request<import('./types').SupplyContract>('POST', `/supply-contracts/${encodeURIComponent(rootId)}/status`,
    { status, expected_revision: expectedRevision })

// ── Recurring delivery schedules (served by the Python API) ─
export const getRecurringDeliveries = () =>
  request<{ statuses: import('./types').RecurringDeliveryStatus[]; items: import('./types').RecurringDelivery[] }>(
    'GET', '/recurring-deliveries')
export const getRecurringDelivery = (id: string) =>
  request<import('./types').RecurringDelivery>('GET', `/recurring-deliveries/${encodeURIComponent(id)}`)
export const previewRecurringDelivery = (terms: import('./types').RecurringDeliveryTerms) =>
  request<import('./types').RecurringDeliveryPreview>('POST', '/recurring-deliveries/preview', terms)
export const createRecurringDelivery = (terms: import('./types').RecurringDeliveryTerms) =>
  request<import('./types').RecurringDelivery>('POST', '/recurring-deliveries', terms)
export const reviseRecurringDelivery = (id: string, terms: import('./types').RecurringDeliveryTerms, expectedRevision: number) =>
  request<import('./types').RecurringDelivery>('PATCH', `/recurring-deliveries/${encodeURIComponent(id)}`,
    { ...terms, expected_revision: expectedRevision })
export const setRecurringDeliveryStatus = (id: string, status: import('./types').RecurringDeliveryStatus, expectedRevision: number) =>
  request<import('./types').RecurringDelivery>('POST', `/recurring-deliveries/${encodeURIComponent(id)}/status`,
    { status, expected_revision: expectedRevision })
// Renewal tracking (served by the Python API).
export const getContractRenewals = (withinDays = 90, bucket?: import('./types').ContractRenewalBucket) =>
  request<import('./types').ContractRenewalList>(
    'GET', `/supply-contracts/renewals?within_days=${withinDays}${bucket ? `&bucket=${bucket}` : ''}`)
export const getContractComparison = (rootId: string) =>
  request<import('./types').ContractComparisonResponse>(
    'GET', `/supply-contracts/${encodeURIComponent(rootId)}/comparison`)
export const renewSupplyContract = (rootId: string, expectedRevision: number) =>
  request<import('./types').ContractRenewResult>(
    'POST', `/supply-contracts/${encodeURIComponent(rootId)}/renew`, { expected_revision: expectedRevision })

// ── Demand plan versions (a frozen plan and its sign-off; changes no purchase) ─
export const listDemandPlans = (opts?: RequestOpts) =>
  request<import('./types').DemandPlanList>('GET', '/demand-plans', undefined, opts)
export const createDemandPlan = (body: { name: string; session_id?: string | null; horizon_periods?: number | null; note?: string | null }) =>
  request<import('./types').DemandPlanVersion>('POST', '/demand-plans', body)
export const getDemandPlan = (id: string) =>
  request<import('./types').DemandPlanVersion>('GET', `/demand-plans/${encodeURIComponent(id)}`)
export const getDemandPlanLines = (id: string, opts?: { q?: string; offset?: number; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.q) q.set('q', opts.q)
  if (opts?.offset) q.set('offset', String(opts.offset))
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<import('./types').DemandPlanLines>('GET', `/demand-plans/${encodeURIComponent(id)}/lines${qs ? `?${qs}` : ''}`)
}
export const diffDemandPlans = (a: string, b: string, limit = 50) =>
  request<import('./types').DemandPlanDiff>(
    'GET', `/demand-plans/diff?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}&limit=${limit}`)
export const getDemandPlanAccuracy = (id: string) =>
  request<import('./types').DemandPlanAccuracy>('GET', `/demand-plans/${encodeURIComponent(id)}/accuracy`)
export const decideDemandPlan = (id: string, action: 'submit' | 'approve' | 'reject', comment?: string) =>
  request<import('./types').DemandPlanVersion>(
    'POST', `/demand-plans/${encodeURIComponent(id)}/${action}`, { comment: comment || null })
export const commentDemandPlan = (id: string, comment: string) =>
  request<import('./types').DemandPlanVersion>('POST', `/demand-plans/${encodeURIComponent(id)}/comments`, { comment })

// ── S&OP forecast consensus (served by the Python API; percentages are basis points) ─
export const getConsensusSettings = () =>
  request<import('./types').ConsensusSettings>('GET', '/consensus/settings')
export const saveConsensusSettings = (body: {
  rule: import('./types').ConsensusRuleName
  priority: import('./types').ConsensusFunction[]
  weights: Record<import('./types').ConsensusFunction, number>
  cap_down_bp: number; cap_up_bp: number
  members?: Record<import('./types').ConsensusFunction, string[]>
}) => request<import('./types').ConsensusSettings>('PUT', '/consensus/settings', body)
export const listConsensusSubmissions = (sessionId: string, opts?: { sku?: string; includeSuperseded?: boolean; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.sku) q.set('sku', opts.sku)
  if (opts?.includeSuperseded) q.set('include_superseded', 'true')
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<import('./types').ConsensusSubmissionList>(
    'GET', `/sessions/${encodeURIComponent(sessionId)}/consensus/submissions${qs ? `?${qs}` : ''}`)
}
export const createConsensusSubmission = (sessionId: string, body: {
  sku: string; function: import('./types').ConsensusFunction; start_date: string; end_date: string
  pct_bp: number; reason_code: string; reason_note?: string | null
}) => request<import('./types').ConsensusSubmission>(
  'POST', `/sessions/${encodeURIComponent(sessionId)}/consensus/submissions`, body)
export const getConsensusPreview = (sessionId: string, opts?: { sku?: string; offset?: number; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.sku) q.set('sku', opts.sku)
  if (opts?.offset) q.set('offset', String(opts.offset))
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<import('./types').ConsensusPreview>(
    'GET', `/sessions/${encodeURIComponent(sessionId)}/consensus/preview${qs ? `?${qs}` : ''}`)
}
export const proposeConsensus = (sessionId: string, body: { name: string; note?: string | null }) =>
  request<import('./types').ConsensusVersionDetail>(
    'POST', `/sessions/${encodeURIComponent(sessionId)}/consensus/versions`, body)
export const listConsensusVersions = (sessionId?: string) =>
  request<import('./types').ConsensusVersionList>(
    'GET', `/consensus/versions${sessionId ? `?session_id=${encodeURIComponent(sessionId)}` : ''}`)
export const getConsensusVersion = (id: string, opts?: { sku?: string; offset?: number; limit?: number }) => {
  const q = new URLSearchParams()
  if (opts?.sku) q.set('sku', opts.sku)
  if (opts?.offset) q.set('offset', String(opts.offset))
  if (opts?.limit) q.set('limit', String(opts.limit))
  const qs = q.toString()
  return request<import('./types').ConsensusVersionDetail>(
    'GET', `/consensus/versions/${encodeURIComponent(id)}${qs ? `?${qs}` : ''}`)
}
export const decideConsensus = (id: string, action: 'approve' | 'reject' | 'withdraw', comment?: string) =>
  request<import('./types').ConsensusVersionDetail>(
    'POST', `/consensus/versions/${encodeURIComponent(id)}/${action}`, { comment: comment || null })
export const getConsensusFva = (sessionId: string) =>
  request<import('./types').ConsensusFva>('GET', `/sessions/${encodeURIComponent(sessionId)}/consensus/fva`)
export const refreshConsensusEvidence = (sessionId: string) =>
  request<import('./types').ConsensusEvidenceRefresh>(
    'POST', `/sessions/${encodeURIComponent(sessionId)}/consensus/evidence/refresh`, {})

/** `datasetId`: grade against this sales file; omitted, the backend picks the
 *  one with the most graded points (the same file /precision compares with). */
export const getAdjustmentValueAdded = (sessionId: string, datasetId?: string, opts?: RequestOpts) =>
  request<import('./types').AdjustmentValueAdded>(
    'GET', `/sessions/${encodeURIComponent(sessionId)}/adjustments/value-added${
      datasetId ? `?dataset_id=${encodeURIComponent(datasetId)}` : ''}`, undefined, opts)

export const sendPOToSuppliers = (poLogId: string, opts?: { requestConfirmation?: boolean }) =>
  request<import('./types').SendPOResult>(
    'POST', `/inventory/po/${poLogId}/send`,
    // No body when the caller did not choose: the server then sends exactly what
    // it always sent (no confirmation link).
    opts?.requestConfirmation === undefined
      ? undefined
      : { request_confirmation: opts.requestConfirmation },
  )

// ── Supplier confirmation link (buyer side) ──────────────────────────────────
export const getPOConfirmationSummary = () =>
  request<import('./types').POConfirmationSummary[]>(
    'GET', '/inventory/po-confirmations', undefined, { silent: true })
export const getPOConfirmations = (poLogId: string) =>
  request<import('./types').POConfirmationRequest[]>(
    'GET', `/inventory/po/${encodeURIComponent(poLogId)}/confirmations`)
export const acceptPOConfirmation = (poLogId: string, confirmationId: string) =>
  request<{ changed: boolean }>(
    'POST', `/inventory/po/${encodeURIComponent(poLogId)}/confirmations/${encodeURIComponent(confirmationId)}/accept`)
export const reopenPOConfirmationLink = (poLogId: string, requestId: string) =>
  request<{ changed: boolean }>(
    'POST', `/inventory/po/${encodeURIComponent(poLogId)}/confirmation-links/${encodeURIComponent(requestId)}/reopen`)
export const revokePOConfirmationLink = (poLogId: string, requestId: string) =>
  request<{ changed: boolean }>(
    'POST', `/inventory/po/${encodeURIComponent(poLogId)}/confirmation-links/${encodeURIComponent(requestId)}/revoke`)

// Undoing a reception or a send. These exist because the WhatsApp assistant
// was not allowed to record either action while they were irreversible — see
// the comment above `WRITE_TOOLS` in backend/whatsapp/tools.py. Both are
// analyst-or-above and both refuse rather than guess: an un-receive fails if
// the units have already been sold, an un-send fails once goods arrived.
export const unreceivePO = (poLogId: string) =>
  request<{ ok: boolean }>('POST', `/inventory/po/${poLogId}/unreceive`)

export const unsendPO = (poLogId: string) =>
  request<{ ok: boolean }>('POST', `/inventory/po/${poLogId}/unsend`)

// The supplier's invoice for this order is settled (or, undone, owed again).
// Idempotent: `changed: false` means it already was. Analyst-or-above; only a
// sent order can be marked paid (409 `po_paid_requires_sent`).
export interface POPaymentResult {
  po_log_id: string
  paid_at:   string | null
  paid_by:   string | null
  changed:   boolean
}
export const markPOPaid = (poLogId: string) =>
  request<POPaymentResult>('POST', `/inventory/po/${poLogId}/mark-paid`)

export const markPOUnpaid = (poLogId: string) =>
  request<POPaymentResult>('POST', `/inventory/po/${poLogId}/mark-unpaid`)

// Cancel an order nothing was received against (409 `po_cancel_after_reception`
// / `po_cancel_after_payment` otherwise), and reopen it. Both idempotent.
export interface POCancelResult {
  po_log_id:     string
  cancelled_at:  string | null
  cancel_reason: string | null
  changed:       boolean
}
export const cancelPO = (poLogId: string, reason?: string) =>
  request<POCancelResult>('POST', `/inventory/po/${poLogId}/cancel`, reason ? { reason } : {})

export const uncancelPO = (poLogId: string) =>
  request<POCancelResult>('POST', `/inventory/po/${poLogId}/uncancel`)

/** "Cerrar saldo": what is still pending on a part-received order stops
 *  counting as on its way; each line records what was short-closed. */
export interface POBalanceResult {
  po_log_id:          string
  reception_status:   string
  balance_closed_at:  string | null
  short_closed_units: number
  short_closed_lines: { sku: string; short_closed_qty: number }[]
  changed:            boolean
}
export const closePOBalance = (poLogId: string) =>
  request<POBalanceResult>('POST', `/inventory/po/${poLogId}/close-balance`)

export const reopenPOBalance = (poLogId: string) =>
  request<POBalanceResult>('POST', `/inventory/po/${poLogId}/reopen-balance`)

export const getSupplierScorecard = () =>
  request<import('./types').SupplierScorecardRow[]>('GET', '/inventory/suppliers/scorecard')

export const getOverduePOs = (opts?: RequestOpts) =>
  request<import('./types').OverdueReception[]>('GET', '/inventory/po/overdue', undefined, opts)

export const getSupplierContactHealth = (opts?: RequestOpts) =>
  request<import('./types').SupplierContactHealthRow[]>('GET', '/inventory/suppliers/contact-health', undefined, opts)

export const getSupplierLeadTimeAlerts = (opts?: RequestOpts) =>
  request<import('./types').SupplierLeadTimeAlert[]>('GET', '/inventory/suppliers/lead-time-alerts', undefined, opts)

// ── Supplier price breaks (feature 3.5) ──────────────────────────────────────
export const getPriceBreaks = (params?: { supplier_id?: string; sku?: string }) => {
  const qs = new URLSearchParams()
  if (params?.supplier_id) qs.set('supplier_id', params.supplier_id)
  if (params?.sku) qs.set('sku', params.sku)
  const suffix = qs.toString() ? `?${qs.toString()}` : ''
  return request<import('./types').PriceBreak[]>('GET', `/inventory/price-breaks${suffix}`)
}

export const upsertPriceBreak = (
  supplierId: string,
  body: { sku: string; min_qty: number; unit_price: number; notes?: string },
) =>
  request<import('./types').PriceBreak>(
    'POST', `/inventory/suppliers/${supplierId}/price-breaks`, body,
  )

export const deletePriceBreak = (priceBreakId: string) =>
  request<void>('DELETE', `/inventory/price-breaks/${priceBreakId}`)

// ── Purchasing autopilot ────────────────────────────────────────────────────
export const listAutopilotRules = () =>
  request<{ items: import('./types').AutopilotRule[] }>('GET', '/inventory/autopilot/rules')

export const saveAutopilotRule = (
  supplierId: string,
  body: Partial<Pick<import('./types').AutopilotRule,
    'enabled' | 'mode' | 'max_order_total' | 'min_receptions' | 'require_within_budget'>>,
) => request<import('./types').AutopilotRule>('PUT', `/inventory/autopilot/rules/${supplierId}`, body)

export const getAutopilotPreview = () =>
  request<import('./types').AutopilotPreview>('GET', '/inventory/autopilot/preview')

export const runAutopilotNow = () =>
  request<import('./types').AutopilotRunSummary>('POST', '/inventory/autopilot/run')

export const listAutopilotRuns = (limit = 5) =>
  request<{ items: import('./types').AutopilotRun[] }>('GET', `/inventory/autopilot/runs?limit=${limit}`)

// Evaluated against the cart the browser holds, so the quantities the buyer
// actually edited are what gets judged.
export const evaluatePriceBreaks = (
  sessionId: string,
  // `supplier_id` is the supplier the buyer has on the line right now. Without
  // it the backend reads the supplier off the status row, so a line whose
  // supplier was switched kept being quoted the previous one's ladder
  // (stability 11.14).
  items: { sku: string; quantity: number; supplier_id?: string }[],
) =>
  request<import('./types').PriceBreakEvaluation>(
    'POST', `/inventory/price-breaks/evaluate?session_id=${sessionId}`, { items },
  )

// ── Cash calendar (feature 3.6) ──────────────────────────────────────────────
export const getCashCalendar = (horizonDays = 30) =>
  request<import('./types').CashCalendar>(
    'GET', `/inventory/cash-calendar?horizon_days=${horizonDays}`,
  )

export const checkCashFit = (
  body: {
    items: { sku?: string | null; supplier_name?: string | null; quantity: number; unit_cost?: number | null }[]
    budget?: number
  },
  horizonDays = 30,
) =>
  request<import('./types').CashFitResult>(
    'POST', `/inventory/cash-calendar/fit?horizon_days=${horizonDays}`, body,
  )

// ── Event / promo impact simulator ───────────────────────────────────────────
export const simulateEvent = (body: {
  session_id: string
  event_id?: string
  start_date?: string
  end_date?: string
  multiplier?: number
  name?: string
}) =>
  request<import('./types').EventSimulationResult>('POST', '/inventory/events/simulate', body)

export const logPOGeneration = (
  sessionId: string,
  items?: POLineDecision[],
  destinationWarehouse?: string,
  opts?: RequestOpts,
  budgetOverrideReason?: string,
  costCenterId?: string,
) => {
  // destination_warehouse omitted = tenant default warehouse (mono-warehouse
  // tenants never send it, so their behavior is byte-identical to before 5.4).
  const body: {
    items?: POLineDecision[]; destination_warehouse?: string; budget_override_reason?: string
    cost_center_id?: string
  } = {}
  if (items && items.length) body.items = items
  if (destinationWarehouse) body.destination_warehouse = destinationWarehouse
  if (budgetOverrideReason && budgetOverrideReason.trim()) body.budget_override_reason = budgetOverrideReason.trim()
  if (costCenterId) body.cost_center_id = costCenterId
  return request<POLogEntry>(
    'POST',
    `/inventory/log-po?session_id=${sessionId}`,
    Object.keys(body).length ? body : undefined,
    opts,
  )
}

export const getMorningBriefing = (sessionId: string, serviceLevel = 0.95, opts?: RequestOpts) =>
  request<MorningBriefing>(
    'GET',
    `/inventory/morning-briefing?session_id=${sessionId}&service_level=${serviceLevel}`,
    undefined, opts,
  )

export const setUserPermissions = (id: string, permissions: string[]) =>
  request<{ user_id: string; permissions: string[] }>('PATCH', `/users/${id}/permissions`, { permissions })

export const resendVerification = (id: string) =>
  request<{ message: string; email: string }>('POST', `/users/${id}/resend-verification`)

// ── User Preferences ──────────────────────────────────────────────────────────
export const getPreferences = (opts?: RequestOpts) =>
  request<import('./types').UserPreferences>('GET', '/me/preferences', undefined, opts)

export const updatePreferences = (body: import('./types').UserPreferencesPatch) =>
  request<import('./types').UserPreferences>('PATCH', '/me/preferences', body)

// ── Team messaging (direct messages between users of the tenant) ──────────────
export const getDmContacts = (opts?: RequestOpts) =>
  request<import('./types').DmContact[]>('GET', '/messages/contacts', undefined, opts)

export const getDmConversations = (opts?: RequestOpts) =>
  request<import('./types').DmConversation[]>('GET', '/messages/conversations', undefined, opts)

export const getDmUnreadCount = () =>
  request<{ unread: number }>('GET', '/messages/unread-count', undefined, { silent: true, background: true })

export const getDmThread = (withUser: string, before?: number, opts?: RequestOpts) =>
  request<import('./types').DmThread>(
    'GET', `/messages/thread?with_user=${encodeURIComponent(withUser)}${before ? `&before=${before}` : ''}`,
    undefined, opts,
  )

export const sendDm = (recipientId: string, body: string) =>
  request<import('./types').DirectMessage>('POST', '/messages', { recipient_id: recipientId, body })

export const markDmRead = (withUser: string) =>
  request<{ read: boolean }>('POST', '/messages/read', { with_user: withUser })

// ── Activity Logs ─────────────────────────────────────────────────────────────
export const getActivityLogs = (params?: { limit?: number; offset?: number; action?: string }) => {
  const q = new URLSearchParams()
  if (params?.limit  !== undefined) q.set('limit',  String(params.limit))
  if (params?.offset !== undefined) q.set('offset', String(params.offset))
  if (params?.action)               q.set('action', params.action)
  const qs = q.toString()
  return request<import('./types').ActivityLogsResponse>('GET', `/me/activity${qs ? `?${qs}` : ''}`)
}

export const getActivityActionTypes = () =>
  request<string[]>('GET', '/me/activity/action-types')

// ── Platform Models ───────────────────────────────────────────────────────────
export const getPlatformModels = () =>
  request<import('./types').PlatformModel[]>('GET', '/models')

// ── Statistical Analysis ──────────────────────────────────────────────────────
// ── SKU Intelligence ──────────────────────────────────────────────────────────
export const getSkuIntelligence = (
  sessionId: string,
  sku: string,
  params?: { model?: string; granularity?: string; agg?: string },
  opts?: RequestOpts,
) => {
  const q = new URLSearchParams()
  if (params?.model)       q.set('model',       params.model)
  if (params?.granularity) q.set('granularity', params.granularity)
  if (params?.agg)         q.set('agg',         params.agg)
  const qs = q.toString()
  return request<import('./types').SkuIntelligenceData>(
    'GET',
    `/sessions/${sessionId}/sku-intelligence/${encodeURIComponent(sku)}${qs ? `?${qs}` : ''}`,
    undefined, opts,
  )
}

/** The whole catalogue summed into one series (champion forecast per SKU), in
 *  the same envelope as `getSkuIntelligence`. Feeds the session comparison's
 *  "all SKUs" option. */
export const getForecastTotal = (
  sessionId: string,
  params?: { granularity?: string },
  opts?: RequestOpts,
) => {
  const qs = params?.granularity ? `?granularity=${encodeURIComponent(params.granularity)}` : ''
  return request<import('./types').ForecastTotalData>(
    'GET', `/sessions/${sessionId}/forecast-total${qs}`, undefined, opts,
  )
}

/** STL split of one SKU's history into trend / seasonal / residual.
 *
 *  Refuses rather than degrades: too little history comes back as a 422 with
 *  `decomposition_history_too_short` and the numbers needed to explain it. */
export const getSkuDecomposition = (
  sessionId: string,
  sku: string,
  params?: { granularity?: string },
  opts?: RequestOpts,
) => {
  const q = new URLSearchParams()
  if (params?.granularity) q.set('granularity', params.granularity)
  const qs = q.toString()
  return request<import('./types').DecompositionData>(
    'GET',
    `/sessions/${sessionId}/decomposition/${encodeURIComponent(sku)}${qs ? `?${qs}` : ''}`,
    undefined, opts,
  )
}

// ── Currency (the customer's own money, not what StockAI costs) ─────────────────
export const getTenantCurrency = (opts?: RequestOpts) =>
  request<{
    current: import('./currency').CurrencyInfo
    supported: import('./currency').CurrencyInfo[]
  }>('GET', '/tenant/currency', undefined, opts)

/** Admin only. Relabels existing figures; it does not convert them. */
export const setTenantCurrency = (code: string) =>
  request<{ current: import('./currency').CurrencyInfo }>(
    'PATCH', '/tenant/currency', { code })

// ── Exchange rates (multi-currency; tenant-entered, never fetched from a feed) ──
/** The rate is TEXT on purpose: it is exact decimal, never a float. */
export const listExchangeRates = (params?: { currency?: string; limit?: number; offset?: number }, opts?: RequestOpts) => {
  const q = new URLSearchParams()
  if (params?.currency) q.set('currency', params.currency)
  if (params?.limit != null) q.set('limit', String(params.limit))
  if (params?.offset != null) q.set('offset', String(params.offset))
  const qs = q.toString()
  return request<import('./types').ExchangeRateList>('GET', `/tenant/currency/rates${qs ? `?${qs}` : ''}`, undefined, opts)
}

/** Admin only. `rate`: 1 unit of `currency` in the company's own currency, as text. */
export const createExchangeRate = (body: {
  currency: string; rate: string; effective_date?: string; source_note?: string | null
}) => request<import('./types').ExchangeRate>('POST', '/tenant/currency/rates', body)

export const updateExchangeRate = (id: string, body: { rate?: string; source_note?: string | null }) =>
  request<import('./types').ExchangeRate>('PATCH', `/tenant/currency/rates/${encodeURIComponent(id)}`, body)

export const deleteExchangeRate = (id: string) =>
  request<{ deleted: boolean; id: string }>('DELETE', `/tenant/currency/rates/${encodeURIComponent(id)}`)

export const analyzeDataSource = (
  id: string,
  params: { date_col: string; target_col: string; sku_col?: string; sheet?: string; date_from?: string; date_to?: string },
) => {
  const q = new URLSearchParams({ date_col: params.date_col, target_col: params.target_col })
  if (params.sku_col)   q.set('sku_col',   params.sku_col)
  if (params.sheet)     q.set('sheet',     params.sheet)
  if (params.date_from) q.set('date_from', params.date_from)
  if (params.date_to)   q.set('date_to',   params.date_to)
  return request<import('./types').AnalysisResult>('GET', `/data-sources/${id}/analyze?${q}`)
}

export const analyzeSkuDetail = (
  id: string,
  sku: string,
  params: { date_col: string; target_col: string; sku_col?: string; sheet?: string; date_from?: string; date_to?: string },
) => {
  const q = new URLSearchParams({ date_col: params.date_col, target_col: params.target_col })
  if (params.sku_col)   q.set('sku_col',   params.sku_col)
  if (params.sheet)     q.set('sheet',     params.sheet)
  if (params.date_from) q.set('date_from', params.date_from)
  if (params.date_to)   q.set('date_to',   params.date_to)
  return request<import('./types').SkuDetailResult>(
    'GET', `/data-sources/${id}/analyze/${encodeURIComponent(sku)}?${q}`,
  )
}

// ── Documents ─────────────────────────────────────────────────────────────────
export interface DocumentMeta {
  id: string
  name: string
  original_name: string
  file_type: string
  file_size: number
  status: 'PENDING' | 'INDEXING' | 'INDEXED' | 'FAILED'
  chunk_count: number | null
  page_count: number | null
  error: string | null
  uploaded_by: string | null
  uploaded_at: string | null
  indexed_at: string | null
}

export const listDocuments = () =>
  request<DocumentMeta[]>('GET', '/documents')

export const uploadDocument = (fd: FormData) =>
  request<DocumentMeta>('POST', '/documents', fd)

export const getDocumentStatus = (docId: string) =>
  request<{ doc_id: string; status: string; chunk_count: number | null; page_count: number | null; error: string | null }>(
    'GET', `/documents/${docId}/status`,
  )

export const deleteDocument = (docId: string) =>
  request<{ deleted: string }>('DELETE', `/documents/${docId}`)

export function getDocumentContentUrl(docId: string): string {
  const base = (process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')
  return `${base}/api/v1/documents/${docId}/content`
}

// ── Suppliers ─────────────────────────────────────────────────────────────────
export const listSuppliers    = (opts?: RequestOpts) =>
  request<Supplier[]>('GET', '/inventory/suppliers', undefined, opts)

/** One server-side page of active suppliers; `total` counts the search match. */
export const listSuppliersPage = (
  params: { limit?: number; offset?: number; q?: string }, opts?: RequestOpts,
) => {
  const qs = new URLSearchParams({
    limit: String(params.limit ?? 50), offset: String(params.offset ?? 0),
  })
  if (params.q && params.q.trim()) qs.set('q', params.q.trim())
  return request<import('./types').SuppliersPageResponse>(
    'GET', `/inventory/suppliers/page?${qs.toString()}`, undefined, opts)
}

/** What the form may send. `lead_time_days` is nullable on the way IN and a
 *  number on the way out: leaving it empty is how a supplier is created
 *  WITHOUT declaring a lead time, which is what stops the scorecard printing
 *  "DECLARADO 15d" for a supplier who declared nothing (stability 11.32). */
export type SupplierInput =
  Omit<Supplier, 'id' | 'tenant_id' | 'created_at' | 'active' | 'lead_time_days'>
  & { lead_time_days: number | null }

export const createSupplier   = (body: SupplierInput) =>
  request<Supplier>('POST', '/inventory/suppliers', body)

export const updateSupplier   = (id: string, body: Partial<SupplierInput>) =>
  request<Supplier>('PATCH', `/inventory/suppliers/${id}`, body)

export const deleteSupplier   = (id: string) =>
  request<void>('DELETE', `/inventory/suppliers/${id}`)

/** Undo a deactivation (idempotent). The deactivated row is hidden from every
 *  list; its id reaches the screen through the create conflict
 *  `supplier_name_taken_by_deactivated` (`params.supplier_id`). */
export const reactivateSupplier = (id: string) =>
  request<Supplier>('POST', `/inventory/suppliers/${id}/reactivate`)

/** Manual purchase order — supplier chosen explicitly, no forecast session. */
/** Deliver a PO to the buyer's own WhatsApp; always returns text + wa.me link. */
export const sendPOToSelf = (poLogId: string) =>
  request<{ sent: boolean; has_number: boolean; message_text: string; wa_me_url: string }>(
    'POST', `/inventory/po/${poLogId}/send-to-me`,
  )

export const createManualPO = (body: {
  supplier_id: string
  lines: { sku: string; qty: number; unit_cost?: number; currency?: string; display_name?: string }[]
  destination_warehouse?: string
}, opts?: RequestOpts) =>
  request<POLogEntry>('POST', '/inventory/po', body, opts)

export const getSkuSuppliers  = (sku: string) =>
  request<SkuSupplier[]>('GET', `/inventory/stock/${encodeURIComponent(sku)}/suppliers`)

export const assignSkuSupplier = (sku: string, supplierId: string, body: {
  is_primary?: boolean; unit_cost?: number; currency?: string; moq?: number; lead_time_days?: number
}) =>
  request<SkuSupplier>('PUT', `/inventory/stock/${encodeURIComponent(sku)}/suppliers/${supplierId}`, body)

export const removeSkuSupplier = (sku: string, supplierId: string) =>
  request<void>('DELETE', `/inventory/stock/${encodeURIComponent(sku)}/suppliers/${supplierId}`)

// ── Dead capital / "capital parado" ───────────────────────────────────────────
// Needs no session: it ranks money that has not moved by real stock-level
// history alone. `windowDays` is a screen filter (default 90), never a
// setting stored per tenant.
export const getExpiryRisk = () =>
  request<import('./types').ExpiryRiskResponse>('GET', '/inventory/expiry-risk')
export const listLots = (sku?: string) =>
  request<import('./types').InventoryLot[]>('GET', `/inventory/lots${sku ? `?sku=${encodeURIComponent(sku)}` : ''}`)
export const createLot = (body: { sku: string; warehouse?: string; lot_code?: string; expiry_date: string; quantity: number }) =>
  request<import('./types').InventoryLot>('POST', '/inventory/lots', body)
export const deleteLot = (lotId: string) =>
  request<void>('DELETE', `/inventory/lots/${encodeURIComponent(lotId)}`)

export const getDeadCapital = (windowDays = 90) =>
  request<DeadCapitalResponse>('GET', `/inventory/dead-capital?window_days=${windowDays}`)

// ── Supplier cost inflation / margin erosion (stability.md #20, 5-6) ─────────
// Neither needs a session: both read `inventory_po_items.unit_cost` from
// orders that were actually RECEIVED. See `cost_alerts.py`.
export const getSupplierCostInflation = (windowDays = 365) =>
  request<SupplierCostInflationResponse>('GET', `/inventory/supplier-cost-inflation?window_days=${windowDays}`)

export const getMarginErosion = (windowDays = 365, minErosionPts = 0.5) =>
  request<MarginErosionResponse>(
    'GET', `/inventory/margin-erosion?window_days=${windowDays}&min_erosion_pts=${minErosionPts}`)

// ── The forecast in money (stability.md #20, item 1) ──────────────────────────
// Omit `sessionId` and the endpoint uses the tenant's active-period session,
// same fallback as getInventoryStatus.
export const getForecastMoney = (sessionId?: string) =>
  request<ForecastMoneyResponse>(
    'GET', `/inventory/forecast-money${sessionId ? `?session_id=${sessionId}` : ''}`)

// ── "What did it cost me to ignore you" (stability.md 19.4) ──────────────────
// Dates are `YYYY-MM-DD` (a plain `date`, no time component) — omit either
// bound and the backend defaults to the last 30 days ending today.
export const getCostOfIgnoring = (fromDate?: string, toDate?: string, poWindowDays = 14) => {
  const params = new URLSearchParams()
  if (fromDate) params.set('from_date', fromDate)
  if (toDate) params.set('to_date', toDate)
  params.set('po_window_days', String(poWindowDays))
  return request<CostOfIgnoringResponse>('GET', `/inventory/recommendation-log/cost-of-ignoring?${params}`)
}

// ── Decision quality (stability.md 17b) ──────────────────────────────────────
// Every ordered SKU on a standing PO, scored once the order is complete: did
// the stock last the lead time, the cover it landed on, and whether it came
// within the lead time the plan assumed. Read-only; dates are `YYYY-MM-DD`
// ORDER dates (default: the last 180 days).
export interface DecisionQualityReading {
  decisions: number
  open: number
  overdue: number
  complete: number
  without_context: number
  service: {
    measured: number; unmeasured: number; stockouts: number
    achieved_rate: number | null; promised_rate: number | null
    promised_measured: number; achieved_rate_where_promised: number | null
  }
  on_time: { measured: number; on_time: number; rate: number | null; mean_days_late: number | null }
  cover: { measured: number; median_weeks: number | null; overstocked: number; overstocked_rate: number | null }
}
export interface DecisionQualityResponse {
  window: { from: string; to: string }
  measuring_since: {
    plan_of_the_day: string | null
    promised_service_level: string | null
    stock_on_arrival: string | null
  }
  grace_days: number
  context_lookback_days: number
  summary: DecisionQualityReading
  by_abc: (DecisionQualityReading & { abc_class: string | null })[]
  by_supplier: (DecisionQualityReading & { supplier: string | null })[]
  by_sku: (DecisionQualityReading & { sku: string; display_name: string | null })[]
  trend: (DecisionQualityReading & { month: string })[]
}

export const getDecisionQuality = (fromDate?: string, toDate?: string) => {
  const params = new URLSearchParams()
  if (fromDate) params.set('from_date', fromDate)
  if (toDate) params.set('to_date', toDate)
  const qs = params.toString()
  return request<DecisionQualityResponse>('GET', `/inventory/decision-quality${qs ? `?${qs}` : ''}`)
}

// ── "Why is today's number different" (stability.md 19.7) ───────────────────
// Read-only, no session: the recommendation log the semáforo itself writes on
// every computation. `available: false` means the log has fewer than two
// recorded days for this SKU yet, not an error.
export const getWhyChanged = (sku: string) =>
  request<WhyChangedResponse>('GET', `/inventory/recommendation-log/${encodeURIComponent(sku)}/why-changed`)

// Omit `horizonDays` and the endpoint derives it from the tenant's active
// (period, horizon) — their own planning window.
//
// The panel used to hardcode 30 days, which is where this hurt: at 30 days the
// MILP hits its 10s ceiling even on five SKUs and degrades to the greedy
// fallback, and that fallback ignores transfers ENTIRELY. Measured on a
// three-warehouse tenant: 14 days solved optimally with 22 transfers and 2
// purchase lines; 30 days fell back to 5 purchase lines and no transfers — the
// opposite advice, presented as "the optimisation plan". Asking for the horizon
// the buyer actually plans on is both more honest and far likelier to solve.
/** The Panel's recommendations fitted to budget, MOQ, case packs, price
 *  breaks, supplier minimums, containers and joint replenishment. Read-only. */
export const getPurchasePlan = (sessionId: string) =>
  request<PurchasePlanResponse>(
    'GET', `/inventory/purchase-plan?session_id=${encodeURIComponent(sessionId)}`)

export const optimizeInventory = (sessionId: string, horizonDays?: number) => {
  const horizon = horizonDays != null ? `&horizon_days=${horizonDays}` : ''
  return request<OptimizationResponse>(
    'GET', `/inventory/optimize?session_id=${sessionId}${horizon}`,
  )
}

// ── AI Narrative Intelligence ─────────────────────────────────────────────────
// `silent: true` — the caller already renders a rules-based summary when this
// fails or takes too long, and it says so on screen ("Análisis basado en
// reglas"). The global toast has no way to know that, so it was raising "Algo
// falló de nuestro lado" over a panel that had already recovered — and, because
// the request outlived the navigation, sometimes on a completely different
// page. A degraded AI summary is not an error the buyer needs to act on.
// `language` is the reader's active UI language. The narrative is written by a
// model, so the language has to travel with the request: without it the answer
// always came back in Spanish, under an English heading, on an English page.
export const getMorningNarrative = (
  sessionId: string, profile = 'distributor', language = 'es',
) =>
  request<import('./types').MorningNarrative>(
    'POST', '/ai/narrative/morning', { session_id: sessionId, profile, language },
    { silent: true },
  )


// Advice over the company's own data (backend/advice/). `silent` for the same
// reason as the narrative: both panels render their own state, and a failed
// advice panel must not raise a toast over a purchasing screen that works.
export const getAdvice = (language = 'es') =>
  request<import('./types').AdviceResponse>(
    'GET', `/ai/advice?language=${encodeURIComponent(language)}`, undefined, { silent: true },
  )

/** Why one product's recommendation is this number, and what to do. */
export const explainSku = (sessionId: string, sku: string, language = 'es') =>
  request<import('./types').ForecastExplanation>(
    'POST', '/ai/narrative/forecast-explanation',
    { session_id: sessionId, sku, language }, { silent: true },
  )

export const getSuggestedQuestions = (profile = 'distributor', hasInventory = true, hasProduction = false) =>
  request<import('./types').SuggestedQuestion[]>(
    'POST', '/ai/suggested-questions', { profile, has_inventory: hasInventory, has_production: hasProduction }
  )

// ── Entitlements ──────────────────────────────────────────────────────────────
/**
 * What this tenant may do, and how much of it is left.
 *
 * `limits` and `usage` share their keys (`max_skus`, `max_users`, …) so a
 * number is never displayed against the wrong ceiling. `null` in `limits` means
 * unlimited — every commercial limit on the paid tier. `contact` carries only
 * the channels the deployment actually configured; an empty string means that
 * button is not shown at all.
 */
export type PlanFeature = 'api' | 'mcp' | 'whatsapp_bot'

export interface Entitlements {
  tier: 'free' | 'pro' | 'max' | 'corporate' | 'demo'
  trial: { state: string; ends_at: string | null }
  limits: Record<string, number | null>
  /** Which machine-facing channels this plan includes. The free and demo tiers
   *  do not include them; the screens show them locked, never hidden. A backend
   *  that predates the field sends nothing, and the UI treats that as "open". */
  features?: Partial<Record<PlanFeature, boolean>>
  usage: Record<string, number>
  contact: { whatsapp: string; email: string }
  read_only: boolean
}

export const getEntitlements = () =>
  request<Entitlements>('GET', '/entitlements')

// ── Buying Pro or Max online (backend/api/v1/billing.py) ─────────────────────
// `startCheckout` answers a Stripe / PayPal URL the browser is sent to, or —
// for ONVO, which has no hosted subscription page — the ids ONVO's own payment
// iframe needs (components/billing/OnvoPayDialog.tsx). No card data ever
// passes through this app's code.
export type BillingProvider = 'stripe' | 'paypal' | 'onvo'
/** The plans sold online. Corporate is quoted, never bought here. */
export type BillingPlan = 'pro' | 'max'

export type BillingPurchaseBlock =
  | 'billing_not_configured' | 'billing_trial_account' | 'billing_corporate_plan'
  | 'billing_plan_managed_manually' | 'billing_subscription_active'

export interface BillingSubscription {
  provider: BillingProvider
  /** The plan this subscription buys. */
  plan: BillingPlan | null
  /** Normalized: active | trialing | past_due | canceled | unpaid | expired |
   *  incomplete | approval_pending | … */
  status: string
  current_period_end: string | null
  cancel_at_period_end: boolean
  past_due_since: string | null
  grace_until: string | null
  access_until: string | null
}

export interface BillingStatus {
  tier: Entitlements['tier']
  tier_source: 'manual' | 'billing'
  payments: {
    enabled: boolean
    providers: BillingProvider[]
    /** Variable names still to configure, per provider. Admins only; null otherwise. */
    missing: Record<BillingProvider, string[]> | null
    /** Pro's price, under the name it had when Pro was the only plan sold. */
    price_usd_monthly: number | null
    /** Per plan: whether it can be bought online here, through which
     *  providers, at what monthly price. Missing on an older backend. */
    plans?: Record<BillingPlan, { available: boolean; providers: BillingProvider[]; price_usd_monthly: number | null }>
    currency: string
  }
  can_purchase: boolean
  purchase_block: BillingPurchaseBlock | null
  subscription: BillingSubscription | null
  can_manage: boolean
}

export const getBillingStatus = (opts: RequestOpts = {}) =>
  request<BillingStatus>('GET', '/billing/status', undefined, opts)

/** What ONVO's payment frame needs. The publishable key is public by design. */
export interface OnvoCheckout {
  public_key: string
  subscription_id: string
  customer_id: string
  sdk_url: string
  mode: 'test' | 'live' | ''
  /** Set by the caller from the checkout answer: which plan is being paid. */
  plan?: BillingPlan
}

export interface CheckoutStart {
  provider: BillingProvider
  plan: BillingPlan
  /** Stripe / PayPal: the hosted page. ONVO: null (see `onvo`). */
  url: string | null
  onvo?: OnvoCheckout
}

export const startCheckout = (provider: BillingProvider, plan: BillingPlan = 'pro') =>
  request<CheckoutStart>('POST', '/billing/checkout', { provider, plan })

/** Back from ONVO's payment frame: the backend reads the subscription from
 *  ONVO and applies what ONVO says. Answers the fresh billing status. */
export const confirmOnvoPayment = (subscriptionId: string) =>
  request<BillingStatus & { outcome: string }>(
    'POST', '/billing/onvo/confirm', { subscription_id: subscriptionId }, { silent: true },
  )

/** ONVO has no portal: schedule (true) or undo (false) the end of the
 *  subscription at the end of the paid period. */
export const setOnvoCancelAtPeriodEnd = (cancel: boolean) =>
  request<BillingStatus & { outcome: string }>(
    'POST', '/billing/onvo/cancel', { cancel_at_period_end: cancel },
  )

export const openBillingPortal = (provider?: BillingProvider) =>
  request<{ provider: BillingProvider; url: string }>(
    'POST', '/billing/portal', provider ? { provider } : {},
  )

/** Tell us this tenant wants more room. The conversation path; Pro and Max
 *  can also be bought online when billing is configured (startCheckout). */
export const requestUpgrade = (body: { limit_key?: string | null; message?: string; contact?: string }) =>
  request<{ id: string; created: boolean; notified: boolean }>(
    'POST', '/entitlements/upgrade-request', body,
  )

/**
 * "Send feedback". `notified: false` means the report is stored but the e-mail
 * to the team did not leave; the dialog says so. Silent on purpose: the dialog
 * owns the failure message (the global error toast would offer to open this
 * same dialog again).
 */
export interface FeedbackPayload {
  message: string
  error_code?: string | null
  page_path?: string | null
  user_agent?: string | null
  app_version?: string | null
  /** PNG/JPEG data URL, or omitted when the person did not include one. */
  screenshot?: string | null
  consent_reply: boolean
  consent_news: boolean
}
export const sendFeedback = (body: FeedbackPayload) =>
  request<{ id: string; notified: boolean }>('POST', '/feedback', body, { silent: true })

// ── Multi-period planning (Phase B) ──────────────────────────────────────────
export const getPlanning = () =>
  request<PlanningState>('GET', '/planning')
export const setPlanning = (period: PlanningPeriod, horizon: number) =>
  request<PlanningState>('PUT', '/planning', { period, horizon })
export const getHorizonNeed = (horizonDays: number) =>
  request<HorizonPreview>('GET', `/planning/horizon-need?horizon_days=${horizonDays}`)

// ── What-if scenarios (PENDIENTES #7) ────────────────────────────────────────
// `previewScenario` runs inline rules without saving them (the builder's live
// comparison); `runScenario` replays a saved one. Both are pure reads.
export const listScenarios = (sessionId: string, opts?: RequestOpts) =>
  request<import('./types').Scenario[]>(
    'GET', `/sessions/${encodeURIComponent(sessionId)}/scenarios`, undefined, opts,
  )

export const createScenario = (
  sessionId: string,
  name: string,
  rules: import('./types').ScenarioRule[],
) =>
  request<import('./types').Scenario>(
    'POST', `/sessions/${encodeURIComponent(sessionId)}/scenarios`, { name, rules },
  )

export const deleteScenario = (scenarioId: string) =>
  request<{ deleted: string }>('DELETE', `/scenarios/${encodeURIComponent(scenarioId)}`)

export const previewScenario = (
  sessionId: string,
  rules: import('./types').ScenarioRule[],
  opts?: RequestOpts,
) =>
  request<import('./types').ScenarioRunResult>(
    'POST', `/sessions/${encodeURIComponent(sessionId)}/scenarios/preview`, { rules }, opts,
  )

export const runScenario = (sessionId: string, scenarioId: string, opts?: RequestOpts) =>
  request<import('./types').ScenarioRunResult>(
    'POST',
    `/sessions/${encodeURIComponent(sessionId)}/scenarios/${encodeURIComponent(scenarioId)}/run`,
    undefined, opts,
  )

// ── Data freshness ────────────────────────────────────────────────────────────
// How old the two inputs behind the semáforo are. Sales and stock age on
// separate clocks (stock in days, sales in weeks), and `semaphore` is the
// verdict the traffic light has to obey: past the blind thresholds it may no
// longer claim a colour. Same computation the daily reminder email runs, so the
// screen and the email can never disagree.

export interface FreshnessClock {
  age_days:   number | null
  /** 'unknown' (never loaded) | 'fresh' | 'stale' (warn) | 'blind' (degrade) */
  state:      'unknown' | 'fresh' | 'stale' | 'blind'
  stale_days: number
  blind_days: number
}

export interface SalesFreshness extends FreshnessClock {
  session_id:   string | null
  session_name: string | null
  trained_at:   string | null
  /** Last date INSIDE the file (YYYY-MM-DD), when the profiler could read it. */
  data_through: string | null
  /** 'data_date' when age comes from the file's last date, 'upload_date' otherwise. */
  basis:        'data_date' | 'upload_date' | null
  reminder_days: number
}

export interface StockFreshness extends FreshnessClock {
  tracked_skus: number
  updated_at:   string | null
}

/** When one warehouse last reported (newest stock update / newest sales date). */
export interface WarehouseFreshness {
  name:             string
  tracked_skus:     number
  stock_updated_at: string | null
  stock_age_days:   number | null
  sales_through:    string | null
  sales_age_days:   number | null
  silent_days:      number | null
  state:            'unknown' | 'fresh' | 'stale'
  /** Quiet for a full stale window while another warehouse is current. */
  lagging:          boolean
}

export interface WarehousesFreshness {
  multi:      boolean
  stale_days: number
  items:      WarehouseFreshness[]
  lagging:    string[]
}

export interface DataFreshnessInfo {
  sales:       SalesFreshness
  stock:       StockFreshness
  warehouses:  WarehousesFreshness
  semaphore:   'current' | 'degraded'
  degraded_by: Array<'stock' | 'sales'>
  warn:        boolean
}

export const getDataFreshness = (opts?: RequestOpts) =>
  request<DataFreshnessInfo>('GET', '/data-freshness', undefined, opts)

// ── Stock setup: Pareto gaps + tolerant importer (friction plan #1, 3-4) ─────
// `getSetupGaps` ranks the unconfigured SKUs by the MONEY they move, so the UI
// can ask for 40 rows instead of 2.000. `previewStockImport` is the dry run
// behind the column-mapping wizard; `importStockFile` commits it and accepts
// .xlsx as well as CSV.
export const getSetupGaps = (
  params: { sessionId?: string; horizonDays?: number; limit?: number; targetPct?: number } = {},
  opts?: RequestOpts,
) => {
  const q = new URLSearchParams()
  if (params.sessionId)   q.set('session_id', params.sessionId)
  if (params.horizonDays) q.set('horizon_days', String(params.horizonDays))
  if (params.limit)       q.set('limit', String(params.limit))
  if (params.targetPct)   q.set('target_pct', String(params.targetPct))
  const qs = q.toString()
  return request<import('./stockSetupTypes').SetupGapsResponse>(
    'GET', `/inventory/setup-gaps${qs ? `?${qs}` : ''}`, undefined, opts,
  )
}

export const previewStockImport = (
  file: File,
  mapping?: import('./stockSetupTypes').StockImportMapping,
  opts?: RequestOpts,
  // Destination for rows that name no warehouse: the preview counts "absent"
  // products inside it, so it must be the one the import will use.
  warehouse?: string,
) => {
  const fd = new FormData()
  fd.append('file', file)
  if (mapping) fd.append('mapping', JSON.stringify(mapping))
  if (warehouse) fd.append('warehouse', warehouse)
  return request<import('./stockSetupTypes').StockImportPreview>(
    'POST', '/inventory/bulk/preview', fd, opts,
  )
}

export const importStockFile = (
  file: File,
  mapping?: import('./stockSetupTypes').StockImportMapping,
  opts?: RequestOpts,
  // Two answers the file cannot give and the wizard asks for:
  //   · `thousandsDot` — is "1.250" 1250, or 1.25? Guessing it wrong divided a
  //     whole catalogue by a thousand and reported success (11.2).
  //   · `onlyFillMissing` — does this re-import overwrite what the buyer
  //     corrected by hand, or only fill the gaps (11.9)?
  // And one the screen answers: `warehouse` is the destination for rows whose
  // file names none — how /inventario's open warehouse tab stocks a location
  // without asking the user to add a column. A row that names one keeps it.
  //   · `absentSkus` / `duplicateRows` — what happens to products the file does
  //     not list, and to a product+warehouse the file repeats (one row per lot).
  choices?: {
    thousandsDot?: boolean; onlyFillMissing?: boolean; warehouse?: string
    absentSkus?: 'keep' | 'zero'; duplicateRows?: 'last' | 'sum'
  },
) => {
  const fd = new FormData()
  fd.append('file', file)
  if (mapping) fd.append('mapping', JSON.stringify(mapping))
  if (choices?.warehouse) fd.append('warehouse', choices.warehouse)
  if (choices?.thousandsDot !== undefined) {
    fd.append('thousands_dot', String(choices.thousandsDot))
  }
  if (choices?.onlyFillMissing) fd.append('only_fill_missing', 'true')
  if (choices?.absentSkus) fd.append('absent_skus', choices.absentSkus)
  if (choices?.duplicateRows) fd.append('duplicate_rows', choices.duplicateRows)
  return request<import('./stockSetupTypes').StockImportResult>(
    'POST', '/inventory/bulk', fd, opts,
  )
}

// ── Bulk import of suppliers and purchase orders ─────────────────────────────
// Same two-step shape as the stock importer: `previewBulkImport` is a dry run
// that writes nothing, `commitBulkImport` commits. Templates come as CSV or XLSX.
type BulkKind = import('./bulkImportTypes').BulkImportKind
const BULK_PATH: Record<BulkKind, string> = {
  suppliers: '/inventory/suppliers/import',
  orders:    '/inventory/po/import',
}

export const downloadImportTemplate = (kind: BulkKind, format: 'csv' | 'xlsx') =>
  downloadBlob(
    `${BULK_PATH[kind]}/template?format=${format}`,
    `${kind === 'suppliers' ? 'suppliers' : 'purchase_orders'}_template.${format}`,
  )

export const previewBulkImport = <T = unknown>(
  kind: BulkKind, file: File,
  mapping?: import('./bulkImportTypes').BulkImportMapping, opts?: RequestOpts,
) => {
  const fd = new FormData()
  fd.append('file', file)
  if (mapping) fd.append('mapping', JSON.stringify(mapping))
  return request<T>('POST', `${BULK_PATH[kind]}/preview`, fd, opts)
}

export const commitBulkImport = <T = unknown>(
  kind: BulkKind, file: File,
  mapping?: import('./bulkImportTypes').BulkImportMapping,
  choices?: { onExisting?: 'skip' | 'update' }, opts?: RequestOpts,
) => {
  const fd = new FormData()
  fd.append('file', file)
  if (mapping) fd.append('mapping', JSON.stringify(mapping))
  if (choices?.onExisting) fd.append('on_existing', choices.onExisting)
  return request<T>('POST', BULK_PATH[kind], fd, opts)
}

// ── Alert history (the bell) ─────────────────────────────────────────────────
// The 08:00 UTC loop's stockout digests, supplier lead-time warnings and
// data-freshness reminders leave the building by email/WhatsApp and, until
// this endpoint, left no trace inside the app: delete the mail and the
// information was gone. `GET /alerts` reads back the delivery rows the loop
// already writes to activity_logs — including the ones that FAILED.

export const getAlertHistory = (limit = 20, opts?: RequestOpts) =>
  request<import('../components/alerts/types').AlertHistory>(
    'GET', `/alerts?limit=${limit}`, undefined, opts,
  )

/** Marks every alert up to now as read for the calling user. Any signed-in
 *  role: the row it writes is that user's own unread marker, and since the
 *  bell started carrying tenant-wide system events a viewer can collect a
 *  badge too. */
export const markAlertsRead = (opts?: RequestOpts) =>
  request<import('../components/alerts/types').MarkAlertsReadResult>(
    'POST', '/alerts/read', undefined, opts,
  )

// The other half of the same store: the bell is deliberately a SUBSET (only
// what needs a decision), and this is everything, `info` included. Filterable,
// paged, and readable by every role — the point of the screen is that nobody
// has to ask what happened while they were not looking.
export const getActivity = (
  params: { limit?: number; offset?: number; kind?: string; severity?: string } = {},
  opts?: RequestOpts,
) => {
  const q = new URLSearchParams()
  q.set('limit', String(params.limit ?? 50))
  q.set('offset', String(params.offset ?? 0))
  if (params.kind) q.set('kind', params.kind)
  if (params.severity) q.set('severity', params.severity)
  return request<import('../components/alerts/types').ActivityFeed>(
    'GET', `/alerts/activity?${q.toString()}`, undefined, opts,
  )
}

/** The filter vocabulary, served from the same registry the writers use so the
 *  screen cannot offer a topic nothing can ever be recorded under. */
export const getActivityKinds = (opts?: RequestOpts) =>
  request<{ kinds: string[] }>('GET', '/alerts/kinds', undefined, opts)

// ── Installation: which services this deployment has, and what is off ────────
// The panel at /instalacion. Three shapes, three audiences:
//   * `getCapabilities` — any signed-in user. Booleans only: no variable names,
//     no sources, no hints. It exists so a screen can say "the assistant is
//     off" instead of spinning against a service that will never answer.
//   * `getServices` and its writes — the INSTANCE OPERATOR
//     (`INSTANCE_ADMIN_EMAILS`), never merely a tenant admin.
//   * `getTenantServices` — a company's own sender identity, in its own scope.
// A stored secret never comes back: the report carries at most four trailing
// characters, and there is no endpoint that reverses that.

export type ServiceState = 'ready' | 'not_configured' | 'degraded' | 'off' | 'on'
export type ConfigSource = 'tenant' | 'instance' | 'env' | 'default'

export interface ConfigFieldView {
  key: string
  env: string
  kind: 'str' | 'int' | 'float' | 'bool' | 'list'
  secret: boolean
  required: boolean
  editable: boolean
  doc: string
  default: string
  source: ConfigSource
  has_value: boolean
  /** Present only for secrets — a masked hint, never the value. Empty when the
   *  value is inherited from the installation: a tenant may know its channel
   *  works without being shown four characters of somebody else's credential. */
  hint?: string
  /** Secrets only: the value in effect belongs to the installation, not to this
   *  tenant. */
  inherited?: boolean
  /** Present only for non-secrets. */
  value?: unknown
}

export interface ProbeView {
  ok: boolean
  code: string
  detail: string
  checked_at: string
  extra?: Record<string, unknown>
}

export interface ServiceView {
  key: string
  kind: 'external' | 'deployment' | 'core'
  state: ServiceState
  summary: string
  what_breaks: string
  docs_note: string
  missing: string[]
  /** Other ways to satisfy the same service — email runs on a Resend key OR on
   *  SMTP credentials, so naming only one would read as the only way. */
  missing_alternatives: string[][]
  editable: boolean
  tenant_scoped: boolean
  has_probe: boolean
  scope: 'instance' | 'tenant'
  fields: ConfigFieldView[]
  editable_fields: string[]
  borrowed_fields: string[]
  last_check: (ProbeView & { checked_at: string }) | null
}

export interface ServicesReport {
  services: ServiceView[]
  overrides: {
    store_available: boolean
    encryption_available: boolean
    /** Where the key that encrypts stored secrets came from. `generated` means
     *  the install made its own under storage/ — real, but worth promoting to
     *  the environment before a second process runs on another volume. */
    encryption_source: 'env' | 'generated' | 'none'
    instance_fields: string[]
    tenant_fields: string[]
  }
  environment: string
  version: string
  undocumented_settings: string[]
  operator: {
    env: string
    editing_enabled: boolean
    /** An operator list was named in the environment. */
    explicit: boolean
    /** You operate this installation only because yours is the only company on
     *  it. Real access, and it ends when a second one signs up. */
    bootstrap: boolean
  }
}

export interface TenantServicesReport {
  services: ServiceView[]
  scope: 'tenant'
  tenant_id: string
  is_instance_operator: boolean
  overrides: {
    store_available: boolean
    encryption_available: boolean
    tenant_fields: string[]
  }
}

export interface Capabilities {
  assistant: boolean
  ai_narrative: boolean
  documents_search: boolean
  email: boolean
  whatsapp: boolean
  sms: boolean
  whatsapp_bot: boolean
  contact_channels: { whatsapp: boolean; email: boolean }
  background_worker: boolean
  scheduled_jobs: boolean
  /** Who answers this company's assistant, and — for its OWN provider — why
   *  it cannot right now. `reason` is an AiProviderErrorCode. */
  assistant_provider?: {
    source: 'stockai' | 'company'
    provider: string | null
    state: 'ready' | 'not_configured' | 'failing' | 'paused'
    reason: string | null
  }
}

// ── A company's own AI provider (backend/ai/providers/) ──────────────────────

export type AiProviderErrorCode =
  | 'invalid_key' | 'quota_exceeded' | 'rate_limited' | 'model_not_found'
  | 'bad_request' | 'content_blocked' | 'provider_down' | 'timeout'
  | 'unreachable' | 'malformed_response' | 'base_url_refused' | 'circuit_open'

export interface AiProviderSpec {
  key: string
  label: string
  wire: 'openai' | 'anthropic'
  free: boolean
  key_required: boolean
  docs_url: string
  suggested_models: string[]
  default_model: string
  lists_models: boolean
  custom_base_url: boolean
  supports_org: boolean
}

export interface AiProviderCatalogue {
  providers: AiProviderSpec[]
  allow_private_hosts: boolean
  max_output_tokens: number
}

export interface AiProviderConfig {
  configured: boolean
  provider?: string
  model?: string
  base_url?: string
  has_key?: boolean
  api_key_mask?: string | null
  organization?: string
  project?: string
  temperature?: number | null
  max_tokens?: number | null
  price_input_per_mtok?: number | null
  price_output_per_mtok?: number | null
  enabled?: boolean
  updated_at?: string | null
  updated_by?: string | null
}

export interface AiProviderUsage {
  days: number; calls: number; failures: number; input_tokens: number; output_tokens: number
  /** USD, from the prices the company typed; null when none is set (never 0). */
  estimated_cost_usd: number | null
}

export interface AiProviderStatus {
  source: 'stockai' | 'company'
  configured: boolean
  enabled: boolean
  provider?: string | null
  model?: string
  instance_available?: boolean
  breaker?: 'closed' | 'open' | 'half_open'
  breaker_threshold?: number
  breaker_cooldown_s?: number
  consecutive_failures?: number
  last_success_at?: string | null
  last_failure?: { code: AiProviderErrorCode; message: string | null; at: string | null } | null
  last_test?: { at: string | null; ok: boolean | null; code: string | null; latency_ms: number | null } | null
  usage_7d: AiProviderUsage
  usage_30d: AiProviderUsage
}

export interface AiProviderError {
  code: AiProviderErrorCode
  params: Record<string, string | number | null>
  message?: string
  status?: number | null
}

export interface AiProviderTestResult {
  ok: boolean
  provider: string
  model: string
  latency_ms: number | null
  models: { id: string; free: boolean }[]
  models_error: { code: string; params: Record<string, unknown> } | null
  error: AiProviderError | null
  reply_preview: string | null
}

export interface AiProviderDraft {
  provider: string
  model: string
  base_url?: string
  /** Write-only. Empty keeps the stored key (same provider only). */
  api_key?: string
  organization?: string
  project?: string
  temperature?: number | null
  max_tokens?: number | null
  price_input_per_mtok?: number | null
  price_output_per_mtok?: number | null
  enabled?: boolean
}

export const getAiProviderCatalogue = (opts?: RequestOpts) =>
  request<AiProviderCatalogue>('GET', '/ai-provider/providers', undefined, opts)

export const getAiProviderConfig = (opts?: RequestOpts) =>
  request<AiProviderConfig>('GET', '/ai-provider/config', undefined, opts)

export const getAiProviderStatus = (opts?: RequestOpts) =>
  request<AiProviderStatus>('GET', '/ai-provider/status', undefined, opts)

export const saveAiProvider = (draft: AiProviderDraft, test = false, opts?: RequestOpts) =>
  request<{ config: AiProviderConfig; test: AiProviderTestResult | null; status: AiProviderStatus }>(
    'PUT', `/ai-provider/config${test ? '?test=true' : ''}`, draft, opts,
  )

export const testAiProvider = (draft?: AiProviderDraft, opts?: RequestOpts) =>
  request<AiProviderTestResult>('POST', '/ai-provider/test', draft, opts)

export const resetAiProvider = (opts?: RequestOpts) =>
  request<{ reset: boolean; status: AiProviderStatus }>('POST', '/ai-provider/reset', undefined, opts)

export interface ServiceWriteResult {
  written: string[]
  cleared: string[]
  service: ServiceView
}

export const getCapabilities = (opts?: RequestOpts) =>
  request<Capabilities>('GET', '/service-config/capabilities', undefined, opts)

export const getServices = (opts?: RequestOpts) =>
  request<ServicesReport>('GET', '/service-config/services', undefined, opts)

export interface OpsCheck {
  key: string
  state: 'ok' | 'degraded' | 'unknown'
  detail: Record<string, unknown>
}

export interface OpsSnapshot {
  generated_at: string
  overall: 'ok' | 'degraded' | 'unknown'
  checks: OpsCheck[]
  queue: { queued: number; oldest_queued_age_seconds: number | null }
  running_jobs: { job_id: string; tenant_id: string; worker_id: string | null; elapsed_seconds: number }[]
  failed_jobs_24h: { total: number; by_error_class: { error_class: string; count: number }[] }
  worker: { id: string | null; last_heartbeat: string | null }
  slow_queries: { count: number; worst_ms: number | null; threshold_ms: number }
  latency: {
    scope: string
    families: { family: string; count: number; errors_5xx: number; p50_ms: number; p95_ms: number; p99_ms: number }[]
  }
}

/** Operator only (`INSTANCE_ADMIN_EMAILS`): queue, worker, pool, disk, backup, latency. */
export const getOpsSnapshot = (opts?: RequestOpts) =>
  request<OpsSnapshot>('GET', '/service-config/ops', undefined, opts)

/** Values are strings on the wire even for numbers and booleans — the backend
 *  registry owns what each field's shape is, so there is exactly one place that
 *  decides what "true" means. An empty string CLEARS the override. */
export const saveService = (
  serviceKey: string, values: Record<string, string>, opts?: RequestOpts,
) =>
  request<ServiceWriteResult>(
    'PUT', `/service-config/services/${serviceKey}`, { values }, opts,
  )

export const resetService = (serviceKey: string, opts?: RequestOpts) =>
  request<{ cleared: string[]; service: ServiceView }>(
    'DELETE', `/service-config/services/${serviceKey}`, undefined, opts,
  )

export const probeService = (serviceKey: string, opts?: RequestOpts) =>
  request<ProbeView>(
    'POST', `/service-config/services/${serviceKey}/probe`, undefined, opts,
  )

export const getTenantServices = (opts?: RequestOpts) =>
  request<TenantServicesReport>(
    'GET', '/service-config/tenant/services', undefined, opts,
  )

export const saveTenantService = (
  serviceKey: string, values: Record<string, string>, opts?: RequestOpts,
) =>
  request<ServiceWriteResult>(
    'PUT', `/service-config/tenant/services/${serviceKey}`, { values }, opts,
  )

export const resetTenantService = (serviceKey: string, opts?: RequestOpts) =>
  request<{ cleared: string[]; service: ServiceView }>(
    'DELETE', `/service-config/tenant/services/${serviceKey}`, undefined, opts,
  )

export const probeTenantService = (serviceKey: string, opts?: RequestOpts) =>
  request<ProbeView>(
    'POST', `/service-config/tenant/services/${serviceKey}/probe`, undefined, opts,
  )


// ── Run lineage and the audit trail (2026-10-04) ─────────────────────────────

export interface LineageManifest {
  id: string; session_id: string; job_id: string | null
  outcome: 'COMPLETED' | 'FAILED'; created_at: string
  manifest: {
    schema_version: number
    outcome: string
    error: string | null
    session: { id: string; name: string | null; family_id: string | null; granularity: string | null }
    trigger: { kind: 'user' | 'schedule' | 'api_key' | 'system'; actor_id: string;
               schedule_id: string | null; label: string | null }
    timing: { queued_at: string | null; started_at: string | null; finished_at: string | null;
              duration_seconds: number | null }
    dataset: { id: string | null; name: string | null; content_hash: string | null;
               size_bytes: number | null; source_type: string | null; parent_id: string | null }
    counts: { rows: number | null; skus_forecast: number; skus_excluded: number }
    config: Record<string, unknown>
    versions: { engine: string; python: string; libraries: Record<string, string | null> }
    models: { selected: string[] | null;
              outcomes: Record<string, { series: number; avg_wape?: number | null;
                                         avg_mae?: number | null; avg_bias?: number | null }> }
    stage_timings_seconds: Record<string, number>
    forecast: { hash: string | null; series_count: number }
  }
}

/** The lineage manifest of a session, or null when it has never finished a run
 *  (a 404 here is an answer, not an error to toast). */
export const getSessionManifest = (sessionId: string) =>
  request<LineageManifest>('GET', `/sessions/${sessionId}/manifest`, undefined, { silent: true })
    .catch((e: unknown) => {
      if (isApiError(e) && e.kind === 'notfound') return null
      throw e
    })

export interface AuditEntry {
  id: string; at: string
  actor: { id: string; kind: 'user' | 'api_key' | 'schedule' | 'system' | 'scim'; label: string | null }
  action: string
  target: { type: string | null; id: string | null; label: string | null }
  before: Record<string, unknown> | null
  after: Record<string, unknown> | null
  status: string
}
export interface AuditPage { items: AuditEntry[]; total: number; limit: number; offset: number }
export interface AuditFilters {
  target_types: string[]; actions: string[]
  actors: Array<{ id: string; kind: string; label: string | null }>
}
export interface AuditQuery {
  actor?: string; target_type?: string; action?: string; target_id?: string
  status?: string; date_from?: string; date_to?: string
}

function auditQs(q: AuditQuery, extra: Record<string, string> = {}) {
  const p = new URLSearchParams(extra)
  for (const [k, v] of Object.entries(q)) if (v) p.set(k, v)
  return p.toString()
}

export const getAuditTrail = (q: AuditQuery & { limit?: number; offset?: number } = {}) => {
  const { limit = 50, offset = 0, ...filters } = q
  return request<AuditPage>('GET', `/audit?${auditQs(filters, { limit: String(limit), offset: String(offset) })}`)
}
export const getAuditFilters = () => request<AuditFilters>('GET', '/audit/filters', undefined, { silent: true })
export const downloadAuditCsv = (q: AuditQuery = {}) =>
  downloadBlob(`/audit/export?${auditQs(q)}`, `audit-${new Date().toISOString().slice(0, 10)}.csv`)

// ── Sales by e-mail (admin only) ──────────────────────────────────────────────
export const getInboundEmail = () =>
  request<import('./types').InboundEmailState>('GET', '/inbound-email')
export const setInboundEmailSenders = (emails: string[]) =>
  request<import('./types').InboundEmailState>('PUT', '/inbound-email/senders', { emails })
export const regenerateInboundEmail = () =>
  request<import('./types').InboundEmailState>('POST', '/inbound-email/regenerate')
// ── Physical stock count ─────────────────────────────────────────────────────
// Count a warehouse with the phone, compare with the system, apply the
// differences. Screen: /conteo-fisico. Everything here is `silent`: the count
// screen owns its error text (a scan that fails must say which scan, not
// raise a generic toast).

export type StockCountStatus = 'open' | 'closed' | 'applied' | 'cancelled'

export interface StockCount {
  id:             string
  warehouse:      string
  status:         StockCountStatus
  scope_category: string | null
  scope_supplier: string | null
  notes:          string | null
  created_at:     string
  closed_at:      string | null
  applied_at:     string | null
  lines_count?:   number
}

export interface StockCountLine {
  sku:                 string
  counted_qty:         number
  system_qty_at_count: number
  source:              'scan' | 'manual'
  scanned_at:          string
  applied_at:          string | null
}

export interface StockCountDetail extends StockCount { lines: StockCountLine[] }

export interface StockLookupResult {
  sku:             string
  display_name:    string | null
  barcode:         string | null
  unit_of_measure: string | null
  category:        string | null
  unit_cost:       number | null
  warehouse:       string | null
  system_qty:      number
  in_warehouse:    boolean | null
  matched_by:      'barcode' | 'sku'
}

export interface StockCountPreviewLine {
  sku:                 string
  display_name:        string | null
  counted_qty:         number
  system_qty_at_count: number
  current_qty:         number
  difference:          number
  unit_cost:           number | null
  /** null when the SKU has no unit cost: unknown, never zero. */
  value_impact:        number | null
  moved_since_count:   boolean
  applied_at:          string | null
  applied_from:        number | null
  applied_to:          number | null
}

export interface StockCountPreview {
  count: StockCount
  lines: StockCountPreviewLine[]
  totals: {
    lines: number; lines_with_difference: number
    units_over: number; units_short: number
    value_over: number; value_short: number; net_value: number
    unpriced_lines: number; uncounted_skus: number
  }
}

export interface StockCountApplyResult {
  count_id: string; warehouse: string
  lines_applied: number; lines_adjusted: number; lines_unchanged: number
  units_added: number; units_removed: number
  net_value: number; unpriced_lines: number
}

export interface StockCountLineBody {
  sku: string; quantity: number
  mode: 'add' | 'set'; source: 'scan' | 'manual'
  client_ref: string
}

const SILENT = { silent: true } as const

export const lookupStockCode = (code: string, warehouse?: string) =>
  request<StockLookupResult>(
    'GET',
    `/inventory/stock/lookup?code=${encodeURIComponent(code)}${warehouse ? `&warehouse=${encodeURIComponent(warehouse)}` : ''}`,
    undefined, SILENT,
  )

export const listStockCounts = (status?: StockCountStatus) =>
  request<StockCount[]>('GET', `/inventory/stock-counts${status ? `?status=${status}` : ''}`, undefined, SILENT)

export const createStockCount = (body: { warehouse?: string; scope_category?: string; scope_supplier?: string }) =>
  request<StockCount>('POST', '/inventory/stock-counts', body, SILENT)

export const getStockCount = (id: string) =>
  request<StockCountDetail>('GET', `/inventory/stock-counts/${encodeURIComponent(id)}`, undefined, SILENT)

export const upsertStockCountLine = (id: string, body: StockCountLineBody) =>
  request<{ duplicate: boolean; line: StockCountLine | null }>(
    'PUT', `/inventory/stock-counts/${encodeURIComponent(id)}/lines`, body, SILENT)

export const deleteStockCountLine = (id: string, sku: string) =>
  request<void>('DELETE', `/inventory/stock-counts/${encodeURIComponent(id)}/lines/${encodeURIComponent(sku)}`, undefined, SILENT)

export const closeStockCount = (id: string) =>
  request<StockCount>('POST', `/inventory/stock-counts/${encodeURIComponent(id)}/close`, undefined, SILENT)

export const previewStockCount = (id: string) =>
  request<StockCountPreview>('GET', `/inventory/stock-counts/${encodeURIComponent(id)}/preview`, undefined, SILENT)

export const applyStockCount = (id: string, skus?: string[]) =>
  request<StockCountApplyResult>(
    'POST', `/inventory/stock-counts/${encodeURIComponent(id)}/apply`, skus ? { skus } : {}, SILENT)

export const cancelStockCount = (id: string) =>
  request<StockCount>('POST', `/inventory/stock-counts/${encodeURIComponent(id)}/cancel`, undefined, SILENT)
// ── Re-forecast with the new sales, without retraining ───────────────────────

export interface ReforecastStatus {
  session_id: string
  eligible: boolean
  /** Stable code when not eligible (no_new_data, no_artifacts, ...). */
  reason: string | null
  has_artifacts: boolean
  new_data: boolean
  newer_dataset_id: string | null
  refit_age_days: number | null
  refit_due: boolean
  /** Model families that cannot be updated and would be refitted per series. */
  refit_families: string[]
}

export const getReforecastStatus = (sessionId: string) =>
  request<ReforecastStatus>('GET', `/sessions/${sessionId}/reforecast/status`, undefined, { silent: true })

export const startReforecast = (sessionId: string, datasetId?: string | null) =>
  request<{ session_id: string; job_id: string; parent_session_id: string }>(
    'POST', `/sessions/${sessionId}/reforecast`, datasetId ? { dataset_id: datasetId } : undefined,
  )

// ── Organization hierarchy (routes: /org/*) ───────────────────────
export const getOrgOverview = () =>
  request<import('./orgTypes').OrgOverview>('GET', '/org/overview', undefined, { silent: true })
export const listOrgLinks = () =>
  request<import('./orgTypes').OrgLinks>('GET', '/org/links', undefined, { silent: true })
export const createOrgLink = (label: string) =>
  request<import('./orgTypes').OrgCreatedLink>('POST', '/org/links', { label })
export const acceptOrgLink = (code: string) =>
  request<{ link_id: string; parent_name: string; status: 'active' }>('POST', '/org/links/accept', { code })
export const revokeOrgLink = (linkId: string) =>
  request<{ id: string; status: 'revoked'; changed: boolean }>('DELETE', `/org/links/${encodeURIComponent(linkId)}`)
export const listOrgLinkMembers = (linkId: string) =>
  request<import('./orgTypes').OrgMember[]>('GET', `/org/links/${encodeURIComponent(linkId)}/members`, undefined, { silent: true })
export const grantOrgLinkMember = (linkId: string, userId: string) =>
  request<{ changed: boolean }>('PUT', `/org/links/${encodeURIComponent(linkId)}/members/${encodeURIComponent(userId)}`)
export const removeOrgLinkMember = (linkId: string, userId: string) =>
  request<{ changed: boolean }>('DELETE', `/org/links/${encodeURIComponent(linkId)}/members/${encodeURIComponent(userId)}`)
export const getOrgCommittedDemand = () =>
  request<import('./orgTypes').OrgCommittedDemand>('GET', '/org/consolidated/committed-demand', undefined, { silent: true })
export const getOrgStockSignals = () =>
  request<import('./orgTypes').OrgStockSignals>('GET', '/org/consolidated/stock-signals', undefined, { silent: true })
export const getOrgPurchaseOrders = (days: number) =>
  request<import('./orgTypes').OrgPurchaseOrders>('GET', `/org/consolidated/purchase-orders?days=${days}`, undefined, { silent: true })
export const getOrgBudgets = () =>
  request<import('./orgTypes').OrgBudgets>('GET', '/org/consolidated/budgets', undefined, { silent: true })
// ── Scheduled management reports (served by the Python API) ───

export type ReportSection = 'purchasing_summary' | 'budget_vs_spend' | 'committed_demand' | 'supplier_scorecard'
export type ReportFrequency = 'weekly' | 'monthly'

export interface ReportRecipient {
  id: string
  kind: 'user' | 'external'
  user_id: string | null
  email: string | null
  full_name: string | null
  unsubscribed: boolean
  /** False when the worker would skip this person right now, with `skip_reason`. */
  would_send: boolean
  skip_reason: string | null
}

export interface ReportSchedule {
  id: string
  name: string
  sections: ReportSection[]
  frequency: ReportFrequency
  weekday: number | null
  day_of_month: number | null
  hour: number
  timezone: string
  enabled: boolean
  paused_reason: string | null
  paused_at: string | null
  consecutive_failures: number
  next_run_at: string
  last_run_at: string | null
  last_status: string | null
  last_error: string | null
  created_by: string
  created_at: string
  updated_at: string
  recipients: ReportRecipient[]
}

export interface ReportRun {
  id: string
  period: string
  due_at: string
  status: 'building' | 'queued' | 'skipped' | 'failed'
  attempts: number
  recipients_queued: number
  recipients_skipped: { recipient: string; kind: string; reason: string }[]
  error: string | null
  started_at: string
  finished_at: string | null
  delivery: { sent: number; pending: number; failed: number; abandoned: number }
}

export interface ReportCatalog {
  sections: ReportSection[]
  frequencies: ReportFrequency[]
  timezone: string
  limits: { schedules: number; recipients: number; allowed_external: number; name_length: number }
}

export interface ReportScheduleInput {
  name: string
  sections: ReportSection[]
  frequency: ReportFrequency
  weekday?: number | null
  day_of_month?: number | null
  hour: number
  user_ids: string[]
  external_emails: string[]
}

export const getReportCatalog = () =>
  request<ReportCatalog>('GET', '/scheduled-reports/catalog', undefined, { silent: true })
export const listReportSchedules = () =>
  request<{ items: ReportSchedule[] }>('GET', '/scheduled-reports', undefined, { silent: true })
export const createReportSchedule = (body: ReportScheduleInput) =>
  request<ReportSchedule>('POST', '/scheduled-reports', body)
export const updateReportSchedule = (id: string, body: Partial<ReportScheduleInput>) =>
  request<ReportSchedule>('PATCH', `/scheduled-reports/${id}`, body)
export const deleteReportSchedule = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/scheduled-reports/${id}`)
export const pauseReportSchedule = (id: string) =>
  request<ReportSchedule>('POST', `/scheduled-reports/${id}/pause`)
export const resumeReportSchedule = (id: string) =>
  request<ReportSchedule>('POST', `/scheduled-reports/${id}/resume`)
export const listReportRuns = (id: string) =>
  request<{ items: ReportRun[] }>('GET', `/scheduled-reports/${id}/runs?limit=20`, undefined, { silent: true })
export const previewReport = (body: { schedule_id?: string; sections?: ReportSection[]; frequency?: ReportFrequency; name?: string }) =>
  request<{ preview: boolean; sent: boolean; report: Record<string, unknown>; html: string }>(
    'POST', '/scheduled-reports/preview', body)
export const listAllowedReportRecipients = () =>
  request<{ items: { email: string; added_by: string; created_at: string }[]; max: number }>(
    'GET', '/scheduled-reports/allowed-recipients', undefined, { silent: true })
export const addAllowedReportRecipient = (email: string) =>
  request<{ email: string; created: boolean }>('POST', '/scheduled-reports/allowed-recipients', { email })
export const removeAllowedReportRecipient = (email: string) =>
  request<{ removed: boolean }>('DELETE', `/scheduled-reports/allowed-recipients/${encodeURIComponent(email)}`)

// ── Inventory sync (backend/inventory_sync/) ─────────────────────────────────
export interface SyncFieldMapping {
  column?: string | null
  cast?: 'auto' | 'number' | 'integer' | 'text'
  trim?: boolean
  case?: 'none' | 'upper' | 'lower'
  decimal?: 'auto' | 'dot' | 'comma'
  multiplier?: number | null
  default?: string | null
  value_map?: Record<string, string> | null
}
export interface SyncFilter { column: string; op: string; value?: string | string[] | null }
export type SyncSourceKind = 'table' | 'query' | 'collection' | 'pipeline' | 'push'

export interface SyncProfileInput {
  name?: string
  data_source_id?: string
  source_kind?: SyncSourceKind
  source_schema?: string | null
  source_object?: string | null
  source_query?: string | null
  mapping?: Record<string, SyncFieldMapping | null>
  filters?: SyncFilter[]
  default_warehouse?: string | null
  mode?: 'full' | 'incremental'
  watermark_column?: string | null
  overlap_minutes?: number
  interval_minutes?: number
  missing_policy?: 'ignore' | 'mark_inactive' | 'zero'
  negative_policy?: 'reject' | 'zero'
  duplicate_policy?: 'reject' | 'sum'
  allow_new_warehouses?: boolean
  brake_max_vanished_pct?: number
  brake_min_row_ratio?: number
  brake_max_rejected_pct?: number
  freshness?: 'scheduled' | 'continuous' | 'on_demand'
  poll_seconds?: number
  reconcile_minutes?: number
  strategy?: string
  stock_model?: 'snapshot' | 'aggregate' | 'ledger'
  model_config?: Record<string, unknown>
  priority?: number
  brake_max_jump_pct?: number
  slug?: string | null
  masters?: SyncMasters
  unknown_warehouse?: 'create' | 'reject' | 'default' | null
}

export interface SyncMasterSource {
  source_kind?: string; source_schema?: string | null; source_object?: string | null; source_query?: string | null
  code_column: string; name_column: string; active_column?: string | null
  kind_column?: string | null; city_column?: string | null
  lead_time_column?: string | null; payment_terms_column?: string | null; email_column?: string | null
  phone_column?: string | null; source_wins?: boolean; unknown?: 'create' | 'reject'
}
export interface SyncMasters { warehouses?: SyncMasterSource; suppliers?: SyncMasterSource }

export interface SyncProfile extends Required<Pick<SyncProfileInput,
  'name' | 'data_source_id' | 'source_kind' | 'mode' | 'interval_minutes' | 'overlap_minutes' |
  'missing_policy' | 'negative_policy' | 'duplicate_policy' | 'allow_new_warehouses' |
  'brake_max_vanished_pct' | 'brake_min_row_ratio' | 'brake_max_rejected_pct'>> {
  id: string
  source_schema: string | null
  source_object: string | null
  source_query: string | null
  mapping: Record<string, SyncFieldMapping>
  filters: SyncFilter[]
  default_warehouse: string | null
  watermark_column: string | null
  watermark_value: { type: string; value: string } | null
  enabled: boolean
  next_run_at: string | null
  last_status: 'success' | 'failed' | 'braked' | null
  last_error_code: string | null
  last_success_at: string | null
  last_success_age_s: number | null
  consecutive_failures: number
  stale: boolean
  running: boolean
  braked: boolean
  needs_dry_run: boolean
  owned_fields: string[]
  health?: 'new' | 'healthy' | 'degraded' | 'paused' | 'blocked'
  health_reason?: string | null
  health_params?: Record<string, unknown> | null
  slug?: string | null
  priority?: number
  stock_model?: 'snapshot' | 'aggregate' | 'ledger'
  model_config?: Record<string, unknown>
  freshness?: 'scheduled' | 'continuous' | 'on_demand'
  poll_seconds?: number
  reconcile_minutes?: number
  strategy?: string
  brake_max_jump_pct?: number
  data_as_of?: string | null
  masters?: SyncMasters
  unknown_warehouse?: 'create' | 'reject' | 'default' | null
  dry_run_at: string | null
  created_at: string
}

export interface SyncRejection { code: string; params: Record<string, unknown>; sku: string | null; row: number | null }

export interface SyncRun {
  id: string
  trigger_kind: 'schedule' | 'manual'
  status: 'running' | 'success' | 'failed' | 'braked'
  started_at: string
  finished_at: string | null
  duration_ms: number | null
  rows_read: number
  rows_valid: number
  created: number
  updated: number
  unchanged: number
  rejected: number
  missing: number
  missing_applied: number
  manual_overwritten: number
  error_code: string | null
  error_params: Record<string, unknown> | null
  rejected_sample: SyncRejection[] | null
  overwritten_sample: { sku: string; warehouse: string; field: string; manual_value: unknown; source_value: unknown }[] | null
  brake_overridden: boolean
}

export interface SyncDryRun {
  rows_read: number
  /** Rows another profile with a better priority owns: the run will skip them. */
  owned_elsewhere?: number
  owned_by?: string[]
  filtered_out: number
  rejected: number
  rejected_by_code: Record<string, number>
  rejected_sample: SyncRejection[]
  unknown_warehouses: string[]
  valid: number
  would_create: number
  would_update: number
  would_leave_unchanged: number
  /** What the run's safety brake would say about these rows; null = nothing. */
  brake_warning?: { code: string; params: { jumped: number; matched: number; factor: number; max_pct: number } } | null
  changes_sample: { sku: string; warehouse: string; action: 'create' | 'update';
                    fields: Record<string, { before: unknown; after: unknown }> }[]
  preview_rows: Record<string, unknown>[]
  sample_limit: number
  sample_truncated: boolean
  owned_fields: string[]
  stock_model?: 'snapshot' | 'aggregate' | 'ledger'
  examples?: SyncDryRunExample[]
  advice?: { code: string; params: Record<string, unknown> }[]
  masters?: {
    unknown_policy: string
    warehouses: { master_rows: number; new: string[]; renamed_in_source: { code: string; stockai: string; source: string }[]
                  inactive: string[]; defaulted: number; collisions: { code: string; kept: string; dropped: string }[]
                  totals: { warehouse: string; rows: number; quantity: number }[] }
    suppliers: { master_rows: number; collisions: { code: string; kept: string; dropped: string }[]
                 create?: string[]; lead_time_kept?: number }
  }
}

export interface SyncDryRunExample {
  sku: string; warehouse: string; total: number | null
  movements?: { id: string; type?: string | null; signed?: number; counted?: boolean; rejected?: string }[]
  movement_count?: number
  rows?: { quantity?: number; rejected?: string }[]
  row_count?: number
  aggregate?: string
}

export interface SyncColumn { name: string; type?: string; samples?: string[]; presence?: number }
export interface SyncSuggestion {
  mapping: Record<string, { column: string; confidence: number; label: 'high' | 'medium' | 'low'; reasons: string[] }>
  unmapped: string[]
  missing_required: string[]
}
export interface SyncTable {
  schema: string | null; name: string; kind: string; row_estimate: number | null
  score?: number; label?: string; reasons?: string[]
}
export interface SyncFieldsCatalog {
  fields: string[]; required: string[]; number_fields: string[]
  casts: string[]; cases: string[]; decimals: string[]; filter_ops: string[]
  source_kinds: string[]; modes: string[]; missing_policies: string[]
  negative_policies: string[]; duplicate_policies: string[]
  limits: { min_interval_minutes: number; min_poll_seconds?: number; max_profiles: number; max_rows_per_run: number; dry_run_sample: number }
  freshness_modes?: string[]; stock_models?: string[]; strategies?: string[]; aggregates?: string[]
  egress_ips?: string[]; documented_limits?: string[]; ledger_sign_modes?: string[]
}
export interface SyncDatabaseSource {
  id: string; name: string; connection_status: string; engine: SqlEngine; host: string; database: string
}

export const getSyncFields = () =>
  request<SyncFieldsCatalog>('GET', '/inventory-sync/fields', undefined, { silent: true })
export const listSyncProfiles = () =>
  request<SyncProfile[]>('GET', '/inventory-sync/profiles', undefined, { silent: true })
export const getSyncProfile = (id: string) =>
  request<SyncProfile>('GET', `/inventory-sync/profiles/${id}`, undefined, { silent: true })
export const listSyncRuns = (id: string) =>
  request<SyncRun[]>('GET', `/inventory-sync/profiles/${id}/runs?limit=30`, undefined, { silent: true })
export const listSyncSources = () =>
  request<SyncDatabaseSource[]>('GET', '/inventory-sync/sources', undefined, { silent: true })
export const discoverSyncSource = (id: string, refresh = false) =>
  request<{ tables: SyncTable[]; candidates: SyncTable[]; truncated: boolean }>(
    'GET', `/inventory-sync/sources/${id}/discover${refresh ? '?refresh=true' : ''}`, undefined, { silent: true })
export const getSyncTableColumns = (id: string, schema: string | null, table: string) =>
  request<{ columns: SyncColumn[]; suggestion: SyncSuggestion }>('GET',
    `/inventory-sync/sources/${id}/columns?table=${encodeURIComponent(table)}&schema=${encodeURIComponent(schema ?? '')}`,
    undefined, { silent: true })
export const inspectSyncSource = (id: string, body: { source_kind: SyncSourceKind; source_object?: string | null; source_query?: string | null }) =>
  request<{ columns: SyncColumn[]; sampled: number; suggestion: SyncSuggestion }>(
    'POST', `/inventory-sync/sources/${id}/inspect`, body, { silent: true })
export const dryRunSyncDraft = (body: SyncProfileInput) =>
  request<SyncDryRun>('POST', '/inventory-sync/dry-run', body, { silent: true })
export const createSyncProfile = (body: SyncProfileInput) =>
  request<SyncProfile>('POST', '/inventory-sync/profiles', body, { silent: true })
export const updateSyncProfile = (id: string, body: SyncProfileInput) =>
  request<SyncProfile & { disabled_by_edit: boolean }>('PATCH', `/inventory-sync/profiles/${id}`, body, { silent: true })
export const deleteSyncProfile = (id: string) =>
  request<{ deleted: string }>('DELETE', `/inventory-sync/profiles/${id}`, undefined, { silent: true })
export const dryRunSyncProfile = (id: string) =>
  request<SyncDryRun>('POST', `/inventory-sync/profiles/${id}/dry-run`, undefined, { silent: true })
export const enableSyncProfile = (id: string) =>
  request<SyncProfile>('POST', `/inventory-sync/profiles/${id}/enable`, undefined, { silent: true })
export const disableSyncProfile = (id: string) =>
  request<SyncProfile>('POST', `/inventory-sync/profiles/${id}/disable`, undefined, { silent: true })
export const runSyncProfile = (id: string, overrideBrake = false) =>
  request<SyncRun>('POST', `/inventory-sync/profiles/${id}/run`, { override_brake: overrideBrake }, { silent: true })

export interface SyncFreshnessProfile {
  profile_id: string; name: string; state: 'fresh' | 'stale' | 'blocked'; health: string
  reason: string | null; data_as_of: string | null; running: boolean
}
export interface SyncFreshness {
  state: 'fresh' | 'stale' | 'blocked' | 'none'; data_as_of: string | null; profiles: SyncFreshnessProfile[]
  can_refresh?: boolean
}
export interface SyncRefreshEntry {
  profile_id: string; profile_name: string; data_as_of: string | null
  status: 'done' | 'running' | 'cooldown' | 'paused' | 'blocked' | 'failed' | 'braked' | 'push'
  run_id?: string; joined?: boolean; retry_after_s?: number; reason?: string | null; error_code?: string | null
  created?: number; updated?: number; unchanged?: number; rejected?: number
}
export interface SyncRefreshResult { profiles: SyncRefreshEntry[]; freshness: SyncFreshness }

export const getSyncFreshness = () =>
  request<SyncFreshness>('GET', '/inventory-sync/freshness', undefined, { silent: true })

/** The live sync that owns a stock value, as the editors need it to warn. */
export interface SyncOwnerProfile {
  id: string
  name: string
  freshness: 'scheduled' | 'continuous' | 'on_demand' | string
  push: boolean
  interval_minutes?: number | null
  /** null: push or on demand — nobody can tell when it writes next. */
  next_sync_at: string | null
  fields: string[]
}
export interface SyncOwnership {
  items: { sku: string; warehouse: string; profile_id: string; fields: string[] }[]
  profiles: SyncOwnerProfile[]
  truncated: boolean
}
/** Which fields of these SKUs a live sync will overwrite at its next run. */
export const getSyncOwnership = (skus: string[]) =>
  request<SyncOwnership>('GET', `/inventory-sync/ownership?skus=${encodeURIComponent(skus.slice(0, 1000).join(','))}`,
    undefined, { silent: true })
export const refreshInventorySync = (body: { profile_id?: string; skus?: string[]; wait_seconds?: number }) =>
  request<SyncRefreshResult>('POST', '/inventory-sync/refresh', body, { silent: true })

export interface SyncHealth {
  profile_id: string; slug: string | null; name: string
  status: 'ok' | 'stale' | 'degraded' | 'paused' | 'blocked' | 'new'; http_status: number
  health: string; reason: string | null; reason_category: string | null; retries_on_its_own: boolean | null
  remedy_key: string | null; last_success_at: string | null; last_success_age_s: number | null
  data_as_of: string | null; next_run_at: string | null; consecutive_failures: number
  last_run_id: string | null; last_error_code: string | null
}
export interface SyncDoctorStage {
  stage: string; status: 'ok' | 'warning' | 'failed' | 'skipped'; code?: string
  params?: Record<string, unknown>; detail?: Record<string, unknown>; duration_ms?: number
  remedy_key?: string; category?: string
}
export interface SyncDoctorResult {
  ok: boolean; first_failure: SyncDoctorStage | null; stages: SyncDoctorStage[]; elapsed_ms: number
  egress_ips: string[]; diagnostic: Record<string, unknown>
}
export interface SyncOutcome { code: string; category: string; stage: string; health: string; retries: boolean; remedy_key: string; egress_hint: boolean }
export interface SyncRunDetail extends SyncRun {
  outcome: SyncOutcome | null; warnings: { codes: string[]; sample: Record<string, unknown>[] } | null
  refused_ceiling: number; owned_elsewhere: number; drift_count: number; run_kind: string
}
export interface SyncRecipes {
  grants: Record<string, string[]>; egress_ips: string[]
  examples: Record<string, { title: string; sql: string; product?: string; vendor?: string
                             engine?: string; verified?: boolean }>
  forwarders: Record<string, string>; view_template: Record<string, unknown>
}

export const getSyncProfileHealth = (id: string) =>
  request<SyncHealth>('GET', `/inventory-sync/profiles/${id}/health`, undefined, { silent: true })
export const runSyncDoctor = (id: string) =>
  request<SyncDoctorResult>('POST', `/inventory-sync/profiles/${id}/doctor`, undefined, { silent: true })
export const getSyncRunDetail = (id: string, runId: string) =>
  request<SyncRunDetail>('GET', `/inventory-sync/profiles/${id}/runs/${runId}`, undefined, { silent: true })
export const downloadSyncRejectedCsv = (id: string, runId: string) =>
  downloadBlob(`/inventory-sync/profiles/${id}/runs/${runId}/rejected.csv`, `rejected-${runId}.csv`)
export const getSyncRecipes = (sourceId?: string) =>
  request<SyncRecipes>('GET', `/inventory-sync/recipes${sourceId ? `?source_id=${encodeURIComponent(sourceId)}` : ''}`,
    undefined, { silent: true })
export const testSyncTransform = (body: { field: string; spec: SyncFieldMapping; value: unknown }) =>
  request<{ ok: boolean; output?: unknown; code?: string; params?: Record<string, unknown> }>(
    'POST', '/inventory-sync/transform-test', body, { silent: true })
export const exportSyncProfile = (id: string) =>
  request<Record<string, unknown>>('GET', `/inventory-sync/profiles/${id}/export`, undefined, { silent: true })
export const validateSyncDocument = (doc: unknown) =>
  request<{ valid: boolean; errors: { path: string; code: string; message: string }[] }>(
    'POST', '/inventory-sync/profiles/validate', doc, { silent: true })
export const applySyncDocument = (doc: unknown, dryRun = false) =>
  request<{ action: string; profile_id?: string; dry_run?: boolean; preview?: SyncDryRun | null }>(
    'POST', `/inventory-sync/profiles/apply${dryRun ? '?dry_run=true' : ''}`, doc, { silent: true })
export const suggestSyncView = (sourceId: string, body: { source_kind: string; source_schema?: string | null;
  source_object?: string | null; source_query?: string | null; mapping: Record<string, unknown> }) =>
  request<{ engine: string; sql?: string; pipeline?: unknown }>('POST', `/inventory-sync/sources/${sourceId}/suggest-view`,
    body, { silent: true })

export interface SyncPreset {
  id: string; vendor: string; product: string; engines: string[]; stock_model: string; strategy: string
  params: { name: string; kind: string; required: boolean; default: string | null; pattern: string }[]
  gotchas: string[]; verified: boolean
}
export const getSyncPresets = () =>
  request<{ presets: SyncPreset[]; not_direct: Record<string, { vendor: string; path: string }> }>(
    'GET', '/inventory-sync/presets', undefined, { silent: true })
export const renderSyncPreset = (id: string, engine: string, params: Record<string, string>) =>
  request<{ profile: SyncProfileInput & { strategy?: string }; preset: { id: string; verified: boolean; gotchas: string[] } }>(
    'POST', `/inventory-sync/presets/${encodeURIComponent(id)}/render`, { engine, params }, { silent: true })

// ── Bulk clear after a bad upload (backend/inventory/bulk_clear.py) ──────────
// Admin only, the company's name typed to confirm, and undoable once.
export type CleanupKind = 'inventory' | 'suppliers'
export interface DataCleanup {
  id: string
  kind: CleanupKind
  row_count: number
  created_at: string
  created_by: string | null
  restored_at: string | null
  restored_count: number | null
  skipped_count: number | null
}
export const listDataCleanups = (opts?: RequestOpts) =>
  request<{ company_name: string | null; items: DataCleanup[] }>('GET', '/data-cleanup', undefined, opts)
export const clearData = (kind: CleanupKind, confirm: string) =>
  request<DataCleanup>('POST', `/data-cleanup/${kind}`, { confirm })
export const restoreDataCleanup = (id: string) =>
  request<DataCleanup>('POST', `/data-cleanup/${encodeURIComponent(id)}/restore`)

// ── Voice mode (backend/voice, components/voice) ─────────────────────────────
// Only reached when the zero-token local resolver could not understand the
// command. Silent: the voice panel reports the failure itself, in words, and a
// toast on top would say it twice. `voice_llm_unavailable` means no AI
// provider is configured (or it is out of credit) — simple commands still work.
export const resolveVoice = (body: VoiceResolveRequest) =>
  request<VoiceResolveResponse>('POST', '/voice/resolve', body, { silent: true })
// A spoken QUESTION ("¿qué tengo que pedir hoy?"): the company assistant
// answers in 1-3 short sentences made to be read aloud. Silent for the same
// reason as resolveVoice — the panel says what went wrong.
export const askVoice = (body: VoiceAskRequest) =>
  request<VoiceAskResponse>('POST', '/voice/ask', body, { silent: true })
// What this company's voice mode can use: `server_transcription` is true when
// its AI provider can turn speech into text (OpenAI). Silent: a failure just
// means the browser's own recogniser is used.
export const getVoiceCapabilities = () =>
  request<VoiceCapabilities>('GET', '/voice/capabilities', undefined, { silent: true })
// One spoken clip (multipart: `file`, `lang`, `hints` as a JSON array) → its
// text. Silent: the voice panel says what went wrong. 409
// `voice_transcription_unavailable` means "use the browser's recogniser";
// 502 `voice_transcription_failed` carries the provider's reason in params.
export const transcribeVoice = (form: FormData) =>
  request<VoiceTranscribeResponse>('POST', '/voice/transcribe', form, { silent: true })


// ── Training (learning.stockai.es) ───────────────────────────────────────────
// The signed-in side: a person's own practice tests and, for an administrator,
// the team's progress. The public certification exam does not use these (it has
// no StockAI session): see lib/learning.ts. `authFlow`: on the public training
// site an expired StockAI session must not send the visitor to /login in the
// middle of a lesson; the page falls back to saving in the browser.
export interface LearningModuleSummary {
  attempts: number; best_score: number; best_total: number
  passed_at: string | null; last_at: string | null
}
export interface LearningCertificate { code: string; full_name: string; email: string | null; issued_at: string; score: number; total: number }
export interface LearningMe {
  full_name: string | null; email: string | null; company: string | null; role: string
  modules: Record<string, LearningModuleSummary>
  track: string[]; passed: string[]; completed_at: string | null
}
export interface LearningTeamRow extends Omit<LearningMe, 'company'> {
  user_id: string; status: string; certificate: LearningCertificate | null
}
export const recordLearningAttempt = (module: string, picks: number[], lang: string) =>
  request<{ score: number; total: number; passed: boolean; needed: number }>(
    'POST', '/learning/attempts', { module, picks, lang }, { silent: true, authFlow: true })
export const getLearningMe = () =>
  request<LearningMe>('GET', '/learning/me', undefined, { silent: true, authFlow: true })
export const getLearningTeam = () =>
  request<LearningTeamRow[]>('GET', '/learning/team', undefined, { silent: true })

// ── Optional module `quality` (backend/modules/quality/): production waste ───────
export interface QualityMapping {
  timestamp: string | null; line: string | null; product: string | null; lot: string | null
  qty_in: string | null; qty_scrap: string | null; qty_out: string | null; waste_pct: string | null
  parameters: string[] | null
}
export interface QualityPreview {
  dataset_id?: string
  columns: string[]
  sample: Record<string, string | number | boolean | null>[]
  suggested_mapping: QualityMapping
  /** Columns whose values are numbers: the only ones that can be process parameters. */
  numeric_columns?: string[]
}
export interface QualityDataset {
  id: string; name: string; source_kind: 'upload' | 'sql' | 'dataset'; source_ref: string | null
  mapping: QualityMapping; parameters: string[]; run_count: number; rejected: Record<string, number>
  target_scrap_pct: number | null; baseline_runs: number | null; created_at: string
  analyzed?: boolean; analysis_status?: 'ok' | 'refused' | null; analyzed_at?: string | null
}
export interface QualityBlock {
  runs: number; qty_in: number | null; qty_scrap: number | null; waste_pct: number
  cost_of_waste: number | null; costed_scrap_units: number; uncosted_scrap_units: number
}
export interface QualityEffect {
  threshold: number; n_low: number; n_high: number; mean_low: number; mean_high: number
  p_adjusted: number; significant: boolean; higher_side_is_worse: boolean
}
export interface QualityRecommendation { code: string; params: Record<string, number | string>; text: string }
export interface QualityDeviation {
  kind: 'control_limit' | 'predicted_above_target'; run_id: number; run_ts: string
  line: string | null; sku: string | null; series: string; rule: string; side: 'high' | 'low'
  value: number; center: number | null; limit: number
}
export interface QualityResult {
  data: { runs: number; first_run: string; last_run: string; parameters: string[]
          dropped_parameters: { parameter: string; reason: string }[]; lines: string[]; skus: number; lots: number }
  waste: {
    total: QualityBlock; units_known: boolean; cost_known: boolean; granularity: 'day' | 'week' | 'month'
    trend: { period: string; runs: number; waste_pct: number; qty_scrap: number | null; cost_of_waste: number | null }[]
    by_line: (QualityBlock & { line: string | null })[]
    by_sku: (QualityBlock & { sku: string | null; costed: boolean; unit_cost: number | null })[]
  }
  model: { kind: 'gradient_boosting' | 'linear'; runs: number; folds: number; cv_mae: number; cv_rmse: number
           cv_r2: number; baseline_mae: number; reliable: boolean }
  influence: { parameter: string; share: number; direction: 'up' | 'down' | 'none'; effect: QualityEffect | null }[]
  best_ranges: { parameter: string; best_low: number; best_high: number; overall_median: number }[]
  lots: { available: boolean; reason?: string; significant?: boolean; tested_lots?: number; untested_lots?: number
          min_lot_runs?: number
          lots: { lot: string; runs: number; mean_scrap_pct: number; rest_mean_scrap_pct: number
                  significant: boolean; worse: boolean; p_adjusted: number }[] }
  control: { charts: { line: string | null; series: string; mean: number; ucl: number; lcl: number
                       baseline_runs: number; runs: number }[]
             skipped_lines: { line: string | null; runs: number }[] }
  deviations: QualityDeviation[]; deviation_total: number; target_pct: number | null
  recommendations: QualityRecommendation[]
}
export interface QualityAnalysis {
  status: 'none' | 'ok' | 'refused'; result: QualityResult | null
  refusal_code?: string | null; refusal_params?: Record<string, unknown> | null
  narrative?: string | null; narrative_source?: 'llm' | 'rules' | null; analyzed_at?: string
}
export interface QualityMaterialImpact {
  available: boolean; reason: string | null
  items: { sku: string; recent_runs: number; predicted_scrap_pct: number; baseline_scrap_pct: number
           avg_qty_in: number; scrap_units_per_run: number; extra_scrap_units_per_run: number; has_bom: boolean
           materials: { sku: string; name: string | null; unit: string | null; per_unit: number
                        current_stock: number | null; scrap_qty_per_run: number; extra_qty_per_run: number }[] }[]
}
const _qualityForm = (file: File, extra: Record<string, string> = {}) => {
  const fd = new FormData()
  fd.append('file', file)
  for (const [k, v] of Object.entries(extra)) fd.append(k, v)
  return fd
}
const _qid = (id: string) => encodeURIComponent(id)
export const qualityPreviewFile = (file: File) =>
  request<QualityPreview>('POST', '/quality/preview', _qualityForm(file))
export const qualityMaterializeSource = (sourceId: string, body: { sql?: string; name?: string }) =>
  request<QualityPreview>('POST', `/quality/sources/${_qid(sourceId)}/materialize`, body)
export const qualityImportFile = (file: File, name: string, mapping: QualityMapping) =>
  request<QualityDataset>('POST', '/quality/datasets', _qualityForm(file, { name, mapping: JSON.stringify(mapping) }))
export const qualityImportDataset = (datasetId: string, name: string, mapping: QualityMapping) =>
  request<QualityDataset>('POST', '/quality/datasets/from-dataset', { dataset_id: datasetId, name, mapping })
export const listQualityDatasets = (opts?: RequestOpts) =>
  request<QualityDataset[]>('GET', '/quality/datasets', undefined, opts)
export const deleteQualityDataset = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/quality/datasets/${_qid(id)}`)
export const updateQualitySettings = (id: string, body: { target_scrap_pct: number | null; baseline_runs: number | null }) =>
  request<QualityDataset>('PATCH', `/quality/datasets/${_qid(id)}/settings`, body)
export const analyzeQuality = (id: string) =>
  request<QualityAnalysis>('POST', `/quality/datasets/${_qid(id)}/analyze`)
export const getQualityAnalysis = (id: string, opts?: RequestOpts) =>
  request<QualityAnalysis>('GET', `/quality/datasets/${_qid(id)}/analysis`, undefined, opts)
export const qualityNarrative = (id: string, lang: string) =>
  request<{ narrative: string; source: 'llm' | 'rules'; degraded_reason: string | null }>(
    'POST', `/quality/datasets/${_qid(id)}/narrative`, { lang })
export const getQualityMaterialImpact = (id: string, opts?: RequestOpts) =>
  request<QualityMaterialImpact>('GET', `/quality/datasets/${_qid(id)}/material-impact`, undefined, opts)
// ── Online stores: Shopify, MercadoLibre, Tiendanube (backend/commerce/, beta) ──
export type StoreVendor = 'shopify' | 'mercadolibre' | 'tiendanube'
export interface StoreVendorInfo {
  vendor: StoreVendor
  available: boolean
  auth: 'token' | 'oauth'
  /** Installation settings that are missing when the connector is unavailable. */
  missing: string[]
  beta: boolean
}
export interface StoreProbeStep {
  id: 'domain' | 'auth' | 'scopes' | 'sample'
  status: 'ok' | 'failed' | 'skipped'
  code?: string
  params?: Record<string, unknown>
}
export interface StoreProbe {
  ok: boolean
  failed_step: string | null
  steps: StoreProbeStep[]
  facts: Record<string, unknown>
}
export interface StoreConnection {
  id: string
  vendor: StoreVendor
  name: string
  shop_ref: string | null
  status: 'untested' | 'tested' | 'ok' | 'error' | 'blocked' | 'pending_oauth'
  enabled: boolean
  sync_stock: boolean
  sales_dataset_id: string | null
  dataset_name: string | null
  stock_profile_id: string | null
  interval_minutes: number
  window_days: number
  history_days: number
  reforecast_on_change: boolean
  latest_date: string | null
  tested_at: string | null
  last_test: StoreProbe | null
  last_run_at: string | null
  last_ok_at: string | null
  last_changed_at: string | null
  last_error_code: string | null
  last_error_params: Record<string, unknown> | null
  last_stats: Record<string, unknown> | null
  stock_state: 'ok' | 'held' | 'error' | null
  stock_stats: Record<string, unknown> | null
  next_run_at: string | null
  has_credentials: boolean
  running: boolean
}
export interface StoreReport { skipped: Record<string, number>; samples: Record<string, string[]>; warnings: string[] }
export interface StorePreview {
  since: string
  sales: { rows: number; skus: number; first_date: string | null; last_date: string | null; sample: Record<string, unknown>[]; report: StoreReport }
  stock: { rows: number; sample: Record<string, unknown>[]; report: StoreReport; enabled: boolean }
}
export const getStoreVendors = () => request<StoreVendorInfo[]>('GET', '/commerce/vendors')
export const getStoreConnections = () => request<StoreConnection[]>('GET', '/commerce/connections')
export const createShopifyConnection = (body: {
  name?: string; shop_domain: string; access_token: string; sync_stock?: boolean
}) => request<StoreConnection>('POST', '/commerce/connections', body)
export const probeStoreCredentials = (body: { vendor: StoreVendor; shop_domain?: string; access_token?: string }) =>
  request<StoreProbe>('POST', '/commerce/probe', body)
export const startStoreOauth = (body: { vendor: StoreVendor; name?: string; country?: string; sync_stock?: boolean }) =>
  request<{ connection_id: string; authorize_url: string }>('POST', '/commerce/oauth/start', body)
export const testStoreConnection = (id: string) => request<StoreProbe>('POST', `/commerce/connections/${id}/test`)
export const previewStoreConnection = (id: string) => request<StorePreview>('POST', `/commerce/connections/${id}/preview`)
export const syncStoreConnection = (id: string) =>
  request<{ run: { error: string | null; changed?: boolean; total_rows?: number }; connection: StoreConnection }>(
    'POST', `/commerce/connections/${id}/sync`)
export const updateStoreConnection = (id: string, body: Partial<Pick<StoreConnection,
  'name' | 'enabled' | 'sync_stock' | 'interval_minutes' | 'window_days' | 'reforecast_on_change'>>) =>
  request<StoreConnection>('PATCH', `/commerce/connections/${id}`, body)
export const deleteStoreConnection = (id: string) =>
  request<{ deleted: boolean; dataset_id: string | null }>('DELETE', `/commerce/connections/${id}`)
// ── Accounting systems: QuickBooks Online, Xero (backend/accounting/, beta) ──
export type AccountingVendor = 'quickbooks' | 'xero'
export interface AccountingVendorInfo {
  vendor: AccountingVendor
  available: boolean
  /** Installation settings that are missing when the connector is unavailable. */
  missing: string[]
  beta: boolean
}
export interface AccountingProbe {
  ok: boolean
  failed_step: string | null
  steps: { id: 'auth' | 'items' | 'vendors'; status: 'ok' | 'failed' | 'skipped'; code?: string; params?: Record<string, unknown> }[]
  facts: { company_name?: string | null; items?: number; vendors?: number }
}
export interface AccountingStockResult {
  state: 'ok' | 'held' | 'error'
  code?: string
  created?: number | null
  updated?: number | null
  rejected?: number | null
}
export interface AccountingRunStats {
  error: string | null
  items_read?: number
  vendors_read?: number
  items_report?: StoreReport
  vendors_report?: StoreReport
  suppliers?: { created: number; matched: number; matched_inactive: number }
  stock?: AccountingStockResult
  linked?: number
}
export interface AccountingConnection {
  id: string
  vendor: AccountingVendor
  name: string
  company_ref: string | null
  company_name: string | null
  company_choices: { id: string; name: string }[] | null
  status: 'untested' | 'tested' | 'ok' | 'error' | 'blocked' | 'choose_company'
  enabled: boolean
  interval_minutes: number
  stock_profile_id: string | null
  tested_at: string | null
  last_test: AccountingProbe | null
  previewed_at: string | null
  last_run_at: string | null
  last_ok_at: string | null
  last_error_code: string | null
  last_error_params: Record<string, unknown> | null
  last_stats: AccountingRunStats | null
  next_run_at: string | null
  has_credentials: boolean
  running: boolean
}
export interface AccountingChange { sku: string; before: number | null; after: number }
export interface AccountingPreview {
  warehouse: string | null
  warehouse_ambiguous: boolean
  items: {
    read: number; new: number; new_sample: string[]
    stock_changes: number; stock_sample: AccountingChange[]
    cost_changes: number; cost_sample: AccountingChange[]
    unchanged: number; report: StoreReport
  }
  ceiling: { max: number | null; current: number; adding: number; exceeds: boolean }
  suppliers: { read: number; create: number; create_sample: string[]; matched: number; matched_inactive: number; report: StoreReport }
}
export const getAccountingVendors = () => request<AccountingVendorInfo[]>('GET', '/accounting/vendors')
export const getAccountingConnections = () => request<AccountingConnection[]>('GET', '/accounting/connections')
export const startAccountingOauth = (body: { vendor: AccountingVendor; name?: string }) =>
  request<{ connection_id: string; authorize_url: string }>('POST', '/accounting/oauth/start', body)
export const chooseAccountingCompany = (id: string, companyId: string) =>
  request<AccountingConnection>('POST', `/accounting/connections/${id}/company`, { company_id: companyId })
export const testAccountingConnection = (id: string) =>
  request<AccountingProbe>('POST', `/accounting/connections/${id}/test`)
export const previewAccountingConnection = (id: string) =>
  request<AccountingPreview>('POST', `/accounting/connections/${id}/preview`)
export const importAccountingConnection = (id: string) =>
  request<{ run: AccountingRunStats; connection: AccountingConnection }>('POST', `/accounting/connections/${id}/import`)
export const updateAccountingConnection = (id: string, body: Partial<Pick<AccountingConnection,
  'name' | 'enabled' | 'interval_minutes'>>) =>
  request<AccountingConnection>('PATCH', `/accounting/connections/${id}`, body)
export const deleteAccountingConnection = (id: string) =>
  request<{ deleted: boolean }>('DELETE', `/accounting/connections/${id}`)
