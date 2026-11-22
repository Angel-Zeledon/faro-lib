// The public certification exam's client (learning.stockai.es).
//
// A candidate has no StockAI session: they prove an email with a code and get a
// learning token, sent as `X-Learning-Token`. These calls use a plain fetch, not
// lib/api.ts `request`, on purpose: `request` treats a 401 as an expired StockAI
// session and sends the browser to /login, which is wrong for a candidate whose
// exam token ran out. Errors still come back as ApiError, so the page renders
// them with useErrorDetail like every other screen.
import { ApiError, apiErrorFromResponse, type LearningCertificate } from '@/lib/api'

const TOKEN_KEY = 'stockai.learningToken.v1'

export function getLearningToken(): string | null {
  try { return window.localStorage.getItem(TOKEN_KEY) } catch { return null }
}

export function setLearningToken(token: string | null) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token)
    else window.localStorage.removeItem(TOKEN_KEY)
  } catch { /* private window: the exam works for this tab only */ }
}

export interface ExamQuestion { q: string; options: string[] }
export interface OpenExam {
  id: string
  expires_at: string
  /** The server's clock when this was sent: the countdown runs on it. */
  server_now: string
  /** Answers saved so far (null = none yet). */
  answers: (number | null)[] | null
  questions: ExamQuestion[]
}
export interface CandidateStatus {
  email: string
  full_name: string
  certificate: LearningCertificate | null
  open_exam: OpenExam | null
  last_result: { score: number; total: number; passed: boolean; submitted_at: string } | null
  next_attempt_at: string | null
  exam: { size: number; minutes: number; needed: number; retake_hours: number }
}
export interface ExamResult {
  score: number; total: number; needed: number; passed: boolean
  by_module: Record<string, { right: number; total: number }>
  certificate: LearningCertificate | null
  next_attempt_at: string | null
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  const token = getLearningToken()
  if (token) headers['X-Learning-Token'] = token
  let res: Response
  try {
    res = await fetch(`/api/learning${path}`, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError('network', 0, '', path)
  }
  if (!res.ok) {
    if (res.status === 401) setLearningToken(null)
    throw await apiErrorFromResponse(res, path)
  }
  const json = await res.json()
  return (json?.data !== undefined ? json.data : json) as T
}

export const requestExamCode = (email: string, full_name: string, lang: string) =>
  call<{ sent: boolean; expires_in_minutes: number }>('POST', '/certification/code', { email, full_name, lang })

export async function verifyExamCode(email: string, code: string): Promise<CandidateStatus> {
  const data = await call<CandidateStatus & { token: string }>('POST', '/certification/verify', { email, code })
  setLearningToken(data.token)
  return data
}

export const getCandidateStatus = () => call<CandidateStatus>('GET', '/certification/me')
export const startExam = (lang: string) => call<OpenExam>('POST', '/certification/exams', { lang })
export const saveExamAnswers = (id: string, answers: (number | null)[]) =>
  call<{ saved: boolean }>('PUT', `/certification/exams/${encodeURIComponent(id)}/answers`, { answers })
export const submitExam = (id: string, answers: (number | null)[]) =>
  call<ExamResult>('POST', `/certification/exams/${encodeURIComponent(id)}/submit`, { answers })
export async function eraseCandidate(): Promise<void> {
  await call('DELETE', '/certification/me')
  setLearningToken(null)
}
export const getPublicCertificate = (code: string) =>
  call<LearningCertificate>('GET', `/certificates/${encodeURIComponent(code.trim())}`)

/** Where the training site lives, absolute when it has its own origin. */
export function learningHref(path = '/capacitacion'): string {
  const origin = (process.env.NEXT_PUBLIC_LEARNING_URL || '').replace(/\/+$/, '')
  return `${origin}${path}`
}
