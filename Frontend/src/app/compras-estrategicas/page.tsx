'use client'
/**
 * Strategic purchasing and supplier negotiation (optional module `procurement`).
 * Reached from the sidebar once an administrator switches the module on; with it
 * off the screen says so and points at where to switch it on — never blank.
 */
import { useEffect, useState } from 'react'
import Link from 'next/link'

import { listModules } from '@/lib/api'
import { getUser } from '@/lib/auth'
import { useLanguage } from '@/contexts/LanguageContext'
import { ErrorState, LoadingState } from '@/components/ui/States'
import QuotesTab from '@/components/modules/procurement/QuotesTab'
import CompareTab from '@/components/modules/procurement/CompareTab'
import GapsTab from '@/components/modules/procurement/GapsTab'
import ForecastTab from '@/components/modules/procurement/ForecastTab'
import BriefTab from '@/components/modules/procurement/BriefTab'
import { C, Card, Muted } from '@/components/modules/procurement/shared'

type Tab = 'quotes' | 'compare' | 'gaps' | 'forecast' | 'brief'
const TABS: Tab[] = ['quotes', 'compare', 'gaps', 'forecast', 'brief']

export default function ProcurementPage() {
  const { t } = useLanguage()
  const role = getUser()?.role
  const canWrite = role === 'admin' || role === 'analyst'
  const [enabled, setEnabled] = useState<boolean | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [tab, setTab] = useState<Tab>('quotes')

  const load = () => {
    setError(null)
    listModules().then(ms => setEnabled(!!ms.find(m => m.key === 'procurement')?.enabled)).catch(setError)
  }
  useEffect(load, [])

  if (error) return <ErrorState error={error} onRetry={load} />
  if (enabled === null) return <LoadingState />
  if (!enabled) {
    return (
      <div style={{ padding: '22px 26px', maxWidth: 640, margin: '0 auto' }}>
        <Card>
          <p style={{ margin: '0 0 10px', fontSize: 14, color: C.text, lineHeight: 1.6 }}>{t('errors.module_not_enabled')}</p>
          {role === 'admin' && (
            <Link href="/configuracion#modules" style={{ fontSize: 14, fontWeight: 600, color: C.accent }}>
              {t('procurement.go_to_modules')}
            </Link>
          )}
        </Card>
      </div>
    )
  }

  return (
    <div style={{ padding: '22px 26px', maxWidth: 1100, margin: '0 auto' }}>
      <Muted>{t('procurement.intro')}</Muted>
      <div data-tour="proc.tabs" role="tablist" style={{ display: 'flex', gap: 4, flexWrap: 'wrap', borderBottom: `1px solid ${C.border}`, marginBottom: 16 }}>
        {TABS.map(k => (
          <button key={k} role="tab" aria-selected={tab === k} type="button" onClick={() => setTab(k)}
            style={{
              all: 'unset', cursor: 'pointer', padding: '10px 14px', fontSize: 14, fontWeight: tab === k ? 700 : 500,
              color: tab === k ? C.text : C.muted, borderBottom: `2px solid ${tab === k ? C.accent : 'transparent'}`,
            }}>
            {t(`procurement.tab_${k}`)}
          </button>
        ))}
      </div>
      {tab === 'quotes' && <QuotesTab canWrite={canWrite} />}
      {tab === 'compare' && <CompareTab />}
      {tab === 'gaps' && <GapsTab />}
      {tab === 'forecast' && <ForecastTab />}
      {tab === 'brief' && <BriefTab />}
    </div>
  )
}
