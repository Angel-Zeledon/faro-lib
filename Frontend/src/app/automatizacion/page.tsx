'use client'
import { useState, useEffect, useCallback } from 'react'
import {
  listApiKeys, createApiKey, revokeApiKey,
  listWebhooks, createWebhook, deleteWebhook, listWebhookEvents,
  rotateWebhookSecret, sendWebhookTest, enableWebhook, listWebhookDeliveries,
  getSessions, getSchedule, saveSchedule, deleteSchedule, listSchedules,
  getTenantTimezone, listScheduleHistory,
} from '@/lib/api'
import type {
  ApiKey, ApiKeyScope, Webhook, WebhookDelivery, WebhookDeliveryStatus, JobSchedule, SessionInfo,
} from '@/lib/types'
import type { TenantTimezone, ScheduleRun } from '@/lib/api'
import Button from '@/components/ui/Button'
import Input, { Select } from '@/components/ui/Input'
import Card from '@/components/ui/Card'
import Badge from '@/components/ui/Badge'
import Spinner from '@/components/ui/Spinner'
import { EmptyState } from '@/components/ui/States'
import { Key, Webhook as WebhookIcon, Clock, Copy, Check, X, Plus, Trash2, AlertTriangle } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { webhookEventLabel, timezoneLabel } from '@/lib/enumLabels'
import { planningSessions } from '@/lib/planningSessions'
import { trainingFailureText } from '@/lib/trainingFailure'
import { failureTokenText } from '@/lib/errorMessage'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/contexts/ToastContext'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import {
  MobileList, MobileCard, MobileSection, MobileTabs, StickyActionBar,
} from '@/components/mobile'
import MobileFormScope from '@/components/mobile/MobileFormScope'
import { FeatureGate } from '@/components/limits/FeatureLocked'
import ApiKeysMobile from './ApiKeysMobile'
import ConnectedApps from './ConnectedApps'
import SandboxCard from '@/components/apidocs/SandboxCard'
import RunDurationsPanel from './RunDurationsPanel'
import CronPicker, { describeCron } from '@/components/schedule/CronPicker'
import Link from 'next/link'
import { errorOr, friendlyError } from '@/lib/userFacingError'

type Tab = 'api-keys' | 'webhooks' | 'schedules'

// A new schedule starts as the morning routine: every day at 6:00, company time.
const DEFAULT_CRON = '0 6 * * *'

/** What a scheduled run does, in order (owner's request, 2026-11-03: update
 *  stock and sales every morning and train, without doing it by hand). */
function MorningRoutine({ fast }: { fast: boolean }) {
  const { t } = useLanguage()
  const steps = [
    { key: 'routine.step_stock', href: '/sincronizacion' },
    { key: 'routine.step_sales', href: '/archivos' },
    { key: fast ? 'routine.step_train_fast' : 'routine.step_train', href: null },
    { key: 'routine.step_use', href: null },
  ]
  return (
    <div style={{ border: '1px solid var(--border)', borderRadius: 10, padding: '12px 14px', background: 'var(--surface)' }}>
      <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--text)', marginBottom: 6 }}>{t('routine.title')}</div>
      <ol style={{ margin: 0, paddingLeft: 18, display: 'flex', flexDirection: 'column', gap: 4, fontSize: 12.5, color: 'var(--muted)', lineHeight: 1.5 }}>
        {steps.map(s => (
          <li key={s.key}>
            {t(s.key)}
            {s.href && <>{' '}<Link href={s.href} style={{ color: 'var(--accent)', fontWeight: 600, textDecoration: 'none' }}>{t('routine.configure')}</Link></>}
          </li>
        ))}
      </ol>
    </div>
  )
}

// ── API Keys tab ──────────────────────────────────────────────────────────────
function ApiKeysTab() {
  const { t } = useLanguage()
  const confirm = useConfirm()
  const narrow = useIsNarrow()
  const [keys,    setKeys]    = useState<ApiKey[]>([])
  const [loading, setLoading] = useState(true)
  const [error,   setError]   = useState<string | null>(null)
  const [showCreate, setShowCreate] = useState(false)
  const [newName, setNewName] = useState('')
  // Defaults to read-only, the safer of the two. The choice is explicit because
  // the two kinds do different jobs: a read key can read the semáforo, and
  // only a write key can push the nightly export or record an order.
  const [newScope, setNewScope] = useState<ApiKeyScope>('read')
  const [creating, setCreating] = useState(false)
  const [newKey,  setNewKey]  = useState<string | null>(null)
  const [copied,  setCopied]  = useState(false)
  const [revoking, setRevoking] = useState<string | null>(null)

  const load = useCallback(() => {
    listApiKeys()
      .then(setKeys)
      .catch(e => setError(friendlyError(e)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])

  const handleCreate = async () => {
    if (!newName.trim()) return
    setCreating(true); setError(null)
    try {
      const result = await createApiKey(newName.trim(), newScope)
      setNewKey(result.key)
      setNewName('')
      setNewScope('read')
      load()
    } catch (e: any) { setError(friendlyError(e)) }
    finally { setCreating(false) }
  }

  const handleRevoke = async (id: string) => {
    if (!(await confirm({ title: t('settings.revoke_title'), message: t('settings.revoke_confirm'), danger: true }))) return
    await revokeNow(id)
  }

  // The revoke itself, without the question. The phone asks inside the key's
  // own sheet (a dialog stacked on a sheet is two modals deep), so it calls
  // this directly; desktop asks first through `handleRevoke`.
  const revokeNow = async (id: string): Promise<boolean> => {
    setRevoking(id)
    try {
      await revokeApiKey(id)
      // Drop the "copy it now" banner. It survived a revoke, so the screen went
      // on offering to copy a credential that had just been killed — and a key
      // that 401s reads as a broken integration, not as a revoked key. Cleared
      // unconditionally: the banner only ever holds the key from THIS session,
      // and after any revoke the safe assumption is that it is the one that
      // just died.
      setNewKey(null)
      load()
      return true
    }
    catch (e: any) { setError(friendlyError(e)); return false }
    finally { setRevoking(null) }
  }

  const copyKey = () => {
    if (newKey) { navigator.clipboard.writeText(newKey); setCopied(true); setTimeout(() => setCopied(false), 2000) }
  }

  if (narrow) {
    return (
      <>
      <ApiKeysMobile
        keys={keys} loading={loading} error={error}
        newName={newName} setNewName={setNewName}
        newScope={newScope} setNewScope={setNewScope}
        creating={creating} handleCreate={handleCreate}
        newKey={newKey} clearNewKey={() => setNewKey(null)}
        copied={copied} copyKey={copyKey}
        revoking={revoking} revoke={revokeNow}
      />
      <ConnectedApps />
      </>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* Was an amber "coming soon — keys cannot authenticate yet". That stopped
          being true: the public surface was walked end to end with a real key.
          Leaving the warning up would have told customers the working thing does
          not work. What replaces it is the one fact they need before minting
          one — the secret is shown once and never again. */}
      <div role="status" className="auto-notice">
        <span className="auto-notice-icon"><Key size={14} aria-hidden="true" /></span>
        <span>{t('settings.api_keys_shown_once')}</span>
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ fontSize: 12, color: 'var(--dim)' }}>
          {t('settings.api_keys_desc')}
        </div>
        <Button variant="primary" size="sm" icon={<Plus size={12} />} data-voice-opens onClick={() => setShowCreate(v => !v)}>
          {t('settings.generate_key')}
        </Button>
      </div>

      {showCreate && (
        <Card tone="inset" radius={8} padding="14px 16px" style={{ display: 'flex', gap: 8 }}>
          <Input
            placeholder={t('settings.key_name_placeholder')}
            value={newName}
            onChange={e => setNewName(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') handleCreate() }}
            style={{ flex: 1, fontSize: 12 }}
          />
          <select
            name="api_key_scope"
            aria-label={t('settings.key_role_label')}
            value={newScope}
            onChange={e => setNewScope(e.target.value as ApiKeyScope)}
            style={{
              fontSize: 12, padding: '0 8px', borderRadius: 8,
              border: '1px solid var(--border)', background: 'var(--surface)',
              color: 'var(--text)',
            }}
          >
            <option value="read">{t('settings.key_role_viewer')}</option>
            <option value="write">{t('settings.key_role_analyst')}</option>
          </select>
          <Button variant="primary" size="sm" loading={creating} disabled={!newName.trim()} onClick={handleCreate}>
            {t('settings.create')}
          </Button>
          <Button variant="ghost" size="sm" onClick={() => { setShowCreate(false); setNewName('') }}>
            {t('common.cancel')}
          </Button>
        </Card>
      )}

      {newKey && (
        <div style={{ padding: '14px 16px', borderRadius: 8, background: 'rgba(46,139,98,0.07)', border: '1px solid rgba(46,139,98,0.25)' }}>
          <div style={{ fontSize: 12, color: '#2E8B62', fontWeight: 600, marginBottom: 8 }}>
            {t('settings.key_generated')}
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <Input
              readOnly value={newKey}
              style={{ flex: 1, fontSize: 11, fontFamily: 'monospace', background: 'var(--surface)' }}
            />
            <Button variant="secondary" size="sm" icon={copied ? <Check size={12} /> : <Copy size={12} />} onClick={copyKey}>
              {copied ? t('settings.copied') : t('settings.copy')}
            </Button>
            <button onClick={() => setNewKey(null)} aria-label={t('common.close')} style={{ all: 'unset', cursor: 'pointer', color: 'var(--dim)' }}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {error && (
        <div style={{ fontSize: 12, color: '#C0504D', display: 'flex', gap: 6, alignItems: 'center' }}>
          <AlertTriangle size={13} />{error}
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 32 }}><Spinner /></div>
      ) : keys.length === 0 ? (
        <div className="auto-empty">
          <span className="auto-empty-icon"><Key size={18} aria-hidden="true" /></span>
          {t('settings.no_api_keys')}
        </div>
      ) : (
        <div className="auto-table"><table className="data-table">
          <thead>
            <tr><th>{t('settings.col_name')}</th><th>{t('settings.col_scope')}</th><th>{t('settings.col_created')}</th><th>{t('settings.col_last_used')}</th><th></th></tr>
          </thead>
          <tbody>
            {keys.map(k => (
              <tr key={k.id}>
                <td style={{ fontWeight: 500 }}>
                  {k.name}
                  {k.last4 && (
                    <span style={{ marginLeft: 6, fontSize: 11, color: 'var(--dim)', fontFamily: 'monospace' }}>…{k.last4}</span>
                  )}
                </td>
                {/* Which kind it is was invisible after creation: a list of
                    names cannot tell you which key is allowed to write. */}
                <td style={{ fontSize: 11, color: k.scope === 'write' ? 'var(--warning)' : 'var(--dim)' }}>
                  {k.scope === 'write' ? t('settings.scope_write') : t('settings.scope_read')}
                </td>
                <td style={{ fontSize: 11, color: 'var(--dim)' }}>{k.created_at.slice(0, 10)}</td>
                <td style={{ fontSize: 11, color: 'var(--dim)' }}>{k.last_used ? k.last_used.slice(0, 10) : t('settings.never')}</td>
                <td>
                  <Button
                    variant="danger" size="sm"
                    loading={revoking === k.id}
                    onClick={() => handleRevoke(k.id)}
                  >
                    {t('settings.revoke')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}

      {/* AI apps connected through OAuth (claude.ai, ChatGPT): the other way a
          program reaches this company's data, revoked from the same screen. */}
      <ConnectedApps />

      {/* A sandbox to build the integration against, apart from the real data. */}
      <SandboxCard />
    </div>
  )
}

// ── Webhooks tab ──────────────────────────────────────────────────────────────
// Shown when the catalogue call fails, so the form still works: the same names
// the backend offers (backend/webhooks/catalog.py).
const FALLBACK_WEBHOOK_EVENTS = [
  'purchase_order.approved', 'purchase_order.rejected', 'purchase_order.sent',
  'purchase_order.cancelled', 'stockout.imminent', 'commitment.at_risk',
  'commitment.fulfilled', 'job.completed', 'job.failed',
  'inventory_sync.run_finished', 'inventory_sync.blocked', 'inventory_sync.recovered',
]

const DELIVERY_VARIANT: Record<WebhookDeliveryStatus, 'success' | 'info' | 'danger' | 'muted'> = {
  delivered: 'success', pending: 'info', failed: 'danger', abandoned: 'muted',
}

const eventDescKey = (type: string) => `settings.webhook_event_desc_${type.replace(/[.-]/g, '_')}`
const shortTime = (iso: string | null) => (iso ? iso.slice(0, 19).replace('T', ' ') : '—')

function WebhooksTab() {
  const { t } = useLanguage()
  const confirm = useConfirm()
  const { undoable } = useToast()
  const [hooks,    setHooks]    = useState<Webhook[]>([])
  const [loading,  setLoading]  = useState(true)
  const [error,    setError]    = useState<string | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [url,      setUrl]      = useState('')
  const [events,   setEvents]   = useState<string[]>([])
  const [saving,   setSaving]   = useState(false)
  const [eventTypes, setEventTypes] = useState<string[]>(FALLBACK_WEBHOOK_EVENTS)
  // The signing secret is visible exactly once, after create or rotate.
  const [secret,   setSecret]   = useState<{ id: string; value: string } | null>(null)
  const [copied,   setCopied]   = useState(false)
  const [busy,     setBusy]     = useState<string | null>(null)
  const [logOf,    setLogOf]    = useState<string | null>(null)
  const [log,      setLog]      = useState<WebhookDelivery[]>([])
  const [logLoading, setLogLoading] = useState(false)

  const load = useCallback(() => {
    listWebhooks()
      .then(setHooks)
      .catch(e => setError(friendlyError(e)))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { load() }, [load])
  useEffect(() => {
    listWebhookEvents()
      .then(r => { if (r.events.length) setEventTypes(r.events.map(e => e.type)) })
      .catch(() => { /* keep the fallback list */ })
  }, [])

  const loadLog = useCallback((id: string) => {
    setLogLoading(true)
    listWebhookDeliveries(id)
      .then(setLog)
      .catch(e => setError(friendlyError(e)))
      .finally(() => setLogLoading(false))
  }, [])

  const openLog = (id: string) => {
    if (logOf === id) { setLogOf(null); return }
    setLogOf(id); setLog([]); loadLog(id)
  }

  const handleCreate = async () => {
    if (!url.startsWith('https://') || !events.length) return
    setSaving(true); setError(null)
    try {
      const made = await createWebhook(url, events)
      setSecret({ id: made.id, value: made.secret }); setCopied(false)
      setUrl(''); setEvents([]); setShowForm(false); load()
    }
    catch (e: any) { setError(friendlyError(e)) }
    finally { setSaving(false) }
  }

  const copySecret = () => {
    if (!secret) return
    navigator.clipboard.writeText(secret.value)
    setCopied(true); setTimeout(() => setCopied(false), 2000)
  }

  const handleRotate = async (id: string) => {
    if (!(await confirm({
      title: t('settings.webhook_rotate_title'), message: t('settings.webhook_rotate_confirm'), danger: true,
    }))) return
    setBusy(id); setError(null)
    try {
      const r = await rotateWebhookSecret(id)
      setSecret({ id, value: r.secret }); setCopied(false); load()
    } catch (e: any) { setError(friendlyError(e)) }
    finally { setBusy(null) }
  }

  const handleTest = async (id: string) => {
    setBusy(id); setError(null)
    try {
      await sendWebhookTest(id)
      setLogOf(id); setLog([]); loadLog(id)
      // The worker picks it up within seconds: look again shortly after.
      setTimeout(() => loadLog(id), 4000)
    } catch (e: any) { setError(friendlyError(e)) }
    finally { setBusy(null) }
  }

  const handleEnable = async (id: string) => {
    setBusy(id); setError(null)
    try { await enableWebhook(id); load() }
    catch (e: any) { setError(friendlyError(e)) }
    finally { setBusy(null) }
  }

  // Re-adding a webhook is retyping a URL and ticking boxes, so the modal
  // was pure friction. The row leaves at once and the DELETE is held back for
  // the length of the undo window.
  const handleDelete = (id: string) => {
    const hook = hooks.find(h => h.id === id)
    if (!hook) return
    const index = hooks.findIndex(h => h.id === id)
    undoable({
      title:     t('settings.webhook_deleted'),
      message:   hook.url,
      undoLabel: t('common.undo'),
      apply:  () => setHooks(prev => prev.filter(h => h.id !== id)),
      revert: () => setHooks(prev => {
        if (prev.some(h => h.id === id)) return prev
        const next = [...prev]
        next.splice(index < 0 ? next.length : index, 0, hook)
        return next
      }),
      commit: () => deleteWebhook(id),
      onCommitError: (e: unknown) => { setError(errorOr(e, t('common.error'))); load() },
    })
  }

  const toggleEvent = (id: string) =>
    setEvents(e => e.includes(id) ? e.filter(x => x !== id) : [...e, id])

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ fontSize: 12, color: 'var(--dim)' }}>
          {t('settings.webhooks_desc')}
        </div>
        <Button variant="primary" size="sm" icon={<Plus size={12} />} data-voice-opens onClick={() => setShowForm(v => !v)}>
          {t('settings.add_webhook')}
        </Button>
      </div>

      {showForm && (
        <Card tone="inset" radius={8} padding="16px 18px" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div>
            <label style={{ fontSize: 11, color: 'var(--dim)', display: 'block', marginBottom: 4 }}>{t('settings.endpoint_url')}</label>
            <Input
              placeholder={t('settings.webhook_url_placeholder')}
              value={url}
              onChange={e => setUrl(e.target.value)}
              style={{ width: '100%', fontSize: 12 }}
            />
            {url && !url.startsWith('https://') && (
              <div style={{ fontSize: 11, color: '#C0504D', marginTop: 3 }}>{t('settings.must_start_https')}</div>
            )}
          </div>
          <div>
            <label style={{ fontSize: 11, color: 'var(--dim)', display: 'block', marginBottom: 6 }}>{t('settings.events_to_subscribe')}</label>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {eventTypes.map(type => {
                const desc = t(eventDescKey(type))
                return (
                  <label key={type} style={{ display: 'flex', alignItems: 'flex-start', gap: 8, cursor: 'pointer', fontSize: 12 }}>
                    <input type="checkbox" checked={events.includes(type)} onChange={() => toggleEvent(type)} style={{ accentColor: 'var(--accent)', marginTop: 2 }} />
                    <span>
                      <span style={{ fontWeight: 600 }}>{webhookEventLabel(t, type)}</span>
                      <span style={{ fontFamily: 'monospace', fontSize: 10.5, color: 'var(--dim)', marginLeft: 6 }}>{type}</span>
                      {desc !== eventDescKey(type) && (
                        <span style={{ display: 'block', fontSize: 11, color: 'var(--dim)' }}>{desc}</span>
                      )}
                    </span>
                  </label>
                )
              })}
            </div>
          </div>
          <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
            <Button variant="ghost" size="sm" onClick={() => { setShowForm(false); setUrl(''); setEvents([]) }}>{t('common.cancel')}</Button>
            <Button
              variant="primary" size="sm" loading={saving}
              disabled={!url.startsWith('https://') || !events.length}
              onClick={handleCreate}
            >
              {t('common.save')}
            </Button>
          </div>
        </Card>
      )}

      {secret && (
        <div style={{ padding: '14px 16px', borderRadius: 8, background: 'rgba(46,139,98,0.07)', border: '1px solid rgba(46,139,98,0.25)' }}>
          <div style={{ fontSize: 12, color: '#2E8B62', fontWeight: 600, marginBottom: 4 }}>
            {t('settings.webhook_secret_title')}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--dim)', marginBottom: 8 }}>
            {t('settings.webhook_secret_shown_once')}
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <Input
              readOnly value={secret.value}
              style={{ flex: 1, fontSize: 11, fontFamily: 'monospace', background: 'var(--surface)' }}
            />
            <Button variant="secondary" size="sm" icon={copied ? <Check size={12} /> : <Copy size={12} />} onClick={copySecret}>
              {copied ? t('settings.copied') : t('settings.copy')}
            </Button>
            <button onClick={() => setSecret(null)} aria-label={t('common.close')} style={{ all: 'unset', cursor: 'pointer', color: 'var(--dim)' }}>
              <X size={16} aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      {error && (
        <div style={{ fontSize: 12, color: '#C0504D', display: 'flex', gap: 6, alignItems: 'center' }}>
          <AlertTriangle size={13} />{error}
        </div>
      )}

      {loading ? (
        <div style={{ textAlign: 'center', padding: 32 }}><Spinner /></div>
      ) : hooks.length === 0 ? (
        <div className="auto-empty">
          <span className="auto-empty-icon"><WebhookIcon size={18} aria-hidden="true" /></span>
          {t('settings.no_webhooks')}
        </div>
      ) : (
        <div className="auto-table"><table className="data-table">
          <thead>
            <tr>
              <th>{t('settings.col_url')}</th><th>{t('settings.col_events')}</th>
              <th>{t('settings.webhook_col_state')}</th><th>{t('settings.col_created')}</th><th></th>
            </tr>
          </thead>
          <tbody>
            {hooks.map(h => (
              <tr key={h.id}>
                <td style={{ fontFamily: 'monospace', fontSize: 11, maxWidth: 220, overflow: 'hidden', overflowWrap: 'anywhere' }}>{h.url}</td>
                <td style={{ fontSize: 11 }}>{h.events.map(e => webhookEventLabel(t, e)).join(', ')}</td>
                <td>
                  {h.disabled_at
                    ? <Badge variant="danger">{t('settings.webhook_state_disabled')}</Badge>
                    : <Badge variant="success">{t('settings.webhook_state_active')}</Badge>}
                  {h.warehouse_ids !== null && (
                    <Badge variant="muted" style={{ marginLeft: 4 }}>{t('settings.webhook_state_scoped')}</Badge>
                  )}
                </td>
                <td style={{ fontSize: 11, color: 'var(--dim)' }}>{h.created_at.slice(0, 10)}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <Button variant="ghost" size="sm" onClick={() => openLog(h.id)}>
                    {t('settings.webhook_log')}
                  </Button>{' '}
                  <Button variant="secondary" size="sm" loading={busy === h.id} onClick={() => handleTest(h.id)}>
                    {t('settings.webhook_send_test')}
                  </Button>{' '}
                  <Button variant="secondary" size="sm" disabled={busy === h.id} onClick={() => handleRotate(h.id)}>
                    {t('settings.webhook_rotate')}
                  </Button>{' '}
                  {h.disabled_at && (
                    <><Button variant="primary" size="sm" disabled={busy === h.id} onClick={() => handleEnable(h.id)}>
                      {t('settings.webhook_enable')}
                    </Button>{' '}</>
                  )}
                  <Button variant="danger" size="sm" icon={<Trash2 size={11} />} onClick={() => handleDelete(h.id)}>
                    {t('common.delete')}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table></div>
      )}

      {logOf && (
        <Card tone="inset" radius={8} padding="14px 16px" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div style={{ fontSize: 12, fontWeight: 600 }}>{t('settings.webhook_log_title')}</div>
            <Button variant="ghost" size="sm" loading={logLoading} onClick={() => loadLog(logOf)}>
              {t('common.retry')}
            </Button>
          </div>
          {!logLoading && log.length === 0 ? (
            <div style={{ fontSize: 12, color: 'var(--dim)' }}>{t('settings.webhook_log_empty')}</div>
          ) : (
            <div className="auto-table"><table className="data-table">
              <thead>
                <tr>
                  <th>{t('settings.webhook_log_col_time')}</th><th>{t('settings.col_events')}</th>
                  <th>{t('settings.webhook_log_col_status')}</th><th>{t('settings.webhook_log_col_attempts')}</th>
                  <th>{t('settings.webhook_log_col_code')}</th><th>{t('settings.webhook_log_col_next')}</th>
                </tr>
              </thead>
              <tbody>
                {log.map(d => (
                  <tr key={d.id}>
                    <td style={{ fontSize: 11 }}>{shortTime(d.created_at)}</td>
                    <td style={{ fontSize: 11 }}>
                      {d.is_test ? t('settings.webhook_test_event') : webhookEventLabel(t, d.event_type)}
                    </td>
                    <td>
                      <Badge variant={DELIVERY_VARIANT[d.status] ?? 'muted'}>
                        {t(`settings.webhook_status_${d.status}`)}
                      </Badge>
                      {d.last_error && (
                        <div style={{ fontSize: 10.5, color: 'var(--dim)' }}>{failureTokenText(t, d.last_error)}</div>
                      )}
                    </td>
                    <td style={{ fontSize: 11 }}>{d.attempts}</td>
                    <td style={{ fontSize: 11 }}>{d.last_status_code ?? '—'}</td>
                    <td style={{ fontSize: 11, color: 'var(--dim)' }}>{d.status === 'pending' ? shortTime(d.next_attempt_at) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
        </Card>
      )}
    </div>
  )
}

// ── Schedules tab ─────────────────────────────────────────────────────────────
function SchedulesTab() {
  const { t, lang } = useLanguage()
  const confirm = useConfirm()
  const narrow = useIsNarrow()
  const [sessions,   setSessions]  = useState<SessionInfo[]>([])
  const [sessionsLoaded, setSessionsLoaded] = useState(false)
  const [sessionId,  setSessionId] = useState<string>('')
  const [schedule,   setSchedule]  = useState<JobSchedule | null>(null)
  const [loading,    setLoading]   = useState(false)
  const [saving,     setSaving]    = useState(false)
  const [deleting,   setDeleting]  = useState(false)
  const [error,      setError]     = useState<string | null>(null)
  const [saved,      setSaved]     = useState(false)
  const [cronExpr,   setCron]      = useState(DEFAULT_CRON)
  const [enabled,    setEnabled]   = useState(true)
  const [fast,       setFast]      = useState(false)
  // Everything already armed, whatever session it belongs to. This form opens on
  // the FIRST completed session, so an admin whose retrain lives on another one
  // saw an empty "create a schedule" form and no sign the first existed.
  const [allSchedules, setAllSchedules] =
    useState<Array<JobSchedule & { session_name: string }>>([])

  const [tz, setTz] = useState<TenantTimezone | null>(null)
  const [history, setHistory] = useState<ScheduleRun[]>([])

  // Instants render in the COMPANY's zone, not the reader's browser. The cron
  // is read there now, so "cada lunes a las 6am" and this hour have to agree —
  // on a laptop set to another zone they did not, and the screen contradicted
  // the picker sitting right above it. Falls back to browser-local only while
  // the zone is still loading or unavailable.
  const inTenantZone = (iso: string) => new Date(iso).toLocaleString(lang, {
    ...(tz ? { timeZone: tz.timezone } : {}), dateStyle: 'short', timeStyle: 'short',
  })

  // Why a run did not train, as a sentence in the reader's language; a run that
  // did start shows the engine's own error when it failed.
  const runDetail = (run: ScheduleRun): string => {
    if (run.reason) {
      const key = `schedule.run_reason.${run.reason}`
      const text = t(key, run.reason_params ?? {})
      return text === key ? trainingFailureText('', t, true) : text
    }
    return run.error ? trainingFailureText(run.error, t, true) : ''
  }

  const reloadAll = useCallback(() => {
    listSchedules().then(setAllSchedules).catch(() => setAllSchedules([]))
    getTenantTimezone().then(r => setTz(r.current)).catch(() => setTz(null))
    listScheduleHistory(10).then(setHistory).catch(() => setHistory([]))
  }, [])

  useEffect(() => {
    getSessions()
      .then(ss => {
        // Never a back-test: each run trains a new ordinary session from the
        // template, so a schedule on one would plan on truncated history.
        const completed = planningSessions(ss)
        setSessions(completed)
        if (completed.length) setSessionId(completed[0].session_id)
        setSessionsLoaded(true)
      })
      .catch(e => setError(friendlyError(e)))
    reloadAll()
  }, [reloadAll])

  useEffect(() => {
    if (!sessionId) return
    setLoading(true); setSchedule(null); setError(null)
    getSchedule(sessionId)
      .then(s => {
        if (s) { setSchedule(s); setCron(s.cron_expr); setEnabled(s.enabled); setFast(s.retrain_mode === 'reforecast') }
        else { setSchedule(null); setCron(DEFAULT_CRON); setEnabled(true); setFast(false) }
      })
      .catch(e => setError(friendlyError(e)))
      .finally(() => setLoading(false))
  }, [sessionId])

  const handleSave = async () => {
    setSaving(true); setError(null)
    try {
      const s = await saveSchedule(sessionId, cronExpr, enabled, fast ? 'reforecast' : 'refit')
      setSchedule(s); setSaved(true); setTimeout(() => setSaved(false), 3000)
      // The "already scheduled" list exists so nobody arms a second schedule
      // without seeing the first — it has to include the one just armed.
      // Measured: saved a schedule, /schedules returned it, the list stayed
      // empty until a full page reload.
      reloadAll()
    } catch (e: any) { setError(friendlyError(e)) }
    finally { setSaving(false) }
  }

  const handleDelete = async () => {
    if (!(await confirm({ title: t('settings.remove_schedule_confirm'), danger: true }))) return
    setDeleting(true)
    try { await deleteSchedule(sessionId); setSchedule(null); reloadAll() }
    catch (e: any) { setError(friendlyError(e)) }
    finally { setDeleting(false) }
  }

  // Nothing to schedule yet: one step, not a form with an empty picker.
  if (sessionsLoaded && sessions.length === 0) {
    return (
      <EmptyState
        icon={<Clock size={22} />}
        title={t('settings.schedules_empty_title')}
        body={t('settings.schedules_empty_body')}
        actions={[{ label: t('hoy.empty_cta_primary'), href: '/ventas' }]}
      />
    )
  }

  // Phone: what is armed and what ran as card lists, the form as full-width
  // native pickers, and Save pinned above the tab bar.
  if (narrow) {
    const cronLabel = (expr: string) => describeCron(expr, t)
    const labelStyle: React.CSSProperties = { fontSize: 13, fontWeight: 600, color: 'var(--muted)', display: 'block', marginBottom: 6 }
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
        <p style={{ margin: '0 4px 14px', fontSize: 13, color: 'var(--muted)', lineHeight: 1.5 }}>
          {t('settings.schedules_desc')}
        </p>

        {allSchedules.length > 0 && (
          <MobileSection title={t('settings.schedules_active_title')}>
            <MobileList>
              {allSchedules.map(sc => (
                <MobileCard
                  key={sc.id}
                  title={sc.session_name}
                  subtitle={sc.last_error
                    ? `${t('settings.schedule_last_error')} ${trainingFailureText(sc.last_error, t)}`
                    : sc.next_run && sc.enabled
                      ? `${cronLabel(sc.cron_expr)} · ${t('settings.next_run')} ${inTenantZone(sc.next_run)}`
                      : cronLabel(sc.cron_expr)}
                  status={sc.last_error
                    ? { label: t('common.error'), tone: 'danger' }
                    : !sc.enabled ? { label: t('settings.schedule_paused'), tone: 'neutral' } : undefined}
                  selected={sc.session_id === sessionId}
                  onClick={() => setSessionId(sc.session_id)}
                />
              ))}
            </MobileList>
          </MobileSection>
        )}

        <MobileSection>
          <div style={{
            background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 14,
            padding: 14, display: 'flex', flexDirection: 'column', gap: 14,
          }}>
            <label data-tour="settings.session">
              <span style={labelStyle}>{t('settings.session_label')}</span>
              <Select chevron value={sessionId} onChange={e => setSessionId(e.target.value)} style={{ width: '100%' }}>
                {sessions.length === 0 && <option value="">{t('settings.no_completed_sessions')}</option>}
                {sessions.map(s => <option key={s.session_id} value={s.session_id}>{s.name}</option>)}
              </Select>
            </label>

            {loading ? (
              <div style={{ textAlign: 'center', padding: 20 }}><Spinner /></div>
            ) : sessionId ? (
              <>
                <div data-tour="settings.frequency">
                  <span style={labelStyle}>{t('settings.frequency')}</span>
                  <CronPicker value={cronExpr} onChange={setCron} />
                </div>
                <label style={{ display: 'flex', alignItems: 'flex-start', gap: 12, minHeight: 44, cursor: 'pointer', fontSize: 14, color: 'var(--text)', lineHeight: 1.45 }}>
                  <input type="checkbox" checked={fast} onChange={e => setFast(e.target.checked)}
                         style={{ accentColor: 'var(--accent)', margin: '3px 0 0' }} />
                  <span>{t('routine.fast_label')}<span style={{ display: 'block', fontSize: 12.5, color: 'var(--dim)' }}>{t('routine.fast_help')}</span></span>
                </label>
                <MorningRoutine fast={fast} />
                <label data-tour="settings.enabled" style={{
                  display: 'flex', alignItems: 'center', gap: 12, minHeight: 44, cursor: 'pointer', fontSize: 15, color: 'var(--text)',
                }}>
                  <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)}
                         style={{ accentColor: 'var(--accent)', margin: 0 }} />
                  {t('settings.schedule_enabled')}
                </label>
                {schedule?.next_run && (
                  <div style={{ fontSize: 13, color: 'var(--dim)', lineHeight: 1.6 }}>
                    {t('settings.next_run')} <strong style={{ color: 'var(--text)' }}>{inTenantZone(schedule.next_run)}</strong>
                    {tz && <div>{t('settings.schedule_timezone_note', { zone: timezoneLabel(t, tz.timezone, tz.label) })}</div>}
                  </div>
                )}
              </>
            ) : (
              <div style={{ textAlign: 'center', padding: 16, color: 'var(--dim)', fontSize: 14 }}>
                {t('settings.no_sessions_available')}
              </div>
            )}
            {error && (
              <div role="alert" style={{ fontSize: 13, color: '#C0504D', display: 'flex', gap: 8, alignItems: 'flex-start' }}>
                <AlertTriangle size={15} style={{ flexShrink: 0, marginTop: 1 }} aria-hidden="true" />{error}
              </div>
            )}
          </div>
        </MobileSection>

        {history.length > 0 && (
          <MobileSection title={t('settings.schedule_history_title')}>
            <MobileList>
              {history.map(run => (
                <MobileCard
                  key={run.id}
                  title={run.session_name}
                  subtitle={runDetail(run) ? `${inTenantZone(run.created_at)} · ${runDetail(run)}` : inTenantZone(run.created_at)}
                  status={{
                    label: t(`settings.schedule_run_${run.status.toLowerCase()}`),
                    tone: run.status === 'FAILED' ? 'danger' : run.status === 'COMPLETED' ? 'success' : 'neutral',
                  }}
                />
              ))}
            </MobileList>
          </MobileSection>
        )}

        {sessionId && !loading && (
          <StickyActionBar>
            {schedule && (
              <button type="button" className="mobile-btn mobile-btn-secondary" style={{ color: 'var(--danger)', flex: '0 1 40%' }}
                      disabled={deleting} onClick={handleDelete}>
                {deleting ? <Spinner size={16} /> : <Trash2 size={16} aria-hidden="true" />}{t('settings.remove')}
              </button>
            )}
            <button type="button" className="mobile-btn mobile-btn-primary" data-tour="settings.save"
                    disabled={saving} onClick={handleSave}>
              {saving ? <Spinner size={16} /> : saved ? <Check size={18} aria-hidden="true" /> : null}
              {saved ? t('settings.saved') : schedule ? t('settings.update_schedule') : t('settings.save_schedule')}
            </button>
          </StickyActionBar>
        )}
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ fontSize: 12, color: 'var(--dim)' }}>
        {t('settings.schedules_desc')}
      </div>

      {/* What is armed right now, across every session. The form below edits ONE
          session and opens on the first one, so this is the only place the state
          of the feature is visible without guessing which session to pick. */}
      {allSchedules.length > 0 && (
        <div style={{ border: '1px solid var(--border)', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '7px 12px', background: 'var(--surface)', fontSize: 11,
                        fontWeight: 700, color: 'var(--dim)', textTransform: 'uppercase',
                        letterSpacing: '0.05em' }}>
            {t('settings.schedules_active_title')}
          </div>
          {allSchedules.map(sc => (
            <button
              key={sc.id}
              onClick={() => setSessionId(sc.session_id)}
              style={{ all: 'unset', cursor: 'pointer', display: 'flex', width: '100%',
                       boxSizing: 'border-box', gap: 10, flexWrap: 'wrap',
                       alignItems: 'center', padding: '8px 12px', fontSize: 12,
                       borderTop: '1px solid var(--border)' }}
            >
              <span style={{ fontWeight: 600, color: 'var(--text)' }}>{sc.session_name}</span>
              <span style={{ color: 'var(--dim)' }}>
                {describeCron(sc.cron_expr, t)}
              </span>
              {!sc.enabled && (
                <span style={{ color: 'var(--dim)' }}>· {t('settings.schedule_paused')}</span>
              )}
              {sc.next_run && sc.enabled && (
                <span style={{ color: 'var(--dim)' }}>
                  · {t('settings.next_run')} {inTenantZone(sc.next_run)}
                </span>
              )}
              {/* A trigger that has been failing for weeks used to look exactly
                  like a healthy one. */}
              {sc.last_error && (
                <span style={{ color: 'var(--signal-order-now-fg)' }}>
                  · {t('settings.schedule_last_error')} {trainingFailureText(sc.last_error, t)}
                </span>
              )}
            </button>
          ))}
        </div>
      )}

      {/* What the scheduler HAS done, not just what it will do next. The
          schedule row keeps only the last run, so a trigger that fails every
          other night looked healthy between failures. */}
      {history.length > 0 && (
        <div style={{ border: '1px solid var(--border)', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '7px 12px', background: 'var(--surface)', fontSize: 11,
                        fontWeight: 700, color: 'var(--dim)', textTransform: 'uppercase',
                        letterSpacing: '0.05em' }}>
            {t('settings.schedule_history_title')}
          </div>
          {history.map(run => (
            <div key={run.id}
                 style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'baseline',
                          padding: '7px 12px', fontSize: 12,
                          borderTop: '1px solid var(--border)' }}>
              <span style={{ color: 'var(--dim)' }}>
                {inTenantZone(run.created_at)}
              </span>
              <span style={{ fontWeight: 600, color: 'var(--text)' }}>{run.session_name}</span>
              <span style={{ color: run.status === 'FAILED' ? 'var(--signal-order-now-fg)'
                                   : run.status === 'COMPLETED' ? 'var(--signal-ok-fg)'
                                   : 'var(--dim)' }}>
                {t(`settings.schedule_run_${run.status.toLowerCase()}`)}
              </span>
              {runDetail(run) && (
                <span style={{ color: 'var(--dim)', maxWidth: 420, whiteSpace: 'normal' }}>
                  {runDetail(run)}
                </span>
              )}
            </div>
          ))}
        </div>
      )}

      <div data-tour="settings.session" style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <label style={{ fontSize: 12, color: 'var(--dim)', whiteSpace: 'nowrap' }}>{t('settings.session_label')}</label>
        <Select
          chevron
          value={sessionId}
          onChange={e => setSessionId(e.target.value)}
          style={{ fontSize: 12, flex: 1, maxWidth: 340 }}
        >
          {sessions.length === 0 && <option value="">{t('settings.no_completed_sessions')}</option>}
          {sessions.map(s => (
            <option key={s.session_id} value={s.session_id}>{s.name}</option>
          ))}
        </Select>
      </div>

      {loading ? (
        <div style={{ textAlign: 'center', padding: 32 }}><Spinner /></div>
      ) : sessionId ? (
        <Card tone="inset" padding="18px 20px" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div data-tour="settings.frequency">
            <label style={{ fontSize: 12, fontWeight: 600, display: 'block', marginBottom: 8 }}>{t('settings.frequency')}</label>
            <CronPicker value={cronExpr} onChange={setCron} compact />
          </div>

          <label style={{ display: 'flex', alignItems: 'flex-start', gap: 8, cursor: 'pointer', fontSize: 12, lineHeight: 1.45 }}>
            <input type="checkbox" checked={fast} onChange={e => setFast(e.target.checked)} style={{ accentColor: 'var(--accent)', marginTop: 2 }} />
            <span>{t('routine.fast_label')}<span style={{ display: 'block', color: 'var(--dim)' }}>{t('routine.fast_help')}</span></span>
          </label>

          <MorningRoutine fast={fast} />

          <label data-tour="settings.enabled" style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 12 }}>
            <input type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} style={{ accentColor: 'var(--accent)' }} />
            {t('settings.schedule_enabled')}
          </label>

          {schedule?.next_run && (
            <div style={{ fontSize: 11, color: 'var(--dim)', lineHeight: 1.6 }}>
              {t('settings.next_run')} <strong style={{ color: 'var(--text)' }}>{inTenantZone(schedule.next_run)}</strong>
              {/* Whose clock the hours in the picker refer to. The cron is now
                  read in the tenant's timezone, so "cada lunes a las 6am" means
                  6am there — but only if the screen says where "there" is. */}
              {tz && (
                <div>{t('settings.schedule_timezone_note', {
                  zone: timezoneLabel(t, tz.timezone, tz.label),
                })}</div>
              )}
            </div>
          )}

          {error && (
            <div style={{ fontSize: 12, color: '#C0504D', display: 'flex', gap: 6, alignItems: 'center' }}>
              <AlertTriangle size={13} />{error}
            </div>
          )}

          <div data-tour="settings.save" style={{ display: 'flex', gap: 8 }}>
            <Button variant="primary" size="sm" loading={saving} onClick={handleSave}>
              {schedule ? t('settings.update_schedule') : t('settings.save_schedule')}
            </Button>
            {schedule && (
              <Button variant="danger" size="sm" loading={deleting} icon={<Trash2 size={11} />} onClick={handleDelete}>
                {t('settings.remove')}
              </Button>
            )}
            {saved && <span style={{ fontSize: 12, color: '#2E8B62', alignSelf: 'center' }}>{t('settings.saved')}</span>}
          </div>
        </Card>
      ) : (
        <div style={{ textAlign: 'center', padding: 32, color: 'var(--dim)', fontSize: 13 }}>
          {t('settings.no_sessions_available')}
        </div>
      )}
    </div>
  )
}

// ── Page ─────────────────────────────────────────────────────────────────────
/**
 * Two of the three tabs are hidden, because neither does what its UI implies.
 *
 * · API keys: a key can be created and listed, and then authenticates nothing
 *   — no endpoint accepts one. The tab shipped its own "coming soon" banner,
 *   which is an admission that the screen was misleading, not a fix for it.
 * · Webhooks (HISTORY, enabled again 2026-10-05): the delivery was a single
 *   POST with no retry and only two events, both about training runs. It is now
 *   a durable, retried, logged delivery of business events.
 *
 * A control that does nothing is worse than an absent one: it spends the
 * user's trust and their time. They come back by flipping these to true —
 * the tabs and their components are untouched underneath.
 */
const ENABLED: Record<Tab, boolean> = {
  // Turned on 2026-08-11. It was off because keys could not authenticate against
  // the API — true when the flag was written, false now: the public surface was
  // walked end to end with a real key (docs/public-api.md). With the tab off
  // there was no way to obtain a key from the product at all, so the API existed
  // for nobody.
  'api-keys':  true,
  // Turned on 2026-10-05, with what it was missing: durable queue with retries
  // and backoff, a delivery log, business events (orders, stockouts,
  // commitments) and a signing secret the owner can finally see and rotate.
  'webhooks':  true,
  'schedules': true,
}

// Schedules first: it is the one thing on this screen a distributor actually
// uses (the landing sells it), while api-keys and webhooks are for wiring up
// an ERP — nobody, for most tenants. `TABS[0]` below is also the page's
// default tab, so this order is the only place that decision lives.
const ALL_TABS: { id: Tab; labelKey: string; Icon: React.ComponentType<any> }[] = [
  { id: 'schedules',  labelKey: 'settings.tab_schedules',  Icon: Clock },
  { id: 'api-keys',   labelKey: 'settings.tab_api_keys',   Icon: Key },
  { id: 'webhooks',   labelKey: 'settings.tab_webhooks',   Icon: WebhookIcon },
]
const TABS = ALL_TABS.filter(tab => ENABLED[tab.id])

export default function SettingsPage() {
  const { t } = useLanguage()
  const [tab, setTab] = useState<Tab>(TABS[0]?.id ?? 'schedules')
  const narrow = useIsNarrow()

  if (narrow) {
    return (
      <MobileFormScope>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <p style={{ margin: '0 4px', fontSize: 13, color: 'var(--muted)', lineHeight: 1.5 }}>{t('settings.subtitle')}</p>
          {TABS.length > 1 && (
            <MobileTabs
              ariaLabel={t('settings.title')}
              value={tab}
              onChange={id => setTab(id as Tab)}
              tabs={TABS.map(({ id, labelKey, Icon }) => ({ id, label: t(labelKey), icon: <Icon size={14} /> }))}
            />
          )}
          <div key={tab} className="page-enter" data-tour={`settings.${tab}`}>
            {ENABLED['api-keys']  && tab === 'api-keys'  && <FeatureGate feature="api"><ApiKeysTab /></FeatureGate>}
            {ENABLED['webhooks']  && tab === 'webhooks'  && <FeatureGate feature="api"><WebhooksTab /></FeatureGate>}
            {ENABLED['schedules'] && tab === 'schedules' && <SchedulesTab />}
            {ENABLED['schedules'] && tab === 'schedules' && <RunDurationsPanel />}
          </div>
        </div>
      </MobileFormScope>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div>
        {/* The top bar already says "Automatización": only the purpose here. */}
        <div style={{ fontSize: 12, color: 'var(--dim)' }}>
          {t('settings.subtitle')}
        </div>
      </div>

      {/* Tab bar — pointless with a single tab, so it only renders when there
          is a choice to make. */}
      {TABS.length > 1 && (
      <div className="auto-tabs" role="tablist">
        {TABS.map(({ id, labelKey, Icon }) => {
          const active = tab === id
          return (
            <button
              key={id}
              onClick={() => setTab(id)}
              data-tour={`settings.${id}`}
              role="tab" aria-selected={active}
              className={`auto-tab${active ? ' is-active' : ''}`}
            >
              <Icon size={13} />
              {t(labelKey)}
            </button>
          )
        })}
      </div>
      )}

      {/* Tab content. Each arm is gated too, so a stale `tab` in state can
          never render a disabled surface.

          The tour anchor lives here rather than on a tab button: with one tab
          left there is no tab bar, and an anchor that only exists when the bar
          is drawn left the tour pointing at nothing. */}
      <Card padding="24px 28px" radius={14} data-tour={`settings.${tab}`} style={{ boxShadow: '0 1px 2px rgba(15,23,42,0.04)' }}>
        {ENABLED['api-keys']  && tab === 'api-keys'  && <FeatureGate feature="api"><ApiKeysTab /></FeatureGate>}
        {ENABLED['webhooks']  && tab === 'webhooks'  && <FeatureGate feature="api"><WebhooksTab /></FeatureGate>}
        {ENABLED['schedules'] && tab === 'schedules' && <SchedulesTab />}
      </Card>
      {ENABLED['schedules'] && tab === 'schedules' && <RunDurationsPanel />}
    </div>
  )
}
