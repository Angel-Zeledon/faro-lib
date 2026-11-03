'use client'
/**
 * When a schedule runs, in words instead of a cron expression.
 *
 * The screen used to offer six fixed choices, so "every day at 6:00" (the
 * morning routine the owner asked for, 2026-11-03) did not exist: there was
 * midnight, or Monday at 6. Here the person picks how often and at what time;
 * the cron is derived, and an expression this picker cannot describe (one typed
 * through the API) stays editable as text instead of being overwritten.
 *
 * The hour is the COMPANY's (the backend reads the cron in the tenant's zone).
 */
import { useEffect, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { Select } from '@/components/ui/Input'

type Mode = 'daily' | 'weekdays' | 'weekly' | 'monthly' | 'hourly' | 'custom'

interface Parsed { mode: Mode; hour: number; minute: number; weekday: number; monthday: number }

const DEFAULTS: Parsed = { mode: 'daily', hour: 6, minute: 0, weekday: 1, monthday: 1 }
const int = (s: string) => (/^\d+$/.test(s) ? Number(s) : NaN)

/** Read a cron into the picker, or 'custom' when it is not one of its shapes. */
export function parseCron(expr: string): Parsed {
  const p = (expr || '').trim().split(/\s+/)
  if (p.length !== 5) return { ...DEFAULTS, mode: 'custom' }
  const [mi, h, dom, mon, dow] = p
  const minute = int(mi), hour = int(h)
  if (mon !== '*') return { ...DEFAULTS, mode: 'custom' }
  if (h === '*' && dom === '*' && dow === '*' && minute >= 0 && minute < 60) {
    return { ...DEFAULTS, mode: 'hourly', minute }
  }
  if (!(minute >= 0 && minute < 60 && hour >= 0 && hour < 24)) return { ...DEFAULTS, mode: 'custom' }
  if (dom === '*' && dow === '*') return { ...DEFAULTS, mode: 'daily', hour, minute }
  if (dom === '*' && dow === '1-5') return { ...DEFAULTS, mode: 'weekdays', hour, minute }
  if (dom === '*' && int(dow) >= 0 && int(dow) <= 6) return { ...DEFAULTS, mode: 'weekly', hour, minute, weekday: int(dow) }
  if (dow === '*' && int(dom) >= 1 && int(dom) <= 28) return { ...DEFAULTS, mode: 'monthly', hour, minute, monthday: int(dom) }
  return { ...DEFAULTS, mode: 'custom' }
}

export function buildCron(p: Parsed): string {
  const m = p.minute, h = p.hour
  switch (p.mode) {
    case 'daily':    return `${m} ${h} * * *`
    case 'weekdays': return `${m} ${h} * * 1-5`
    case 'weekly':   return `${m} ${h} * * ${p.weekday}`
    case 'monthly':  return `${m} ${h} ${p.monthday} * *`
    case 'hourly':   return `${m} * * * *`
    default:         return ''
  }
}

const pad = (n: number) => String(n).padStart(2, '0')

/** "Todos los días a las 06:00" — or the raw expression when it has no words. */
export function describeCron(expr: string, t: (k: string, p?: Record<string, string | number>) => string): string {
  const p = parseCron(expr)
  const time = `${pad(p.hour)}:${pad(p.minute)}`
  switch (p.mode) {
    case 'daily':    return t('cron.say_daily', { time })
    case 'weekdays': return t('cron.say_weekdays', { time })
    case 'weekly':   return t('cron.say_weekly', { day: t(`cron.weekday_${p.weekday}`), time })
    case 'monthly':  return t('cron.say_monthly', { day: p.monthday, time })
    case 'hourly':   return t('cron.say_hourly', { minute: pad(p.minute) })
    default:         return expr
  }
}

export default function CronPicker({ value, onChange, compact }: {
  value: string
  onChange: (cron: string) => void
  /** Desktop's 12px controls; the phone uses the full-size ones. */
  compact?: boolean
}) {
  const { t } = useLanguage()
  const [state, setState] = useState<Parsed>(() => parseCron(value))
  const [custom, setCustom] = useState(value)
  // A schedule loaded from the server replaces what is on screen.
  useEffect(() => {
    if (value !== (state.mode === 'custom' ? custom : buildCron(state))) {
      setState(parseCron(value)); setCustom(value)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value])

  const apply = (patch: Partial<Parsed>) => {
    const next = { ...state, ...patch }
    setState(next)
    if (next.mode === 'custom') onChange(custom || value)
    else onChange(buildCron(next))
  }

  const fs = compact ? 12 : 15
  const field: React.CSSProperties = { fontSize: fs, minHeight: compact ? undefined : 44 }
  const timeValue = `${pad(state.hour)}:${pad(state.minute)}`

  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
      <Select chevron aria-label={t('settings.frequency')} value={state.mode}
        onChange={e => apply({ mode: e.target.value as Mode })} style={{ ...field, minWidth: 190 }}>
        {(['daily', 'weekdays', 'weekly', 'monthly', 'hourly', 'custom'] as Mode[]).map(m => (
          <option key={m} value={m}>{t(`cron.mode_${m}`)}</option>
        ))}
      </Select>

      {state.mode === 'weekly' && (
        <Select chevron aria-label={t('cron.weekday_label')} value={String(state.weekday)}
          onChange={e => apply({ weekday: Number(e.target.value) })} style={field}>
          {[1, 2, 3, 4, 5, 6, 0].map(d => <option key={d} value={d}>{t(`cron.weekday_${d}`)}</option>)}
        </Select>
      )}

      {state.mode === 'monthly' && (
        <Select chevron aria-label={t('cron.monthday_label')} value={String(state.monthday)}
          onChange={e => apply({ monthday: Number(e.target.value) })} style={field}>
          {Array.from({ length: 28 }, (_, i) => i + 1).map(d => (
            <option key={d} value={d}>{t('cron.monthday_n', { n: d })}</option>
          ))}
        </Select>
      )}

      {state.mode !== 'hourly' && state.mode !== 'custom' && (
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: fs, color: 'var(--muted)' }}>
          {t('cron.at')}
          <input type="time" value={timeValue} step={300} aria-label={t('cron.time_label')}
            onChange={e => {
              const [h, m] = e.target.value.split(':').map(Number)
              if (Number.isFinite(h) && Number.isFinite(m)) apply({ hour: h, minute: m })
            }}
            style={{
              ...field, padding: compact ? '5px 8px' : '8px 10px', borderRadius: 8,
              border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)',
            }} />
        </label>
      )}

      {state.mode === 'hourly' && (
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: fs, color: 'var(--muted)' }}>
          {t('cron.at_minute')}
          <Select chevron value={String(state.minute)} onChange={e => apply({ minute: Number(e.target.value) })} style={field}>
            {[0, 15, 30, 45].map(m => <option key={m} value={m}>:{pad(m)}</option>)}
          </Select>
        </label>
      )}

      {state.mode === 'custom' && (
        <input value={custom} aria-label={t('cron.custom_label')} placeholder="0 6 * * *"
          onChange={e => { setCustom(e.target.value); onChange(e.target.value) }}
          style={{
            ...field, fontFamily: 'monospace', padding: compact ? '5px 8px' : '8px 10px', borderRadius: 8,
            border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)', minWidth: 160,
          }} />
      )}
    </div>
  )
}
