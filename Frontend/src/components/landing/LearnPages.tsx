'use client'
// "Aprende" (/aprende, /en/learn, /pt/aprenda): the index and one page per
// chapter. Copy in i18n/landingLearn.ts, simulators in LearnSims.tsx. Same
// shell, stylesheet and section layout as the guides (GuidePages.tsx).
import Link from '@/components/landing/SiteLink'
import { Fragment } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { LEARN, type LearnCallout, type LearnKey } from '@/i18n/landingLearn'
import { Section, H2, Check } from '@/components/landing/primitives'
import { ContentShell } from '@/components/landing/ContentPages'
import { CONTENT_PATHS, LEARN_HUB_PATH, LEARN_ORDER, LEARN_PATHS } from '@/components/landing/contentPaths'
import { LearnSim } from '@/components/landing/LearnSims'
import { LEARN_CHART_CSS } from '@/components/landing/learnChart'
import { appHref } from '@/lib/siteUrls'

const LEARN_CSS = LEARN_CHART_CSS + `
.ln-hub { list-style: none; margin: 8px 0 0; padding: 0; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; counter-reset: ln; }
.ln-hub a { display: flex; flex-direction: column; height: 100%; text-decoration: none; }
.ln-num { font-size: 12.5px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); margin-bottom: 8px; }
.ln-meta { margin-top: auto; padding-top: 14px; font-size: 13px; color: var(--lp-muted); }
.ln-box { max-width: 68ch; border: 1px solid var(--lp-border); border-radius: 14px; padding: 18px 22px; margin: 0 0 18px; }
.ln-box h3 { font-family: var(--font-brand), system-ui, sans-serif; font-size: 16px; font-weight: 600; color: var(--lp-text); margin: 0 0 10px; }
.ln-box p { font-size: 15px; color: var(--lp-body); line-height: 1.7; margin: 0; }
.ln-pager { display: flex; justify-content: space-between; gap: 14px; flex-wrap: wrap; margin-top: 34px; }
.ln-pager a { display: flex; flex-direction: column; gap: 4px; text-decoration: none; border: 1px solid var(--lp-border); border-radius: 12px; padding: 12px 16px; min-width: 220px; }
.ln-pager a span { font-size: 12.5px; color: var(--lp-muted); }
.ln-pager a b { font-size: 15px; color: var(--lp-text); }
.ln-pager .is-next { margin-left: auto; text-align: right; }
@media (max-width: 760px) { .ln-hub { grid-template-columns: minmax(0, 1fr); } .ln-pager a { min-width: 0; flex: 1 1 100%; } }
`

// `[text](/path)` becomes a link and `**text**` bold; everything else stays text.
function RichText({ text }: { text: string }) {
  const out: React.ReactNode[] = []
  const re = /\[([^\]]+)\]\((\/[^)\s]*)\)|\*\*([^*]+)\*\*/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(text)) !== null) {
    if (m.index > last) out.push(text.slice(last, m.index))
    out.push(m[1]
      ? <Link key={m.index} href={m[2]} style={{ color: 'var(--lp-accent)', fontWeight: 600 }}>{m[1]}</Link>
      : <strong key={m.index} style={{ color: 'var(--lp-text)' }}>{m[3]}</strong>)
    last = m.index + m[0].length
  }
  if (last < text.length) out.push(text.slice(last))
  return <>{out.map((n, i) => <Fragment key={i}>{n}</Fragment>)}</>
}

function Callout({ c }: { c: LearnCallout }) {
  return (
    <aside className={`gd-callout is-${c.kind}`} aria-label={c.label}>
      <p className="gd-callout-label" aria-hidden>{c.label}</p>
      <ul className="gd-callout-lines">
        {c.lines.map(line => <li key={line}>{line}</li>)}
      </ul>
    </aside>
  )
}

function Styles() {
  return <style dangerouslySetInnerHTML={{ __html: LEARN_CSS }} />
}

export function LearnHubPage() {
  const { lang } = useLanguage()
  const T = LEARN[lang]
  const H = T.hub
  return (
    <ContentShell
      title={H.title}
      intro={H.intro}
      crumbs={[{ label: H.label }]}
      related={[{ href: CONTENT_PATHS.method, label: T.ui.ctaMethod, desc: T.ui.ctaLead }]}
    >
      <Styles />
      <Section>
        <H2>{H.chaptersTitle}</H2>
        <ol className="ln-hub">
          {LEARN_ORDER.map((k, i) => {
            const C = T.chapters[k]
            return (
              <li key={k} data-reveal>
                <Link href={LEARN_PATHS[k]} className="lp-card">
                  <div className="ln-num">{H.chapterWord} {i + 1}</div>
                  <div className="lp-card-title">{C.label}</div>
                  <div className="lp-card-body">{C.summary}</div>
                  <div className="ln-meta">{C.minutes} {H.minutesWord}{C.sim ? ` · ${T.ui.simBadge}` : ''}</div>
                </Link>
              </li>
            )
          })}
        </ol>
      </Section>
      <Section alt>
        <div className="gd-grid">
          <div className="gd-head"><H2>{H.howTitle}</H2></div>
          <div className="gd-body">
            <ul className="cp-list">
              {H.how.map(item => <li key={item}><Check /><span>{item}</span></li>)}
            </ul>
          </div>
        </div>
      </Section>
      <Section>
        <div className="gd-grid">
          <div className="gd-head"><H2>{H.honestyTitle}</H2></div>
          <div className="gd-body">
            {H.honesty.map(p => <p key={p} className="cp-prose">{p}</p>)}
            <div className="cp-cta">
              <Link href={LEARN_PATHS[LEARN_ORDER[0]]} className="btn-primary">{H.chapterWord} 1 →</Link>
              <Link href={appHref('/prueba')} className="btn-ghost">{T.ui.ctaTrial}</Link>
            </div>
          </div>
        </div>
      </Section>
    </ContentShell>
  )
}

export function LearnChapterPage({ chapter }: { chapter: LearnKey }) {
  const { lang } = useLanguage()
  const T = LEARN[lang]
  const C = T.chapters[chapter]
  const at = LEARN_ORDER.indexOf(chapter)
  const prev = at > 0 ? LEARN_ORDER[at - 1] : null
  const next = at < LEARN_ORDER.length - 1 ? LEARN_ORDER[at + 1] : null
  const related = [
    ...(next ? [{ href: LEARN_PATHS[next], label: T.chapters[next].label, desc: T.chapters[next].summary }] : []),
    { href: LEARN_HUB_PATH, label: T.hub.label, desc: T.hub.metaDesc },
    { href: CONTENT_PATHS.method, label: T.ui.ctaMethod, desc: T.ui.ctaLead },
  ]
  return (
    <ContentShell
      title={C.title}
      intro={C.intro}
      crumbs={[{ label: T.hub.label, href: LEARN_HUB_PATH }, { label: C.label }]}
      related={related}
    >
      <Styles />
      {C.sections.map((s, i) => (
        <Section key={s.h} alt={i % 2 === 1} className="gd-sec">
          <div className="gd-grid">
            <div className="gd-head"><H2>{s.h}</H2></div>
            <div className="gd-body">
              {(() => {
                const boxes = C.callouts.filter(c => c.section === i)
                const out: React.ReactNode[] = []
                const simHere = (after: number) =>
                  C.sim && C.sim.section === i && C.sim.after === after
                    ? <LearnSim key={`sim${after}`} sim={C.sim.key} /> : null
                s.p.forEach((p, pi) => {
                  boxes.filter(c => c.after === pi).forEach(c => out.push(<Callout key={c.label + pi} c={c} />))
                  out.push(simHere(pi))
                  out.push(<p key={p} className="cp-prose"><RichText text={p} /></p>)
                })
                if (s.list) {
                  out.push(
                    <ul key="list" className="cp-list">
                      {s.list.map(item => <li key={item}><Check /><span><RichText text={item} /></span></li>)}
                    </ul>,
                  )
                }
                boxes.filter(c => c.after >= s.p.length).forEach(c => out.push(<Callout key={c.label + 'end'} c={c} />))
                if (C.sim && C.sim.section === i && C.sim.after >= s.p.length) out.push(<LearnSim key="simend" sim={C.sim.key} />)
                return out
              })()}
            </div>
          </div>
        </Section>
      ))}

      <Section alt={C.sections.length % 2 === 1}>
        <div className="gd-grid">
          <div className="gd-head"><H2>{T.ui.takeawaysTitle}</H2></div>
          <div className="gd-body">
            <ul className="cp-list">
              {C.takeaways.map(t => <li key={t}><Check /><span>{t}</span></li>)}
            </ul>
            <div className="ln-box" style={{ marginTop: 22 }}>
              <h3>{T.ui.inAppTitle}</h3>
              <p>{C.inApp}</p>
            </div>
            <nav className="ln-pager" aria-label={T.hub.label}>
              {prev
                ? <Link href={LEARN_PATHS[prev]}><span>← {T.ui.prev}</span><b>{T.chapters[prev].label}</b></Link>
                : <Link href={LEARN_HUB_PATH}><span>← {T.ui.backToHub}</span><b>{T.hub.label}</b></Link>}
              {next
                ? <Link href={LEARN_PATHS[next]} className="is-next"><span>{T.ui.next} →</span><b>{T.chapters[next].label}</b></Link>
                : <Link href={appHref('/prueba')} className="is-next"><span>{T.ui.ctaLead}</span><b>{T.ui.ctaTrial} →</b></Link>}
            </nav>
          </div>
        </div>
      </Section>
    </ContentShell>
  )
}
