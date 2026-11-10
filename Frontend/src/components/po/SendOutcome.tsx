'use client'
/**
 * The outcome of sending an order to its suppliers, as the /compras panel and
 * phone sheet show it: a headline, then one line per supplier. The wording is
 * `describePOSend`'s, shared with the order row in /pedidos, so no screen can
 * say something the response did not.
 */
import type { SendPOResult } from '@/lib/types'
import { describePOSend } from '@/lib/poSendOutcome'
import { useLanguage } from '@/contexts/LanguageContext'

export default function SendOutcome({ result, fontSize = 12 }: {
  result: SendPOResult
  fontSize?: number
}) {
  const { t } = useLanguage()
  const out = describePOSend(result, t)
  const line = { fontSize, color: 'var(--muted)' } as const
  return (
    <div role="status" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      <div style={{ fontSize: fontSize + 1, fontWeight: 600, color: out.ok ? '#2E8B62' : '#C0504D' }}>
        {out.headline}
      </div>
      {out.suppliers.map((s, idx) => (
        <div key={`${s.supplier}-${idx}`} style={line}>
          {s.supplier}: {s.text}
        </div>
      ))}
      {out.unresolved && <div style={line}>{out.unresolved}</div>}
      {out.linkNote && <div style={line}>{out.linkNote}</div>}
    </div>
  )
}
