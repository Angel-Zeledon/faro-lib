'use client'
// One supplier's purchasing-autopilot rule (backend/inventory/po_autopilot_service.py).
// Lives in the supplier's expanded row, next to its price breaks: it is a
// per-supplier purchasing setting. A viewer sees the rule, read only.
import { useEffect, useState } from 'react'
import { saveAutopilotRule } from '@/lib/api'
import type { AutopilotRule, Supplier } from '@/lib/types'
import { getUser } from '@/lib/auth'
import { useLanguage } from '@/contexts/LanguageContext'
import { useErrorDetail } from '@/components/ui/States'
import { Bot } from 'lucide-react'

const C = {
  border: 'var(--border)', text: 'var(--text)', dim: 'var(--dim)', muted: 'var(--muted)',
  indigo: 'var(--accent)', red: '#C0504D', green: '#2E8B62',
}

const inputS: React.CSSProperties = {
  background: 'var(--surface)', border: `1px solid ${C.border}`, borderRadius: 6,
  color: C.text, fontSize: 12, outline: 'none', padding: '6px 9px', width: 140,
  boxSizing: 'border-box',
}

export default function AutopilotRuleEditor({ supplier, rule, onSaved }: {
  supplier: Supplier
  /** The saved rule, null when this supplier has none yet, undefined when the
   *  rules could not be read (then nothing is editable). */
  rule: AutopilotRule | null | undefined
  onSaved?: (rule: AutopilotRule) => void
}) {
  const { t } = useLanguage()
  const role = getUser()?.role
  if (rule === undefined) {
    return (
      <p role="alert" style={{ marginTop: 14, fontSize: 12, color: C.red }}>{t('autopilot.err_loading')}</p>
    )
  }
  return <RuleForm supplier={supplier} rule={rule} onSaved={onSaved} role={role} />
}

function RuleForm({ supplier, rule, onSaved, role }: {
  supplier: Supplier
  rule: AutopilotRule | null
  onSaved?: (rule: AutopilotRule) => void
  role: string | undefined
}) {
  const { t } = useLanguage()
  const errorDetail = useErrorDetail()
  const readOnly = role === 'viewer'
  const isAdmin = role === 'admin'
  // A rule in approve mode is an administrator's decision; others only read it.
  const locked = readOnly || (rule?.mode === 'approve' && !isAdmin)

  const [enabled, setEnabled] = useState(rule?.enabled ?? false)
  const [mode, setMode] = useState(rule?.mode ?? 'draft')
  const [maxTotal, setMaxTotal] = useState(rule ? String(rule.max_order_total) : '')
  const [minReceptions, setMinReceptions] = useState(String(rule?.min_receptions ?? 3))
  const [budget, setBudget] = useState(rule?.require_within_budget ?? true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    setEnabled(rule?.enabled ?? false)
    setMode(rule?.mode ?? 'draft')
    setMaxTotal(rule ? String(rule.max_order_total) : '')
    setMinReceptions(String(rule?.min_receptions ?? 3))
    setBudget(rule?.require_within_budget ?? true)
  }, [rule])

  const maxNum = Number(maxTotal)
  const recNum = Number(minReceptions)
  const valid = maxTotal.trim() !== '' && Number.isFinite(maxNum) && maxNum > 0
    && Number.isInteger(recNum) && recNum >= 0 && recNum <= 100

  async function save() {
    if (!valid || locked) return
    setSaving(true); setError(null); setSaved(false)
    try {
      const out = await saveAutopilotRule(supplier.id, {
        enabled, mode, max_order_total: maxNum, min_receptions: recNum,
        require_within_budget: budget,
      })
      setSaved(true)
      onSaved?.(out)
    } catch (e) {
      setError(errorDetail(e) || t('autopilot.err_loading'))
    } finally {
      setSaving(false)
    }
  }

  const label: React.CSSProperties = { fontSize: 11.5, color: C.muted, display: 'block', marginBottom: 4 }
  return (
    <div style={{ marginTop: 14, paddingTop: 12, borderTop: `1px dashed ${C.border}` }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, fontWeight: 700, color: C.text, marginBottom: 8 }}>
        <Bot size={14} aria-hidden="true" /> {t('autopilot.rule_title')}
      </div>
      {readOnly && <p style={{ margin: '0 0 8px', fontSize: 11.5, color: C.dim }}>{t('autopilot.readonly')}</p>}
      <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5, color: C.text, marginBottom: 10 }}>
        <input type="checkbox" checked={enabled} disabled={locked}
               onChange={e => setEnabled(e.target.checked)} />
        {t('autopilot.rule_enabled')}
      </label>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px 18px', alignItems: 'flex-end' }}>
        <div>
          <span style={label}>{t('autopilot.rule_mode')}</span>
          <select value={mode} disabled={locked} aria-label={t('autopilot.rule_mode')}
                  onChange={e => setMode(e.target.value as 'draft' | 'approve')}
                  style={{ ...inputS, width: 280 }}>
            <option value="draft">{t('autopilot.mode_draft')}</option>
            <option value="approve" disabled={!isAdmin}>{t('autopilot.mode_approve')}</option>
          </select>
        </div>
        <div>
          <span style={label}>{t('autopilot.max_total')}</span>
          <input type="number" min={0} step="any" value={maxTotal} disabled={locked}
                 aria-label={t('autopilot.max_total')}
                 onChange={e => setMaxTotal(e.target.value)} style={inputS} />
        </div>
        <div>
          <span style={label}>{t('autopilot.min_receptions')}</span>
          <input type="number" min={0} max={100} step={1} value={minReceptions} disabled={locked}
                 aria-label={t('autopilot.min_receptions')}
                 onChange={e => setMinReceptions(e.target.value)} style={{ ...inputS, width: 90 }} />
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: C.text }}>
          <input type="checkbox" checked={budget} disabled={locked}
                 onChange={e => setBudget(e.target.checked)} />
          {t('autopilot.require_budget')}
        </label>
        {!locked && (
          <button type="button" onClick={save} disabled={!valid || saving}
                  style={{ padding: '6px 12px', borderRadius: 6, border: 'none', fontSize: 12, fontWeight: 600,
                           background: valid ? C.indigo : C.border, color: '#fff',
                           cursor: valid && !saving ? 'pointer' : 'not-allowed' }}>
            {saving ? t('autopilot.running') : t('autopilot.save')}
          </button>
        )}
      </div>
      <p style={{ margin: '8px 0 0', fontSize: 11.5, color: C.dim }}>{t('autopilot.fixed_checks')}</p>
      {!isAdmin && !readOnly && <p style={{ margin: '4px 0 0', fontSize: 11.5, color: C.dim }}>{t('autopilot.mode_approve_admin_only')}</p>}
      {rule?.mode === 'approve' && rule.approve_authority_name && (
        <p style={{ margin: '4px 0 0', fontSize: 11.5, color: C.muted }}>
          {t('autopilot.authority', { name: rule.approve_authority_name })}
        </p>
      )}
      {saved && <p role="status" style={{ margin: '6px 0 0', fontSize: 12, color: C.green }}>{t('autopilot.saved')}</p>}
      {error && <p role="alert" style={{ margin: '6px 0 0', fontSize: 12, color: C.red }}>{error}</p>}
    </div>
  )
}
