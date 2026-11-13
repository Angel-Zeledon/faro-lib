'use client'
/**
 * /autorizar — where a person approves an AI app (claude.ai, ChatGPT, Claude
 * Desktop) that wants to use StockAI on their behalf. The OAuth server
 * (backend/api/v1/oauth.py) parks the app's request and sends the browser here
 * with `?request=<id>`; a request it could not trust arrives as `?error=<code>`
 * instead, and is never sent back to the app.
 *
 * Needs the normal sign-in: a signed-out browser goes to /login and comes back
 * here (lib/postLogin.ts). No app shell — the person is half-way through
 * connecting another product and should see one decision, not the whole app.
 *
 * What is shown is what the decision needs: which app, where the answer goes
 * (the host is the one thing a registering stranger cannot fake), which
 * company is being connected, and how much it may do. Write access is offered
 * only to analysts and admins, and the backend refuses it for anyone else.
 */
import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { Loader2, XCircle, ShieldCheck, Building2, Link2, UserRound } from 'lucide-react'
import { BrandMark } from '@/components/brand/BrandMark'
import Button from '@/components/ui/Button'
import { useLanguage } from '@/contexts/LanguageContext'
import { getUser, isAuthenticated, tryRefresh } from '@/lib/auth'
import { decideOAuthRequest, getOAuthRequest, type OAuthLevel, type OAuthRequestView } from '@/lib/api'
import { loginUrlReturningTo } from '@/lib/postLogin'
import { EntitlementsProvider } from '@/lib/entitlements'
import { UpgradeProvider } from '@/components/limits/UpgradeDialog'
import FeatureLocked from '@/components/limits/FeatureLocked'

type Phase = 'auth' | 'loading' | 'ready' | 'error' | 'leaving'

// The error codes the OAuth server may send here, each with its own sentence.
const PAGE_ERRORS = ['unknown_client', 'invalid_redirect_uri', 'missing_request'] as const

function AuthorizeContent() {
  const { t } = useLanguage()
  const router = useRouter()
  const params = useSearchParams()
  const requestId = params.get('request') || ''
  const pageError = params.get('error')

  const [phase, setPhase] = useState<Phase>('auth')
  const [view, setView] = useState<OAuthRequestView | null>(null)
  const [level, setLevel] = useState<OAuthLevel>('read')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<'approve' | 'deny' | null>(null)

  useEffect(() => {
    if (pageError || !requestId) {
      const code = pageError && (PAGE_ERRORS as readonly string[]).includes(pageError)
        ? pageError : 'missing_request'
      setError(t(`oauth.error.${code}`))
      setPhase('error')
      return
    }
    let cancelled = false
    const start = async () => {
      if (!isAuthenticated() && !(await tryRefresh())) {
        if (!cancelled) router.replace(loginUrlReturningTo(`/autorizar?request=${encodeURIComponent(requestId)}`))
        return
      }
      if (cancelled) return
      setPhase('loading')
      try {
        const v = await getOAuthRequest(requestId)
        if (cancelled) return
        setView(v)
        setLevel(v.requested_level === 'write' && v.can_write ? 'write' : 'read')
        setPhase('ready')
      } catch (e: unknown) {
        if (cancelled) return
        setError(e instanceof Error && e.message ? e.message : t('oauth.error.missing_request'))
        setPhase('error')
      }
    }
    start()
    return () => { cancelled = true }
    // `t` changes identity on a language switch; the request is loaded once.
  }, [requestId, pageError, router])   // eslint-disable-line react-hooks/exhaustive-deps

  async function decide(approve: boolean) {
    setBusy(approve ? 'approve' : 'deny')
    setError(null)
    try {
      const res = await decideOAuthRequest(requestId, approve, approve ? level : undefined)
      setPhase('leaving')
      // A full navigation, not the router: the answer goes to another product.
      window.location.assign(res.redirect_url)
    } catch (e: unknown) {
      setError(e instanceof Error && e.message ? e.message : t('oauth.error.missing_request'))
      setBusy(null)
    }
  }

  const user = typeof window !== 'undefined' ? getUser() : null

  return (
    <main style={{
      minHeight: '100vh', display: 'flex', alignItems: 'center', justifyContent: 'center',
      background: 'var(--bg)', padding: '32px 16px',
    }}>
      <div style={{
        width: '100%', maxWidth: 460, background: 'var(--surface)',
        border: '1px solid var(--border)', borderRadius: 14, padding: '32px 28px',
      }}>
        <div style={{ textAlign: 'center', marginBottom: 18 }}>
          <BrandMark size={40} />
        </div>

        {(phase === 'auth' || phase === 'loading' || phase === 'leaving') && (
          <div style={{ textAlign: 'center' }} role="status">
            <Loader2 size={26} style={{ animation: 'spin 0.8s linear infinite', marginBottom: 12, color: 'var(--accent)' }} aria-hidden="true" />
            <p style={{ fontSize: 14, color: 'var(--muted)', margin: 0 }}>
              {phase === 'leaving' && view
                ? t('oauth.redirecting', { client: view.client_name })
                : t('oauth.loading')}
            </p>
          </div>
        )}

        {phase === 'error' && (
          <div style={{ textAlign: 'center' }}>
            <XCircle size={30} color="#B94A4A" style={{ marginBottom: 12 }} aria-hidden="true" />
            <h1 style={{ fontSize: 17, fontWeight: 600, color: 'var(--text)', margin: '0 0 8px' }}>
              {t('oauth.error_title')}
            </h1>
            <p role="alert" style={{ fontSize: 13.5, color: 'var(--muted)', margin: 0, lineHeight: 1.55 }}>
              {error}
            </p>
          </div>
        )}

        {phase === 'ready' && view && (
          <>
            <h1 style={{ fontSize: 18, fontWeight: 700, color: 'var(--text)', margin: '0 0 6px', textAlign: 'center' }}>
              {t('oauth.title', { client: view.client_name })}
            </h1>
            <p style={{ fontSize: 13, color: 'var(--muted)', margin: '0 0 20px', textAlign: 'center', lineHeight: 1.55 }}>
              {t('oauth.subtitle')}
            </p>

            <dl style={{ margin: '0 0 18px', display: 'grid', gap: 10 }}>
              <Fact icon={<Building2 size={14} aria-hidden="true" />} label={t('oauth.company_label')}
                value={view.tenant_name || '—'} />
              <Fact icon={<UserRound size={14} aria-hidden="true" />} label={t('oauth.account_label')}
                value={user?.email || '—'} />
              <Fact icon={<Link2 size={14} aria-hidden="true" />} label={t('oauth.redirect_label')}
                value={view.redirect_host} mono />
            </dl>

            {!view.feature_available ? (
              <EntitlementsProvider>
                <UpgradeProvider>
                  <FeatureLocked feature="mcp" compact />
                </UpgradeProvider>
              </EntitlementsProvider>
            ) : (
              <fieldset style={{ border: 'none', margin: '0 0 18px', padding: 0, display: 'grid', gap: 8 }}>
                <legend style={{ fontSize: 12, fontWeight: 600, color: 'var(--dim)', marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  {t('oauth.level_label')}
                </legend>
                <LevelOption
                  checked={level === 'read'} onSelect={() => setLevel('read')}
                  title={t('oauth.level_read')} desc={t('oauth.level_read_desc')}
                />
                <LevelOption
                  checked={level === 'write'} onSelect={() => setLevel('write')}
                  disabled={!view.can_write}
                  title={t('oauth.level_write')} desc={t('oauth.level_write_desc')}
                />
                {!view.can_write && (
                  <p style={{ fontSize: 12, color: 'var(--dim)', margin: '2px 0 0', lineHeight: 1.5 }}>
                    {t('oauth.write_needs_role')}
                  </p>
                )}
              </fieldset>
            )}

            {error && (
              <p role="alert" style={{ fontSize: 12.5, color: '#C0504D', margin: '0 0 12px', lineHeight: 1.5 }}>
                {error}
              </p>
            )}

            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', marginTop: view.feature_available ? 0 : 16 }}>
              <Button variant="secondary" loading={busy === 'deny'} disabled={busy !== null} onClick={() => decide(false)}>
                {t('oauth.deny')}
              </Button>
              {view.feature_available && (
                <Button variant="primary" icon={<ShieldCheck size={14} />} loading={busy === 'approve'}
                  disabled={busy !== null} onClick={() => decide(true)}>
                  {t('oauth.approve')}
                </Button>
              )}
            </div>
            <p style={{ fontSize: 11.5, color: 'var(--dim)', margin: '16px 0 0', lineHeight: 1.5 }}>
              {t('oauth.revoke_hint')}
            </p>
          </>
        )}
      </div>
    </main>
  )
}

function Fact({ icon, label, value, mono = false }: {
  icon: React.ReactNode; label: string; value: string; mono?: boolean
}) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 10, fontSize: 13 }}>
      <span style={{ color: 'var(--dim)', display: 'inline-flex' }}>{icon}</span>
      <dt style={{ color: 'var(--dim)', minWidth: 110 }}>{label}</dt>
      <dd style={{
        margin: 0, color: 'var(--text)', fontWeight: 600, overflowWrap: 'anywhere',
        fontFamily: mono ? 'monospace' : undefined,
      }}>{value}</dd>
    </div>
  )
}

function LevelOption({ checked, onSelect, title, desc, disabled = false }: {
  checked: boolean; onSelect: () => void; title: string; desc: string; disabled?: boolean
}) {
  return (
    <label style={{
      display: 'flex', gap: 10, alignItems: 'flex-start', padding: '10px 12px', borderRadius: 10,
      border: `1px solid ${checked ? 'var(--accent)' : 'var(--border)'}`,
      background: checked ? 'var(--surface-2)' : 'transparent',
      cursor: disabled ? 'not-allowed' : 'pointer', opacity: disabled ? 0.55 : 1,
    }}>
      <input type="radio" name="oauth_level" checked={checked} disabled={disabled}
        onChange={onSelect} style={{ marginTop: 3 }} />
      <span>
        <span style={{ display: 'block', fontSize: 13.5, fontWeight: 600, color: 'var(--text)' }}>{title}</span>
        <span style={{ display: 'block', fontSize: 12, color: 'var(--muted)', lineHeight: 1.5 }}>{desc}</span>
      </span>
    </label>
  )
}

export default function AuthorizePage() {
  return (
    <Suspense fallback={null}>
      <AuthorizeContent />
    </Suspense>
  )
}
