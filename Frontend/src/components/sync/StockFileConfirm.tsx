'use client'
/**
 * Confirming what a stock file means. The first file a stock source receives is
 * only a PROPOSAL (backend/file_drop/service.py `_process_stock`): it is held
 * with what StockAI understood — which column is the SKU, which is the quantity,
 * the decimal convention — and nothing touches stock until a person says yes.
 * The same screen re-points an existing sync when an ERP upgrade renamed the
 * columns (`file_drop_stock_columns_changed`).
 *
 * Only what the person changed is sent: an untouched proposal is accepted as
 * it was shown, which is exactly what the server applies.
 */
import { useMemo, useState } from 'react'
import { decideFileDropFile } from '@/lib/api'
import type { FileDropFile, StockFileAnalysis, StockFileConfirm } from '@/lib/api'
import { Field, Select } from '@/components/ui/Input'
import Input from '@/components/ui/Input'
import { useErrorDetail } from '@/components/ui/States'
import { stockReasonParams } from '@/lib/fileDropReason'
import { useLanguage } from '@/contexts/LanguageContext'
import { tOr } from '@/lib/errorMessage'

const C = { border: 'var(--border)', text: 'var(--text)', muted: 'var(--muted)',
            red: '#C0504D', amber: '#B7791F', green: '#2F855A' }
const btn: React.CSSProperties = {
  all: 'unset', cursor: 'pointer', display: 'inline-flex', alignItems: 'center', gap: 4,
  padding: '5px 11px', borderRadius: 8, fontSize: 12, fontWeight: 600,
  border: `1px solid ${C.border}`, color: C.text,
}
const primary: React.CSSProperties = { ...btn, background: 'var(--accent, #0C3A40)', color: '#fff', border: 'none' }
const small: React.CSSProperties = { margin: 0, fontSize: 12, color: C.muted, lineHeight: 1.5 }

// Required first, then the ones a stock file most often carries.
const FIELDS = ['sku', 'current_stock', 'warehouse', 'min_stock', 'unit_cost', 'sale_price', 'supplier',
                'lead_time_days', 'category', 'brand', 'unit_of_measure', 'barcode', 'display_name']
const REQUIRED = new Set(['sku', 'current_stock'])
const SEVERITY_COLOR: Record<string, string> = { blocker: C.red, hold: C.red, confirm: C.amber, warning: C.muted }

export default function StockFileConfirm({ file, analysis, remap, onDone, onCancel }: {
  file: FileDropFile
  analysis: StockFileAnalysis
  /** True when an existing sync is being re-pointed at renamed columns. */
  remap: boolean
  onDone: (message: string) => void
  onCancel: () => void
}) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const proposed = useMemo(() => Object.fromEntries(
    Object.entries(analysis.mapping).map(([f, m]) => [f, m.column])) as Record<string, string>, [analysis])
  const [mapping, setMapping] = useState<Record<string, string>>(proposed)
  const [decimal, setDecimal] = useState<'' | 'dot' | 'comma'>(analysis.decimal === 'ambiguous' ? '' : analysis.decimal)
  const [dash, setDash] = useState<boolean>(analysis.dash_as_zero)
  const [defaultWh, setDefaultWh] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const fieldLabel = (f: string) => t(`isync.field.${f}`)
  const missing = Array.from(REQUIRED).filter(f => !mapping[f])
  // Re-pointing keeps the convention the sync was confirmed with (the server
  // reuses it), so the question is only asked of a first file.
  const askDecimal = analysis.decimal === 'ambiguous' && !remap
  const needsDecimal = askDecimal && !decimal
  // The same column cannot mean two things; the server would silently drop the
  // other field, so the screen says it first.
  const usedTwice = Object.entries(mapping).filter(([, c]) => c)
    .filter(([f, c], _, all) => all.some(([g, d]) => g !== f && d === c)).map(([f]) => f)

  const issueText = (code: string, params: Record<string, string | number>) => {
    const key = `filedrop.issue.${code}`
    const text = t(key, { ...params, field: params.field ? fieldLabel(String(params.field)) : '' })
    return text === key ? t('errors.unknown_issue') : text
  }

  async function confirm() {
    const body: StockFileConfirm = {}
    const changed: Record<string, string | null> = {}
    for (const f of FIELDS) {
      const now = mapping[f] || null
      if (now !== (proposed[f] || null)) changed[f] = now
    }
    if (Object.keys(changed).length) body.mapping = changed
    if (decimal && decimal !== analysis.decimal) body.decimal = decimal
    if (dash !== analysis.dash_as_zero) body.dash_as_zero = dash
    if (!mapping.warehouse && defaultWh.trim()) body.default_warehouse = defaultWh.trim()
    setBusy(true); setError(null)
    try {
      const r = await decideFileDropFile(file.id, 'apply', body)
      if (r.status === 'applied') onDone(t('filedrop.stock_confirmed', { file: file.remote_name }))
      else onDone(t('filedrop.stock_confirmed_held', {
        file: file.remote_name,
        reason: r.reason_code ? tOr(t, `filedrop.code.${r.reason_code}`, 'errors.unknown_issue', stockReasonParams(r.reason_code, r.reason_params, t)) : t('errors.unknown_issue') }))
    } catch (e) { setError(errorDetail(e)) } finally { setBusy(false) }
  }

  const fmt = [analysis.format, analysis.encoding, analysis.delimiter ? `"${analysis.delimiter}"` : null,
               analysis.sheet].filter(Boolean).join(' · ')
  const previewFields = FIELDS.filter(f => analysis.preview.some(r => f in r))

  return (
    <div role="dialog" aria-label={t('filedrop.stock_review_title')}
         style={{ marginTop: 10, padding: 14, borderRadius: 10, border: `1px solid ${C.amber}` }}>
      <h3 style={{ margin: 0, fontSize: 13.5, fontWeight: 700 }}>
        {remap ? t('filedrop.stock_remap_title') : t('filedrop.stock_review_title')}
      </h3>
      <p style={{ ...small, marginTop: 4 }}>
        {remap ? t('filedrop.stock_remap_intro') : t('filedrop.stock_review_intro')}
      </p>
      <p style={{ ...small, marginTop: 6, overflowWrap: 'anywhere' }}>
        <strong>{file.remote_name}</strong>
        {' · '}{t('filedrop.stock_rows', { n: analysis.rows })}
        {fmt && <>{' · '}{fmt}</>}
        {analysis.warehouse_count > 0 && <>{' · '}{t('filedrop.stock_warehouses', { n: analysis.warehouse_count })}</>}
      </p>

      {analysis.issues.some(i => !(remap && i.code === 'decimal_ambiguous')) && (
        <ul style={{ margin: '8px 0 0', paddingLeft: 18, fontSize: 12.5 }}>
          {analysis.issues.filter(i => !(remap && i.code === 'decimal_ambiguous')).map((i, n) => (
            <li key={n} style={{ color: SEVERITY_COLOR[i.severity] || C.text }}>{issueText(i.code, i.params)}</li>
          ))}
        </ul>
      )}

      <div style={{ display: 'grid', gap: 10, marginTop: 12, gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>
        {FIELDS.map(f => {
          const m = analysis.mapping[f]
          const hint = mapping[f] && mapping[f] === m?.column && m.label === 'low' ? t('filedrop.stock_low_confidence') : undefined
          return (
            <Field key={f} label={`${fieldLabel(f)}${REQUIRED.has(f) ? ' *' : ''}`} hint={hint}>
              <Select value={mapping[f] || ''} aria-invalid={usedTwice.includes(f) || (REQUIRED.has(f) && !mapping[f])}
                      onChange={e => setMapping(prev => ({ ...prev, [f]: e.target.value }))}>
                <option value="">{t('filedrop.stock_not_in_file')}</option>
                {analysis.columns.map(c => <option key={c} value={c}>{c}</option>)}
              </Select>
            </Field>
          )
        })}
      </div>

      {askDecimal && (
        <Field label={t('filedrop.stock_decimal_q')} hint={t('filedrop.stock_decimal_hint', {
          examples: String(analysis.issues.find(i => i.code === 'decimal_ambiguous')?.params.examples ?? '') })}>
          <Select value={decimal} onChange={e => setDecimal(e.target.value as '' | 'dot' | 'comma')}>
            <option value="">{t('filedrop.stock_decimal_pick')}</option>
            <option value="dot">{t('filedrop.stock_decimal_dot')}</option>
            <option value="comma">{t('filedrop.stock_decimal_comma')}</option>
          </Select>
        </Field>
      )}
      {analysis.dash_as_zero && (
        <label style={{ display: 'flex', gap: 6, alignItems: 'center', fontSize: 12.5, marginTop: 10 }}>
          <input type="checkbox" checked={dash} onChange={e => setDash(e.target.checked)} />
          {t('filedrop.stock_dash_as_zero')}
        </label>
      )}
      {!mapping.warehouse && !remap && (
        <div style={{ marginTop: 10, maxWidth: 320 }}>
          <Field label={t('filedrop.stock_default_wh')} hint={t('filedrop.stock_default_wh_hint')}>
            <Input value={defaultWh} onChange={e => setDefaultWh(e.target.value)} maxLength={200} />
          </Field>
        </div>
      )}

      {previewFields.length > 0 && !remap && (
        <div style={{ marginTop: 12, overflowX: 'auto' }}>
          <p style={{ ...small, marginBottom: 4 }}>{t('filedrop.stock_preview')}</p>
          <table style={{ borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr>{previewFields.map(f => <th key={f} style={{ textAlign: 'left', padding: '4px 10px 4px 0', color: C.muted }}>{fieldLabel(f)}</th>)}</tr>
            </thead>
            <tbody>
              {analysis.preview.map((r, i) => (
                <tr key={i} style={{ borderTop: `1px solid ${C.border}` }}>
                  {previewFields.map(f => <td key={f} style={{ padding: '4px 10px 4px 0', overflowWrap: 'anywhere' }}>{String(r[f] ?? '')}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {missing.length > 0 && <p role="alert" style={{ ...small, color: C.red, marginTop: 10 }}>
        {t('filedrop.stock_missing', { fields: missing.map(fieldLabel).join(', ') })}</p>}
      {usedTwice.length > 0 && <p role="alert" style={{ ...small, color: C.red, marginTop: 6 }}>
        {t('filedrop.stock_used_twice', { fields: usedTwice.map(fieldLabel).join(', ') })}</p>}
      {error && <p role="alert" style={{ ...small, color: C.red, marginTop: 6 }}>{error}</p>}
      <p style={{ ...small, marginTop: 10 }}>{t('filedrop.stock_safe_defaults')}</p>
      <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
        <button type="button" style={{ ...primary, opacity: busy || missing.length || needsDecimal || usedTwice.length ? 0.5 : 1 }}
                disabled={busy || missing.length > 0 || needsDecimal || usedTwice.length > 0}
                onClick={() => void confirm()}>
          {remap ? t('filedrop.stock_remap_apply') : t('filedrop.stock_confirm_apply')}
        </button>
        <button type="button" style={btn} disabled={busy} onClick={onCancel}>{t('common.cancel')}</button>
      </div>
    </div>
  )
}
