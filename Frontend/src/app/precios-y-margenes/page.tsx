'use client'
/**
 * Optional module "Precios y márgenes": elasticity, competitor prices, price and
 * promotion suggestions inside guard-rails, a read-only clearance view of dead
 * capital, and a what-if simulator.
 *
 * Off for a company until an administrator switches it on in Configuración
 * (backend answers 409 `module_not_enabled`); then this screen says so and
 * links to where it can be switched on, never a blank page.
 */
import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { Tags } from 'lucide-react'

import { getPricingOverview, isApiError, type PricingOverview } from '@/lib/api'
import { getUser } from '@/lib/auth'
import { useLanguage } from '@/contexts/LanguageContext'
import Spinner from '@/components/ui/Spinner'
import { ErrorState } from '@/components/ui/States'
import Recommendations from '@/components/modules/pricing/Recommendations'
import Clearance from '@/components/modules/pricing/Clearance'
import Elasticity from '@/components/modules/pricing/Elasticity'
import Competitors from '@/components/modules/pricing/Competitors'
import Simulator from '@/components/modules/pricing/Simulator'
import PriceLog from '@/components/modules/pricing/PriceLog'
import Settings from '@/components/modules/pricing/Settings'
import { C } from '@/components/modules/pricing/shared'

const TABS = ['recommendations', 'clearance', 'elasticity', 'competitors', 'simulator', 'log', 'settings'] as const
type Tab = typeof TABS[number]

export default function PricingPage() {
  const { t } = useLanguage()
  const [overview, setOverview] = useState<PricingOverview | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [tab, setTab] = useState<Tab>('recommendations')

  const load = useCallback(() => {
    setError(null)
    getPricingOverview({ silent: true }).then(setOverview).catch(setError)
  }, [])
  useEffect(() => { load() }, [load])

  if (isApiError(error) && error.code === 'module_not_enabled') {
    const admin = getUser()?.role === 'admin'
    return (
      <div style={{ maxWidth: 560, margin: '48px auto', padding: '0 16px', textAlign: 'center' }}>
        <Tags size={28} strokeWidth={1.6} aria-hidden="true" style={{ color: C.dim }} />
        <h1 style={{ fontSize: 18, margin: '10px 0 6px' }}>{t('nav.module_pricing')}</h1>
        <p style={{ color: C.muted, fontSize: 14, lineHeight: 1.5 }}>{t('errors.module_not_enabled')}</p>
        {admin && <Link href="/configuracion#modules" style={{ color: C.accent, fontSize: 14 }}>{t('pricing.go_to_modules')}</Link>}
      </div>
    )
  }
  if (error) return <ErrorState error={error} onRetry={load} />
  if (!overview) return <div style={{ padding: 48, display: 'flex', justifyContent: 'center' }}><Spinner /></div>

  return (
    <div style={{ maxWidth: 1100, margin: '0 auto', padding: '20px 16px 48px' }}>
      <h1 style={{ fontSize: 20, margin: '0 0 4px' }}>{t('pricing.title')}</h1>
      <p style={{ margin: '0 0 14px', fontSize: 13.5, color: C.muted, lineHeight: 1.5 }}>{t('pricing.subtitle')}</p>
      <div role="tablist" data-tour="pricing.tabs"
        style={{ display: 'flex', gap: 4, flexWrap: 'wrap', borderBottom: `1px solid ${C.border}`, marginBottom: 16 }}>
        {TABS.map(k => (
          <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            style={{
              padding: '8px 12px', fontSize: 13, cursor: 'pointer', background: 'none', border: 0,
              borderBottom: `2px solid ${tab === k ? C.accent : 'transparent'}`,
              color: tab === k ? C.text : C.muted, fontWeight: tab === k ? 600 : 400,
            }}>
            {t(`pricing.tab.${k}`)}
            {k === 'recommendations' && overview.open_recommendations > 0 && ` (${overview.open_recommendations})`}
          </button>
        ))}
      </div>
      {tab === 'recommendations' && <Recommendations overview={overview} onChanged={load} />}
      {tab === 'clearance' && <Clearance />}
      {tab === 'elasticity' && <Elasticity overview={overview} onChanged={load} />}
      {tab === 'competitors' && <Competitors onChanged={load} />}
      {tab === 'simulator' && <Simulator overview={overview} />}
      {tab === 'log' && <PriceLog onChanged={load} />}
      {tab === 'settings' && <Settings settings={overview.settings} onChanged={load} />}
    </div>
  )
}
