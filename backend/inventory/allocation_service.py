"""Stock allocation among committed customers: the reads, the policy and the
reservations behind `/allocation/*` (ported from
`backend-rs/src/routes/stock_allocation.rs` and `allocation/supply.rs`).

When the stock on hand plus the arrivals that can be counted cannot cover every
open commitment of a SKU, this says who gets what: by the tenant's customer
priority tiers, optionally proportionally inside a tier, never serving a
commitment from supply that arrives after its date (`allocation_core`). A
what-if preview changes priorities, fair-share tiers or adds a hypothetical
order WITHOUT saving anything; "apply" records the result as reservations.

Everything here is ADVISORY DATA. Nothing writes `inventory_stock`, and the
semaforo keeps planning on `quantity x probability` of every open commitment
exactly as before (`committed_demand_service.committed_units`): a reservation
records "if the stock on hand is shared like this"; a later edit or closing of
the commitment shows it as stale at read time instead of silently standing for
a different order.

The supply is read by the SAME rules as the commitment fulfillment outlook:

* commitments: every OPEN row (`on_top_of_base` or not), company-wide; the
  warehouse named on a commitment is ignored;
* stock: `inventory_stock.current_stock` summed over every warehouse; a SKU with
  NO stock row has no figure (`None`) and gets no allocation;
* arrivals, per LINE: open purchase-order lines dated by an accepted supplier
  promise, else generated + the supplier's lead time (learned from at least
  three real receptions, else the supplier card's DECLARED figure); a line with
  no date, or whose date already passed, is NOT counted (it is listed in
  `uncounted`); transfers in transit are available now.
"""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.activity.events import record_event
from backend.db.connection import _json, execute, query, query_one, transaction
from backend.errors import AppError
from backend.inventory.allocation_core import (
    DEFAULT_TIER, MAX_CLAIMS_PER_SKU, MAX_TIER, MIN_TIER, ArrivalDetail, OpenCommitment, Policy,
    SkuResult, SkuSupply, arrival_json, compute_sku, customer_key, round_half_away, to_micro, units,
)
from backend.inventory.roi_service import format_po_number
from backend.utils.ids import generate_id

# `service.MIN_LEAD_TIME_OBSERVATIONS`.
MIN_LEAD_TIME_OBSERVATIONS = 3


# -- Supply -------------------------------------------------------------------

def open_commitments(tenant_id: str, sku: Optional[str] = None) -> list[OpenCommitment]:
    """Open commitments of the tenant, optionally one SKU, oldest delivery first."""
    rows = query(
        """SELECT id, sku, customer, delivery_date, quantity::float8 AS quantity,
                  probability::float8 AS probability
             FROM committed_demand
            WHERE tenant_id = %s AND status = 'open' AND (%s::text IS NULL OR sku = %s)
            ORDER BY sku, delivery_date, created_at, id""", (tenant_id, sku, sku))
    return [OpenCommitment(r["id"], r["sku"], r["customer"], r["delivery_date"], r["quantity"],
                           r["probability"]) for r in rows]


def po_lead_days(learned: Optional[tuple[float, int]], card: Optional[int]) -> Optional[int]:
    """Learned from at least three receptions (average above zero, rounded up),
    else the supplier card's declared figure, else None. Never the 15-day system
    default: an assumed number is not a date."""
    if learned is not None:
        avg, n = learned
        if n >= MIN_LEAD_TIME_OBSERVATIONS and avg > 0.0:
            return math.ceil(avg)
    return card


def date_line(promise: Optional[date], generated: Optional[date], lead: Optional[int],
              today: date) -> tuple[Optional[date], str]:
    """The date to plan a line on: an accepted supplier promise wins, else
    generated + lead time, else no date; a date already past while the goods
    have not arrived is not a date to plan on either."""
    if promise is not None:
        expected, source = promise, "supplier_promise"
    elif generated is not None and lead is not None:
        expected, source = generated + timedelta(days=lead), "lead_time"
    else:
        return None, "no_lead_time"
    if expected < today:
        return None, "overdue"
    return expected, source


def load_supply(tenant_id: str, skus: list[str], today: date) -> dict[str, SkuSupply]:
    """Stock and arrivals of the given SKUs."""
    out: dict[str, SkuSupply] = {s: SkuSupply() for s in skus}
    if not skus:
        return out

    for r in query("SELECT sku, SUM(current_stock)::float8 AS stock FROM inventory_stock "
                   "WHERE tenant_id = %s AND sku = ANY(%s) GROUP BY sku", (tenant_id, skus)):
        s = r["stock"]
        if s is not None and math.isfinite(s) and r["sku"] in out:
            out[r["sku"]].stock_micro = int(min(round_half_away(max(s, 0.0) * 1e6), 9.0e15))

    learned_by: dict[str, tuple[float, int]] = {}
    for r in query("SELECT LOWER(supplier) AS supplier, AVG(lead_time_days)::float8 AS avg_days, "
                   "COUNT(*)::int8 AS n FROM supplier_lead_time_obs WHERE tenant_id = %s "
                   "GROUP BY LOWER(supplier)", (tenant_id,)):
        if r["supplier"] is not None and r["avg_days"] is not None:
            learned_by[r["supplier"]] = (r["avg_days"], r["n"])
    card_by: dict[str, int] = {}
    for r in query("""SELECT name, lead_time_days FROM suppliers
                       WHERE tenant_id = %s AND active = TRUE AND lead_time_days IS NOT NULL
                         AND lead_time_set_by IS NOT NULL ORDER BY name""", (tenant_id,)):
        card_by.setdefault(r["name"].strip().lower(), int(r["lead_time_days"]))

    lines = query(
        """SELECT poi.id AS item_id, poi.sku, poi.supplier,
                  GREATEST(poi.final_qty - COALESCE(poi.received_qty, 0), 0)::float8 AS qty,
                  pol.id AS po_id, pol.po_number, pol.generated_at
             FROM inventory_po_items poi
             JOIN inventory_po_log pol ON pol.id = poi.po_log_id
            WHERE poi.tenant_id = %s AND pol.tenant_id = %s
              AND pol.reception_status IN ('pending', 'partial', 'not_received')
              AND pol.cancelled_at IS NULL
              AND poi.status IN ('approved', 'modified')
              AND poi.sku = ANY(%s)
            ORDER BY pol.po_number NULLS LAST, pol.id, poi.id""", (tenant_id, tenant_id, skus))
    po_ids = sorted({r["po_id"] for r in lines})
    promises: dict[str, date] = {}
    if po_ids:
        for r in query(
                """SELECT c.po_item_id, c.promised_date
                     FROM po_confirmation_acceptances a
                     JOIN po_line_confirmations c ON c.id = a.confirmation_id
                    WHERE a.tenant_id = %s AND c.po_log_id = ANY(%s)
                      AND c.status = 'changed' AND c.promised_date IS NOT NULL
                      AND c.revision = (SELECT MAX(c2.revision) FROM po_line_confirmations c2
                                         WHERE c2.request_id = c.request_id AND c2.po_item_id = c.po_item_id)""",
                (tenant_id, po_ids)):
            promises[r["po_item_id"]] = r["promised_date"]
    for r in lines:
        qty = r["qty"]
        if qty <= 0.0 or not math.isfinite(qty):
            continue
        key = (r["supplier"] or "").strip().lower()
        lead = po_lead_days(learned_by.get(key), card_by.get(key))
        generated = r["generated_at"]
        gen_day = generated.astimezone(timezone.utc).date() if isinstance(generated, datetime) else None
        when, source = date_line(promises.get(r["item_id"]), gen_day, lead, today)
        detail = ArrivalDetail("po", format_po_number(r["po_number"], r["po_id"]), to_micro(qty, 1.0), when, source)
        entry = out.get(r["sku"])
        if entry is not None:
            (entry.counted if when is not None else entry.uncounted).append(detail)

    # Transfers in transit: available now.
    for r in query(
            """SELECT tri.sku, trl.from_warehouse, trl.id AS transfer_id,
                      SUM(GREATEST(tri.qty_sent - COALESCE(tri.qty_received, 0), 0))::float8 AS qty
                 FROM inventory_transfer_items tri
                 JOIN inventory_transfer_log trl ON trl.id = tri.transfer_id
                WHERE tri.tenant_id = %s AND trl.status IN ('in_transit', 'partial') AND tri.sku = ANY(%s)
                GROUP BY tri.sku, trl.to_warehouse, trl.id, trl.from_warehouse
                ORDER BY trl.id""", (tenant_id, skus)):
        qty = r["qty"] or 0.0
        if qty <= 0.0 or not math.isfinite(qty):
            continue
        entry = out.get(r["sku"])
        if entry is not None:
            entry.counted.append(ArrivalDetail("transfer", r["from_warehouse"], to_micro(qty, 1.0), today,
                                               "transfer"))
    return out


# -- Policy -------------------------------------------------------------------

def load_policy(tenant_id: str) -> Policy:
    policy = Policy()
    for r in query("SELECT customer_key, customer, tier FROM allocation_customer_priorities WHERE tenant_id = %s",
                   (tenant_id,)):
        policy.priorities[r["customer_key"]] = (r["customer"], r["tier"])
    for r in query("SELECT tier FROM allocation_tier_policy WHERE tenant_id = %s AND fair_share ORDER BY tier",
                   (tenant_id,)):
        policy.fair_tiers.append(r["tier"])
    return policy


def tier_rows_json(policy: Policy) -> list[dict]:
    rows = sorted(policy.priorities.items(), key=lambda kv: (kv[1][1], kv[1][0]))
    return [{"customer": name, "customer_key": k, "tier": tier} for k, (name, tier) in rows]


def get_priorities(tenant_id: str) -> dict:
    policy = load_policy(tenant_id)
    # Customers on open commitments that have no tier yet.
    unassigned: dict[str, list] = {}
    without_customer = 0
    for c in open_commitments(tenant_id):
        name = (c.customer or "").strip()
        if not name:
            without_customer += 1
            continue
        key = customer_key(name)
        if key in policy.priorities:
            continue
        e = unassigned.setdefault(key, [name, 0, 0])
        e[1] += 1
        e[2] += to_micro(c.quantity, c.probability)
    return {
        "default_tier": DEFAULT_TIER,
        "tiers": list(range(MIN_TIER, MAX_TIER + 1)),
        "priorities": tier_rows_json(policy),
        "fair_share_tiers": policy.fair_tiers,
        "unassigned_customers": [
            {"customer": name, "customer_key": key, "open_commitments": n, "units": units(micro)}
            for key, (name, n, micro) in sorted(unassigned.items())],
        "commitments_without_customer": without_customer,
    }


def put_priorities(tenant_id: str, user_id: str, rows: list[tuple[str, Optional[int]]],
                   fair: Optional[list[int]]) -> dict:
    seen: set[str] = set()
    for c, _ in rows:
        k = customer_key(c)
        if k in seen:
            raise AppError("allocation_duplicate_customer", "A customer appears twice in the same request",
                           status_code=422, params={"customer": c})
        seen.add(k)

    before = load_policy(tenant_id)
    changed = 0
    with transaction() as conn:
        for customer, tier in rows:
            key = customer_key(customer)
            if tier is not None:
                prev = before.priorities.get(key)
                if prev is not None and prev[1] == tier and prev[0] == customer:
                    continue
                execute(
                    """INSERT INTO allocation_customer_priorities (tenant_id, customer_key, customer, tier, updated_by)
                       VALUES (%s, %s, %s, %s, %s)
                       ON CONFLICT (tenant_id, customer_key)
                       DO UPDATE SET customer = EXCLUDED.customer, tier = EXCLUDED.tier,
                                     updated_by = EXCLUDED.updated_by, updated_at = NOW()""",
                    (tenant_id, key, customer, tier, user_id), conn=conn)
                changed += 1
            else:
                gone = query("DELETE FROM allocation_customer_priorities WHERE tenant_id = %s "
                             "AND customer_key = %s RETURNING customer_key", (tenant_id, key), conn=conn)
                changed += len(gone)
        if fair is not None and fair != before.fair_tiers:
            execute("DELETE FROM allocation_tier_policy WHERE tenant_id = %s AND NOT (tier = ANY(%s))",
                    (tenant_id, fair), conn=conn)
            for t in fair:
                execute(
                    """INSERT INTO allocation_tier_policy (tenant_id, tier, fair_share, updated_by)
                       VALUES (%s, %s, TRUE, %s)
                       ON CONFLICT (tenant_id, tier)
                       DO UPDATE SET fair_share = TRUE, updated_by = EXCLUDED.updated_by, updated_at = NOW()""",
                    (tenant_id, t, user_id), conn=conn)
            changed += 1
    if changed > 0:
        record_event(tenant_id, user_id, "allocation.priorities_changed", details={"customers": changed})
    policy = load_policy(tenant_id)
    return {"priorities": tier_rows_json(policy), "fair_share_tiers": policy.fair_tiers, "changed": changed}


# -- Computing one SKU --------------------------------------------------------

def sku_inputs(tenant_id: str, sku: str, today: date) -> tuple[list[OpenCommitment], SkuSupply]:
    commitments = open_commitments(tenant_id, sku)
    if not commitments:
        raise AppError("allocation_no_commitments", "That product has no open customer commitments",
                       status_code=404, params={"sku": sku})
    if len(commitments) > MAX_CLAIMS_PER_SKU:
        raise AppError("allocation_too_many_commitments",
                       "That product has too many open commitments to allocate at once", status_code=422,
                       params={"sku": sku, "open": len(commitments), "max": MAX_CLAIMS_PER_SKU})
    supply = load_supply(tenant_id, [sku], today).get(sku) or SkuSupply()
    return commitments, supply


def load_reservations(tenant_id: str, sku: Optional[str]) -> list[dict]:
    rows = query(
        """SELECT r.id, r.run_id, r.sku, r.commitment_id, r.customer, r.tier, r.units_micro, r.reserved_micro,
                  r.short_micro, r.commitment_delivery_date, r.created_by, r.created_at,
                  c.status AS c_status,
                  (c.quantity IS DISTINCT FROM r.commitment_quantity
                   OR c.probability IS DISTINCT FROM r.commitment_probability
                   OR c.delivery_date IS DISTINCT FROM r.commitment_delivery_date
                   OR c.sku IS DISTINCT FROM r.sku) AS changed
             FROM stock_reservations r
             LEFT JOIN committed_demand c ON c.id = r.commitment_id AND c.tenant_id = r.tenant_id
            WHERE r.tenant_id = %s AND r.status = 'active' AND (%s::text IS NULL OR r.sku = %s)
            ORDER BY r.sku, r.tier, r.commitment_delivery_date, r.commitment_id""", (tenant_id, sku, sku))
    for r in rows:
        changed = r["changed"] if r["changed"] is not None else True
        if r["c_status"] == "open":
            r["stale_reason"] = "commitment_changed" if changed else None
        else:
            r["stale_reason"] = "commitment_closed"
    return rows


def result_json(r: SkuResult, reservations: dict[str, tuple[int, Optional[str]]], today: date) -> dict:
    ok_status = r.status == "ok"
    lines = []
    for l in r.lines:
        reserved = reservations.get(l.commitment_id)
        lines.append({
            "commitment_id": l.commitment_id, "customer": l.customer, "tier": l.tier,
            "tier_source": l.tier_source, "delivery_date": l.delivery_date.isoformat(),
            "overdue": l.overdue, "quantity": l.quantity, "probability": l.probability,
            "units": units(l.units_micro),
            "allocated": units(l.allocated_micro) if ok_status else None,
            "short": units(l.short_micro) if ok_status else None,
            "reserved": units(reserved[0]) if reserved else None,
            "reservation_stale": reserved[1] if reserved else None,
        })

    # One row per customer, served order (tier, then most short first).
    groups: dict[str, list] = {}
    for l in r.lines:
        key = customer_key(l.customer) if l.customer is not None else ""
        g = groups.setdefault(key, [l.customer, l.tier, 0, 0, 0])
        g[2] += l.units_micro
        g[3] += l.allocated_micro
        g[4] += 1
    customers = sorted(groups.values(),
                       key=lambda g: (g[1], -(g[2] - g[3]), g[0] is not None, g[0] or ""))
    customers_json = [{
        "customer": name, "tier": tier, "commitments": n, "units": units(u),
        "allocated": units(a) if ok_status else None, "short": units(u - a) if ok_status else None,
    } for name, tier, u, a, n in customers]

    return {
        "sku": r.sku, "as_of": today.isoformat(), "scope": "company", "status": r.status,
        "contested": r.contested(), "advisory": True,
        "stock": units(r.stock_micro) if r.stock_micro is not None else None,
        "incoming": [arrival_json(a) for a in r.counted],
        "incoming_not_counted": [arrival_json(a) for a in r.uncounted],
        "fair_share_tiers": r.fair_tiers,
        "totals": {
            "demand": units(r.demand_micro()),
            "allocated": units(r.allocated_micro()) if ok_status else None,
            "short": units(r.short_micro()) if ok_status else None,
            "commitments": len(r.lines),
            "commitments_short": sum(1 for l in r.lines if l.short_micro > 0) if ok_status else None,
        },
        "customers": customers_json, "lines": lines, "result_hash": r.result_hash,
    }


def _reservation_map(rows: list[dict]) -> dict[str, tuple[int, Optional[str]]]:
    return {r["commitment_id"]: (r["reserved_micro"], r["stale_reason"]) for r in rows}


def _customers_short(r: SkuResult) -> int:
    return len({customer_key(l.customer) if l.customer is not None else "" for l in r.lines if l.short_micro > 0})


def preview(tenant_id: str, sku: str, overrides: list[tuple[str, int]], fair: Optional[list[int]],
            extra: list[tuple[date, int]]) -> dict:
    day = date.today()
    policy = load_policy(tenant_id).with_overrides(overrides, fair)
    commitments, supply = sku_inputs(tenant_id, sku, day)
    result = compute_sku(sku, commitments, supply, extra, policy, day)
    data = result_json(result, _reservation_map(load_reservations(tenant_id, sku)), day)
    data["what_if"] = bool(overrides) or fair is not None or bool(extra)
    return data


def apply(tenant_id: str, user_id: str, sku: str, result_hash: str, overrides: list[tuple[str, int]],
          fair: Optional[list[int]]) -> dict:
    day = date.today()
    policy = load_policy(tenant_id).with_overrides(overrides, fair)

    # One apply per SKU at a time: the second waits, then recomputes on the data
    # the first left behind.
    with transaction() as conn:
        execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"allocation:{tenant_id}:{sku}",), conn=conn)
        commitments, supply = sku_inputs(tenant_id, sku, day)
        result = compute_sku(sku, commitments, supply, [], policy, day)
        if result.status != "ok":
            raise AppError("allocation_stock_unknown",
                           "That product has no stock record, so there is nothing to allocate",
                           status_code=409, params={"sku": sku})
        if result.result_hash != result_hash:
            raise AppError("allocation_stale",
                           "The stock, the arrivals or the commitments changed since this preview. "
                           "Preview again before applying.", status_code=409, params={"sku": sku})

        commitment_ids = [l.commitment_id for l in result.lines]
        execute(
            """UPDATE stock_reservations SET status = 'released', released_by = %s, released_at = NOW(),
                      release_reason = 'replaced'
                WHERE tenant_id = %s AND status = 'active' AND (sku = %s OR commitment_id = ANY(%s))""",
            (user_id, tenant_id, sku, commitment_ids), conn=conn)

        run_id = generate_id("alr")
        policy_snapshot = {
            "default_tier": DEFAULT_TIER, "fair_share_tiers": result.fair_tiers,
            "tiers": [{"commitment_id": l.commitment_id, "tier": l.tier, "source": l.tier_source}
                      for l in result.lines],
            "overrides_applied": bool(overrides) or fair is not None,
        }
        supply_snapshot = {
            "as_of": day.isoformat(),
            "stock": units(result.stock_micro) if result.stock_micro is not None else None,
            "incoming": [arrival_json(a) for a in result.counted],
            "incoming_not_counted": [arrival_json(a) for a in result.uncounted],
        }
        execute(
            """INSERT INTO allocation_runs (id, tenant_id, sku, result_hash, policy, supply, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (run_id, tenant_id, sku, result.result_hash, _json(policy_snapshot), _json(supply_snapshot),
             user_id), conn=conn)

        by_id = {c.id: c for c in commitments}
        for line in result.lines:
            c = by_id[line.commitment_id]
            execute(
                """INSERT INTO stock_reservations
                       (id, tenant_id, run_id, sku, commitment_id, customer, tier, units_micro, reserved_micro,
                        short_micro, commitment_quantity, commitment_probability, commitment_delivery_date,
                        created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (generate_id("res"), tenant_id, run_id, sku, line.commitment_id, line.customer, line.tier,
                 line.units_micro, line.allocated_micro, line.short_micro, c.quantity, c.probability,
                 c.delivery_date, user_id), conn=conn)

    record_event(tenant_id, user_id, "allocation.applied", resource=run_id,
                 details={"sku": sku, "reserved": units(result.allocated_micro()),
                          "short": units(result.short_micro())})
    return {
        "run_id": run_id, "sku": sku, "reservations": len(result.lines),
        "reserved": units(result.allocated_micro()), "short": units(result.short_micro()),
        "customers_short": _customers_short(result), "result_hash": result.result_hash, "advisory": True,
    }


def release(tenant_id: str, user_id: str, sku: str) -> dict:
    gone = query(
        """UPDATE stock_reservations SET status = 'released', released_by = %s, released_at = NOW(),
                  release_reason = 'released_by_user'
            WHERE tenant_id = %s AND sku = %s AND status = 'active' RETURNING id""", (user_id, tenant_id, sku))
    released = len(gone)
    if released > 0:
        record_event(tenant_id, user_id, "allocation.released", details={"sku": sku, "reservations": released})
    return {"sku": sku, "released": released}


def reservations(tenant_id: str, sku: Optional[str]) -> dict:
    rows = load_reservations(tenant_id, sku)
    items = [{
        "id": r["id"], "run_id": r["run_id"], "sku": r["sku"], "commitment_id": r["commitment_id"],
        "customer": r["customer"], "tier": r["tier"],
        "delivery_date": r["commitment_delivery_date"].isoformat(),
        "units": units(r["units_micro"]), "reserved": units(r["reserved_micro"]),
        "short": units(r["short_micro"]), "created_by": r["created_by"],
        "created_at": r["created_at"].astimezone(timezone.utc).isoformat(),
        "stale": r["stale_reason"] is not None, "stale_reason": r["stale_reason"],
    } for r in rows]
    return {"items": items, "stale": sum(1 for r in rows if r["stale_reason"] is not None), "advisory": True}


def overview(tenant_id: str) -> dict:
    day = date.today()
    policy = load_policy(tenant_id)
    by_sku: dict[str, list[OpenCommitment]] = {}
    for c in open_commitments(tenant_id):
        by_sku.setdefault(c.sku, []).append(c)
    supply = load_supply(tenant_id, sorted(by_sku), day)
    reserved = {r["sku"] for r in query(
        "SELECT DISTINCT sku FROM stock_reservations WHERE tenant_id = %s AND status = 'active'", (tenant_id,))}

    items: list[tuple[int, dict]] = []
    unknown: list[dict] = []
    too_many: list[dict] = []
    for sku in sorted(by_sku):
        rows = by_sku[sku]
        if len(rows) > MAX_CLAIMS_PER_SKU:
            too_many.append({"sku": sku, "open": len(rows)})
            continue
        r = compute_sku(sku, rows, supply.get(sku) or SkuSupply(), [], policy, day)
        if r.status != "ok":
            unknown.append({"sku": sku, "commitments": len(rows), "demand": units(r.demand_micro())})
            continue
        if not r.contested():
            continue
        items.append((r.short_micro(), {
            "sku": sku, "commitments": len(r.lines),
            "commitments_short": sum(1 for l in r.lines if l.short_micro > 0),
            "customers_short": _customers_short(r), "demand": units(r.demand_micro()),
            "allocated": units(r.allocated_micro()), "short": units(r.short_micro()),
            "has_reservations": sku in reserved,
        }))
    items.sort(key=lambda it: -it[0])
    return {
        "as_of": day.isoformat(), "advisory": True, "skus_with_commitments": len(by_sku),
        "contested": [v for _, v in items], "stock_unknown": unknown, "too_many_commitments": too_many,
        "fair_share_tiers": policy.fair_tiers,
    }
