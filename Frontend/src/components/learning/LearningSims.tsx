'use client'
// The simulators of the lessons. Each one computes with the rule the app uses
// (named next to it); the data are invented and every simulator says so. The
// four of "Aprende" (series, intermittent, uncertainty, buying) are reused.
import { useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { LearnSim } from '@/components/landing/LearnSims'
import { LEARN_CHART_CSS, LearnSlider } from '@/components/landing/learnChart'
import type { SimKey, Tri } from '@/i18n/learning/labs'
import { SIMS } from '@/i18n/learning/simsCopy'
import { fill } from '@/components/learning/LearningShell'

export const SIMS_CSS = LEARN_CHART_CSS + `
.sm-table { width: 100%; border-collapse: collapse; font-size: 14px; font-variant-numeric: tabular-nums; margin: 0 0 12px; }
.sm-table th, .sm-table td { border-bottom: 1px solid var(--lp-border); padding: 7px 9px; text-align: left; color: var(--lp-body); white-space: nowrap; }
.sm-table th { color: var(--lp-text); font-size: 12.5px; }
.sm-table input { width: 74px; font: inherit; color: var(--lp-text); background: var(--lp-bg2); border: 1px solid var(--lp-border-strong); border-radius: 8px; padding: 5px 8px; }
.sm-scroll { overflow-x: auto; }
.sm-rowbtn { all: unset; display: block; width: 100%; cursor: pointer; }
.sm-table tr.is-on td { background: var(--lp-accent-bg); }
.sm-table tr.is-pick { cursor: pointer; }
.sm-table tr.is-pick:hover td { background: var(--lp-bg2); }
.sm-selects { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 0 0 12px; }
.sm-selects label, .sm-check { font-size: 13.5px; font-weight: 600; color: var(--lp-text); display: grid; gap: 5px; }
.sm-selects select { font: inherit; font-size: 14px; color: var(--lp-text); background: var(--lp-bg2); border: 1px solid var(--lp-border-strong); border-radius: 9px; padding: 8px 10px; }
.sm-check { display: flex; align-items: center; gap: 9px; margin: 10px 0 0; font-weight: 500; color: var(--lp-body); cursor: pointer; }
.sm-check input { width: 17px; height: 17px; accent-color: var(--lp-accent); }
.sm-msg { border-radius: 10px; padding: 10px 14px; font-size: 14.5px; line-height: 1.6; margin: 10px 0 0; background: var(--lp-bg2); color: var(--lp-body); border-left: 3px solid var(--lp-accent); }
.sm-msg.is-good { border-left-color: var(--lp-green); }
.sm-msg.is-bad { border-left-color: var(--lp-red); }
.sm-btns { display: flex; flex-wrap: wrap; gap: 9px; margin: 4px 0 12px; }
.sm-btn { all: unset; cursor: pointer; border: 1px solid var(--lp-border-strong); border-radius: 10px; padding: 8px 14px; font-size: 14px; font-weight: 600; color: var(--lp-text); background: var(--lp-bg); }
.sm-btn:hover { border-color: var(--lp-accent); color: var(--lp-accent); }
.sm-btn:focus-visible { outline: 2px solid var(--lp-accent); outline-offset: 2px; }
.sm-btn[aria-pressed="true"] { border-color: var(--lp-accent); background: var(--lp-accent-bg); color: var(--lp-accent); }
.sm-signal { display: inline-flex; align-items: center; gap: 9px; font-size: 18px; font-weight: 700; color: var(--lp-text); }
.sm-dot { width: 14px; height: 14px; border-radius: 50%; }
.sm-bar { position: relative; height: 14px; border-radius: 8px; overflow: hidden; display: flex; margin: 14px 0 22px; }
.sm-bar i { display: block; height: 100%; }
.sm-pin { position: absolute; top: -5px; width: 3px; height: 24px; background: var(--lp-text); border-radius: 2px; transition: left 0.2s; }
.sm-barwrap { position: relative; }
.sm-wh { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.sm-log { list-style: none; margin: 0; padding: 0; font-size: 14px; color: var(--lp-body); display: grid; gap: 4px; max-height: 150px; overflow-y: auto; }
.sm-chat { display: grid; gap: 10px; margin: 12px 0 0; }
.sm-bubble { border-radius: 14px; padding: 10px 14px; font-size: 14.5px; line-height: 1.6; max-width: 88%; }
.sm-bubble.is-me { justify-self: end; background: var(--lp-accent-bg); color: var(--lp-text); }
.sm-bubble.is-it { background: var(--lp-bg2); color: var(--lp-body); }
.sm-tries { margin: 14px 0 0; font-size: 14.5px; color: var(--lp-body); }
.sm-tries b { color: var(--lp-text); }
.sm-tries ul { margin: 6px 0 0; padding-left: 20px; display: grid; gap: 5px; line-height: 1.55; }
@media (max-width: 560px) { .sm-wh { grid-template-columns: minmax(0, 1fr); } }
`

const NOW = '#C2410C'
const SOON = '#B7791F'
const OK = '#2F855A'
const OVER = '#2B6CB0'

function useT() {
  const { lang } = useLanguage()
  const i = lang === 'en' ? 1 : lang === 'pt' ? 2 : 0
  const locale = lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es-CR'
  return {
    tr: (x: Tri) => x[i],
    num: (v: number, d = 0) => v.toLocaleString(locale, { minimumFractionDigits: 0, maximumFractionDigits: d }),
  }
}

function Frame({ title, lead, children }: { title: string; lead: string; children: React.ReactNode }) {
  const { tr } = useT()
  return (
    <section className="ln-sim" aria-label={title}>
      <div className="ln-sim-head">
        <h3 className="ln-sim-title">{title}</h3>
        <span className="ln-sim-badge">{tr(SIMS.badge)}</span>
      </div>
      <p className="ln-sim-lead">{lead}</p>
      {children}
      <p className="ln-sim-note">{tr(SIMS.invented)}</p>
    </section>
  )
}
const Stat = ({ value, label }: { value: string; label: string }) => (
  <div className="ln-stat"><b>{value}</b><span>{label}</span></div>
)

// ── A messy sales file ──────────────────────────────────────────────────────
const COLS = ['fecha_fact', 'cod', 'descripcion', 'cant', 'total']
const ROWS: { c: string[]; why: Tri }[] = [
  { c: ['03/10/2026', 'A-101', 'Arroz 1 kg', '12', '10800'], why: SIMS.rowFine },
  { c: ['03/10/2026', 'A-205', 'Frijol 900 g', '7', '9100'], why: SIMS.rowDup },
  { c: ['03/10/2026', 'A-205', 'Frijol negro 900', '3', '3900'], why: SIMS.rowDup },
  { c: ['04/10/2026', 'A-330', 'Azúcar 2 kg', '-2', '-3000'], why: SIMS.rowNeg },
  { c: ['04/10/2026', 'A-101', 'ARROZ 1KG', '9', '8100'], why: SIMS.rowFine },
  { c: ['', 'TOTAL', '', '29', '28900'], why: SIMS.rowTotal },
]
function ColumnsSim() {
  const { tr } = useT()
  const [pick, setPick] = useState<Record<'date' | 'product' | 'qty', number>>({ date: -1, product: -1, qty: -1 })
  const [row, setRow] = useState<number | null>(null)
  const done = pick.date >= 0 && pick.product >= 0 && pick.qty >= 0
  const right = pick.date === 0 && pick.product === 1 && pick.qty === 3
  const field = (k: 'date' | 'product' | 'qty', label: Tri) => (
    <label>{tr(label)}
      <select value={pick[k]} onChange={e => setPick(p => ({ ...p, [k]: Number(e.target.value) }))}>
        <option value={-1}>{tr(SIMS.choose)}</option>
        {COLS.map((c, i) => <option key={c} value={i}>{c}</option>)}
      </select>
    </label>
  )
  return (
    <Frame title={tr(SIMS.columnsTitle)} lead={tr(SIMS.columnsLead)}>
      <div className="sm-scroll">
        <table className="sm-table">
          <thead><tr>{COLS.map(c => <th key={c} scope="col">{c}</th>)}</tr></thead>
          <tbody>
            {ROWS.map((r, i) => (
              <tr key={i} className={`is-pick${row === i ? ' is-on' : ''}`} onClick={() => setRow(i)}>
                {r.c.map((v, j) => (
                  <td key={j}>{j === 0
                    ? <button type="button" className="sm-rowbtn" aria-pressed={row === i}>{v || '·'}</button>
                    : v}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div aria-live="polite">{row !== null && <p className="sm-msg">{tr(ROWS[row].why)}</p>}</div>
      <div className="sm-selects" style={{ marginTop: 16 }}>
        {field('date', SIMS.colDate)}{field('product', SIMS.colProduct)}{field('qty', SIMS.colQty)}
      </div>
      <div aria-live="polite">
        {done && <p className={`sm-msg ${right ? 'is-good' : 'is-bad'}`}>{tr(right ? SIMS.columnsOk : SIMS.columnsNo)}</p>}
      </div>
    </Frame>
  )
}

// ── The traffic light: backend/inventory/service.py `_calc_signal`, with the
//    default factors (0.5 and 3; overstock also needs twice the reorder point).
function SignalSim() {
  const { tr, num } = useT()
  const [stock, setStock] = useState(120)
  const [perDay, setPerDay] = useState(10)
  const [lead, setLead] = useState(10)
  const [safety, setSafety] = useState(4)
  const cover = stock / perDay
  const rop = lead + safety
  const overAt = Math.max(lead * 3, rop * 2)
  const s = cover < lead * 0.5 ? { l: SIMS.sigNow, w: SIMS.whyNow, c: NOW }
    : cover <= rop ? { l: SIMS.sigSoon, w: SIMS.whySoon, c: SOON }
      : cover < overAt ? { l: SIMS.sigOk, w: SIMS.whyOk, c: OK }
        : { l: SIMS.sigOver, w: SIMS.whyOver, c: OVER }
  const max = overAt * 1.35
  const pct = (d: number) => `${Math.min(100, (d / max) * 100)}%`
  return (
    <Frame title={tr(SIMS.signalTitle)} lead={tr(SIMS.signalLead)}>
      <p className="sm-signal" aria-live="polite"><span className="sm-dot" style={{ background: s.c }} />{tr(s.l)}</p>
      <div className="sm-barwrap" aria-hidden>
        <div className="sm-bar">
          <i style={{ width: pct(lead * 0.5), background: NOW }} />
          <i style={{ width: pct(rop - lead * 0.5), background: SOON }} />
          <i style={{ width: pct(overAt - rop), background: OK }} />
          <i style={{ flex: 1, background: OVER }} />
        </div>
        <span className="sm-pin" style={{ left: pct(cover) }} />
      </div>
      <div className="ln-controls">
        <LearnSlider label={tr(SIMS.stock)} value={stock} min={0} max={600} step={5} onChange={setStock} />
        <LearnSlider label={tr(SIMS.perDay)} value={perDay} min={1} max={40} step={1} onChange={setPerDay} />
        <LearnSlider label={tr(SIMS.leadDays)} value={lead} min={1} max={45} step={1} onChange={setLead} />
        <LearnSlider label={tr(SIMS.safetyDays)} value={safety} min={0} max={20} step={1} onChange={setSafety} />
      </div>
      <div className="ln-readout">
        <Stat value={`${num(cover, 1)} ${tr(SIMS.days)}`} label={tr(SIMS.coverage)} />
        <Stat value={`${num(rop, 1)} ${tr(SIMS.days)}`} label={tr(SIMS.reorderAt)} />
      </div>
      <p className="sm-msg">{tr(s.w)}</p>
    </Frame>
  )
}

// ── The suggested quantity: `_calc_recommended` (the MOQ is a floor).
function QuantitySim() {
  const { tr, num } = useT()
  const [target, setTarget] = useState(300)
  const [stock, setStock] = useState(110)
  const [way, setWay] = useState(60)
  const [moq, setMoq] = useState(100)
  const raw = Math.max(0, target - stock - way)
  const qty = raw > 0 ? Math.max(raw, moq) : 0
  return (
    <Frame title={tr(SIMS.quantityTitle)} lead={tr(SIMS.quantityLead)}>
      <div className="ln-controls">
        <LearnSlider label={tr(SIMS.target)} value={target} min={0} max={600} step={10} onChange={setTarget} />
        <LearnSlider label={tr(SIMS.stock)} value={stock} min={0} max={600} step={10} onChange={setStock} />
        <LearnSlider label={tr(SIMS.onWay)} value={way} min={0} max={400} step={10} onChange={setWay} />
        <LearnSlider label={tr(SIMS.moq)} value={moq} min={0} max={300} step={10} onChange={setMoq} />
      </div>
      <div className="ln-readout">
        <Stat value={`${num(target)} − ${num(stock)} − ${num(way)} = ${num(raw)}`} label={tr(SIMS.missing)} />
        <Stat value={`${num(qty)} ${tr(SIMS.units)}`} label={tr(SIMS.suggested)} />
      </div>
      {raw === 0 && <p className="sm-msg is-good">{tr(SIMS.noOrder)}</p>}
      {raw > 0 && qty > raw && <p className="sm-msg">{tr(SIMS.moqLift)}</p>}
    </Frame>
  )
}

function LedgerSim() {
  const { tr, num } = useT()
  const [moves, setMoves] = useState<{ d: number; l: Tri }[]>([])
  const [blocked, setBlocked] = useState(false)
  const stock = moves.reduce((a, m) => a + m.d, 40)
  const add = (d: number, l: Tri) => {
    if (stock + d < 0) { setBlocked(true); return }
    setBlocked(false)
    setMoves(m => [...m, { d, l }])
  }
  return (
    <Frame title={tr(SIMS.ledgerTitle)} lead={tr(SIMS.ledgerLead)}>
      <div className="sm-btns">
        <button type="button" className="sm-btn" onClick={() => add(-10, SIMS.sell)}>{tr(SIMS.sell)}</button>
        <button type="button" className="sm-btn" onClick={() => add(50, SIMS.receive)}>{tr(SIMS.receive)}</button>
        <button type="button" className="sm-btn" onClick={() => add(-5, SIMS.count)}>{tr(SIMS.count)}</button>
        <button type="button" className="sm-btn" onClick={() => { setMoves([]); setBlocked(false) }}>{tr(SIMS.reset)}</button>
      </div>
      <div className="ln-readout" aria-live="polite">
        <Stat value={`${num(stock)} ${tr(SIMS.units)}`} label={tr(SIMS.current)} />
        <Stat value={`${num(stock / 10, 1)} ${tr(SIMS.days)}`} label={tr(SIMS.coverage)} />
      </div>
      {blocked && <p className="sm-msg is-bad" role="alert">{tr(SIMS.ledgerZero)}</p>}
      <p className="ln-sim-lead" style={{ margin: '14px 0 6px' }}>{tr(SIMS.movements)}</p>
      <ol className="sm-log">
        {moves.length === 0 ? <li>{tr(SIMS.ledgerEmpty)}</li>
          : moves.map((m, i) => <li key={i}>{tr(m.l)} ({m.d > 0 ? '+' : ''}{m.d})</li>).reverse()}
      </ol>
    </Frame>
  )
}

function TransferSim() {
  const { tr, num } = useT()
  const [move, setMove] = useState(0)
  const A = { stock: 400, day: 8, lead: 12 }
  const B = { stock: 30, day: 10, lead: 12 }
  const a = (A.stock - move) / A.day
  const b = (B.stock + move) / B.day
  const verdict = a < A.lead ? { t: SIMS.originShort, c: 'is-bad' } : b < B.lead ? { t: SIMS.stillShort, c: '' } : { t: SIMS.bothFine, c: 'is-good' }
  return (
    <Frame title={tr(SIMS.transferTitle)} lead={tr(SIMS.transferLead)}>
      <LearnSlider label={tr(SIMS.move)} value={move} min={0} max={400} step={10} onChange={setMove} />
      <div className="sm-wh" style={{ marginTop: 14 }} aria-live="polite">
        {[{ n: SIMS.north, s: A.stock - move, d: a, w: A }, { n: SIMS.south, s: B.stock + move, d: b, w: B }].map(x => (
          <div className="ln-stat" key={x.n[0]}>
            <b>{tr(x.n)}: {num(x.s)}</b>
            <span>{tr(SIMS.perDay)}: {x.w.day} · {tr(SIMS.leadDays)}: {x.w.lead}</span>
            <span style={{ display: 'block' }}>{tr(SIMS.coverage)}: {num(x.d, 1)} {tr(SIMS.days)}</span>
          </div>
        ))}
      </div>
      <p className={`sm-msg ${verdict.c}`}>{tr(verdict.t)}</p>
      <p className="ln-sim-note">{tr(SIMS.leaves)}</p>
    </Frame>
  )
}

const VENDORS = [
  { n: 'Andina', price: 10, lead: 4, moq: 20, at: 0, p2: 0 },
  { n: 'Pacífico', price: 9, lead: 9, moq: 50, at: 200, p2: 8 },
  { n: 'Global', price: 7.5, lead: 25, moq: 300, at: 0, p2: 0 },
]
function SuppliersSim() {
  const { tr, num } = useT()
  const [need, setNeed] = useState(80)
  const [lasts, setLasts] = useState(8)
  return (
    <Frame title={tr(SIMS.suppliersTitle)} lead={tr(SIMS.suppliersLead)}>
      <div className="ln-controls" style={{ marginBottom: 14 }}>
        <LearnSlider label={tr(SIMS.need)} value={need} min={10} max={400} step={10} onChange={setNeed} />
        <LearnSlider label={tr(SIMS.lasts)} value={lasts} min={1} max={40} step={1} onChange={setLasts} />
      </div>
      <div className="sm-scroll">
        <table className="sm-table">
          <thead><tr>{[SIMS.supplier, SIMS.unitPrice, SIMS.moq, SIMS.buys, SIMS.total, SIMS.arrives].map(h => <th key={h[0]} scope="col">{tr(h)}</th>)}</tr></thead>
          <tbody>
            {VENDORS.map(v => {
              const q = Math.max(need, v.moq)
              const price = v.at && q >= v.at ? v.p2 : v.price
              return (
                <tr key={v.n}>
                  <td>{v.n}</td>
                  <td>{num(price, 2)}{v.at ? ` (${fill(tr(SIMS.breakNote), { n: v.at, p: num(v.p2, 2) })})` : ''}</td>
                  <td>{v.moq}</td>
                  <td>{q}{q > need ? ` (${fill(tr(SIMS.extra), { n: q - need })})` : ''}</td>
                  <td>{num(q * price)}</td>
                  <td>{v.lead} {tr(SIMS.days)}, <b style={{ color: v.lead <= lasts ? OK : NOW }}>{tr(v.lead <= lasts ? SIMS.onTime : SIMS.late)}</b></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="sm-msg">{tr(SIMS.suppliersTip)}</p>
    </Frame>
  )
}

// ── Partial receptions: status rule of backend/inventory/reception_service.py.
const LINES = [{ n: 'Arroz 1 kg', q: 50 }, { n: 'Frijol 900 g', q: 30 }, { n: 'Azúcar 2 kg', q: 20 }]
function ReceptionSim() {
  const { tr } = useT()
  const [got, setGot] = useState([0, 0, 0])
  const [now, setNow] = useState(['', '', ''])
  const [saved, setSaved] = useState(false)
  const status = !saved ? SIMS.stOnWay
    : got.every((g, i) => g >= LINES[i].q) ? SIMS.stReceived
      : got.some(g => g > 0) ? SIMS.stPartial : SIMS.stNone
  const save = () => {
    setGot(g => g.map((v, i) => v + Math.max(0, Math.min(LINES[i].q - v, Math.floor(Number(now[i]) || 0)))))
    setNow(['', '', ''])
    setSaved(true)
  }
  return (
    <Frame title={tr(SIMS.receptionTitle)} lead={tr(SIMS.receptionLead)}>
      <div className="sm-scroll">
        <table className="sm-table">
          <thead><tr>{[SIMS.product, SIMS.ordered, SIMS.arrivedSoFar, SIMS.arrivesNow, SIMS.stillOnWay].map(h => <th key={h[0]} scope="col">{tr(h)}</th>)}</tr></thead>
          <tbody>
            {LINES.map((l, i) => (
              <tr key={l.n}>
                <td>{l.n}</td><td>{l.q}</td><td>{got[i]}</td>
                <td><input type="number" min={0} max={l.q - got[i]} inputMode="numeric" value={now[i]} aria-label={`${tr(SIMS.arrivesNow)}: ${l.n}`}
                  onChange={e => setNow(n => n.map((v, j) => (j === i ? e.target.value : v)))} /></td>
                <td>{l.q - got[i]}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="sm-btns">
        <button type="button" className="sm-btn" onClick={save}>{tr(SIMS.save)}</button>
        <button type="button" className="sm-btn" onClick={() => { setGot([0, 0, 0]); setNow(['', '', '']); setSaved(false) }}>{tr(SIMS.reset)}</button>
      </div>
      <div className="ln-readout" aria-live="polite"><Stat value={tr(status)} label={tr(SIMS.status)} /></div>
    </Frame>
  )
}

// ── Approval rule and budget: backend/inventory/po_approval_service.py and
//    purchase_budget_service.check_order (an unknown value is never small).
function ApprovalSim() {
  const { tr, num } = useT()
  const [amount, setAmount] = useState(3000)
  const [unknown, setUnknown] = useState(false)
  const [threshold, setThreshold] = useState(5000)
  const [self, setSelf] = useState(8000)
  const [left, setLeft] = useState(4000)
  const [hard, setHard] = useState(true)
  const needs = unknown || amount >= threshold
  const over = amount > left
  const budget = unknown && hard ? { t: SIMS.budgetUnknown, c: 'is-bad' }
    : over ? (hard ? { t: SIMS.budgetStop, c: 'is-bad' } : { t: SIMS.budgetWarn, c: '' })
      : { t: SIMS.budgetOk, c: 'is-good' }
  return (
    <Frame title={tr(SIMS.approvalTitle)} lead={tr(SIMS.approvalLead)}>
      <div className="ln-controls">
        <LearnSlider label={tr(SIMS.amount)} value={amount} min={0} max={12000} step={250} onChange={setAmount} format={v => num(v)} />
        <LearnSlider label={tr(SIMS.threshold)} value={threshold} min={0} max={12000} step={250} onChange={setThreshold} format={v => num(v)} />
        <LearnSlider label={tr(SIMS.selfBelow)} value={self} min={0} max={12000} step={250} onChange={setSelf} format={v => num(v)} />
        <LearnSlider label={tr(SIMS.budgetLeft)} value={left} min={0} max={12000} step={250} onChange={setLeft} format={v => num(v)} />
      </div>
      <label className="sm-check"><input type="checkbox" checked={unknown} onChange={e => setUnknown(e.target.checked)} /> {tr(SIMS.unknownCost)}</label>
      <label className="sm-check"><input type="checkbox" checked={hard} onChange={e => setHard(e.target.checked)} /> {tr(SIMS.hardCap)}</label>
      <div aria-live="polite">
        <p className={`sm-msg ${needs ? '' : 'is-good'}`}>
          <b>{tr(needs ? SIMS.needsYes : SIMS.needsNo)}.</b>{' '}
          {needs && tr(!unknown && amount < self ? SIMS.selfYes : SIMS.selfNo)}{' '}
          {unknown && tr(SIMS.unknownWhy)}
        </p>
        <p className={`sm-msg ${budget.c}`}>{tr(budget.t)}</p>
      </div>
    </Frame>
  )
}

// ── Roles: the guards of the API (analyst or above, administrator).
const ACTIONS: { a: Tri; min: 0 | 1 | 2 }[] = [
  { a: SIMS.actPanel, min: 0 }, { a: SIMS.actStock, min: 1 }, { a: SIMS.actOrder, min: 1 }, { a: SIMS.actReceive, min: 1 },
  { a: SIMS.actTrain, min: 1 }, { a: SIMS.actInvite, min: 2 }, { a: SIMS.actRules, min: 2 },
]
function RolesSim() {
  const { tr } = useT()
  const [role, setRole] = useState<0 | 1 | 2>(0)
  const [seen, setSeen] = useState<number[]>([])
  const pick = (r: 0 | 1 | 2) => { setRole(r); setSeen([]) }
  return (
    <Frame title={tr(SIMS.rolesTitle)} lead={tr(SIMS.rolesLead)}>
      <div className="sm-btns">
        {([SIMS.roleViewer, SIMS.roleAnalyst, SIMS.roleAdmin] as const).map((r, i) => (
          <button key={r[0]} type="button" className="sm-btn" aria-pressed={role === i} onClick={() => pick(i as 0 | 1 | 2)}>{tr(r)}</button>
        ))}
      </div>
      <div className="sm-scroll">
        <table className="sm-table">
          <tbody>
            {ACTIONS.map((x, i) => {
              const on = seen.includes(i)
              const can = role >= x.min
              return (
                <tr key={x.a[0]}>
                  <td style={{ whiteSpace: 'normal' }}>{tr(x.a)}</td>
                  <td>
                    <button type="button" className="sm-btn" aria-expanded={on} onClick={() => setSeen(s => (on ? s : [...s, i]))}>
                      {on ? <span style={{ color: can ? OK : NOW }}>{tr(can ? SIMS.can : SIMS.cannot)}</span> : tr(SIMS.tapToSee)}
                    </button>
                  </td>
                  <td style={{ whiteSpace: 'normal', fontSize: 13 }}>{on ? tr(x.min === 0 ? SIMS.whyRead : x.min === 1 ? SIMS.whyAnalyst : SIMS.whyAdmin) : ''}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Frame>
  )
}

const TALK = [
  { q: SIMS.q1, a: SIMS.a1, n: SIMS.n1 }, { q: SIMS.q2, a: SIMS.a2, n: SIMS.n2 },
  { q: SIMS.q3, a: SIMS.a3, n: SIMS.n3 }, { q: SIMS.q4, a: SIMS.a4, n: SIMS.n4 },
]
function AssistantSim() {
  const { tr } = useT()
  const [at, setAt] = useState<number | null>(null)
  return (
    <Frame title={tr(SIMS.assistantTitle)} lead={tr(SIMS.assistantLead)}>
      <div className="sm-btns">
        {TALK.map((x, i) => <button key={i} type="button" className="sm-btn" aria-pressed={at === i} onClick={() => setAt(i)}>{tr(x.q)}</button>)}
      </div>
      {at !== null && (
        <div className="sm-chat" aria-live="polite">
          <p className="sm-bubble is-me" style={{ margin: 0 }}>{tr(TALK[at].q)}</p>
          <p className="sm-bubble is-it" style={{ margin: 0 }}><b>{tr(SIMS.asst)}:</b> {tr(TALK[at].a)}</p>
          <p className="sm-msg">{tr(TALK[at].n)}</p>
        </div>
      )}
    </Frame>
  )
}

export function LessonSim({ sim }: { sim: SimKey }) {
  switch (sim) {
    case 'columns': return <ColumnsSim />
    case 'signal': return <SignalSim />
    case 'quantity': return <QuantitySim />
    case 'stockLedger': return <LedgerSim />
    case 'transfer': return <TransferSim />
    case 'suppliers': return <SuppliersSim />
    case 'reception': return <ReceptionSim />
    case 'approval': return <ApprovalSim />
    case 'roles': return <RolesSim />
    case 'assistant': return <AssistantSim />
    default: return <LearnSim sim={sim} />
  }
}
