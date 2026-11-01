'use client'
import { useEffect, useState } from 'react'
import { SELF_SERVE_PRICES, type SelfServePlan } from '@/components/landing/pricingModel'

export type OnlineCheckout = Record<SelfServePlan, boolean>

const NONE: OnlineCheckout = { pro: false, max: false }

/**
 * Which plans the landing may honestly offer to "start" online.
 *
 * A plan is true only when this installation's backend says it sells that plan
 * online (GET /api/v1/billing/offer, `plans.<plan>.available`) AND the monthly
 * price it would charge is the one this page prints (pricingModel.ts).
 * Anything else — the backend unreachable, billing not configured, a price
 * that drifted, an older backend that predates per-plan offers — is false, and
 * the card keeps its "write to us" button, which is then the true one.
 *
 * Unauthenticated and read once per page view; failure is silent on purpose:
 * a pricing page must never show an error because a payment provider is off.
 */
export function useOnlineCheckout(): OnlineCheckout {
  const [offer, setOffer] = useState<OnlineCheckout>(NONE)
  useEffect(() => {
    let alive = true
    fetch('/api/v1/billing/offer', { headers: { Accept: 'application/json' } })
      .then(r => (r.ok ? r.json() : null))
      .then(body => {
        const data = body?.data
        const honest = (plan: SelfServePlan): boolean => {
          const p = data?.plans?.[plan]
          return !!data?.online_checkout && !!p?.available
            && typeof p.price_usd_monthly === 'number'
            && Math.abs(p.price_usd_monthly - SELF_SERVE_PRICES[plan]) < 0.005
        }
        if (alive) setOffer({ pro: honest('pro'), max: honest('max') })
      })
      .catch(() => { if (alive) setOffer(NONE) })
    return () => { alive = false }
  }, [])
  return offer
}
