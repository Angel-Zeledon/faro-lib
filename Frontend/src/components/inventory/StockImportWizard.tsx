'use client'
/**
 * Stock importer with the same manners as the sales one (friction plan #1,
 * phase 4).
 *
 * The old flow demanded our exact headers, which no LatAm ERP produces — so it
 * went unused. Here the file is checked in the browser first (separator,
 * comma decimals, garbage cells — `validateStockCsv`), then the backend
 * previews it and says which column it read as what, and the user corrects
 * that mapping before anything is written. Excel goes straight to the preview,
 * since only the server can read it.
 */
import { Fragment, useRef, useState } from 'react'
import { AlertTriangle, Check, FileSpreadsheet, Upload } from 'lucide-react'

import UploadGuide from '@/components/upload/UploadGuide'
import Button from '@/components/ui/Button'
import { useSetupCopy } from '@/i18n/useSetupCopy'
import { importStockFile, previewStockImport } from '@/lib/api'
import { isApiError } from '@/lib/api'
import { validateStockCsv, type StockCsvCheckResult } from '@/lib/csvCheck'
import type {
  StockImportMapping, StockImportPreview, StockImportResult,
} from '@/lib/stockSetupTypes'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import SyncOwnedNotice from '@/components/inventory/SyncOwnedNotice'
import { getUser } from '@/lib/auth'

const RED   = '#C0504D'
const AMBER = '#B7791F'
const GREEN = '#2E8B62'

const EXCEL_RE = /\.(xlsx|xlsm|xls)$/i

/**
 * `defaultWarehouse`: where rows that name no warehouse go. /inventario passes
 * the warehouse tab that is open; without it the backend resolves the default.
 */
export default function StockImportWizard({ onImported, defaultWarehouse }: {
  onImported?: () => void
  defaultWarehouse?: string
}) {
  const c = useSetupCopy()
  // Phone: 44px controls, 16px selects (no iOS zoom), the preview as cards.
  const narrow = useIsNarrow()
  const fileInput = useRef<HTMLInputElement>(null)

  const [file, setFile]         = useState<File | null>(null)
  const [localCheck, setLocal]  = useState<StockCsvCheckResult | null>(null)
  const [preview, setPreview]   = useState<StockImportPreview | null>(null)
  const [mapping, setMapping]   = useState<StockImportMapping>({})
  const [busy, setBusy]         = useState(false)
  const [result, setResult]     = useState<StockImportResult | null>(null)
  const [errorKey, setErrorKey] = useState<string | null>(null)
  const [errorParams, setErrorParams] = useState<Record<string, string | number>>({})
  // The two questions the file cannot answer about itself. `thousandsDot`
  // starts undefined ON PURPOSE: unanswered is a state, and the import is
  // refused while the file is ambiguous and it stays that way (11.2).
  const [thousandsDot, setThousandsDot] = useState<boolean | undefined>(undefined)
  const [onlyFillMissing, setOnlyFill] = useState(false)
  // Per-load choices; the preview names each default and the rows it touches.
  const [absentSkus, setAbsentSkus] = useState<'keep' | 'zero'>('keep')
  const [duplicateRows, setDuplicateRows] = useState<'last' | 'sum'>('last')

  function reset() {
    setLocal(null); setPreview(null); setMapping({}); setResult(null)
    setErrorKey(null); setErrorParams({})
    setThousandsDot(undefined); setOnlyFill(false)
    setAbsentSkus('keep'); setDuplicateRows('last')
  }

  async function pick(f: File | null) {
    if (!f) return
    reset()
    setFile(f)
    setBusy(true)
    try {
      if (!EXCEL_RE.test(f.name)) {
        // Browser-side check first: it names the row and the column before the
        // file leaves the machine, which is the whole value of doing it here.
        setLocal(validateStockCsv(await f.text()))
      }
      const pv = await previewStockImport(f, undefined, { silent: true }, defaultWarehouse)
      setPreview(pv)
      setMapping(pv.mapping)
    } catch (e) {
      setErrorKey(isApiError(e) && e.code ? `errors.${e.code}` : 'errors.inventory_import_unreadable_file')
      setErrorParams(isApiError(e) ? (e.params as Record<string, string | number>) : {})
    } finally {
      setBusy(false)
    }
  }

  async function repreview(next: StockImportMapping) {
    if (!file) return
    setMapping(next)
    setBusy(true)
    try {
      const pv = await previewStockImport(file, next, { silent: true }, defaultWarehouse)
      setPreview(pv)
    } catch (e) {
      setErrorKey(isApiError(e) && e.code ? `errors.${e.code}` : 'errors.inventory_import_bad_mapping')
      setErrorParams(isApiError(e) ? (e.params as Record<string, string | number>) : {})
    } finally {
      setBusy(false)
    }
  }

  async function commit() {
    if (!file) return
    setBusy(true); setErrorKey(null)
    try {
      const res = await importStockFile(file, mapping, { silent: true },
                                        { thousandsDot, onlyFillMissing, warehouse: defaultWarehouse, absentSkus, duplicateRows })
      setResult(res)
      onImported?.()
    } catch (e) {
      setErrorKey(isApiError(e) && e.code ? `errors.${e.code}` : 'errors.inventory_import_no_valid_rows')
      setErrorParams(isApiError(e) ? (e.params as Record<string, string | number>) : {})
    } finally {
      setBusy(false)
    }
  }

  const missingSku = preview ? preview.missing_required.includes('sku') : false
  // Present only while the file is genuinely ambiguous AND nobody has answered.
  const numberQuestion = preview?.number_format?.ambiguous ? preview.number_format : null

  // Importing writes stock (analyst or above): a viewer is not offered an
  // importer whose only outcome would be a refusal. Same rule as
  // BulkImportButton.
  const role = getUser()?.role
  if (role !== 'admin' && role !== 'analyst') return null

  return (
    <section style={{
      border: '1px solid var(--border)', borderRadius: 12,
      background: 'var(--surface)', padding: narrow ? '16px 14px' : '18px 20px',
    }}>
      <h2 style={{ fontSize: 15, fontWeight: 700, color: 'var(--text)', margin: 0 }}>
        {c('setupStock.import.title')}
      </h2>
      <p style={{ fontSize: 12.5, color: 'var(--dim)', margin: '6px 0 12px', lineHeight: 1.5 }}>
        {c('setupStock.import.subtitle')}
      </p>

      <UploadGuide kind="stock" defaultOpen={false} />

      <input
        ref={fileInput} type="file" accept=".csv,.txt,.xlsx,.xlsm,.xls"
        style={{ display: 'none' }}
        onChange={e => void pick(e.target.files?.[0] ?? null)}
      />
      <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
        <Button variant="primary" icon={<Upload size={14} />} loading={busy && !preview}
                onClick={() => fileInput.current?.click()}>
          {file ? c('setupStock.import.change') : c('setupStock.import.pick')}
        </Button>
        {file && (
          <span style={{ fontSize: 12.5, color: 'var(--text)', display: 'inline-flex', gap: 6, minWidth: 0, overflowWrap: 'anywhere' }}>
            <FileSpreadsheet size={14} color="var(--dim)" />
            {c('setupStock.import.rows_found', {
              count: preview?.total_rows ?? localCheck?.rowCount ?? 0, name: file.name,
            })}
          </span>
        )}
      </div>

      {errorKey && (
        <div style={{ marginTop: 12, color: RED, fontSize: 12.5, display: 'flex', gap: 7 }}>
          <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>{c(errorKey, errorParams)}</span>
        </div>
      )}

      {/* Browser-side findings: named rows and columns, before uploading. */}
      {localCheck && localCheck.groups.length > 0 && (
        <div style={{
          marginTop: 12, border: `1px solid ${AMBER}44`, borderLeft: `3px solid ${AMBER}`,
          borderRadius: 8, padding: '10px 12px',
        }}>
          {localCheck.groups.map(g => (
            <div key={g.kind} style={{ marginBottom: 8 }}>
              <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--text)' }}>
                {c(g.titleKey)} ({g.count})
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--dim)', margin: '2px 0 4px' }}>
                {c(g.hintKey)}
              </div>
              {g.samples.map(s => (
                <div key={`${s.kind}-${s.row}`} style={{ fontSize: 11.5, color: 'var(--dim)' }}>
                  {c(s.key, s.params)}
                </div>
              ))}
              {g.hidden > 0 && (
                <div style={{ fontSize: 11.5, color: 'var(--dim)' }}>
                  {c('csvStock.and_more', { count: g.hidden })}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {preview && !result && (
        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 13, fontWeight: 600, color: 'var(--text)' }}>
            {c('setupStock.import.mapping_title')}
          </div>
          <div style={{ fontSize: 11.5, color: 'var(--dim)', margin: '3px 0 10px' }}>
            {c('setupStock.import.mapping_hint')}
          </div>

          <div style={{
            display: 'grid', gap: 8,
            gridTemplateColumns: 'repeat(auto-fill, minmax(min(230px, 100%), 1fr))',
          }}>
            {preview.fields.map(field => (
              <label key={field} style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                <span style={{
                  fontSize: 11.5,
                  color: field === 'sku' && missingSku ? RED : 'var(--dim)',
                  fontWeight: field === 'sku' ? 700 : 500,
                }}>
                  {c(`setupStock.import.field.${field}`)}
                </span>
                <select
                  value={mapping[field] ?? ''}
                  onChange={e => {
                    const next = { ...mapping }
                    if (e.target.value) next[field] = e.target.value
                    else delete next[field]
                    void repreview(next)
                  }}
                  style={{
                    padding: '5px 8px', fontSize: 12, borderRadius: 6,
                    border: `1px solid ${field === 'sku' && missingSku ? RED : 'var(--border)'}`,
                    background: 'var(--surface-2)', color: 'var(--text)',
                    ...(narrow ? { fontSize: 16, minHeight: 44, borderRadius: 10, width: '100%', minWidth: 0 } : {}),
                  }}
                >
                  <option value="">{c('setupStock.import.ignore')}</option>
                  {preview.columns.map(col => (
                    <option key={col} value={col}>{col}</option>
                  ))}
                </select>
              </label>
            ))}
          </div>

          {missingSku && (
            <div style={{ marginTop: 10, color: RED, fontSize: 12.5 }}>
              {c('setupStock.import.missing_sku')}
            </div>
          )}

          <div style={{ marginTop: 12, fontSize: 12.5, color: 'var(--text)' }}>
            {c('setupStock.import.ready', { count: preview.importable_rows })}
            {preview.rejected_rows > 0 && (
              <span style={{ color: AMBER }}>
                {' · '}{c('setupStock.import.rejected', { count: preview.rejected_rows })}
              </span>
            )}
            {preview.skipped_no_sku > 0 && (
              <span style={{ color: 'var(--dim)' }}>
                {' · '}{c('setupStock.import.skipped_no_sku', { count: preview.skipped_no_sku })}
              </span>
            )}
          </div>

          {/* Rows that set a value a live inventory sync owns: imported all the
              same, and replaced at that sync's next run. Said before importing. */}
          {(preview.synced_overwrites ?? []).length > 0 && (
            <div style={{ marginTop: 10, display: 'flex', flexDirection: 'column', gap: 6 }}>
              {preview.synced_overwrites!.map(o => (
                <SyncOwnedNotice key={o.profile_id} rows={o.rows} fields={o.fields} compact
                  profile={{ id: o.profile_id, name: o.name, freshness: o.freshness, push: o.push,
                             next_sync_at: o.next_sync_at, fields: o.fields }} />
              ))}
            </div>
          )}

          {preview.issues.map(issue => (
            <div key={`${issue.code}-${issue.column}`}
                 style={{ marginTop: 6, fontSize: 12, color: AMBER }}>
              {c(`setupStock.import.issue.${issue.code}`, {
                count: issue.count,
                // Name the column the USER sees in their file, not our
                // canonical field: "Existencia", not "current_stock".
                column: (issue.column && mapping[issue.column]) || issue.column || '',
              })}
              {issue.samples.slice(0, 3).map(s => (
                <div key={`${s.row}`} style={{ color: 'var(--dim)', fontSize: 11.5 }}>
                  {c('setupStock.import.issue.sample', {
                    row: s.row, sku: s.sku, value: String(s.value ?? ''),
                  })}
                </div>
              ))}
            </div>
          ))}

          {/* THE QUESTION. The file writes numbers like 1.250 and nothing in it
              says whether that is 1250 or 1.25. StockAI used to pick 1.25 in
              silence: no row errors, "1,200 products imported", and the whole
              catalogue in PEDIR_YA with every quantity divided by a thousand
              (stability 11.2). Asked in the file's own numbers, because
              nobody should need to know what a thousands separator is. */}
          {numberQuestion && (
            <div style={{
              marginTop: 12, padding: '10px 12px', borderRadius: 8,
              border: `1px solid ${thousandsDot === undefined ? AMBER : 'var(--border)'}`,
              background: 'var(--surface-2)',
            }}>
              <div style={{ fontSize: 12.5, color: 'var(--text)', fontWeight: 600 }}>
                {c('setupStock.import.number_question', {
                  sample: numberQuestion.samples[0] ?? '',
                })}
              </div>
              <div style={{ display: 'flex', gap: 8, marginTop: 8, flexWrap: 'wrap' }}>
                {([true, false] as const).map(isThousands => (
                  <button
                    key={String(isThousands)}
                    onClick={() => setThousandsDot(isThousands)}
                    style={{
                      all: 'unset', cursor: 'pointer', padding: '6px 10px',
                      borderRadius: 6, fontSize: 12.5,
                      border: `1px solid ${thousandsDot === isThousands ? 'var(--accent)' : 'var(--border)'}`,
                      color: thousandsDot === isThousands ? 'var(--accent)' : 'var(--text)',
                      fontWeight: thousandsDot === isThousands ? 700 : 400,
                      ...(narrow ? { minHeight: 44, minWidth: 88, boxSizing: 'border-box', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 15, borderRadius: 10 } : {}),
                    }}
                  >
                    {String(isThousands
                      ? numberQuestion.as_thousands ?? ''
                      : numberQuestion.as_decimal ?? '')}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* What we would write, in the file's own rows. `sample_rows` came
              back from the preview all along and nothing rendered it, so there
              was nowhere to catch a 1.25 before committing. */}
          {preview.sample_rows.length > 0 && narrow && (
            <div style={{ marginTop: 12 }}>
              <div style={{ fontSize: 12.5, color: 'var(--dim)', marginBottom: 6 }}>
                {c('setupStock.import.preview_title')}
              </div>
              <ol style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: 6 }}>
                {preview.sample_rows.slice(0, 5).map((row, idx) => (
                  <li key={idx} style={{ padding: '8px 10px', borderRadius: 10, background: 'var(--surface-2)', border: '1px solid var(--border)',
                                         display: 'grid', gridTemplateColumns: 'auto minmax(0, 1fr)', gap: '2px 10px', fontSize: 12.5 }}>
                    {Object.keys(preview.sample_rows[0]).map(k => (
                      <Fragment key={k}>
                        <span style={{ color: 'var(--dim)' }}>{c(`setupStock.import.field.${k}`)}</span>
                        <span style={{ color: 'var(--text)', overflowWrap: 'anywhere' }}>{String(row[k] ?? '')}</span>
                      </Fragment>
                    ))}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {preview.sample_rows.length > 0 && !narrow && (
            <div style={{ marginTop: 12, overflowX: 'auto' }}>
              <div style={{ fontSize: 12, color: 'var(--dim)', marginBottom: 4 }}>
                {c('setupStock.import.preview_title')}
              </div>
              <table style={{ borderCollapse: 'collapse', fontSize: 11.5 }}>
                <thead>
                  <tr>
                    {Object.keys(preview.sample_rows[0]).map(k => (
                      <th key={k} style={{
                        textAlign: 'left', padding: '4px 10px 4px 0',
                        color: 'var(--dim)', fontWeight: 600, whiteSpace: 'nowrap',
                      }}>
                        {c(`setupStock.import.field.${k}`)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {preview.sample_rows.slice(0, 5).map((row, idx) => (
                    <tr key={idx}>
                      {Object.keys(preview.sample_rows[0]).map(k => (
                        <td key={k} style={{
                          padding: '3px 10px 3px 0', color: 'var(--text)',
                          whiteSpace: 'nowrap',
                        }}>
                          {String(row[k] ?? '')}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* Does this re-import overwrite what the buyer fixed by hand?
              `only_fill_missing` and `_fields_to_fill` existed precisely so "a
              lead time corrected by hand in March is not silently reverted by
              April's ERP export" — and the only caller passing True was a test
              (stability 11.9). */}
          <label style={{
            marginTop: 12, display: 'flex', alignItems: 'flex-start', gap: 8,
            fontSize: 12.5, color: 'var(--text)', cursor: 'pointer',
            ...(narrow ? { fontSize: 14, gap: 12, minHeight: 44 } : {}),
          }}>
            <input
              type="checkbox" checked={onlyFillMissing}
              onChange={e => setOnlyFill(e.target.checked)}
              style={{ marginTop: 2, ...(narrow ? { width: 22, height: 22, flexShrink: 0 } : {}) }}
            />
            <span>
              {c('setupStock.import.only_fill_missing')}
              <span style={{ display: 'block', color: 'var(--dim)', fontSize: 11.5 }}>
                {c('setupStock.import.only_fill_missing_hint')}
              </span>
            </span>
          </label>

          {preview.import_options && (
            <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 10 }}>
              {([
                { key: 'absent', title: 'absent_title', value: absentSkus, set: (v: string) => setAbsentSkus(v as 'keep' | 'zero'),
                  opts: [['keep', 'absent_keep'], ['zero', 'absent_zero']], rows: 'absent_rows',
                  affected: preview.import_options.absent_skus.affected_rows },
                { key: 'dup', title: 'dup_title', value: duplicateRows, set: (v: string) => setDuplicateRows(v as 'last' | 'sum'),
                  opts: [['last', 'dup_last'], ['sum', 'dup_sum']], rows: 'dup_rows',
                  affected: preview.import_options.duplicate_rows.affected_rows },
              ]).map(g => (
                <fieldset key={g.key} style={{ border: 'none', padding: 0, margin: 0, fontSize: 12.5, color: 'var(--text)' }}>
                  <legend style={{ fontWeight: 600, padding: 0, marginBottom: 4 }}>{c(`setupStock.import.${g.title}`)}</legend>
                  {g.opts.map(([val, label]) => (
                    <label key={val} style={{ display: 'flex', alignItems: 'flex-start', gap: 8, cursor: 'pointer', minHeight: narrow ? 44 : undefined }}>
                      <input type="radio" name={`stock-import-${g.key}`} checked={g.value === val}
                             onChange={() => g.set(val)} style={{ marginTop: 2 }} />
                      <span>{c(`setupStock.import.${label}`)}</span>
                    </label>
                  ))}
                  {g.key === 'absent' && absentSkus === 'zero' && (preview.import_options?.absent_skus.skipped_synced ?? 0) > 0 && (
                    <span style={{ display: 'block', color: AMBER, fontSize: 11.5 }}>
                      {c('setupStock.import.absent_synced', { count: preview.import_options?.absent_skus.skipped_synced ?? 0 })}
                    </span>
                  )}
                  {g.key === 'absent' && absentSkus === 'zero' && onlyFillMissing && (
                    <span style={{ display: 'block', color: AMBER, fontSize: 11.5 }}>
                      {c('setupStock.import.absent_only_fill')}
                    </span>
                  )}
                  <span style={{ display: 'block', color: 'var(--dim)', fontSize: 11.5 }}>
                    {c(`setupStock.import.${g.rows}_${g.affected === 1 ? 'one' : 'many'}`, { count: g.affected })}
                  </span>
                </fieldset>
              ))}
            </div>
          )}

          <Button
            variant="primary" style={{ marginTop: 14, ...(narrow ? { width: '100%' } : {}) }} loading={busy}
            disabled={missingSku || preview.importable_rows === 0
                      || (numberQuestion != null && thousandsDot === undefined)}
            onClick={() => void commit()}
          >
            {busy
              ? c('setupStock.import.importing')
              : c('setupStock.import.confirm', { count: preview.importable_rows })}
          </Button>
        </div>
      )}

      {result && (
        <div style={{ marginTop: 14, fontSize: 13, color: GREEN, display: 'flex', gap: 7 }}>
          <Check size={15} style={{ flexShrink: 0, marginTop: 1 }} />
          <span>
            {result.error_count
              ? c('setupStock.import.done_with_errors', {
                  count: result.imported, failed: result.error_count,
                })
              // "0 imported" after a clean file is a confusing way to say "there
              // was nothing left to fill". With the fill-only box ticked that is
              // the NORMAL outcome of a re-import that changes nothing, and the
              // screen has to say which of the two it was.
              : result.only_fill_missing && result.imported === 0
                ? c('setupStock.import.done_nothing_to_fill')
                : c('setupStock.import.done', { count: result.imported })}
            {(result.absent_zeroed ?? 0) > 0 && (
              <span style={{ display: 'block', marginTop: 4 }}>
                {c('setupStock.import.absent_zeroed_done', { count: result.absent_zeroed ?? 0 })}
              </span>
            )}
            {((result.absent_skipped_synced ?? 0) + (result.absent_skipped_only_fill ?? 0)) > 0 && (
              <span style={{ display: 'block', color: AMBER, marginTop: 4 }}>
                {c('setupStock.import.absent_skipped_done',
                   { count: (result.absent_skipped_synced ?? 0) + (result.absent_skipped_only_fill ?? 0) })}
              </span>
            )}
            {/* Rows that parsed cleanly and still did not reach the database.
                `imported` did shrink, so the number was never a lie — but "83
                products imported" after a clean 120-row preview was the only
                signal, and it named neither the rows nor a reason (11.34). */}
            {(result.stock_missing_rows ?? 0) > 0 && (
              <span style={{ display: 'block', color: AMBER, marginTop: 4 }}>
                {c('setupStock.import.issue.inventory_import_row_stock_missing', { count: result.stock_missing_rows ?? 0 })}
                {(result.errors ?? [])
                  .filter(e => e.code === 'inventory_import_row_stock_missing')
                  .slice(0, 5)
                  .map(e => (
                    <span key={`${e.sku}:${String(e.params?.warehouse ?? '')}`} style={{
                      display: 'block', color: 'var(--dim)', fontSize: 11.5,
                    }}>
                      {e.sku}
                    </span>
                  ))}
              </span>
            )}
            {(result.write_failed_rows ?? 0) > 0 && (
              <span style={{ display: 'block', color: AMBER, marginTop: 4 }}>
                {c('setupStock.import.write_failed', { count: result.write_failed_rows ?? 0 })}
                {(result.errors ?? [])
                  .filter(e => e.code === 'inventory_import_row_write_failed')
                  .slice(0, 5)
                  .map(e => (
                    <span key={e.sku} style={{
                      display: 'block', color: 'var(--dim)', fontSize: 11.5,
                    }}>
                      {e.sku}
                      {e.params?.warehouse ? ` · ${String(e.params.warehouse)}` : ''}
                    </span>
                  ))}
              </span>
            )}
          </span>
        </div>
      )}
    </section>
  )
}
