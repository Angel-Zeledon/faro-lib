"""
Inter-warehouse transfers (feature 5.4).

Send -> receive lifecycle mirroring PO reception: creating a transfer
decrements the origin warehouse inside one transaction (goods become
in-transit — owned by no warehouse), and the destination confirms arrival,
possibly partially. Stock therefore never shows units in two places, and
never shows in-transit units as available anywhere.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError

log = logging.getLogger(__name__)

RECEIVABLE = ("in_transit", "partial")
# A transfer between two legal entities waits here, with NO stock moved, until an
# administrator approves (-> in_transit) or rejects it (-> rejected).
PENDING = "pending_approval"
# Reversal is for transfers whose goods reached (or partly reached) the
# destination. A `closed` one already wrote its loss into the shrinkage ledger.
REVERSIBLE = ("received", "partial")
REVERSAL_REASON_MAX = 500


def needs_approval(tenant_id: str, from_warehouse: str, to_warehouse: str) -> bool:
    """True only when BOTH warehouses name a legal entity and the names differ.

    A warehouse with no entity set never triggers it, so a tenant that never
    configured one keeps the send-at-once behaviour exactly as before.
    """
    from backend.inventory.warehouse_service import normalize_entity

    rows = query(
        "SELECT name, legal_entity FROM warehouses "
        "WHERE tenant_id = %s AND name = ANY(%s)",
        (tenant_id, [from_warehouse, to_warehouse]))
    entity = {r["name"]: normalize_entity(r.get("legal_entity")) for r in rows}
    a, b = entity.get(from_warehouse), entity.get(to_warehouse)
    return bool(a and b and a.casefold() != b.casefold())

# Newest-first page size for list_transfers. The /pedidos tab renders the
# recent history; without a bound the query grows monotonically with every
# transfer the tenant ever made.
_LIST_LIMIT = 200


def _adjust_stock(conn, tenant_id: str, sku: str, warehouse: str, delta: float) -> float:
    """
    Apply a stock delta and record the point-in-time snapshot — the one
    invariant every lifecycle step (send, receive, cancel) shares. RETURNING
    avoids a re-read; the snapshot goes through the canonical service helper.
    Returns the new stock level.

    A DECREMENT carries an atomic floor: `AND current_stock >= -delta` in the
    WHERE clause, so two concurrent sends of the same stock can't both pass a
    Python-side availability check and drive the row negative (the TOCTOU race
    QA found). The loser's UPDATE matches no row → we raise. This mirrors the
    conditional-UPDATE guard shrinkage_service already uses.
    """
    from backend.inventory import service as inv_svc

    if delta < 0:
        row = query_one(
            """UPDATE inventory_stock
               SET current_stock = current_stock + %s, updated_at = NOW()
               WHERE tenant_id = %s AND sku = %s AND warehouse = %s
                 AND current_stock >= %s
               RETURNING current_stock""",
            (delta, tenant_id, sku, warehouse, -delta), conn=conn)
        if row is None:
            raise ValueError(
                f"Insufficient stock of '{sku}' in '{warehouse}' "
                "(it may have changed from another operation)")
    else:
        row = query_one(
            """UPDATE inventory_stock
               SET current_stock = current_stock + %s, updated_at = NOW()
               WHERE tenant_id = %s AND sku = %s AND warehouse = %s
               RETURNING current_stock""",
            (delta, tenant_id, sku, warehouse), conn=conn)
    if row is None:
        # A credit to a stock row that no longer exists used to die on
        # `None["current_stock"]` — a 500 with no explanation.
        raise AppError("transfer_stock_row_missing",
                       f"'{sku}' has no stock row in '{warehouse}' to move units into",
                       status_code=409, params={"sku": sku, "warehouse": warehouse})
    new_stock = float(row["current_stock"])
    # Stamped with the warehouse this leg moved: a transfer writes two
    # snapshots, one per side, and without the column they arrived as one
    # sawtooth series for the SKU (stability 11.15).
    inv_svc._record_snapshot(tenant_id, sku, new_stock, conn=conn, warehouse=warehouse)
    return new_stock


def get_transfer(tenant_id: str, transfer_id: str, conn: Optional[Any] = None) -> Optional[dict]:
    header = query_one(
        "SELECT * FROM inventory_transfer_log WHERE id = %s AND tenant_id = %s",
        (transfer_id, tenant_id), conn=conn)
    if not header:
        return None
    header = dict(header)
    header["items"] = query(
        """SELECT id, sku, qty_sent, qty_received FROM inventory_transfer_items
           WHERE transfer_id = %s AND tenant_id = %s ORDER BY sku""",
        (transfer_id, tenant_id), conn=conn)
    return header


def list_transfers(tenant_id: str, status: Optional[str] = None) -> list[dict]:
    sql = "SELECT * FROM inventory_transfer_log WHERE tenant_id = %s"
    params: list = [tenant_id]
    if status:
        sql += " AND status = %s"
        params.append(status)
    sql += " ORDER BY created_at DESC LIMIT %s"
    params.append(_LIST_LIMIT)
    headers = query(sql, tuple(params))
    if not headers:
        return []
    ids = tuple(h["id"] for h in headers)
    items = query(
        """SELECT id, transfer_id, sku, qty_sent, qty_received
           FROM inventory_transfer_items
           WHERE tenant_id = %s AND transfer_id IN %s ORDER BY sku""",
        (tenant_id, ids))
    by_transfer: dict[str, list[dict]] = {}
    for it in items:
        by_transfer.setdefault(it["transfer_id"], []).append(it)
    out = []
    for h in headers:
        d = dict(h)
        d["items"] = by_transfer.get(h["id"], [])
        out.append(d)
    return out


def create_transfer(
    tenant_id: str,
    user_id: str,
    from_warehouse: str,
    to_warehouse: str,
    items: list[dict],
    notes: Optional[str] = None,
) -> dict:
    """
    Create AND send a transfer: validates everything up front, then decrements
    the origin stock and writes header+items in one transaction.
    items: [{sku, qty}].

    The lane's promised lead time is FROZEN on the header (lead_time_days) plus
    the derived expected_arrival = now + lead_time_days, so editing the lane
    afterwards never rewrites the ETA of a transfer already on the road. An
    unconfigured lane resolves to transfer_lane_service's documented default.
    """
    from backend.inventory import transfer_lane_service as lane_svc
    from backend.inventory import warehouse_service as wh_svc

    from_warehouse = (from_warehouse or "").strip()
    to_warehouse = (to_warehouse or "").strip()
    if not from_warehouse or not to_warehouse:
        raise ValueError("Origin and destination warehouses are required")
    if from_warehouse == to_warehouse:
        raise ValueError("Origin and destination warehouses must differ")
    if not wh_svc.get_warehouse_by_name(tenant_id, from_warehouse):
        raise ValueError(f"Warehouse '{from_warehouse}' not found")
    if not wh_svc.get_warehouse_by_name(tenant_id, to_warehouse):
        raise ValueError(f"Warehouse '{to_warehouse}' not found")
    if not items:
        raise ValueError("A transfer needs at least one item")

    # Merge duplicate SKUs so the availability check sees the real total.
    qty_by_sku: dict[str, float] = {}
    for ln in items:
        sku = str(ln.get("sku") or "").strip()
        qty = float(ln.get("qty") or 0)
        if not sku:
            raise ValueError("Every transfer line needs a SKU")
        if qty <= 0:
            raise ValueError(f"Quantity for '{sku}' must be positive")
        qty_by_sku[sku] = qty_by_sku.get(sku, 0.0) + qty

    # Availability check BEFORE any write — one query for all lines.
    available_rows = query(
        """SELECT sku, current_stock FROM inventory_stock
           WHERE tenant_id = %s AND warehouse = %s AND sku = ANY(%s)""",
        (tenant_id, from_warehouse, list(qty_by_sku)))
    available = {r["sku"]: float(r["current_stock"] or 0) for r in available_rows}
    for sku, qty in qty_by_sku.items():
        if qty > available.get(sku, 0.0):
            raise ValueError(
                f"Insufficient stock of '{sku}' in '{from_warehouse}' "
                f"({available.get(sku, 0.0):g} available, {qty:g} requested)")

    if needs_approval(tenant_id, from_warehouse, to_warehouse):
        # Only the request is stored. The origin keeps its stock, no lead time is
        # promised and no ETA exists until an administrator approves; the stock
        # check above is repeated then, atomically, because it may have moved.
        with transaction() as conn:
            header = query_one(
                """INSERT INTO inventory_transfer_log
                       (tenant_id, from_warehouse, to_warehouse, status, notes, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING *""",
                (tenant_id, from_warehouse, to_warehouse, PENDING, notes, user_id),
                conn=conn)
            for sku, qty in sorted(qty_by_sku.items()):
                execute(
                    """INSERT INTO inventory_transfer_items
                           (tenant_id, transfer_id, sku, qty_sent)
                       VALUES (%s, %s, %s, %s)""",
                    (tenant_id, header["id"], sku, qty), conn=conn)
            result = get_transfer(tenant_id, header["id"], conn=conn)
        log.info("[transfer] awaiting approval tenant=%s id=%s %s->%s",
                 tenant_id, result["id"], from_warehouse, to_warehouse)
        return result

    lane = lane_svc.resolve_lane(tenant_id, from_warehouse, to_warehouse)
    lead_time_days = int(lane["lead_time_days"])

    with transaction() as conn:
        header = query_one(
            """INSERT INTO inventory_transfer_log
                   (tenant_id, from_warehouse, to_warehouse, status, notes, created_by,
                    lead_time_days, expected_arrival)
               VALUES (%s, %s, %s, 'in_transit', %s, %s,
                       %s, NOW() + (%s * INTERVAL '1 day'))
               RETURNING *""",
            (tenant_id, from_warehouse, to_warehouse, notes, user_id,
             lead_time_days, lead_time_days),
            conn=conn)
        for sku, qty in sorted(qty_by_sku.items()):
            execute(
                """INSERT INTO inventory_transfer_items
                       (tenant_id, transfer_id, sku, qty_sent)
                   VALUES (%s, %s, %s, %s)""",
                (tenant_id, header["id"], sku, qty), conn=conn)
            _adjust_stock(conn, tenant_id, sku, from_warehouse, -qty)
        result = get_transfer(tenant_id, header["id"], conn=conn)

    log.info("[transfer] sent tenant=%s id=%s %s->%s skus=%d",
             tenant_id, result["id"], from_warehouse, to_warehouse, len(qty_by_sku))
    return result


def receive_transfer(
    tenant_id: str, transfer_id: str, lines: Optional[list[dict]] = None
) -> dict:
    """
    Record arrival at the destination. lines: [{sku, received_qty}]; None means
    "everything outstanding arrived". Partial receptions accumulate.
    """
    from backend.entitlements.service import enforce_limit, take_tenant_lock
    from backend.inventory import service as inv_svc

    t = get_transfer(tenant_id, transfer_id)
    if not t:
        raise ValueError("Transfer not found")
    if t["status"] not in RECEIVABLE:
        raise ValueError(f"This transfer cannot be received (status: {t['status']})")

    outstanding = {
        i["sku"]: float(i["qty_sent"]) - float(i["qty_received"] or 0)
        for i in t["items"]
    }
    if lines is None:
        to_receive = {sku: qty for sku, qty in outstanding.items() if qty > 0}
    else:
        to_receive = {}
        for ln in lines:
            sku = str(ln.get("sku") or "")
            if sku not in outstanding:
                raise ValueError(f"SKU '{sku}' is not part of this transfer")
            qty = float(ln.get("received_qty") or 0)
            if qty < 0:
                raise ValueError(f"Negative received quantity for '{sku}'")
            if qty > outstanding[sku]:
                raise ValueError(
                    f"'{sku}': receiving {qty:g} but only {outstanding[sku]:g} outstanding")
            if qty > 0:
                to_receive[sku] = qty
    if not to_receive:
        raise ValueError("Nothing to receive")

    dest = t["to_warehouse"]
    # Pre-check max_skus BEFORE any write: destination rows that don't exist
    # yet are NEW stock rows created through upsert_stock — same chokepoint
    # rules (and all-or-nothing guarantee) as PO reception. No max_locations
    # check is needed: create_transfer already validated the destination
    # warehouse exists, and warehouses cannot be deleted.
    with transaction() as conn:
        # The lock and the check moved INSIDE this block. Outside it, two
        # receptions landing together each counted a catalogue neither had
        # written to yet and both were allowed through. `existing_keys` is read
        # here too, under the lock, so the "how many are new" figure is not
        # already stale by the time it is enforced.
        take_tenant_lock(tenant_id, conn)
        existing_keys = inv_svc.list_stock_keys(tenant_id, conn=conn)
        # Destination rows that do not exist yet: created below through
        # upsert_stock (the others are adjusted in place).
        new_pairs = {(sku, dest) for sku in to_receive} - existing_keys
        # Only a SKU stocked nowhere yet adds to `max_skus` (distinct SKUs).
        # A transfer moves a SKU the tenant already has, so this is normally
        # empty; kept for a row deleted since the transfer left.
        adding = inv_svc.new_skus(existing_keys, new_pairs)
        if adding:
            enforce_limit(tenant_id, "max_skus",
                          inv_svc.count_stock(tenant_id, conn=conn),
                          adding=len(adding), conn=conn)

        for sku, qty in sorted(to_receive.items()):
            # Atomic cap: only accept this receipt if it keeps qty_received
            # <= qty_sent. Two concurrent full-receives of the same transfer
            # would otherwise both pass the outstanding check above and credit
            # the destination twice (the TOCTOU race QA found); the loser
            # matches no row here and the reception is rejected.
            accepted = query_one(
                """UPDATE inventory_transfer_items
                   SET qty_received = COALESCE(qty_received, 0) + %s
                   WHERE transfer_id = %s AND tenant_id = %s AND sku = %s
                     AND COALESCE(qty_received, 0) + %s <= qty_sent
                   RETURNING qty_received""",
                (qty, transfer_id, tenant_id, sku, qty), conn=conn)
            if accepted is None:
                raise ValueError(
                    f"'{sku}': received quantity exceeds what was sent "
                    "(it may have been received from another operation)")
            if (sku, dest) in new_pairs:
                origin_row = inv_svc.get_stock(
                    tenant_id, sku, warehouse=t["from_warehouse"], conn=conn)
                inv_svc.upsert_stock(tenant_id, sku, {
                    "current_stock": qty,
                    "display_name": (origin_row or {}).get("display_name"),
                    "supplier": (origin_row or {}).get("supplier"),
                    "warehouse": dest,
                }, conn=conn)
            else:
                _adjust_stock(conn, tenant_id, sku, dest, qty)

        # 'fully' is derivable from what we already hold in memory — the
        # outstanding map minus this event's receipts — no re-read needed.
        fully = all(outstanding[sku] - to_receive.get(sku, 0.0) <= 0
                    for sku in outstanding)
        status = "received" if fully else "partial"
        execute(
            """UPDATE inventory_transfer_log
               SET status = %s, received_at = CASE WHEN %s THEN NOW() ELSE received_at END
               WHERE id = %s AND tenant_id = %s""",
            (status, fully, transfer_id, tenant_id), conn=conn)
        result = get_transfer(tenant_id, transfer_id, conn=conn)

    log.info("[transfer] received tenant=%s id=%s status=%s", tenant_id, transfer_id, status)
    return result


def close_transfer(tenant_id: str, transfer_id: str, user_id: str) -> dict:
    """
    Close a PARTIAL transfer whose remainder is lost (fell off the truck,
    miscount at dispatch): the outstanding units are written off as shrinkage
    (reason transfer_loss, attributed to the origin warehouse) and the header
    becomes 'closed'.

    Stock is deliberately NOT touched here: the units left the origin at send
    time and never arrived anywhere, so the loss is already reflected in
    stock — this call only makes it visible in the shrinkage ledger instead
    of leaving a transfer stuck in 'partial' forever.
    """
    t = get_transfer(tenant_id, transfer_id)
    if not t:
        raise ValueError("Transfer not found")
    if t["status"] != "partial":
        raise ValueError(
            "Only partially received transfers can be closed with a loss "
            "(cancel an in-transit transfer instead)")

    outstanding = {
        i["sku"]: float(i["qty_sent"]) - float(i["qty_received"] or 0)
        for i in t["items"]
        if float(i["qty_sent"]) - float(i["qty_received"] or 0) > 0
    }
    if not outstanding:
        raise ValueError("Nothing outstanding to write off")

    from backend.inventory.shrinkage_service import insert_ledger_row

    origin = t["from_warehouse"]
    cost_rows = query(
        """SELECT sku, unit_cost FROM inventory_stock
           WHERE tenant_id = %s AND warehouse = %s AND sku = ANY(%s)""",
        (tenant_id, origin, list(outstanding)))
    unit_costs = {r["sku"]: (float(r["unit_cost"]) if r["unit_cost"] is not None else None)
                  for r in cost_rows}

    with transaction() as conn:
        for sku, qty in sorted(outstanding.items()):
            insert_ledger_row(
                tenant_id, sku=sku, warehouse=origin, quantity=qty,
                reason="transfer_loss",
                unit_cost=unit_costs.get(sku),
                # The note is PERSISTED and the ledger renders it verbatim, so a
                # sentence written here would be frozen in one language forever —
                # it read "Faltante al cerrar transferencia ..." on an English
                # screen. What the row means is already carried by
                # `reason='transfer_loss'`, which the UI localises
                # (inventory.shrinkage_reason_transfer_loss); all the note has to
                # add is WHICH route lost them, and two warehouse names with an
                # arrow between them belong to no language.
                notes=f"{origin} → {t['to_warehouse']}",
                user_id=user_id, conn=conn,
            )
        execute(
            """UPDATE inventory_transfer_log SET status = 'closed'
               WHERE id = %s AND tenant_id = %s""",
            (transfer_id, tenant_id), conn=conn)
        result = get_transfer(tenant_id, transfer_id, conn=conn)

    log.info("[transfer] closed-with-loss tenant=%s id=%s skus=%d",
             tenant_id, transfer_id, len(outstanding))
    return result


def cancel_transfer(tenant_id: str, transfer_id: str) -> dict:
    """Cancel an in-transit transfer with nothing received: goods go back home.

    A transfer still waiting for approval is cancelled too, but nothing is
    credited back: its units never left the origin."""
    t = get_transfer(tenant_id, transfer_id)
    if not t:
        raise ValueError("Transfer not found")
    if t["status"] == PENDING:
        with transaction() as conn:
            claimed = query_one(
                """UPDATE inventory_transfer_log SET status = 'cancelled'
                   WHERE id = %s AND tenant_id = %s AND status = %s RETURNING id""",
                (transfer_id, tenant_id, PENDING), conn=conn)
            if claimed is None:
                raise AppError("transfer_not_pending",
                               "This transfer is no longer waiting for approval",
                               status_code=409)
            result = get_transfer(tenant_id, transfer_id, conn=conn)
        log.info("[transfer] pending cancelled tenant=%s id=%s", tenant_id, transfer_id)
        return result
    if t["status"] != "in_transit" or any(
            float(i["qty_received"] or 0) > 0 for i in t["items"]):
        raise ValueError("Only in-transit transfers with nothing received can be cancelled")

    with transaction() as conn:
        for i in t["items"]:
            _adjust_stock(conn, tenant_id, i["sku"], t["from_warehouse"],
                          float(i["qty_sent"]))
        execute(
            """UPDATE inventory_transfer_log SET status = 'cancelled'
               WHERE id = %s AND tenant_id = %s""",
            (transfer_id, tenant_id), conn=conn)
        result = get_transfer(tenant_id, transfer_id, conn=conn)

    log.info("[transfer] cancelled tenant=%s id=%s", tenant_id, transfer_id)
    return result


def approve_transfer(tenant_id: str, transfer_id: str, user_id: str,
                     note: Optional[str] = None) -> dict:
    """
    An administrator approves a transfer that was waiting for it: the stock
    leaves the origin NOW (atomic floor, so units sold meanwhile refuse it) and
    the lane's lead time is frozen on the header from this moment.

    The claim and the stock moves share one transaction: a refused move rolls
    the status back to pending, never leaving an approved transfer with no
    stock taken out of the origin.
    """
    from backend.inventory import transfer_lane_service as lane_svc

    t = get_transfer(tenant_id, transfer_id)
    if not t:
        raise ValueError("Transfer not found")
    lane = lane_svc.resolve_lane(tenant_id, t["from_warehouse"], t["to_warehouse"])
    lead_time_days = int(lane["lead_time_days"])

    with transaction() as conn:
        claimed = query_one(
            """UPDATE inventory_transfer_log
               SET status = 'in_transit', decided_by = %s, decided_at = NOW(),
                   decision_note = %s, lead_time_days = %s,
                   expected_arrival = NOW() + (%s * INTERVAL '1 day')
               WHERE id = %s AND tenant_id = %s AND status = %s
               RETURNING id""",
            (user_id, note, lead_time_days, lead_time_days,
             transfer_id, tenant_id, PENDING), conn=conn)
        if claimed is None:
            raise AppError("transfer_not_pending",
                           "This transfer is no longer waiting for approval",
                           status_code=409)
        for i in t["items"]:
            _adjust_stock(conn, tenant_id, i["sku"], t["from_warehouse"],
                          -float(i["qty_sent"]))
        result = get_transfer(tenant_id, transfer_id, conn=conn)

    log.info("[transfer] approved tenant=%s id=%s by=%s", tenant_id, transfer_id, user_id)
    return result


def reject_transfer(tenant_id: str, transfer_id: str, user_id: str,
                    note: Optional[str] = None) -> dict:
    """An administrator refuses a pending transfer. No stock was ever moved."""
    if not get_transfer(tenant_id, transfer_id):
        raise ValueError("Transfer not found")
    with transaction() as conn:
        claimed = query_one(
            """UPDATE inventory_transfer_log
               SET status = 'rejected', decided_by = %s, decided_at = NOW(),
                   decision_note = %s
               WHERE id = %s AND tenant_id = %s AND status = %s
               RETURNING id""",
            (user_id, note, transfer_id, tenant_id, PENDING), conn=conn)
        if claimed is None:
            raise AppError("transfer_not_pending",
                           "This transfer is no longer waiting for approval",
                           status_code=409)
        result = get_transfer(tenant_id, transfer_id, conn=conn)
    log.info("[transfer] rejected tenant=%s id=%s by=%s", tenant_id, transfer_id, user_id)
    return result


def reverse_transfer(tenant_id: str, transfer_id: str, user_id: str, reason: str) -> dict:
    """
    Undo a transfer whose goods reached the destination, wholly or in part.

    Everything goes back to the origin: what was received is taken out of the
    destination (atomic floor — units already sold from there refuse the whole
    reversal) and what was still on the road is credited straight home. The row
    is kept, marked `reversed` with who, when and why; nothing is deleted.
    """
    reason = " ".join(str(reason or "").split())
    if not reason:
        raise AppError("transfer_reversal_reason_required",
                       "A reason is required to reverse a transfer", status_code=422)
    if len(reason) > REVERSAL_REASON_MAX:
        raise AppError("transfer_reversal_reason_too_long",
                       f"The reason is at most {REVERSAL_REASON_MAX} characters",
                       status_code=422, params={"max": REVERSAL_REASON_MAX})
    t = get_transfer(tenant_id, transfer_id)
    if not t:
        raise ValueError("Transfer not found")

    with transaction() as conn:
        claimed = query_one(
            """UPDATE inventory_transfer_log
               SET status = 'reversed', reversed_by = %s, reversed_at = NOW(),
                   reversal_reason = %s
               WHERE id = %s AND tenant_id = %s AND status = ANY(%s)
               RETURNING id""",
            (user_id, reason, transfer_id, tenant_id, list(REVERSIBLE)), conn=conn)
        if claimed is None:
            raise AppError("transfer_not_reversible",
                           "Only a received or partially received transfer can be reversed",
                           status_code=409, params={"status": t["status"]})
        for i in t["items"]:
            received = float(i["qty_received"] or 0)
            if received > 0:
                try:
                    _adjust_stock(conn, tenant_id, i["sku"], t["to_warehouse"], -received)
                except ValueError:
                    raise AppError(
                        "transfer_reversal_stock_gone",
                        f"'{i['sku']}' no longer has {received:g} units in "
                        f"'{t['to_warehouse']}' to send back",
                        status_code=409,
                        params={"sku": i["sku"], "warehouse": t["to_warehouse"],
                                "qty": received})
            _adjust_stock(conn, tenant_id, i["sku"], t["from_warehouse"],
                          float(i["qty_sent"]))
        result = get_transfer(tenant_id, transfer_id, conn=conn)

    log.info("[transfer] reversed tenant=%s id=%s by=%s", tenant_id, transfer_id, user_id)
    return result
