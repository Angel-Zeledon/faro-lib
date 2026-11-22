'use client'
// The certification exam (/capacitacion/examen). Steps: name + email → the
// 6-digit code → the rules → the exam (questions from the server, options
// already shuffled, no answer key here) → the result. The server scores, keeps
// the clock and decides when a retake is allowed; this page only shows it.
//
// Nothing a candidate answers is lost: every change is saved on the server
// (and in this browser), the countdown runs on the server's clock, and an exam
// whose time runs out is graded server-side with what was saved — so a closed
// tab, a dropped connection or a failed last submit still ends in a result.
import Link from 'next/link'
import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { useErrorDetail } from '@/components/ui/States'
import { isApiError } from '@/lib/api'
import { QUIZ_ORDER } from '@/i18n/learningQuiz'
import {
  eraseCandidate, getCandidateStatus, getLearningToken, requestExamCode, saveExamAnswers, setLearningToken,
  startExam, submitExam, verifyExamCode, type CandidateStatus, type ExamResult, type OpenExam,
} from '@/lib/learning'
import {
  LEARN_HOME, LearningShell, fill, formatDate, useSiteCopy,
} from '@/components/learning/LearningShell'
import { QUIZ_CSS } from '@/components/learning/QuizRunner'

const EXAM_CSS = `
.ex-wrap { max-width: 760px; }
.ex-dots { display: flex; flex-wrap: wrap; gap: 6px; margin: 0 0 18px; }
.ex-dot { all: unset; cursor: pointer; width: 28px; height: 28px; border-radius: 8px; display: grid; place-items: center; font-size: 12px; font-weight: 700; border: 1px solid var(--lp-border); color: var(--lp-muted); }
.ex-dot:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.ex-dot.is-done { background: var(--lp-accent-bg); border-color: var(--lp-accent-bd); color: var(--lp-accent); }
.ex-dot.is-here { outline: 2px solid var(--lp-accent); outline-offset: 1px; }
.ex-clock { font-variant-numeric: tabular-nums; font-weight: 700; color: var(--lp-text); }
.ex-clock.is-low { color: var(--lp-red); }
.ex-clock.is-low::before { content: '⏱ '; }
.ex-mod { display: grid; grid-template-columns: 1fr auto; gap: 6px 16px; max-width: 520px; margin: 0 0 12px; font-size: 15px; color: var(--lp-body); }
.ex-mod b { color: var(--lp-text); font-variant-numeric: tabular-nums; }
.ex-confirm { margin-top: 16px; border: 1px solid var(--lp-amber); border-radius: 12px; padding: 14px 16px; }
.ex-danger { margin-top: 40px; border-top: 1px solid var(--lp-border); padding-top: 18px; }
.ex-note { font-size: 13.5px; color: var(--lp-muted); margin: 14px 0 0; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
`

function clock(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

const codeOf = (err: unknown) => (isApiError(err) ? err.code : '')

function SignIn({ onReady }: { onReady: (st: CandidateStatus) => void }) {
  const { S, lang } = useSiteCopy()
  const errorDetail = useErrorDetail()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [sent, setSent] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const send = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError('')
    try {
      const r = await requestExamCode(email, name, lang)
      setSent(r.expires_in_minutes)
    } catch (err) { setError(errorDetail(err)) } finally { setBusy(false) }
  }
  const verify = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { onReady(await verifyExamCode(email, code)) } catch (err) { setError(errorDetail(err)) } finally { setBusy(false) }
  }

  return (
    <div className="ln-card ex-wrap">
      {sent === null ? (
        <form onSubmit={send}>
          <div className="ln-field">
            <label htmlFor="ex-name">{S.nameLabel}</label>
            <input id="ex-name" value={name} onChange={e => setName(e.target.value)} autoComplete="name" required maxLength={120} />
          </div>
          <div className="ln-field">
            <label htmlFor="ex-email">{S.emailLabel}</label>
            <input id="ex-email" type="email" value={email} onChange={e => setEmail(e.target.value)} autoComplete="email" required />
          </div>
          <button type="submit" className="btn-primary" disabled={busy || !name.trim() || !email.trim()}>
            {busy ? S.sending : S.sendCode}
          </button>
          <p className="ex-note">{S.returnHint}</p>
          <p className="ex-note">{S.privacy}</p>
        </form>
      ) : (
        <form onSubmit={verify}>
          <p className="ln-p">{fill(S.codeSent, { email, minutes: sent })}</p>
          <div className="ln-field">
            <label htmlFor="ex-code">{S.codeLabel}</label>
            <input id="ex-code" inputMode="numeric" autoComplete="one-time-code" autoFocus value={code}
              onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} required />
          </div>
          <div className="ln-row">
            <button type="submit" className="btn-primary" disabled={busy || code.length !== 6}>{S.verify}</button>
            <button type="button" className="ln-link" onClick={() => { setSent(null); setCode(''); setError('') }}>{S.changeEmail}</button>
          </div>
        </form>
      )}
      {error && <p className="ln-error" role="alert">{error}</p>}
    </div>
  )
}

/** The answers to resume with: the server's copy, else this browser's, else blank. */
function initialAnswers(exam: OpenExam, storeKey: string): (number | null)[] {
  const valid = (a: unknown): a is (number | null)[] =>
    Array.isArray(a) && a.length === exam.questions.length
    && a.every((v, i) => v === null || (Number.isInteger(v) && v >= 0 && v < exam.questions[i].options.length))
  if (valid(exam.answers)) return exam.answers
  try {
    const saved = JSON.parse(window.localStorage.getItem(storeKey) || 'null')
    if (valid(saved)) return saved
  } catch { /* start blank */ }
  return exam.questions.map(() => null)
}

function Exam({ exam, onDone, onClosed, onSessionLost }: {
  exam: OpenExam
  onDone: (r: ExamResult, timedOut: boolean) => void
  /** The server already closed this exam (time ran out, or another tab sent it). */
  onClosed: () => void
  onSessionLost: (message: string) => void
}) {
  const { S, Q } = useSiteCopy()
  const errorDetail = useErrorDetail()
  const storeKey = `stockai.examAnswers.${exam.id}`
  const [answers, setAnswers] = useState<(number | null)[]>(() => initialAnswers(exam, storeKey))
  // Server clock minus browser clock, measured when the exam arrived.
  const [skew] = useState(() => Date.parse(exam.server_now) - Date.now())
  const deadline = Date.parse(exam.expires_at)
  const [left, setLeft] = useState(() => deadline - (Date.now() + skew))
  const [qi, setQi] = useState(0)
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [offline, setOffline] = useState(false)
  const [announce, setAnnounce] = useState('')
  const headRef = useRef<HTMLHeadingElement>(null)
  const sentRef = useRef(false)
  const firstSave = useRef(true)

  // Every change: kept in this browser at once, and on the server shortly after.
  useEffect(() => {
    try { window.localStorage.setItem(storeKey, JSON.stringify(answers)) } catch { /* memory only */ }
    if (firstSave.current) { firstSave.current = false; return }
    const id = window.setTimeout(() => {
      saveExamAnswers(exam.id, answers)
        .then(() => setOffline(false))
        .catch(err => {
          const code = codeOf(err)
          if (code === 'learning_exam_expired' || code === 'learning_exam_submitted') onClosed()
          else if (isApiError(err) && err.status === 401) onSessionLost(errorDetail(err))
          else setOffline(true)
        })
    }, 700)
    return () => window.clearTimeout(id)
  }, [answers, storeKey, exam.id, onClosed, onSessionLost, errorDetail])
  useEffect(() => { headRef.current?.focus({ preventScroll: true }) }, [qi])

  const submit = useCallback(async (timedOut = false) => {
    if (sentRef.current) return
    sentRef.current = true
    setBusy(true); setError('')
    try {
      const r = await submitExam(exam.id, answers)
      try { window.localStorage.removeItem(storeKey) } catch { /* nothing to clean */ }
      onDone(r, timedOut)
    } catch (err) {
      const code = codeOf(err)
      if (code === 'learning_exam_expired' || code === 'learning_exam_submitted') { onClosed(); return }
      if (isApiError(err) && err.status === 401) { onSessionLost(errorDetail(err)); return }
      sentRef.current = false
      setError(errorDetail(err))
      setBusy(false)
    }
  }, [answers, exam.id, onDone, onClosed, onSessionLost, storeKey, errorDetail])

  // The clock. At zero it submits, and keeps retrying every few seconds if the
  // network fails; past the server's grace the server closes the exam itself
  // with the saved answers, and onClosed shows that result.
  useEffect(() => {
    let warned5 = false, warned1 = false, lastTry = 0
    const id = window.setInterval(() => {
      const ms = deadline - (Date.now() + skew)
      setLeft(ms)
      if (!warned5 && ms <= 5 * 60_000 && ms > 60_000) { warned5 = true; setAnnounce(fill(S.timeLow, { minutes: 5 })) }
      if (!warned1 && ms <= 60_000 && ms > 0) { warned1 = true; setAnnounce(fill(S.timeLow, { minutes: 1 })) }
      if (ms <= 0 && Date.now() - lastTry > 5000) { lastTry = Date.now(); submit(true) }
      if (ms < -90_000) { window.clearInterval(id); onClosed() }
    }, 1000)
    return () => window.clearInterval(id)
  }, [deadline, skew, submit, onClosed, S.timeLow])

  const q = exam.questions[qi]
  const blank = answers.filter(a => a === null).length
  const last = qi === exam.questions.length - 1
  return (
    <div className="qz-panel ex-wrap">
      <div className="qz-top">
        <span className="qz-count">{fill(Q.ui.questionOf, { n: qi + 1, total: exam.questions.length })}</span>
        <span className={`ex-clock${left < 5 * 60_000 ? ' is-low' : ''}`} role="timer">{fill(S.timeLeft, { time: clock(left) })}</span>
      </div>
      <p className="sr-only" aria-live="polite">{announce}</p>
      <nav className="ex-dots" aria-label={S.questionsNav}>
        {exam.questions.map((_, i) => (
          <button key={i} type="button" aria-current={i === qi ? 'step' : undefined}
            aria-label={fill(S.dotLabel, { n: i + 1, state: answers[i] !== null ? S.answeredWord : S.blankWord })}
            className={`ex-dot${answers[i] !== null ? ' is-done' : ''}${i === qi ? ' is-here' : ''}`} onClick={() => setQi(i)}>{i + 1}</button>
        ))}
      </nav>
      <h2 className="qz-q" tabIndex={-1} ref={headRef}>{q.q}</h2>
      <ul className="qz-opts">
        {q.options.map((opt, pos) => (
          <li key={pos}>
            <button type="button" className={`qz-opt${answers[qi] === pos ? ' is-chosen' : ''}`} aria-pressed={answers[qi] === pos}
              onClick={() => setAnswers(prev => prev.map((a, i) => (i === qi ? pos : a)))}>
              <span className="qz-letter" aria-hidden>{String.fromCharCode(65 + pos)}</span>
              <span>{opt}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="qz-actions">
        <button type="button" className="btn-ghost" disabled={qi === 0} onClick={() => setQi(qi - 1)}>← {S.prev}</button>
        {!last && <button type="button" className="btn-primary" onClick={() => setQi(qi + 1)}>{S.next} →</button>}
        {(last || left <= 0) && (
          <button type="button" className="btn-primary" disabled={busy} onClick={() => (blank && !confirm && left > 0 ? setConfirm(true) : submit())}>
            {busy ? S.submitting : S.submit}
          </button>
        )}
      </div>
      {confirm && blank > 0 && (
        <div className="ex-confirm" role="alert">
          <p className="ln-p">{blank === 1 ? S.unansweredOne : fill(S.unanswered, { n: blank })}</p>
          <div className="ln-row">
            <button type="button" className="btn-primary" disabled={busy} onClick={() => submit()}>{S.submitAnyway}</button>
            <button type="button" className="btn-ghost" onClick={() => { setConfirm(false); setQi(answers.findIndex(a => a === null)) }}>{S.keepGoing}</button>
          </div>
        </div>
      )}
      {offline && <p className="ex-note" role="status">{S.offlineNote}</p>}
      {error && <p className="ln-error" role="alert">{error}</p>}
    </div>
  )
}

export function LearningExam() {
  const { S, Q, lang } = useSiteCopy()
  const errorDetail = useErrorDetail()
  const [status, setStatus] = useState<CandidateStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [exam, setExam] = useState<OpenExam | null>(null)
  const [result, setResult] = useState<{ r: ExamResult; timedOut: boolean } | null>(null)
  const [closedLate, setClosedLate] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [erasing, setErasing] = useState(false)
  const [erased, setErased] = useState(false)
  const resultRef = useRef<HTMLHeadingElement>(null)

  const refresh = useCallback(async () => {
    if (!getLearningToken()) { setStatus(null); setLoading(false); return }
    try { setStatus(await getCandidateStatus()) } catch { setStatus(null) } finally { setLoading(false) }
  }, [])
  useEffect(() => { refresh() }, [refresh])
  useEffect(() => { if (result || closedLate) resultRef.current?.focus() }, [result, closedLate, status])

  const begin = async () => {
    setError('')
    try { setExam(await startExam(lang)); window.scrollTo({ top: 0 }) } catch (err) { setError(errorDetail(err)); refresh() }
  }
  const erase = async () => {
    setError('')
    try { await eraseCandidate(); setStatus(null); setErased(true); setErasing(false) } catch (err) { setError(errorDetail(err)) }
  }
  const signOut = () => { setLearningToken(null); setStatus(null); setExam(null); setResult(null); setClosedLate(false) }
  const onClosed = useCallback(() => { setExam(null); setClosedLate(true); refresh() }, [refresh])
  const onSessionLost = useCallback((message: string) => {
    setLearningToken(null); setExam(null); setStatus(null); setNotice(message)
  }, [])

  const vars = status ? { size: status.exam.size, minutes: status.exam.minutes, needed: status.exam.needed, hours: status.exam.retake_hours } : null
  const certHref = (code: string) => `/capacitacion/certificado/${code}`

  let body: React.ReactNode
  if (loading) body = <p className="ln-p">{S.loading}</p>
  else if (exam && !result) {
    body = <Exam exam={exam} onClosed={onClosed} onSessionLost={onSessionLost}
      onDone={(r, timedOut) => { setResult({ r, timedOut }); setExam(null); refresh() }} />
  } else if (result) {
    const { r, timedOut } = result
    const topics = QUIZ_ORDER.filter(k => r.by_module[k])
    body = (
      <div className="ln-card ex-wrap">
        {timedOut && <p className="ln-p">{S.timeUp}</p>}
        <h2 className="ln-h2" tabIndex={-1} ref={resultRef}>{r.passed ? S.passedTitle : S.failedTitle}</h2>
        <p className="qz-score">{r.score} / {r.total}</p>
        <p className="ln-p">{fill(S.scoreLine, { score: r.score, total: r.total, needed: r.needed })}</p>
        {topics.length > 0 && (
          <>
            <h3 className="ln-h2" style={{ fontSize: 17 }}>{S.byModuleTitle}</h3>
            <div className="ex-mod">
              {topics.map(k => (
                <Fragment key={k}><span>{Q.modules[k].label}</span><b>{r.by_module[k].right}/{r.by_module[k].total}</b></Fragment>
              ))}
            </div>
          </>
        )}
        {!r.passed && <p className="ex-note">{S.byModuleNote}</p>}
        {!r.passed && r.next_attempt_at && <p className="ln-p">{fill(S.retakeAt, { date: formatDate(r.next_attempt_at, lang, true) })}</p>}
        <div className="ln-row" style={{ marginTop: 16 }}>
          {r.certificate && <Link href={certHref(r.certificate.code)} className="btn-primary">{S.viewCertificate} →</Link>}
          {!r.passed && <Link href={LEARN_HOME} className="btn-primary">{S.studyAgain}</Link>}
        </div>
      </div>
    )
  } else if (!status) {
    body = (
      <>
        {erased && <p className="ln-ok" role="status">{S.eraseDone}</p>}
        {notice && <p className="ln-error" role="alert">{notice}</p>}
        <SignIn onReady={st => { setStatus(st); setErased(false); setNotice('') }} />
      </>
    )
  } else {
    body = (
      <div className="ln-card ex-wrap">
        <p className="ln-p"><b style={{ color: 'var(--lp-text)' }}>{status.full_name}</b> · {status.email} · <button type="button" className="ln-link" onClick={signOut}>{S.signOut}</button></p>
        {closedLate && status.last_result && (
          <>
            <h2 className="ln-h2" tabIndex={-1} ref={resultRef}>{status.last_result.passed ? S.passedTitle : S.failedTitle}</h2>
            <p className="ln-p">{S.closedLate}</p>
            <p className="ln-p">{fill(S.lastResult, { score: status.last_result.score, total: status.last_result.total })}</p>
          </>
        )}
        {status.certificate ? (
          <>
            {!closedLate && <h2 className="ln-h2">{S.alreadyCertified}</h2>}
            <Link href={certHref(status.certificate.code)} className="btn-primary">{S.viewCertificate} →</Link>
          </>
        ) : status.next_attempt_at && !status.open_exam ? (
          <>
            {!closedLate && <h2 className="ln-h2">{S.waitTitle}</h2>}
            {!closedLate && status.last_result && <p className="ln-p">{fill(S.lastResult, { score: status.last_result.score, total: status.last_result.total })}</p>}
            <p className="ln-p">{fill(S.retakeAt, { date: formatDate(status.next_attempt_at, lang, true) })}</p>
            <Link href={LEARN_HOME} className="btn-primary">{S.studyAgain}</Link>
          </>
        ) : (
          <>
            <h2 className="ln-h2">{S.rulesTitle}</h2>
            <ul className="ln-list">{vars && S.rules.map(rule => <li key={rule}>{fill(rule, vars)}</li>)}</ul>
            <button type="button" className="btn-primary" onClick={status.open_exam ? () => setExam(status.open_exam) : begin}>
              {status.open_exam ? S.resume : S.begin} →
            </button>
          </>
        )}
        {error && <p className="ln-error" role="alert">{error}</p>}
        <div className="ex-danger">
          {erasing ? (
            <>
              <p className="ln-p">{S.eraseConfirm}</p>
              <div className="ln-row">
                <button type="button" className="btn-primary" onClick={erase}>{S.eraseYes}</button>
                <button type="button" className="btn-ghost" onClick={() => setErasing(false)}>{S.eraseNo}</button>
              </div>
            </>
          ) : <button type="button" className="ln-link" onClick={() => setErasing(true)}>{S.erase}</button>}
        </div>
      </div>
    )
  }

  return (
    <LearningShell active="exam">
      <style dangerouslySetInnerHTML={{ __html: QUIZ_CSS + EXAM_CSS }} />
      <h1 className="ln-h1">{S.examTitle}</h1>
      {!exam && !result && !status && !loading && <p className="ln-lead">{S.examLead}</p>}
      {body}
    </LearningShell>
  )
}
