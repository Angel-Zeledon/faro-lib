'use client'
/**
 * ONVO's payment frame, in a dialog on /facturacion (owner's decision,
 * 2026-11-02: ONVO has no hosted page that starts a subscription).
 *
 * What runs here is ONVO's own widget: `sdk.onvopay.com/sdk.js` renders a
 * cross-origin iframe (https://sdk.onvopay.com/sdk) and the card is typed into
 * THAT frame — this component never sees a card field, and the CSP allows
 * exactly that origin (next.config.mjs).
 *
 * The widget's onSuccess is NOT the payment being confirmed. It only tells us
 * to ask the backend, which reads the subscription from ONVO's API and applies
 * what ONVO says (`POST /billing/onvo/confirm`). ONVO can take a moment to
 * flip the subscription to active, so the ask repeats a few times; if it is
 * still not active, /facturacion keeps polling and the hourly sweep catches
 * up — the payer is told so, never told "done" on the widget's word and never
 * invited to pay twice.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { Loader2, X } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { confirmOnvoPayment, type OnvoCheckout } from '@/lib/api'
import Button from '@/components/ui/Button'

interface OnvoWidget { render: (selector: string) => unknown }
interface OnvoSdk {
  pay: (opts: {
    publicKey: string
    paymentType: 'subscription'
    subscriptionId: string
    customerId: string
    locale: 'es' | 'en'
    onSuccess: (data: unknown) => void
    onError: (data: { message?: unknown } | undefined) => void
  }) => OnvoWidget
}
declare global {
  interface Window { onvo?: OnvoSdk }
}

const SDK_ORIGIN = 'https://sdk.onvopay.com/'
const CONTAINER_ID = 'onvo-pay-frame'
const CONFIRM_TRIES = 6
const CONFIRM_EVERY_MS = 2000
const LOAD_TIMEOUT_MS = 20_000

type Phase = 'loading' | 'ready' | 'load_failed' | 'confirming' | 'declined'

/** Load ONVO's SDK once per page. Only ever from ONVO's own origin. */
function loadSdk(src: string): Promise<OnvoSdk> {
  if (!src.startsWith(SDK_ORIGIN)) return Promise.reject(new Error('unexpected sdk origin'))
  if (window.onvo) return Promise.resolve(window.onvo)
  return new Promise((resolve, reject) => {
    let script = document.querySelector<HTMLScriptElement>(`script[src="${src}"]`)
    if (!script) {
      script = document.createElement('script')
      script.src = src
      script.async = true
      document.head.appendChild(script)
    }
    const timer = window.setTimeout(() => reject(new Error('sdk timeout')), LOAD_TIMEOUT_MS)
    script.addEventListener('load', () => {
      window.clearTimeout(timer)
      if (window.onvo) resolve(window.onvo)
      else reject(new Error('sdk loaded without onvo'))
    }, { once: true })
    script.addEventListener('error', () => {
      window.clearTimeout(timer)
      // Let a retry insert a fresh tag instead of waiting on a dead one.
      script?.remove()
      reject(new Error('sdk failed to load'))
    }, { once: true })
  })
}

export default function OnvoPayDialog({ checkout, onClose }: {
  checkout: OnvoCheckout
  onClose: () => void
}) {
  const { t, lang } = useLanguage()
  const [phase, setPhase] = useState<Phase>('loading')
  const [attempt, setAttempt] = useState(0)
  const closed = useRef(false)
  const panelRef = useRef<HTMLDivElement | null>(null)

  const finish = useCallback(() => {
    // The page polls /billing/status from here and says when the plan is on.
    const plan = checkout.plan === 'max' ? 'max' : 'pro'
    window.location.assign(`/facturacion?checkout=success&provider=onvo&plan=${plan}`)
  }, [checkout.plan])

  const confirm = useCallback(async () => {
    setPhase('confirming')
    for (let i = 0; i < CONFIRM_TRIES && !closed.current; i++) {
      try {
        const status = await confirmOnvoPayment(checkout.subscription_id)
        if ((status.tier === 'pro' || status.tier === 'max') && status.tier_source === 'billing') break
      } catch {
        // ONVO or our API unreachable for a moment: the page's poll and the
        // hourly sweep still confirm it. Keep trying a little, then hand over.
      }
      await new Promise(r => setTimeout(r, CONFIRM_EVERY_MS))
    }
    if (!closed.current) finish()
  }, [checkout.subscription_id, finish])

  useEffect(() => {
    let cancelled = false
    setPhase('loading')
    loadSdk(checkout.sdk_url)
      .then(sdk => {
        if (cancelled) return
        setPhase('ready')
        // Rendered after the container is on screen (phase 'ready').
        window.setTimeout(() => {
          if (cancelled) return
          try {
            sdk.pay({
              publicKey: checkout.public_key,
              paymentType: 'subscription',
              subscriptionId: checkout.subscription_id,
              customerId: checkout.customer_id,
              locale: lang === 'en' ? 'en' : 'es',
              onSuccess: () => { void confirm() },
              // The widget shows ONVO's own reason inside its frame and lets
              // the payer try another card; we only say it was not charged.
              onError: () => { if (!cancelled) setPhase('declined') },
            }).render(`#${CONTAINER_ID}`)
          } catch {
            if (!cancelled) setPhase('load_failed')
          }
        }, 0)
      })
      .catch(() => { if (!cancelled) setPhase('load_failed') })
    return () => { cancelled = true }
  }, [checkout, lang, confirm, attempt])

  const close = useCallback(() => {
    if (phase === 'confirming') return
    closed.current = true
    onClose()
  }, [phase, onClose])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    document.addEventListener('keydown', onKey)
    panelRef.current?.focus()
    return () => document.removeEventListener('keydown', onKey)
  }, [close])

  return (
    <div
      role="dialog" aria-modal="true" aria-labelledby="onvo-pay-title"
      style={{
        position: 'fixed', inset: 0, zIndex: 10000,
        background: 'rgba(0,0,0,0.55)', backdropFilter: 'blur(3px)',
        display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16,
      }}
    >
      <div
        ref={panelRef} tabIndex={-1}
        style={{
          width: '100%', maxWidth: 480, maxHeight: '92vh', overflowY: 'auto',
          background: 'var(--surface)', border: '1px solid var(--border)',
          borderRadius: 14, padding: 20, outline: 'none',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
          <div>
            <h2 id="onvo-pay-title" style={{ margin: 0, fontSize: 16, fontWeight: 700, color: 'var(--text)' }}>
              {t('billing.onvo.title')}
            </h2>
            <p style={{ margin: '4px 0 0', fontSize: 12.5, lineHeight: 1.5, color: 'var(--dim)' }}>
              {t('billing.onvo.subtitle')}
            </p>
          </div>
          <button
            type="button" onClick={close} disabled={phase === 'confirming'}
            aria-label={t('billing.onvo.close')}
            style={{
              background: 'transparent', border: 'none', color: 'var(--muted)',
              cursor: phase === 'confirming' ? 'not-allowed' : 'pointer', padding: 4,
            }}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        {checkout.mode === 'test' && (
          <p role="note" style={{
            margin: '12px 0 0', padding: '8px 10px', borderRadius: 8, fontSize: 12,
            background: 'color-mix(in srgb, #B7791F 12%, transparent)', color: 'var(--text)',
          }}>
            {t('billing.onvo.test_mode')}
          </p>
        )}

        {phase === 'loading' && (
          <div role="status" style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '28px 0', color: 'var(--dim)', fontSize: 13 }}>
            <Loader2 size={16} aria-hidden="true" style={{ animation: 'spin 1s linear infinite' }} />
            {t('billing.onvo.loading')}
          </div>
        )}

        {phase === 'load_failed' && (
          <div role="alert" style={{ padding: '16px 0', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <p style={{ margin: 0, fontSize: 13, color: '#C0504D' }}>{t('billing.onvo.load_failed')}</p>
            <div>
              <Button variant="secondary" onClick={() => setAttempt(a => a + 1)}>
                {t('billing.onvo.retry')}
              </Button>
            </div>
          </div>
        )}

        {phase === 'declined' && (
          <p role="alert" style={{ margin: '12px 0 0', fontSize: 12.5, color: '#C0504D' }}>
            {t('billing.onvo.declined')}
          </p>
        )}

        {phase === 'confirming' && (
          <div role="status" aria-live="polite" style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '12px 0 0', color: 'var(--text)', fontSize: 13 }}>
            <Loader2 size={16} aria-hidden="true" style={{ animation: 'spin 1s linear infinite' }} />
            {t('billing.onvo.confirming')}
          </div>
        )}

        {/* ONVO's iframe mounts here. Kept mounted while confirming so the
            widget's own success state stays visible behind our message. */}
        <div
          id={CONTAINER_ID}
          style={{
            marginTop: 12,
            display: phase === 'ready' || phase === 'declined' || phase === 'confirming' ? 'block' : 'none',
          }}
        />

        <p style={{ margin: '12px 0 0', fontSize: 11.5, lineHeight: 1.5, color: 'var(--muted)' }}>
          {t('billing.onvo.secure_note')}
        </p>
      </div>
    </div>
  )
}
