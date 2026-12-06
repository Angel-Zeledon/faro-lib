'use client'
// One production dataset: its settings, the analysis button, and the result.
import { useCallback, useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { InlineError, LoadingState } from '@/components/ui/States'
import Card from '@/components/ui/Card'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import {
  analyzeQuality, deleteQualityDataset, getQualityAnalysis, isApiError, updateQualitySettings,
  type QualityAnalysis, type QualityDataset,
} from '@/lib/api'
import { getUser } from '@/lib/auth'
import { UserFacingError } from '@/lib/userFacingError'
import AnalysisView from './AnalysisView'

const input = { padding: '6px 8px', borderRadius: 8, border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)', fontSize: 13, width: 110 } as const

export default function DatasetView({ dataset, onChanged, onDeleted }: {
  dataset: QualityDataset; onChanged: () => void; onDeleted: () => void
}) {
  const { t } = useLanguage()
  const confirm = useConfirm()
  const canWrite = ['admin', 'analyst'].includes(getUser()?.role ?? '')
  const [analysis, setAnalysis] = useState<QualityAnalysis | null>(null)
  const [target, setTarget] = useState(dataset.target_scrap_pct?.toString() ?? '')
  const [baseline, setBaseline] = useState(dataset.baseline_runs?.toString() ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  const load = useCallback(() => {
    setAnalysis(null); setError(null)
    getQualityAnalysis(dataset.id).then(setAnalysis).catch(setError)
  }, [dataset.id])
  useEffect(() => { load() }, [load])
  useEffect(() => {
    setTarget(dataset.target_scrap_pct?.toString() ?? ''); setBaseline(dataset.baseline_runs?.toString() ?? '')
  }, [dataset.id, dataset.target_scrap_pct, dataset.baseline_runs])

  const run = async () => {
    // A typo used to reach the backend as NaN, which JSON sends as null: "3,5%"
    // or "abc" silently CLEARED the target and the analysis ran without one.
    const num = (s: string) => (s.trim() === '' ? null : Number(s.trim().replace(/\s*%$/, '').replace(',', '.')))
    const targetPct = num(target), baselineRuns = num(baseline)
    if (targetPct != null && !(Number.isFinite(targetPct) && targetPct >= 0 && targetPct <= 100)) {
      setError(new UserFacingError(t('quality.set_target_invalid'))); return
    }
    if (baselineRuns != null && !(Number.isInteger(baselineRuns) && baselineRuns >= 5 && baselineRuns <= 5000)) {
      setError(new UserFacingError(t('quality.set_baseline_invalid'))); return
    }
    setBusy(true); setError(null)
    try {
      await updateQualitySettings(dataset.id, { target_scrap_pct: targetPct, baseline_runs: baselineRuns })
      setAnalysis(await analyzeQuality(dataset.id)); onChanged()
    } catch (e) {
      // A refusal is stored and shown where the analysis would be; printing it a
      // second time above it said the same sentence twice.
      const stored = await getQualityAnalysis(dataset.id).catch(() => null)
      if (stored) setAnalysis(stored)
      if (!(stored?.status === 'refused' && isApiError(e) && e.code === stored.refusal_code)) setError(e)
    } finally { setBusy(false) }
  }
  const remove = async () => {
    if (!(await confirm({ title: t('quality.delete_title'), message: t('quality.delete_message', { name: dataset.name }), danger: true }))) return
    try { await deleteQualityDataset(dataset.id); onDeleted() } catch (e) { setError(e) }
  }

  const rejected = Object.entries(dataset.rejected ?? {})
  return (
    <div style={{ display: 'grid', gap: 14 }}>
      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 17 }}>{dataset.name}</h2>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--muted)' }}>
              {t('quality.ds_summary', { runs: dataset.run_count, params: dataset.parameters.length, source: t(`quality.source_${dataset.source_kind}`) })}
            </p>
            {rejected.length > 0 && (
              <p style={{ margin: '4px 0 0', fontSize: 12.5, color: '#B7791F' }}>
                {t('quality.ds_rejected', { list: rejected.map(([k, n]) => `${t(`quality.reject_${k}`)}: ${n}`).join(', ') })}
              </p>
            )}
          </div>
          {canWrite && <div><button type="button" className="btn" onClick={remove} disabled={busy}>{t('quality.delete')}</button></div>}
        </div>
        {canWrite && (
          <div style={{ display: 'flex', gap: 14, flexWrap: 'wrap', alignItems: 'flex-end', marginTop: 14 }} data-tour="quality.settings">
            <label style={{ display: 'grid', gap: 3, fontSize: 12.5 }}>
              <span>{t('quality.set_target')}</span>
              <input value={target} onChange={e => setTarget(e.target.value)} inputMode="decimal" style={input} placeholder="3.5" />
            </label>
            <label style={{ display: 'grid', gap: 3, fontSize: 12.5 }}>
              <span>{t('quality.set_baseline')}</span>
              <input value={baseline} onChange={e => setBaseline(e.target.value)} inputMode="numeric" style={input} placeholder={t('quality.set_auto')} />
            </label>
            <button type="button" className="btn" onClick={run} disabled={busy} data-tour="quality.analyze"
              style={{ background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }}>
              {busy ? t('quality.analyzing') : analysis?.status === 'ok' ? t('quality.reanalyze') : t('quality.analyze')}
            </button>
          </div>
        )}
        <p style={{ margin: '8px 0 0', fontSize: 12, color: 'var(--muted)' }}>{t('quality.set_hint')}</p>
      </Card>

      {error != null && <InlineError error={error} onDismiss={() => setError(null)} />}
      {!analysis && error == null && <LoadingState />}
      {analysis?.status === 'none' && <Card><p style={{ margin: 0, fontSize: 13.5 }}>{t('quality.not_analyzed')}</p></Card>}
      {analysis?.status === 'refused' && (
        <Card><p role="alert" style={{ margin: 0, fontSize: 13.5 }}>{t(`errors.${analysis.refusal_code}`, analysis.refusal_params ?? {})}</p></Card>
      )}
      {analysis?.status === 'ok' && <AnalysisView datasetId={dataset.id} analysis={analysis} />}
    </div>
  )
}
