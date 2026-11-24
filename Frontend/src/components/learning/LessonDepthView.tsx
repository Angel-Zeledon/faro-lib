'use client'
// Pieces of a lesson shared by its units and by the use-case gallery: the text
// styles, the case card and the list of exercises.
import { useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { EXTRAS } from '@/i18n/learning/extras'
import type { LessonDepth } from '@/i18n/learning/types'
import type { QuizKey } from '@/i18n/learningQuiz'
import { RichText } from '@/components/learning/LearningShell'

export const DEPTH_CSS = `
.ld { max-width: 780px; }
.ld h2.ln-h2 { margin: 38px 0 12px; scroll-margin-top: 92px; }
.ld h3 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 18px; line-height: 1.35; color: var(--lp-text); margin: 26px 0 8px; }
.ld p { font-size: 15.5px; line-height: 1.7; color: var(--lp-body); margin: 0 0 12px; }
.ld ol, .ld ul.ld-list { margin: 0 0 14px; padding-left: 22px; display: grid; gap: 7px; color: var(--lp-body); font-size: 15.5px; line-height: 1.6; }
.ld ol { list-style: decimal; }
.ld ul.ld-list { list-style: disc; }
.ld li::marker { color: var(--lp-accent); font-weight: 600; }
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

export function TryList({ lessonKey, items }: { lessonKey: QuizKey; items: LessonDepth['tryIt'] }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const [ticks, setTicks] = useState<Ticks>({})
  useEffect(() => { setTicks(readTicks()) }, [])
  const toggle = (id: string) => setTicks(prev => {
    const next = { ...prev, [id]: !prev[id] }
    try { window.localStorage.setItem(TRY_KEY, JSON.stringify(next)) } catch { /* this visit only */ }
    return next
  })
  return (
    <>
      <p>{E.tryLead}</p>
      <ul className="ld-try">
        {items.map((x, i) => {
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
    </>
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
