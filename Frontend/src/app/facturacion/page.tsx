'use client'
/**
 * /facturacion — the plan and its payment, and where Stripe / PayPal send the
 * buyer back to.
 *
 * Coming back from a checkout is NOT the payment being confirmed: the tier
 * only changes when the provider's signed webhook reaches the backend, which
 * is usually seconds and occasionally minutes. So `?checkout=success` shows a
 * "confirming" state and polls /billing/status until the plan is active, and
 * says plainly when it is taking longer — never "done" on the strength of a
 * redirect anybody could type, and never an invitation to pay twice.
 */
import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, Loader2, Info } from 'lucide-react'
import Card from '@/components/ui/Card'
import { useLanguage } from '@/contexts/LanguageContext'
import { useEntitlements } from '@/lib/entitlements'
import { getBillingStatus, type BillingStatus } from '@/lib/api'
import BillingSection from '@/components/billing/BillingSection'

const POLL_MS = 2500
const GIVE_UP_MS = 90_000

type Phase = 'idle' | 'confirming' | 'confirmed' | 'slow' | 'cancelled'

// The checkout's return URL names the plan bought (`&plan=pro|max`). The
// purchase is confirmed when billing has put the tenant on THAT plan — a
// tenant already on Pro who buys Max is not "confirmed" by still being on Pro.
// A return URL without a plan (an older link) accepts either paid plan.
function isPaidByBilling(s: BillingStatus | null, plan: string | null): boolean {
  if (!s || s.tier_source !== 'billing') return false
  if (plan === 'pro' || plan === 'max') return s.tier === plan
  return s.tier === 'pro' || s.tier === 'max'
}

export default function BillingPage() {
  const { t } = useLanguage()
  const { refresh } = useEntitlements()
  const [status, setStatus] = useState<BillingStatus | null>(null)
  const [phase, setPhase] = useState<Phase>('idle')
  const [loadFailed, setLoadFailed] = useState(false)
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null)
  // Read ONCE, into state. The effect below drops the query from the URL;
  // reading it inside the effect meant a second run of the effect (React
  // StrictMode runs every effect twice in development, and any re-run does the
  // same) found no `?checkout=` any more, never polled, and left
  // "Confirming your payment" spinning forever over a plan already active.
  const [{ result, boughtPlan }] = useState<{ result: string | null; boughtPlan: string | null }>(() => {
    if (typeof window === 'undefined') return { result: null, boughtPlan: null }
    const params = new URLSearchParams(window.location.search)
    return { result: params.get('checkout'), boughtPlan: params.get('plan') }
  })

  useEffect(() => {
    let stopped = false
    const started = Date.now()

    async function load(): Promise<BillingStatus | null> {
      try {
        const s = await getBillingStatus({ silent: true })
        if (!stopped) { setStatus(s); setLoadFailed(false) }
        return s
      } catch {
        if (!stopped) setLoadFailed(true)
        return null
      }
    }

    async function poll() {
      const s = await load()
      if (stopped) return
      if (isPaidByBilling(s, boughtPlan)) {
        setPhase('confirmed')
        void refresh()
        return
      }
      if (Date.now() - started >= GIVE_UP_MS) {
        setPhase('slow')
        return
      }
      timer.current = setTimeout(poll, POLL_MS)
    }

    if (result === 'success') {
      setPhase('confirming')
      void poll()
    } else {
      if (result === 'cancelled') setPhase('cancelled')
      void load()
    }
    // Drop the query so a reload does not restart the "confirming" state.
    if (result) window.history.replaceState(null, '', window.location.pathname)
    return () => {
      stopped = true
      if (timer.current) clearTimeout(timer.current)
    }
  }, [refresh, result, boughtPlan])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16, maxWidth: 680 }}>
      {phase !== 'idle' && <ResultNotice phase={phase} tier={status?.tier} />}
      <Card>
        <h2 style={{ margin: '0 0 4px', fontSize: 16, fontWeight: 700, color: 'var(--text)' }}>
          {t('billing.page.title')}
        </h2>
        <p style={{ margin: '0 0 16px', fontSize: 12.5, color: 'var(--dim)' }}>
          {t('billing.page.subtitle')}
        </p>
        {loadFailed && !status ? (
          <p role="alert" style={{ margin: 0, fontSize: 13, color: '#C0504D' }}>
            {t('billing.page.load_failed')}
          </p>
        ) : (
          <BillingSection status={status} />
        )}
      </Card>
    </div>
  )
}

function ResultNotice({ phase, tier }: { phase: Phase; tier?: string }) {
  const { t } = useLanguage()
  const plan = t(`billing.plan.${tier === 'max' ? 'max' : 'pro'}`)
  const tone = phase === 'confirmed' ? 'var(--accent)' : phase === 'slow' ? '#B7791F' : 'var(--border)'
  const Icon = phase === 'confirmed' ? CheckCircle2 : phase === 'confirming' ? Loader2 : Info
  return (
    <div role="status" aria-live="polite" style={{
      display: 'flex', gap: 12, alignItems: 'flex-start',
      padding: '14px 16px', borderRadius: 12,
      background: 'var(--surface)', border: `1px solid ${tone}`,
    }}>
      <Icon
        size={18} aria-hidden="true"
        style={{
          flexShrink: 0, marginTop: 1,
          color: phase === 'confirmed' ? 'var(--accent)' : 'var(--muted)',
          animation: phase === 'confirming' ? 'spin 1s linear infinite' : undefined,
        }}
      />
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--text)' }}>
          {t(`billing.result.${phase}.title`, { plan })}
        </div>
        <p style={{ margin: '3px 0 0', fontSize: 12.5, lineHeight: 1.55, color: 'var(--dim)' }}>
          {t(`billing.result.${phase}.body`)}
        </p>
      </div>
    </div>
  )
}
