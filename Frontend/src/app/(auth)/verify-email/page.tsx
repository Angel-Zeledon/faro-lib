'use client'
import { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { authResendVerification, authVerifyEmail } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useAuthErrorText } from '@/hooks/useAuthErrorText'
import { CheckCircle2, XCircle, Loader2 } from 'lucide-react'
import { BrandMark } from '@/components/brand/BrandMark'

function VerifyEmailContent() {
  const { t } = useLanguage()
  const authErrorText = useAuthErrorText()
  const params = useSearchParams()
  // Kept in state, then taken out of the address bar and the history: the link
  // is a credential until it is used, and `useSearchParams` follows the URL.
  const [token] = useState(() => params.get('token'))
  useEffect(() => {
    window.history.replaceState(null, '', window.location.pathname)
  }, [])
  const [status, setStatus] = useState<'loading' | 'ok' | 'error'>('loading')
  // What happened, not its sentence: translated at render time, so the text
  // follows the language. Translating once in the effect froze it in the
  // language active before the user's preference was applied (an English
  // reader saw "Email verified!" over a Spanish body).
  const [outcome, setOutcome] = useState<{ key: string } | { error: unknown } | null>(null)
  const message = !outcome ? ''
    : 'key' in outcome ? t(outcome.key)
    : authErrorText(outcome.error, 'errors.verification_token_invalid')
  // Every way of landing here in error — expired link, mangled link, or no
  // link at all — has the same fix, so the page carries it rather than
  // dead-ending at "back to signup".
  const [resendEmail, setResendEmail] = useState('')
  const [resending,   setResending]   = useState(false)
  const [resentNote,  setResentNote]  = useState<string | null>(null)

  async function handleResend(e: React.FormEvent) {
    e.preventDefault()
    setResending(true)
    try {
      await authResendVerification(resendEmail)
    } catch {
      // Generic by design (anti-enumeration): the same answer for an unknown
      // address, an already-verified one and a real resend.
    } finally {
      setResentNote(t('auth.resend_verification_done'))
      setResending(false)
    }
  }

  useEffect(() => {
    if (!token) { setStatus('error'); setOutcome({ key: 'auth.verify_no_token' }); return }
    // The endpoint's own `message` is English prose; the outcome here is binary,
    // so the localized copy says it instead. Failures carry a stable
    // `error_code`, which `authErrorText` renders in the user's language.
    authVerifyEmail(token)
      .then(() => { setStatus('ok'); setOutcome({ key: 'auth.verify_ok_body' }) })
      .catch(e => { setStatus('error'); setOutcome({ error: e }) })
    // Deliberately keyed on the token alone: `t` and `authErrorText` are new
    // identities on every render, and the verification is a one-shot call.
  }, [token])   // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div style={{ width: '100%', maxWidth: 400, padding: '0 20px', textAlign: 'center' }}>
      <div style={{
        background: 'var(--surface)', border: '1px solid var(--surface)',
        borderRadius: 14, padding: '40px 28px',
      }}>
        <div style={{ marginBottom: 16 }}>
          <BrandMark size={40} />
        </div>

        {status === 'loading' && (
          <>
            <Loader2 size={28} color="var(--accent)" style={{ margin: '0 auto 12px', animation: 'spin 1s linear infinite' }} />
            <p style={{ fontSize: 14, color: 'var(--muted)' }}>{t('auth.verify_in_progress')}</p>
          </>
        )}
        {status === 'ok' && (
          <>
            <CheckCircle2 size={36} color="#2E8B62" style={{ margin: '0 auto 12px' }} />
            <h2 style={{ fontSize: 18, fontWeight: 700, color: 'var(--text)', margin: '0 0 8px' }}>{t('auth.verify_ok_title')}</h2>
            <p style={{ fontSize: 13, color: 'var(--dim)', margin: '0 0 24px' }}>{message}</p>
            <Link href="/login" style={{
              display: 'inline-block', padding: '10px 28px',
              background: 'var(--accent)', color: '#fff', borderRadius: 8,
              fontSize: 13, fontWeight: 600, textDecoration: 'none',
            }}>{t('auth.login_title')}</Link>
            {/* An invited person never chose a password: the account was
                created with a random one nobody was shown. The same link
                verifies a self-signup (who has one) and an invitation (who
                does not), so the way to choose one is offered to both, through
                the existing recovery flow. */}
            <p style={{ fontSize: 12.5, color: 'var(--dim)', margin: '20px 0 0' }}>
              {t('auth.verify_no_password_hint')}{' '}
              <Link href="/forgot-password" style={{ color: 'var(--accent)', fontWeight: 600 }}>
                {t('auth.verify_choose_password')}
              </Link>
            </p>
          </>
        )}
        {status === 'error' && (
          <>
            <XCircle size={36} color="#C0504D" style={{ margin: '0 auto 12px' }} />
            <h2 style={{ fontSize: 18, fontWeight: 700, color: 'var(--text)', margin: '0 0 8px' }}>{t('auth.verify_failed_title')}</h2>
            <p style={{ fontSize: 13, color: 'var(--dim)', margin: '0 0 20px' }}>{message}</p>

            {resentNote ? (
              <p style={{ fontSize: 13, color: '#2E8B62', margin: '0 0 22px' }}>{resentNote}</p>
            ) : (
              <form onSubmit={handleResend} style={{ margin: '0 0 22px', textAlign: 'left' }}>
                <label htmlFor="resend-email" style={{ display: 'block', fontSize: 12, color: 'var(--muted)', marginBottom: 7 }}>
                  {t('auth.resend_verification_prompt')}
                </label>
                <div className="auth-resend-row" style={{ display: 'flex', gap: 8 }}>
                  <input
                    id="resend-email" name="email" type="email" required
                    value={resendEmail} onChange={e => setResendEmail(e.target.value)}
                    placeholder={t('auth.ph_email')}
                    style={{
                      flex: 1, minWidth: 0, boxSizing: 'border-box', padding: '9px 11px',
                      background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 8,
                      color: 'var(--text)', fontSize: 13, outline: 'none',
                    }}
                  />
                  <button
                    type="submit" disabled={resending}
                    style={{
                      padding: '9px 16px', borderRadius: 8, border: 'none',
                      background: resending ? 'var(--border-strong)' : 'var(--accent)', color: '#fff',
                      fontSize: 12.5, fontWeight: 600,
                      cursor: resending ? 'wait' : 'pointer', whiteSpace: 'nowrap',
                    }}
                  >
                    {resending ? t('auth.resend_verification_sending') : t('auth.resend_verification')}
                  </button>
                </div>
              </form>
            )}

            <Link href="/signup" className="auth-back-btn" style={{
              display: 'inline-block', padding: '10px 28px',
              background: 'var(--surface)', color: 'var(--text)', borderRadius: 8,
              fontSize: 13, fontWeight: 600, textDecoration: 'none',
              border: '1px solid var(--border)',
            }}>{t('auth.verify_back_to_signup')}</Link>
          </>
        )}
      </div>
    </div>
  )
}

export default function VerifyEmailPage() {
  return (
    <Suspense fallback={
      <div style={{ display: 'flex', justifyContent: 'center', padding: 48 }}>
        <Loader2 size={24} color="var(--accent)" style={{ animation: 'spin 1s linear infinite' }} />
      </div>
    }>
      <VerifyEmailContent />
    </Suspense>
  )
}
