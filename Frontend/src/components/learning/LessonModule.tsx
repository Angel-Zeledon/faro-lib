'use client'
// A lesson as a module of short units, one page each: an index on the left with
// what is done, the unit in the middle, previous / next at the bottom. The
// module page (unit 0) lists the units. Progress is kept in this browser.
import { useEffect, useMemo, useState } from 'react'
import {
  Award, BookOpen, Briefcase, CheckCircle2, Circle, ClipboardCheck, FlaskConical, HelpCircle, ListChecks, PlayCircle, Sigma, Wrench,
} from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { loadDepth } from '@/i18n/learning'
import { loadLabs, type Lab, type LessonLabs } from '@/i18n/learning/labs'
import { DIAGRAMS, MODULE_SCREEN, OPEN_APP, TRY_DEMO } from '@/i18n/learning/diagrams'
import { EXTRAS } from '@/i18n/learning/extras'
import { LAB } from '@/i18n/learning/simsCopy'
import type { LessonDepth } from '@/i18n/learning/types'
import { QUIZ_ORDER, type QuizKey } from '@/i18n/learningQuiz'
import { RichText, fill, useSiteCopy } from '@/components/learning/LearningShell'
import { LabView, useTri } from '@/components/learning/LearningLabs'
import { CaseCard, TryList } from '@/components/learning/LessonDepthView'
import { DiagramView } from '@/components/learning/LearningDiagrams'
import { helpHref, neededToPass } from '@/components/learning/QuizRunner'
import { appHref } from '@/lib/siteUrls'

export const MODULE_CSS = `
.lm { display: grid; grid-template-columns: 270px minmax(0, 1fr); gap: 36px; align-items: start; }
.lm-side { position: sticky; top: 78px; max-height: calc(100vh - 96px); overflow-y: auto; border: 1px solid var(--lp-border); border-radius: 14px; background: var(--lp-bg); }
.lm-side-head { padding: 16px 16px 12px; border-bottom: 1px solid var(--lp-border); }
.lm-side-head b { display: block; font-size: 15px; line-height: 1.35; color: var(--lp-text); }
.lm-side-head small { font-size: 12.5px; color: var(--lp-muted); }
.lm-bar { height: 6px; border-radius: 6px; background: var(--lp-border); overflow: hidden; margin: 9px 0 5px; }
.lm-bar span { display: block; height: 100%; background: var(--lp-green); transition: width 0.3s; }
.lm-list { list-style: none; margin: 0; padding: 6px; display: grid; gap: 2px; }
.lm-list button { all: unset; box-sizing: border-box; width: 100%; cursor: pointer; display: flex; gap: 9px; align-items: flex-start; padding: 8px 10px; border-radius: 9px; font-size: 13.8px; line-height: 1.4; color: var(--lp-body); }
.lm-list button:hover { background: var(--lp-bg2); }
.lm-list button[aria-current="page"] { background: var(--lp-accent-bg); color: var(--lp-accent); font-weight: 600; }
.lm-list button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: -2px; }
.lm-list svg { flex: none; margin-top: 2px; }
.lm-list .is-done svg { color: var(--lp-green); }
.lm-crumb { font-size: 13px; color: var(--lp-muted); margin: 0 0 12px; display: flex; flex-wrap: wrap; gap: 6px; }
.lm-crumb button { all: unset; cursor: pointer; color: var(--lp-accent); font-weight: 600; }
.lm-crumb button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.lm-meta { display: flex; gap: 12px; flex-wrap: wrap; align-items: center; font-size: 13.5px; color: var(--lp-muted); margin: 0 0 18px; }
.lm-meta .ln-badge { display: inline-flex; gap: 5px; align-items: center; }
.lm-goals { border: 1px solid var(--lp-border); border-radius: 14px; background: var(--lp-bg2); padding: 15px 20px; margin: 0 0 22px; }
.lm-goals b { display: block; font-size: 12.5px; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-muted); margin-bottom: 8px; }
.lm-goals ul { margin: 0 !important; }
.lm-open { display: flex; gap: 10px; flex-wrap: wrap; margin: 0 0 22px; }
.lm-open a { font-size: 14px; padding: 9px 15px; }
.lm-card { all: unset; box-sizing: border-box; cursor: pointer; flex: 1 1 240px; max-width: 48%; border: 1px solid var(--lp-border); border-radius: 12px; padding: 13px 16px; color: var(--lp-text); font-size: 15px; font-weight: 600; line-height: 1.4; }
.lm-card small { display: block; font-size: 12.5px; font-weight: 500; color: var(--lp-muted); margin-bottom: 2px; }
.lm-card:hover { border-color: var(--lp-accent); }
.lm-card:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.lm-card.is-next { text-align: right; margin-left: auto; background: var(--lp-accent-bg); border-color: var(--lp-accent-bd); }
.lm-nav { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; border-top: 1px solid var(--lp-border); margin-top: 36px; padding-top: 18px; }
.lh-lesson ul { list-style: disc; }
.lm-unitlist { list-style: none; margin: 0 0 22px; padding: 0; border: 1px solid var(--lp-border); border-radius: 14px; overflow: hidden; }
.lm-unitlist li + li { border-top: 1px solid var(--lp-border); }
.lm-unitlist button { all: unset; box-sizing: border-box; width: 100%; cursor: pointer; display: flex; gap: 14px; align-items: center; padding: 13px 18px; color: var(--lp-text); font-size: 15px; }
.lm-unitlist button:hover { background: var(--lp-bg2); }
.lm-unitlist button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: -2px; }
.lm-unitlist svg { flex: none; color: var(--lp-accent); }
.lm-unitlist span { flex: 1; }
.lm-unitlist small { color: var(--lp-muted); font-size: 13px; }
.lm-unitlist .is-done { color: var(--lp-green); }
.lm-reveal { animation: lm-in 0.25s ease-out; }
@keyframes lm-in { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: none; } }
.lm-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin: 0 0 16px; }
.lm-flip { border: 1px solid var(--lp-border); border-radius: 12px; padding: 13px 16px; margin: 0 0 10px; font-size: 15px; line-height: 1.6; color: var(--lp-body); }
.lm-flip b { color: var(--lp-text); }
.lm-award { display: flex; gap: 16px; align-items: center; border: 1px solid var(--lp-green-bd); background: var(--lp-green-bg); border-radius: 14px; padding: 18px 20px; margin: 0 0 22px; color: var(--lp-text); }
.lm-award svg { color: var(--lp-green); flex: none; }
.lm-mobile { display: none; }
@media (max-width: 900px) {
  .lm { grid-template-columns: minmax(0, 1fr); gap: 18px; }
  .lm-side { display: none; }
  .lm-card { max-width: none; flex-basis: 100%; }
  .lm-mobile { display: block; border: 1px solid var(--lp-border); border-radius: 12px; }
  .lm-mobile summary { cursor: pointer; padding: 12px 16px; font-size: 14.5px; font-weight: 600; color: var(--lp-text); }
}
@media (prefers-reduced-motion: reduce) { .lm-reveal { animation: none; } }
`

const UNITS_KEY = 'stockai.learnUnits.v1'
export type Done = Partial<Record<QuizKey, number[]>>
export function readDone(): Done {
  try {
    const v = JSON.parse(window.localStorage.getItem(UNITS_KEY) || '{}')
    return v && typeof v === 'object' ? v as Done : {}
  } catch { return {} }
}
function writeDone(d: Done) {
  try { window.localStorage.setItem(UNITS_KEY, JSON.stringify(d)) } catch { /* this visit only */ }
}

type Content = { depth: LessonDepth; labs: LessonLabs }
/** The lesson's content in the reader's language; `'failed'` when it could not be fetched. */
export function useContent(key: QuizKey | null): { content: Content | null | 'failed'; reload: () => void } {
  const { lang } = useLanguage()
  const [content, setContent] = useState<Content | null | 'failed'>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setContent(null)
    if (key) {
      Promise.all([loadDepth(lang, key), loadLabs(lang, key)])
        .then(([depth, labs]) => { if (alive) setContent({ depth, labs }) })
        .catch(() => { if (alive) setContent('failed') })
    }
    return () => { alive = false }
  }, [key, lang, tick])
  return { content, reload: () => setTick(n => n + 1) }
}

type Kind = 'intro' | 'read' | 'practice' | 'examples' | 'cases' | 'mistakes' | 'try' | 'test' | 'summary'
const ICON: Record<Kind, typeof BookOpen> = {
  intro: PlayCircle, read: BookOpen, practice: FlaskConical, examples: Sigma, cases: Briefcase,
  mistakes: HelpCircle, try: Wrench, test: ClipboardCheck, summary: Award,
}
interface Unit { kind: Kind; title: string; minutes: number; section?: number }

const words = (s: string) => s.split(/\s+/).length
const readMinutes = (texts: string[], labs: Lab[]) =>
  Math.max(2, Math.round(texts.reduce((a, t) => a + words(t), 0) / 180) + labs.filter(l => l.t !== 'shot').length)

function Labs({ labs }: { labs: Lab[] }) {
  return <>{labs.map((l, i) => <LabView key={i} lab={l} />)}</>
}

function Example({ x, n }: { x: LessonDepth['examples'][number]; n: number }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const tr = useTri()
  const [shown, setShown] = useState(0)
  const all = shown > x.steps.length
  return (
    <article className="ld-box">
      <p className="ld-kicker">{fill(E.exampleWord, { n })}</p>
      <h3>{x.title}</h3>
      <p><RichText text={x.situation} /></p>
      {x.table && (
        <div className="ld-scroll" tabIndex={0}>
          <table>
            <thead><tr>{x.table.head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>{x.table.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}><RichText text={c} /></td>)}</tr>)}</tbody>
          </table>
        </div>
      )}
      {shown === 0 && <p className="lb-hint">{tr(LAB.thinkFirst)}</p>}
      <div aria-live="polite">
        {shown > 0 && <ol>{x.steps.slice(0, shown).map((s, i) => <li key={i} className="lm-reveal"><RichText text={s} /></li>)}</ol>}
        {all && <p className="ld-result lm-reveal"><b>{E.exampleResult}: </b><RichText text={x.result} /></p>}
      </div>
      {!all && (
        <p><button type="button" className="btn-ghost" onClick={() => setShown(s => s + 1)}>
          {tr(shown < x.steps.length ? LAB.showStep : LAB.showResult)}
        </button></p>
      )}
    </article>
  )
}

function Cases({ cases }: { cases: LessonDepth['cases'] }) {
  const [at, setAt] = useState(0)
  return (
    <>
      <div className="lm-tabs" role="group">
        {cases.map((c, i) => <button key={c.title} type="button" className="sm-btn" aria-pressed={at === i} onClick={() => setAt(i)}>{c.business}</button>)}
      </div>
      <div className="ld" key={at}><CaseCard c={cases[at]} /></div>
    </>
  )
}

function Mistake({ m }: { m: LessonDepth['mistakes'][number] }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const tr = useTri()
  const [open, setOpen] = useState(false)
  return (
    <div className="lm-flip">
      <p style={{ margin: 0 }}><b>{E.mistakeWrong}: </b><RichText text={m.wrong} /></p>
      {open
        ? <p className="lm-reveal" style={{ margin: '8px 0 0' }}><b>{E.mistakeInstead}: </b><RichText text={m.instead} /></p>
        : <button type="button" className="sm-btn" style={{ marginTop: 10 }} onClick={() => setOpen(true)}>{tr(LAB.flip)}</button>}
    </div>
  )
}

export function LessonModule({ lessonKey, unit, onUnit, onHome, onTest, onLesson, passed }: {
  lessonKey: QuizKey
  /** 0 = the module page; 1… = a unit. */
  unit: number
  onUnit: (n: number) => void
  onHome: () => void
  /** Opens the knowledge check with the scenario questions. */
  onTest: (depth: LessonDepth) => void
  onLesson: (k: QuizKey) => void
  passed: boolean
}) {
  const { Q, S, lang } = useSiteCopy()
  const E = EXTRAS[lang]
  const tr = useTri()
  const M = Q.modules[lessonKey]
  const { content, reload } = useContent(lessonKey)
  const [done, setDone] = useState<Done>({})
  useEffect(() => { setDone(readDone()) }, [])
  const ok = content && content !== 'failed' ? content : null

  const units: Unit[] = useMemo(() => {
    if (!ok) return []
    const { depth, labs } = ok
    const testN = M.questions.length + depth.questions.length
    return [
      { kind: 'intro', title: tr(LAB.uIntro), minutes: readMinutes(M.lesson, labs.intro) },
      ...depth.sections.map((s, i): Unit => ({
        kind: 'read', title: s.title, section: i,
        minutes: readMinutes([...s.body, ...(s.steps ?? []), s.tip ?? '', s.warn ?? ''], labs.sections[i] ?? []),
      })),
      { kind: 'practice', title: tr(LAB.uPractice), minutes: 4 + labs.practice.length * 2 },
      { kind: 'examples', title: tr(LAB.uExamples), minutes: depth.examples.length * 3 },
      { kind: 'cases', title: tr(LAB.uCases), minutes: depth.cases.length * 2 },
      { kind: 'mistakes', title: tr(LAB.uMistakes), minutes: 4 },
      { kind: 'try', title: tr(LAB.uTry), minutes: depth.tryIt.length * 3 },
      { kind: 'test', title: tr(LAB.uTest), minutes: Math.ceil(testN * 0.7) },
      { kind: 'summary', title: tr(LAB.uSummary), minutes: 2 },
    ]
  // `tr` changes with the language, and so does `ok`.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ok, M, lang])

  const mine = done[lessonKey] ?? []
  const testAt = units.findIndex(u => u.kind === 'test') + 1
  const isDone = (n: number) => mine.includes(n) || (n === testAt && passed)
  const nDone = units.filter((_, i) => isDone(i + 1)).length
  const complete = (n: number) => setDone(prev => {
    const list = prev[lessonKey] ?? []
    if (list.includes(n)) return prev
    const next = { ...prev, [lessonKey]: [...list, n] }
    writeDone(next)
    return next
  })
  const at = Math.min(Math.max(0, unit), units.length)
  const u = at > 0 ? units[at - 1] : null
  const total = units.length
  const minutes = units.reduce((a, x) => a + x.minutes, 0)

  const index = (
    <ul className="lm-list">
      {units.map((x, i) => (
        <li key={i}>
          <button type="button" className={isDone(i + 1) ? 'is-done' : ''} aria-current={at === i + 1 ? 'page' : undefined} onClick={() => onUnit(i + 1)}>
            {isDone(i + 1) ? <CheckCircle2 size={16} aria-label={tr(LAB.completed)} /> : <Circle size={16} aria-hidden />}
            <span>{x.title}</span>
          </button>
        </li>
      ))}
    </ul>
  )
  const n = QUIZ_ORDER.indexOf(lessonKey)
  const nextLesson = n < QUIZ_ORDER.length - 1 ? QUIZ_ORDER[n + 1] : null
  const progress = fill(tr(LAB.progress), { n: nDone, total })

  if (content === null) return <p className="ln-p" aria-live="polite">{E.loadingLesson}</p>
  if (!ok) {
    return (
      <div role="alert">
        <p className="ln-error">{E.loadFailed}</p>
        <button type="button" className="btn-ghost" onClick={reload}>{E.retry}</button>
      </div>
    )
  }
  const { depth, labs } = ok
  const crumb = (
    <p className="lm-crumb">
      <button type="button" onClick={onHome}>{S.navLessons}</button><span aria-hidden>/</span>
      {u ? <><button type="button" onClick={() => onUnit(0)}>{M.label}</button><span aria-hidden>/</span><span>{u.title}</span></> : <span>{M.label}</span>}
    </p>
  )

  // ── The module page ───────────────────────────────────────────────────────
  if (!u) {
    const firstOpen = units.findIndex((_, i) => !isDone(i + 1)) + 1
    return (
      <div className="lh-lesson">
        {crumb}
        <p className="lh-num">{tr(LAB.module)} {n + 1}</p>
        <h1 className="ln-h1" id="lesson-title">{M.label}</h1>
        <p className="ln-lead">{M.summary}</p>
        <div className="lm-meta">
          <span>{fill(tr(LAB.minutes), { n: minutes })}</span>
          <span>{total} {tr(LAB.units)}</span>
          <span>{progress}</span>
        </div>
        <div className="lm-bar" style={{ maxWidth: 420 }} aria-hidden><span style={{ width: `${(nDone / total) * 100}%` }} /></div>
        <p style={{ margin: '18px 0 28px' }}>
          <button type="button" className="btn-primary" onClick={() => onUnit(firstOpen || 1)}>
            {tr(nDone === 0 ? LAB.startModule : nDone === total ? LAB.reviewModule : LAB.resumeModule)} →
          </button>
        </p>
        <h2 className="ln-h2">{E.goalsTitle}</h2>
        <ul>{depth.goals.map(g => <li key={g}><RichText text={g} /></li>)}</ul>
        <h2 className="ln-h2" style={{ marginTop: 28 }}>{tr(LAB.unitsTitle)}</h2>
        <ol className="lm-unitlist">
          {units.map((x, i) => {
            const Icon = ICON[x.kind]
            return (
              <li key={i}>
                <button type="button" onClick={() => onUnit(i + 1)}>
                  <Icon size={19} aria-hidden />
                  <span>{x.title}</span>
                  {isDone(i + 1) && <CheckCircle2 size={17} className="is-done" aria-label={tr(LAB.completed)} />}
                  <small>{fill(tr(LAB.minutes), { n: x.minutes })}</small>
                </button>
              </li>
            )
          })}
        </ol>
      </div>
    )
  }

  // ── A unit ────────────────────────────────────────────────────────────────
  const sec = u.section !== undefined ? depth.sections[u.section] : null
  const body = (() => {
    switch (u.kind) {
      case 'intro':
        return (
          <>
            <p className="ln-lead">{M.summary}</p>
            <div className="lm-goals"><b>{E.goalsTitle}</b><ul className="ld-list">{depth.goals.map(g => <li key={g}><RichText text={g} /></li>)}</ul></div>
            <DiagramView d={DIAGRAMS[lessonKey].intro} />
            <h2 className="ln-h2">{E.essentials}</h2>
            <ul className="ld-list">{M.lesson.map(l => <li key={l}><RichText text={l} /></li>)}</ul>
            <Labs labs={labs.intro} />
          </>
        )
      case 'read':
        return sec && (
          <>
            {sec.body.map(p => <p key={p}><RichText text={p} /></p>)}
            {sec.steps && <ol>{sec.steps.map(x => <li key={x}><RichText text={x} /></li>)}</ol>}
            {sec.tip && <p className="ld-note"><b>{E.tip}: </b><RichText text={sec.tip} /></p>}
            {sec.warn && <p className="ld-note is-warn"><b>{E.warn}: </b><RichText text={sec.warn} /></p>}
            {u.section !== undefined && DIAGRAMS[lessonKey][u.section] && <DiagramView d={DIAGRAMS[lessonKey][u.section]!} />}
            <Labs labs={labs.sections[u.section ?? 0] ?? []} />
          </>
        )
      case 'practice': return <Labs labs={labs.practice} />
      case 'examples': return <>{depth.examples.map((x, i) => <Example key={x.title} x={x} n={i + 1} />)}</>
      case 'cases': return <Cases cases={depth.cases} />
      case 'mistakes':
        return (
          <>
            {depth.mistakes.map(m => <Mistake key={m.wrong} m={m} />)}
            <h2 className="ln-h2">{E.faqTitle}</h2>
            <div className="ld-faq">{depth.faq.map(f => <details key={f.q}><summary>{f.q}</summary><p><RichText text={f.a} /></p></details>)}</div>
          </>
        )
      case 'try': return <TryList lessonKey={lessonKey} items={depth.tryIt} />
      case 'test': {
        const total2 = M.questions.length + depth.questions.length
        return (
          <>
            <p>{fill(tr(LAB.testLead), { n: total2, need: neededToPass(total2) })}</p>
            {passed && <p className="sm-msg is-good">{S.passedBadge}</p>}
            <p style={{ marginTop: 18 }}><button type="button" className="btn-primary" onClick={() => onTest(depth)}>{tr(LAB.testStart)} →</button></p>
          </>
        )
      }
      case 'summary':
        return (
          <>
            {nDone >= total - 1 && (
              <div className="lm-award"><Award size={38} aria-hidden /><div><b>{tr(LAB.badgeEarned)}</b><div>{tr(LAB.badgeLead)}</div></div></div>
            )}
            <p>{tr(LAB.summaryLead)}</p>
            <ul className="ld-list">{M.lesson.map(l => <li key={l}><RichText text={l} /></li>)}</ul>
            <h2 className="ln-h2">{S.guidesTitle}</h2>
            <div className="lh-guides">
              {M.guides.map(g => <a key={g.href} href={helpHref(g.href, lang)} target="_blank" rel="noopener">{g.label} ↗</a>)}
            </div>
          </>
        )
    }
  })()

  return (
    <div className="lm">
      <aside className="lm-side">
        <div className="lm-side-head">
          <b>{M.label}</b>
          <div className="lm-bar" aria-hidden><span style={{ width: `${(nDone / total) * 100}%` }} /></div>
          <small>{progress}</small>
        </div>
        <nav aria-label={tr(LAB.contents)}>{index}</nav>
      </aside>
      <div>
        {crumb}
        <details className="lm-mobile"><summary>{tr(LAB.contents)} · {progress}</summary>{index}</details>
        <h1 className="ln-h1" id="lesson-title" style={{ margin: '10px 0 8px' }}>{u.title}</h1>
        <p className="lm-meta">
          <span>{fill(tr(LAB.unitOf), { n: at, total })}</span>
          <span>{fill(tr(LAB.minutes), { n: u.minutes })}</span>
          {isDone(at) && <span className="ln-badge is-pass"><ListChecks size={13} aria-hidden /> {tr(LAB.completed)}</span>}
        </p>
        {(u.kind === 'practice' || u.kind === 'try' || u.kind === 'intro') && (
          <div className="lm-open">
            <a className="btn-primary" href={appHref(MODULE_SCREEN[lessonKey])} target="_blank" rel="noopener">{tr(OPEN_APP)} ↗</a>
            <a className="btn-ghost" href={appHref('/prueba')} target="_blank" rel="noopener">{tr(TRY_DEMO)}</a>
          </div>
        )}
        <div className="ld" key={`${lessonKey}:${at}`}>{body}</div>
        <div className="lm-nav">
          <button type="button" className="lm-card" onClick={() => onUnit(at - 1)}><small>← {tr(LAB.prev)}</small>{at > 1 ? units[at - 2].title : M.label}</button>
          {at < total
            ? <button type="button" className="lm-card is-next" onClick={() => { if (u.kind !== 'test') complete(at); onUnit(at + 1) }}><small>{tr(LAB.next)} →</small>{units[at].title}</button>
            : <button type="button" className="lm-card is-next" onClick={() => { complete(at); if (nextLesson) onLesson(nextLesson); else onHome() }}>
                <small>{tr(LAB.next)} →</small>{nextLesson ? `${tr(LAB.module)} ${n + 2}: ${Q.modules[nextLesson].label}` : S.backToLessons}
              </button>}
        </div>
      </div>
    </div>
  )
}
