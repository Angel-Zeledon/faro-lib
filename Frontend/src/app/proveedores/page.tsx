'use client'
import { Suspense, useState, useEffect, useCallback, useRef } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import {
  listSuppliersPage, createSupplier, updateSupplier, deleteSupplier, reactivateSupplier, ApiError,
  listAutopilotRules,
} from '@/lib/api'
import type { AutopilotRule, Supplier, SupplierLeadTimeAlert } from '@/lib/types'
import { useAttention } from '@/hooks/useAttention'
import AttentionChip from '@/components/layout/AttentionChip'
import Spinner from '@/components/ui/Spinner'
import Pagination from '@/components/table/Pagination'
import { EmptyState, ErrorState, InlineError, LoadingState, SkeletonTable, useErrorDetail } from '@/components/ui/States'
import { UserFacingError } from '@/lib/userFacingError'
import { useLanguage } from '@/contexts/LanguageContext'
import { DEFAULT_LEAD_TIME_CV, DEFAULT_LEAD_TIME_DAYS } from '@/lib/inventoryDefaults'
import { formatMoney } from '@/lib/currency'
import { useConfirm } from '@/components/ui/ConfirmDialog'
import Card from '@/components/ui/Card'
import Input, { Field, Select, Textarea } from '@/components/ui/Input'
import PhoneInput from '@/components/ui/PhoneInput'
import Table, { Th, Td } from '@/components/ui/Table'
import Tooltip from '@/components/ui/Tooltip'
import PriceBreakManager from '@/components/suppliers/PriceBreakManager'
import AutopilotPanel from '@/components/suppliers/AutopilotPanel'
import AutopilotRuleEditor from '@/components/suppliers/AutopilotRuleEditor'
import BulkImportButton from '@/components/inventory/BulkImportButton'
import ClearDataControl from '@/components/inventory/ClearDataControl'
import { useIsNarrow } from '@/hooks/useIsNarrow'
import { BottomSheet, MobileList, MobileCard } from '@/components/mobile'
import StickyActionBar from '@/components/mobile/StickyActionBar'
import { getUser } from '@/lib/auth'
import { readNumber } from '@/lib/numberInput'
import {
  Truck, Plus, Edit2, Trash2, Save, Info, ChevronDown, ChevronRight, BarChart3, Tag,
  Mail, Phone, MessageCircle, Search, X, RotateCcw,
} from 'lucide-react'

// Suppliers are read one server page at a time; the search runs on the server
// too, so the list never has to hold every supplier.
const SUPPLIERS_PAGE_SIZE = 50

// ── Palette ───────────────────────────────────────────────────────────────────
const C = {
  surface: 'var(--surface)', card: 'var(--surface-2)', border: 'var(--border)',
  text: 'var(--text)', muted: 'var(--muted)', dim: 'var(--dim)',
  green: '#2E8B62', amber: '#B7791F', red: '#C0504D', indigo: 'var(--accent)',
}

// ── Lead-time learning ────────────────────────────────────────────────────────
// `service.resolve_lead_time` replaces the configured lead time with the one
// learned from this supplier's real receptions — but only past
// MIN_LEAD_TIME_OBSERVATIONS of them, a bar a new tenant never clears. So the
// planner quietly used our own assumption and no screen admitted the mechanism
// existed. `GET /inventory/suppliers` now ships the counters (observations
// recorded, observations needed, learned average) so this row can state where
// the learning stands. The threshold comes from the payload, never from a
// literal here: a number that can disagree with the planner is worse than none.
interface SupplierLearning {
  lead_time_observations?:        number
  lead_time_observations_needed?: number
  lead_time_learned_days?:        number | null
  lead_time_learned_unusable?:    boolean
  lead_time_p80_days?:            number | null
  lead_time_p95_days?:            number | null
}
type SupplierWithLearning = Supplier & SupplierLearning

/** `t` returns the key itself when the catalog has no entry for it. Rendering
 *  "suppliers.learning_none" at the buyer is worse than plain English — the
 *  guard `lib/explanationCopy.ts` already uses. */
function tOr(
  t: (key: string, params?: Record<string, unknown>) => string,
  key: string, fallback: string, params?: Record<string, unknown>,
): string {
  const text = t(key, params)
  return text === key ? fallback : text
}

function LeadTimeLearning({ supplier }: { supplier: SupplierWithLearning }) {
  const { t } = useLanguage()
  const needed = supplier.lead_time_observations_needed
  // Older backend: say nothing rather than invent a threshold.
  if (needed == null) return null

  const seen = supplier.lead_time_observations ?? 0
  const learned = supplier.lead_time_learned_days

  if (seen >= needed && learned != null) {
    const p80 = supplier.lead_time_p80_days
    const p95 = supplier.lead_time_p95_days
    return (
      <span style={{ color: C.green }}>
        {tOr(t, 'suppliers.learning_active',
          `Learned from ${seen} deliveries: ${learned} days on average — that is the number we plan with.`,
          { n: seen, days: learned })}
        {p80 != null && p95 != null && (
          <span style={{ color: C.dim }}>
            {' '}
            {tOr(t, 'suppliers.learning_percentiles',
              `8 in 10 arrive within ${p80} days, 19 in 20 within ${p95}.`,
              { p80, p95 })}
          </span>
        )}
      </span>
    )
  }
  // Enough deliveries recorded, none of them usable — every one arrived the
  // same day it was ordered, so they say nothing about how long this supplier
  // takes. Saying "N more and we adjust" here would promise what cannot happen.
  if (supplier.lead_time_learned_unusable) {
    return (
      <span style={{ color: C.dim }}>
        {tOr(t, 'suppliers.learning_unusable',
          `Recorded ${seen} deliveries, but each arrived the same day it was ordered, so they say nothing about this supplier's lead time. Still using the ${supplier.lead_time_days} days you configured.`,
          { n: seen, days: supplier.lead_time_days })}
      </span>
    )
  }
  if (seen === 0) {
    return (
      <span style={{ color: C.dim }}>
        {tOr(t, 'suppliers.learning_none',
          `No deliveries from this supplier recorded yet. Once you receive ${needed} orders, we adjust the lead time on our own.`,
          { needed })}
      </span>
    )
  }
  return (
    <span style={{ color: C.dim }}>
      {tOr(t, 'suppliers.learning_partial',
        `${seen} of ${needed} deliveries recorded. ${needed - seen} more and we adjust the lead time on our own.`,
        { n: seen, needed, missing: needed - seen })}
    </span>
  )
}

// Labels inside the supplier form sit below a panel heading, so they read one
// step quieter than the Field default.
const FORM_LABEL_STYLE: React.CSSProperties = { fontSize: 11, color: 'var(--dim)' }

const PAYMENT_TERMS = ['Contado', '15 días', '30 días', '60 días', '90 días', 'Otro']

// ── Empty form state ──────────────────────────────────────────────────────────
interface SupplierForm {
  name:           string
  email:          string
  phone:          string
  whatsapp:       string
  lead_time_days: string
  lead_time_std:  string
  review_period_days: string
  over_delivery_tolerance_pct: string
  payment_terms:  string
  erp_code:       string
  notes:          string
  // What the constrained purchase plan respects. Empty = none.
  min_order_value:      string
  min_order_units:      string
  shipment_capacity_m3: string
  shipment_capacity_kg: string
  shipment_cost:        string
}

const numText = (n: number | null | undefined) => (n ? String(n) : '')
/** A typed number, or 0 ("no such rule") for an empty or unreadable box. */
const planNumber = (text: string) => {
  const v = parseFloat(text)
  return Number.isFinite(v) && v > 0 ? v : 0
}

/**
 * A new supplier starts with NO lead time.
 *
 * It used to open pre-filled with the system default, and the form sends what
 * it holds — so `_stamp_lead_time_provenance` recorded SOURCE_USER for every
 * supplier created here, and the scorecard printed **DECLARADO 15d** for a
 * supplier who declared nothing. Three backend call sites gate on
 * `lead_time_set_by` precisely to keep StockAI's own assumption from being
 * reported as the supplier's promise; a pre-filled field defeated all three
 * (stability 11.32).
 *
 * Empty is not missing information: the planner falls back to the same default
 * it always did. What changes is that the product no longer claims somebody
 * chose it.
 */
function blankForm(name = ''): SupplierForm {
  return { name, email: '', phone: '', whatsapp: '', lead_time_days: '', lead_time_std: '', review_period_days: '', over_delivery_tolerance_pct: '', payment_terms: '', erp_code: '', notes: '',
    min_order_value: '', min_order_units: '', shipment_capacity_m3: '', shipment_capacity_kg: '', shipment_cost: '' }
}

function supplierToForm(s: Supplier): SupplierForm {
  return {
    name:           s.name,
    email:          s.email ?? '',
    phone:          s.phone ?? '',
    whatsapp:       s.whatsapp ?? '',
    // Only a lead time somebody declared: the column always holds a number, and
    // an assumed 15 sent back by this form became the supplier's own promise.
    lead_time_days: s.lead_time_set_by ? String(s.lead_time_days) : '',
    // Empty when nobody declared it: the old pre-fill "3" became every new
    // supplier's declared spread (supply-chain audit 2026-12-13).
    lead_time_std:  s.lead_time_std != null ? String(s.lead_time_std) : '',
    review_period_days: s.review_period_days ? String(s.review_period_days) : '',
    // Empty when nobody declared it: receptions then allow 0 %, labelled as
    // StockAI's default rather than the supplier's agreement.
    over_delivery_tolerance_pct: s.over_delivery_tolerance_pct != null ? String(s.over_delivery_tolerance_pct) : '',
    payment_terms:  s.payment_terms ?? '',
    erp_code:       s.erp_code ?? '',
    notes:          s.notes ?? '',
    min_order_value:      numText(s.min_order_value),
    min_order_units:      numText(s.min_order_units),
    shipment_capacity_m3: numText(s.shipment_capacity_m3),
    shipment_capacity_kg: numText(s.shipment_capacity_kg),
    shipment_cost:        numText(s.shipment_cost),
  }
}

// ── Form panel ────────────────────────────────────────────────────────────────
function SupplierFormPanel({
  initial,
  prefillName,
  onSave,
  onCancel,
  saving,
}: {
  initial?: Supplier
  prefillName?: string
  onSave: (form: SupplierForm) => void
  onCancel: () => void
  saving: boolean
}) {
  const { t } = useLanguage()
  // Phone: the same form in a bottom sheet, one field per row, the save
  // pinned under it.
  const narrow = useIsNarrow()
  const pair: React.CSSProperties = { display: 'grid', gridTemplateColumns: narrow ? '1fr' : '1fr 1fr', gap: 12 }
  const [form, setForm] = useState<SupplierForm>(initial ? supplierToForm(initial) : blankForm(prefillName))
  const set = (k: keyof SupplierForm) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm(f => ({ ...f, [k]: e.target.value }))

  const canSave = form.name.trim().length > 0

  const title = initial ? t('suppliers.form_edit_title') : t('suppliers.form_new_title')
  const submit = (
    <button
      onClick={() => canSave && onSave(form)}
      disabled={!canSave || saving}
      className={narrow ? 'mobile-btn mobile-btn-primary' : undefined}
      style={narrow ? undefined : {
        all: 'unset', cursor: canSave && !saving ? 'pointer' : 'default',
        display: 'flex', alignItems: 'center', gap: 6,
        padding: '7px 16px', borderRadius: 7, fontSize: 13, fontWeight: 600,
        background: C.indigo, color: '#fff', opacity: canSave && !saving ? 1 : 0.5,
      }}
    >
      {saving ? <Spinner size={12} /> : <Save size={narrow ? 16 : 12} aria-hidden="true" />}
      {initial ? t('suppliers.form_submit_update') : t('suppliers.form_submit_create')}
    </button>
  )
  const fields = (
    <>

      {/* Name */}
      <Field label={`${t('suppliers.form_name_label')} *`} labelStyle={FORM_LABEL_STYLE}>
        <Input name="supplier_name" aria-label={t('suppliers.form_name_label')} placeholder={t('suppliers.form_name_placeholder')} value={form.name} onChange={set('name')} autoFocus />
      </Field>

      {/* Email + Phone */}
      <div style={pair}>
        <Field label={t('suppliers.form_email_label')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_email" inputMode="email" autoComplete="email" aria-label={t('suppliers.form_email_label')} type="email" placeholder={t('suppliers.form_email_placeholder')} value={form.email} onChange={set('email')} />
        </Field>
        <Field label={t('suppliers.form_phone_label')} labelStyle={FORM_LABEL_STYLE}>
          <PhoneInput name="supplier_phone" aria-label={t('suppliers.form_phone_label')} value={form.phone} onChange={v => setForm(f => ({ ...f, phone: v }))} />
        </Field>
      </div>

      {/* WhatsApp + Payment Terms */}
      <div style={pair}>
        <Field label={t('suppliers.form_whatsapp_label')} labelStyle={FORM_LABEL_STYLE}>
          <PhoneInput name="supplier_whatsapp" aria-label={t('suppliers.form_whatsapp_label')} value={form.whatsapp} onChange={v => setForm(f => ({ ...f, whatsapp: v }))} />
        </Field>
        <Field label={t('suppliers.form_payment_terms_label')} labelStyle={FORM_LABEL_STYLE}>
          {/* The chevron is drawn here rather than via `chevron`, because it has
              to sit inside the relative wrapper this layout already uses. */}
          <div style={{ position: 'relative' }}>
            <Select style={{ paddingRight: 28, appearance: 'none' }} name="supplier_payment_terms" value={form.payment_terms} onChange={set('payment_terms')} aria-label={t('suppliers.form_payment_terms_label')}>
              <option value="">{t('suppliers.form_select_placeholder')}</option>
              {PAYMENT_TERMS.map(term => <option key={term} value={term}>{term}</option>)}
            </Select>
            <ChevronDown size={11} style={{ position: 'absolute', right: 9, top: '50%', transform: 'translateY(-50%)', pointerEvents: 'none', color: C.dim }} aria-hidden="true" />
          </div>
        </Field>
      </div>

      {/* The vendor number the company's ERP uses; it goes in the purchase-order files. */}
      <div style={pair}>
        <Field label={t('suppliers.erp_code')} hint={t('suppliers.erp_code_hint')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_erp_code" aria-label={t('suppliers.erp_code')} maxLength={64} value={form.erp_code} onChange={set('erp_code')} />
        </Field>
      </div>

      {/* Lead time + Variability */}
      <div style={pair}>
        {/* The hint below this field states the precedence explicitly (the lesson
            from the event multipliers): this value governs every SKU of the
            supplier that has no lead time of its own — a distributor has 12
            suppliers, not 2.000 lead times — and a SKU set by hand keeps its own. */}
        <Field
          label={
            <Tooltip text={t('suppliers.form_lead_time_tip')}>
              <span>{t('suppliers.form_lead_time_label')}</span>
              <Info size={9} color={C.dim} style={{ opacity: 0.5 }} aria-hidden="true" />
            </Tooltip>
          }
          labelStyle={FORM_LABEL_STYLE}
          hint={t('suppliers.lead_time_applies_to_catalog')}
          hintStyle={{ fontSize: 10, lineHeight: 1.5 }}
        >
          {/* Placeholder, not a value: it shows what StockAI will assume while
              leaving the field empty, so nothing is recorded as declared. */}
          <Input name="supplier_lead_time_days" type="number" inputMode="numeric" min={1} max={365}
                 value={form.lead_time_days} onChange={set('lead_time_days')}
                 placeholder={t('suppliers.form_lead_time_placeholder', { days: DEFAULT_LEAD_TIME_DAYS })}
                 aria-label={t('suppliers.form_lead_time_label')} />
        </Field>
        <Field
          label={
            <Tooltip text={t('suppliers.form_variability_tip')}>
              <span>{t('suppliers.form_variability_label')}</span>
              <Info size={9} color={C.dim} style={{ opacity: 0.5 }} aria-hidden="true" />
            </Tooltip>
          }
          labelStyle={FORM_LABEL_STYLE}
        >
          <Input name="supplier_lead_time_std" type="number" min={0} max={60} step="any" value={form.lead_time_std} onChange={set('lead_time_std')}
                 placeholder={t('suppliers.form_variability_placeholder', { pct: Math.round(DEFAULT_LEAD_TIME_CV * 100) })}
                 aria-label={t('suppliers.form_variability_label')} />
        </Field>

        {/* How often this buyer orders from this supplier. The order has to
            cover until the NEXT one arrives, not just until this one does, so
            a weekly cadence on a 10-day lead time is 17 days of protection.
            Empty is 0 — no declared cadence, and the arithmetic stays as it
            was for every tenant that never fills this in. */}
        <Field
          label={
            <Tooltip text={t('suppliers.form_review_period_tip')}>
              <span>{t('suppliers.form_review_period_label')}</span>
              <Info size={9} color={C.dim} style={{ opacity: 0.5 }} aria-hidden="true" />
            </Tooltip>
          }
          labelStyle={FORM_LABEL_STYLE}
        >
          <Input name="supplier_review_period_days" type="number" min={0} max={365}
                 placeholder={t('suppliers.form_review_period_placeholder')}
                 value={form.review_period_days} onChange={set('review_period_days')}
                 aria-label={t('suppliers.form_review_period_label')} />
        </Field>

        {/* How much more than ordered a reception may book for this supplier.
            Empty = not declared: receptions refuse any excess, exactly as
            before, and the refusal says the 0 % is StockAI's default. */}
        <Field
          label={
            <Tooltip text={t('suppliers.form_over_delivery_tip')}>
              <span>{t('suppliers.form_over_delivery_label')}</span>
              <Info size={9} color={C.dim} style={{ opacity: 0.5 }} aria-hidden="true" />
            </Tooltip>
          }
          labelStyle={FORM_LABEL_STYLE}
        >
          <Input name="supplier_over_delivery_tolerance_pct" type="number" min={0} max={100} step="any"
                 placeholder={t('suppliers.form_over_delivery_placeholder')}
                 value={form.over_delivery_tolerance_pct} onChange={set('over_delivery_tolerance_pct')}
                 aria-label={t('suppliers.form_over_delivery_label')} />
        </Field>
      </div>

      {/* Minimum order and shipping: what the constrained purchase plan fits
          the order to. Empty means the supplier has no such rule. */}
      <div style={{ fontSize: 12, fontWeight: 600, color: C.muted, marginTop: 4 }}>
        {t('suppliers.form_plan_section')}
      </div>
      <div style={{ fontSize: 11, color: C.dim, marginTop: -6, lineHeight: 1.5 }}>{t('suppliers.form_plan_section_hint')}</div>
      <div style={pair}>
        <Field label={t('suppliers.form_min_order_value_label')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_min_order_value" type="number" inputMode="decimal" min={0}
                 value={form.min_order_value} onChange={set('min_order_value')}
                 aria-label={t('suppliers.form_min_order_value_label')} />
        </Field>
        <Field label={t('suppliers.form_min_order_units_label')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_min_order_units" type="number" inputMode="decimal" min={0}
                 value={form.min_order_units} onChange={set('min_order_units')}
                 aria-label={t('suppliers.form_min_order_units_label')} />
        </Field>
      </div>
      <div style={pair}>
        <Field label={t('suppliers.form_capacity_m3_label')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_shipment_capacity_m3" type="number" inputMode="decimal" min={0}
                 value={form.shipment_capacity_m3} onChange={set('shipment_capacity_m3')}
                 aria-label={t('suppliers.form_capacity_m3_label')} />
        </Field>
        <Field label={t('suppliers.form_capacity_kg_label')} labelStyle={FORM_LABEL_STYLE}>
          <Input name="supplier_shipment_capacity_kg" type="number" inputMode="decimal" min={0}
                 value={form.shipment_capacity_kg} onChange={set('shipment_capacity_kg')}
                 aria-label={t('suppliers.form_capacity_kg_label')} />
        </Field>
      </div>
      <div style={pair}>
        <Field
          label={
            <Tooltip text={t('suppliers.form_shipment_cost_tip')}>
              <span>{t('suppliers.form_shipment_cost_label')}</span>
              <Info size={9} color={C.dim} style={{ opacity: 0.5 }} aria-hidden="true" />
            </Tooltip>
          }
          labelStyle={FORM_LABEL_STYLE}
        >
          <Input name="supplier_shipment_cost" type="number" inputMode="decimal" min={0}
                 value={form.shipment_cost} onChange={set('shipment_cost')}
                 aria-label={t('suppliers.form_shipment_cost_label')} />
        </Field>
      </div>

      {/* Notes */}
      <Field label={t('suppliers.form_notes_label')} labelStyle={FORM_LABEL_STYLE}>
        <Textarea
          style={{ minHeight: 64 }}
          name="supplier_notes"
          placeholder={t('suppliers.form_notes_placeholder')}
          value={form.notes}
          onChange={set('notes')}
          aria-label={t('suppliers.form_notes_label')}
        />
      </Field>

    </>
  )

  if (narrow) return (
    <BottomSheet open onClose={onCancel} title={title} maxHeight="92dvh"
      footer={(
        <div style={{ display: 'flex', gap: 8, width: '100%' }}>
          <button type="button" className="mobile-btn mobile-btn-secondary" onClick={onCancel} style={{ flex: '0 0 auto' }}>{t('common.cancel')}</button>
          {submit}
        </div>
      )}>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>{fields}</div>
    </BottomSheet>
  )

  return (
    <Card tone="inset" padding="20px 24px" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div style={{ fontSize: 14, fontWeight: 700, color: C.text }}>
        {title}
      </div>
      {fields}

      {/* Actions */}
      <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end' }}>
        <button
          onClick={onCancel}
          style={{ all: 'unset', cursor: 'pointer', padding: '7px 14px', borderRadius: 7, border: `1px solid ${C.border}`, color: C.dim, fontSize: 13 }}
        >
          {t('common.cancel')}
        </button>
        {submit}
      </div>
    </Card>
  )
}

// ── Row chips ─────────────────────────────────────────────────────────────────
// What is worth knowing about a supplier lives on the supplier's own row, as a
// calm chip — not as a banner above the list. The same facts feed the bell and
// the navigation count (hooks/useAttention).
// A viewer reads suppliers but the server refuses every change for that role;
// the add / edit / delete buttons are not offered instead of ending in a refusal.
const canEditSuppliers = () => getUser()?.role !== 'viewer'

function SupplierChips({ missingContact, slow, onEdit }: {
  missingContact: boolean
  slow?: SupplierLeadTimeAlert
  /** Absent where the chip sits inside another button (phone card). */
  onEdit?: () => void
}) {
  const { t } = useLanguage()
  if (!missingContact && !slow) return null
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 4, minWidth: 0 }}>
      {missingContact && (
        <AttentionChip onClick={onEdit}>{t('attention.chip_missing_contact')}</AttentionChip>
      )}
      {slow && (
        <AttentionChip dot={!missingContact}>
          {t('attention.chip_slow_supplier', {
            n: Math.round(slow.lead_time_recent), usual: Math.round(slow.lead_time_historical),
          })}
        </AttentionChip>
      )}
    </div>
  )
}

// ── Phone: supplier detail sheet ──────────────────────────────────────────────
function SupplierSheet({ supplier, onClose, onEdit, onDelete, missingContact, slow, autopilotRule, onAutopilotSaved }: {
  supplier: SupplierWithLearning | null
  autopilotRule: AutopilotRule | null | undefined
  onAutopilotSaved: (rule: AutopilotRule) => void
  missingContact: boolean
  slow?: SupplierLeadTimeAlert
  onClose: () => void
  onEdit: (s: Supplier) => void
  onDelete: (id: string) => void
}) {
  const { t } = useLanguage()
  const s = supplier
  const linkS: React.CSSProperties = {
    display: 'flex', alignItems: 'center', gap: 10, minHeight: 44, color: C.indigo,
    textDecoration: 'none', fontSize: 15, overflowWrap: 'anywhere',
  }
  const factLabel: React.CSSProperties = { fontSize: 12, color: C.dim }
  const factValue: React.CSSProperties = { fontSize: 15, fontWeight: 600, color: C.text, marginTop: 2 }
  return (
    <BottomSheet open={!!s} onClose={onClose} title={s?.name ?? ''} maxHeight="92dvh"
      footer={s && canEditSuppliers() ? (
        <div style={{ display: 'flex', gap: 8, width: '100%' }}>
          <button type="button" className="mobile-btn mobile-btn-secondary" onClick={() => onDelete(s.id)}
                  aria-label={`${t('suppliers.row_delete')}: ${s.name}`}
                  style={{ flex: '0 0 auto', color: 'var(--signal-order-now-fg)' }}>
            <Trash2 size={16} aria-hidden="true" />
          </button>
          <button type="button" className="mobile-btn mobile-btn-primary" data-voice-opens onClick={() => onEdit(s)}>
            <Edit2 size={16} aria-hidden="true" /> {t('suppliers.row_edit')}
          </button>
        </div>
      ) : undefined}>
      {s && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <SupplierChips missingContact={missingContact} slow={slow} onEdit={() => onEdit(s)} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '14px 12px' }}>
            <div><div style={factLabel}>{t('suppliers.table_lead_time')}</div><div style={{ ...factValue, color: C.indigo }}>{s.lead_time_days}d</div></div>
            <div><div style={factLabel}>{t('suppliers.table_variability')}</div><div style={factValue}>{s.lead_time_std != null ? `±${s.lead_time_std}d` : '—'}</div></div>
            <div><div style={factLabel}>{t('suppliers.table_payment_terms')}</div><div style={factValue}>{s.payment_terms || '—'}</div></div>
            <div><div style={factLabel}>{t('suppliers.form_review_period_label')}</div><div style={factValue}>{s.review_period_days ? `${s.review_period_days}d` : '—'}</div></div>
            <div><div style={factLabel}>{t('suppliers.form_over_delivery_label')}</div><div style={factValue}>{s.over_delivery_tolerance_pct != null
              ? `${s.over_delivery_tolerance_pct}%`
              : t('suppliers.over_delivery_default', { pct: 0 })}</div></div>
            <div><div style={factLabel}>{t('suppliers.form_min_order_value_label')}</div><div style={factValue}>{s.min_order_value ? formatMoney(s.min_order_value) : '—'}</div></div>
            <div><div style={factLabel}>{t('suppliers.form_capacity_m3_label')}</div><div style={factValue}>{s.shipment_capacity_m3 ? `${s.shipment_capacity_m3} m³` : '—'}</div></div>
          </div>
          <div style={{ fontSize: 13.5, lineHeight: 1.5, padding: '10px 12px', borderRadius: 10, background: C.card, border: `1px solid ${C.border}` }}>
            <LeadTimeLearning supplier={s} />
          </div>
          {(s.email || s.phone || s.whatsapp) && (
            <div>
              <div style={factLabel}>{t('suppliers.table_contact_column')}</div>
              {s.email && <a href={`mailto:${s.email}`} style={linkS}><Mail size={16} aria-hidden="true" />{s.email}</a>}
              {s.phone && <a href={`tel:${s.phone.replace(/\s+/g, '')}`} style={linkS}><Phone size={16} aria-hidden="true" />{s.phone}</a>}
              {s.whatsapp && <a href={`https://wa.me/${s.whatsapp.replace(/[^0-9]/g, '')}`} target="_blank" rel="noopener noreferrer" style={linkS}><MessageCircle size={16} aria-hidden="true" />{s.whatsapp}</a>}
            </div>
          )}
          {s.notes && <p style={{ margin: 0, fontSize: 13.5, color: C.muted, lineHeight: 1.5 }}>{s.notes}</p>}
          <PriceBreakManager supplier={s} />
          <AutopilotRuleEditor supplier={s} rule={autopilotRule} onSaved={onAutopilotSaved} />
        </div>
      )}
    </BottomSheet>
  )
}

// ── Supplier row ──────────────────────────────────────────────────────────────
function SupplierRow({
  supplier,
  onEdit,
  onDelete,
  expanded,
  onToggleExpand,
  first,
  missingContact,
  slow,
  highlighted,
  autopilotRule,
  onAutopilotSaved,
}: {
  autopilotRule: AutopilotRule | null | undefined
  onAutopilotSaved: (rule: AutopilotRule) => void
  missingContact: boolean
  slow?: SupplierLeadTimeAlert
  /** The row a deep link (?focus=) pointed at: tinted for a moment. */
  highlighted: boolean
  supplier: SupplierWithLearning
  onEdit: (s: Supplier) => void
  onDelete: (id: string) => void
  expanded: boolean
  onToggleExpand: (id: string) => void
  /** Carries the tour anchors, so each resolves to exactly one cell. */
  first?: boolean
}) {
  const { t } = useLanguage()
  return (
    <>
      <tr
        id={`supplier-row-${supplier.id}`}
        data-voice-scope={supplier.name}
        style={{
          borderBottom: expanded ? 'none' : `1px solid ${C.border}`,
          background: highlighted ? 'color-mix(in srgb, var(--accent) 9%, transparent)' : 'transparent',
          transition: 'background 0.6s ease',
        }}
        onMouseEnter={e => (e.currentTarget.style.background = 'color-mix(in srgb, var(--accent) 3%, transparent)')}
        onMouseLeave={e => (e.currentTarget.style.background = highlighted ? 'color-mix(in srgb, var(--accent) 9%, transparent)' : 'transparent')}
      >
        {/* The row divider lives on the <tr> here, because an expanded row has
            to suppress it — hence `divider={false}` on every cell. */}
        <Td size="lg" divider={false} style={{ fontSize: 13, fontWeight: 600, color: C.text }}>
          {supplier.name}
          <SupplierChips missingContact={missingContact} slow={slow} onEdit={() => onEdit(supplier)} />
        </Td>
        <Td size="lg" divider={false} mono data-tour={first ? 'sup.leadtime' : undefined} style={{ color: C.indigo, fontWeight: 700 }}>
          {supplier.lead_time_days}d
        </Td>
        <Td size="lg" divider={false} style={{ color: C.dim }}>
          {supplier.lead_time_std != null ? `±${supplier.lead_time_std}d` : '—'}
        </Td>
        {/* What the lead-time learning is waiting for. A default nobody chose
            stops being silent the moment the screen says when it will stop
            being a default. */}
        <Td size="lg" divider={false} data-tour={first ? 'sup.learning' : undefined} style={{ fontSize: 11, lineHeight: 1.5, minWidth: 150 }}>
          <LeadTimeLearning supplier={supplier} />
        </Td>
        <Td size="lg" divider={false} style={{ color: C.muted }}>
          {supplier.payment_terms || <span style={{ color: C.dim }}>—</span>}
        </Td>
        {/* One contact column: the email on top, phone / WhatsApp under it, so
            the actions column stays inside the card at laptop widths. */}
        <Td size="lg" divider={false} data-tour={first ? 'sup.contact' : undefined} style={{ color: C.muted }}>
          {supplier.email
            ? <a href={`mailto:${supplier.email}`} style={{ color: C.indigo, textDecoration: 'none', whiteSpace: 'nowrap' }}>{supplier.email}</a>
            : null}
          {(supplier.phone || supplier.whatsapp) && (
            <div style={{ fontSize: 11, color: C.dim, marginTop: supplier.email ? 2 : 0, whiteSpace: 'nowrap' }}>
              {supplier.phone || ''}{supplier.phone && supplier.whatsapp ? ' / ' : ''}{supplier.whatsapp || ''}
            </div>
          )}
          {!supplier.email && !supplier.phone && !supplier.whatsapp && <span style={{ color: C.dim }}>—</span>}
        </Td>
        <Td size="lg" divider={false}>
          <div style={{ display: 'flex', gap: 4 }}>
            <button
              onClick={() => onToggleExpand(supplier.id)}
              data-tour={first ? 'sup.pricebreaks' : undefined}
              title={t('suppliers.pb_toggle')}
              aria-label={`${t('suppliers.pb_toggle')}: ${supplier.name}`}
              aria-expanded={expanded}
              style={{ all: 'unset', cursor: 'pointer', padding: 5, borderRadius: 5, color: expanded ? C.indigo : C.dim, display: 'flex', alignItems: 'center', gap: 2 }}
              onMouseEnter={e => (e.currentTarget.style.color = C.indigo)}
              onMouseLeave={e => (e.currentTarget.style.color = expanded ? C.indigo : C.dim)}
            >
              {expanded ? <ChevronDown size={12} aria-hidden="true" /> : <ChevronRight size={12} aria-hidden="true" />}
              <Tag size={13} aria-hidden="true" />
            </button>
            {canEditSuppliers() && (<>
            <button
              data-voice-opens
              onClick={() => onEdit(supplier)}
              title={t('suppliers.row_edit')}
              aria-label={`${t('suppliers.row_edit')}: ${supplier.name}`}
              style={{ all: 'unset', cursor: 'pointer', padding: 5, borderRadius: 5, color: C.dim, display: 'flex' }}
              onMouseEnter={e => (e.currentTarget.style.color = C.indigo)}
              onMouseLeave={e => (e.currentTarget.style.color = C.dim)}
            >
              <Edit2 size={13} aria-hidden="true" />
            </button>
            <button
              onClick={() => onDelete(supplier.id)}
              title={t('suppliers.row_delete')}
              aria-label={`${t('suppliers.row_delete')}: ${supplier.name}`}
              style={{ all: 'unset', cursor: 'pointer', padding: 5, borderRadius: 5, color: C.dim, display: 'flex' }}
              onMouseEnter={e => (e.currentTarget.style.color = C.red)}
              onMouseLeave={e => (e.currentTarget.style.color = C.dim)}
            >
              <Trash2 size={13} aria-hidden="true" />
            </button>
            </>)}
          </div>
        </Td>
      </tr>
      {expanded && (
        <tr style={{ borderBottom: `1px solid ${C.border}` }}>
          <td colSpan={7} style={{ padding: '0 16px 14px' }}>
            <PriceBreakManager supplier={supplier} />
            <AutopilotRuleEditor supplier={supplier} rule={autopilotRule} onSaved={onAutopilotSaved} />
          </td>
        </tr>
      )}
    </>
  )
}

// ── Main page ─────────────────────────────────────────────────────────────────
function SuppliersPageInner() {
  const searchParams = useSearchParams()
  // One-click path from /hoy's "missing contact info" banner: ?focus=<name>
  // opens that supplier's edit form directly, or pre-fills a new one if it
  // doesn't exist yet under that name.
  const focusName = searchParams.get('focus')
  const [prefillName, setPrefillName] = useState<string | undefined>(undefined)
  const focusHandled = useRef(false)
  // The supplier a deep link pointed at, until its row has been scrolled to.
  const [focusRow, setFocusRow] = useState<{ id: string; name: string } | null>(null)
  const [highlightId, setHighlightId] = useState<string | null>(null)

  // What is worth knowing about a supplier, as chips on its row.
  const { contactHealth, leadTimeAlerts, reload: reloadAttention } = useAttention()
  const missingContactNames = new Set(
    contactHealth.filter(r => r.reason === 'no_contact').map(r => r.supplier.toLowerCase()))
  const slowByName = new Map(leadTimeAlerts.map(a => [a.supplier.toLowerCase(), a]))

  const { t } = useLanguage()
  const confirm = useConfirm()
  // Phone: cards + a detail sheet instead of the 8-column table, and the add
  // action pinned above the tab bar.
  const narrow = useIsNarrow()
  const [detailId, setDetailId] = useState<string | null>(null)
  // Typed with the learning counters the list endpoint now ships alongside each
  // supplier; they are optional so an older backend simply renders no state.
  const [suppliers, setSuppliers] = useState<SupplierWithLearning[]>([])
  // `total` counts every supplier matching the search, not the rows loaded.
  const [total,     setTotal]     = useState(0)
  // A "deactivate all" waiting to be undone: the list is empty because the
  // suppliers were switched off, not because there never were any.
  const [clearPending, setClearPending] = useState(false)
  const [search,    setSearch]    = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  useEffect(() => {
    const h = setTimeout(() => setDebouncedSearch(search), search ? 300 : 0)
    return () => clearTimeout(h)
  }, [search])
  // The page number belongs to the search it was chosen in: a new search is
  // page 1 without a request for a page that no longer exists.
  const [pageState, setPageState] = useState({ key: '', page: 1 })
  const page = pageState.key === debouncedSearch ? pageState.page : 1
  const setPage = useCallback((p: number) => setPageState({ key: debouncedSearch, page: p }), [debouncedSearch])
  const [loading,   setLoading]   = useState(true)
  // The raw error is kept (not a flattened string) so ErrorState/InlineError
  // can classify it by kind. `loadError` is the one that blanks the screen;
  // `actionError` is a save/delete failure over an already-rendered list.
  const [loadError,   setLoadError]   = useState<unknown>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  // Set when a create was refused because a DEACTIVATED supplier holds the
  // name. That row is hidden from every list, so the error was the only place
  // it appeared — and it named the answer ("existe pero está dado de baja")
  // without offering the verb. The 409 carries its id; this offers it back.
  const [deactivatedMatch, setDeactivatedMatch] = useState<{ id: string; name: string } | null>(null)
  // The banner used to print `e.message`, which for an AppError is the ENGLISH
  // fallback the backend ships for clients that have no catalogue. This screen
  // has one. The global toast was already rendering `errors.<code>` in the
  // user's language, so the same failure read Spanish in the corner and English
  // in the panel — and the panel is the one attached to the form you are
  // looking at. `useErrorDetail` is the shared resolver both now use.
  const errorDetail = useErrorDetail()
  const [saving,    setSaving]    = useState(false)
  const [showForm,  setShowForm]  = useState(false)
  const [editing,   setEditing]   = useState<Supplier | null>(null)
  const [expandedId, setExpandedId] = useState<string | null>(null)

  // `silent: true` — the failure is rendered inline as a full ErrorState, so the
  // interceptor's toast would duplicate it.
  const load = useCallback(async () => {
    setLoading(true); setLoadError(null)
    try {
      const res = await listSuppliersPage(
        { limit: SUPPLIERS_PAGE_SIZE, offset: (page - 1) * SUPPLIERS_PAGE_SIZE, q: debouncedSearch },
        { silent: true })
      setSuppliers(res.items as SupplierWithLearning[])
      setTotal(res.total)
    }
    catch (e: unknown) { setLoadError(e) }
    finally { setLoading(false) }
  }, [page, debouncedSearch])

  useEffect(() => { load() }, [load])

  // Purchasing autopilot: one rule per supplier, edited in the expanded row;
  // a save refreshes the panel's preview below the table.
  const [autopilotRules, setAutopilotRules] = useState<AutopilotRule[]>([])
  const [autopilotVersion, setAutopilotVersion] = useState(0)
  // A failed read must not look like "no rule yet": the editor would then
  // offer an empty form whose save overwrites the rule nobody could see.
  const [autopilotUnavailable, setAutopilotUnavailable] = useState(false)
  useEffect(() => {
    listAutopilotRules()
      .then(r => { setAutopilotRules(r.items); setAutopilotUnavailable(false) })
      .catch(() => setAutopilotUnavailable(true))
  }, [autopilotVersion])
  const ruleFor = (id: string) => autopilotRules.find(r => r.supplier_id === id) ?? null
  const onAutopilotSaved = useCallback(() => setAutopilotVersion(v => v + 1), [])

  const pageCount = Math.max(1, Math.ceil(total / SUPPLIERS_PAGE_SIZE))
  // A page that no longer exists (the last row of it was deleted) pulls back in.
  useEffect(() => { if (!loading && page > pageCount) setPage(pageCount) }, [loading, page, pageCount, setPage])

  // The deep link names a supplier that may sit on any page, so it is looked up
  // by name on the server instead of searched for in the loaded rows.
  useEffect(() => {
    if (!focusName || focusHandled.current) return
    focusHandled.current = true
    void (async () => {
      let match: Supplier | undefined
      try {
        const res = await listSuppliersPage({ q: focusName, limit: 200 }, { silent: true })
        match = res.items.find(s => s.name.toLowerCase() === focusName.toLowerCase())
      } catch { /* the list's own load reports the failure */ }
      if (match) {
        // Calm landing: narrow the list to that supplier, scroll to its row and
        // tint it for a moment. The edit form opens from the row's own chip.
        setFocusRow({ id: match.id, name: match.name })
        setSearch(match.name)
      } else {
        // No ficha yet under that name: a pre-filled new-supplier form.
        setPrefillName(focusName)
        setEditing(null)
        setShowForm(true)
      }
    })()
  }, [focusName])

  // Scroll to the focused row once the list shows it, then let the tint fade.
  useEffect(() => {
    if (!focusRow || loading) return
    if (debouncedSearch.toLowerCase() !== focusRow.name.toLowerCase()) return
    if (!suppliers.some(s => s.id === focusRow.id)) return
    const reduce = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    document.getElementById(`supplier-row-${focusRow.id}`)
      ?.scrollIntoView({ block: 'center', behavior: reduce ? 'auto' : 'smooth' })
    setHighlightId(focusRow.id)
    setFocusRow(null)
  }, [focusRow, loading, debouncedSearch, suppliers])
  useEffect(() => {
    if (!highlightId) return
    const h = setTimeout(() => setHighlightId(null), 3500)
    return () => clearTimeout(h)
  }, [highlightId])

  async function handleSave(form: SupplierForm) {
    setSaving(true); setActionError(null); setDeactivatedMatch(null)
    const payload = {
      name:           form.name.trim(),
      email:          form.email.trim() || null,
      phone:          form.phone.trim() || null,
      whatsapp:       form.whatsapp.trim() || null,
      // Omitted when the field is empty: sending a number is what makes the
      // backend stamp it as the supplier's own declaration (11.32).
      // The three day counts go as TYPED: parseInt sent 12.5 as 12 (math audit
      // O11). The server takes whole days only and refuses a fraction with a
      // translated "must be a whole number", instead of saving another value.
      lead_time_days: form.lead_time_days.trim() === ''
        ? null : (readNumber(form.lead_time_days) ?? DEFAULT_LEAD_TIME_DAYS),
      // Empty = not declared (null), and the cushion uses StockAI's labelled
      // assumption. It used to fall back to 3, the old column default, which
      // filed a spread nobody chose as the supplier's own (supply-chain audit
      // 2026-12-13). A typed 0 stays 0; decimals go as typed.
      lead_time_std:  form.lead_time_std.trim() === '' ? null : readNumber(form.lead_time_std),
      // 0 means "no declared cadence" and reproduces the old arithmetic
      // exactly, so an empty box must send 0 rather than nothing.
      review_period_days: readNumber(form.review_period_days) ?? 0,
      // Empty = not declared (null): the reception uses 0 %, labelled default.
      over_delivery_tolerance_pct: form.over_delivery_tolerance_pct.trim() === ''
        ? null : readNumber(form.over_delivery_tolerance_pct),
      payment_terms:  form.payment_terms || null,
      // An empty box clears the code (the server stores it as none).
      erp_code:       form.erp_code.trim(),
      notes:          form.notes.trim() || null,
      // An empty box sends 0, which the plan reads as "no such rule" — the
      // server keeps an omitted field as it was, so clearing must send a value.
      min_order_value:      planNumber(form.min_order_value),
      min_order_units:      planNumber(form.min_order_units),
      shipment_capacity_m3: planNumber(form.shipment_capacity_m3),
      shipment_capacity_kg: planNumber(form.shipment_capacity_kg),
      shipment_cost:        planNumber(form.shipment_cost),
    }
    try {
      if (editing) {
        await updateSupplier(editing.id, payload)
      } else {
        await createSupplier(payload)
      }
      setShowForm(false); setEditing(null)
      await load()
      reloadAttention()
    } catch (e: unknown) {
      setActionError(errorDetail(e) || t('suppliers.err_saving'))
      const heldBy = e instanceof ApiError && e.code === 'supplier_name_taken_by_deactivated'
        ? e.params?.supplier_id : undefined
      if (typeof heldBy === 'string' && heldBy) {
        setDeactivatedMatch({ id: heldBy, name: String(e instanceof ApiError ? e.params?.name ?? payload.name : payload.name) })
      }
    } finally {
      setSaving(false)
    }
  }

  async function handleReactivate() {
    if (!deactivatedMatch) return
    setSaving(true)
    try {
      await reactivateSupplier(deactivatedMatch.id)
      setActionError(null); setDeactivatedMatch(null)
      setShowForm(false); setEditing(null); setPrefillName(undefined)
      await load()
      reloadAttention()
    } catch (e: unknown) {
      setActionError(errorDetail(e) || t('suppliers.err_saving'))
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(id: string) {
    const s = suppliers.find(x => x.id === id)
    // One sheet at a time on a phone: the confirmation replaces the detail.
    setDetailId(null)
    if (!(await confirm({
      title: `${t('suppliers.delete_confirm_q')} "${s?.name}"?`,
      message: t('suppliers.delete_confirm_warn'),
      danger: true,
    }))) return
    setActionError(null); setDeactivatedMatch(null)
    try { await deleteSupplier(id); await load() }
    catch (e: unknown) { setActionError(errorDetail(e) || t('suppliers.err_deleting')) }
  }

  function handleEdit(s: Supplier) { setDetailId(null); setEditing(s); setShowForm(true) }
  function handleCancel() { setShowForm(false); setEditing(null); setPrefillName(undefined) }
  function handleToggleExpand(id: string) { setExpandedId(cur => (cur === id ? null : id)) }

  const isFormOpen = showForm || !!editing

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* Header */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
        {/* The top bar / phone header already names the screen: only what it
            is for, on desktop. */}
        {!narrow && <p style={{ margin: 0, fontSize: 12, color: C.dim }}>{t('suppliers.page_subtitle')}</p>}

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <BulkImportButton kind="suppliers" onImported={load} />
          <Link href="/proveedores/scorecard" data-tour="sup.scorecard" style={{
            display: 'flex', alignItems: 'center', gap: 6,
            fontSize: 12, color: C.dim, textDecoration: 'none',
            padding: '7px 12px', border: `1px solid ${C.border}`, borderRadius: 8,
            ...(narrow ? { minHeight: 44, boxSizing: 'border-box', fontSize: 14, borderRadius: 10 } : {}),
          }}>
            <BarChart3 size={13} aria-hidden="true" /> {t('suppliers.scorecard_link')}
          </Link>
          {/* Hidden while the list is empty: the empty state below carries the
              same "add" button, and the phone already works this way. */}
          {canEditSuppliers() && !isFormOpen && !narrow && !(total === 0 && !debouncedSearch && !loading && !loadError) && (
            <button
              data-tour="sup.add"
              data-voice-opens
              onClick={() => { setEditing(null); setShowForm(true) }}
              style={{
                all: 'unset', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: 6,
                padding: '8px 16px', borderRadius: 8, fontSize: 13, fontWeight: 600,
                background: C.indigo, color: '#fff',
              }}
            >
              <Plus size={14} aria-hidden="true" /> {t('suppliers.add_supplier')}
            </button>
          )}
        </div>
      </div>

      {/* Save / delete failure over an already-loaded list. */}
      {actionError && (
        <InlineError error={new UserFacingError(actionError)} onDismiss={() => { setActionError(null); setDeactivatedMatch(null) }} />
      )}
      {actionError && deactivatedMatch && canEditSuppliers() && (
        <div>
          <button type="button" onClick={() => void handleReactivate()} disabled={saving}
            style={{
              all: 'unset', cursor: saving ? 'default' : 'pointer', display: 'inline-flex', alignItems: 'center', gap: 6,
              padding: '7px 14px', borderRadius: 8, fontSize: 13, fontWeight: 600,
              border: `1px solid ${C.border}`, color: C.indigo, opacity: saving ? 0.6 : 1,
              ...(narrow ? { minHeight: 44, boxSizing: 'border-box', fontSize: 14 } : {}),
            }}>
            <RotateCcw size={13} aria-hidden="true" /> {t('suppliers.reactivate_btn', { name: deactivatedMatch.name })}
          </button>
        </div>
      )}

      {/* Form panel (add / edit) */}
      {isFormOpen && (
        <SupplierFormPanel
          initial={editing ?? undefined}
          prefillName={editing ? undefined : prefillName}
          onSave={handleSave}
          onCancel={handleCancel}
          saving={saving}
        />
      )}

      {/* Search + count: shown whenever there is anything to search. The count is
          the server's, over every match, not the rows on this page. */}
      {!loadError && (total > 0 || debouncedSearch || search) && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, flexWrap: narrow ? 'wrap' : 'nowrap' }}>
          <input
            type="search" name="supplier_search" value={search}
            onChange={e => setSearch(e.target.value)}
            aria-label={t('suppliers.search_aria')}
            placeholder={t('suppliers.search_placeholder')}
            style={{
              flex: narrow ? '1 1 100%' : 1, minWidth: 0, maxWidth: narrow ? undefined : 360, background: C.surface,
              border: `1px solid ${C.border}`, borderRadius: narrow ? 10 : 7,
              padding: '6px 12px', fontSize: narrow ? 16 : 12, color: C.text, outline: 'none',
              ...(narrow ? { minHeight: 44, boxSizing: 'border-box' } : {}),
            }}
          />
          {search && (
            <button type="button" onClick={() => setSearch('')} aria-label={t('suppliers.search_clear')}
              title={t('suppliers.search_clear')}
              style={{ all: 'unset', cursor: 'pointer', color: C.dim, display: 'flex',
                ...(narrow ? { minWidth: 44, minHeight: 44, alignItems: 'center', justifyContent: 'center' } : {}) }}>
              <X size={narrow ? 18 : 13} aria-hidden="true" />
            </button>
          )}
          <span aria-live="polite" style={{ fontSize: 11, color: C.dim, whiteSpace: 'nowrap' }}>
            {total === 1 ? t('suppliers.count_total_one') : t('suppliers.count_total', { n: total.toLocaleString() })}
          </span>
        </div>
      )}

      {/* Content */}
      {loading && suppliers.length === 0 ? (
        <Card padding={8}>
          <LoadingState label={t('suppliers.loading_label')}>
            <SkeletonTable rows={5} columns={4} />
          </LoadingState>
        </Card>
      ) : loadError ? (
        <ErrorState error={loadError} onRetry={load} />
      ) : suppliers.length === 0 && debouncedSearch && !isFormOpen ? (
        <EmptyState
          compact
          icon={<Search size={20} />}
          title={t('suppliers.search_empty_title')}
          body={t('suppliers.search_empty_body')}
          actions={[{ label: t('suppliers.search_empty_cta'), variant: 'secondary', onClick: () => setSearch('') }]}
        />
      ) : suppliers.length === 0 && !isFormOpen ? (
        /* ── Empty state: names the payoff, then opens the form ──── */
        /* The wrapper carries the tour's "add" anchor while the header button
           is hidden, so that step still lands on the button that opens the form. */
        <div data-tour="sup.add">
        <EmptyState
          icon={<Truck size={22} />}
          title={t(clearPending ? 'suppliers.all_inactive_title' : 'suppliers.empty_title')}
          body={t(clearPending ? 'suppliers.all_inactive_body' : 'suppliers.empty_body')}
          bullets={clearPending ? [] : [
            t('suppliers.empty_bullet_1'),
            t('suppliers.empty_bullet_2'),
            t('suppliers.empty_bullet_3'),
          ]}
          actions={canEditSuppliers() ? [{
            label: t(clearPending ? 'suppliers.all_inactive_cta' : 'suppliers.empty_cta'),
            icon: <Plus size={14} />,
            onClick: () => { setEditing(null); setShowForm(true) },
          }] : []}
        />
        </div>
      ) : suppliers.length > 0 && narrow ? (
        /* ── Phone: one card per supplier, details in a sheet ─────── */
        <MobileList ariaLabel={t('suppliers.page_title')}>
          {suppliers.map(s => (
            <MobileCard key={s.id}
              title={<span id={`supplier-row-${s.id}`}>{s.name}</span>}
              selected={highlightId === s.id}
              subtitle={[s.payment_terms, s.email || s.phone || s.whatsapp].filter(Boolean).join(' · ') || undefined}
              value={<span style={{ color: C.indigo }}>{s.lead_time_days}d</span>}
              valueCaption={s.lead_time_std != null ? `±${s.lead_time_std}d` : undefined}
              onClick={() => setDetailId(s.id)}
            >
              <SupplierChips missingContact={missingContactNames.has(s.name.toLowerCase())}
                             slow={slowByName.get(s.name.toLowerCase())} />
            </MobileCard>
          ))}
        </MobileList>
      ) : suppliers.length > 0 ? (
        /* ── Table ───────────────────────────────────────────────── */
        <Card padding={0} overflow="hidden">
          <Table size="lg">
              <thead>
                <tr style={{ background: C.card }}>
                  {[
                    [t('suppliers.table_name'), ''],
                    [t('suppliers.table_lead_time'), t('suppliers.table_lead_time_tip')],
                    [t('suppliers.table_variability'), t('suppliers.table_variability_tip')],
                    [tOr(t, 'suppliers.table_learning', 'Learning'),
                     tOr(t, 'suppliers.table_learning_tip',
                       'StockAI learns each supplier’s real lead time from the receptions you record, and replaces the configured value once there is enough evidence.')],
                    [t('suppliers.table_payment_terms'), ''],
                    [t('suppliers.table_contact_column'), ''],
                    [t('suppliers.table_actions'), ''],
                  ].map(([label, tip]) => (
                    <Th key={label} size="lg">
                      {tip ? (
                        <Tooltip text={tip}>
                          <span>{label}</span>
                          <Info size={9} color={C.dim} style={{ opacity: 0.5 }} />
                        </Tooltip>
                      ) : label}
                    </Th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {suppliers.map((s, idx) => (
                  <SupplierRow
                    key={s.id}
                    supplier={s}
                    first={idx === 0}
                    onEdit={handleEdit}
                    onDelete={handleDelete}
                    expanded={expandedId === s.id}
                    onToggleExpand={handleToggleExpand}
                    missingContact={missingContactNames.has(s.name.toLowerCase())}
                    slow={slowByName.get(s.name.toLowerCase())}
                    highlighted={highlightId === s.id}
                    autopilotRule={autopilotUnavailable ? undefined : ruleFor(s.id)}
                    onAutopilotSaved={onAutopilotSaved}
                  />
                ))}
              </tbody>
          </Table>
        </Card>
      ) : null}

      {suppliers.length > 0 && (
        <div style={{ opacity: loading ? 0.55 : 1 }} aria-busy={loading || undefined}>
          <Pagination page={Math.min(page, pageCount)} pageCount={pageCount}
            offset={(Math.min(page, pageCount) - 1) * SUPPLIERS_PAGE_SIZE} total={total}
            rowsOnPage={suppliers.length} onPage={setPage} label="suppliers" />
        </div>
      )}

      {/* Rules live on suppliers: with none registered the panel could only say
          "open a supplier in the table" over an empty page and offer a run that
          does nothing. Seen in production on a fresh trial, 2026-12-07. */}
      {!loadError && (total > 0 || !!debouncedSearch) && <AutopilotPanel version={autopilotVersion} />}

      {narrow && (
        <SupplierSheet
          supplier={detailId && !isFormOpen ? suppliers.find(s => s.id === detailId) ?? null : null}
          onClose={() => setDetailId(null)}
          onEdit={handleEdit}
          onDelete={handleDelete}
          missingContact={!!detailId && missingContactNames.has((suppliers.find(s => s.id === detailId)?.name ?? '').toLowerCase())}
          slow={slowByName.get((suppliers.find(s => s.id === detailId)?.name ?? '').toLowerCase())}
          autopilotRule={autopilotUnavailable ? undefined : detailId ? ruleFor(detailId) : null}
          onAutopilotSaved={onAutopilotSaved}
        />
      )}
      {narrow && canEditSuppliers() && !loading && !loadError && (suppliers.length > 0 || !!debouncedSearch) && (
        <StickyActionBar hidden={isFormOpen}>
          <button type="button" data-tour="sup.add" className="mobile-btn mobile-btn-primary" data-voice-opens
                  onClick={() => { setEditing(null); setShowForm(true) }}>
            <Plus size={18} aria-hidden="true" /> {t('suppliers.add_supplier')}
          </button>
        </StickyActionBar>
      )}

      {/* Undo a bad supplier import: admin only, typed confirmation, undoable once. */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginTop: 8 }}>
        {/* With no active supplier left there is nothing to deactivate: only the undo. */}
        <ClearDataControl kind="suppliers" onChanged={load} onPendingChange={setClearPending}
                          undoOnly={!loading && !loadError && total === 0 && !debouncedSearch} />
      </div>
    </div>
  )
}

export default function SuppliersPage() {
  return (
    <Suspense fallback={
      <div style={{ padding: 48, display: 'flex', justifyContent: 'center' }}>
        <Spinner />
      </div>
    }>
      <SuppliersPageInner />
    </Suspense>
  )
}
