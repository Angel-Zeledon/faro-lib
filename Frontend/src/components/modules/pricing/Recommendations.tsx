'use client'
// Price and promotion suggestions inside the company's guard-rails. A person
// approves or dismisses each; approving records the price in the module's log
// and changes the stock row's sale price only when the company allowed it.
import { Fragment, useCallback, useEffect, useState } from 'react'
import {
  approvePricingRecommendation, dismissPricingRecommendation, generatePricingRecommendations,
  listPricingRecommendations, type PricingOverview, type PricingRecommendation,
} from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import Button from '@/components/ui/Button'
import SignalBadge from '@/components/ui/SignalBadge'
import { ErrorState, InlineError, LoadingState, useErrorDetail } from '@/components/ui/States'
import { C, Chip, Muted, Scroll, num, tableCss, td, th, useCanWrite, useFmt } from './shared'

export default function Recommendations({ overview, onChanged }: {
  overview: PricingOverview; onChanged: () => void
}) {
  const { t } = useLanguage()
  const { addToast } = useToast()
  const confirm = useConfirm()
  const errorDetail = useErrorDetail()
  const f = useFmt()
  const canWrite = useCanWrite()
  const [rows, setRows] = useState<PricingRecommendation[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [actionError, setActionError] = useState<unknown>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [holds, setHolds] = useState<Record<string, number> | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const analysed = overview.analysis?.status === 'ok'

  const load = useCallback(() => {
    setError(null)
    listPricingRecommendations('proposed').then(setRows).catch(setError)
  }, [])
  useEffect(() => { if (analysed) load() }, [analysed, load])

  if (!analysed) return <Muted>{t('pricing.rec_needs_analysis')}</Muted>
  if (error) return <ErrorState error={error} onRetry={load} />
  if (!rows) return <LoadingState />

  const generate = async () => {
    setBusy('generate'); setActionError(null)
    try {
      const r = await generatePricingRecommendations()
      setHolds(r.holds)
      addToast(t('pricing.rec_generated', { n: r.created }), '', 'success')
      load(); onChanged()
    } catch (e) { setActionError(e) } finally { setBusy(null) }
  }

  const approve = async (r: PricingRecommendation) => {
    if (overview.settings.write_sale_price) {
      const ok = await confirm({
        title: t('pricing.approve_confirm_title'),
        message: t('pricing.approve_confirm_body', { sku: r.sku, price: f.num(r.recommended_price) }),
        confirmLabel: t('pricing.approve'),
      })
      if (!ok) return
    }
    setBusy(r.id); setActionError(null)
    try {
      const res = await approvePricingRecommendation(r.id)
      addToast(t(res.sale_price_written ? 'pricing.approved_written' : 'pricing.approved_logged', { sku: r.sku }),
        '', 'success')
      load(); onChanged()
    } catch (e) { setActionError(e) } finally { setBusy(null) }
  }

  const dismiss = async (r: PricingRecommendation) => {
    setBusy(r.id); setActionError(null)
    try { await dismissPricingRecommendation(r.id); load(); onChanged() }
    catch (e) { setActionError(e) } finally { setBusy(null) }
  }

  return (
    <div data-tour="pricing.recommendations" style={{ display: 'grid', gap: 12 }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <Muted>{t('pricing.rec_intro')}</Muted>
        {canWrite && (
          <Button variant="primary" size="sm" loading={busy === 'generate'} onClick={generate}>
            {t('pricing.rec_generate')}
          </Button>
        )}
      </div>
      {actionError ? <InlineError error={actionError} onDismiss={() => setActionError(null)} /> : null}
      {holds && Object.keys(holds).length > 0 && (
        <div style={{ fontSize: 12.5, color: C.muted }}>
          <strong>{t('pricing.rec_no_suggestion')}</strong>{' '}
          {Object.entries(holds).map(([code, n]) => `${t(`pricing.code.${code}`)}: ${n}`).join(' · ')}
        </div>
      )}
      {rows.length === 0 ? <Muted>{t('pricing.rec_empty')}</Muted> : (
        <Scroll>
          <table style={tableCss}>
            <thead><tr>
              <th style={th}>{t('pricing.col_sku')}</th><th style={th}>{t('pricing.col_action')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_current')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_suggested')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_margin_delta', { days: rows[0].payload.result.horizon_days ?? 30 })}</th>
              <th style={th}>{t('pricing.col_why')}</th><th style={th} />
            </tr></thead>
            <tbody>
              {rows.map(r => {
                const res = r.payload.result, inp = r.payload.inputs
                const lo = res.delta_if_elasticity_low?.margin, hi = res.delta_if_elasticity_high?.margin
                return (
                  <Fragment key={r.id}>
                    <tr>
                      <td style={td}>
                        <strong>{r.sku}</strong>
                        <div style={{ display: 'flex', gap: 6, alignItems: 'center', marginTop: 3 }}>
                          {inp.signal && <SignalBadge signal={inp.signal} />}
                          {inp.dead_capital && <Chip tone="warn">{t('pricing.dead_capital')}</Chip>}
                        </div>
                      </td>
                      <td style={td}><Chip tone={r.action === 'promotion' ? 'warn' : r.action === 'raise' ? 'good' : 'muted'}>
                        {t(`pricing.action.${r.action}`)}</Chip></td>
                      <td style={{ ...td, ...num }}>{f.num(r.current_price)}</td>
                      <td style={{ ...td, ...num }}>
                        <strong>{f.num(r.recommended_price)}</strong>
                        <div style={{ fontSize: 11.5, color: C.muted }}>{f.pct(res.change_pct)}</div>
                      </td>
                      <td style={{ ...td, ...num }}>
                        <strong>{f.signed(res.delta?.margin)}</strong>
                        <div style={{ fontSize: 11.5, color: C.muted }}>
                          {t('pricing.range', { low: f.signed(lo, 0), high: f.signed(hi, 0) })}
                        </div>
                      </td>
                      <td style={td}>
                        <button type="button" onClick={() => setOpen(open === r.id ? null : r.id)}
                          style={{ background: 'none', border: 0, color: C.accent, cursor: 'pointer', padding: 0, fontSize: 13 }}>
                          {t(`pricing.code.${res.code}`)}
                        </button>
                      </td>
                      <td style={{ ...td, whiteSpace: 'nowrap' }}>
                        {canWrite && (
                          <>
                            <Button size="sm" variant="primary" loading={busy === r.id} onClick={() => approve(r)}>
                              {t('pricing.approve')}
                            </Button>{' '}
                            <Button size="sm" variant="ghost" disabled={busy === r.id} onClick={() => dismiss(r)}>
                              {t('pricing.dismiss')}
                            </Button>
                          </>
                        )}
                      </td>
                    </tr>
                    {open === r.id && (
                      <tr><td colSpan={7} style={{ ...td, background: C.card, fontSize: 12.5, color: C.muted }}>
                        <div style={{ display: 'grid', gap: 4 }}>
                          <div>{t('pricing.detail_units', {
                            now: f.num(res.current?.units, 0), next: f.num(res.expected?.units, 0),
                            days: res.horizon_days ?? 30 })}</div>
                          <div>{t('pricing.detail_revenue', {
                            now: f.num(res.current?.revenue, 0), next: f.num(res.expected?.revenue, 0) })}</div>
                          <div>{t('pricing.detail_elasticity', {
                            e: f.num(inp.elasticity.elasticity), low: f.num(inp.elasticity.ci_low),
                            high: f.num(inp.elasticity.ci_high) })} ({t(`pricing.source.${inp.elasticity.source ?? 'none'}`)})</div>
                          {res.bounds && <div>{t('pricing.detail_bounds', {
                            low: f.num(res.bounds.low), high: f.num(res.bounds.high),
                            lowRule: t(`pricing.rule.${res.bounds.low_rule}`), highRule: t(`pricing.rule.${res.bounds.high_rule}`) })}</div>}
                          {res.coverage_days_now != null && res.coverage_days_new != null && (
                            <div>{t('pricing.detail_coverage', {
                              now: f.num(res.coverage_days_now, 0), next: f.num(res.coverage_days_new, 0) })}</div>)}
                          {res.promotion_days ? <div>{t('pricing.detail_promo_days', { days: res.promotion_days })}</div> : null}
                          {res.extrapolated && <div style={{ color: C.warn }}>{t('pricing.detail_extrapolated')}</div>}
                          <div>{t('pricing.detail_sources', {
                            price: t(`pricing.price_source.${inp.price_source ?? 'none'}`),
                            demand: t(`pricing.baseline_source.${inp.baseline_source ?? 'none'}`) })}</div>
                        </div>
                      </td></tr>
                    )}
                  </Fragment>
                )
              })}
            </tbody>
          </table>
        </Scroll>
      )}
    </div>
  )
}
