'use client'
// Configuración › Módulos opcionales: the three optional modules
// (backend/modules/), each off until an administrator switches it on. Others
// see which ones the company uses and that only an administrator decides.
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Factory, Handshake, Tags } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { listModules, setModule, type ModuleKey, type ModuleState } from '@/lib/api'
import { getUser } from '@/lib/auth'

const ICONS: Record<ModuleKey, typeof Factory> = { quality: Factory, procurement: Handshake, pricing: Tags }

export default function OptionalModulesCard() {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const admin = getUser()?.role === 'admin'
  const [mods, setMods] = useState<ModuleState[] | null>(null)
  const [busy, setBusy] = useState<ModuleKey | null>(null)
  const [err, setErr] = useState<string | null>(null)

  useEffect(() => { listModules().then(setMods).catch(e => setErr(errorDetail(e))) }, [])

  const flip = async (m: ModuleState) => {
    setBusy(m.key); setErr(null)
    try {
      setMods(await setModule(m.key, !m.enabled))
      // The sidebar reads the same list: a full refresh of its facts happens on
      // the next route change; telling it now keeps the menu in step at once.
      window.dispatchEvent(new Event('stockai:modules-changed'))
    } catch (e) { setErr(errorDetail(e)) } finally { setBusy(null) }
  }

  return (
    <div style={{ padding: '12px 16px' }}>
      <p style={{ margin: '0 0 10px', fontSize: 13, color: 'var(--muted)', lineHeight: 1.5 }}>{t('modules.section_desc')}</p>
      {!admin && <p style={{ margin: '0 0 10px', fontSize: 12.5, color: 'var(--muted)' }}>{t('modules.admin_only')}</p>}
      {err && <p role="alert" style={{ color: 'var(--danger, #B94A4A)', fontSize: 13 }}>{err}</p>}
      <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'grid', gap: 8 }}>
        {(mods ?? []).map(m => {
          const Icon = ICONS[m.key]
          return (
            <li key={m.key} style={{ display: 'flex', gap: 12, alignItems: 'flex-start', padding: '10px 0', borderTop: '1px solid var(--border)' }}>
              <Icon size={18} strokeWidth={1.7} aria-hidden="true" style={{ marginTop: 2, flexShrink: 0 }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
                  {m.enabled
                    ? <Link href={m.route} style={{ fontWeight: 600, fontSize: 14, color: 'var(--text)' }}>{t(`modules.${m.key}.title`)}</Link>
                    : <span style={{ fontWeight: 600, fontSize: 14 }}>{t(`modules.${m.key}.title`)}</span>}
                  <span style={{ fontSize: 12, color: m.enabled ? 'var(--accent)' : 'var(--muted)' }}>
                    {m.enabled ? t('modules.on') : t('modules.off')}
                  </span>
                </div>
                <p style={{ margin: '4px 0 0', fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.45 }}>{t(`modules.${m.key}.desc`)}</p>
                {m.enabled && admin && <p style={{ margin: '4px 0 0', fontSize: 11.5, color: 'var(--muted)' }}>{t('modules.off_keeps_data')}</p>}
              </div>
              {admin && (
                <button type="button" onClick={() => flip(m)} disabled={busy !== null}
                  aria-label={`${m.enabled ? t('modules.switch_off') : t('modules.switch_on')}: ${t(`modules.${m.key}.title`)}`}
                  style={{ flexShrink: 0, padding: '6px 12px', borderRadius: 8, fontSize: 13, cursor: 'pointer',
                    border: '1px solid var(--border)', background: m.enabled ? 'var(--surface)' : 'var(--accent)',
                    color: m.enabled ? 'var(--text)' : '#fff' }}>
                  {m.enabled ? t('modules.switch_off') : t('modules.switch_on')}
                </button>
              )}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
