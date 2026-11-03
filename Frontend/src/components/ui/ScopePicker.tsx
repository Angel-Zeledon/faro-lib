'use client'
/**
 * Pick one value from a known list, with type-to-filter — the scope of a
 * scenario rule (a product, a category, a supplier).
 *
 * Owner's request, 2026-11-03: in Escenarios the product had to be typed by
 * hand, and a code typed slightly wrong matched nothing and came back as a
 * comparison full of zeros. The options come from the session's own forecast
 * and stock, so what can be picked is exactly what the simulation can reach.
 *
 * The empty value means "all" and is always the first option.
 */
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { ChevronDown, X } from 'lucide-react'

export interface ScopeOption { value: string; label: string; hint?: string }

const MAX_SHOWN = 60

export default function ScopePicker({
  value, onChange, options, allLabel, placeholder, ariaLabel, noMatchLabel, moreLabel,
}: {
  value: string
  onChange: (value: string) => void
  options: ScopeOption[]
  /** Text of the "every product / category / supplier" choice. */
  allLabel: string
  placeholder: string
  ariaLabel: string
  noMatchLabel: string
  /** "{n} more — keep typing", shown when the filter leaves too many. */
  moreLabel: (n: number) => string
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [active, setActive] = useState(0)
  const boxRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const listId = useId()

  const selected = options.find(o => o.value === value)
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase()
    if (!q) return options
    return options.filter(o =>
      o.value.toLowerCase().includes(q) || o.label.toLowerCase().includes(q)
      || (o.hint ?? '').toLowerCase().includes(q))
  }, [options, query])
  const shown = matches.slice(0, MAX_SHOWN)
  // Row 0 is "all"; the matches follow it.
  const rows: (ScopeOption | null)[] = [null, ...shown]

  useEffect(() => {
    if (!open) return
    const onDoc = (e: MouseEvent) => {
      if (!boxRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])

  const pick = (opt: ScopeOption | null) => {
    onChange(opt ? opt.value : '')
    setQuery('')
    setOpen(false)
  }

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setOpen(true); setActive(a => Math.min(a + 1, rows.length - 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setActive(a => Math.max(a - 1, 0)) }
    else if (e.key === 'Enter' && open) {
      e.preventDefault()
      // Typed text that matches nothing must not silently become "all".
      if (query.trim() && !matches.length) return
      pick(rows[active] ?? null)
    }
    else if (e.key === 'Escape') { setOpen(false); setQuery('') }
  }

  const shownText = open ? query : (selected ? selected.label : (value || ''))

  return (
    <div ref={boxRef} style={{ position: 'relative' }}>
      <div style={{
        display: 'flex', alignItems: 'center', gap: 4,
        border: '1px solid var(--border)', borderRadius: 8, background: 'var(--bg)',
        padding: '0 6px 0 10px', minHeight: 32,
      }}>
        <input
          ref={inputRef}
          role="combobox"
          aria-label={ariaLabel}
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          value={shownText}
          placeholder={selected || value ? '' : placeholder}
          onFocus={() => { setOpen(true); setActive(0) }}
          // While typing, the first MATCH is the one Enter takes, not "all".
          onChange={e => { setQuery(e.target.value); setOpen(true); setActive(e.target.value.trim() ? 1 : 0) }}
          onKeyDown={onKey}
          style={{
            all: 'unset', flex: 1, minWidth: 0, fontSize: 13, color: 'var(--text)',
            padding: '6px 0', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
          }}
        />
        {value ? (
          <button type="button" aria-label={allLabel} title={allLabel}
            onClick={() => { pick(null); inputRef.current?.blur() }}
            style={{ all: 'unset', cursor: 'pointer', display: 'flex', color: 'var(--dim)', padding: 4 }}>
            <X size={13} />
          </button>
        ) : (
          <ChevronDown size={13} aria-hidden="true" style={{ color: 'var(--dim)' }} />
        )}
      </div>
      {open && (
        <ul id={listId} role="listbox" style={{
          position: 'absolute', zIndex: 30, top: 'calc(100% + 4px)', left: 0, right: 0,
          maxHeight: 260, overflowY: 'auto', margin: 0, padding: 4, listStyle: 'none',
          background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 8,
          boxShadow: '0 8px 24px rgba(0,0,0,0.14)', minWidth: 220,
        }}>
          {rows.map((opt, i) => {
            const isSel = opt ? opt.value === value : !value
            return (
              <li key={opt ? opt.value : '__all'} role="option" aria-selected={isSel}
                onMouseDown={e => { e.preventDefault(); pick(opt) }}
                onMouseEnter={() => setActive(i)}
                style={{
                  padding: '6px 8px', borderRadius: 6, cursor: 'pointer', fontSize: 13,
                  background: i === active ? 'var(--surface-2)' : 'transparent',
                  fontWeight: isSel ? 700 : 400, color: 'var(--text)',
                }}>
                {opt ? (
                  <>
                    <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{opt.label}</div>
                    {opt.hint && <div style={{ fontSize: 11, color: 'var(--dim)' }}>{opt.hint}</div>}
                  </>
                ) : <span style={{ color: 'var(--muted)' }}>{allLabel}</span>}
              </li>
            )
          })}
          {matches.length === 0 && (
            <li style={{ padding: '6px 8px', fontSize: 12, color: 'var(--dim)' }}>{noMatchLabel}</li>
          )}
          {matches.length > MAX_SHOWN && (
            <li style={{ padding: '6px 8px', fontSize: 11.5, color: 'var(--dim)' }}>{moreLabel(matches.length - MAX_SHOWN)}</li>
          )}
        </ul>
      )}
    </div>
  )
}
