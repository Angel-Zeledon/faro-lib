'use client'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Trash2, Upload } from 'lucide-react'

import {
  procDeleteQuote, procListQuotes, procParseQuote, procSaveQuote, procSuppliers,
  type ProcParsedQuote, type ProcQuoteLine, type ProcQuoteSummary,
} from '@/lib/api'
import { useLanguage } from '@/contexts/LanguageContext'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import Spinner from '@/components/ui/Spinner'
import { ErrorState, InlineError } from '@/components/ui/States'
import { localeFor } from '@/lib/numberLocale'
import { readNumber } from '@/lib/numberInput'
import { UserFacingError } from '@/lib/userFacingError'
import { C, Card, Muted, Scroll, buttonStyle, fieldStyle, td, th } from './shared'

/** A line under review. `unit_price` may be blank while a person retypes it. */
type Row = Omit<ProcQuoteLine, 'unit_price'> & { unit_price: number | null; key: number }

const FIELD_ORDER = ['code', 'description', 'quantity', 'unit_price', 'currency', 'delivery_days', 'moq', 'valid_until']

/** The number boxes of a line. What a person types is kept as typed (`drafts`)
 *  and read with `readNumber`: storing the parsed number back into the box ate
 *  the decimal mark mid-typing ("12," became 12), and an unreadable entry became
 *  a blank that was saved without a word. */
type NumField = 'quantity' | 'unit_price' | 'delivery_days' | 'moq'
const NUM_FIELDS: NumField[] = ['quantity', 'unit_price', 'delivery_days', 'moq']

/** GET /procurement/quotes answers with the newest 500 (service.list_quotes). */
const HISTORY_CAP = 500

/** One per confirmation: the server answers a repeated save with the quote it already made. */
const newToken = () => (typeof crypto !== 'undefined' && 'randomUUID' in crypto
  ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`)

export default function QuotesTab({ canWrite }: { canWrite: boolean }) {
  const { t, lang } = useLanguage()
  const confirm = useConfirm()
  const fileRef = useRef<HTMLInputElement>(null)

  const [file, setFile] = useState<File | null>(null)
  const [useAi, setUseAi] = useState(false)
  const [parsed, setParsed] = useState<ProcParsedQuote | null>(null)
  const [rows, setRows] = useState<Row[]>([])
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [mapping, setMapping] = useState<Record<string, number | ''>>({})
  const [reading, setReading] = useState(false)
  // Only the latest read may fill the review: picking a second file while the
  // first is still being read used to show the first file's lines under the
  // second one's name.
  const readSeq = useRef(0)
  const tokenRef = useRef(newToken())
  const [saving, setSaving] = useState(false)
  const [savedNote, setSavedNote] = useState(false)
  const [actionError, setActionError] = useState<unknown>(null)

  const [supplier, setSupplier] = useState('')
  const [ref, setRef] = useState('')
  const [currency, setCurrency] = useState('')
  const [validUntil, setValidUntil] = useState('')
  const [shipment, setShipment] = useState('')

  const [suppliers, setSuppliers] = useState<string[]>([])
  const [quotes, setQuotes] = useState<ProcQuoteSummary[] | null>(null)
  const [loadError, setLoadError] = useState<unknown>(null)

  const load = useCallback(() => {
    setLoadError(null)
    procListQuotes().then(setQuotes).catch(setLoadError)
    procSuppliers().then(setSuppliers).catch(() => setSuppliers([]))
  }, [])
  useEffect(() => { load() }, [load])

  const read = async (f: File, map?: Record<string, number | ''>) => {
    const mine = ++readSeq.current
    setReading(true)
    setActionError(null)
    setSavedNote(false)
    try {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('use_ai', String(useAi))
      if (map) {
        // By column index: a column whose header is blank (shown as "#3") or
        // repeated has no usable name, and naming it by text dropped the choice.
        const cols: Record<string, number> = {}
        for (const [k, v] of Object.entries(map)) if (v !== '') cols[k] = v
        fd.append('mapping', JSON.stringify(cols))
      }
      const res = await procParseQuote(fd)
      if (mine !== readSeq.current) return
      setParsed(res)
      setMapping(res.mapping ?? {})
      setRows(res.lines.map((l, i) => ({ ...l, key: i })))
      setDrafts({})
      if (res.header?.currency) setCurrency(c => c || res.header!.currency!)
      if (res.header?.valid_until) setValidUntil(v => v || res.header!.valid_until!)
    } catch (err) {
      if (mine !== readSeq.current) return
      setParsed(null)
      setRows([])
      setActionError(err)
    } finally {
      if (mine === readSeq.current) setReading(false)
    }
  }

  /** Everything that belongs to one quotation. A new file is a new quotation:
   *  keeping the previous file's currency, validity or confirmation token made
   *  the second quote inherit them. */
  const clearQuote = () => {
    setParsed(null); setRows([]); setDrafts({}); setMapping({}); setSupplier(''); setRef(''); setCurrency('')
    setValidUntil(''); setShipment(''); setActionError(null)
    tokenRef.current = newToken()
  }

  const onPick = (f: File | null) => {
    if (!f) return
    clearQuote()
    setFile(f)
    void read(f)
  }

  const reset = () => {
    readSeq.current++                       // a read still in flight no longer lands
    setReading(false)
    setFile(null)
    clearQuote()
    if (fileRef.current) fileRef.current.value = ''
  }

  const catalogue = useMemo(() => parsed?.catalogue ?? [], [parsed])
  const bySku = useMemo(() => new Map(catalogue.map(c => [c.sku, c])), [catalogue])
  const byFoldedSku = useMemo(() => new Map(catalogue.map(c => [c.sku.toLowerCase(), c])), [catalogue])
  const nameOf = (sku: string | null) => (sku ? bySku.get(sku)?.name ?? null : null)
  const patch = (key: number, p: Partial<Row>) =>
    setRows(rs => rs.map(r => (r.key === key ? { ...r, ...p } : r)))

  const draftKey = (r: Row, f: string) => `${r.key}:${f}`
  const cellText = (r: Row, f: NumField) => drafts[draftKey(r, f)] ?? (r[f] == null ? '' : String(r[f]))
  const setCell = (r: Row, f: NumField, s: string) => {
    setDrafts(d => ({ ...d, [draftKey(r, f)]: s }))
    patch(r.key, { [f]: readNumber(s) } as Partial<Row>)
  }
  /** A typed value that cannot be what was meant: unreadable, negative, or a
   *  fraction of a day. Blank is fine (unknown), except for the price. */
  const cellBad = (r: Row, f: NumField) => {
    const raw = drafts[draftKey(r, f)]
    if (raw == null || raw.trim() === '') return false
    const n = readNumber(raw)
    return n == null || n < 0 || (f === 'delivery_days' && !Number.isInteger(n))
  }
  /** The product box takes typing: the person writes a code or picks it from
   *  the list. It used to accept only an exact pick, so every keystroke that
   *  was not yet a full code was thrown away. A code the list does not show is
   *  sent as typed and the server says whether it exists. */
  const setProduct = (r: Row, v: string) => {
    setDrafts(d => ({ ...d, [draftKey(r, 'sku')]: v }))
    const s = v.trim()
    const hit = bySku.get(s) ?? byFoldedSku.get(s.toLowerCase())
    patch(r.key, s === ''
      ? { sku: null, match_method: 'none', match_confidence: 0, ambiguous: false }
      : { sku: hit ? hit.sku : s, match_method: 'manual', match_confidence: 1, ambiguous: false })
  }

  const firstProblem = (): string | null => {
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i]
      const f = NUM_FIELDS.find(x => cellBad(r, x))
      if (f) return t('procurement.quotes.number_invalid', { line: i + 1, field: t(`procurement.quotes.field.${f}`), value: drafts[draftKey(r, f)] })
    }
    if (shipment.trim() !== '' && (readNumber(shipment) == null || readNumber(shipment)! < 0)) {
      return t('procurement.quotes.shipment_invalid', { value: shipment })
    }
    return null
  }

  const save = async () => {
    if (!supplier.trim()) { setActionError(new UserFacingError(t('procurement.quotes.supplier_required'))); return }
    const problem = firstProblem()
    if (problem) { setActionError(new UserFacingError(problem)); return }
    setSaving(true)
    setActionError(null)
    try {
      await procSaveQuote({
        client_token: tokenRef.current,
        supplier_name: supplier.trim(), quote_ref: ref.trim() || null, currency: currency.trim().toUpperCase() || null,
        source_filename: file?.name ?? null, source_kind: parsed?.kind ?? 'manual',
        valid_until: validUntil || null, shipment_cost: readNumber(shipment),
        lines: rows.map(r => ({
          code: r.code, description: r.description, sku: r.sku, match_method: r.match_method,
          // A blank price goes as 0 so the server names the line that needs one.
          match_confidence: r.match_confidence, quantity: r.quantity, unit_price: r.unit_price ?? 0,
          delivery_days: r.delivery_days, moq: r.moq, valid_until: r.valid_until,
        })),
      })
      tokenRef.current = newToken()
      reset()
      setSavedNote(true)
      load()
    } catch (err) {
      setActionError(err)
    } finally {
      setSaving(false)
    }
  }

  const remove = async (q: ProcQuoteSummary) => {
    if (!(await confirm({ title: t('procurement.quotes.delete_title'), message: t('procurement.quotes.delete_body'),
      confirmLabel: t('procurement.quotes.delete'), danger: true }))) return
    try { await procDeleteQuote(q.id); load() } catch (err) { setActionError(err) }
  }

  const when = (iso: string) => new Date(iso).toLocaleDateString(localeFor(lang), { day: 'numeric', month: 'short', year: 'numeric' })
  /** A calendar date (YYYY-MM-DD) read as that day, not as UTC midnight. */
  const day = (iso: string) => when(`${iso.slice(0, 10)}T00:00:00`)
  /** The comparison keeps a quote while its date is today or later, in UTC (service._open_quote_lines). */
  const todayUtc = new Date().toISOString().slice(0, 10)
  const numCell = (r: Row, f: NumField, w: number) => (
    <input inputMode="decimal" value={cellText(r, f)} onChange={e => setCell(r, f, e.target.value)}
      aria-invalid={cellBad(r, f) || undefined}
      style={{ ...fieldStyle, width: w, minHeight: 32, ...(cellBad(r, f) ? { borderColor: C.bad } : {}) }} />
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {canWrite && (
        <Card data-tour="proc.upload">
          <div style={{ fontSize: 15, fontWeight: 700, color: C.text, marginBottom: 4 }}>{t('procurement.quotes.upload_title')}</div>
          <Muted>{t('procurement.quotes.upload_hint')}</Muted>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <input ref={fileRef} type="file" accept=".pdf,.xlsx,.xlsm,.csv,.tsv,.txt" hidden
              onChange={e => onPick(e.target.files?.[0] ?? null)} />
            <button type="button" style={buttonStyle(true, reading)} disabled={reading} onClick={() => fileRef.current?.click()}>
              <Upload size={16} aria-hidden="true" /> {t('procurement.quotes.choose_file')}
            </button>
            {file && <span style={{ fontSize: 13, color: C.muted }}>{file.name}</span>}
            <label style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 13, color: C.muted }}>
              <input type="checkbox" checked={useAi} onChange={e => setUseAi(e.target.checked)} />
              {t('procurement.quotes.use_ai')}
            </label>
            {reading && <span style={{ display: 'inline-flex', gap: 6, alignItems: 'center', fontSize: 13, color: C.muted }}><Spinner /> {t('procurement.quotes.reading')}</span>}
          </div>
          {actionError != null && <div style={{ marginTop: 10 }}><InlineError error={actionError} onDismiss={() => setActionError(null)} /></div>}
          {savedNote && <p role="status" style={{ margin: '10px 0 0', fontSize: 13.5, color: C.good, fontWeight: 600 }}>{t('procurement.quotes.saved')}</p>}
        </Card>
      )}

      {parsed && (
        <Card data-tour="proc.review">
          <div style={{ fontSize: 15, fontWeight: 700, color: C.text, marginBottom: 4 }}>{t('procurement.quotes.review_title')}</div>
          <Muted>{t('procurement.quotes.review_hint')}</Muted>
          {parsed.warnings.map(w => (
            <p key={w.code} role="status" style={{ fontSize: 13, color: C.warn, margin: '0 0 8px' }}>
              {t(`procurement.quotes.warn.${w.code}`, Object.fromEntries(Object.entries(w.params).map(([k, v]) => [k, String(v)])))}
            </p>
          ))}
          {parsed.skipped > 0 && <Muted style={{ margin: '0 0 8px' }}>{t('procurement.quotes.skipped_n', { n: parsed.skipped })}</Muted>}

          {parsed.headers && (
            <details style={{ marginBottom: 12 }}>
              <summary style={{ cursor: 'pointer', fontSize: 13.5, fontWeight: 600, color: C.text }}>{t('procurement.quotes.mapping_title')}</summary>
              <Muted style={{ marginTop: 8 }}>{t('procurement.quotes.mapping_hint')}</Muted>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                {FIELD_ORDER.map(f => (
                  <label key={f} style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
                    {t(`procurement.quotes.field.${f}`)}
                    <select value={mapping[f] ?? ''} style={fieldStyle}
                      onChange={e => setMapping(m => ({ ...m, [f]: e.target.value === '' ? '' : Number(e.target.value) }))}>
                      <option value="">{t('procurement.quotes.mapping_none')}</option>
                      {parsed.headers!.map((h, i) => <option key={i} value={i}>{h || `#${i + 1}`}</option>)}
                    </select>
                  </label>
                ))}
              </div>
              <button type="button" style={{ ...buttonStyle(false, reading), marginTop: 10 }} disabled={reading || !file}
                onClick={() => file && void read(file, mapping)}>{t('procurement.quotes.reread')}</button>
            </details>
          )}

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginBottom: 12 }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
              {t('procurement.quotes.supplier')}
              <input list="proc-suppliers" value={supplier} onChange={e => setSupplier(e.target.value)} maxLength={200} style={{ ...fieldStyle, width: 200 }} />
              <datalist id="proc-suppliers">{suppliers.map(s => <option key={s} value={s} />)}</datalist>
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
              {t('procurement.quotes.ref')}
              <input value={ref} onChange={e => setRef(e.target.value)} maxLength={100} style={{ ...fieldStyle, width: 150 }} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
              {t('procurement.quotes.currency')}
              <input value={currency} onChange={e => setCurrency(e.target.value)} maxLength={3} placeholder={t('procurement.quotes.currency_default')} style={{ ...fieldStyle, width: 130, textTransform: 'uppercase' }} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
              {t('procurement.quotes.valid_until')}
              <input type="date" value={validUntil} onChange={e => setValidUntil(e.target.value)} style={fieldStyle} />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 12, color: C.muted }}>
              {t('procurement.quotes.shipment')}
              <input inputMode="decimal" value={shipment} onChange={e => setShipment(e.target.value)} style={{ ...fieldStyle, width: 130 }} />
            </label>
          </div>

          <datalist id="proc-catalogue">
            {catalogue.map(c => <option key={c.sku} value={c.sku}>{c.name ?? ''}</option>)}
          </datalist>
          <Scroll>
            <table style={{ borderCollapse: 'collapse', width: '100%', minWidth: 760 }}>
              <thead><tr>
                <th style={th}>{t('procurement.quotes.col_quote_text')}</th>
                <th style={th}>{t('procurement.quotes.col_product')}</th>
                <th style={th}>{t('procurement.quotes.col_qty')}</th>
                <th style={th}>{t('procurement.quotes.col_price')}</th>
                <th style={th}>{t('procurement.quotes.col_days')}</th>
                <th style={th}>{t('procurement.quotes.col_moq')}</th>
                <th style={th} />
              </tr></thead>
              <tbody>
                {rows.map(r => (
                  <tr key={r.key}>
                    <td style={td}>
                      <div style={{ fontWeight: 600 }}>{r.code ?? '—'}</div>
                      <div style={{ fontSize: 12, color: C.muted }}>{r.description}</div>
                    </td>
                    <td style={td}>
                      <input list="proc-catalogue" value={drafts[draftKey(r, 'sku')] ?? r.sku ?? ''} placeholder={t('procurement.quotes.no_product')}
                        onChange={e => setProduct(r, e.target.value)}
                        style={{ ...fieldStyle, width: 150, minHeight: 32 }} />
                      <div style={{ fontSize: 11.5, marginTop: 2, color: r.ambiguous || (r.match_method === 'fuzzy_description') || (r.sku && !bySku.has(r.sku)) ? C.warn : C.muted }}>
                        {r.sku && !bySku.has(r.sku) && t('procurement.quotes.not_in_list')}
                        {r.sku && (nameOf(r.sku) ?? '')}
                        {r.sku && r.match_method === 'exact_code' && ` · ${t('procurement.quotes.match_exact')}`}
                        {r.sku && r.match_method === 'fuzzy_description' && ` · ${t('procurement.quotes.match_fuzzy', { pct: Math.round(r.match_confidence * 100) })}`}
                        {r.sku && r.match_method === 'manual' && ` · ${t('procurement.quotes.match_manual')}`}
                        {r.ambiguous && <div>{t('procurement.quotes.match_ambiguous')}</div>}
                      </div>
                    </td>
                    <td style={td}>{numCell(r, 'quantity', 80)}</td>
                    <td style={td}>{numCell(r, 'unit_price', 90)}</td>
                    <td style={td}>{numCell(r, 'delivery_days', 60)}</td>
                    <td style={td}>{numCell(r, 'moq', 70)}</td>
                    <td style={td}>
                      <button type="button" aria-label={t('procurement.quotes.remove_line')} title={t('procurement.quotes.remove_line')}
                        onClick={() => setRows(rs => rs.filter(x => x.key !== r.key))}
                        style={{ all: 'unset', cursor: 'pointer', color: C.dim, padding: 6 }}><Trash2 size={15} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Scroll>
          {rows.some(r => !r.sku) && <Muted style={{ margin: '10px 0 0' }}>{t('procurement.quotes.unmatched_n', { n: rows.filter(r => !r.sku).length })}</Muted>}
          <div style={{ display: 'flex', gap: 10, marginTop: 14 }}>
            <button type="button" style={buttonStyle(true, saving || rows.length === 0)} disabled={saving || rows.length === 0} onClick={() => void save()}>
              {saving ? t('procurement.quotes.saving') : t('procurement.quotes.save')}
            </button>
            <button type="button" style={buttonStyle(false)} onClick={reset}>{t('procurement.quotes.discard')}</button>
          </div>
        </Card>
      )}

      <div>
        <div style={{ fontSize: 12, fontWeight: 700, letterSpacing: 0.4, textTransform: 'uppercase', color: C.dim, margin: '0 2px 6px' }}>{t('procurement.quotes.history_title')}</div>
        {loadError ? <ErrorState error={loadError} onRetry={load} /> : !quotes ? <Spinner /> : quotes.length === 0 ? (
          <Muted>{t('procurement.quotes.history_empty')}</Muted>
        ) : (
          <div style={{ border: `1px solid ${C.border}`, borderRadius: 12, overflow: 'hidden', background: C.surface }}>
            {quotes.map((q, i) => (
              <div key={q.id} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '10px 14px', borderTop: i ? `1px solid ${C.border}` : 'none' }}>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: C.text }}>{q.supplier_name}{q.quote_ref ? ` · ${q.quote_ref}` : ''}</div>
                  <div style={{ fontSize: 12, color: C.muted }}>
                    {when(q.created_at)} · {t('procurement.quotes.lines_n', { n: q.n_lines })}
                    {q.n_unmatched > 0 && ` · ${t('procurement.quotes.unmatched_n', { n: q.n_unmatched })}`}
                    {q.valid_until && ` · ${q.valid_until < todayUtc
                      ? t('procurement.quotes.expired', { date: day(q.valid_until) })
                      : t('procurement.quotes.expires', { date: day(q.valid_until) })}`}
                    {q.source_filename && ` · ${q.source_filename}`}
                  </div>
                </div>
                {canWrite && (
                  <button type="button" aria-label={t('procurement.quotes.delete')} title={t('procurement.quotes.delete')}
                    onClick={() => void remove(q)} style={{ all: 'unset', cursor: 'pointer', color: C.dim, padding: 8 }}><Trash2 size={16} /></button>
                )}
              </div>
            ))}
          </div>
        )}
        {quotes && quotes.length >= HISTORY_CAP && (
          <Muted style={{ margin: '8px 2px 0' }}>{t('procurement.quotes.history_capped', { n: HISTORY_CAP })}</Muted>
        )}
      </div>
    </div>
  )
}
