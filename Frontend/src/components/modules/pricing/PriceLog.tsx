'use client'
// The module's own record of the prices the company set (typed here, or an
// approved suggestion). It is what "current price" reads first.
import { useCallback, useEffect, useState } from 'react'
import { listPricingPriceLog, recordPricingPrice, type PricingPriceLogEntry } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import Button from '@/components/ui/Button'
import { ErrorState, InlineError, LoadingState } from '@/components/ui/States'
import { C, Field, Muted, Scroll, input, num, tableCss, td, th, useCanWrite, useFmt } from './shared'

export default function PriceLog({ onChanged }: { onChanged: () => void }) {
  const { t } = useLanguage()
  const { addToast } = useToast()
  const f = useFmt()
  const canWrite = useCanWrite()
  const [rows, setRows] = useState<PricingPriceLogEntry[] | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [formError, setFormError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ sku: '', price: '', effective_date: '', note: '' })

  const load = useCallback(() => {
    setError(null)
    listPricingPriceLog().then(setRows).catch(setError)
  }, [])
  useEffect(load, [load])

  const save = async () => {
    setBusy(true); setFormError(null)
    try {
      await recordPricingPrice({
        sku: form.sku.trim(), price: Number(form.price),
        effective_date: form.effective_date || undefined, note: form.note.trim() || undefined,
      })
      addToast(t('pricing.log_saved'), '', 'success')
      setForm({ ...form, price: '', note: '' })
      load(); onChanged()
    } catch (e) { setFormError(e) } finally { setBusy(false) }
  }

  return (
    <div data-tour="pricing.log" style={{ display: 'grid', gap: 14 }}>
      <Muted>{t('pricing.log_intro')}</Muted>
      {canWrite && (
        <div style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: 14, display: 'grid', gap: 10 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10 }}>
            <Field label={t('pricing.col_sku')}>
              <input style={input} value={form.sku} onChange={e => setForm({ ...form, sku: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_price')}>
              <input style={input} type="number" min="0" step="0.01" value={form.price}
                onChange={e => setForm({ ...form, price: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_effective')} hint={t('pricing.effective_hint')}>
              <input style={input} type="date" value={form.effective_date}
                onChange={e => setForm({ ...form, effective_date: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_note')}>
              <input style={input} maxLength={500} value={form.note} onChange={e => setForm({ ...form, note: e.target.value })} />
            </Field>
          </div>
          <div><Button variant="primary" size="sm" loading={busy} onClick={save}
            disabled={!form.sku.trim() || !(Number(form.price) > 0)}>{t('pricing.log_add')}</Button></div>
          {formError ? <InlineError error={formError} onDismiss={() => setFormError(null)} /> : null}
        </div>
      )}
      {error ? <ErrorState error={error} onRetry={load} /> : !rows ? <LoadingState /> : rows.length === 0 ? (
        <Muted>{t('pricing.log_empty')}</Muted>
      ) : (
        <Scroll>
          <table style={tableCss}>
            <thead><tr>
              <th style={th}>{t('pricing.col_effective')}</th><th style={th}>{t('pricing.col_sku')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_price')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_previous')}</th>
              <th style={th}>{t('pricing.col_source')}</th><th style={th}>{t('pricing.col_note')}</th>
            </tr></thead>
            <tbody>
              {rows.map(r => (
                <tr key={r.id}>
                  <td style={td}>{f.date(r.effective_date)}</td><td style={td}><strong>{r.sku}</strong></td>
                  <td style={{ ...td, ...num }}>{f.num(r.price)}</td>
                  <td style={{ ...td, ...num }}>{f.num(r.previous_price)}</td>
                  <td style={td}>{t(`pricing.log_source.${r.source}`)}</td><td style={td}>{r.note ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      )}
    </div>
  )
}
