/**
 * The one reading of `POST /inventory/po/{id}/send` that every screen shows
 * (the order row in /pedidos, the generated-order panel and the phone sheet in
 * /compras).
 *
 * Each screen used to word the answer on its own, and they disagreed with the
 * response: a supplier WITH an e-mail whose delivery failed was reported as
 * "no supplier has contact details" (the only "nothing sent" headline there
 * was), the per-supplier reason rendered the raw code `delivery_failed`, and a
 * confirmation link that never left was announced as sent. Pure functions, so
 * the wording follows the response and nothing else.
 */
import type { SendPOResult } from './types'

type Translate = (k: string, p?: Record<string, unknown>) => string

/** Reason codes the backend sends in `skipped[].reason`, mapped to literal
 *  keys so the i18n check can see every one of them. */
const REASON_KEYS: Record<string, string> = {
  no_contact_details: 'roi.send_po_reason_no_contact_details',
  delivery_failed:    'roi.send_po_reason_delivery_failed',
}

/** Words for one skipped supplier. An unknown code still says the order did
 *  not reach them — never the code itself. */
export function sendReasonText(reason: string, t: Translate): string {
  const key = REASON_KEYS[reason]
  return key ? t(key) : t('roi.send_po_reason_unknown')
}

export interface POSendSupplierLine {
  supplier: string
  ok:       boolean
  text:     string
}

export interface POSendOutcome {
  /** At least one supplier has the order. */
  ok:         boolean
  headline:   string
  /** One line per supplier: how it went out, or why it did not. */
  suppliers:  POSendSupplierLine[]
  /** Products whose supplier is not a supplier record at all. */
  unresolved: string | null
  /** What happened to the confirmation links, when the send asked for them. */
  linkNote:   string | null
}

/** What the buyer is told about the links. A link counts as sent only when a
 *  message carrying it left (the backend lists only those; the channel flags
 *  are checked again so an older backend cannot make this claim either). */
export function confirmationNote(res: SendPOResult, t: Translate): string | null {
  if (!res.confirmation_links && !res.confirmation_failed) return null
  const linked = new Set(
    (res.confirmation_links ?? []).filter(l => l.email || l.whatsapp).map(l => l.supplier))
  const parts: string[] = []
  if (linked.size > 0) parts.push(t('po.confirm_links_sent', { list: Array.from(linked).join(', ') }))
  const failed = res.confirmation_failed ?? []
  if (failed.length > 0) parts.push(t('po.confirm_links_failed', { list: failed.join(', ') }))
  const without = res.sent.map(s => s.supplier).filter(s => !linked.has(s) && !failed.includes(s))
  if (without.length > 0) parts.push(t('po.confirm_links_missing', { list: without.join(', ') }))
  return parts.join(' ') || null
}

function channels(s: { email: boolean; whatsapp: boolean }, t: Translate): string {
  return [s.email ? t('roi.send_po_channel_email') : '', s.whatsapp ? t('roi.send_po_channel_whatsapp') : '']
    .filter(Boolean).join(', ')
}

export function describePOSend(res: SendPOResult, t: Translate): POSendOutcome {
  const skipped = res.skipped ?? []
  const unresolvedRows = res.unresolved ?? []
  const anySent = res.sent.length > 0
  const anyMissed = skipped.length > 0 || unresolvedRows.length > 0

  let headline: string
  if (anySent) {
    headline = anyMissed ? t('roi.send_po_partial') : t('roi.send_po_success')
  } else if (!anyMissed) {
    // No line was orderable: nobody was meant to receive anything.
    headline = t('roi.send_po_nothing_to_send')
  } else if (unresolvedRows.length === 0 && skipped.every(s => s.reason === 'no_contact_details')) {
    // True only here: every supplier was skipped for want of contact details.
    headline = t('roi.send_po_none_sent')
  } else if (unresolvedRows.length === 0 && skipped.every(s => s.reason === 'delivery_failed')) {
    headline = t('roi.send_po_none_delivered')
  } else {
    headline = t('roi.send_po_none_reached')
  }

  const suppliers: POSendSupplierLine[] = [
    ...res.sent.map(s => ({
      supplier: s.supplier, ok: true,
      text: t('roi.send_po_sent_via', { channels: channels(s, t) }),
    })),
    ...skipped.map(s => ({
      supplier: s.supplier || t('hoy.generate_send_no_supplier'), ok: false,
      text: sendReasonText(s.reason, t),
    })),
  ]

  const unresolved = unresolvedRows.length > 0
    ? `${t('roi.send_po_unresolved')} ${unresolvedRows.map(u => u.sku).join(', ')}`
    : null

  return { ok: anySent, headline, suppliers, unresolved, linkNote: confirmationNote(res, t) }
}

/** The whole outcome as one paragraph, for places with room for a single line
 *  of text (the order row's status). Successful suppliers are implied by the
 *  headline; the ones that did not get the order are named with their reason. */
export function poSendSummary(res: SendPOResult, t: Translate): POSendOutcome & { text: string } {
  const out = describePOSend(res, t)
  const missed = out.suppliers.filter(s => !s.ok).map(s => `${s.supplier}: ${s.text}`)
  const sentence = (m: string) => (/[.!?]$/.test(m) ? m : `${m}.`)
  const more = missed.length > 0 || out.unresolved || out.linkNote
  const text = [
    more ? sentence(out.headline) : out.headline,
    ...missed.map(sentence),
    out.unresolved ? sentence(out.unresolved) : null,
    out.linkNote,
  ].filter(Boolean).join(' ')
  return { ...out, text }
}
