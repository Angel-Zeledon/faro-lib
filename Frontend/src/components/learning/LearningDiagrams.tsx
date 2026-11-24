'use client'
// Draws the "Picture it" diagrams of the lessons (i18n/learning/diagrams.ts).
// Boxes are HTML so they reflow on a phone and read in order; only the two
// charts are SVG.
import { DIAGRAM_TITLE, type Diagram, type Tone } from '@/i18n/learning/diagrams'
import { useTri } from '@/components/learning/LearningLabs'

export const DIAGRAM_CSS = `
.dg { border: 1px solid var(--lp-border); border-radius: 16px; background: var(--lp-bg2); padding: 18px 20px 16px; margin: 22px 0 26px; max-width: 860px; }
.dg-title { font-size: 12px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--lp-accent); margin: 0 0 14px; }
.dg figcaption { font-size: 14px; line-height: 1.6; color: var(--lp-muted); margin-top: 14px; text-align: center; }
.dg-box { background: var(--lp-bg); border: 1px solid var(--lp-border-strong); border-radius: 12px; padding: 11px 14px; text-align: center; color: var(--lp-text); font-size: 14.5px; font-weight: 600; line-height: 1.35; }
.dg-box small { display: block; font-size: 12.5px; font-weight: 500; color: var(--lp-muted); margin-top: 3px; }
.dg-flow { display: flex; align-items: stretch; gap: 8px; list-style: none; margin: 0; padding: 0; }
.dg-flow li { flex: 1; display: flex; align-items: center; gap: 8px; min-width: 0; }
.dg-flow .dg-box { flex: 1; min-width: 0; height: 100%; box-sizing: border-box; display: flex; flex-direction: column; justify-content: center; }
.dg-flow li + li::before { content: '→'; color: var(--lp-accent); font-size: 18px; font-weight: 700; }
.dg-scale { display: flex; border-radius: 12px; overflow: hidden; }
.dg-scale div { padding: 10px 8px; text-align: center; min-width: 0; color: #fff; font-size: 13.5px; font-weight: 700; line-height: 1.3; }
.dg-scale small { display: block; font-size: 11.5px; font-weight: 500; margin-top: 2px; opacity: 0.95; }
.dg-sum { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; justify-content: center; }
.dg-sum i { font-style: normal; font-size: 20px; font-weight: 700; color: var(--lp-accent); }
.dg-sum .dg-box b { display: block; font-size: 22px; font-variant-numeric: tabular-nums; }
.dg-sum .dg-box span { font-size: 12.5px; font-weight: 500; color: var(--lp-muted); }
.dg-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
.dg-cols .dg-box { text-align: left; }
.dg-cols ul { margin: 7px 0 0 !important; padding-left: 17px !important; font-size: 13.5px; font-weight: 500; color: var(--lp-body); display: grid; gap: 4px; line-height: 1.5; list-style: disc; }
.dg-nested { border: 1.5px solid var(--lp-accent-bd); border-radius: 14px; padding: 12px 14px 14px; background: var(--lp-bg); text-align: center; color: var(--lp-text); font-size: 14.5px; font-weight: 600; }
.dg-nested small { display: block; font-size: 12.5px; font-weight: 500; color: var(--lp-muted); margin: 2px 0 10px; }
.dg-nested .dg-nested { background: var(--lp-accent-bg); }
.dg-nested .dg-nested small:last-child { margin-bottom: 0; }
.dg svg { width: 100%; height: auto; display: block; }
.dg svg text { font-size: 12px; fill: var(--lp-body); font-family: inherit; }
.ld ol.dg-flow { display: flex; gap: 8px; list-style: none; margin: 0; padding: 0; }
.ld p.dg-title { font-size: 12px; line-height: 1.4; margin: 0 0 14px; color: var(--lp-accent); }
.ld .dg figcaption { margin-bottom: 0; }
@media (max-width: 640px) {
  .dg { padding: 15px 14px 14px; }
  .dg-flow, .ld ol.dg-flow { flex-direction: column; }
  .dg-flow li { flex-direction: column; align-items: stretch; gap: 6px; }
  .dg-flow li + li::before { content: '↓'; text-align: center; }
  .dg-scale { flex-direction: column; }
  .dg-scale div { width: auto !important; }
}
`

const FILL: Record<Tone, string> = { red: '#B4380D', amber: '#8F5E0E', green: '#25694A', blue: '#235A99', accent: '#0F6B62', plain: '#4A5A5E' }
const edge = (tone?: Tone) => (tone && tone !== 'plain' ? { borderColor: FILL[tone], borderTopWidth: 4 } : undefined)

export function DiagramView({ d }: { d: Diagram }) {
  const tr = useTri()
  const body = (() => {
    switch (d.t) {
      case 'flow':
        return (
          <ol className="dg-flow">
            {d.steps.map(s => (
              <li key={s.title[0]}><div className="dg-box" style={edge(s.tone)}>{tr(s.title)}{s.note && <small>{tr(s.note)}</small>}</div></li>
            ))}
          </ol>
        )
      case 'scale':
        return (
          <div className="dg-scale">
            {d.parts.map(p => (
              <div key={p.title[0]} style={{ width: `${Math.max(p.w, 11)}%`, flexGrow: 1, background: FILL[p.tone] }}>{tr(p.title)}<small>{tr(p.note)}</small></div>
            ))}
          </div>
        )
      case 'sum':
        return (
          <div className="dg-sum">
            {d.blocks.map(b => [
              b.op && <i key={`${b.title[0]}-op`}>{b.op}</i>,
              <div key={b.title[0]} className="dg-box" style={edge(b.tone)}>{b.value && <b>{b.value}</b>}<span>{tr(b.title)}</span></div>,
            ])}
          </div>
        )
      case 'columns':
        return (
          <div className="dg-cols">
            {d.cols.map(c => (
              <div key={c.title[0]} className="dg-box" style={edge(c.tone)}>{tr(c.title)}<ul>{c.items.map(x => <li key={x[0]}>{tr(x)}</li>)}</ul></div>
            ))}
          </div>
        )
      case 'nested': {
        const draw = (i: number): React.ReactNode => i < 0 ? null : (
          <div className="dg-nested">{tr(d.layers[i].title)}<small>{tr(d.layers[i].note)}</small>{draw(i - 1)}</div>
        )
        return draw(d.layers.length - 1)
      }
      case 'saw':
        return (
          <svg viewBox="0 0 640 230" role="img" aria-label={tr(d.caption)}>
            <rect x="60" y="170" width="560" height="36" fill="#B4380D" opacity="0.13" />
            <line x1="60" y1="110" x2="620" y2="110" stroke="#B7791F" strokeWidth="2" strokeDasharray="6 5" />
            <line x1="60" y1="170" x2="620" y2="170" stroke="#B4380D" strokeWidth="2" strokeDasharray="6 5" />
            <line x1="60" y1="206" x2="620" y2="206" stroke="var(--lp-border-strong)" strokeWidth="1.5" />
            <polyline fill="none" stroke="var(--lp-accent)" strokeWidth="3" strokeLinejoin="round"
              points="60,36 160,110 241,170 241,36 341,110 422,170 422,36 522,110 603,170 603,60" />
            {[160, 341, 522].map(x => <circle key={x} cx={x} cy="110" r="5.5" fill="#B7791F" />)}
            <text x="168" y="102">{tr(d.labels.order)}</text>
            <text x="252" y="28">{tr(d.labels.arrives)}</text>
            <text x="250" y="129">{tr(d.labels.rop)}</text>
            <text x="70" y="192">{tr(d.labels.safety)}</text>
            <text x="72" y="30">{tr(d.labels.stock)}</text>
          </svg>
        )
      case 'band':
        return (
          <svg viewBox="0 0 640 220" role="img" aria-label={tr(d.caption)}>
            <polygon fill="var(--lp-accent)" opacity="0.17" points="390,112 450,84 510,74 570,50 620,36 620,176 570,160 510,150 450,132 390,112" />
            <polyline fill="none" stroke="var(--lp-muted)" strokeWidth="2.4" strokeLinejoin="round"
              points="20,130 50,112 80,138 110,104 140,122 170,92 200,126 230,108 260,134 290,100 320,120 350,96 390,112" />
            <polyline fill="none" stroke="var(--lp-accent)" strokeWidth="3" strokeLinejoin="round" points="390,112 450,104 510,114 570,102 620,106" />
            <line x1="390" y1="20" x2="390" y2="196" stroke="var(--lp-border-strong)" strokeWidth="1.5" strokeDasharray="4 4" />
            <text x="30" y="30">{tr(d.labels.past)}</text>
            <text x="402" y="30">{tr(d.labels.future)}</text>
            <text x="612" y="196" textAnchor="end">{tr(d.labels.band)}</text>
          </svg>
        )
    }
  })()
  return (
    <figure className="dg">
      <p className="dg-title">{tr(DIAGRAM_TITLE)}</p>
      {body}
      <figcaption>{tr(d.caption)}</figcaption>
    </figure>
  )
}
