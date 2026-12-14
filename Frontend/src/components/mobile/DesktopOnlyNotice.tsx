'use client'
import { useEffect, useState } from 'react'
import { usePathname } from 'next/navigation'
import Link from 'next/link'
import { Monitor, X, ArrowRight } from 'lucide-react'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import { useLanguage } from '@/contexts/LanguageContext'

/**
 * "Esta vista está pensada para computadora."
 *
 * Only the routes in MOBILE_READY have a screen built for a phone. Every other
 * page is a dense table laid out with fixed inline widths, and on a 390px
 * viewport it does not degrade — it breaks. Saying so costs one line and is the
 * honest move; the alternative is letting someone in a warehouse wrestle a
 * table that was never going to work, and conclude the product is broken.
 *
 * It names a screen that DOES work, so the notice is a way out rather than an
 * apology, and it is dismissible for the session — a warning that cannot be
 * silenced becomes furniture people stop reading.
 */

/** Routes with a real narrow-screen implementation.
 *  `/compras` (formerly `/hoy`) has a dedicated narrow layout — see
 *  app/compras/HoyMobile.tsx. `/pedidos` earned its place here because
 *  registering a delivery is warehouse work — see app/pedidos/PedidosMobile.tsx.
 *  `/mensajes` switches between a conversation list and a single thread with
 *  a back button on a narrow screen — see app/mensajes/MessagesMobile.tsx —
 *  rather than laying out a two-pane table. `/asistente` is a chat app on a
 *  phone — see app/asistente/AssistantMobile.tsx. */
export const MOBILE_READY = [
  '/compras',
  '/pedidos',
  '/mensajes',
  '/asistente',
  // Cards per SKU, detail + editor + stock count in sheets (app/inventario/InventoryMobile.tsx).
  '/inventario',
  // Setup gaps as cards with inline boxes; semáforo rules save from a sticky bar.
  '/configurar-inventario',
  // Built for the phone first: camera scanning, big stepper, offline queue.
  '/conteo-fisico',
  // Supplier cards + detail/form sheets; also covers /proveedores/scorecard (cards).
  '/proveedores',
  // Upload wizard: stacked mapping, sticky confirm, wrapping step bar.
  '/ventas',
  // Source list ⇄ full-screen source detail; result sets as record cards.
  '/archivos',
  '/pronosticos',   // app/pronosticos/PronosticosMobile.tsx — list, then one SKU
  '/impacto',       // cards for the monthly table, month detail in a sheet
  '/historial',     // runs as cards; rename/delete/open in a sheet
  '/actividad',     // full-width filters, thumb-sized "show more"
  '/escenarios',    // rules as cards, stepped rule sheet, sticky "Simular"
  '/configuracion', // the settings hub is a grouped list on a phone
  '/usuarios',
  '/mi-cuenta',
  '/automatizacion',
  '/api',
  '/instalacion',
  '/modelo-ia',     // one column of cards and a form; built at 390 px
]

/** Does `path` have a real phone layout? Links that lead from a phone screen
 *  into one that does not use this to say so BEFORE the tap (see
 *  AssumptionsBanner on /compras), and stop saying it the day a screen is
 *  added above — no second list to keep in step. */
export function isMobileReady(path: string): boolean {
  return MOBILE_READY.some(p => path === p || path.startsWith(`${p}/`))
}

const DISMISS_KEY = 'fp_mobile_notice_dismissed'

export default function DesktopOnlyNotice() {
  // Phone tier only: a tablet has room for the tables, so it never says "for a computer".
  // Retired with the last desktop-only screen (Task 27).
  const narrow = useBreakpoint() === 'phone'
  const path   = usePathname()
  const { t }  = useLanguage()
  const [dismissed, setDismissed] = useState(true)

  // Read after mount, same reason as `useIsNarrow`: sessionStorage does not
  // exist while the page is being rendered on the server.
  useEffect(() => {
    setDismissed(sessionStorage.getItem(DISMISS_KEY) === '1')
  }, [])

  if (!narrow || dismissed) return null
  if (isMobileReady(path)) return null

  function dismiss() {
    sessionStorage.setItem(DISMISS_KEY, '1')
    setDismissed(true)
  }

  return (
    <div
      role="status"
      style={{
        display: 'flex', alignItems: 'flex-start', gap: 10,
        margin: '0 0 14px', padding: '11px 12px', borderRadius: 10,
        background: 'var(--surface-2)', border: '1px dashed var(--border)',
      }}
    >
      <Monitor size={16} color="var(--muted)" style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontSize: 12.5, color: 'var(--text)', lineHeight: 1.5 }}>
          {t('mobile.desktop_only_notice') === 'mobile.desktop_only_notice'
            ? 'This screen is designed for a computer. On a phone the table will not fit.'
            : t('mobile.desktop_only_notice')}
        </div>
        <Link
          href="/compras"
          style={{
            display: 'inline-flex', alignItems: 'center', gap: 4, marginTop: 6,
            fontSize: 12, fontWeight: 700, color: 'var(--accent)', textDecoration: 'none',
          }}
        >
          {t('mobile.desktop_only_cta') === 'mobile.desktop_only_cta'
            ? 'Go to what to order today'
            : t('mobile.desktop_only_cta')}
          <ArrowRight size={12} aria-hidden="true" />
        </Link>
      </div>
      <button
        onClick={dismiss}
        aria-label={t('common.close')}
        style={{
          all: 'unset', boxSizing: 'border-box', cursor: 'pointer',
          width: 32, height: 32, flexShrink: 0,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          color: 'var(--dim)',
        }}
      >
        <X size={15} aria-hidden="true" />
      </button>
    </div>
  )
}
