'use client'
// The hands-on pieces of a lesson: annotated screenshots, walkthroughs where the
// reader clicks on the screenshot, ordering / matching / sorting exercises and
// the question of each unit. Data in i18n/learning/labs.
import { useEffect, useMemo, useRef, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import type { Lab, Rect, Shot, Tri } from '@/i18n/learning/labs'
import { LAB, SIMS } from '@/i18n/learning/simsCopy'
import { RichText, fill } from '@/components/learning/LearningShell'
import { shownOrder } from '@/components/learning/QuizRunner'
import { LessonSim } from '@/components/learning/LearningSims'

export function useTri() {
  const { lang } = useLanguage()
  const i = lang === 'en' ? 1 : lang === 'pt' ? 2 : 0
  return (x: Tri) => x[i]
}

export const LABS_CSS = `
.lb { margin: 22px 0 26px; max-width: 860px; }
.lb-title { font-family: var(--font-brand), system-ui, sans-serif; font-size: 17px; font-weight: 600; color: var(--lp-text); margin: 0 0 4px; }
.lb-hint { font-size: 14px; color: var(--lp-muted); margin: 0 0 10px; }
.lb-frame { position: relative; border: 1px solid var(--lp-border); border-radius: 12px; overflow: hidden; background: var(--lp-bg2); line-height: 0; }
.lb-frame img { width: 100%; height: auto; display: block; }
.lb-frame.is-click { cursor: crosshair; }
.lb-cap { font-size: 13.5px; color: var(--lp-muted); margin: 8px 0 0; line-height: 1.55; }
.lb-zoom { all: unset; position: absolute; right: 10px; bottom: 10px; cursor: pointer; background: var(--lp-bg); color: var(--lp-text); border: 1px solid var(--lp-border-strong); border-radius: 8px; padding: 5px 10px; font-size: 12.5px; font-weight: 600; line-height: 1.3; opacity: 0.92; }
.lb-zoom:focus-visible { outline: 2px solid var(--lp-accent); }
.lb-dialog { width: min(1400px, 96vw); max-height: 94vh; border: 1px solid var(--lp-border); border-radius: 14px; padding: 14px; background: var(--lp-bg); color: var(--lp-text); }
.lb-dialog::backdrop { background: rgba(0, 0, 0, 0.6); }
.lb-dialog img { width: 100%; height: auto; display: block; border-radius: 8px; }
.lb-dialog form { display: flex; justify-content: flex-end; margin: 0 0 10px; }
.lb-pin { all: unset; position: absolute; width: 28px; height: 28px; margin: -14px 0 0 -14px; border-radius: 50%; background: var(--lp-accent); color: #fff; font-size: 14px; font-weight: 700; line-height: 28px; text-align: center; cursor: pointer; box-shadow: 0 0 0 3px rgba(255, 255, 255, 0.85), 0 2px 8px rgba(0, 0, 0, 0.35); }
.lb-pin[aria-pressed="true"] { background: #C2410C; }
.lb-pin:focus-visible { outline: 3px solid var(--lp-text); outline-offset: 3px; }
.lb-box { position: absolute; outline: 3px solid #C2410C; outline-offset: 3px; border-radius: 6px; box-shadow: 0 0 0 9999px rgba(8, 30, 34, 0.38); pointer-events: none; }
.lb-box.is-good { outline-color: #2F855A; box-shadow: 0 0 0 9999px rgba(8, 30, 34, 0.25); }
.lb-points { list-style: none; margin: 12px 0 0; padding: 0; display: grid; gap: 6px; }
.lb-points button { all: unset; cursor: pointer; display: flex; gap: 10px; align-items: flex-start; padding: 8px 12px; border: 1px solid var(--lp-border); border-radius: 10px; font-size: 14.5px; line-height: 1.55; color: var(--lp-body); box-sizing: border-box; width: 100%; }
.lb-points button[aria-expanded="true"] { border-color: var(--lp-accent); background: var(--lp-accent-bg); }
.lb-points button:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.lb-points i { flex: none; width: 22px; height: 22px; border-radius: 50%; background: var(--lp-accent); color: #fff; font-style: normal; font-size: 12.5px; font-weight: 700; text-align: center; line-height: 22px; }
.lb-points b { color: var(--lp-text); }
.lb-points span span { display: block; }
.lb-card { border: 1px solid var(--lp-border); border-radius: 16px; background: var(--lp-bg); padding: 20px 22px; }
.lb-badge { display: inline-block; font-size: 11.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); margin: 0 0 6px; }
.lb-ask { font-size: 16px; font-weight: 600; color: var(--lp-text); margin: 0 0 10px; line-height: 1.5; }
.lb-steps { height: 5px; border-radius: 5px; background: var(--lp-bg2); overflow: hidden; margin: 0 0 12px; }
.lb-steps span { display: block; height: 100%; background: var(--lp-accent); transition: width 0.3s; }
.lb-row { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; margin-top: 12px; }
.lb-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.lb-item { display: flex; gap: 10px; align-items: center; border: 1px solid var(--lp-border); border-radius: 10px; padding: 9px 12px; font-size: 15px; line-height: 1.5; color: var(--lp-body); }
.lb-item > span { flex: 1; }
.lb-item.is-bad { border-color: #C2410C; }
.lb-item.is-good { border-color: #2F855A; }
.lb-mini { all: unset; cursor: pointer; width: 30px; height: 30px; border: 1px solid var(--lp-border-strong); border-radius: 8px; text-align: center; line-height: 30px; font-size: 14px; color: var(--lp-text); }
.lb-mini:hover { border-color: var(--lp-accent); color: var(--lp-accent); }
.lb-mini:focus-visible { outline: 2px solid var(--lp-accent); }
.lb-mini:disabled { opacity: 0.35; cursor: default; }
.lb-two { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.lb-opt { all: unset; box-sizing: border-box; width: 100%; cursor: pointer; border: 1px solid var(--lp-border); border-radius: 10px; padding: 9px 12px; font-size: 14.5px; line-height: 1.5; color: var(--lp-body); }
.lb-opt:hover { border-color: var(--lp-accent); }
.lb-opt:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.lb-opt[aria-pressed="true"] { border-color: var(--lp-accent); background: var(--lp-accent-bg); }
.lb-opt.is-good { border-color: #2F855A; opacity: 0.75; cursor: default; }
.lb-item select { font: inherit; font-size: 14px; color: var(--lp-text); background: var(--lp-bg2); border: 1px solid var(--lp-border-strong); border-radius: 9px; padding: 6px 9px; max-width: 46%; }
.lb-item small { display: block; font-size: 13.5px; color: var(--lp-muted); margin-top: 3px; }
.lb-q { font-size: 16px; font-weight: 600; color: var(--lp-text); margin: 0 0 10px; line-height: 1.5; }
/* The unit's text styles (.ld p, .ld ol) must not reach inside a lab. */
.ld ol.lb-list, .ld ul.lb-list, .ld ul.lb-points { list-style: none; padding: 0; margin: 0; }
.ld ul.lb-points { margin-top: 12px; }
.ld p.lb-title { font-size: 17px; line-height: 1.4; margin: 0 0 4px; color: var(--lp-text); }
.ld p.lb-hint { font-size: 14.5px; line-height: 1.6; margin: 0 0 10px; color: var(--lp-muted); }
.ld p.lb-cap { font-size: 13.5px; line-height: 1.55; margin: 8px 0 0; color: var(--lp-muted); }
.ld p.lb-ask, .ld p.lb-q { font-size: 16px; line-height: 1.5; margin: 0 0 10px; color: var(--lp-text); }
.ld p.sm-msg { font-size: 14.5px; line-height: 1.6; margin: 12px 0 0; }
.ld p.sm-signal { font-size: 18px; margin: 0; color: var(--lp-text); }
.ld p.ln-sim-lead { font-size: 14.5px; line-height: 1.6; margin: 0 0 14px; }
.ld p.ln-sim-note { font-size: 13px; line-height: 1.6; margin: 14px 0 0; color: var(--lp-muted); }
.ld .ln-sim h3.ln-sim-title { margin: 0; font-size: 17px; }
.ld ol.sm-log { list-style: none; padding: 0; }
.ld .sm-tries ul { list-style: disc; }
.ld .ln-sim { margin-top: 10px; }
@media (max-width: 640px) { .lb-card { padding: 15px 14px; } .lb-two { grid-template-columns: minmax(0, 1fr); } .lb-pin { width: 24px; height: 24px; line-height: 24px; margin: -12px 0 0 -12px; font-size: 12.5px; } }
`

const pos = (r: Rect) => ({ left: `${r[0]}%`, top: `${r[1]}%`, width: `${r[2]}%`, height: `${r[3]}%` })
/** The pin sits on the control's corner, so it does not cover what it points at. */
const corner = (r: Rect) => ({ left: `${Math.max(1.6, r[0])}%`, top: `${Math.max(2.4, r[1])}%` })

/** A fixed shuffle that is never the original order (for two items or more). */
function shuffled(key: string, n: number): number[] {
  const o = shownOrder(key, 0, n)
  return n > 1 && o.every((v, i) => v === i) ? [...o.slice(1), o[0]] : o
}

function Picture({ shot, children, onClick, className = '' }: {
  shot: Shot; children?: React.ReactNode; onClick?: (e: React.MouseEvent<HTMLDivElement>) => void; className?: string
}) {
  const tr = useTri()
  const ref = useRef<HTMLDialogElement>(null)
  return (
    <>
      <div className={`lb-frame ${className}`} onClick={onClick}>
        {/* Static screenshots with known sizes: next/image adds nothing here. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={shot.src} alt={shot.alt} width={shot.width} height={shot.height} loading="lazy" decoding="async" />
        {children}
        {!onClick && <button type="button" className="lb-zoom" onClick={() => ref.current?.showModal()}>{tr(LAB.zoom)}</button>}
      </div>
      {shot.foreign && <p className="lb-cap">{tr(LAB.spanishShot)}</p>}
      {!onClick && (
        <dialog className="lb-dialog" ref={ref} aria-label={shot.alt} onClick={e => { if (e.target === ref.current) ref.current?.close() }}>
          <form method="dialog"><button type="submit" className="btn-ghost">{tr(LAB.close)}</button></form>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={shot.src} alt={shot.alt} width={shot.width} height={shot.height} loading="lazy" />
        </dialog>
      )}
    </>
  )
}

function Tour({ lab }: { lab: Extract<Lab, { t: 'tour' }> }) {
  const tr = useTri()
  const [at, setAt] = useState<number | null>(null)
  return (
    <div className="lb">
      <p className="lb-title">{lab.title}</p>
      <p className="lb-hint">{tr(LAB.tourHint)}</p>
      <Picture shot={lab.shot}>
        {at !== null && <div className="lb-box" style={pos(lab.points[at].rect)} />}
        {lab.points.map((p, i) => (
          <button key={i} type="button" className="lb-pin" style={corner(p.rect)} aria-pressed={at === i} aria-label={`${i + 1}. ${p.label.replace(/\*\*/g, '')}`}
            onClick={() => setAt(at === i ? null : i)}>{i + 1}</button>
        ))}
      </Picture>
      <ul className="lb-points">
        {lab.points.map((p, i) => (
          <li key={i}>
            <button type="button" aria-expanded={at === i} onClick={() => setAt(at === i ? null : i)}>
              <i>{i + 1}</i>
              <span><b><RichText text={p.label} /></b>{at === i && <span><RichText text={p.text} /></span>}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Guide({ lab }: { lab: Extract<Lab, { t: 'guide' }> }) {
  const tr = useTri()
  const [step, setStep] = useState(-1)
  const [found, setFound] = useState(false)
  const [misses, setMisses] = useState(0)
  const [shown, setShown] = useState(false)
  const headRef = useRef<HTMLParagraphElement>(null)
  useEffect(() => { if (step >= 0) headRef.current?.focus({ preventScroll: true }) }, [step])
  const total = lab.steps.length
  const goTo = (n: number) => { setStep(n); setFound(false); setMisses(0); setShown(false) }
  if (step < 0 || step >= total) {
    const over = step >= total
    return (
      <div className="lb lb-card">
        <span className="lb-badge">{tr(LAB.guideBadge)}</span>
        <p className="lb-title">{lab.title}</p>
        <p className="lb-hint">{over ? <><b>{tr(LAB.guideDone)}. </b><RichText text={lab.outcome} /></> : <RichText text={lab.goal} />}</p>
        <button type="button" className={over ? 'btn-ghost' : 'btn-primary'} onClick={() => goTo(0)}>{tr(over ? LAB.again : LAB.guideStart)}</button>
      </div>
    )
  }
  const s = lab.steps[step]
  const onClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (found) return
    const box = e.currentTarget.getBoundingClientRect()
    const x = ((e.clientX - box.left) / box.width) * 100
    const y = ((e.clientY - box.top) / box.height) * 100
    const [rx, ry, rw, rh] = s.rect
    // A finger is wider than a cursor: one percent of slack around the control.
    if (x >= rx - 1 && x <= rx + rw + 1 && y >= ry - 1 && y <= ry + rh + 1) setFound(true)
    else setMisses(m => m + 1)
  }
  return (
    <div className="lb lb-card">
      <span className="lb-badge">{tr(LAB.guideBadge)} · {fill(tr(LAB.stepOf), { n: step + 1, total })}</span>
      <div className="lb-steps" aria-hidden><span style={{ width: `${((step + (found ? 1 : 0)) / total) * 100}%` }} /></div>
      <p className="lb-ask" tabIndex={-1} ref={headRef} style={{ outline: 'none' }}><RichText text={s.ask} /></p>
      {!found && <p className="lb-hint">{tr(LAB.guideClick)}</p>}
      <Picture shot={s.shot} onClick={onClick} className={found ? '' : 'is-click'}>
        {(found || shown) && <div className={`lb-box${found ? ' is-good' : ''}`} style={pos(s.rect)} />}
      </Picture>
      <div aria-live="polite">
        {found && <p className="sm-msg is-good"><b>{tr(LAB.well)} </b><RichText text={s.done} /></p>}
        {!found && misses > 0 && <p className="sm-msg is-bad">{tr(LAB.miss)} {misses >= 2 && <RichText text={s.hint} />}</p>}
      </div>
      <div className="lb-row">
        {found
          ? <button type="button" className="btn-primary" onClick={() => goTo(step + 1)}>{tr(LAB.continueStep)} →</button>
          // Also the way through for a keyboard or a screen reader.
          : shown
            ? <button type="button" className="btn-ghost" onClick={() => setFound(true)}>{tr(LAB.continueStep)} →</button>
            : <button type="button" className="btn-ghost" onClick={() => setShown(true)}>{tr(LAB.showMe)}</button>}
      </div>
    </div>
  )
}

function Order({ lab }: { lab: Extract<Lab, { t: 'order' }> }) {
  const tr = useTri()
  const n = lab.items.length
  const [order, setOrder] = useState(() => shuffled(lab.items[0], n))
  const [checked, setChecked] = useState(false)
  const swap = (i: number, j: number) => {
    setChecked(false)
    setOrder(o => { const c = [...o]; [c[i], c[j]] = [c[j], c[i]]; return c })
  }
  const good = order.filter((v, i) => v === i).length
  return (
    <div className="lb lb-card">
      <span className="lb-badge">{tr(LAB.exercise)}</span>
      <p className="lb-title">{lab.title}</p>
      <p className="lb-hint"><RichText text={lab.prompt} /></p>
      <ol className="lb-list">
        {order.map((v, i) => (
          <li key={v} className={`lb-item${checked ? (v === i ? ' is-good' : ' is-bad') : ''}`}>
            <b>{i + 1}</b>
            <span><RichText text={lab.items[v]} /></span>
            <button type="button" className="lb-mini" disabled={i === 0} aria-label={tr(LAB.up)} onClick={() => swap(i, i - 1)}>↑</button>
            <button type="button" className="lb-mini" disabled={i === n - 1} aria-label={tr(LAB.down)} onClick={() => swap(i, i + 1)}>↓</button>
          </li>
        ))}
      </ol>
      <div className="lb-row"><button type="button" className="btn-primary" onClick={() => setChecked(true)}>{tr(LAB.check)}</button></div>
      <div aria-live="polite">
        {checked && (good === n
          ? <p className="sm-msg is-good"><b>{tr(LAB.right)} </b><RichText text={lab.why} /></p>
          : <p className="sm-msg is-bad">{fill(tr(LAB.orderWrong), { n: `${good}/${n}` })}</p>)}
      </div>
    </div>
  )
}

function Match({ lab }: { lab: Extract<Lab, { t: 'match' }> }) {
  const tr = useTri()
  const right = useMemo(() => shuffled(lab.pairs[0][1], lab.pairs.length), [lab])
  const [left, setLeft] = useState<number | null>(null)
  const [done, setDone] = useState<number[]>([])
  const [wrong, setWrong] = useState(false)
  const pick = (i: number) => {
    if (left === null || done.includes(i)) return
    if (i === left) { setDone(d => [...d, i]); setWrong(false); setLeft(null) } else setWrong(true)
  }
  return (
    <div className="lb lb-card">
      <span className="lb-badge">{tr(LAB.exercise)}</span>
      <p className="lb-title">{lab.title}</p>
      <p className="lb-hint"><RichText text={lab.prompt} /> {tr(LAB.matchHint)}</p>
      <div className="lb-two">
        <div className="lb-list">
          {lab.pairs.map(([a], i) => (
            <button key={i} type="button" className={`lb-opt${done.includes(i) ? ' is-good' : ''}`} aria-pressed={left === i}
              disabled={done.includes(i)} onClick={() => { setLeft(i); setWrong(false) }}><RichText text={a} /></button>
          ))}
        </div>
        <div className="lb-list">
          {right.map(i => (
            <button key={i} type="button" className={`lb-opt${done.includes(i) ? ' is-good' : ''}`}
              disabled={done.includes(i) || left === null} onClick={() => pick(i)}><RichText text={lab.pairs[i][1]} /></button>
          ))}
        </div>
      </div>
      <div aria-live="polite">
        {wrong && <p className="sm-msg is-bad">{tr(LAB.matchWrong)}</p>}
        {done.length === lab.pairs.length && <p className="sm-msg is-good"><b>{tr(LAB.right)} </b><RichText text={lab.why} /></p>}
      </div>
    </div>
  )
}

function Sort({ lab }: { lab: Extract<Lab, { t: 'sort' }> }) {
  const tr = useTri()
  const order = useMemo(() => shuffled(lab.items[0].text, lab.items.length), [lab])
  const [put, setPut] = useState<Record<number, number>>({})
  return (
    <div className="lb lb-card">
      <span className="lb-badge">{tr(LAB.exercise)}</span>
      <p className="lb-title">{lab.title}</p>
      <p className="lb-hint"><RichText text={lab.prompt} /> {tr(LAB.sortHint)}</p>
      <ul className="lb-list">
        {order.map(i => {
          const x = lab.items[i]
          const v = put[i]
          const ok = v === x.bucket
          return (
            <li key={i} className={`lb-item${v === undefined ? '' : ok ? ' is-good' : ' is-bad'}`}>
              <span><RichText text={x.text} />{v !== undefined && ok && <small><RichText text={x.why} /></small>}
                {v !== undefined && !ok && <small>{tr(LAB.tryAgain)}</small>}</span>
              <select value={v ?? -1} aria-label={x.text.replace(/\*\*/g, '')} onChange={e => setPut(p => ({ ...p, [i]: Number(e.target.value) }))}>
                <option value={-1} disabled>…</option>
                {lab.buckets.map((b, j) => <option key={b} value={j}>{b.replace(/\*\*/g, '')}</option>)}
              </select>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function Check({ lab }: { lab: Extract<Lab, { t: 'check' }> }) {
  const tr = useTri()
  const { q, options, why } = lab.question
  const order = useMemo(() => shownOrder(q, 1, options.length), [q, options.length])
  const [picked, setPicked] = useState<number | null>(null)
  return (
    <div className="lb lb-card">
      <span className="lb-badge">{tr(LAB.checkTitle)}</span>
      <p className="lb-q"><RichText text={q} /></p>
      <div className="lb-list" role="group">
        {order.map((oi, p) => (
          <button key={oi} type="button" aria-pressed={picked === oi}
            className={`qz-opt${picked === oi ? (oi === 0 ? ' is-right' : ' is-wrong') : ''}`}
            onClick={() => setPicked(oi)}>
            <span className="qz-letter" aria-hidden>{picked === oi ? (oi === 0 ? '✓' : '✗') : String.fromCharCode(65 + p)}</span>
            <span><RichText text={options[oi]} /></span>
          </button>
        ))}
      </div>
      <div aria-live="polite">
        {picked !== null && (picked === 0
          ? <p className="sm-msg is-good"><b>{tr(LAB.right)} </b><RichText text={why} /></p>
          : <p className="sm-msg is-bad">{tr(LAB.tryAgain)}</p>)}
      </div>
    </div>
  )
}

export function LabView({ lab }: { lab: Lab }) {
  const tr = useTri()
  switch (lab.t) {
    case 'tour': return <Tour lab={lab} />
    case 'shot': return <div className="lb"><Picture shot={lab.shot} /><p className="lb-cap"><RichText text={lab.caption} /></p></div>
    case 'guide': return <Guide lab={lab} />
    case 'order': return <Order lab={lab} />
    case 'match': return <Match lab={lab} />
    case 'sort': return <Sort lab={lab} />
    case 'check': return <Check lab={lab} />
    case 'sim': return (
      <div className="lb">
        <p className="lb-hint" style={{ fontSize: 15, color: 'var(--lp-body)' }}><RichText text={lab.intro} /></p>
        <LessonSim sim={lab.sim} />
        <div className="sm-tries"><b>{tr(SIMS.tryThis)}</b><ul>{lab.tries.map(x => <li key={x}><RichText text={x} /></li>)}</ul></div>
      </div>
    )
  }
}
