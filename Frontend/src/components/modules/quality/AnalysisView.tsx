'use client'
// What the analysis found, for one production dataset: waste and its cost, the
// findings in plain words, runs off the control limits, which parameters move
// the scrap, the raw-material lot effect, and the read-only link to raw
// material consumption. Every number comes from the stored analysis.
import { useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { InlineError } from '@/components/ui/States'
import Card from '@/components/ui/Card'
import Button from '@/components/ui/Button'
import Table, { Th, Td } from '@/components/ui/Table'
import {
  getQualityMaterialImpact, qualityNarrative,
  type QualityAnalysis, type QualityMaterialImpact, type QualityRecommendation, type QualityResult,
} from '@/lib/api'
import { formatMoney } from '@/lib/currency'
import { fmtNum, localeFor } from '@/lib/numberLocale'
import { getUser } from '@/lib/auth'
import { ShareBars, TrendChart } from './charts'

const muted = { color: 'var(--muted)', fontSize: 12.5, lineHeight: 1.5 } as const
const h3 = { margin: '0 0 10px', fontSize: 15, fontWeight: 600 } as const
// Always two decimals: "4,5%" under "4,71%" in one column reads as two precisions.
const pct = (n: number) => `${fmtNum(n, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%`
const num = (n: number) => fmtNum(n, { maximumFractionDigits: 3 })
// Scrap percentages: two decimals, like the headline figure ("6,569%" next to
// "3,17%" in one sentence read as two different precisions).
const pctNum = (n: number) => fmtNum(n, { minimumFractionDigits: 2, maximumFractionDigits: 2 })

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div style={{ flex: '1 1 150px', minWidth: 140 }}>
      <div style={{ fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.06em', color: 'var(--muted)', fontWeight: 600 }}>{label}</div>
      <div style={{ fontSize: 24, fontWeight: 700, margin: '2px 0' }}>{value}</div>
      {hint && <div style={muted}>{hint}</div>}
    </div>
  )
}

function useSeriesLabel() {
  const { t } = useLanguage()
  return (s: string) => (s === 'scrap_pct' ? t('quality.series_scrap') : s)
}

function recText(t: (k: string, p?: Record<string, unknown>) => string, r: QualityRecommendation): string {
  const p = r.params
  switch (r.code) {
    case 'threshold_effect': {
      const above = p.worse_side === 'above'
      return t(above ? 'quality.rec.threshold_above' : 'quality.rec.threshold_below', {
        parameter: p.parameter, threshold: num(Number(p.threshold)),
        worse: pctNum(Number(above ? p.mean_high : p.mean_low)), better: pctNum(Number(above ? p.mean_low : p.mean_high)),
        n_worse: above ? p.n_high : p.n_low, n_better: above ? p.n_low : p.n_high,
      })
    }
    case 'best_range':
      return t('quality.rec.best_range', { parameter: p.parameter, low: num(Number(p.low)), high: num(Number(p.high)), median: num(Number(p.overall_median)) })
    case 'lot_effect':
      return t('quality.rec.lot_effect', { lot: p.lot, mean: pctNum(Number(p.mean)), rest: pctNum(Number(p.rest_mean)), runs: p.runs })
    case 'model_unreliable':
      return t('quality.rec.model_unreliable', { r2: num(Number(p.cv_r2)), runs: p.runs })
    case 'no_clear_threshold': return t('quality.rec.no_clear_threshold')
    case 'control_deviations':
      return Number(p.count) === 1 ? t('quality.rec.control_deviations_one') : t('quality.rec.control_deviations', { count: p.count })
    default: return r.text
  }
}

// A run's timestamp is the plant's wall clock as the file wrote it, stored
// without a zone (as UTC). Shown in the browser's zone, a run of "2026-09-04"
// read "3/9/2026, 6:00 p. m." in Costa Rica: the day before. Render it in UTC
// so it reads as written, and drop the time when the file gave none.
function runWhen(iso: string, locale: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const midnight = d.getUTCHours() === 0 && d.getUTCMinutes() === 0 && d.getUTCSeconds() === 0
  return midnight
    ? d.toLocaleDateString(locale, { timeZone: 'UTC' })
    : d.toLocaleString(locale, { timeZone: 'UTC', dateStyle: 'short', timeStyle: 'short' })
}

export default function AnalysisView({ datasetId, analysis }: {
  datasetId: string; analysis: QualityAnalysis
}) {
  const { t, lang } = useLanguage()
  const seriesLabel = useSeriesLabel()
  const canWrite = ['admin', 'analyst'].includes(getUser()?.role ?? '')
  const res = analysis.result as QualityResult
  // The target this analysis was computed with, not the one typed since: the
  // KPI, the chart line and the "predicted above target" rows must agree.
  const targetPct = res.target_pct
  const [impact, setImpact] = useState<QualityMaterialImpact | null>(null)
  const [impactErr, setImpactErr] = useState<unknown>(null)
  const [story, setStory] = useState<{ text: string; source: 'llm' | 'rules' } | null>(
    analysis.narrative ? { text: analysis.narrative, source: analysis.narrative_source ?? 'rules' } : null)
  const [storyBusy, setStoryBusy] = useState(false)
  const [storyErr, setStoryErr] = useState<unknown>(null)

  useEffect(() => {
    setImpact(null); setImpactErr(null)
    getQualityMaterialImpact(datasetId).then(setImpact).catch(setImpactErr)
  }, [datasetId, analysis.analyzed_at])
  useEffect(() => {
    setStory(analysis.narrative ? { text: analysis.narrative, source: analysis.narrative_source ?? 'rules' } : null)
  }, [analysis.narrative, analysis.narrative_source, analysis.analyzed_at])

  const w = res.waste.total
  const m = res.model
  const tell = async () => {
    setStoryBusy(true); setStoryErr(null)
    try {
      const r = await qualityNarrative(datasetId, lang)
      setStory({ text: r.narrative, source: r.source })
    } catch (e) { setStoryErr(e) } finally { setStoryBusy(false) }
  }
  const sig = res.influence.filter(i => i.share > 0).slice(0, 8)

  return (
    <div style={{ display: 'grid', gap: 14 }}>
      <Card data-tour="quality.kpis">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 20 }}>
          <Kpi label={t('quality.kpi_waste')} value={pct(w.waste_pct)}
            hint={targetPct != null ? t('quality.kpi_target', { target: pct(targetPct) }) : undefined} />
          <Kpi label={t('quality.kpi_units')} value={res.waste.units_known && w.qty_scrap != null ? fmtNum(w.qty_scrap, { maximumFractionDigits: 0 }) : '—'}
            hint={res.waste.units_known ? undefined : t('quality.units_unknown')} />
          <Kpi label={t('quality.kpi_cost')} value={w.cost_of_waste != null ? formatMoney(w.cost_of_waste) : '—'}
            hint={w.cost_of_waste == null ? t('quality.cost_unknown')
              : w.uncosted_scrap_units > 0 ? t('quality.cost_partial', { units: fmtNum(w.uncosted_scrap_units, { maximumFractionDigits: 0 }) }) : t('quality.cost_basis')} />
          <Kpi label={t('quality.kpi_runs')} value={fmtNum(res.data.runs)}
            hint={`${res.data.first_run.slice(0, 10)} → ${res.data.last_run.slice(0, 10)}`} />
        </div>
      </Card>

      <Card data-tour="quality.trend">
        <h3 style={h3}>{t('quality.trend_title', { grain: t(`quality.grain_${res.waste.granularity}`) })}</h3>
        <TrendChart points={res.waste.trend.map(p => ({ period: p.period, value: p.waste_pct }))} target={targetPct}
          label={t('quality.trend_title', { grain: t(`quality.grain_${res.waste.granularity}`) })} />
      </Card>

      <Card data-tour="quality.recs">
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', alignItems: 'baseline' }}>
          <h3 style={h3}>{t('quality.recs_title')}</h3>
          {/* Writing the summary stores it (analyst or above): a viewer's click was a 403. */}
          {canWrite && (
            <Button type="button" size="sm" onClick={tell} disabled={storyBusy} data-tour="quality.narrative">
              {storyBusy ? t('quality.narrative_busy') : t('quality.narrative_btn')}
            </Button>
          )}
        </div>
        {res.recommendations.length === 0
          ? <p style={muted}>{t('quality.recs_none')}</p>
          : <ul style={{ margin: 0, paddingLeft: 18, display: 'grid', gap: 6, fontSize: 14, lineHeight: 1.5 }}>
              {res.recommendations.map((r, i) => <li key={i}>{recText(t, r)}</li>)}
            </ul>}
        {/* Without AI the stored text is the findings' English rule sentences:
            the list above already says them in the reader's language, so only
            the note is shown, never the English copy of the list. */}
        {story && story.source === 'llm' && (
          <div style={{ marginTop: 12, padding: '10px 12px', background: 'var(--surface-2)', borderRadius: 8, fontSize: 13.5, lineHeight: 1.55, whiteSpace: 'pre-wrap' }}>
            {story.text}
            <div style={{ ...muted, marginTop: 6 }}>{t('quality.narrative_ai')}</div>
          </div>
        )}
        {story && story.source !== 'llm' && <p style={{ ...muted, marginTop: 10 }}>{t('quality.narrative_rules')}</p>}
        {storyErr != null && <InlineError error={storyErr} onDismiss={() => setStoryErr(null)} />}
      </Card>

      <Card data-tour="quality.deviations">
        <h3 style={h3}>{t('quality.dev_title')}</h3>
        {res.deviations.length === 0 ? <p style={muted}>{t('quality.dev_none')}</p> : (
          <>
            <p style={muted}>{res.deviation_total === 1 ? t('quality.dev_total_one') : t('quality.dev_total', { total: res.deviation_total, shown: Math.min(res.deviations.length, 15) })}</p>
            <Table size="sm">
              <thead><tr>
                <Th>{t('quality.col_when')}</Th><Th>{t('quality.col_line')}</Th><Th>{t('quality.col_series')}</Th>
                <Th>{t('quality.col_rule')}</Th><Th align="right">{t('quality.col_value')}</Th><Th align="right">{t('quality.col_limit')}</Th>
              </tr></thead>
              <tbody>
                {res.deviations.slice(0, 15).map((d, i) => (
                  <tr key={i}>
                    <Td>{runWhen(d.run_ts, localeFor(lang))}</Td><Td>{d.line ?? '—'}</Td><Td>{seriesLabel(d.series)}</Td>
                    <Td>{t(`quality.rule.${d.rule}`)}</Td><Td align="right">{num(d.value)}</Td><Td align="right">{num(d.limit)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </>
        )}
      </Card>

      <Card data-tour="quality.influence">
        <h3 style={h3}>{t('quality.infl_title')}</h3>
        <p style={muted} data-tour="quality.model">
          {m.reliable
            ? t('quality.model_ok', { kind: t(`quality.model_${m.kind}`), mae: num(m.cv_mae), base: num(m.baseline_mae), r2: num(m.cv_r2), runs: m.runs })
            : t('quality.model_weak', { kind: t(`quality.model_${m.kind}`), mae: num(m.cv_mae), base: num(m.baseline_mae), r2: num(m.cv_r2), runs: m.runs })}
        </p>
        {m.reliable && sig.length > 0 && <ShareBars rows={sig.map(i => ({ name: i.parameter, share: i.share }))} />}
        {res.data.dropped_parameters.length > 0 && (
          <p style={{ ...muted, marginTop: 8 }}>
            {t('quality.dropped', { list: res.data.dropped_parameters.map(d => `${d.parameter} (${t(`quality.dropped_${d.reason}`)})`).join(', ') })}
          </p>
        )}
      </Card>

      <Card data-tour="quality.lots">
        <h3 style={h3}>{t('quality.lots_title')}</h3>
        {!res.lots.available ? <p style={muted}>{t(`quality.lots_na_${res.lots.reason ?? 'no_lot_column'}`, { min: res.lots.min_lot_runs ?? 5 })}</p> : (
          <>
            <p style={muted}>{res.lots.significant ? t('quality.lots_sig') : t('quality.lots_none')}</p>
            <Table size="sm">
              <thead><tr><Th>{t('quality.col_lot')}</Th><Th align="right">{t('quality.col_runs')}</Th><Th align="right">{t('quality.col_scrap')}</Th><Th align="right">{t('quality.col_rest')}</Th><Th>{t('quality.col_verdict')}</Th></tr></thead>
              <tbody>
                {res.lots.lots.slice(0, 12).map(l => (
                  <tr key={l.lot}>
                    <Td>{l.lot}</Td><Td align="right">{l.runs}</Td><Td align="right">{pct(l.mean_scrap_pct)}</Td><Td align="right">{pct(l.rest_mean_scrap_pct)}</Td>
                    <Td>{l.significant ? (l.worse ? t('quality.lot_worse') : t('quality.lot_better')) : '—'}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </>
        )}
      </Card>

      <Card data-tour="quality.control">
        <h3 style={h3}>{t('quality.ctl_title')}</h3>
        <p style={muted}>{t('quality.ctl_desc')}</p>
        {res.control.skipped_lines.length > 0 && (
          <p style={muted}>{t('quality.ctl_skipped', { lines: res.control.skipped_lines.map(l => `${l.line ?? '—'} (${l.runs})`).join(', ') })}</p>
        )}
        <details>
          <summary style={{ cursor: 'pointer', fontSize: 13 }}>{t('quality.ctl_show', { n: res.control.charts.length })}</summary>
          <Table size="sm">
            <thead><tr><Th>{t('quality.col_line')}</Th><Th>{t('quality.col_series')}</Th><Th align="right">{t('quality.col_lcl')}</Th><Th align="right">{t('quality.col_mean')}</Th><Th align="right">{t('quality.col_ucl')}</Th><Th align="right">{t('quality.col_baseline')}</Th></tr></thead>
            <tbody>
              {res.control.charts.map((c, i) => (
                <tr key={i}><Td>{c.line ?? '—'}</Td><Td>{seriesLabel(c.series)}</Td><Td align="right">{num(c.lcl)}</Td><Td align="right">{num(c.mean)}</Td><Td align="right">{num(c.ucl)}</Td><Td align="right">{c.baseline_runs}</Td></tr>
              ))}
            </tbody>
          </Table>
        </details>
      </Card>

      <Card data-tour="quality.material">
        <h3 style={h3}>{t('quality.mat_title')}</h3>
        <p style={muted}>{t('quality.mat_desc')}</p>
        {impactErr != null && <InlineError error={impactErr} />}
        {impact && !impact.available && <p style={muted}>{t(`quality.mat_na_${impact.reason ?? 'not_analyzed'}`)}</p>}
        {impact?.available && impact.items.length === 0 && <p style={muted}>{t('quality.mat_empty')}</p>}
        {impact?.available && impact.items.length > 0 && (
          <Table size="sm">
            <thead><tr><Th>SKU</Th><Th align="right">{t('quality.mat_pred')}</Th><Th align="right">{t('quality.mat_base')}</Th><Th align="right">{t('quality.mat_scrap_run')}</Th><Th>{t('quality.mat_materials')}</Th></tr></thead>
            <tbody>
              {impact.items.map(i => (
                <tr key={i.sku}>
                  <Td>{i.sku}</Td><Td align="right">{pct(i.predicted_scrap_pct)}</Td><Td align="right">{pct(i.baseline_scrap_pct)}</Td>
                  <Td align="right">{fmtNum(i.scrap_units_per_run, { maximumFractionDigits: 1 })}</Td>
                  <Td>{i.has_bom
                    ? i.materials.map(x => `${x.name || x.sku}: ${fmtNum(x.scrap_qty_per_run, { maximumFractionDigits: 2 })}${x.unit ? ` ${x.unit}` : ''}`).join(' · ')
                    : t('quality.mat_no_bom')}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        )}
      </Card>

      <Card>
        <h3 style={h3}>{t('quality.by_title')}</h3>
        <Table size="sm">
          <thead><tr><Th>{t('quality.col_line')}</Th><Th align="right">{t('quality.col_runs')}</Th><Th align="right">{t('quality.col_scrap')}</Th><Th align="right">{t('quality.kpi_cost')}</Th></tr></thead>
          <tbody>
            {res.waste.by_line.map((l, i) => (
              <tr key={i}><Td>{l.line ?? '—'}</Td><Td align="right">{l.runs}</Td><Td align="right">{pct(l.waste_pct)}</Td><Td align="right">{l.cost_of_waste != null ? formatMoney(l.cost_of_waste) : '—'}</Td></tr>
            ))}
          </tbody>
        </Table>
        <div style={{ height: 12 }} />
        <Table size="sm">
          <thead><tr><Th>SKU</Th><Th align="right">{t('quality.col_runs')}</Th><Th align="right">{t('quality.col_scrap')}</Th><Th align="right">{t('quality.kpi_cost')}</Th></tr></thead>
          <tbody>
            {res.waste.by_sku.slice(0, 15).map((s, i) => (
              <tr key={i}><Td>{s.sku ?? '—'}</Td><Td align="right">{s.runs}</Td><Td align="right">{pct(s.waste_pct)}</Td><Td align="right">{s.cost_of_waste != null ? formatMoney(s.cost_of_waste) : '—'}</Td></tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </div>
  )
}
