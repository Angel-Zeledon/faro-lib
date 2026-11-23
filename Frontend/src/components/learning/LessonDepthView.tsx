'use client'
// The long form of a lesson: what it teaches, the explanation, worked examples,
// use cases, common mistakes, exercises and frequent questions. The content is
// its own chunk per lesson and language (i18n/learning), so the page asks for it
// when the lesson opens and says so when it cannot be fetched.
import { useCallback, useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { loadDepth } from '@/i18n/learning'
import { EXTRAS } from '@/i18n/learning/extras'
import type { LessonDepth } from '@/i18n/learning/types'
import type { QuizKey } from '@/i18n/learningQuiz'
import { RichText, fill } from '@/components/learning/LearningShell'

export const DEPTH_CSS = `
.ld { max-width: 780px; }
.ld-meta { font-size: 13.5px; color: var(--lp-muted); margin: 0 0 18px; }
.ld-toc { border: 1px solid var(--lp-border); border-radius: 14px; background: var(--lp-bg2); padding: 14px 18px; margin: 0 0 26px; }
.ld-toc b { display: block; font-size: 13.5px; color: var(--lp-text); margin-bottom: 6px; }
.ld-toc ul { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 14px; }
.ld-toc a { color: var(--lp-accent); font-weight: 600; text-decoration: none; }
.ld-toc a:hover { text-decoration: underline; }
.ld h2.ln-h2 { margin: 38px 0 12px; scroll-margin-top: 92px; }
.ld h3 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 18px; line-height: 1.35; color: var(--lp-text); margin: 26px 0 8px; }
.ld p { font-size: 15.5px; line-height: 1.7; color: var(--lp-body); margin: 0 0 12px; }
.ld ol, .ld ul.ld-list { margin: 0 0 14px; padding-left: 22px; display: grid; gap: 7px; color: var(--lp-body); font-size: 15.5px; line-height: 1.6; }
.ld-note { border-left: 3px solid var(--lp-accent); background: var(--lp-accent-bg); border-radius: 0 10px 10px 0; padding: 10px 14px; margin: 0 0 14px; font-size: 14.5px; line-height: 1.6; color: var(--lp-body); }
.ld-note.is-warn { border-left-color: var(--lp-red); background: var(--lp-bg2); }
.ld-note b { color: var(--lp-text); }
.ld-box { border: 1px solid var(--lp-border); border-radius: 14px; background: var(--lp-bg); padding: 18px 20px 10px; margin: 0 0 16px; }
.ld-box h3 { margin: 0 0 8px; }
.ld-kicker { font-size: 12px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); margin: 0 0 4px !important; }
.ld-sub { font-size: 13.5px; font-weight: 700; color: var(--lp-text); margin: 12px 0 6px !important; }
.ld-result { border-top: 1px solid var(--lp-border); padding-top: 10px; margin-top: 10px !important; }
.ld-scroll { overflow-x: auto; margin: 0 0 14px; }
.ld table { border-collapse: collapse; width: 100%; font-size: 14px; font-variant-numeric: tabular-nums; }
.ld th, .ld td { border-bottom: 1px solid var(--lp-border); padding: 7px 10px; text-align: left; color: var(--lp-body); white-space: nowrap; }
.ld th { color: var(--lp-text); font-size: 13px; }
.ld-mist { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 10px; }
.ld-mist li { border: 1px solid var(--lp-border); border-radius: 12px; padding: 12px 16px; font-size: 15px; line-height: 1.6; color: var(--lp-body); }
.ld-mist span { display: block; }
.ld-mist b { color: var(--lp-text); }
.ld-try { list-style: none; margin: 0 0 14px; padding: 0; display: grid; gap: 10px; }
.ld-try label { display: flex; gap: 12px; align-items: flex-start; cursor: pointer; border: 1px solid var(--lp-border); border-radius: 12px; padding: 12px 16px; font-size: 15px; line-height: 1.6; color: var(--lp-body); }
.ld-try input { width: 18px; height: 18px; margin-top: 3px; flex: none; accent-color: var(--lp-accent); }
.ld-try small { display: block; font-size: 13.5px; color: var(--lp-muted); margin-top: 4px; }
.ld-faq details { border-bottom: 1px solid var(--lp-border); padding: 12px 0; }
.ld-faq summary { cursor: pointer; font-size: 15.5px; font-weight: 600; color: var(--lp-text); line-height: 1.5; }
.ld-faq p { margin: 8px 0 2px; }
@media (max-width: 760px) { .ld h3 { font-size: 17px; } .ld p, .ld ol, .ld ul.ld-list { font-size: 15px; } .ld-box { padding: 14px 15px 6px; } }
`

const TRY_KEY = 'stockai.learnTry.v1'
type Ticks = Record<string, boolean>
const readTicks = (): Ticks => {
  try {
    const v = JSON.parse(window.localStorage.getItem(TRY_KEY) || '{}')
    return v && typeof v === 'object' ? v as Ticks : {}
  } catch { return {} }
}

/** The lesson's long form, `null` while loading, `'failed'` when it could not be fetched. */
export function useDepth(key: QuizKey | null): { depth: LessonDepth | null | 'failed'; reload: () => void } {
  const { lang } = useLanguage()
  const [depth, setDepth] = useState<LessonDepth | null | 'failed'>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setDepth(null)
    if (key) {
      loadDepth(lang, key)
        .then(d => { if (alive) setDepth(d) })
        .catch(() => { if (alive) setDepth('failed') })
    }
    return () => { alive = false }
  }, [key, lang, tick])
  return { depth, reload: useCallback(() => setTick(n => n + 1), []) }
}

function Table({ head, rows }: { head: string[]; rows: string[][] }) {
  return (
    <div className="ld-scroll" tabIndex={0}>
      <table>
        <thead><tr>{head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}><RichText text={c} /></td>)}</tr>)}</tbody>
      </table>
    </div>
  )
}

export function LessonDepthView({ lessonKey, depth }: { lessonKey: QuizKey; depth: LessonDepth }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const [ticks, setTicks] = useState<Ticks>({})
  useEffect(() => { setTicks(readTicks()) }, [])
  const toggle = (id: string) => setTicks(prev => {
    const next = { ...prev, [id]: !prev[id] }
    try { window.localStorage.setItem(TRY_KEY, JSON.stringify(next)) } catch { /* this visit only */ }
    return next
  })
  // The address bar's hash names the open lesson: an anchor inside it scrolls
  // without touching the hash.
  const jump = (id: string) => (e: React.MouseEvent) => {
    e.preventDefault()
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }
  const toc: [string, string][] = [
    ['ld-sections', E.sectionsTitle], ['ld-examples', E.examplesTitle], ['ld-cases', E.casesTitle],
    ['ld-mistakes', E.mistakesTitle], ['ld-try', E.tryTitle], ['ld-faq', E.faqTitle], ['ld-practice', E.practiceTitle],
  ]
  return (
    <div className="ld">
      <p className="ld-meta">{fill(E.readTime, { n: depth.minutes })}</p>
      <nav className="ld-toc" aria-label={E.tocTitle}>
        <b>{E.tocTitle}</b>
        <ul>{toc.map(([id, label]) => <li key={id}><a href={`#${id}`} onClick={jump(id)}>{label}</a></li>)}</ul>
      </nav>

      <h2 className="ln-h2">{E.goalsTitle}</h2>
      <ul className="ld-list">{depth.goals.map(g => <li key={g}><RichText text={g} /></li>)}</ul>

      <h2 className="ln-h2" id="ld-sections">{E.sectionsTitle}</h2>
      {depth.sections.map(s => (
        <section key={s.title}>
          <h3>{s.title}</h3>
          {s.body.map(p => <p key={p}><RichText text={p} /></p>)}
          {s.steps && <ol>{s.steps.map(x => <li key={x}><RichText text={x} /></li>)}</ol>}
          {s.tip && <p className="ld-note"><b>{E.tip}: </b><RichText text={s.tip} /></p>}
          {s.warn && <p className="ld-note is-warn"><b>{E.warn}: </b><RichText text={s.warn} /></p>}
        </section>
      ))}

      <h2 className="ln-h2" id="ld-examples">{E.examplesTitle}</h2>
      {depth.examples.map((x, i) => (
        <article className="ld-box" key={x.title}>
          <p className="ld-kicker">{fill(E.exampleWord, { n: i + 1 })}</p>
          <h3>{x.title}</h3>
          <p><RichText text={x.situation} /></p>
          {x.table && <Table head={x.table.head} rows={x.table.rows} />}
          <ol>{x.steps.map(st => <li key={st}><RichText text={st} /></li>)}</ol>
          <p className="ld-result"><b>{E.exampleResult}: </b><RichText text={x.result} /></p>
        </article>
      ))}

      <h2 className="ln-h2" id="ld-cases">{E.casesTitle}</h2>
      {depth.cases.map(c => <CaseCard key={c.title} c={c} />)}

      <h2 className="ln-h2" id="ld-mistakes">{E.mistakesTitle}</h2>
      <ul className="ld-mist">
        {depth.mistakes.map(m => (
          <li key={m.wrong}>
            <span><b>{E.mistakeWrong}: </b><RichText text={m.wrong} /></span>
            <span><b>{E.mistakeInstead}: </b><RichText text={m.instead} /></span>
          </li>
        ))}
      </ul>

      <h2 className="ln-h2" id="ld-try">{E.tryTitle}</h2>
      <p>{E.tryLead}</p>
      <ul className="ld-try">
        {depth.tryIt.map((x, i) => {
          const id = `${lessonKey}:${i}`
          return (
            <li key={id}>
              <label>
                <input type="checkbox" checked={Boolean(ticks[id])} onChange={() => toggle(id)} />
                <span><RichText text={x.task} /><small>{E.tryCheck} <RichText text={x.check} /></small></span>
              </label>
            </li>
          )
        })}
      </ul>

      <h2 className="ln-h2" id="ld-faq">{E.faqTitle}</h2>
      <div className="ld-faq">
        {depth.faq.map(f => (
          <details key={f.q}><summary>{f.q}</summary><p><RichText text={f.a} /></p></details>
        ))}
      </div>
    </div>
  )
}

export function CaseCard({ c, footer }: { c: LessonDepth['cases'][number]; footer?: React.ReactNode }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  return (
    <article className="ld-box">
      <p className="ld-kicker">{c.business}</p>
      <h3>{c.title}</h3>
      <p><RichText text={c.situation} /></p>
      <p className="ld-sub">{E.caseDo}</p>
      <ol>{c.steps.map(s => <li key={s}><RichText text={s} /></li>)}</ol>
      <p className="ld-result"><b>{E.caseOutcome}: </b><RichText text={c.outcome} /></p>
      {footer}
    </article>
  )
}
