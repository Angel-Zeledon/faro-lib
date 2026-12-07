'use client'
/**
 * Calidad y merma: the optional `quality` module. Production runs in (a file or
 * the company's own SQL sources), a model of scrap against the process
 * parameters, process-control limits and the lot effect out.
 *
 * Off by default: while the module is off the backend answers 409
 * `module_not_enabled` and this screen says so, with the way to switch it on.
 */
import { useCallback, useEffect, useState } from 'react'
import { Factory } from 'lucide-react'

import { useLanguage } from '@/contexts/LanguageContext'
import { EmptyState, ErrorState, LoadingState } from '@/components/ui/States'
import Button from '@/components/ui/Button'
import { isApiError, listQualityDatasets, type QualityDataset } from '@/lib/api'
import { getUser } from '@/lib/auth'
import DatasetView from '@/components/modules/quality/DatasetView'
import ImportWizard from '@/components/modules/quality/ImportWizard'

export default function QualityPage() {
  const { t } = useLanguage()
  const canWrite = ['admin', 'analyst'].includes(getUser()?.role ?? '')
  const isAdmin = getUser()?.role === 'admin'
  const [items, setItems] = useState<QualityDataset[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [importing, setImporting] = useState(false)

  const load = useCallback((pick?: string) => {
    setError(null)
    listQualityDatasets().then(list => {
      setItems(list)
      setSelected(cur => pick ?? (cur && list.some(d => d.id === cur) ? cur : list[0]?.id ?? null))
    }).catch(setError)
  }, [])
  useEffect(() => { load() }, [load])

  if (isApiError(error) && error.code === 'module_not_enabled') {
    return (
      <EmptyState icon={<Factory size={22} />} title={t('quality.off_title')} body={t('errors.module_not_enabled')}
        actions={isAdmin ? [{ label: t('quality.off_action'), href: '/configuracion#modules', variant: 'primary' }] : undefined} />
    )
  }
  if (error) return <ErrorState error={error} onRetry={() => load()} />
  if (!items) return <LoadingState />

  const current = items.find(d => d.id === selected) ?? null
  return (
    <div style={{ display: 'grid', gap: 16 }}>
      <p style={{ margin: 0, fontSize: 12, color: 'var(--dim)' }}>{t('quality.page_subtitle')}</p>

      {importing ? (
        <ImportWizard onCancel={() => setImporting(false)} onImported={d => { setImporting(false); load(d.id) }} />
      ) : items.length === 0 ? (
        <EmptyState icon={<Factory size={22} />} title={t('quality.empty_title')} body={t('quality.empty_body')}
          bullets={[t('quality.empty_b1'), t('quality.empty_b2'), t('quality.empty_b3')]}
          actions={canWrite ? [{ label: t('quality.import_btn'), onClick: () => setImporting(true), variant: 'primary', opens: true }] : undefined} />
      ) : (
        <>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }} data-tour="quality.datasets">
            <label style={{ fontSize: 13, display: 'flex', gap: 8, alignItems: 'center' }}>
              <span>{t('quality.dataset')}</span>
              <select value={selected ?? ''} onChange={e => setSelected(e.target.value)}
                style={{ padding: '6px 8px', borderRadius: 8, border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)', fontSize: 13 }}>
                {items.map(d => <option key={d.id} value={d.id}>{d.name} ({d.run_count})</option>)}
              </select>
            </label>
            {canWrite && <Button type="button" size="sm" onClick={() => setImporting(true)}>{t('quality.import_btn')}</Button>}
          </div>
          {current && <DatasetView key={current.id} dataset={current} onChanged={() => load()} onDeleted={() => { setSelected(null); load() }} />}
        </>
      )}
    </div>
  )
}
