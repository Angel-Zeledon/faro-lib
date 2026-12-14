'use client'
/**
 * What the company's service level means: per order cycle (the default, the
 * calculation StockAI always used) or fill rate (share of the units customers
 * ask for that are served from stock).
 *
 * One company-wide choice. It resizes every safety stock, so it is saved only
 * when a person picks the other option, and only analysts and admins can.
 * A viewer sees the current choice, read-only.
 */
import { useCallback, useEffect, useState } from 'react'

import Spinner from '@/components/ui/Spinner'
import { useErrorDetail } from '@/components/ui/States'
import { useToast } from '@/contexts/ToastContext'
import { useLanguage } from '@/contexts/LanguageContext'
import { getServiceTarget, saveServiceTarget } from '@/lib/api'
import { getUser } from '@/lib/auth'
import type { ServiceTarget, ServiceTargetState } from '@/lib/types'

const OPTIONS: { value: ServiceTarget; label: string; help: string }[] = [
  { value: 'cycle', label: 'inventory.service_target_cycle_label', help: 'inventory.service_target_cycle_help' },
  { value: 'fill_rate', label: 'inventory.service_target_fill_rate_label', help: 'inventory.service_target_fill_rate_help' },
]

export default function ServiceTargetPanel() {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const { addToast } = useToast()
  const role = getUser()?.role
  const canEdit = role === 'admin' || role === 'analyst'

  const [state, setState] = useState<ServiceTargetState | null>(null)
  const [loadFailed, setLoadFailed] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    try {
      setState(await getServiceTarget({ silent: true }))
      setLoadFailed(false)
    } catch {
      setLoadFailed(true)
    }
  }, [])
  useEffect(() => { void load() }, [load])

  async function choose(value: ServiceTarget) {
    if (!canEdit || busy || !state) return
    // Re-picking the effective value still records it as the company's own
    // choice when nobody had chosen; otherwise there is nothing to save.
    if (value === state.service_target && state.source === 'global') return
    setBusy(true)
    setError(null)
    try {
      setState(await saveServiceTarget(value))
      addToast(t('inventory.service_target_saved'), '', 'success', { quiet: true })
    } catch (e) {
      setError(errorDetail(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section style={sectionStyle} id="nivel-servicio-definicion">
      <h2 style={titleStyle}>{t('inventory.service_target_title')}</h2>
      {!state ? (
        loadFailed
          ? <p style={{ fontSize: 13, color: 'var(--dim)', margin: '6px 0 0' }}>{t('inventory.service_target_load_failed')}</p>
          : <div style={{ textAlign: 'center' }}><Spinner size={18} /></div>
      ) : (
        <>
          <p style={{ fontSize: 13, color: 'var(--muted)', margin: '6px 0 12px', lineHeight: 1.6, maxWidth: 760 }}>
            {t('inventory.service_target_intro')}
          </p>
          <div role="radiogroup" aria-label={t('inventory.service_target_title')}
               style={{ display: 'flex', flexDirection: 'column', gap: 8, maxWidth: 760 }}>
            {OPTIONS.map(o => {
              const selected = state.service_target === o.value
              return (
                <label key={o.value} data-testid={`service-target-${o.value}`} style={{
                  display: 'flex', gap: 10, alignItems: 'flex-start', padding: '10px 12px',
                  border: `1px solid ${selected ? 'var(--accent)' : 'var(--border)'}`, borderRadius: 9,
                  cursor: canEdit && !busy ? 'pointer' : 'default',
                  background: selected ? 'color-mix(in srgb, var(--accent) 6%, transparent)' : 'transparent',
                }}>
                  <input
                    type="radio" name="service-target" value={o.value}
                    checked={selected} disabled={!canEdit || busy}
                    onChange={() => void choose(o.value)}
                    style={{ marginTop: 3 }}
                  />
                  <span>
                    <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)' }}>{t(o.label)}</span>
                    <span style={{ display: 'block', fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5, marginTop: 2 }}>
                      {t(o.help)}
                    </span>
                  </span>
                </label>
              )
            })}
          </div>
          {state.source === 'default' && (
            <p style={{ fontSize: 12, color: 'var(--dim)', margin: '8px 0 0' }}>{t('inventory.service_target_default_note')}</p>
          )}
          {busy && <div style={{ marginTop: 8 }}><Spinner size={14} /></div>}
          {error && <p role="alert" style={{ fontSize: 13, color: 'var(--red, #c0392b)', margin: '8px 0 0' }}>{error}</p>}
        </>
      )}
    </section>
  )
}

const sectionStyle: React.CSSProperties = {
  border: '1px solid var(--border)', borderRadius: 12,
  background: 'var(--surface)', padding: '18px 20px',
}
const titleStyle: React.CSSProperties = { fontSize: 15, fontWeight: 700, color: 'var(--text)', margin: 0 }
