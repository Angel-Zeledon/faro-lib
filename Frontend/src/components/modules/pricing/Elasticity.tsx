'use client'
// What each product's own sales say about its price: elasticity with its
// confidence interval and the price range it was observed on, or the code
// that says why none could be estimated. Selecting a product shows the prices
// it actually sold at (from the company's sales file, never invented).
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  getPricingPriceHistory, getPricingSku, listPricingElasticity, runPricingAnalysis,
  type PricingElasticityRow, type PricingHistoryRun, type PricingOverview, type PricingSkuDetail,
} from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import Button from '@/components/ui/Button'
import { ErrorState, InlineError, LoadingState } from '@/components/ui/States'
import { C, Chip, Muted, Scroll, input, num, tableCss, td, th, useCanWrite, useFmt } from './shared'

export default function Elasticity({ overview, onChanged }: { overview: PricingOverview; onChanged: () => void }) {
  const { t } = useLanguage()
  const f = useFmt()
  const canWrite = useCanWrite()
  const [search, setSearch] = useState('')
  const [rows, setRows] = useState<PricingElasticityRow[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [runError, setRunError] = useState<unknown>(null)
  const [running, setRunning] = useState(false)
  const [selected, setSelected] = useState<string | null>(null)
  const a = overview.analysis
  const hasRows = a?.status === 'ok'

  // One request per keystroke: only the newest may land. An older, slower answer
  // ("A") arriving after the newer one ("AB") left the table filtered by a
  // search the box no longer shows.
  const seq = useRef(0)
  const load = useCallback(() => {
    const mine = ++seq.current
    setError(null)
    listPricingElasticity(search)
      .then(r => { if (mine === seq.current) setRows(r.items) })
      .catch(e => { if (mine === seq.current) setError(e) })
  }, [search])
  useEffect(() => { if (hasRows) load() }, [hasRows, load])

  const run = async () => {
    setRunning(true); setRunError(null)
    try { await runPricingAnalysis(); onChanged() } catch (e) { setRunError(e) } finally { setRunning(false) }
  }

  return (
    <div data-tour="pricing.elasticity" style={{ display: 'grid', gap: 12 }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <Muted>{t('pricing.elasticity_intro')}</Muted>
        {canWrite && (
          <Button variant="primary" size="sm" loading={running} onClick={run}>
            {t(a ? 'pricing.analysis_rerun' : 'pricing.analysis_run')}
          </Button>
        )}
      </div>
      {runError ? <InlineError error={runError} onDismiss={() => setRunError(null)} /> : null}
      {!a && <Muted>{t('pricing.analysis_none')}</Muted>}
      {a && a.status !== 'ok' && <Muted>{t(`pricing.analysis_status.${a.status}`)}</Muted>}
      {a && a.status === 'ok' && overview.counts && (
        <div style={{ fontSize: 12.5, color: C.muted }}>
          {t('pricing.analysis_summary', {
            n: overview.counts.skus, own: overview.counts.estimated_own,
            cat: overview.counts.estimated_category, date: f.date(a.computed_at),
            from: f.date(a.meta.first_date), to: f.date(a.meta.last_date) })}
          {Object.keys(overview.counts.refused).length > 0 && (
            <> · {Object.entries(overview.counts.refused).map(([c, n]) => `${t(`pricing.refusal.${c}`)}: ${n}`).join(' · ')}</>
          )}
        </div>
      )}
      {hasRows && (
        <>
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder={t('pricing.search_sku')}
            aria-label={t('pricing.search_sku')} style={{ ...input, maxWidth: 280 }} />
          {error ? <ErrorState error={error} onRetry={load} /> : !rows ? <LoadingState /> : (
            <Scroll>
              <table style={tableCss}>
                <thead><tr>
                  <th style={th}>{t('pricing.col_sku')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.col_elasticity')}</th>
                  <th style={th}>{t('pricing.col_interval')}</th>
                  <th style={th}>{t('pricing.col_basis')}</th>
                  <th style={th}>{t('pricing.col_price_range')}</th>
                  <th style={{ ...th, ...num }}>{t('pricing.col_units_day')}</th>
                </tr></thead>
                <tbody>
                  {rows.map(r => (
                    <tr key={r.sku} onClick={() => setSelected(selected === r.sku ? null : r.sku)}
                      style={{ cursor: 'pointer', background: selected === r.sku ? C.card : undefined }}>
                      <td style={td}><strong>{r.sku}</strong>{r.category_name && <div style={{ fontSize: 11.5, color: C.dim }}>{r.category_name}</div>}</td>
                      {r.elasticity === null ? (
                        <td style={td} colSpan={3}>
                          <Chip tone="muted">{t(`pricing.refusal.${r.code ?? 'no_elasticity'}`)}</Chip>
                        </td>
                      ) : (
                        <>
                          <td style={{ ...td, ...num }}><strong>{f.num(r.elasticity)}</strong></td>
                          <td style={td}>
                            [{f.num(r.ci_low)} ; {f.num(r.ci_high)}]{' '}
                            {!r.significant && <Chip tone="warn" title={t('pricing.not_significant_hint')}>{t('pricing.not_significant')}</Chip>}
                          </td>
                          <td style={td}>{r.source === 'category'
                            ? t('pricing.basis_category', { n: r.n_skus ?? 0 })
                            : t('pricing.basis_sku', { n: r.n_obs ?? 0 })}</td>
                        </>
                      )}
                      <td style={td}>{r.price_min != null ? `${f.num(r.price_min)} – ${f.num(r.price_max)}` : '—'}</td>
                      <td style={{ ...td, ...num }}>{f.num(r.recent_units_per_day, 1)}</td>
                    </tr>
                  ))}
                  {rows.length === 0 && <tr><td style={td} colSpan={6}>{t('pricing.no_rows')}</td></tr>}
                </tbody>
              </table>
            </Scroll>
          )}
          {selected && <SkuPanel sku={selected} />}
        </>
      )}
    </div>
  )
}

function SkuPanel({ sku }: { sku: string }) {
  const { t } = useLanguage()
  const f = useFmt()
  const [detail, setDetail] = useState<PricingSkuDetail | null>(null)
  const [runs, setRuns] = useState<PricingHistoryRun[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  useEffect(() => {
    // Clicking another product before this one's answers arrive must not let
    // them land under the new product's name.
    let alive = true
    setDetail(null); setRuns(null); setError(null)
    getPricingSku(sku).then(d => { if (alive) setDetail(d) }).catch(e => { if (alive) setError(e) })
    getPricingPriceHistory(sku).then(h => { if (alive) setRuns(h.runs) }).catch(e => { if (alive) setError(e) })
    return () => { alive = false }
  }, [sku])
  if (error) return <ErrorState error={error} compact />
  if (!detail || !runs) return <LoadingState />
  const inp = detail.inputs
  return (
    <div style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: 14, display: 'grid', gap: 10 }}>
      <strong>{sku}</strong>
      <div style={{ fontSize: 12.5, color: C.muted }}>
        {t('pricing.sku_facts', {
          price: f.num(inp.current_price), cost: f.num(inp.unit_cost), stock: f.num(inp.current_stock, 0),
          demand: f.num(inp.units_per_day, 1) })}
        {' '}({t(`pricing.price_source.${inp.price_source ?? 'none'}`)} · {t(`pricing.baseline_source.${inp.baseline_source ?? 'none'}`)})
      </div>
      <div style={{ fontSize: 13 }}>
        {detail.recommendation.recommended_price != null
          ? t('pricing.sku_suggestion', { price: f.num(detail.recommendation.recommended_price),
              action: t(`pricing.action.${detail.recommendation.action}`) })
          : t(`pricing.code.${detail.recommendation.code}`)}
      </div>
      <div>
        <div style={{ fontSize: 12, color: C.dim, textTransform: 'uppercase', letterSpacing: 0.4, marginBottom: 4 }}>
          {t('pricing.history_title')}
        </div>
        {runs.length === 0 ? <Muted>{t('pricing.history_none')}</Muted> : (
          <Scroll>
            <table style={tableCss}>
              <thead><tr>
                <th style={th}>{t('pricing.col_from')}</th><th style={th}>{t('pricing.col_to')}</th>
                <th style={{ ...th, ...num }}>{t('pricing.col_price')}</th>
                <th style={{ ...th, ...num }}>{t('pricing.col_units')}</th><th style={th} />
              </tr></thead>
              <tbody>
                {[...runs].reverse().slice(0, 40).map((r, i) => (
                  <tr key={i}>
                    <td style={td}>{r.from}</td><td style={td}>{r.to}</td>
                    <td style={{ ...td, ...num }}>{f.num(r.price)}</td>
                    <td style={{ ...td, ...num }}>{f.num(r.units, 0)}</td>
                    <td style={td}>{r.promo && <Chip tone="warn">{t('pricing.promo')}</Chip>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
        )}
      </div>
    </div>
  )
}
