'use client'
// Small pieces every tab of the pricing module shares: number formatting that
// follows the interface language, the role check, and the provenance chips.
import type { CSSProperties, ReactNode } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { localeFor } from '@/lib/numberLocale'
import { getUser } from '@/lib/auth'

export const C = {
  surface: 'var(--surface)', card: 'var(--surface-2)', border: 'var(--border)',
  text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)', accent: 'var(--accent)',
  good: '#2E8B62', warn: '#B7791F', bad: '#C0504D',
}

export function useFmt() {
  const { lang } = useLanguage()
  const loc = localeFor(lang)
  return {
    num: (n: number | null | undefined, d = 2) =>
      n === null || n === undefined || Number.isNaN(n) ? '—'
        : n.toLocaleString(loc, { minimumFractionDigits: d, maximumFractionDigits: d }),
    signed: (n: number | null | undefined, d = 2) =>
      n === null || n === undefined || Number.isNaN(n) ? '—'
        : `${n > 0 ? '+' : ''}${n.toLocaleString(loc, { minimumFractionDigits: d, maximumFractionDigits: d })}`,
    pct: (n: number | null | undefined, d = 1) =>
      n === null || n === undefined || Number.isNaN(n) ? '—'
        : `${n > 0 ? '+' : ''}${n.toLocaleString(loc, { minimumFractionDigits: d, maximumFractionDigits: d })}%`,
    date: (s: string | null | undefined) => (s ? s.slice(0, 10) : '—'),
  }
}

export function useCanWrite() {
  const role = getUser()?.role
  return role === 'admin' || role === 'analyst'
}

export const input: CSSProperties = {
  padding: '7px 9px', fontSize: 13, border: `1px solid ${C.border}`, borderRadius: 6,
  background: C.surface, color: C.text, minWidth: 0,
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label style={{ display: 'grid', gap: 4, fontSize: 12, color: C.muted }}>
      <span>{label}</span>
      {children}
      {hint && <span style={{ fontSize: 11.5, color: C.dim }}>{hint}</span>}
    </label>
  )
}

export function Chip({ tone, children, title }: { tone?: 'good' | 'warn' | 'bad' | 'muted'; children: ReactNode; title?: string }) {
  const color = tone === 'good' ? C.good : tone === 'warn' ? C.warn : tone === 'bad' ? C.bad : C.muted
  return (
    <span title={title} style={{
      display: 'inline-block', padding: '1px 8px', borderRadius: 999, fontSize: 11.5, fontWeight: 600,
      border: `1px solid ${color}`, color, whiteSpace: 'nowrap',
    }}>{children}</span>
  )
}

export function Muted({ children }: { children: ReactNode }) {
  return <p style={{ margin: '4px 0', fontSize: 13, color: C.muted, lineHeight: 1.5 }}>{children}</p>
}

export function Scroll({ children }: { children: ReactNode }) {
  return <div style={{ overflowX: 'auto' }}>{children}</div>
}

export const tableCss: CSSProperties = { width: '100%', borderCollapse: 'collapse', fontSize: 13 }
export const th: CSSProperties = {
  textAlign: 'left', padding: '8px 10px', fontSize: 11, textTransform: 'uppercase',
  letterSpacing: 0.4, color: C.dim, borderBottom: `1px solid ${C.border}`, whiteSpace: 'nowrap',
}
export const td: CSSProperties = { padding: '8px 10px', borderBottom: `1px solid ${C.border}`, verticalAlign: 'top' }
export const num: CSSProperties = { textAlign: 'right', fontVariantNumeric: 'tabular-nums' }
