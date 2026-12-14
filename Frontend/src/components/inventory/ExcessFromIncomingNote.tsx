'use client'
import { PackageX } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'

/**
 * "Exceso proyectado por OC en camino — revisa reducir o cancelar la OC".
 *
 * The semáforo judges SOBRESTOCK on the inventory position (shelf + what lands
 * within the protection interval). When the shelf alone is NOT overstocked,
 * the excess is an order still on its way — the buyer can reduce or cancel it
 * — and calling it shelf overstock would send them to look for stock that is
 * not there (supply-chain audit 2026-12-13, R-1). Renders nothing otherwise.
 */
export function ExcessFromIncomingNote({ show, size = 11 }: { show?: boolean; size?: number }) {
  const { t } = useLanguage()
  if (!show) return null
  return (
    <span style={{
      display: 'flex', alignItems: 'flex-start', gap: 4, marginTop: 3,
      fontSize: size, color: 'var(--signal-overstock-fg, var(--muted))', lineHeight: 1.4,
      overflowWrap: 'anywhere',
    }}>
      <PackageX size={size + 1} aria-hidden="true" style={{ flexShrink: 0, marginTop: 1 }} />
      <span>{t('inventory.excess_from_incoming')}</span>
    </span>
  )
}
