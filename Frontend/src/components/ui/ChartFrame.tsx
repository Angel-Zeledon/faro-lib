'use client'
/**
 * Frame for a chart: title, height by tier, and a "View table" toggle that
 * shows the same series as a table for anyone who cannot read the chart.
 * Pair with `responsiveEcharts` (lib/chartResponsive.ts) for the ECharts option.
 */
import { useId, useState, type ReactNode } from 'react'
import { Table2, BarChart3 } from 'lucide-react'
import { useBreakpoint } from '@/hooks/useBreakpoint'
import { useLanguage } from '@/contexts/LanguageContext'
import type { Tier } from '@/lib/breakpoints'

export interface ChartFrameProps {
  title: string
  /** Unit of the y axis, shown next to the title. */
  unit?: string
  heightByTier: Record<Tier, number>
  /** Renders the same series as a table; enables the toggle. */
  table?: () => ReactNode
  children: ReactNode
}

export function ChartFrame({ title, unit, heightByTier, table, children }: ChartFrameProps) {
  const tier = useBreakpoint()
  const { t } = useLanguage()
  const [showTable, setShowTable] = useState(false)
  const bodyId = useId()
  const height = heightByTier[tier]

  return (
    <figure style={{ margin: 0, minWidth: 0 }}>
      <figcaption style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 8 }}>
        <span style={{ fontSize: 14, fontWeight: 600, color: 'var(--text)' }}>
          {title}
          {unit && <span style={{ fontWeight: 400, color: 'var(--text-dim)' }}> ({unit})</span>}
        </span>
        {table && (
          <button
            type="button"
            onClick={() => setShowTable(v => !v)}
            aria-expanded={showTable}
            aria-controls={bodyId}
            style={{
              display: 'inline-flex', alignItems: 'center', gap: 6, minHeight: tier === 'desktop' ? 32 : 44, padding: '0 12px',
              fontSize: 13, background: 'transparent', color: 'var(--text)', border: '1px solid var(--border)',
              borderRadius: 8, cursor: 'pointer',
            }}
          >
            {showTable ? <BarChart3 size={14} /> : <Table2 size={14} />}
            {showTable ? t('chart.view_chart') : t('chart.view_table')}
          </button>
        )}
      </figcaption>
      <div id={bodyId} style={showTable ? { overflowX: 'auto' } : { height, minWidth: 0 }}>
        {showTable && table ? table() : children}
      </div>
    </figure>
  )
}

export default ChartFrame
