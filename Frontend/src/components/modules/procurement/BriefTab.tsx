'use client'
import { useEffect, useMemo, useState } from 'react'
import { Copy, Printer } from 'lucide-react'

import { procBrief, procSuppliers, type ProcBrief } from '@/lib/api'
import { formatMoney } from '@/lib/currency'
import { useLanguage } from '@/contexts/LanguageContext'
import Spinner from '@/components/ui/Spinner'
import { InlineError } from '@/components/ui/States'
import { fmtNum } from '@/lib/numberLocale'
import { UserFacingError } from '@/lib/userFacingError'
import { C, Card, Muted, Scroll, buttonStyle, fieldStyle, pct, price, td, th } from './shared'

const MONEY_PARAMS = new Set(['value', 'saving'])

export default function BriefTab() {
  const { t, lang } = useLanguage()
  const [suppliers, setSuppliers] = useState<string[]>([])
  const [supplier, setSupplier] = useState('')
  const [withAi, setWithAi] = useState(false)
  const [data, setData] = useState<ProcBrief | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [copied, setCopied] = useState(false)

  useEffect(() => { procSuppliers().then(setSuppliers).catch(() => setSuppliers([])) }, [])

  const run = async () => {
    if (!supplier.trim()) return
    setBusy(true); setError(null); setData(null); setCopied(false)
    try { setData(await procBrief(supplier.trim(), withAi, lang)) } catch (e) { setError(e) } finally { setBusy(false) }
  }

  const findingText = (f: ProcBrief['findings'][number]) => {
    const params: Record<string, string | number> = {}
    for (const [k, v] of Object.entries(f.params)) {
      // Numbers in the reader's language: 93.8 is "93,8" in Spanish.
      params[k] = v == null ? '—' : typeof v === 'number' ? (MONEY_PARAMS.has(k) ? formatMoney(v) : fmtNum(v)) : v
    }
    const key = f.code === 'volume' && f.params.share_pct != null ? 'volume_share' : f.code
    return t(`procurement.finding.${key}`, params)
  }

  const plain = useMemo(() => {
    if (!data) return ''
    const out = [t('procurement.brief.heading', { supplier: data.supplier }), '']
    data.findings.forEach(f => out.push(`- ${findingText(f)}`))
    if (data.skus.length) {
      out.push('', t('procurement.brief.table'))
      data.skus.forEach(s => out.push(
        `${s.sku}${s.name ? ` (${s.name})` : ''}: ${t('procurement.brief.col_own')} ${price(s.own_price)}`
        + (s.target_price != null ? ` · ${t('procurement.brief.col_bench')} ${price(s.benchmark_price)} · ${t('procurement.brief.col_target')} ${price(s.target_price)} · ${t('procurement.brief.col_walk')} ${price(s.walk_away_price)}` : ` · ${t('procurement.brief.status.no_benchmark')}`)))
    }
    if (data.narrative) out.push('', data.narrative)
    return out.join('\n')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data, lang])

  const copy = async () => {
    try { await navigator.clipboard.writeText(plain); setCopied(true) } catch { setCopied(false) }
  }
  const print = () => {
    // No `noopener` here: with it `window.open` returns null by specification,
    // so this button did nothing at all. The window is a blank page we write
    // ourselves; the opener link is cut by hand instead.
    const w = window.open('', '_blank', 'width=800,height=900')
    if (!w) { setError(new UserFacingError(t('procurement.brief.print_blocked'))); return }
    w.opener = null
    const esc = plain.replace(/&/g, '&amp;').replace(/</g, '&lt;')
    w.document.write(`<!doctype html><title>${t('procurement.title')}</title><pre style="font:14px/1.6 system-ui,sans-serif;white-space:pre-wrap;margin:32px">${esc}</pre>`)
    w.document.close()
    w.focus()
    w.print()
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <Muted style={{ margin: 0 }}>{t('procurement.brief.intro')}</Muted>
      <form data-tour="proc.brief" onSubmit={e => { e.preventDefault(); void run() }} style={{ display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap' }}>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
          {t('procurement.brief.supplier')}
          <input list="proc-brief-suppliers" value={supplier} onChange={e => setSupplier(e.target.value)} maxLength={200} style={{ ...fieldStyle, width: 240 }} />
          <datalist id="proc-brief-suppliers">{suppliers.map(s => <option key={s} value={s} />)}</datalist>
        </label>
        <label style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 13, color: C.muted, minHeight: 38 }}>
          <input type="checkbox" checked={withAi} onChange={e => setWithAi(e.target.checked)} /> {t('procurement.brief.with_ai')}
        </label>
        <button type="submit" style={buttonStyle(true, busy || !supplier.trim())} disabled={busy || !supplier.trim()}>
          {busy ? <Spinner /> : null} {t('procurement.brief.generate')}
        </button>
      </form>
      {error != null && <InlineError error={error} onDismiss={() => setError(null)} />}

      {data && (
        <Card>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8 }}>
            <div style={{ fontSize: 16, fontWeight: 700, color: C.text, flex: 1 }}>{t('procurement.brief.heading', { supplier: data.supplier })}</div>
            <button type="button" style={buttonStyle(false)} onClick={() => void copy()}><Copy size={15} aria-hidden="true" /> {copied ? t('procurement.brief.copied') : t('procurement.brief.copy')}</button>
            <button type="button" style={buttonStyle(false)} onClick={print}><Printer size={15} aria-hidden="true" /> {t('procurement.brief.print')}</button>
          </div>
          <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: C.dim, margin: '6px 0' }}>{t('procurement.brief.findings')}</div>
          <ul style={{ margin: '0 0 12px', paddingLeft: 18, fontSize: 14, color: C.text, lineHeight: 1.6 }}>
            {data.findings.map((f, i) => <li key={i}>{findingText(f)}</li>)}
          </ul>
          {data.unconverted_lines > 0 && <Muted>{t('procurement.brief.unconverted_n', { n: data.unconverted_lines })}</Muted>}

          {data.skus.length > 0 && (
            <>
              <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: C.dim, margin: '6px 0' }}>{t('procurement.brief.table')}</div>
              <Scroll>
                <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 760 }}>
                  <thead><tr>
                    <th style={th}>{t('procurement.brief.col_product')}</th>
                    <th style={th}>{t('procurement.brief.col_own')}</th>
                    <th style={th}>{t('procurement.brief.col_bench')}</th>
                    <th style={th}>{t('procurement.brief.col_gap')}</th>
                    <th style={th}>{t('procurement.brief.col_target')}</th>
                    <th style={th}>{t('procurement.brief.col_walk')}</th>
                    <th style={th}>{t('procurement.brief.col_saving')}</th>
                    <th style={th}>{t('procurement.brief.col_trend')}</th>
                  </tr></thead>
                  <tbody>
                    {data.skus.map(s => (
                      <tr key={s.sku}>
                        <td style={td}><div style={{ fontWeight: 600 }}>{s.sku}</div><div style={{ fontSize: 12, color: C.muted }}>{s.name}</div></td>
                        <td style={td}>{price(s.own_price)}</td>
                        <td style={td}>
                          {s.benchmark_price != null ? price(s.benchmark_price) : <span style={{ color: C.dim }}>{t('procurement.brief.status.no_benchmark')}</span>}
                          {s.benchmark_source && s.benchmark_supplier && <div style={{ fontSize: 11.5, color: C.muted }}>{t(`procurement.brief.bench_source.${s.benchmark_source}`, { supplier: s.benchmark_supplier })}</div>}
                        </td>
                        <td style={{ ...td, color: s.status === 'above_market' ? C.warn : C.text }}>{s.gap_pct == null ? '—' : pct(s.gap_pct)}</td>
                        <td style={{ ...td, fontWeight: 700 }}>{s.target_price != null ? price(s.target_price) : '—'}</td>
                        <td style={td}>{s.walk_away_price != null ? price(s.walk_away_price) : '—'}</td>
                        <td style={td}>{s.potential_saving ? formatMoney(s.potential_saving) : '—'}</td>
                        <td style={td}>{s.trend ? t(`procurement.forecast.trend.${s.trend.trend}`) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </Scroll>
              <Muted style={{ margin: '8px 0 0', fontSize: 12.5 }}>{t('procurement.brief.rule', { pct: fmtNum(data.walk_away_premium_pct) })}</Muted>
            </>
          )}

          {data.narrative && (
            <div style={{ marginTop: 14 }}>
              <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: C.dim, margin: '0 0 6px' }}>{t('procurement.brief.narrative')}</div>
              <p style={{ margin: 0, fontSize: 14, lineHeight: 1.65, color: C.text, whiteSpace: 'pre-wrap' }}>{data.narrative}</p>
            </div>
          )}
          {data.narrative_status && data.narrative_status !== 'ok' && (
            <Muted style={{ marginTop: 10 }}>{t(`procurement.brief.narrative_status.${data.narrative_status}`)}</Muted>
          )}
        </Card>
      )}
    </div>
  )
}
