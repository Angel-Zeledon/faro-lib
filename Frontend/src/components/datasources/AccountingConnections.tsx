'use client'
/**
 * "Contabilidad": QuickBooks Online and Xero connections (beta).
 *
 * The backend (backend/accounting/) reads inventory items (quantity on hand,
 * purchase cost) and suppliers, and writes NOTHING back to the accounting
 * system. Order of use: authorise in the vendor's screen → "Probar conexión"
 * (says in words which stage failed) → "Vista previa" (what would change, the
 * plan's SKU ceiling, suppliers that would be created vs matched) → "Importar".
 * Later imports run on their own every few hours. This card is the whole surface.
 */
import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, CheckCircle2, Circle, PauseCircle, XCircle } from 'lucide-react'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useToast } from '@/contexts/ToastContext'
import { translateErrorParts } from '@/lib/errorMessage'
import { getUser } from '@/lib/auth'
import { Beta, Report } from '@/components/datasources/StoreConnections'
import {
  chooseAccountingCompany, deleteAccountingConnection, getAccountingConnections, getAccountingVendors,
  importAccountingConnection, previewAccountingConnection, startAccountingOauth, testAccountingConnection,
  updateAccountingConnection,
  type AccountingConnection, type AccountingPreview, type AccountingProbe, type AccountingVendor,
  type AccountingVendorInfo,
} from '@/lib/api'

const C = {
  border: 'var(--border)', border2: 'var(--border2, var(--border))', text: 'var(--text)',
  muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)', surface: 'var(--surface)',
  green: 'var(--green, #16a34a)', danger: 'var(--danger)', warn: 'var(--warning, #b45309)',
}
const VENDORS: AccountingVendor[] = ['quickbooks', 'xero']
const INTERVALS = [60, 180, 360, 720, 1440] as const
const REPORT = 'accounting.report'

const input: React.CSSProperties = {
  padding: '8px 10px', borderRadius: 8, border: `1px solid ${C.border2}`, background: 'var(--bg, transparent)',
  color: C.text, fontSize: 13, minHeight: 36, width: '100%',
}
const label: React.CSSProperties = { display: 'flex', flexDirection: 'column', gap: 4, fontSize: 11.5, color: C.muted, fontWeight: 600 }

function Steps({ probe }: { probe: AccountingProbe }) {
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
              <strong>{t(`accounting.step.${s.id}`)}</strong>{' '}
              <span style={{ color: tone }}>{t(`commerce.step_${s.status}`)}</span>
              {why && <span style={{ display: 'block', color: C.text, marginTop: 2 }}>{why}</span>}
            </span>
          </li>
        )
      })}
    </ul>
  )
}

function PreviewPanel({ preview }: { preview: AccountingPreview }) {
  const { t } = useLanguage()
  const num = (v: number | null) => (v === null || v === undefined ? '—' : String(Number(v.toFixed(4))))
  const { items, ceiling, suppliers } = preview
  return (
    <div style={{ marginTop: 10, padding: '8px 10px', border: `1px dashed ${C.border2}`, borderRadius: 8, fontSize: 12.5, color: C.text, lineHeight: 1.5 }}>
      <div style={{ fontWeight: 600 }}>{t('commerce.preview_title')}</div>
      <div style={{ marginTop: 4 }}>
        {t('accounting.preview_items', { read: items.read, new: items.new, stock: items.stock_changes,
          cost: items.cost_changes, unchanged: items.unchanged })}
      </div>
      {items.new_sample.length > 0 && (
        <div style={{ color: C.muted }}>{t('accounting.preview_new_sample', { skus: items.new_sample.join(', ') })}</div>
      )}
      {items.stock_sample.length > 0 && (
        <ul style={{ margin: '4px 0 0', paddingLeft: 18 }}>
          {items.stock_sample.map(c => (
            <li key={`s-${c.sku}`}>{t('accounting.preview_stock_line', { sku: c.sku, before: num(c.before), after: num(c.after) })}</li>
          ))}
          {items.cost_sample.map(c => (
            <li key={`c-${c.sku}`}>{t('accounting.preview_cost_line', { sku: c.sku, before: num(c.before), after: num(c.after) })}</li>
          ))}
        </ul>
      )}
      {preview.warehouse && !preview.warehouse_ambiguous && (
        <div style={{ color: C.muted }}>{t('accounting.preview_warehouse', { warehouse: preview.warehouse })}</div>
      )}
      {preview.warehouse_ambiguous && (
        <div role="alert" style={{ color: C.warn }}>{t('errors.accounting_warehouse_ambiguous')}</div>
      )}
      {ceiling.exceeds && (
        <div role="alert" style={{ color: C.warn, fontWeight: 600 }}>
          {t('accounting.preview_ceiling', { max: ceiling.max ?? '', current: ceiling.current, adding: ceiling.adding })}
        </div>
      )}
      <div style={{ marginTop: 6 }}>
        {t('accounting.preview_suppliers', { read: suppliers.read, create: suppliers.create,
          matched: suppliers.matched, inactive: suppliers.matched_inactive })}
      </div>
      {suppliers.create_sample.length > 0 && (
        <div style={{ color: C.muted }}>{t('accounting.preview_create_sample', { names: suppliers.create_sample.join(', ') })}</div>
      )}
      <Report report={items.report} prefix={REPORT} title={t('accounting.report_items')} />
      <Report report={suppliers.report} prefix={REPORT} title={t('accounting.report_suppliers')} />
    </div>
  )
}

function ConnectionCard({ conn, canEdit, onChanged, onRemoved }: {
  conn: AccountingConnection
  canEdit: boolean
  onChanged: (c: AccountingConnection) => void
  onRemoved: (id: string) => void
}) {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const confirm = useConfirm()
  const { addToast } = useToast()
  const [busy, setBusy] = useState<'test' | 'preview' | 'import' | 'save' | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [probe, setProbe] = useState<AccountingProbe | null>(conn.last_test)
  const [preview, setPreview] = useState<AccountingPreview | null>(null)
  const [choice, setChoice] = useState<string>(conn.company_choices?.[0]?.id || '')

  const choosing = conn.status === 'choose_company'
  const tested = !!conn.tested_at
  const imported = !!conn.last_ok_at
  const canImport = tested && (imported || !!preview) && !(preview && (preview.ceiling.exceeds || preview.warehouse_ambiguous))
  const locale = lang === 'en' ? 'en-US' : lang === 'pt' ? 'pt-BR' : 'es'
  const when = (iso: string | null) => iso
    ? new Date(iso).toLocaleString(locale, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—'
  const codeText = (code: string | null | undefined, params?: Record<string, unknown> | null) => code
    ? translateErrorParts({ status: 400, code, params: params || {}, fieldErrors: [] }, lang) || code : ''

  const state = choosing ? 'choose_company' : !conn.enabled && imported ? 'paused'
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
    const mine = (await getAccountingConnections()).find(c => c.id === conn.id)
    if (mine) onChanged(mine)
  }
  const doChoose = () => act('save', async () => { onChanged(await chooseAccountingCompany(conn.id, choice)) })
  const doTest = () => act('test', async () => { setProbe(await testAccountingConnection(conn.id)); await refresh() })
  const doPreview = () => act('preview', async () => { setPreview(await previewAccountingConnection(conn.id)) })
  const doImport = () => act('import', async () => {
    try {
      const out = await importAccountingConnection(conn.id)
      onChanged(out.connection)
      setPreview(null)
      if (!out.run.error) {
        addToast(t('accounting.imported_toast'), t('accounting.imported_body', {
          suppliers: out.run.suppliers?.created ?? 0, items: out.run.items_read ?? 0 }), 'success')
      }
    } finally {
      // A refused import (the plan's ceiling) still recorded its state.
      await refresh().catch(() => undefined)
    }
  })
  const change = (body: Parameters<typeof updateAccountingConnection>[1]) => act('save', async () => {
    onChanged(await updateAccountingConnection(conn.id, body))
  })
  const remove = async () => {
    if (!(await confirm({
      title: t('accounting.remove_title'), message: t('accounting.remove_body'),
      confirmLabel: t('commerce.btn_remove'), danger: true,
    }))) return
    await act('save', async () => { await deleteAccountingConnection(conn.id); onRemoved(conn.id) })
  }
  const btn = (primary = false): React.CSSProperties => ({
    padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5,
    border: primary ? 'none' : `1px solid ${C.border2}`, background: primary ? C.accent : 'transparent',
    color: primary ? '#fff' : C.muted, cursor: busy ? 'wait' : 'pointer', opacity: busy ? 0.7 : 1, minHeight: 34,
  })
  const lastError = conn.last_error_code ? codeText(conn.last_error_code, conn.last_error_params) : null
  const stats = conn.last_stats
  const stock = stats?.stock

  return (
    <section aria-labelledby={`acct-${conn.id}`} style={{ border: `1px solid ${state === 'blocked' ? C.danger : C.border}`, borderRadius: 10, padding: '12px 14px', background: C.surface }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
        <Icon size={16} aria-hidden="true" style={{ color: tone, marginTop: 2 }} />
        <div style={{ flex: 1, minWidth: 220 }}>
          <div id={`acct-${conn.id}`} style={{ fontSize: 13.5, fontWeight: 700, color: C.text, display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            {conn.name} <span style={{ color: C.dim, fontWeight: 500 }}>· {t(`accounting.vendor.${conn.vendor}`)}</span> <Beta />
          </div>
          {conn.company_name && <div style={{ fontSize: 12, color: C.muted, marginTop: 2 }}>{conn.company_name}</div>}
          <div role="status" style={{ fontSize: 12.5, color: tone, fontWeight: 600, marginTop: 2 }}>
            {t(`accounting.state.${state}`, { date: when(conn.last_ok_at) })}
          </div>
          {lastError && (conn.enabled || !imported) && (
            <div role="alert" style={{ fontSize: 12.5, color: C.text, marginTop: 4, lineHeight: 1.5 }}>{lastError}</div>
          )}
          {choosing && canEdit && (
            <div style={{ display: 'flex', gap: 8, alignItems: 'flex-end', marginTop: 10, flexWrap: 'wrap' }}>
              <label style={{ ...label, flex: 1, minWidth: 200 }}>{t('accounting.field_company')}
                <select style={input} value={choice} onChange={e => setChoice(e.target.value)}>
                  {(conn.company_choices || []).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
                </select>
              </label>
              <button type="button" onClick={doChoose} disabled={!!busy || !choice} style={btn(true)}>
                {busy === 'save' ? t('commerce.working') : t('accounting.btn_choose')}
              </button>
            </div>
          )}
          {imported && stats && (
            <dl style={{ display: 'grid', gridTemplateColumns: 'max-content 1fr', gap: '3px 12px', margin: '10px 0 0', fontSize: 12 }}>
              <dt style={{ color: C.dim }}>{t('accounting.last_import')}</dt><dd style={{ margin: 0, color: C.text }}>{when(conn.last_ok_at)}</dd>
              <dt style={{ color: C.dim }}>{t('commerce.stock_label')}</dt>
              <dd style={{ margin: 0, color: C.text }}>
                {stock?.state === 'held' ? t('commerce.stock_held', { code: codeText(stock.code) })
                  : stock?.state === 'error' ? t('commerce.stock_error', { code: codeText(stock.code) })
                    : stock?.state === 'ok' ? t('commerce.stock_ok') : '—'}
              </dd>
              {stats.suppliers && (
                <>
                  <dt style={{ color: C.dim }}>{t('accounting.suppliers_label')}</dt>
                  <dd style={{ margin: 0, color: C.text }}>
                    {t('accounting.suppliers_result', { created: stats.suppliers.created, matched: stats.suppliers.matched })}
                  </dd>
                </>
              )}
            </dl>
          )}
          {probe && !probe.ok && <Steps probe={probe} />}
          {probe && probe.ok && !imported && <><div style={{ fontSize: 12.5, color: C.green, marginTop: 8 }}>{t('commerce.probe_ok')}</div><Steps probe={probe} /></>}
          {stats?.items_report && <Report report={stats.items_report} prefix={REPORT} title={t('accounting.report_items')} />}
        </div>
      </div>

      {preview && <PreviewPanel preview={preview} />}

      {canEdit && !choosing && (
        <>
          {imported && (
            <label style={{ ...label, flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 10 }}>
              {t('commerce.interval')}
              <select style={{ ...input, width: 'auto' }} value={conn.interval_minutes} disabled={!!busy}
                onChange={e => change({ interval_minutes: Number(e.target.value) })}>
                {INTERVALS.map(m => <option key={m} value={m}>{t('accounting.interval_hours', { hours: m / 60 })}</option>)}
              </select>
            </label>
          )}
          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            <button type="button" onClick={doTest} disabled={!!busy} style={btn(!tested)}>
              {busy === 'test' ? t('commerce.working') : t('commerce.btn_probe')}
            </button>
            {tested && (
              <button type="button" onClick={doPreview} disabled={!!busy} style={btn(!imported && !preview)}>
                {busy === 'preview' ? t('commerce.working') : t('commerce.btn_preview')}
              </button>
            )}
            {tested && (imported || preview) && (
              <button type="button" onClick={doImport} disabled={!!busy || conn.running || !canImport} style={btn(true)}>
                {busy === 'import' || conn.running ? t('commerce.working')
                  : imported ? t('accounting.btn_import_now') : t('accounting.btn_first_import')}
              </button>
            )}
            {imported && (
              <button type="button" onClick={() => change({ enabled: !conn.enabled })} disabled={!!busy} style={btn()}>
                {conn.enabled && conn.status !== 'blocked' ? t('commerce.btn_pause') : t('commerce.btn_resume')}
              </button>
            )}
            <button type="button" onClick={remove} disabled={!!busy} style={{ ...btn(), color: C.danger }}>
              {t('commerce.btn_remove')}
            </button>
          </div>
          {tested && !imported && !preview && (
            <div style={{ fontSize: 12, color: C.dim, marginTop: 6 }}>{t('accounting.preview_first')}</div>
          )}
        </>
      )}
      {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
    </section>
  )
}

function NewConnection({ vendors }: { vendors: AccountingVendorInfo[] }) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const [vendor, setVendor] = useState<AccountingVendor>('quickbooks')
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const info = vendors.find(v => v.vendor === vendor)
  const vendorName = t(`accounting.vendor.${vendor}`)

  const start = async () => {
    setBusy(true); setErr(null)
    try {
      const out = await startAccountingOauth({ vendor, name: name.trim() || undefined })
      window.location.href = out.authorize_url
    } catch (e) { setErr(errorDetail(e)); setBusy(false) }
  }

  return (
    <section aria-labelledby="acct-new" style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: '12px 14px', background: C.surface }}>
      <div id="acct-new" style={{ fontSize: 13.5, fontWeight: 700, color: C.text, marginBottom: 10 }}>{t('accounting.new')}</div>
      <div role="group" style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
        {VENDORS.map(v => (
          <button key={v} type="button" aria-pressed={vendor === v} onClick={() => { setVendor(v); setErr(null) }}
            style={{ padding: '7px 14px', borderRadius: 8, fontSize: 12.5, fontWeight: 600, cursor: 'pointer', minHeight: 34,
              border: `1px solid ${vendor === v ? C.accent : C.border2}`, background: 'transparent', color: vendor === v ? C.text : C.muted }}>
            {t(`accounting.vendor.${v}`)}
          </button>
        ))}
      </div>
      {info && !info.available ? (
        <div role="status" style={{ fontSize: 12.5, color: C.warn, lineHeight: 1.5 }}>
          {t('accounting.unavailable', { vendor: vendorName, missing: info.missing.join(', ') })}
        </div>
      ) : (
        <>
          <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5, marginBottom: 10 }}>
            {t(`accounting.help_${vendor}`)}
          </div>
          <label style={label}>{t('commerce.field_name')}
            <input style={input} value={name} maxLength={100} onChange={e => setName(e.target.value)} />
          </label>
          <div style={{ display: 'flex', gap: 8, marginTop: 12, flexWrap: 'wrap' }}>
            <button type="button" disabled={busy} onClick={start}
              style={{ padding: '7px 14px', borderRadius: 8, fontWeight: 600, fontSize: 12.5, border: 'none', background: C.accent, color: '#fff', cursor: 'pointer', minHeight: 34 }}>
              {busy ? t('commerce.working') : t('commerce.btn_connect', { vendor: vendorName })}
            </button>
          </div>
        </>
      )}
      {err && <div role="alert" style={{ fontSize: 12.5, color: C.danger, marginTop: 8 }}>{err}</div>}
    </section>
  )
}

export default function AccountingConnections() {
  const { t, lang } = useLanguage()
  const errorDetail = useErrorDetail()
  const [conns, setConns] = useState<AccountingConnection[] | null>(null)
  const [vendors, setVendors] = useState<AccountingVendorInfo[]>([])
  const [loadErr, setLoadErr] = useState<string | null>(null)
  const [returned, setReturned] = useState<string | null>(null)
  const canEdit = getUser()?.role !== 'viewer'

  const load = useCallback(async () => {
    setLoadErr(null)
    try {
      const [c, v] = await Promise.all([getAccountingConnections(), getAccountingVendors()])
      setConns(c); setVendors(v)
    } catch (e) { setLoadErr(errorDetail(e)); setConns([]) }
  }, [errorDetail])
  useEffect(() => { void load() }, [load])

  // Back from QuickBooks / Xero's authorisation screen: `?accounting_error=<code>`.
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const code = params.get('accounting_error')
    if (code) setReturned(translateErrorParts({ status: 400, code, params: {}, fieldErrors: [] }, lang) || code)
    if (code || params.get('accounting')) window.history.replaceState(null, '', window.location.pathname)
  }, [lang])

  const upsert = (c: AccountingConnection) =>
    setConns(prev => (prev || []).some(x => x.id === c.id) ? (prev || []).map(x => x.id === c.id ? c : x) : [...(prev || []), c])

  return (
    <div data-tour="data.accounting" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <div style={{ fontSize: 12.5, color: C.muted, lineHeight: 1.5, flex: 1, minWidth: 240 }}>{t('accounting.intro')}</div>
        <Beta />
      </div>
      <div style={{ fontSize: 12, color: C.dim, lineHeight: 1.5 }}>{t('accounting.beta_hint')}</div>
      {returned && <div role="alert" style={{ fontSize: 12.5, color: C.danger }}>{returned}</div>}
      {loadErr && <div role="alert" style={{ fontSize: 12.5, color: C.danger }}>{loadErr}</div>}
      {conns && conns.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: C.dim }}>{t('accounting.connections')}</div>
          {conns.map(c => (
            <ConnectionCard key={c.id} conn={c} canEdit={canEdit} onChanged={upsert}
              onRemoved={id => setConns(prev => (prev || []).filter(x => x.id !== id))} />
          ))}
        </div>
      )}
      {conns && conns.length === 0 && !loadErr && <div style={{ fontSize: 12.5, color: C.dim }}>{t('accounting.none')}</div>}
      {canEdit && conns && <NewConnection vendors={vendors} />}
    </div>
  )
}
