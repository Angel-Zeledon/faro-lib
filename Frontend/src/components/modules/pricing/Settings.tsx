'use client'
// The company's guard-rails and the one option that lets an approval reach
// the stock row's sale price (off by default, audited).
import { useEffect, useState } from 'react'
import { putPricingSettings, type PricingSettings } from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useToast } from '@/contexts/ToastContext'
import Button from '@/components/ui/Button'
import { InlineError } from '@/components/ui/States'
import { C, Field, Muted, input, useCanWrite } from './shared'

export default function Settings({ settings, onChanged }: { settings: PricingSettings; onChanged: () => void }) {
  const { t } = useLanguage()
  const { addToast } = useToast()
  const canWrite = useCanWrite()
  const [form, setForm] = useState({
    min_margin_pct: String(settings.min_margin_pct), max_step_pct: String(settings.max_step_pct),
    target_coverage_days: String(settings.target_coverage_days),
    competitor_band_pct: settings.competitor_band_pct === null ? '' : String(settings.competitor_band_pct),
    write_sale_price: settings.write_sale_price,
  })
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    setForm({
      min_margin_pct: String(settings.min_margin_pct), max_step_pct: String(settings.max_step_pct),
      target_coverage_days: String(settings.target_coverage_days),
      competitor_band_pct: settings.competitor_band_pct === null ? '' : String(settings.competitor_band_pct),
      write_sale_price: settings.write_sale_price,
    })
  }, [settings])

  // Number('') is 0: a cleared "minimum margin" was saved as a 0 % margin (in
  // range, so the server accepted it) and the toast said "saved". Only the
  // competitor band may be left empty — empty there means "no band".
  const requiredBlank = [form.min_margin_pct, form.max_step_pct, form.target_coverage_days]
    .some(v => v.trim() === '')

  const save = async () => {
    setBusy(true); setError(null)
    try {
      const band = form.competitor_band_pct.trim()
      await putPricingSettings({
        min_margin_pct: Number(form.min_margin_pct), max_step_pct: Number(form.max_step_pct),
        target_coverage_days: Number(form.target_coverage_days),
        write_sale_price: form.write_sale_price,
        ...(band === '' ? { clear_competitor_band: true } : { competitor_band_pct: Number(band) }),
      })
      addToast(t('pricing.settings_saved'), '', 'success', { quiet: true })
      onChanged()
    } catch (e) { setError(e) } finally { setBusy(false) }
  }

  return (
    <div data-tour="pricing.settings" style={{ display: 'grid', gap: 14, maxWidth: 640 }}>
      <Muted>{t('pricing.settings_intro')}</Muted>
      <Field label={t('pricing.set_min_margin')} hint={t('pricing.set_min_margin_hint')}>
        <input style={input} type="number" min="0" max="95" step="0.5" disabled={!canWrite} value={form.min_margin_pct}
          onChange={e => setForm({ ...form, min_margin_pct: e.target.value })} />
      </Field>
      <Field label={t('pricing.set_max_step')} hint={t('pricing.set_max_step_hint')}>
        <input style={input} type="number" min="1" max="50" step="0.5" disabled={!canWrite} value={form.max_step_pct}
          onChange={e => setForm({ ...form, max_step_pct: e.target.value })} />
      </Field>
      <Field label={t('pricing.set_target_coverage')} hint={t('pricing.set_target_coverage_hint')}>
        <input style={input} type="number" min="7" max="730" step="1" disabled={!canWrite} value={form.target_coverage_days}
          onChange={e => setForm({ ...form, target_coverage_days: e.target.value })} />
      </Field>
      <Field label={t('pricing.set_band')} hint={t('pricing.set_band_hint')}>
        <input style={input} type="number" min="0" max="100" step="0.5" disabled={!canWrite} value={form.competitor_band_pct}
          placeholder={t('pricing.set_band_off')} onChange={e => setForm({ ...form, competitor_band_pct: e.target.value })} />
      </Field>
      <label style={{ display: 'flex', gap: 10, alignItems: 'flex-start', border: `1px solid ${C.border}`, borderRadius: 10, padding: 12 }}>
        <input type="checkbox" disabled={!canWrite} checked={form.write_sale_price}
          onChange={e => setForm({ ...form, write_sale_price: e.target.checked })} style={{ marginTop: 3 }} />
        <span style={{ fontSize: 13 }}>
          <strong>{t('pricing.set_write')}</strong>
          <span style={{ display: 'block', color: C.muted, marginTop: 3, lineHeight: 1.5 }}>{t('pricing.set_write_hint')}</span>
        </span>
      </label>
      {error ? <InlineError error={error} onDismiss={() => setError(null)} /> : null}
      {canWrite && <div><Button variant="primary" size="sm" loading={busy} onClick={save}
        disabled={requiredBlank}>{t('pricing.settings_save')}</Button></div>}
    </div>
  )
}
