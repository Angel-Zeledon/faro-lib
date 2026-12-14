"""Lots with expiry dates, stock at risk of expiring, and the daily alert.

Everything here is optional. A company that never types a shelf life or a lot
has an empty `inventory_lots` and a NULL `shelf_life_days`, and none of this
code runs for it (`status_lots` returns an empty map, the alert pass finds no
rows). The arithmetic lives in `shelf_life_math.py`; this module reads and
writes the table and joins it to the forecast.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any, Optional

from backend.activity.events import record_event
from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.inventory import shelf_life_math as math_
from backend.planning import clock

log = logging.getLogger(__name__)

# A lot raises one bell alert each time it crosses one of these (days left),
# newest threshold first checked. 0 = the day it expires, or later.
ALERT_LEAD_DAYS = (30, 7, 0)
ALERT_ACTION = "inventory.lot_expiring"
SYSTEM_USER = "system"
MAX_LOT_CODE = 120
MAX_QTY = 1_000_000_000


def parse_expiry(value: Any) -> date:
    """`value` as a date; anything else is a 422 with a code, never a guess."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except (TypeError, ValueError):
        raise AppError("lot_expiry_invalid", "The expiry date must be an ISO date (YYYY-MM-DD)",
                       status_code=422, params={"field": "expiry_date"}) from None


def _clean(sku: str, lot_code: Optional[str], quantity: Any, expiry: Any) -> tuple[str, Optional[str], float, date]:
    sku = str(sku or "").strip()
    if not sku:
        raise AppError("sku_blank", "SKU cannot be blank", status_code=422)
    code = (str(lot_code).strip()[:MAX_LOT_CODE] or None) if lot_code not in (None, "") else None
    try:
        qty = float(quantity)
    except (TypeError, ValueError):
        raise AppError("lot_quantity_invalid", "The lot quantity must be a number above zero",
                       status_code=422) from None
    if not (0 < qty <= MAX_QTY):
        raise AppError("lot_quantity_invalid", "The lot quantity must be a number above zero",
                       status_code=422)
    return sku, code, qty, parse_expiry(expiry)


def _out(row: dict) -> dict:
    return {
        "id": row["id"], "sku": row["sku"], "warehouse": row["warehouse"],
        "lot_code": row.get("lot_code"), "expiry_date": row["expiry_date"].isoformat(),
        "quantity": float(row["quantity"]), "po_log_id": row.get("po_log_id"),
        "source": row.get("source"),
        "created_at": row["created_at"].isoformat() if row.get("created_at") else None,
    }


def list_lots(tenant_id: str, sku: Optional[str] = None, warehouse: Optional[str] = None) -> list[dict]:
    where, params = ["tenant_id = %s"], [tenant_id]
    if sku:
        where.append("sku = %s")
        params.append(sku)
    if warehouse:
        where.append("warehouse = %s")
        params.append(warehouse)
    rows = query(
        f"SELECT * FROM inventory_lots WHERE {' AND '.join(where)} "
        "ORDER BY expiry_date, sku, lot_code NULLS LAST, id", tuple(params))
    return [_out(r) for r in rows]


def get_lot(tenant_id: str, lot_id: str) -> Optional[dict]:
    return query_one("SELECT * FROM inventory_lots WHERE tenant_id = %s AND id = %s", (tenant_id, lot_id))


def create_lot(tenant_id: str, sku: str, warehouse: Optional[str], lot_code: Optional[str],
               expiry_date: Any, quantity: Any, user_id: Optional[str],
               po_log_id: Optional[str] = None, source: str = "manual",
               conn: Optional[Any] = None) -> dict:
    sku, code, qty, expiry = _clean(sku, lot_code, quantity, expiry_date)
    row = query_one(
        """INSERT INTO inventory_lots
               (tenant_id, sku, warehouse, lot_code, expiry_date, quantity, po_log_id, source, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
        (tenant_id, sku, (warehouse or "principal"), code, expiry, qty, po_log_id, source, user_id),
        conn=conn)
    return _out(row)


def update_lot(tenant_id: str, lot_id: str, changes: dict) -> Optional[dict]:
    row = get_lot(tenant_id, lot_id)
    if not row:
        return None
    _, code, qty, expiry = _clean(
        row["sku"], changes.get("lot_code", row.get("lot_code")),
        changes.get("quantity", row["quantity"]), changes.get("expiry_date", row["expiry_date"]))
    updated = query_one(
        """UPDATE inventory_lots SET lot_code = %s, quantity = %s, expiry_date = %s
            WHERE tenant_id = %s AND id = %s RETURNING *""",
        (code, qty, expiry, tenant_id, lot_id))
    return _out(updated)


def delete_lot(tenant_id: str, lot_id: str) -> bool:
    row = query_one("DELETE FROM inventory_lots WHERE tenant_id = %s AND id = %s RETURNING id",
                    (tenant_id, lot_id))
    return row is not None


def delete_reception_lots(tenant_id: str, po_log_id: str, conn: Any) -> int:
    """Undo a reception's lots (same transaction as the stock moving back out)."""
    rows = query("DELETE FROM inventory_lots WHERE tenant_id = %s AND po_log_id = %s RETURNING id",
                 (tenant_id, po_log_id), conn=conn)
    return len(rows)


def status_lots(tenant_id: str) -> dict[str, list[dict]]:
    """Every lot of the tenant, by SKU, for the status computation. Empty for a
    company that does not use lots (one indexed query)."""
    out: dict[str, list[dict]] = {}
    for r in query("SELECT id, sku, warehouse, lot_code, expiry_date, quantity "
                   "FROM inventory_lots WHERE tenant_id = %s", (tenant_id,)):
        out.setdefault(r["sku"], []).append(r)
    return out


def has_lots(tenant_id: str) -> bool:
    """Whether the company records any lot at all (one indexed probe), so a
    screen can skip computing the whole status for a company that does not."""
    return query_one("SELECT 1 AS one FROM inventory_lots WHERE tenant_id = %s LIMIT 1",
                     (tenant_id,)) is not None


def no_lots_risk() -> dict:
    """The expiry-risk answer for a company with no lots."""
    return {"items": [], "summary": math_.risk_summary([]), "tracked_skus": 0}


def _daily_demand(row: dict) -> Optional[float]:
    calc = row.get("calc_explanation") or {}
    value = calc.get("daily_demand")
    return float(value) if value is not None else None


def get_expiry_risk(tenant_id: str, status_rows: list[dict], today: Optional[date] = None) -> dict:
    """The lots that will not sell before they expire, worst money first, with
    the count and total for the Inventario badge.

    `status_rows` are the Panel's rows (one per product), the same ones every
    other screen reads, so a product's demand here is the demand its
    recommendation uses."""
    from backend.inventory.service import tenant_today
    today = today or tenant_today(tenant_id)
    lots = status_lots(tenant_id)
    if not lots:
        return {"items": [], "summary": math_.risk_summary([]), "tracked_skus": 0}
    stock_rows = query("SELECT sku, warehouse, current_stock FROM inventory_stock WHERE tenant_id = %s",
                       (tenant_id,))
    stock_by_sku: dict[str, float] = {}
    for r in stock_rows:
        stock_by_sku[r["sku"]] = stock_by_sku.get(r["sku"], 0.0) + float(r["current_stock"] or 0)
    by_sku = {r["sku"]: r for r in status_rows}
    items: list[dict] = []
    for sku, sku_lots in lots.items():
        row = by_sku.get(sku) or {}
        demand = _daily_demand(row)
        effective = math_.effective_lots(sku_lots, stock_by_sku.get(sku, 0.0))
        if demand is not None:
            judged = math_.fefo_at_risk(effective, demand, today)
        else:
            judged = [{**lot, "days_left": (lot["expiry_date"] - today).days,
                       "sold_before_expiry": None, "expired": lot["expiry_date"] <= today,
                       "at_risk": float(lot["remaining"]) if lot["expiry_date"] <= today else 0.0}
                      for lot in effective]
        unit_cost = row.get("unit_cost")
        for lot in judged:
            if lot["at_risk"] <= 0:
                continue
            items.append({
                "lot_id": lot["id"], "sku": sku, "display_name": row.get("display_name"),
                "warehouse": lot["warehouse"], "lot_code": lot.get("lot_code"),
                "expiry_date": lot["expiry_date"].isoformat(), "days_left": lot["days_left"],
                "expired": lot["expired"], "quantity_left": round(float(lot["remaining"]), 4),
                "sold_before_expiry": lot["sold_before_expiry"], "at_risk": lot["at_risk"],
                "unit_cost": float(unit_cost) if unit_cost is not None else None,
                "value_at_risk": (round(lot["at_risk"] * float(unit_cost), 2)
                                  if unit_cost is not None else None),
                "demand_known": demand is not None,
            })
    items.sort(key=lambda i: (i["value_at_risk"] is None, -(i["value_at_risk"] or 0),
                              i["days_left"], i["sku"]))
    return {"items": items, "summary": math_.risk_summary(items), "tracked_skus": len(lots)}


# ── Daily bell alerts ────────────────────────────────────────────────────────

def due_lead(days_left: int, sent: set[int]) -> Optional[int]:
    """The threshold to alert at, or None. The tightest crossed threshold not
    yet raised: a lot found at 5 days alerts at 7 once, not at 30 as well."""
    crossed = [lead for lead in ALERT_LEAD_DAYS if days_left <= lead]
    if not crossed:
        return None
    tightest = min(crossed)
    return None if tightest in sent or any(s <= tightest for s in sent) else tightest


def alert_expiring_lots(tenant_id: Optional[str] = None, today: Optional[date] = None) -> dict:
    """Raise `inventory.lot_expiring` for every lot with stock left that is
    within an alert threshold of its expiry date. Idempotent: the event row is
    the record that a threshold was raised for a lot."""
    today = today or clock.now().date()
    horizon = max(ALERT_LEAD_DAYS)
    clause, params = "", [today, horizon]
    if tenant_id:
        clause, params = "AND tenant_id = %s", [today, horizon, tenant_id]
    tenants = [r["tenant_id"] for r in query(
        f"""SELECT DISTINCT tenant_id FROM inventory_lots
             WHERE expiry_date <= %s::date + %s::int {clause}""", tuple(params))]
    summary = {"tenants": len(tenants), "alerted": 0, "failed": 0}
    for tid in tenants:
        try:
            summary["alerted"] += _alert_tenant(tid, today)
        except Exception as e:  # noqa: BLE001 - one tenant must not stop the pass
            summary["failed"] += 1
            log.error("Lot expiry alert failed tenant=%s: %s", tid, e, exc_info=True)
    return summary


def _alert_tenant(tenant_id: str, today: date) -> int:
    lots = status_lots(tenant_id)
    stock_by_sku: dict[str, float] = {}
    for r in query("SELECT sku, current_stock FROM inventory_stock WHERE tenant_id = %s", (tenant_id,)):
        stock_by_sku[r["sku"]] = stock_by_sku.get(r["sku"], 0.0) + float(r["current_stock"] or 0)
    raised = 0
    for sku, sku_lots in lots.items():
        for lot in math_.effective_lots(sku_lots, stock_by_sku.get(sku, 0.0)):
            days_left = (lot["expiry_date"] - today).days
            if days_left > max(ALERT_LEAD_DAYS):
                continue
            with transaction() as conn:
                query_one("SELECT pg_advisory_xact_lock(hashtext(%s)) AS locked",
                          (f"lot_expiry_alert:{tenant_id}:{lot['id']}",), conn=conn)
                sent = {int((r.get("context") or {}).get("lead_days"))
                        for r in query(
                            "SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                            "AND resource = %s", (tenant_id, ALERT_ACTION, lot["id"]), conn=conn)
                        if (r.get("context") or {}).get("lead_days") is not None}
                lead = due_lead(days_left, sent)
                if lead is None:
                    continue
                record_event(
                    tenant_id, SYSTEM_USER, ALERT_ACTION, resource=lot["id"],
                    reason="lot_expiring" if days_left > 0 else "lot_expired",
                    reason_params={"sku": sku, "days_left": days_left},
                    details={"sku": sku, "lot_code": lot.get("lot_code"),
                             "expiry_date": lot["expiry_date"].isoformat(), "days_left": days_left,
                             "lead_days": lead, "quantity": round(float(lot["remaining"]), 4)})
                raised += 1
    return raised


def run_daily_lot_expiry_alerts() -> dict:
    summary = alert_expiring_lots()
    log.info("Lot expiry alerts: %s", summary)
    return summary
