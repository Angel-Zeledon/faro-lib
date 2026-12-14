"""
Closing the balance of a part-received purchase order ("Cerrar saldo"), and
reopening it (supply-chain program, task 8).

Before this, an order that arrived 80 of 100 and would never bring the other
20 had no way out. Cancelling refuses once goods were received
(`po_cancel_service`), so the 20 stayed "on its way" (`service.incoming_split`)
and held the next order down until expected arrival + one lead time; and since
lead time is learned only when an order completes (`reception_service`), the
supplier's real delivery time was never learned from it either.

Closing the balance says "what arrived is all that will arrive":

* every ordered line's remainder is recorded in `short_closed_qty` (the line
  is marked short-closed; what was ordered and what arrived stay as they were);
* the order becomes `received`, so it leaves every open-order reader at once —
  on its way, overdue, the reception nudge;
* the supplier's lead time is learned from the receptions, dated by the LAST
  reception (`inventory_po_log.received_at`), not by the day the buyer closed it;
* the supplier scorecard's fill rate counts the shortfall (received vs ordered).

Reopening undoes all of it: the remainder counts as on its way again and the
lead-time observation the close wrote is removed. Undoing the reception itself
(`reception_service.unreceive_po`) clears the close too.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional

from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.inventory.supplier_key import supplier_key

log = logging.getLogger(__name__)

_ORDERED = ("approved", "modified")


def _iso(value: Any) -> Optional[str]:
    return value.isoformat() if hasattr(value, "isoformat") else value


def _po(tenant_id: str, po_log_id: str, conn: Optional[Any] = None) -> dict:
    po = query_one(
        """SELECT id, po_number, reception_status, received_at, generated_at, sent_at,
                  cancelled_at, balance_closed_at, balance_closed_by
             FROM inventory_po_log WHERE id = %s AND tenant_id = %s""",
        (po_log_id, tenant_id), conn=conn)
    if not po:
        raise AppError("po_not_found", "Purchase order not found", status_code=404)
    return po


def close_balance(tenant_id: str, po_log_id: str, user_id: str) -> dict:
    """Close what is still pending on a part-received order. Idempotent: an
    order whose balance is already closed is reported with `changed: False`.

    Refused (409) when the order is cancelled, when nothing was received yet
    (cancel it instead: there is no reception to learn from) and when it was
    received complete (there is no balance)."""
    from backend.inventory.reception_service import order_clock

    with transaction() as conn:
        po = _po(tenant_id, po_log_id, conn)
        if po.get("balance_closed_at") is not None:
            return _result(tenant_id, po, changed=False, conn=conn)
        if po.get("cancelled_at") is not None:
            raise AppError("po_cancelled",
                           "This order was cancelled; reopen it before closing its balance",
                           status_code=409)
        if po.get("reception_status") != "partial":
            raise AppError(
                "po_close_balance_not_partial",
                "Only an order that was partly received has a balance to close",
                status_code=409, params={"reception_status": po.get("reception_status")})

        # The header flips first, conditionally: of two concurrent closes only
        # one finds the order still partial; the other reads what the winner did.
        won = query_one(
            """UPDATE inventory_po_log
                  SET reception_status = 'received', balance_closed_at = NOW(),
                      balance_closed_by = %s
                WHERE id = %s AND tenant_id = %s AND reception_status = 'partial'
                  AND balance_closed_at IS NULL AND cancelled_at IS NULL
            RETURNING balance_closed_at""",
            (user_id, po_log_id, tenant_id), conn=conn)
        if won is None:
            return _result(tenant_id, _po(tenant_id, po_log_id, conn), changed=False, conn=conn)

        lines = query(
            """SELECT id, sku, supplier, final_qty, received_qty FROM inventory_po_items
                WHERE po_log_id = %s AND tenant_id = %s AND status IN %s""",
            (po_log_id, tenant_id, _ORDERED), conn=conn)
        for line in lines:
            short = max(0.0, float(line["final_qty"] or 0) - float(line["received_qty"] or 0))
            execute(
                "UPDATE inventory_po_items SET short_closed_qty = %s WHERE id = %s AND tenant_id = %s",
                (short, line["id"], tenant_id), conn=conn)

        # The supplier's lead time, learned from the receptions themselves:
        # order clock -> the LAST reception (`received_at`), the same
        # observation a complete reception writes (`receive_po` step 4), one
        # per supplier that delivered something, never twice per order.
        received_at = po["received_at"] or datetime.now(timezone.utc)
        if received_at.tzinfo is None:
            received_at = received_at.replace(tzinfo=timezone.utc)
        generated_at = po["generated_at"]
        if generated_at is not None and generated_at.tzinfo is None:
            generated_at = generated_at.replace(tzinfo=timezone.utc)
        started = order_clock(po) or generated_at
        lead_days = max(0.0, (received_at - started).total_seconds() / 86400.0)
        supplier_by_key: dict[str, str] = {}
        for line in lines:
            name = (line.get("supplier") or "").strip()
            if not name or float(line["received_qty"] or 0) <= 0:
                continue
            key = supplier_key(name)
            if key not in supplier_by_key or name < supplier_by_key[key]:
                supplier_by_key[key] = name
        already = {supplier_key(r["supplier"]) for r in query(
            "SELECT DISTINCT supplier FROM supplier_lead_time_obs WHERE tenant_id = %s AND po_log_id = %s",
            (tenant_id, po_log_id), conn=conn)}
        for key in sorted(supplier_by_key):
            if key in already:
                continue
            execute(
                """INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days)
                   VALUES (%s, %s, %s, %s)""",
                (tenant_id, supplier_by_key[key], po_log_id, round(lead_days, 2)), conn=conn)

        result = _result(tenant_id, _po(tenant_id, po_log_id, conn), changed=True, conn=conn)
        result["lead_time_days"] = round(lead_days, 2)
        result["suppliers_observed"] = [supplier_by_key[k] for k in sorted(supplier_by_key)
                                        if k not in already]
    log.info("[po-close-balance] CLOSE tenant=%s po=%s by=%s short_units=%.2f",
             tenant_id, po_log_id, user_id, result["short_closed_units"])
    return result


def reopen_balance(tenant_id: str, po_log_id: str, user_id: str) -> dict:
    """The undo of `close_balance`: the remainder counts as on its way again
    and the lead-time observation the close wrote is removed. Idempotent."""
    with transaction() as conn:
        po = _po(tenant_id, po_log_id, conn)
        if po.get("balance_closed_at") is None:
            return _result(tenant_id, po, changed=False, conn=conn)
        # Conditional, like the close: of two concurrent reopens only one
        # finds the balance still closed; the other reads what the winner did
        # (and so writes no second audit row).
        won = query_one(
            """UPDATE inventory_po_log
                  SET reception_status = 'partial', balance_closed_at = NULL,
                      balance_closed_by = NULL
                WHERE id = %s AND tenant_id = %s AND balance_closed_at IS NOT NULL
            RETURNING id""",
            (po_log_id, tenant_id), conn=conn)
        if won is None:
            return _result(tenant_id, _po(tenant_id, po_log_id, conn), changed=False, conn=conn)
        execute(
            "UPDATE inventory_po_items SET short_closed_qty = NULL WHERE po_log_id = %s AND tenant_id = %s",
            (po_log_id, tenant_id), conn=conn)
        # A part-received order never wrote an observation (receive_po learns
        # only on completion), so every row for this order came from the close.
        execute("DELETE FROM supplier_lead_time_obs WHERE tenant_id = %s AND po_log_id = %s",
                (tenant_id, po_log_id), conn=conn)
        result = _result(tenant_id, _po(tenant_id, po_log_id, conn), changed=True, conn=conn)
    log.info("[po-close-balance] REOPEN tenant=%s po=%s by=%s", tenant_id, po_log_id, user_id)
    return result


def _result(tenant_id: str, po: dict, *, changed: bool, conn: Optional[Any] = None) -> dict:
    lines = query(
        """SELECT sku, short_closed_qty FROM inventory_po_items
            WHERE po_log_id = %s AND tenant_id = %s AND short_closed_qty > 0
            ORDER BY sku""",
        (po["id"], tenant_id), conn=conn)
    return {
        "po_log_id": po["id"],
        "po_number": po.get("po_number"),
        "reception_status": po.get("reception_status"),
        "balance_closed_at": _iso(po.get("balance_closed_at")),
        "short_closed_units": round(sum(float(r["short_closed_qty"]) for r in lines), 4),
        "short_closed_lines": [{"sku": r["sku"], "short_closed_qty": float(r["short_closed_qty"])}
                               for r in lines],
        "changed": changed,
    }
