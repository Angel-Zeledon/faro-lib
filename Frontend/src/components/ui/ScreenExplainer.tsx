'use client'
/**
 * "What is this screen and how is it used" — for the planning screens a buyer
 * does not meet every day (Impacto, Escenarios, Plan de demanda, Consenso).
 * Owner's request, 2026-11-03: understand what each one is and how to use it.
 *
 * Open the first time, then remembered per screen and per browser. The copy is
 * `guide.<screen>.what`, `.step1..4` and `.example` in translations.ts, so it
 * reads the same in es / en / pt and a missing step simply does not render.
 */
import { useState } from 'react'
import { ChevronDown, HelpCircle } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'

export default function ScreenExplainer({ screen }: { screen: 'impact' | 'scenarios' | 'demand_plan' | 'consensus' | 'precision' }) {
  const { t } = useLanguage()
  const storeKey = `stockai.guide_closed.${screen}`
  const [open, setOpen] = useState(() => {
    try { return localStorage.getItem(storeKey) !== '1' } catch { return true }
  })
  const toggle = () => setOpen(v => {
    try { localStorage.setItem(storeKey, v ? '1' : '0') } catch { /* storage blocked */ }
    return !v
  })
  const k = (part: string) => `screenguide.${screen}.${part}`
  const has = (part: string) => t(k(part)) !== k(part)
  const steps = ['step1', 'step2', 'step3', 'step4'].filter(has)

  return (
    <section aria-label={t('screenguide.title')} style={{
      border: '1px solid var(--border)', borderRadius: 12, background: 'var(--surface)',
      overflow: 'hidden',
    }}>
      <button type="button" onClick={toggle} aria-expanded={open} style={{
        all: 'unset', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 8,
        width: '100%', boxSizing: 'border-box', padding: '11px 14px',
        fontSize: 13, fontWeight: 700, color: 'var(--text)',
      }}>
        <HelpCircle size={15} aria-hidden="true" style={{ color: 'var(--accent)' }} />
        <span style={{ flex: 1 }}>{t('screenguide.title')}</span>
        <ChevronDown size={14} aria-hidden="true" style={{ transform: open ? 'rotate(180deg)' : undefined, transition: 'transform 0.2s', color: 'var(--dim)' }} />
      </button>
      {open && (
        <div style={{ padding: '0 16px 14px', display: 'flex', flexDirection: 'column', gap: 10, fontSize: 13, lineHeight: 1.55 }}>
          <div>
            <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: 0.3, textTransform: 'uppercase', color: 'var(--dim)', marginBottom: 3 }}>{t('screenguide.what_label')}</div>
            <div style={{ color: 'var(--text)' }}>{t(k('what'))}</div>
          </div>
          {steps.length > 0 && (
            <div>
              <div style={{ fontSize: 11, fontWeight: 700, letterSpacing: 0.3, textTransform: 'uppercase', color: 'var(--dim)', marginBottom: 3 }}>{t('screenguide.how_label')}</div>
              <ol style={{ margin: 0, paddingLeft: 20, color: 'var(--text)', display: 'flex', flexDirection: 'column', gap: 4 }}>
                {steps.map(s => <li key={s}>{t(k(s))}</li>)}
              </ol>
            </div>
          )}
          {has('example') && (
            <div style={{ borderLeft: '3px solid var(--accent)', padding: '4px 0 4px 10px', color: 'var(--dim)' }}>
              <strong style={{ color: 'var(--text)' }}>{t('screenguide.example_label')}</strong> {t(k('example'))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
