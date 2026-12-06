'use client'
// Bring production runs in: a file, or a saved query of the company's own SQL
// data sources; then say which column is which. Same idea as the sales wizard,
// smaller: the columns that are not mapped and are numeric become parameters.
import { useEffect, useRef, useState } from 'react'
import { useLanguage } from '@/contexts/LanguageContext'
import { InlineError } from '@/components/ui/States'
import Card from '@/components/ui/Card'
import {
  listDataSources, qualityImportDataset, qualityImportFile, qualityMaterializeSource, qualityPreviewFile,
  type QualityDataset, type QualityMapping, type QualityPreview,
} from '@/lib/api'
import type { DataSource } from '@/lib/types'

const FIELDS: { key: Exclude<keyof QualityMapping, 'parameters'>; required?: boolean }[] = [
  { key: 'timestamp', required: true }, { key: 'line' }, { key: 'product' }, { key: 'lot' },
  { key: 'qty_in' }, { key: 'qty_scrap' }, { key: 'qty_out' }, { key: 'waste_pct' },
]
const field = { padding: '6px 8px', borderRadius: 8, border: '1px solid var(--border)', background: 'var(--surface)', color: 'var(--text)', fontSize: 13, minWidth: 0 } as const

export default function ImportWizard({ onImported, onCancel }: {
  onImported: (d: QualityDataset) => void; onCancel: () => void
}) {
  const { t } = useLanguage()
  const [mode, setMode] = useState<'file' | 'sql'>('file')
  const [file, setFile] = useState<File | null>(null)
  const [sources, setSources] = useState<DataSource[]>([])
  const [sourceId, setSourceId] = useState('')
  const [sql, setSql] = useState('')
  const [preview, setPreview] = useState<QualityPreview | null>(null)
  const [mapping, setMapping] = useState<QualityMapping | null>(null)
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    if (mode !== 'sql' || sources.length) return
    listDataSources(0, 100).then(r => setSources(r.items.filter(s => s.source_type === 'sql'))).catch(setError)
  }, [mode, sources.length])

  // Only the latest read may fill the mapping: picking file A and then file B
  // let A's slower preview land last, so B was imported with A's columns.
  const readSeq = useRef(0)
  const accept = (p: QualityPreview, suggestedName: string) => {
    setPreview(p); setMapping(p.suggested_mapping); setName(n => n || suggestedName)
  }
  const reset = () => { readSeq.current += 1; setPreview(null); setMapping(null); setError(null); setBusy(false) }

  const readFile = async (f: File | null) => {
    setFile(f); reset()
    if (!f) return
    const seq = readSeq.current
    setBusy(true)
    try {
      const p = await qualityPreviewFile(f)
      if (seq === readSeq.current) accept(p, f.name.replace(/\.[^.]+$/, ''))
    } catch (e) { if (seq === readSeq.current) setError(e) } finally { if (seq === readSeq.current) setBusy(false) }
  }
  const readSource = async () => {
    reset()
    const seq = readSeq.current
    setBusy(true)
    try {
      const src = sources.find(s => s.id === sourceId)
      // This becomes the stored name of a dataset the company sees in its data
      // sources: in the reader's language, not a hardcoded "(quality)".
      const p = await qualityMaterializeSource(sourceId, {
        sql: sql.trim() || undefined, name: t('quality.materialized_name', { name: src?.name ?? '' }),
      })
      if (seq === readSeq.current) accept(p, src?.name ?? '')
    } catch (e) { if (seq === readSeq.current) setError(e) } finally { if (seq === readSeq.current) setBusy(false) }
  }
  const pickSource = (id: string) => {
    setSourceId(id); reset()
    setSql(sources.find(s => s.id === id)?.saved_query ?? '')
  }

  const setField = (k: keyof QualityMapping, v: string) =>
    setMapping(m => {
      if (!m) return m
      const next = { ...m, [k]: v || null } as QualityMapping
      // A column that becomes one of the named fields stops being a parameter.
      next.parameters = (m.parameters ?? []).filter(p => p !== v)
      return next
    })
  const toggleParam = (c: string) =>
    setMapping(m => m && ({ ...m, parameters: m.parameters?.includes(c) ? m.parameters.filter(x => x !== c) : [...(m.parameters ?? []), c] }))

  const mapped = new Set(mapping ? FIELDS.map(f => mapping[f.key]).filter(Boolean) as string[] : [])
  const scrapOk = !!mapping && (mapping.waste_pct || (mapping.qty_in && (mapping.qty_scrap || mapping.qty_out)))
  const ready = !!mapping && !!mapping.timestamp && scrapOk && name.trim().length > 0

  const submit = async () => {
    if (!mapping || !preview) return
    setBusy(true); setError(null)
    try {
      const d = mode === 'file' && file
        ? await qualityImportFile(file, name.trim(), mapping)
        : await qualityImportDataset(preview.dataset_id as string, name.trim(), mapping)
      onImported(d)
    } catch (e) { setError(e) } finally { setBusy(false) }
  }

  return (
    <Card data-tour="quality.import">
      <h2 style={{ margin: '0 0 6px', fontSize: 16 }}>{t('quality.import_title')}</h2>
      <p style={{ margin: '0 0 12px', fontSize: 13, color: 'var(--muted)' }}>{t('quality.import_desc')}</p>

      <div role="tablist" style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
        {(['file', 'sql'] as const).map(m => (
          <button key={m} type="button" role="tab" aria-selected={mode === m} className="btn"
            onClick={() => { setMode(m); reset() }}
            style={mode === m ? { borderColor: 'var(--accent)', fontWeight: 600 } : undefined}>
            {t(`quality.import_${m}`)}
          </button>
        ))}
      </div>

      {mode === 'file' ? (
        <input type="file" accept=".csv,.xlsx,.xls" aria-label={t('quality.import_file')}
          onChange={e => readFile(e.target.files?.[0] ?? null)} />
      ) : sources.length === 0 ? (
        <p style={{ fontSize: 13, color: 'var(--muted)' }}>{t('quality.import_no_sql')}</p>
      ) : (
        <div style={{ display: 'grid', gap: 8, maxWidth: 640 }}>
          <select value={sourceId} onChange={e => pickSource(e.target.value)} style={field} aria-label={t('quality.import_source')}>
            <option value="">{t('quality.import_pick_source')}</option>
            {sources.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          {sourceId && (
            <>
              <textarea value={sql} onChange={e => setSql(e.target.value)} rows={4} spellCheck={false}
                aria-label={t('quality.import_sql')} style={{ ...field, fontFamily: 'monospace' }} />
              <div><button type="button" className="btn" onClick={readSource} disabled={busy || !sql.trim()}>{t('quality.import_read')}</button></div>
            </>
          )}
        </div>
      )}

      {busy && !mapping && <p style={{ fontSize: 13, color: 'var(--muted)' }}>{t('quality.import_reading')}</p>}

      {preview && mapping && (
        <div style={{ marginTop: 16, display: 'grid', gap: 14 }}>
          <div data-tour="quality.mapping">
            <h3 style={{ margin: '0 0 4px', fontSize: 14 }}>{t('quality.map_title')}</h3>
            <p style={{ margin: '0 0 10px', fontSize: 12.5, color: 'var(--muted)' }}>{t('quality.map_desc')}</p>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))', gap: 10 }}>
              {FIELDS.map(f => (
                <label key={f.key} style={{ display: 'grid', gap: 3, fontSize: 12.5 }}>
                  <span>{t(`quality.field_${f.key}`)}{f.required ? ' *' : ''}</span>
                  <select value={mapping[f.key] ?? ''} onChange={e => setField(f.key, e.target.value)} style={field}>
                    <option value="">{t('quality.map_none')}</option>
                    {preview.columns.map(c => <option key={c} value={c}>{c}</option>)}
                  </select>
                </label>
              ))}
            </div>
            {!scrapOk && <p role="alert" style={{ fontSize: 12.5, color: '#B7791F' }}>{t('quality.map_need_scrap')}</p>}
          </div>

          <div data-tour="quality.params">
            <h3 style={{ margin: '0 0 4px', fontSize: 14 }}>{t('quality.params_title')}</h3>
            <p style={{ margin: '0 0 8px', fontSize: 12.5, color: 'var(--muted)' }}>{t('quality.params_desc')}</p>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {preview.columns.filter(c => !mapped.has(c) && (!preview.numeric_columns || preview.numeric_columns.includes(c))).map(c => (
                <label key={c} style={{ display: 'flex', gap: 5, alignItems: 'center', fontSize: 13, padding: '3px 8px', border: '1px solid var(--border)', borderRadius: 14 }}>
                  <input type="checkbox" checked={mapping.parameters?.includes(c) ?? false} onChange={() => toggleParam(c)} />{c}
                </label>
              ))}
            </div>
            <p style={{ margin: '8px 0 0', fontSize: 12.5, color: 'var(--muted)' }}>{t('quality.params_count', { n: mapping.parameters?.length ?? 0 })}</p>
          </div>

          <label style={{ display: 'grid', gap: 3, fontSize: 12.5, maxWidth: 360 }}>
            <span>{t('quality.import_name')}</span>
            <input value={name} onChange={e => setName(e.target.value)} maxLength={200} style={field} />
          </label>
        </div>
      )}

      {error != null && <InlineError error={error} onDismiss={() => setError(null)} />}
      <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
        <button type="button" className="btn" onClick={submit} disabled={!ready || busy}
          style={{ background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }}>{t('quality.import_go')}</button>
        <button type="button" className="btn" onClick={onCancel}>{t('quality.cancel')}</button>
      </div>
    </Card>
  )
}
