'use client'
// "Advice for today" on /compras: what the company's data says beyond the
// per-product cards — a late order that carries a red product, where the
// overstock money sits, a supplier slowing down under products at risk, a sync
// that stopped feeding the forecast (backend/advice/candidates.py).
//
// Items the screen already shows in its own panels (the late-orders list, the
// demand-peak cards, the uncounted line, the "data is blind" banner) arrive
// flagged `shown_on_compras` and are left out here: they exist for the digest.
//
// The rule-based version says so, and why. That is the state most companies
// see first, and a panel that looked identical either way would present rules
// as the AI's judgement.
import Link from 'next/link'
import { useCallback, useEffect, useState } from 'react'
import { ArrowRight, Lightbulb, RefreshCw } from 'lucide-react'
import { getAdvice } from '@/lib/api'
import type { AdviceResponse } from '@/lib/types'
import { useLanguage } from '@/contexts/LanguageContext'
import { adviceActionLabel, adviceItemText, adviceReasonText } from './adviceCopy'

const DOT: Record<string, string> = {
  critical: '#C0504D',
  warning: '#B7791F',
  info: 'var(--dim)',
}

export default function AdvicePanel({ enabled, compact = false }: {
  /** False until the screen has a forecast to advise on. */
  enabled: boolean
  compact?: boolean
}) {
  const { t, lang } = useLanguage()
  const [data, setData] = useState<AdviceResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)

  const load = useCallback(() => {
    setLoading(true)
    setFailed(false)
    getAdvice(lang)
      .then(setData)
      .catch(() => { setData(null); setFailed(true) })
      .finally(() => setLoading(false))
  }, [lang])

  useEffect(() => { if (enabled) load() }, [enabled, load])

  if (!enabled || (data && !data.has_forecast)) return null

  const items = (data?.items ?? []).filter(i => !i.shown_on_compras)
  const anyAi = items.some(i => i.source === 'ai')
  const rulesOnly = !!data && items.length > 0 && !anyAi

  return (
    <section
      data-tour="hoy.advice"
      aria-busy={loading}
      style={{
        border: '1px solid var(--border)', borderRadius: 12, background: 'var(--surface)',
        padding: compact ? '12px 14px' : '16px 18px', marginBottom: compact ? 14 : 32, minWidth: 0,
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Lightbulb size={15} color="var(--dim)" aria-hidden />
        <h2 style={{ fontSize: 14, fontWeight: 700, margin: 0 }}>{t('advice.title')}</h2>
        {items.length > 0 && (
          <span style={{
            fontSize: 11, color: 'var(--dim)', border: '1px solid var(--border)',
            borderRadius: 20, padding: '1px 8px',
          }}>
            {anyAi ? t('advice.badge_ai') : t('advice.badge_rules')}
          </span>
        )}
      </div>
      {!compact && (
        <p style={{ fontSize: 12, color: 'var(--dim)', margin: '4px 0 0' }}>{t('advice.subtitle')}</p>
      )}

      {loading && !data && (
        <p style={{ fontSize: 13, color: 'var(--dim)', margin: '12px 0 0' }}>{t('advice.loading')}</p>
      )}

      {failed && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
          <span style={{ fontSize: 13, color: 'var(--dim)' }}>{t('advice.error')}</span>
          <button
            type="button" onClick={load}
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, fontWeight: 600,
              border: '1px solid var(--border)', borderRadius: 8, padding: '4px 10px',
              background: 'var(--surface-2)', color: 'var(--text)', cursor: 'pointer',
            }}
          >
            <RefreshCw size={12} aria-hidden /> {t('advice.retry')}
          </button>
        </div>
      )}

      {data && items.length === 0 && (
        // Two different empties: everything worth saying is already on this
        // screen (hidden here so it is not said twice), or there is nothing to
        // say at all. "It is in the order cards" was printed for both, also to
        // a company with no stock and therefore no cards.
        <p style={{ fontSize: 13, color: 'var(--dim)', margin: '12px 0 0' }}>
          {(data.items ?? []).length > 0 ? t('advice.empty_shown_above') : t('advice.empty_nothing')}
        </p>
      )}

      {data?.summary && anyAi && (
        <p style={{ fontSize: 13, fontWeight: 600, margin: '12px 0 0', lineHeight: 1.5 }}>{data.summary}</p>
      )}

      {items.length > 0 && (
        <ul style={{ listStyle: 'none', margin: '12px 0 0', padding: 0, display: 'flex', flexDirection: 'column', gap: 12 }}>
          {items.map(item => (
            <li key={`${item.code}-${item.text_code}-${JSON.stringify(item.params)}`}
                style={{ display: 'flex', gap: 10, alignItems: 'flex-start', minWidth: 0 }}>
              <span aria-hidden style={{
                width: 7, height: 7, borderRadius: '50%', background: DOT[item.severity] ?? DOT.info,
                flexShrink: 0, marginTop: 7,
              }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <p style={{ fontSize: 13, lineHeight: 1.55, margin: 0, overflowWrap: 'anywhere' }}>
                  {adviceItemText(t, item, lang)}
                  {anyAi && item.source === 'rules' && (
                    <span style={{ fontSize: 10, color: 'var(--dim)', marginLeft: 6 }}>
                      ({t('advice.item_rules_tag')})
                    </span>
                  )}
                </p>
                <Link
                  href={item.action.route}
                  style={{
                    display: 'inline-flex', alignItems: 'center', gap: 4, marginTop: 4,
                    fontSize: 12, fontWeight: 600, color: 'var(--accent)', textDecoration: 'none',
                    minHeight: compact ? 32 : undefined,
                  }}
                >
                  {adviceActionLabel(t, item.action.code)} <ArrowRight size={12} aria-hidden />
                </Link>
              </div>
            </li>
          ))}
        </ul>
      )}

      {rulesOnly && data?.reason && (
        <p style={{ fontSize: 11, color: 'var(--dim)', margin: '12px 0 0', lineHeight: 1.5 }}>
          {adviceReasonText(t, data.reason)}
        </p>
      )}
      {anyAi && (data?.replaced ?? 0) > 0 && (
        <p style={{ fontSize: 11, color: 'var(--dim)', margin: '12px 0 0', lineHeight: 1.5 }}>
          {t('advice.partial_note', { n: data!.replaced })}
        </p>
      )}
    </section>
  )
}
