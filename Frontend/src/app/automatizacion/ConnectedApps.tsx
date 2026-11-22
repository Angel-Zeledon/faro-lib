'use client'
/**
 * "Aplicaciones conectadas" — AI apps (claude.ai, ChatGPT, Claude Desktop)
 * connected through OAuth on /autorizar. Each one acts as the person who
 * approved it; this lists them next to the API keys because both are ways a
 * program reaches the company's data, and both are revoked from here.
 *
 * A person sees their own connections; an admin sees the company's, and may
 * disconnect any of them (the backend decides, backend/api/v1/oauth.py).
 */
import { useCallback, useEffect, useState } from 'react'
import { Bot, AlertTriangle } from 'lucide-react'
import Button from '@/components/ui/Button'
import Spinner from '@/components/ui/Spinner'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useLanguage } from '@/contexts/LanguageContext'
import { listOAuthGrants, revokeOAuthGrant, type OAuthGrant } from '@/lib/api'
import { errorOr, friendlyError } from '@/lib/userFacingError'

export default function ConnectedApps() {
  const { t } = useLanguage()
  const confirm = useConfirm()
  const [grants, setGrants] = useState<OAuthGrant[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [revoking, setRevoking] = useState<string | null>(null)

  const load = useCallback(() => {
    listOAuthGrants()
      .then(rows => { setGrants(rows); setError(null) })
      .catch((e: Error) => setError(friendlyError(e)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const disconnect = async (g: OAuthGrant) => {
    const yes = await confirm({
      title: t('oauth.disconnect_title'),
      message: t('oauth.disconnect_confirm', { client: g.client_name }),
      danger: true,
    })
    if (!yes) return
    setRevoking(g.id)
    try {
      await revokeOAuthGrant(g.id)
      load()
    } catch (e: unknown) {
      setError(errorOr(e, t('errors.generic.unknown')))
    } finally {
      setRevoking(null)
    }
  }

  const mcpUrl = typeof window !== 'undefined' ? `${window.location.origin}/api/v1/mcp` : '/api/v1/mcp'

  return (
    <section aria-labelledby="connected-apps-title" style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 8 }}>
      <h3 id="connected-apps-title" style={{ fontSize: 14, fontWeight: 700, color: 'var(--text)', margin: 0 }}>
        {t('oauth.apps_title')}
      </h3>
      <div style={{ fontSize: 12, color: 'var(--dim)', lineHeight: 1.55 }}>
        {t('oauth.apps_desc')}
      </div>

      {error && (
        <div role="alert" style={{ fontSize: 12, color: '#C0504D', display: 'flex', gap: 6, alignItems: 'center' }}>
          <AlertTriangle size={13} aria-hidden="true" />{error}
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 24 }}><Spinner /></div>
      ) : grants.length === 0 ? (
        <div className="auto-empty">
          <span className="auto-empty-icon"><Bot size={18} aria-hidden="true" /></span>
          <span>
            {t('oauth.apps_empty')}{' '}
            <code style={{ fontSize: 11.5, overflowWrap: 'anywhere' }}>{mcpUrl}</code>
          </span>
        </div>
      ) : (
        <div className="auto-table"><table className="data-table">
          <thead>
            <tr>
              <th>{t('oauth.col_app')}</th>
              <th>{t('oauth.col_approved_by')}</th>
              <th>{t('oauth.col_level')}</th>
              <th>{t('oauth.col_created')}</th>
              <th>{t('oauth.col_last_used')}</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {grants.map(g => (
              <tr key={g.id}>
                <td style={{ fontWeight: 500 }}>
                  {g.client_name}
                  {g.redirect_host && (
                    <span style={{ display: 'block', fontSize: 11, color: 'var(--dim)', fontFamily: 'monospace' }}>
                      {g.redirect_host}
                    </span>
                  )}
                </td>
                <td style={{ fontSize: 12 }}>{g.user_name || g.user_email || '—'}</td>
                <td style={{ fontSize: 11, color: g.level === 'write' ? 'var(--warning)' : 'var(--dim)' }}>
                  {g.level === 'write' ? t('oauth.level_write') : t('oauth.level_read')}
                </td>
                <td style={{ fontSize: 11, color: 'var(--dim)' }}>{g.created_at.slice(0, 10)}</td>
                <td style={{ fontSize: 11, color: 'var(--dim)' }}>
                  {g.last_used_at ? g.last_used_at.slice(0, 10) : t('settings.never')}
                </td>
                <td>
                  <Button variant="danger" size="sm" loading={revoking === g.id} onClick={() => disconnect(g)}>
                    {t('oauth.disconnect')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}
    </section>
  )
}
