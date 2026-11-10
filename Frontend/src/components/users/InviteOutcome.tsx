'use client'
import { AlertTriangle, CheckCircle2, X } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'

/** What became of the invitation e-mail of a person an admin just created. */
export interface InviteOutcome {
  email: string
  emailSent: boolean
  /** Stable code from the API (`not_configured` / `transport_error`). */
  emailError: string | null
}

/**
 * Says whether the invitation actually left. The API has always reported a
 * failed send (`email_sent: false` + a reason code), but the modal closed on
 * success and the admin was left waiting for an invitee who had been mailed
 * nothing. The account is created either way and stays "pending" until the
 * person opens a link, so the failure note points at the row's resend button.
 */
export function InviteOutcomeNotice({ outcome, onDismiss }: {
  outcome: InviteOutcome
  onDismiss: () => void
}) {
  const { t } = useLanguage()
  const failed = !outcome.emailSent
  const reasonKey = outcome.emailError ? `mail_failure.${outcome.emailError}` : ''
  const reason = reasonKey ? t(reasonKey) : ''
  const color = failed ? '#B7791F' : '#2E8B62'
  return (
    <div
      role="status"
      style={{
        display: 'flex', gap: 10, alignItems: 'flex-start',
        padding: '10px 14px', borderRadius: 8, marginBottom: 16,
        background: failed ? 'rgba(183,121,31,0.08)' : 'rgba(46,139,98,0.07)',
        border: `1px solid ${failed ? 'rgba(183,121,31,0.25)' : 'rgba(46,139,98,0.2)'}`,
        fontSize: 12.5, color: 'var(--text)', lineHeight: 1.5,
      }}
    >
      {failed
        ? <AlertTriangle size={14} color={color} style={{ marginTop: 2, flexShrink: 0 }} aria-hidden="true" />
        : <CheckCircle2 size={14} color={color} style={{ marginTop: 2, flexShrink: 0 }} aria-hidden="true" />}
      <div style={{ flex: 1, minWidth: 0, overflowWrap: 'anywhere' }}>
        {failed ? (
          <>
            <strong>{t('users.invite_not_sent', { email: outcome.email })}</strong>
            {/* An unknown code renders as its own key; show no reason then. */}
            {reason && reason !== reasonKey && <> {reason}</>}
            {' '}{t('users.invite_not_sent_next')}
          </>
        ) : (
          t('users.invite_sent', { email: outcome.email })
        )}
      </div>
      <button
        onClick={onDismiss}
        aria-label={t('common.close')}
        style={{ all: 'unset', cursor: 'pointer', color: 'var(--dim)', display: 'flex', padding: 2 }}
      >
        <X size={14} aria-hidden="true" />
      </button>
    </div>
  )
}
