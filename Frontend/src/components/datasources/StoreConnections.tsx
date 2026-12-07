'use client'
/**
 * "Tienda en línea": Shopify, MercadoLibre and Tiendanube connections (beta).
 *
 * The backend (backend/commerce/) reads sales and, when asked, stock from the
 * store and writes NOTHING back. Nothing loads before the person has passed
 * "Probar conexión" (a staged check that says in words which stage failed) and
 * may look at "Vista previa". The first sync creates the sales dataset; later
 * syncs re-read the last days and swap them in. This card is the whole surface.
 */
import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Circle, PauseCircle, XCircle } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/contexts/ToastContext'
import { translateErrorParts } from '@/lib/errorMessage'
import { getUser } from '@/lib/auth'
import {
  createShopifyConnection, deleteStoreConnection, getStoreConnections, getStoreVendors,
  previewStoreConnection, probeStoreCredentials, startStoreOauth, syncStoreConnection,
  testStoreConnection, updateStoreConnection,
  type StoreConnection, type StorePreview, type StoreProbe, type StoreReport, type StoreVendor,
  type StoreVendorInfo,
} from '@/lib/api'

const C = {
  border: 'var(--border)', border2: 'var(--border2, var(--border))', text: 'var(--text)',
  muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)', surface: 'var(--surface)',
  green: 'var(--green, #16a34a)', danger: 'var(--danger)', warn: 'var(--warning, #b45309)',
}
const COUNTRIES = ['AR', 'BR', 'CL', 'CO', 'MX', 'PE', 'UY'] as const
const VENDORS: StoreVendor[] = ['shopify', 'mercadolibre', 'tiendanube']

const input: React.CSSProperties = {
  padding: '8px 10px', borderRadius: 8, border: `1px solid ${C.border2}`, background: 'var(--bg, transparent)',
  color: C.text, fontSize: 13, minHeight: 36, width: '100%',
}
const label: React.CSSProperties = { display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: C.muted, fontWeight: 600 }

export function Beta() {
  const { t } = useLanguage()
  return (
    <span style={{ fontSize: 10.5, fontWeight: 700, padding: '2px 7px', borderRadius: 999, border: `1px solid ${C.warn}`, color: C.warn, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
      {t('commerce.beta')}
    </span>
  )
}

function Steps({ probe }: { probe: StoreProbe }) {
  const { t, lang } = useLanguage()
  return (
    <ul style={{ listStyle: 'none', margin: '8px 0 0', padding: 0, display: 'flex', flexDirection: 'column', gap: 4 }}>
      {probe.steps.map(s => {
        const Icon = s.status === 'ok' ? CheckCircle2 : s.status === 'failed' ? XCircle : Circle
        const tone = s.status === 'ok' ? C.green : s.status === 'failed' ? C.danger : C.dim
        const why = s.status === 'failed' && s.code
          ? translateErrorParts({ status: 400, code: s.code, params: s.params || {}, fieldErrors: [] }, lang) : null
        return (
          <li key={s.id} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', fontSize: 12.5 }}>
            <Icon size={14} aria-hidden="true" style={{ color: tone, marginTop: 2, flexShrink: 0 }} />
            <span style={{ color: C.text }}>
              <strong>{t(`commerce.step.${s.id}`)}</strong>{' '}
              <span style={{ color: tone }}>{t(`commerce.step_${s.status}`)}</span>
              {why && <span style={{ display: 'block', color: C.text, marginTop: 2 }}>{why}</span>}
            </span>
          </li>
        )
      })}
      {probe.ok && probe.facts?.history_limited_to_60_days === true && (
        <li style={{ fontSize: 12, color: C.warn }}>{t('commerce.history_limited')}</li>
      )}
    </ul>
  )
}

/** What a read could not use, in words. `prefix` is the catalogue branch whose
 *  `<kind>` / `warn.<code>` keys describe it; an unknown kind is left out rather
 *  than shown as a raw key. */
export function Report({ report, prefix = 'commerce.report', title }: { report: StoreReport; prefix?: string; title?: string }) {
  const { t } = useLanguage()
  const lines: string[] = []
  for (const [kind, n] of Object.entries(report.skipped || {})) {
    const samples = (report.samples?.[kind] || []).join(', ')
    const text = t(`${prefix}.${kind}`, { n, samples })
    if (text !== `${prefix}.${kind}`) lines.push(text)
  }
  for (const w of report.warnings || []) {
    const text = t(`${prefix}.warn.${w}`)
    if (text !== `${prefix}.warn.${w}`) lines.push(text)
  }
  if (!lines.length) return null
  return (
    <div style={{ marginTop: 8, fontSize: 12, color: C.text }}>
      <div style={{ color: C.dim, fontWeight: 600 }}>{title ?? t('commerce.report_title')}</div>
      <ul style={{ margin: '4px 0 0', paddingLeft: 18, lineHeight: 1.5 }}>
        {lines.map(l => <li key={l}>{l}</li>)}
      </ul>
    </div>
  )
}

function ConnectionCard({ conn, canEdit, onChanged, onRemoved, onData }: {
  conn: StoreConnection
  canEdit: boolean
  onChanged: (c: StoreConnection) => void
  onRemoved: (id: string) => void
  onData: () => void
}) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const confirm = useConfirm()
  const { addToast } = useToast()
  const [busy, setBusy] = useState<'test' | 'preview' | 'sync' | 'save' | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [probe, setProbe] = useState<StoreProbe | null>(conn.last_test)
  const [preview, setPreview] = useState<StorePreview | null>(null)

  const tested = !!conn.tested_at
  const hasData = !!conn.sales_dataset_id
  const when = (iso: string | null) => iso
    ? new Date(iso).toLocaleString(lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es',
      { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'
  const day = (iso: string | null) => iso
    ? new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString(
      lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es', { day: 'numeric', month: 'short', year: 'numeric' }) : '—'
  const codeText = (code: string | null, params?: Record<string, unknown> | null) => code
    ? translateErrorParts({ status: 400, code, params: params || {}, fieldErrors: [] }, lang) || code : ''

  const state = !conn.enabled && hasData ? 'paused'
    : conn.status === 'blocked' ? 'blocked' : conn.status === 'error' ? 'error'
      : conn.status === 'ok' ? 'ok' : tested ? 'tested' : 'untested'
  const tone = state === 'ok' ? C.green : state === 'blocked' ? C.danger : state === 'error' ? C.warn
    : state === 'paused' ? C.dim : C.muted
  const Icon = state === 'ok' ? CheckCircle2 : state === 'paused' ? PauseCircle
    : state === 'blocked' || state === 'error' ? AlertTriangle : Circle

  const act = async (kind: NonNullable<typeof busy>, fn: () => Promise<void>) => {
    setBusy(kind); setErr(null)
    try { await fn() } catch (e) { setErr(errorDetail(e)) } finally { setBusy(null) }
  }
  const refresh = async () => {
    const all = await getStoreConnections()
    const mine = all.find(c => c.id === conn.id)
    if (mine) onChanged(mine)
  }
  const doTest = () => act('test', async () => {
    const out = await testStoreConnection(conn.id)
    setProbe(out)
    await refresh()
  })
  const doPreview = () => act('preview', async () => { setPreview(await previewStoreConnection(conn.id)) })
  const doSync = () => act('sync', async () => {
    const out = await syncStoreConnection(conn.id)
    onChanged(out.connection)
    if (!out.run.error) {
      addToast(t('commerce.synced_toast'),
        t('commerce.synced_body', { rows: String(out.run.total_rows ?? '') }), 'success')
      onData()
    }
  })
  const change = (body: Parameters<typeof updateStoreConnection>[1]) => act('save', async () => {
    onChanged(await updateStoreConnection(conn.id, body))
  })
  const remove = async () => {
    if (!(await confirm({
      title: t('commerce.remove_title'), message: t('commerce.remove_body'),
      confirmLabel: t('commerce.btn_remove'), danger: true,
    }))) return
    await act('save', async () => { await deleteStoreConnection(conn.id); onRemoved(conn.id) })
  }
  const btn = (primary = false): React.CSSProperties => ({
    padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5,
    border: primary ? 'none' : `1px solid ${C.border2}`, background: primary ? C.accent : 'transparent',
    color: primary ? '#fff' : C.muted, cursor: busy ? 'wait' : 'pointer', opacity: busy ? 0.7 : 1, minHeight: 34,
  })
  const lastError = conn.last_error_code ? codeText(conn.last_error_code, conn.last_error_params) : null
  const stats = (conn.last_stats || {}) as Record<string, unknown>
  const saleReport = (stats.report || null) as StoreReport | null
  const stockCode = conn.stock_stats && typeof conn.stock_stats.code === 'string' ? conn.stock_stats.code : null

  return (
    <section aria-labelledby={`store-${conn.id}`} style={{ border: `1px solid ${state === 'blocked' ? C.danger : C.border}`, borderRadius: 10, padding: '12px 14px', background: C.surface }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
        <Icon size={16} aria-hidden="true" style={{ color: tone, marginTop: 2 }} />
        <div style={{ flex: 1, minWidth: 220 }}>
          <div id={`store-${conn.id}`} style={{ fontSize: 13.5, fontWeight: 700, color: C.text, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {conn.name} <span style={{ color: C.dim, fontWeight: 500 }}>· {t(`commerce.vendor.${conn.vendor}`)}</span> <Beta />
          </div>
          <div role="status" style={{ fontSize: 12.5, color: tone, fontWeight: 600, marginTop: 2 }}>
            {t(`commerce.state.${state}`, { date: day(conn.latest_date) })}
          </div>
          {/* A first load that failed leaves the connection off (enabled is set only
              when data arrives): its reason is the only thing the person came for. */}
          {lastError && (conn.enabled || !hasData) && (
            <div role="alert" style={{ fontSize: 12.5, color: C.text, marginTop: 4, lineHeight: 1.5 }}>{lastError}</div>
          )}
          {hasData && (
            <dl style={{ display: 'grid', gridTemplateColumns: 'max-content 1fr', gap: '3px 12px', margin: '10px 0 0', fontSize: 12 }}>
              <dt style={{ color: C.dim }}>{t('commerce.last_sync')}</dt><dd style={{ margin: 0, color: C.text }}>{when(conn.last_ok_at)}</dd>
              <dt style={{ color: C.dim }}>{t('commerce.dataset')}</dt><dd style={{ margin: 0, color: C.text }}>{conn.dataset_name || '—'}</dd>
              <dt style={{ color: C.dim }}>{t('commerce.stock_label')}</dt>
              <dd style={{ margin: 0, color: C.text }}>
                {!conn.sync_stock ? t('commerce.stock_off')
                  : conn.stock_state === 'held' ? t('commerce.stock_held', { code: codeText(stockCode) })
                    : conn.stock_state === 'error' ? t('commerce.stock_error', { code: codeText(stockCode) })
                      : conn.stock_state === 'ok' ? t('commerce.stock_ok') : '—'}
              </dd>
            </dl>
          )}
          {probe && !probe.ok && <Steps probe={probe} />}
          {probe && probe.ok && !hasData && <><div style={{ fontSize: 12.5, color: C.green, marginTop: 8 }}>{t('commerce.probe_ok')}</div><Steps probe={probe} /></>}
          {saleReport && <Report report={saleReport} />}
        </div>
      </div>

      {preview && (
        <div style={{ marginTop: 10, padding: '8px 10px', border: `1px dashed ${C.border2}`, borderRadius: 8, fontSize: 12.5, color: C.text }}>
          <div style={{ fontWeight: 600 }}>{t('commerce.preview_title')}</div>
          <div style={{ marginTop: 4 }}>
            {preview.sales.rows
              ? t('commerce.preview_sales', { rows: preview.sales.rows, skus: preview.sales.skus,
                from: day(preview.sales.first_date), to: day(preview.sales.last_date) })
              : t('commerce.preview_sales_none')}
          </div>
          {preview.stock.enabled && <div>{t('commerce.preview_stock', { rows: preview.stock.rows })}</div>}
          <Report report={preview.sales.report} />
          {preview.stock.enabled && <Report report={preview.stock.report} />}
        </div>
      )}

      {canEdit && (
        <>
          {hasData && (
            <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: 12.5, color: C.text, cursor: 'pointer', marginTop: 10 }}>
              <input type="checkbox" checked={conn.sync_stock} disabled={!!busy}
                onChange={e => change({ sync_stock: e.target.checked })} />
              {t('commerce.field_stock')}
            </label>
          )}
          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            <button type="button" onClick={doTest} disabled={!!busy} style={btn(!tested)}>
              {busy === 'test' ? t('commerce.working') : t('commerce.btn_probe')}
            </button>
            {tested && (
              <button type="button" onClick={doPreview} disabled={!!busy} style={btn()}>
                {busy === 'preview' ? t('commerce.working') : t('commerce.btn_preview')}
              </button>
            )}
            {tested && (
              <button type="button" onClick={doSync} disabled={!!busy || conn.running} style={btn(true)}>
                {busy === 'sync' || conn.running ? t('commerce.working')
                  : hasData ? t('commerce.btn_sync') : t('commerce.btn_first_sync')}
              </button>
            )}
            {hasData && (
              <button type="button" onClick={() => change({ enabled: !conn.enabled })} disabled={!!busy} style={btn()}>
                {conn.enabled && conn.status !== 'blocked' ? t('commerce.btn_pause') : t('commerce.btn_resume')}
              </button>
            )}
            <button type="button" onClick={remove} disabled={!!busy} style={{ ...btn(), color: C.danger }}>
              {t('commerce.btn_remove')}
            </button>
          </div>
        </>
      )}
      {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
    </section>
  )
}

function NewConnection({ vendors, onCreated }: { vendors: StoreVendorInfo[]; onCreated: (c: StoreConnection | null) => void }) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const { addToast } = useToast()
  const [vendor, setVendor] = useState<StoreVendor>('shopify')
  const [name, setName] = useState('')
  const [domain, setDomain] = useState('')
  const [token, setToken] = useState('')
  const [country, setCountry] = useState<string>('AR')
  const [stock, setStock] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [probe, setProbe] = useState<StoreProbe | null>(null)
  const info = vendors.find(v => v.vendor === vendor)
  const vendorName = t(`commerce.vendor.${vendor}`)

  const saveShopify = async () => {
    setBusy(true); setErr(null)
    try {
      const created = await createShopifyConnection({
        name: name.trim() || undefined, shop_domain: domain.trim(), access_token: token.trim(), sync_stock: stock })
      setToken('')
      addToast(t('commerce.connected_toast'), '', 'success')
      onCreated(created)
    } catch (e) { setErr(errorDetail(e)) } finally { setBusy(false) }
  }
  const probeShopify = async () => {
    setBusy(true); setErr(null)
    try { setProbe(await probeStoreCredentials({ vendor: 'shopify', shop_domain: domain.trim(), access_token: token.trim() })) }
    catch (e) { setErr(errorDetail(e)) } finally { setBusy(false) }
  }
  const startOauth = async () => {
    setBusy(true); setErr(null)
    try {
      const out = await startStoreOauth({ vendor, name: name.trim() || undefined, sync_stock: stock,
        country: vendor === 'mercadolibre' ? country : undefined })
      window.location.href = out.authorize_url
    } catch (e) { setErr(errorDetail(e)); setBusy(false) }
  }

  return (
    <section aria-labelledby="store-new" style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: '12px 14px', background: C.surface }}>
      <div id="store-new" style={{ fontSize: 13.5, fontWeight: 700, color: C.text, marginBottom: 10 }}>{t('commerce.new')}</div>
      <div role="group" style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
        {VENDORS.map(v => (
          <button key={v} type="button" aria-pressed={vendor === v} onClick={() => { setVendor(v); setErr(null); setProbe(null) }}
            style={{ padding: '7px 14px', borderRadius: 8, fontSize: 12.5, fontWeight: 600, cursor: 'pointer', minHeight: 34,
              border: `1px solid ${vendor === v ? C.accent : C.border2}`, background: 'transparent', color: vendor === v ? C.text : C.muted }}>
            {t(`commerce.vendor.${v}`)}
          </button>
        ))}
      </div>
      {info && !info.available ? (
        <div role="status" style={{ fontSize: 12.5, color: C.warn, lineHeight: 1.5 }}>
          {t('commerce.unavailable', { missing: info.missing.join(', ') })}
        </div>
      ) : (
        <>
          <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5, marginBottom: 10 }}>
            {vendor === 'shopify' ? t('commerce.shopify_help') : t('commerce.oauth_help', { vendor: vendorName })}
          </div>
          <div style={{ display: 'grid', gap: 10, gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))' }}>
            <label style={label}>{t('commerce.field_name')}
              <input style={input} value={name} maxLength={100} onChange={e => setName(e.target.value)} />
            </label>
            {vendor === 'shopify' && (
              <>
                <label style={label}>{t('commerce.field_domain')}
                  <input style={input} value={domain} placeholder={t('commerce.field_domain_ph')}
                    autoComplete="off" onChange={e => setDomain(e.target.value)} />
                </label>
                <label style={label}>{t('commerce.field_token')}
                  <input style={input} type="password" value={token} autoComplete="off" onChange={e => setToken(e.target.value)} />
                </label>
              </>
            )}
            {vendor === 'mercadolibre' && (
              <label style={label}>{t('commerce.field_country')}
                <select style={input} value={country} onChange={e => setCountry(e.target.value)}>
                  {COUNTRIES.map(c => <option key={c} value={c}>{c}</option>)}
                </select>
              </label>
            )}
          </div>
          <label style={{ display: 'flex', gap: 8, alignItems: 'flex-start', marginTop: 10, fontSize: 12.5, color: C.text, cursor: 'pointer' }}>
            <input type="checkbox" checked={stock} onChange={e => setStock(e.target.checked)} style={{ marginTop: 2 }} />
            <span>{t('commerce.field_stock')}<br /><span style={{ color: C.dim, fontSize: 11.5 }}>{t('commerce.field_stock_hint')}</span></span>
          </label>
          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            {vendor === 'shopify' ? (
              <>
                <button type="button" disabled={busy || !domain.trim() || !token.trim()} onClick={probeShopify}
                  style={{ padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5, border: `1px solid ${C.border2}`, background: 'transparent', color: C.muted, cursor: 'pointer', minHeight: 34 }}>
                  {t('commerce.btn_probe')}
                </button>
                <button type="button" disabled={busy || !domain.trim() || !token.trim()} onClick={saveShopify}
                  style={{ padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5, border: 'none', background: C.accent, color: '#fff', cursor: 'pointer', minHeight: 34 }}>
                  {busy ? t('commerce.working') : t('commerce.btn_save')}
                </button>
              </>
            ) : (
              <button type="button" disabled={busy} onClick={startOauth}
                style={{ padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5, border: 'none', background: C.accent, color: '#fff', cursor: 'pointer', minHeight: 34 }}>
                {busy ? t('commerce.working') : t('commerce.btn_connect', { vendor: vendorName })}
              </button>
            )}
          </div>
          {probe && <Steps probe={probe} />}
        </>
      )}
      {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
    </section>
  )
}

export default function StoreConnections({ onData }: { onData?: () => void }) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const [conns, setConns] = useState<StoreConnection[] | null>(null)
  const [vendors, setVendors] = useState<StoreVendorInfo[]>([])
  const [loadErr, setLoadErr] = useState<string | null>(null)
  const [returned, setReturned] = useState<string | null>(null)
  const canEdit = getUser()?.role !== 'viewer'

  const load = useCallback(async () => {
    setLoadErr(null)
    try {
      const [c, v] = await Promise.all([getStoreConnections(), getStoreVendors()])
      setConns(c); setVendors(v)
    } catch (e) { setLoadErr(errorDetail(e)); setConns([]) }
  }, [errorDetail])
  useEffect(() => { void load() }, [load])

  // Back from MercadoLibre / Tiendanube's authorisation screen: `?store_error=<code>`.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const code = params.get('store_error')
    if (code) {
      setReturned(translateErrorParts({ status: 400, code, params: {}, fieldErrors: [] }, lang) || code)
      window.history.replaceState(null, '', window.location.pathname)
    }
  }, [lang])

  const upsert = (c: StoreConnection) =>
    setConns(prev => (prev || []).some(x => x.id === c.id) ? (prev || []).map(x => x.id === c.id ? c : x) : [...(prev || []), c])

  return (
    <div data-tour="data.store" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5, flex: 1, minWidth: 240 }}>{t('commerce.intro')}</div>
        <Beta />
      </div>
      <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.5 }}>{t('commerce.beta_hint')}</div>
      {returned && <div role="alert" style={{ fontSize: 12.5, color: C.danger }}>{returned}</div>}
      {loadErr && <div role="alert" style={{ fontSize: 12.5, color: C.danger }}>{loadErr}</div>}
      {conns && conns.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: C.dim }}>{t('commerce.connections')}</div>
          {conns.map(c => (
            <ConnectionCard key={c.id} conn={c} canEdit={canEdit} onChanged={upsert}
              onRemoved={id => setConns(prev => (prev || []).filter(x => x.id !== id))}
              onData={() => onData?.()} />
          ))}
        </div>
      )}
      {conns && conns.length === 0 && !loadErr && <div style={{ fontSize: 12.5, color: C.dim }}>{t('commerce.none')}</div>}
      {canEdit && conns && (
        <NewConnection vendors={vendors} onCreated={c => { if (c) upsert(c) }} />
      )}
    </div>
  )
}
