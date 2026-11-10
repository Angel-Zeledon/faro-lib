'use client'
// "Why this number, and what to do" for one product (backend/advice/sku.py).
//
// Asked for on demand, not on every product click: the explanation reads the
// whole stock signal and may call the model, and a buyer scrolling through the
// list should not pay for that on each row. Once asked, the backend caches it
// until the product's facts change.
//
// The rule-based version is the product's own reasoning — the reorder sentence
// /compras shows under "why", then where the quantity comes from, the caveats
// and the next step — and it says that it is the rule-based version, and why.
import Link from 'next/link'
import { useEffect, useState } from 'react'
import { ArrowRight, MessageSquareText } from 'lucide-react'
import { explainSku } from '@/lib/api'
import type { ForecastExplanation } from '@/lib/types'
import { useLanguage } from '@/contexts/LanguageContext'
import { renderExplanation, type ExplanationParams } from '@/lib/explanationCopy'
import { adviceActionLabel, adviceReasonText, skuLineText } from './adviceCopy'

export default function SkuExplanation({ sessionId, sku }: { sessionId: string; sku: string }) {
  const { t, lang } = useLanguage()
  const [data, setData] = useState<ForecastExplanation | null>(null)
  const [loading, setLoading] = useState(false)
  const [failed, setFailed] = useState(false)

  // Another product (or session, or language) is another explanation.
  useEffect(() => { setData(null); setFailed(false) }, [sessionId, sku, lang])

  function load() {
    setLoading(true)
    setFailed(false)
    explainSku(sessionId, sku, lang)
      .then(setData)
      .catch(() => setFailed(true))
      .finally(() => setLoading(false))
  }

  const why = data && data.source !== 'ai'
    ? renderExplanation(t, data.explanation_code, data.explanation_params as ExplanationParams | null, null)
    : ''

  return (
    <div data-tour="skus.explain" style={{ padding: '10px 16px', borderBottom: '1px solid var(--border)' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <MessageSquareText size={14} color="var(--dim)" aria-hidden />
        <span style={{ fontSize: 13, fontWeight: 600 }}>{t('advice.sku.title')}</span>
        {data && (
          <span style={{
            fontSize: 11, color: 'var(--dim)', border: '1px solid var(--border)',
            borderRadius: 20, padding: '1px 8px',
          }}>
            {data.source === 'ai' ? t('advice.badge_ai') : t('advice.badge_rules')}
          </span>
        )}
        {!data && (
          <button
            type="button" onClick={load} disabled={loading}
            style={{
              marginLeft: 'auto', fontSize: 12, fontWeight: 600, borderRadius: 8, padding: '5px 12px',
              border: '1px solid var(--border)', background: 'var(--surface-2)', color: 'var(--text)',
              cursor: loading ? 'default' : 'pointer', minHeight: 32,
            }}
          >
            {loading ? t('advice.sku.loading') : t('advice.sku.explain')}
          </button>
        )}
      </div>

      {failed && (
        <p role="alert" style={{ fontSize: 12, color: 'var(--dim)', margin: '8px 0 0' }}>{t('advice.sku.error')}</p>
      )}

      {data && (
        <div style={{ marginTop: 8, display: 'flex', flexDirection: 'column', gap: 6 }}>
          {data.source === 'ai' ? (
            <p style={{ fontSize: 13, lineHeight: 1.55, margin: 0, whiteSpace: 'pre-line' }}>{data.explanation}</p>
          ) : (
            <>
              {why && <p style={{ fontSize: 13, lineHeight: 1.55, margin: 0 }}>{why}</p>}
              {data.lines.map(line => (
                <p key={line.code} style={{
                  fontSize: 13, lineHeight: 1.55, margin: 0,
                  fontWeight: line.code.startsWith('do_') ? 600 : 400,
                }}>
                  {skuLineText(t, line, lang)}
                </p>
              ))}
              <p style={{ fontSize: 11, color: 'var(--dim)', margin: '2px 0 0', lineHeight: 1.5 }}>
                {data.reason === 'unverified' && data.unverified.length > 0
                  ? t('advice.sku.unverified', { numbers: data.unverified.join(', ') })
                  : adviceReasonText(t, data.reason)}
              </p>
            </>
          )}
          {data.action && (
            <Link href={data.action.route} style={{
              display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, fontWeight: 600,
              color: 'var(--accent)', textDecoration: 'none', alignSelf: 'flex-start',
            }}>
              {adviceActionLabel(t, data.action.code)} <ArrowRight size={12} aria-hidden />
            </Link>
          )}
        </div>
      )}
    </div>
  )
}
