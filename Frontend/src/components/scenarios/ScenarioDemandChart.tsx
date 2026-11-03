'use client'
/**
 * The variance a scenario makes, period by period, and why it orders more, or
 * why it does not need to (owner's request, 2026-11-03).
 *
 * Two lines per product: what it would sell normally and what it would sell
 * under the scenario, from the same curve the semáforo planned on (the backend
 * sends them: /scenarios/preview `series`). The shaded band is the stretch the
 * order has to cover: the supplier's lead time. Under the chart, one sentence
 * built only from the numbers on screen: demand in that stretch before and
 * after, the stock (and what is on its way), and the quantity before and after.
 */
import { useMemo, useState } from 'react'
import dynamic from 'next/dynamic'
import { useLanguage } from '@/contexts/LanguageContext'
import { useTheme } from '@/contexts/ThemeContext'
import { useCssToken } from '@/components/forecast/shared'
import type { ScenarioSeries } from '@/lib/types'

const ReactECharts = dynamic(() => import('echarts-for-react'), { ssr: false })

const n0 = (n: number) => Math.round(n).toLocaleString()

export function explainSeries(s: ScenarioSeries, t: (k: string, p?: Record<string, string | number>) => string): string {
  const win = s.points.slice(0, Math.max(1, s.window))
  const before = win.reduce((a, p) => a + p.base, 0)
  const after = win.reduce((a, p) => a + p.scenario, 0)
  const dq = Math.round(s.scenario_qty) - Math.round(s.base_qty)
  const pct = before > 0 ? Math.round((after / before - 1) * 100) : 0
  const name = s.display_name || s.sku
  const stock = n0((s.current_stock ?? 0) + (s.incoming_qty ?? 0))
  const p = {
    name, days: s.lead_time_days, before: n0(before), after: n0(after),
    pct: `${pct > 0 ? '+' : ''}${pct}%`, stock, dq: n0(Math.abs(dq)),
    base_qty: n0(s.base_qty), scen_qty: n0(s.scenario_qty),
  }
  const demandMoved = Math.abs(after - before) >= 0.5
  if (!demandMoved && dq === 0) return t('scenarios.series_why_nothing', p)
  if (!demandMoved) return t(dq > 0 ? 'scenarios.series_why_supply_more' : 'scenarios.series_why_supply_less', p)
  if (dq > 0) return t('scenarios.series_why_more', p)
  if (dq < 0) return t('scenarios.series_why_less', p)
  if (after > before) return t(s.base_qty > 0 ? 'scenarios.series_why_same_order' : 'scenarios.series_why_stock_covers', p)
  return t('scenarios.series_why_down_no_order', p)
}

export default function ScenarioDemandChart({ series }: { series: ScenarioSeries[] }) {
  const { t } = useLanguage()
  const { theme } = useTheme()
  const [pick, setPick] = useState(0)
  const accent = useCssToken('--accent', '#0C7C72', theme)
  const dim = useCssToken('--dim', '#7A8A8C', theme)
  const border = useCssToken('--border', '#E2E8E8', theme)
  const text = useCssToken('--text', '#16282A', theme)
  const s = series[Math.min(pick, series.length - 1)]

  const option = useMemo(() => {
    if (!s) return {}
    const dates = s.points.map(p => p.date || '')
    const win = Math.max(1, Math.min(s.window, dates.length))
    return {
      grid: { left: 48, right: 16, top: 28, bottom: 32 },
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: text, fontSize: 11 },
        data: [t('scenarios.series_normal'), t('scenarios.series_scenario')] },
      xAxis: { type: 'category', data: dates, axisLabel: { color: dim, fontSize: 10 },
        axisLine: { lineStyle: { color: border } } },
      yAxis: { type: 'value', axisLabel: { color: dim, fontSize: 10 }, splitLine: { lineStyle: { color: border } } },
      series: [
        { name: t('scenarios.series_normal'), type: 'line', data: s.points.map(p => p.base), symbol: 'none',
          lineStyle: { color: dim, type: 'dashed', width: 2 }, itemStyle: { color: dim },
          markArea: { silent: true, itemStyle: { color: 'rgba(12,124,114,0.07)' },
            label: { show: true, position: 'insideTop', color: dim, fontSize: 10, formatter: t('scenarios.series_window') },
            data: [[{ xAxis: dates[0] }, { xAxis: dates[win - 1] }]] } },
        { name: t('scenarios.series_scenario'), type: 'line', data: s.points.map(p => p.scenario), symbol: 'none',
          lineStyle: { color: accent, width: 2.5 }, itemStyle: { color: accent },
          areaStyle: { color: 'rgba(12,124,114,0.08)' } },
      ],
    }
  }, [s, accent, dim, border, text, t])

  if (!series.length || !s) return null
  return (
    <div>
      {series.length > 1 && (
        <div role="tablist" aria-label={t('scenarios.series_title')} style={{ display: 'flex', gap: 6, flexWrap: 'wrap', marginBottom: 10 }}>
          {series.map((x, i) => (
            <button key={x.sku} type="button" role="tab" aria-selected={i === pick} onClick={() => setPick(i)} style={{
              all: 'unset', cursor: 'pointer', padding: '5px 10px', borderRadius: 999, fontSize: 12,
              border: `1px solid ${i === pick ? 'var(--accent)' : 'var(--border)'}`,
              color: i === pick ? 'var(--accent)' : 'var(--muted)', fontWeight: i === pick ? 700 : 500,
            }}>{x.display_name || x.sku}</button>
          ))}
        </div>
      )}
      <ReactECharts option={option} style={{ height: 240, width: '100%' }} notMerge />
      <p style={{ margin: '8px 0 0', fontSize: 13, lineHeight: 1.55, color: 'var(--text)' }}>
        {explainSeries(s, t)}
      </p>
    </div>
  )
}
