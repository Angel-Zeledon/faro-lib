'use client'
// The purchasing autopilot on /proveedores: what the enabled rules would
// create now, the exceptions left for a person (each with its reason), the
// last run and what it did — or why it created nothing — and "run now".
import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { getAutopilotPreview, listAutopilotRuns, runAutopilotNow } from '@/lib/api'
import type { AutopilotLine, AutopilotPreview, AutopilotReason, AutopilotRun, AutopilotRunSummary } from '@/lib/types'
import { getUser } from '@/lib/auth'
import { formatMoney } from '@/lib/currency'
import { useLanguage } from '@/contexts/LanguageContext'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import { useErrorDetail } from '@/components/ui/States'
import Card from '@/components/ui/Card'
import { Bot, Play, RefreshCw } from 'lucide-react'

const C = {
  border: 'var(--border)', text: 'var(--text)', dim: 'var(--dim)', muted: 'var(--muted)',
  indigo: 'var(--accent)', red: '#C0504D', green: '#2E8B62', amber: '#B7791F',
}

type Translate = (key: string, params?: Record<string, unknown>) => string

/** `t` echoes an unknown key; never put a raw key on screen. */
/** A count with its singular: "1 órdenes listas" was the plural for every n. */
function tn(t: Translate, key: string, n: number): string {
  return n === 1 ? t(`${key}_one`, { n }) : t(key, { n })
}

function tOr(t: Translate, key: string, fallbackKey: string, params?: Record<string, unknown>) {
  const text = t(key, params)
  return text === key ? t(fallbackKey, params) : text
}

const MONEY_PARAMS = new Set(['total', 'max', 'over_by', 'remaining'])

export function reasonText(t: Translate, r: AutopilotReason): string {
  const params: Record<string, unknown> = {}
  for (const [k, v] of Object.entries(r.params || {})) {
    params[k] = MONEY_PARAMS.has(k) && typeof v === 'number' ? formatMoney(v) : v
  }
  return tOr(t, `autopilot.reason.${r.code}`, 'autopilot.reason.unknown', params)
}

function outcomeText(t: Translate, s: AutopilotRunSummary | null | undefined, outcome: string | null): string {
  if (!s) return outcome === 'failed' ? t('autopilot.outcome.run_failed') : '—'
  if (s.outcome === 'created') {
    const parts = [tn(t, 'autopilot.outcome_created', s.orders_created)]
    if (s.lines_held) parts.push(tn(t, 'autopilot.outcome_held', s.lines_held))
    return parts.join(' · ')
  }
  if (s.outcome === 'failed') return t('autopilot.outcome.run_failed')
  return tOr(t, `autopilot.outcome.${s.outcome_reason}`, 'autopilot.outcome.all_lines_held')
}

export default function AutopilotPanel({ version = 0 }: {
  /** Bumped by the page when a rule is saved, so the preview follows it. */
  version?: number
}) {
  const { t, lang } = useLanguage()
  const confirm = useConfirm()
  const errorDetail = useErrorDetail()
  const canRun = getUser()?.role !== 'viewer'
  const [preview, setPreview] = useState<AutopilotPreview | null>(null)
  const [runs, setRuns] = useState<AutopilotRun[]>([])
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastResult, setLastResult] = useState<AutopilotRunSummary | null>(null)

  const load = useCallback(async () => {
    setLoading(true); setError(null)
    try {
      const [p, r] = await Promise.all([getAutopilotPreview(), listAutopilotRuns(1)])
      setPreview(p)
      setRuns(r.items)
    } catch (e) {
      setError(errorDetail(e) || t('autopilot.err_loading'))
    } finally {
      setLoading(false)
    }
  }, [errorDetail, t])

  useEffect(() => { load() }, [load, version])

  async function runNow() {
    const ok = await confirm({
      title: t('autopilot.run_confirm_title'), message: t('autopilot.run_confirm_message'),
      confirmLabel: t('autopilot.run_now'),
    })
    if (!ok) return
    setRunning(true); setError(null)
    try {
      setLastResult(await runAutopilotNow())
      await load()
    } catch (e) {
      setError(errorDetail(e) || t('autopilot.err_loading'))
    } finally {
      setRunning(false)
    }
  }

  const last = runs[0]
  const blocks = preview?.suppliers ?? []
  const exceptions: AutopilotLine[] = blocks.flatMap(b =>
    b.exceptions.map(e => ({ ...e, supplier_name: b.supplier_name })))
  const fmtDate = (iso: string) => new Date(iso).toLocaleString(lang === 'en' ? 'en-US' : 'es-CR', {
    day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
  })

  return (
    <Card data-tour="sup.autopilot" style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        <div style={{ flex: '1 1 420px' }}>
          <h2 style={{ margin: 0, fontSize: 15, fontWeight: 700, color: C.text, display: 'flex', alignItems: 'center', gap: 7 }}>
            <Bot size={16} aria-hidden="true" /> {t('autopilot.title')}
          </h2>
          <p style={{ margin: '6px 0 0', fontSize: 12.5, color: C.muted, lineHeight: 1.5 }}>{t('autopilot.intro')}</p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          <button type="button" onClick={load} disabled={loading}
                  style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '6px 11px', borderRadius: 6,
                           border: `1px solid ${C.border}`, background: 'transparent', color: C.text, fontSize: 12,
                           cursor: loading ? 'not-allowed' : 'pointer' }}>
            <RefreshCw size={12} aria-hidden="true" /> {t('autopilot.refresh')}
          </button>
          {canRun && (
            <button type="button" onClick={runNow} disabled={running || loading}
                    style={{ display: 'flex', alignItems: 'center', gap: 5, padding: '6px 12px', borderRadius: 6,
                             border: 'none', background: C.indigo, color: '#fff', fontSize: 12, fontWeight: 600,
                             cursor: running || loading ? 'not-allowed' : 'pointer' }}>
              <Play size={12} aria-hidden="true" /> {running ? t('autopilot.running') : t('autopilot.run_now')}
            </button>
          )}
        </div>
      </div>

      <p style={{ margin: '10px 0 0', fontSize: 12, color: C.muted }}>
        {last
          ? <>{t('autopilot.last_run', { date: fmtDate(last.started_at) })}
              {' '}({t(last.trigger === 'schedule' ? 'autopilot.trigger_schedule' : 'autopilot.trigger_manual')})
              {' — '}{outcomeText(t, last.summary, last.outcome)}</>
          : t('autopilot.last_run_none')}
      </p>
      {lastResult?.created && lastResult.created.length > 0 && (
        <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 12, color: C.text }}>
          {lastResult.created.map(c => (
            <li key={c.po_log_id}>
              <Link href={`/pedidos?po=${c.po_log_id}`} style={{ color: C.indigo }}>
                {t('autopilot.created_ref', { reference: c.reference, supplier: c.supplier_name, total: formatMoney(c.total) })}
              </Link>
              {' · '}{t(`autopilot.approval.${c.approval.status}`)}
              {c.approval.reason && <span style={{ color: C.amber }}> — {tOr(t, `autopilot.approval_reason.${c.approval.reason}`, 'autopilot.approval.draft')}</span>}
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" style={{ margin: '8px 0 0', fontSize: 12, color: C.red }}>{error}</p>}

      {!loading && preview && (
        <div style={{ marginTop: 14 }}>
          <div style={{ fontSize: 12.5, fontWeight: 700, color: C.text, marginBottom: 6 }}>
            {t('autopilot.preview_title')}
            <span style={{ fontWeight: 400, color: C.muted }}>
              {' · '}{tn(t, 'autopilot.ready_orders', preview.orders_ready)}
              {' · '}{tn(t, 'autopilot.held_lines', preview.lines_held)}
            </span>
          </div>
          {blocks.length === 0 && <p style={{ margin: 0, fontSize: 12.5, color: C.dim }}>{t('autopilot.no_rules')}</p>}
          {blocks.length > 0 && preview.orders_ready === 0 && preview.outcome_reason && (
            <p style={{ margin: '0 0 6px', fontSize: 12.5, color: C.dim }}>
              {tOr(t, `autopilot.outcome.${preview.outcome_reason}`, 'autopilot.outcome.all_lines_held')}
            </p>
          )}
          <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: C.text }}>
            {blocks.flatMap(b => b.orders.map(o => (
              <li key={`${b.supplier_id}-${o.warehouse ?? ''}`}>
                {o.warehouse
                  ? t(o.line_count === 1 ? 'autopilot.order_line_wh_one' : 'autopilot.order_line_wh', { supplier: b.supplier_name, warehouse: o.warehouse, lines: o.line_count, total: formatMoney(o.total) })
                  : t(o.line_count === 1 ? 'autopilot.order_line_one' : 'autopilot.order_line', { supplier: b.supplier_name, lines: o.line_count, total: formatMoney(o.total) })}
                {!b.rule.enabled && <span style={{ color: C.dim }}> ({t('autopilot.rule_off')})</span>}
              </li>
            )))}
          </ul>

          {exceptions.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 12.5, fontWeight: 700, color: C.text, marginBottom: 6 }}>{t('autopilot.exceptions_title')}</div>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                  <thead>
                    <tr>
                      {['autopilot.col_supplier', 'autopilot.col_sku', 'autopilot.col_qty', 'autopilot.col_reason'].map(k => (
                        <th key={k} style={{ textAlign: 'left', padding: '6px 8px', color: C.dim, fontWeight: 600, fontSize: 10.5,
                                             textTransform: 'uppercase', borderBottom: `1px solid ${C.border}` }}>{t(k)}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {exceptions.map((e, i) => (
                      <tr key={`${e.sku}-${e.warehouse ?? ''}-${i}`} style={{ borderBottom: `1px solid ${C.border}` }}>
                        <td style={{ padding: '6px 8px', color: C.muted }}>{e.supplier_name}{e.warehouse ? ` · ${e.warehouse}` : ''}</td>
                        <td style={{ padding: '6px 8px', color: C.text }}>
                          <span style={{ fontFamily: 'monospace' }}>{e.sku}</span>
                          {e.display_name && <span style={{ color: C.dim }}> {e.display_name}</span>}
                        </td>
                        <td style={{ padding: '6px 8px', fontVariantNumeric: 'tabular-nums' }}>{e.qty}</td>
                        <td style={{ padding: '6px 8px', color: C.text }}>
                          {(e.reasons ?? []).map(r => reasonText(t, r)).join(' ')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
