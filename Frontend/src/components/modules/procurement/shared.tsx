'use client'
import type { CSSProperties, HTMLAttributes, ReactNode } from 'react'
import { activeCurrency } from '@/lib/currency'
import { fmtNum } from '@/lib/numberLocale'

export const C = {
  surface: 'var(--surface)', card: 'var(--surface-2)', border: 'var(--border)',
  text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)',
  good: '#2E8B62', warn: '#B7791F', bad: '#C0504D',
}

export const fieldStyle: CSSProperties = {
  minHeight: 38, padding: '0 10px', fontSize: 14, borderRadius: 8, boxSizing: 'border-box',
  border: `1px solid ${C.border}`, background: C.surface, color: C.text, minWidth: 0,
}

export const buttonStyle = (primary = true, disabled = false): CSSProperties => ({
  all: 'unset', boxSizing: 'border-box', cursor: disabled ? 'default' : 'pointer', minHeight: 38,
  padding: '0 16px', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8,
  borderRadius: 8, fontSize: 14, fontWeight: 600, opacity: disabled ? 0.55 : 1,
  background: primary ? C.accent : 'transparent', color: primary ? '#fff' : C.text,
  border: primary ? 'none' : `1px solid ${C.border}`,
})

/** A unit price: the currency's symbol and up to 4 decimals (a 0-decimal currency
 *  still shows 2.5, which `formatMoney` would round to 3). */
export function price(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—'
  const c = activeCurrency()
  return `${c.symbol}${n.toLocaleString(c.locale, {
    minimumFractionDigits: Math.max(c.decimals || 0, 0), maximumFractionDigits: 4,
  })}`
}

/** A percentage in the interface language ("12,5%" in Spanish, not "12.5%"). */
export function pct(n: number | null | undefined, digits = 1): string {
  return n == null || Number.isNaN(n) ? '—' : `${num(n, digits)}%`
}

/** A plain number in the interface language, with exactly `digits` decimals when given. */
export function num(n: number, digits?: number): string {
  return digits == null ? fmtNum(n) : fmtNum(n, { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function Card({ children, style, ...rest }: { children: ReactNode; style?: CSSProperties } & HTMLAttributes<HTMLDivElement>) {
  return (
    <div {...rest} style={{
      background: C.card, border: `1px solid ${C.border}`, borderRadius: 12, padding: 14, ...style,
    }}>{children}</div>
  )
}

export function Muted({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return <p style={{ fontSize: 13.5, color: C.muted, lineHeight: 1.55, margin: '0 0 12px', ...style }}>{children}</p>
}

export const th: CSSProperties = {
  textAlign: 'left', fontSize: 11.5, fontWeight: 700, letterSpacing: 0.3, textTransform: 'uppercase',
  color: C.dim, padding: '6px 8px', borderBottom: `1px solid ${C.border}`, whiteSpace: 'nowrap',
}
export const td: CSSProperties = { padding: '7px 8px', fontSize: 13.5, color: C.text, borderBottom: `1px solid ${C.border}`, verticalAlign: 'top' }

export function Scroll({ children }: { children: ReactNode }) {
  return <div style={{ overflowX: 'auto', border: `1px solid ${C.border}`, borderRadius: 10, background: C.surface }}>{children}</div>
}
