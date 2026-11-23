'use client'
// The training site's home: the lessons with their practice tests, the role
// paths, the use cases, the glossary and the way to the certification exam.
// A lesson opens in place (#<key>), and so do #cases and #glossary.
//
// Practice is saved where the visitor can be recognised: to their StockAI
// account when signed in (the administrator sees it), otherwise only as a best
// score in this browser (localStorage, every access guarded).
import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { QUIZ_ORDER, type QuizKey } from '@/i18n/learningQuiz'
import { EXTRAS } from '@/i18n/learning/extras'
import { DEPTH_QUESTIONS } from '@/i18n/learning/types'
import { getLearningMe, recordLearningAttempt, type LearningMe } from '@/lib/api'
import {
  LEARN_EXAM, LEARN_TEAM, LearningShell, RichText, fill, useAccount, useSiteCopy,
} from '@/components/learning/LearningShell'
import { DEPTH_CSS, LessonDepthView, useDepth } from '@/components/learning/LessonDepthView'
import { CasesView, GlossaryView, LIBRARY_CSS } from '@/components/learning/LearningLibrary'
import { QUIZ_CSS, QuizRunner, helpHref, neededToPass } from '@/components/learning/QuizRunner'

// v2: the tests grew, so a best score of the shorter ones does not compare.
const BEST_KEY = 'stockai.learnQuiz.v2'
type Best = Partial<Record<QuizKey, number>>
type Library = 'cases' | 'glossary'

function readBest(): Best {
  try {
    const parsed = JSON.parse(window.localStorage.getItem(BEST_KEY) || '{}')
    return parsed && typeof parsed === 'object' ? parsed as Best : {}
  } catch { return {} }
}
function writeBest(best: Best) {
  try { window.localStorage.setItem(BEST_KEY, JSON.stringify(best)) } catch { /* memory only */ }
}
const isQuizKey = (s: string): s is QuizKey => (QUIZ_ORDER as string[]).includes(s)

const HOME_CSS = `
.lh-hero { padding: 18px 0 30px; }
.lh-grid { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.lh-grid button.lp-card { appearance: none; font: inherit; color: inherit; text-align: left; cursor: pointer; display: flex; flex-direction: column; width: 100%; height: 100%; }
.lh-num { font-size: 12.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); margin-bottom: 8px; }
.lh-meta { margin-top: auto; padding-top: 14px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; font-size: 13px; color: var(--lp-muted); }
.lh-sec { margin-top: 44px; }
.lh-two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.lh-lesson ul { margin: 0 0 18px; padding-left: 20px; display: grid; gap: 8px; color: var(--lp-body); font-size: 15.5px; line-height: 1.65; max-width: 72ch; }
.lh-guides { display: flex; gap: 8px 16px; flex-wrap: wrap; margin: 0 0 22px; font-size: 14px; }
.lh-guides a { color: var(--lp-accent); font-weight: 600; }
.lh-path { font-family: var(--font-brand), system-ui, sans-serif; font-size: 17px; color: var(--lp-text); margin: 0 0 4px; }
.lh-steps { margin: 0; padding-left: 20px; display: grid; gap: 5px; font-size: 14.5px; color: var(--lp-muted); }
.lh-note { font-size: 13.5px; color: var(--lp-muted); margin: 14px 0 0; }
@media (max-width: 760px) { .lh-grid, .lh-two { grid-template-columns: minmax(0, 1fr); } }
`

export function LearningHome() {
  const { Q, S, lang } = useSiteCopy()
  const { ready, user } = useAccount()
  const [open, setOpen] = useState<QuizKey | null>(null)
  const [library, setLibrary] = useState<Library | null>(null)
  const [practising, setPractising] = useState(false)
  const [run, setRun] = useState(0)
  const [best, setBest] = useState<Best>({})
  const [me, setMe] = useState<LearningMe | null>(null)
  const [saveFailed, setSaveFailed] = useState(false)
  const { depth, reload } = useDepth(open)
  const E = EXTRAS[lang]

  const loadMe = useCallback(() => {
    getLearningMe().then(setMe).catch(() => setMe(null))
  }, [])

  useEffect(() => {
    setBest(readBest())
    const fromHash = () => {
      const h = window.location.hash.slice(1)
      setOpen(isQuizKey(h) ? h : null)
      setLibrary(h === 'cases' || h === 'glossary' ? h : null)
      setPractising(false)
    }
    fromHash()
    window.addEventListener('hashchange', fromHash)
    return () => window.removeEventListener('hashchange', fromHash)
  }, [])
  useEffect(() => { if (ready && user) loadMe() }, [ready, user, loadMe])

  const go = (k: QuizKey | null, practice = false) => {
    setOpen(k)
    setLibrary(null)
    setPractising(practice)
    setRun(r => r + 1)
    window.history.replaceState(null, '', `${window.location.pathname}${k ? `#${k}` : ''}`)
    if (!practice) window.scrollTo({ top: 0 })
  }

  const openLibrary = (which: Library) => {
    setOpen(null)
    setPractising(false)
    setLibrary(which)
    window.history.replaceState(null, '', `${window.location.pathname}#${which}`)
    window.scrollTo({ top: 0 })
  }

  const totalOf = (k: QuizKey) => Q.modules[k].questions.length + DEPTH_QUESTIONS

  const finish = (k: QuizKey, picks: number[]) => {
    const score = picks.filter(p => p === 0).length
    setBest(prev => {
      if ((prev[k] ?? -1) >= score) return prev
      const next = { ...prev, [k]: score }
      writeBest(next)
      return next
    })
    if (user) {
      recordLearningAttempt(k, picks, lang)
        .then(() => { setSaveFailed(false); loadMe() })
        .catch(() => setSaveFailed(true))   // the browser copy above stands, and the page says so
    }
  }

  const passed = (k: QuizKey) => {
    const b = best[k]
    const local = b !== undefined && b >= neededToPass(totalOf(k))
    return Boolean(me?.modules[k]?.passed_at) || local
  }
  const forRole = (k: QuizKey) => Boolean(me?.track.includes(k))
  const at = open ? QUIZ_ORDER.indexOf(open) : -1
  const nextKey = at >= 0 && at < QUIZ_ORDER.length - 1 ? QUIZ_ORDER[at + 1] : null
  const examVars = { size: 30, minutes: 60, needed: 24, hours: 24 }

  return (
    <LearningShell active="home">
      <style dangerouslySetInnerHTML={{ __html: QUIZ_CSS + HOME_CSS + DEPTH_CSS + LIBRARY_CSS }} />
      {library ? (
        <>
          <button type="button" className="qz-back" onClick={() => go(null)}>← {S.backToLessons}</button>
          {library === 'cases' ? <CasesView onOpenLesson={k => go(k)} /> : <GlossaryView />}
        </>
      ) : open ? (
        <section aria-labelledby="lesson-title">
          {practising && depth && depth !== 'failed' ? (
            <QuizRunner
              key={`${open}:${run}`}
              quizKey={open}
              extra={depth.questions}
              onExit={() => go(open)}
              onFinish={picks => finish(open, picks)}
              notice={saveFailed ? S.saveFailed : undefined}
              nextLabel={nextKey ? `${S.lessonWord} ${at + 2}: ${Q.modules[nextKey].label}` : S.heroExam}
              onNext={nextKey ? () => go(nextKey) : () => window.location.assign(LEARN_EXAM)}
            />
          ) : (
            <div className="lh-lesson">
              <button type="button" className="qz-back" onClick={() => go(null)}>← {S.backToLessons}</button>
              <p className="lh-num" style={{ marginTop: 18 }}>{S.lessonWord} {at + 1}</p>
              <h1 className="ln-h1" id="lesson-title">{Q.modules[open].label}</h1>
              <p className="ln-lead">{Q.modules[open].summary}</p>
              <h2 className="ln-h2">{E.essentials}</h2>
              <ul>{Q.modules[open].lesson.map(line => <li key={line}><RichText text={line} /></li>)}</ul>
              {depth === null && <p className="lh-note" aria-live="polite">{E.loadingLesson}</p>}
              {depth === 'failed' && (
                <div role="alert">
                  <p className="ln-error">{E.loadFailed}</p>
                  <button type="button" className="btn-ghost" onClick={reload}>{E.retry}</button>
                </div>
              )}
              {depth && depth !== 'failed' && <LessonDepthView lessonKey={open} depth={depth} />}
              <h2 className="ln-h2" id="ld-practice" style={{ marginTop: 38 }}>{E.practiceTitle}</h2>
              <p className="ln-p">{fill(E.practiceLead, { n: totalOf(open) })}</p>
              <button type="button" className="btn-primary" disabled={!depth || depth === 'failed'} onClick={() => go(open, true)}>{S.startPractice} →</button>
              <p className="lh-note">{user ? S.savedAccount : S.savedBrowser}</p>
              <h2 className="ln-h2" style={{ marginTop: 38 }}>{S.guidesTitle}</h2>
              <div className="lh-guides">
                {Q.modules[open].guides.map(g => (
                  <a key={g.href} href={helpHref(g.href, lang)} target="_blank" rel="noopener">{g.label} ↗</a>
                ))}
              </div>
            </div>
          )}
        </section>
      ) : (
        <>
          <section className="lh-hero">
            <h1 className="ln-h1">{S.heroTitle}</h1>
            <p className="ln-lead">{S.heroLead}</p>
            <div className="ln-row">
              <button type="button" className="btn-primary" onClick={() => go(QUIZ_ORDER[0])}>{S.heroStudy} →</button>
              <Link href={LEARN_EXAM} className="btn-ghost">{S.heroExam}</Link>
              <button type="button" className="btn-ghost" onClick={() => openLibrary('cases')}>{E.navCases}</button>
              <button type="button" className="btn-ghost" onClick={() => openLibrary('glossary')}>{E.navGlossary}</button>
            </div>
          </section>

          <section className="lh-sec" aria-labelledby="paths" style={{ marginTop: 8 }}>
            <h2 className="ln-h2" id="paths">{E.pathsTitle}</h2>
            <p className="ln-p" style={{ maxWidth: '72ch' }}>{E.pathsLead}</p>
            <ul className="lh-grid">
              {E.paths.map(p => (
                <li key={p.role} className="ln-card">
                  <h3 className="lh-path">{p.role}</h3>
                  <p className="ln-p">{p.who}</p>
                  <ol className="lh-steps">
                    {p.keys.map(k => (
                      <li key={k}><button type="button" className="qz-back" onClick={() => go(k)}>{Q.modules[k].label}</button>{passed(k) ? ' ✓' : ''}</li>
                    ))}
                  </ol>
                </li>
              ))}
            </ul>
          </section>

          <section className="lh-sec" aria-labelledby="lessons">
            <h2 className="ln-h2" id="lessons">{S.lessonsTitle}</h2>
            <p className="ln-p" style={{ maxWidth: '72ch' }}>{S.lessonsLead}</p>
            <ol className="lh-grid">
              {QUIZ_ORDER.map((k, i) => {
                const M = Q.modules[k]
                return (
                  <li key={k}>
                    <button type="button" className="lp-card" onClick={() => go(k)}>
                      <span className="lh-num">{S.lessonWord} {i + 1}</span>
                      <span className="lp-card-title">{M.label}</span>
                      <span className="lp-card-body">{M.summary}</span>
                      <span className="lh-meta">
                        <span>{totalOf(k)} {Q.ui.questionsWord}</span>
                        {forRole(k) && <span className="ln-badge">{S.forYourRole}</span>}
                        {passed(k) && <span className="ln-badge is-pass">{S.passedBadge}</span>}
                        {!me && best[k] !== undefined && <span>{fill(Q.ui.best, { n: best[k]!, total: totalOf(k) })}</span>}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ol>
          </section>

          <section className="lh-sec lh-two">
            <div className="ln-card">
              <h2 className="ln-h2">{S.certTitleHome}</h2>
              <ul className="ln-list">{S.certPoints.map(p => <li key={p}>{fill(p, examVars)}</li>)}</ul>
              <Link href={LEARN_EXAM} className="btn-primary">{S.heroExam} →</Link>
            </div>
            <div className="ln-card">
              <h2 className="ln-h2">{S.companiesTitle}</h2>
              <p className="ln-p">{S.companiesLead}</p>
              {user?.role === 'admin' && <Link href={LEARN_TEAM} className="btn-ghost">{S.navTeam} →</Link>}
            </div>
          </section>
        </>
      )}
    </LearningShell>
  )
}
