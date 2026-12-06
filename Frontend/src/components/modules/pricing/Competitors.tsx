'use client'
// Competitor prices the company records or imports (CSV/Excel). Nothing is
// scraped: every row is a price a person saw, with the date they saw it.
import { useCallback, useEffect, useRef, useState } from 'react'
import {
  addPricingCompetitor, importPricingCompetitors, listPricingCompetitors,
  type PricingCompetitorRow,
} from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import Button from '@/components/ui/Button'
import { ErrorState, InlineError, LoadingState } from '@/components/ui/States'
import { C, Chip, Field, Muted, Scroll, input, num, tableCss, td, th, useCanWrite, useFmt } from './shared'

export default function Competitors({ onChanged }: { onChanged: () => void }) {
  const { t } = useLanguage()
  const { addToast } = useToast()
  const f = useFmt()
  const canWrite = useCanWrite()
  const [data, setData] = useState<{ items: PricingCompetitorRow[]; stale_after_days: number } | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [formError, setFormError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ sku: '', competitor: '', price: '', observed_on: '', url: '' })
  const [report, setReport] = useState<{ imported: number; rejected_count: number; rejected: { row: number; code: string }[] } | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const load = useCallback(() => {
    setError(null)
    listPricingCompetitors().then(setData).catch(setError)
  }, [])
  useEffect(load, [load])

  const add = async () => {
    setBusy(true); setFormError(null)
    try {
      await addPricingCompetitor({
        sku: form.sku.trim(), competitor: form.competitor.trim(), price: Number(form.price),
        observed_on: form.observed_on || undefined, url: form.url.trim() || undefined,
      })
      addToast(t('pricing.competitor_saved'), '', 'success')
      setForm({ ...form, price: '', url: '' })
      load(); onChanged()
    } catch (e) { setFormError(e) } finally { setBusy(false) }
  }

  const upload = async (file: File | undefined) => {
    if (!file) return
    setBusy(true); setFormError(null); setReport(null)
    try {
      const fd = new FormData(); fd.append('file', file)
      const r = await importPricingCompetitors(fd)
      setReport(r); load(); onChanged()
    } catch (e) { setFormError(e) } finally { setBusy(false); if (fileRef.current) fileRef.current.value = '' }
  }

  return (
    <div data-tour="pricing.competitors" style={{ display: 'grid', gap: 14 }}>
      <Muted>{t('pricing.competitors_intro')}</Muted>
      {canWrite && (
        <div style={{ border: `1px solid ${C.border}`, borderRadius: 10, padding: 14, display: 'grid', gap: 10 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: 10 }}>
            <Field label={t('pricing.col_sku')}>
              <input style={input} value={form.sku} onChange={e => setForm({ ...form, sku: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_competitor')}>
              <input style={input} value={form.competitor} onChange={e => setForm({ ...form, competitor: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_price')}>
              <input style={input} type="number" min="0" step="0.01" value={form.price}
                onChange={e => setForm({ ...form, price: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_observed')} hint={t('pricing.observed_hint')}>
              <input style={input} type="date" value={form.observed_on}
                onChange={e => setForm({ ...form, observed_on: e.target.value })} />
            </Field>
            <Field label={t('pricing.col_url')}>
              <input style={input} value={form.url} onChange={e => setForm({ ...form, url: e.target.value })} />
            </Field>
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <Button variant="primary" size="sm" loading={busy}
              disabled={!form.sku.trim() || !form.competitor.trim() || !(Number(form.price) > 0)} onClick={add}>
              {t('pricing.competitor_add')}
            </Button>
            <Button size="sm" disabled={busy} onClick={() => fileRef.current?.click()}>{t('pricing.competitor_import')}</Button>
            <input ref={fileRef} type="file" accept=".csv,.xlsx,.xls" hidden
              onChange={e => upload(e.target.files?.[0])} />
            <span style={{ fontSize: 12, color: C.dim }}>{t('pricing.competitor_import_hint')}</span>
          </div>
          {formError ? <InlineError error={formError} onDismiss={() => setFormError(null)} /> : null}
          {report && (
            <div style={{ fontSize: 12.5 }}>
              {t('pricing.import_result', { ok: report.imported, bad: report.rejected_count })}
              {report.rejected.length > 0 && (
                <ul style={{ margin: '6px 0 0', paddingLeft: 18, color: C.muted }}>
                  {report.rejected.slice(0, 10).map(r => (
                    <li key={r.row}>{t('pricing.import_rejected', { row: r.row, why: t(`pricing.import_code.${r.code}`) })}</li>
                  ))}
                  {/* The list shows 10; the count says how many there are. Say what is not listed. */}
                  {report.rejected_count > Math.min(10, report.rejected.length) && (
                    <li>{t('pricing.import_more', { n: report.rejected_count - Math.min(10, report.rejected.length) })}</li>
                  )}
                </ul>
              )}
            </div>
          )}
        </div>
      )}
      {error ? <ErrorState error={error} onRetry={load} /> : !data ? <LoadingState /> : data.items.length === 0 ? (
        <Muted>{t('pricing.competitors_empty')}</Muted>
      ) : (
        <Scroll>
          <table style={tableCss}>
            <thead><tr>
              <th style={th}>{t('pricing.col_sku')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_our_price')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_lowest')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_median')}</th>
              <th style={{ ...th, ...num }}>{t('pricing.col_highest')}</th>
              <th style={th}>{t('pricing.col_position')}</th>
              <th style={th}>{t('pricing.col_observed')}</th>
            </tr></thead>
            <tbody>
              {data.items.map(r => (
                <tr key={r.sku}>
                  <td style={td}><strong>{r.sku}</strong><div style={{ fontSize: 11.5, color: C.dim }}>{r.n === 1 ? t('pricing.n_competitors_one') : t('pricing.n_competitors', { n: r.n })}</div></td>
                  <td style={{ ...td, ...num }}>{f.num(r.our_price)}</td>
                  <td style={{ ...td, ...num }}>{f.num(r.low)}</td>
                  <td style={{ ...td, ...num }}>{f.num(r.median)}</td>
                  <td style={{ ...td, ...num }}>{f.num(r.high)}</td>
                  <td style={td}>
                    {r.position ? (
                      <>
                        <Chip tone={r.position.where === 'within' ? 'good' : 'warn'}>{t(`pricing.where.${r.position.where}`)}</Chip>
                        <div style={{ fontSize: 11.5, color: C.muted }}>{t('pricing.gap_vs_low', { gap: f.pct(r.position.gap_vs_low_pct) })}</div>
                      </>
                    ) : <span style={{ color: C.dim }}>{t('pricing.no_own_price')}</span>}
                  </td>
                  <td style={td}>{f.date(r.newest)} {r.stale && <Chip tone="warn" title={t('pricing.stale_hint', { days: data.stale_after_days })}>{t('pricing.stale')}</Chip>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      )}
    </div>
  )
}
