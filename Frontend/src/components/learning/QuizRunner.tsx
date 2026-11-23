'use client'
// A practice test of the training site: one question at a time, the answer
// locks, the explanation and a help link appear, the score shows at the end.
// Copy in i18n/learningQuiz.ts (the right answer is listed first; the options
// are shown in a fixed shuffle, the same on the server render and in every
// browser). The parent decides where the result is saved.
import { useEffect, useRef, useState } from 'react'
import { siteHref } from '@/lib/siteUrls'
import { localizeHref } from '@/components/landing/sitePaths'
import type { QuizKey, QuizQuestion } from '@/i18n/learningQuiz'
import { fill, useSiteCopy } from '@/components/learning/LearningShell'

/** Share of right answers that passes (the server applies the same rule). */
export const PASS_SHARE = 0.8
export const neededToPass = (total: number) => Math.ceil(total * PASS_SHARE - 1e-9)

export const QUIZ_CSS = `
.qz-panel { max-width: 760px; border: 1px solid var(--lp-border); border-radius: 16px; background: var(--lp-bg); padding: 24px 24px 22px; scroll-margin-top: 96px; }
.qz-top { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.qz-back { all: unset; cursor: pointer; font-size: 14px; font-weight: 600; color: var(--lp-accent); }
.qz-back:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 3px; border-radius: 4px; }
.qz-count { font-size: 13px; color: var(--lp-muted); }
.qz-bar { height: 4px; border-radius: 4px; background: var(--lp-surface); overflow: hidden; margin-bottom: 20px; }
.qz-bar span { display: block; height: 100%; background: var(--lp-accent); transition: width 0.3s var(--lp-ease); }
.qz-q { font-family: var(--font-brand), system-ui, sans-serif; font-size: 19px; line-height: 1.45; font-weight: 600; color: var(--lp-text); margin: 0 0 16px; outline: none; }
.qz-opts { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
.qz-opt { all: unset; box-sizing: border-box; cursor: pointer; display: flex; gap: 12px; align-items: flex-start; width: 100%; border: 1px solid var(--lp-border); border-radius: 12px; padding: 12px 14px; font-size: 15px; line-height: 1.55; color: var(--lp-body); background: var(--lp-bg); transition: border-color 0.15s, background 0.15s; }
.qz-opt:hover:not([aria-disabled="true"]) { border-color: var(--lp-accent-bd); background: var(--lp-accent-bg); }
.qz-opt:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.qz-opt[aria-disabled="true"] { cursor: default; }
.qz-opt.is-chosen { border-color: var(--lp-accent); background: var(--lp-accent-bg); color: var(--lp-text); }
.qz-letter { flex: none; width: 24px; height: 24px; border-radius: 50%; border: 1px solid var(--lp-border-strong); display: grid; place-items: center; font-size: 12.5px; font-weight: 700; color: var(--lp-muted); margin-top: 1px; }
.qz-opt.is-chosen .qz-letter { border-color: var(--lp-accent); background: var(--lp-accent); color: #fff; }
.qz-opt.is-right { border-color: var(--lp-green-bd); background: var(--lp-green-bg); color: var(--lp-text); }
.qz-opt.is-right .qz-letter { border-color: var(--lp-green); background: var(--lp-green); color: var(--lp-bg); }
.qz-opt.is-wrong { border-color: var(--lp-red); color: var(--lp-text); }
.qz-opt.is-wrong .qz-letter { border-color: var(--lp-red); background: var(--lp-red); color: var(--lp-bg); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
.qz-feedback { margin-top: 16px; border-radius: 12px; padding: 14px 16px; background: var(--lp-bg2); border: 1px solid var(--lp-border); }
.qz-verdict { font-weight: 700; margin: 0 0 6px; font-size: 15px; }
.qz-verdict.is-right { color: var(--lp-green); }
.qz-verdict.is-wrong { color: var(--lp-red); }
.qz-why { margin: 0; font-size: 15px; line-height: 1.65; color: var(--lp-body); }
.qz-more { display: inline-block; margin-top: 8px; font-size: 14px; font-weight: 600; color: var(--lp-accent); }
.qz-actions { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 20px; }
.qz-hint { font-size: 13.5px; color: var(--lp-muted); margin: 14px 0 0; }
.qz-score { font-family: var(--font-brand), system-ui, sans-serif; font-size: 40px; font-weight: 700; color: var(--lp-text); margin: 4px 0 2px; }
.qz-score-line { font-size: 16px; color: var(--lp-body); margin: 0 0 18px; }
.qz-missed { list-style: none; margin: 8px 0 0; padding: 0; display: grid; gap: 12px; }
.qz-missed li { border: 1px solid var(--lp-border); border-radius: 12px; padding: 12px 14px; }
.qz-missed b { display: block; font-size: 15px; color: var(--lp-text); margin-bottom: 6px; }
.qz-missed p { margin: 0; font-size: 14.5px; line-height: 1.6; color: var(--lp-body); }
.qz-missed .qz-ans { margin-bottom: 6px; color: var(--lp-text); }
@media (max-width: 760px) { .qz-panel { padding: 18px 16px 16px; } .qz-q { font-size: 17.5px; } }
`

/**
 * The order the answers are shown in: a fixed shuffle per question, so the
 * right one (listed first in the copy) is not always "A".
 */
export function shownOrder(key: string, qi: number, n: number): number[] {
  let h = 2166136261
  for (const ch of `${key}:${qi}`) h = Math.imul(h ^ ch.charCodeAt(0), 16777619)
  const order = Array.from({ length: n }, (_, i) => i)
  for (let i = n - 1; i > 0; i--) {
    h = Math.imul(h ^ (h >>> 15), 2246822519) >>> 0
    const j = h % (i + 1)
    ;[order[i], order[j]] = [order[j], order[i]]
  }
  return order
}

/** A help-center link as the training site must write it: on the public site,
 *  in the reader's language when that page has a version in it. */
export const helpHref = (path: string, lang: string) => siteHref(localizeHref(path, lang as 'es' | 'en' | 'pt'))

function Options({ quizKey, qi, q, picked, onPick, srRight, srWrong }: {
  quizKey: QuizKey; qi: number; q: QuizQuestion; picked: number | null; onPick: (option: number) => void
  srRight: string; srWrong: string
}) {
  const order = shownOrder(quizKey, qi, q.options.length)
  const locked = picked !== null
  return (
    <ul className="qz-opts">
      {order.map((oi, pos) => {
        const right = locked && oi === 0
        const wrong = locked && oi === picked && oi !== 0
        return (
          <li key={oi}>
            <button
              type="button"
              className={`qz-opt${right ? ' is-right' : ''}${wrong ? ' is-wrong' : ''}`}
              aria-disabled={locked}
              aria-pressed={picked === oi}
              onClick={() => { if (!locked) onPick(oi) }}
            >
              <span className="qz-letter" aria-hidden>{right ? '✓' : wrong ? '✗' : String.fromCharCode(65 + pos)}</span>
              <span>{q.options[oi]}{right && <span className="sr-only"> {srRight}</span>}{wrong && <span className="sr-only"> {srWrong}</span>}</span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

export function QuizRunner({ quizKey, extra, onExit, onFinish, nextLabel, onNext, notice }: {
  quizKey: QuizKey
  /** The lesson's scenario questions, after its own. */
  extra: QuizQuestion[]
  onExit: () => void
  /** Called once, with the option picked per question (0 = right). */
  onFinish: (picks: number[]) => void
  nextLabel?: string
  onNext?: () => void
  /** Shown under the result, e.g. that saving to the account failed. */
  notice?: string
}) {
  const { Q, lang } = useSiteCopy()
  const T = Q.ui
  const M = Q.modules[quizKey]
  const questions = [...M.questions, ...extra]
  const total = questions.length
  const [qi, setQi] = useState(0)
  const [picks, setPicks] = useState<(number | null)[]>(() => questions.map(() => null))
  const [done, setDone] = useState(false)
  const headRef = useRef<HTMLHeadingElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => { panelRef.current?.scrollIntoView({ block: 'start' }) }, [])
  useEffect(() => { headRef.current?.focus({ preventScroll: true }) }, [qi, done])

  const q = questions[qi]
  const picked = picks[qi]
  const score = picks.filter(p => p === 0).length
  const need = neededToPass(total)

  const advance = () => {
    if (qi < total - 1) { setQi(qi + 1); return }
    onFinish(picks.map(p => p ?? 1))
    setDone(true)
  }
  const restart = () => { setPicks(questions.map(() => null)); setQi(0); setDone(false) }

  if (done) {
    const missed = questions.map((qq, i) => ({ qq, i })).filter(({ i }) => picks[i] !== 0)
    return (
      <div className="qz-panel" ref={panelRef}>
        <div className="qz-top">
          <button type="button" className="qz-back" onClick={onExit}>← {T.allTests}</button>
          <span className="qz-count">{M.label}</span>
        </div>
        <h2 className="qz-q" tabIndex={-1} ref={headRef}>{T.scoreTitle}</h2>
        <p className="qz-score">{fill(T.score, { n: score, total })}</p>
        <p className="qz-score-line">{score >= need ? T.passed : fill(T.review, { need })}</p>
        {notice && <p className="ln-error" role="alert">{notice}</p>}
        {missed.length > 0 && (
          <>
            <h3 className="qz-verdict">{T.missedTitle}</h3>
            <ul className="qz-missed">
              {missed.map(({ qq, i }) => (
                <li key={i}>
                  <b>{qq.q}</b>
                  <p className="qz-ans">{T.correctWas} {qq.options[0]}</p>
                  <p>{qq.why}</p>
                  {qq.more && <a href={helpHref(qq.more, lang)} className="qz-more" target="_blank" rel="noopener">{T.readMore} ↗</a>}
                </li>
              ))}
            </ul>
          </>
        )}
        <div className="qz-actions">
          {onNext && nextLabel && <button type="button" className="btn-primary" onClick={onNext}>{nextLabel} →</button>}
          <button type="button" className="btn-ghost" onClick={restart}>{T.retry}</button>
        </div>
      </div>
    )
  }

  return (
    <div className="qz-panel" ref={panelRef}>
      <div className="qz-top">
        <button type="button" className="qz-back" onClick={onExit}>← {T.allTests}</button>
        <span className="qz-count">{M.label} · {fill(T.questionOf, { n: qi + 1, total })}</span>
      </div>
      <div className="qz-bar" aria-hidden><span style={{ width: `${((qi + (picked === null ? 0 : 1)) / total) * 100}%` }} /></div>
      <h2 className="qz-q" tabIndex={-1} ref={headRef}>{q.q}</h2>
      <Options quizKey={quizKey} qi={qi} q={q} picked={picked} srRight={T.srRight} srWrong={T.srWrong}
        onPick={o => setPicks(prev => prev.map((p, i) => (i === qi ? o : p)))} />
      <div aria-live="polite">
        {picked !== null && (
          <div className="qz-feedback">
            <p className={`qz-verdict ${picked === 0 ? 'is-right' : 'is-wrong'}`}>
              {picked === 0 ? T.correct : T.wrong}
            </p>
            <p className="qz-why">{q.why}</p>
            {q.more && <a href={helpHref(q.more, lang)} className="qz-more" target="_blank" rel="noopener">{T.readMore} ↗</a>}
          </div>
        )}
      </div>
      {picked === null
        ? <p className="qz-hint">{T.chooseHint}</p>
        : (
          <div className="qz-actions">
            <button type="button" className="btn-primary" onClick={advance}>
              {qi < total - 1 ? `${T.next} →` : T.finish}
            </button>
          </div>
        )}
    </div>
  )
}
