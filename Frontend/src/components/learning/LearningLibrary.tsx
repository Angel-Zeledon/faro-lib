'use client'
// Two reference views of the training site: the use cases of every lesson in
// one gallery, and the glossary. Both open in place from the home (#cases,
// #glossary), like a lesson does.
import { useEffect, useMemo, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { loadDepth, loadGlossary } from '@/i18n/learning'
import { EXTRAS } from '@/i18n/learning/extras'
import type { LessonCase } from '@/i18n/learning/types'
import { QUIZ, QUIZ_ORDER, type QuizKey } from '@/i18n/learningQuiz'
import { CaseCard } from '@/components/learning/LessonDepthView'

export const LIBRARY_CSS = `
.ll-filter { display: flex; gap: 8px; flex-wrap: wrap; margin: 0 0 20px; }
.ll-filter button { all: unset; cursor: pointer; border: 1px solid var(--lp-border-strong); border-radius: 999px; padding: 6px 13px; font-size: 13.5px; font-weight: 600; color: var(--lp-body); }
.ll-filter button[aria-pressed="true"] { border-color: var(--lp-accent); background: var(--lp-accent-bg); color: var(--lp-accent); }
.ll-filter button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.ll-search { font: inherit; font-size: 15px; width: 100%; max-width: 420px; color: var(--lp-text); background: var(--lp-bg2); border: 1px solid var(--lp-border-strong); border-radius: 10px; padding: 10px 12px; margin: 0 0 18px; }
.ll-search:focus { outline: 2px solid var(--lp-accent); outline-offset: 1px; }
.ll-terms { margin: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 32px; }
.ll-terms div { border-bottom: 1px solid var(--lp-border); padding: 12px 0; }
.ll-terms dt { font-weight: 700; color: var(--lp-text); font-size: 15.5px; }
.ll-terms dd { margin: 4px 0 0; color: var(--lp-body); font-size: 15px; line-height: 1.6; }
@media (max-width: 760px) { .ll-terms { grid-template-columns: minmax(0, 1fr); } }
`

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()

function Failed({ onRetry }: { onRetry: () => void }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  return (
    <div role="alert">
      <p className="ln-error">{E.loadFailed}</p>
      <button type="button" className="btn-ghost" onClick={onRetry}>{E.retry}</button>
    </div>
  )
}

export function CasesView({ onOpenLesson }: { onOpenLesson: (k: QuizKey) => void }) {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const [all, setAll] = useState<{ key: QuizKey; c: LessonCase }[] | null | 'failed'>(null)
  const [only, setOnly] = useState<QuizKey | null>(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setAll(null)
    Promise.all(QUIZ_ORDER.map(k => loadDepth(lang, k).then(d => d.cases.map(c => ({ key: k, c })))))
      .then(lists => { if (alive) setAll(lists.flat()) })
      .catch(() => { if (alive) setAll('failed') })
    return () => { alive = false }
  }, [lang, tick])
  return (
    <section aria-labelledby="cases-title">
      <h1 className="ln-h1" id="cases-title" style={{ marginTop: 18 }}>{E.casesPageTitle}</h1>
      <p className="ln-lead">{E.casesPageLead}</p>
      {all === null && <p className="ln-p" aria-live="polite">{E.loadingLesson}</p>}
      {all === 'failed' && <Failed onRetry={() => setTick(n => n + 1)} />}
      {Array.isArray(all) && (
        <>
          <div className="ll-filter">
            <button type="button" aria-pressed={only === null} onClick={() => setOnly(null)}>{E.casesAll}</button>
            {QUIZ_ORDER.map(k => (
              <button key={k} type="button" aria-pressed={only === k} onClick={() => setOnly(k)}>{QUIZ[lang].modules[k].label}</button>
            ))}
          </div>
          <div className="ld">
            {all.filter(x => only === null || x.key === only).map(x => (
              <CaseCard key={`${x.key}:${x.c.title}`} c={x.c} footer={
                <p><button type="button" className="qz-back" onClick={() => onOpenLesson(x.key)}>
                  {E.openLesson}: {QUIZ[lang].modules[x.key].label} →
                </button></p>
              } />
            ))}
          </div>
        </>
      )}
    </section>
  )
}

export function GlossaryView() {
  const { lang } = useLanguage()
  const E = EXTRAS[lang]
  const [terms, setTerms] = useState<{ term: string; def: string }[] | null | 'failed'>(null)
  const [q, setQ] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let alive = true
    setTerms(null)
    loadGlossary(lang)
      .then(g => { if (alive) setTerms(g) })
      .catch(() => { if (alive) setTerms('failed') })
    return () => { alive = false }
  }, [lang, tick])
  const shown = useMemo(() => {
    if (!Array.isArray(terms)) return []
    const needle = fold(q.trim())
    return needle ? terms.filter(x => fold(`${x.term} ${x.def}`).includes(needle)) : terms
  }, [terms, q])
  return (
    <section aria-labelledby="glossary-title">
      <h1 className="ln-h1" id="glossary-title" style={{ marginTop: 18 }}>{E.glossaryTitle}</h1>
      <p className="ln-lead">{E.glossaryLead}</p>
      {terms === null && <p className="ln-p" aria-live="polite">{E.loadingLesson}</p>}
      {terms === 'failed' && <Failed onRetry={() => setTick(n => n + 1)} />}
      {Array.isArray(terms) && (
        <>
          <input className="ll-search" type="search" value={q} onChange={e => setQ(e.target.value)}
            placeholder={E.glossarySearch} aria-label={E.glossarySearch} />
          {shown.length === 0
            ? <p className="ln-p" role="status">{E.glossaryEmpty}</p>
            : <dl className="ll-terms">{shown.map(x => <div key={x.term}><dt>{x.term}</dt><dd>{x.def}</dd></div>)}</dl>}
        </>
      )}
    </section>
  )
}
