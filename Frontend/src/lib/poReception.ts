/**
 * Reception states in which an order is still open: goods can still be
 * received against it. The same list as `RECEIVABLE_STATES` in
 * backend/inventory/reception_service.py.
 *
 * `not_received` belongs here: it is what an order becomes when a reception is
 * saved with every quantity at 0 ("No llegó"), and the goods can still arrive
 * later. Leaving it out hid "Registrar llegada" on such an order, so its stock
 * could never be received from the screen, only cancelled.
 */
export const RECEIVABLE_STATUSES = ['pending', 'partial', 'not_received'] as const

export function isReceivable(status: string | null | undefined): boolean {
  return (RECEIVABLE_STATUSES as readonly string[]).includes(status ?? 'pending')
}
