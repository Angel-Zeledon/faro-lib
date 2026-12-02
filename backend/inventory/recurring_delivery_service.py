"""Recurring delivery schedules: terms, materialisation and presentation.

A schedule is a standing instruction on a corporate contract: "`quantity` units
of `sku` for `customer` every week / fortnight / half month / month from
`start_date` to `end_date`", with a weekday or day-of-month rule and optional
holidays. The materialiser turns it into ordinary, contract-locked
`committed_demand` rows for a rolling horizon. The date rules are
`recurring_delivery_dates.py`; the schema is `recurring_delivery_migrations.py`.

Rules that keep it honest (the same ones blanket contracts follow in
`supply_contract_service.py`):

1. **Ordinary commitments.** A row is a plain `committed_demand` row with
   `source = 'contract'`, `contract_id = contract_root_id = <schedule id>` and
   `contract_release_date = <nominal date>`. The planning maths, the at-risk
   check and the assistant see it through the code path they already use, and
   the existing lock (sku, warehouse, customer, probability and the on-top flag
   cannot be edited on the row) applies.
2. **Idempotent.** One live row per schedule, SKU and nominal date, backed by
   the partial unique index; every insert is `ON CONFLICT DO NOTHING`.
3. **Only the future is revised.** An edit rewrites or withdraws a row only when
   it is still `open` and its delivery date is today or later. Fulfilled and
   cancelled rows, withdrawn rows and past (overdue) rows are history and are
   never touched; they still hold their nominal date's slot.
4. **Withdraw, never delete.** A row the schedule no longer wants is cancelled
   and stamped `contract_withdrawn_at`; the stamp frees its slot, so resuming
   the schedule materialises it again.
5. **Nothing past today.** Only deliveries from today on are created.
6. **Failures are visible.** The periodic pass records each schedule's failure
   on the schedule row and reports the pass `failed` in `/health`.
"""

from __future__ import annotations

import json
import logging
import math
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import psycopg2.extras

from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import recurring_delivery_dates as rdd
from backend.inventory.supply_contract_service import _add_months
from backend.workers import loop_state

log = logging.getLogger(__name__)

STATUSES = ("active", "paused", "cancelled")
MAX_CUSTOMER_LENGTH = 200
MAX_REFERENCE_LENGTH = 100
MAX_NOTE_LENGTH = 300
MAX_SKU_LENGTH = 200
MAX_QUANTITY = 1e9
MAX_YEARS = 10
MAX_HOLIDAYS = 50
MAX_PREVIEW_ROWS = 200
MAX_DELIVERY_ROWS = 1000
DEFAULT_HORIZON_DAYS = 180
HORIZON_REVIEW_MARGIN_DAYS = 60
MAX_HORIZON_DAYS = 730

COLUMNS = """id, tenant_id, customer, reference, sku, warehouse_id, quantity, frequency, weekday,
    day_of_month, start_date, end_date, holiday_dates, avoid_weekends, shift_rule, horizon_days,
    on_top_of_base, note, status, revision, created_by, created_at, updated_at,
    last_materialised_at, last_materialise_error"""


def today() -> date:
    """The server's local date (the same clock the contract service reads)."""
    return date.today()


def _err(code: str, message: str, http_status: int, **params: Any) -> AppError:
    return AppError(code, message, status_code=http_status, params=params)


def not_found() -> AppError:
    return _err("recurring_delivery_not_found", "Recurring delivery not found", 404)


# ── Terms: parsing and validation ────────────────────────────────────────────

def _as_date(value: Optional[str], field: str) -> date:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        raise _err("date_invalid_iso", f"{field} must be an ISO date (YYYY-MM-DD)", 422,
                   field=field) from None


def _int_field(raw: Any, name: str, lo: int, hi: int) -> Optional[int]:
    """An optional integer in `[lo, hi]`; anything else (a float, a string, a
    bool) is refused with a code the screen renders."""
    if raw is None:
        return None
    if isinstance(raw, int) and not isinstance(raw, bool) and lo <= raw <= hi:
        return raw
    raise _err("recurring_delivery_field_invalid", "A number is out of range", 422,
               field=name, min=lo, max=hi)


def _compact(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def parse_terms(raw: dict, on: date) -> dict:
    """The validated terms of a schedule (create, preview and edit share them).

    `raw` is the body with the fields pydantic already checked (types, lengths,
    quantity range) plus `weekday`, `day_of_month`, `horizon_days` and
    `holiday_dates` exactly as sent. Returns the stored shape plus `spec`."""
    customer = (raw["customer"] or "").strip()
    if not customer:
        raise _err("recurring_delivery_customer_required", "Name the customer", 422)
    sku = (raw["sku"] or "").strip()
    if not sku:
        raise _err("recurring_delivery_sku_required", "Choose a product", 422)
    quantity = float(raw["quantity"])
    frequency = raw["frequency"]
    if frequency not in rdd.FREQUENCIES:
        raise _err("recurring_delivery_frequency_invalid",
                   "The frequency must be weekly, fortnightly, semimonthly or monthly", 422,
                   frequency=frequency[:20])
    weekday = _int_field(raw.get("weekday"), "weekday", 0, 6)
    day_of_month = _int_field(raw.get("day_of_month"), "day_of_month", 1, 31)
    if frequency in ("weekly", "fortnightly"):
        if weekday is None:
            raise _err("recurring_delivery_weekday_required",
                       "Choose the weekday of the delivery", 422, frequency=frequency)
        day_of_month = None
    elif frequency == "monthly":
        if day_of_month is None:
            raise _err("recurring_delivery_day_of_month_required",
                       "Choose the day of the month of the delivery", 422)
        weekday = None
    else:
        weekday = day_of_month = None

    start = _as_date(raw["start_date"], "start_date")
    end = _as_date(raw["end_date"], "end_date")
    if end < start:
        raise _err("recurring_delivery_period_invalid", "The schedule ends before it starts", 422,
                   start_date=start.isoformat(), end_date=end.isoformat())
    if end > _add_months(start, 12 * MAX_YEARS) or start > _add_months(on, 12 * MAX_YEARS):
        raise _err("recurring_delivery_period_too_long", "A schedule is limited to ten years", 422,
                   years=MAX_YEARS)
    if end < on:
        raise _err("recurring_delivery_period_ended", "The schedule has already ended", 422,
                   end_date=end.isoformat())

    holidays: set[date] = set()
    items = raw.get("holiday_dates")
    if items is None:
        pass
    elif isinstance(items, list):
        if len(items) > MAX_HOLIDAYS:
            raise _err("recurring_delivery_too_many_holidays", "At most 50 holidays can be listed",
                       422, max=MAX_HOLIDAYS)
        for item in items:
            d = None
            if isinstance(item, str):
                try:
                    d = date.fromisoformat(item[:10])
                except ValueError:
                    d = None
            if d is None:
                raise _err("recurring_delivery_holiday_invalid",
                           "A holiday needs a valid date (YYYY-MM-DD)", 422,
                           value=_compact(item)[:40])
            holidays.add(d)
    else:
        raise _err("recurring_delivery_holiday_invalid",
                   "A holiday needs a valid date (YYYY-MM-DD)", 422, value="")

    avoid_weekends = bool(raw.get("avoid_weekends"))
    if avoid_weekends and frequency in ("weekly", "fortnightly"):
        raise _err("recurring_delivery_weekend_rule_invalid",
                   "Avoiding weekends only applies to monthly and semimonthly schedules; "
                   "pick a weekday instead", 422, frequency=frequency)
    shift_rule = raw.get("shift_rule")
    shift_rule = "after" if shift_rule is None else shift_rule
    if shift_rule not in rdd.SHIFT_RULES:
        raise _err("recurring_delivery_shift_rule_invalid",
                   "The holiday rule must be skip, before or after", 422, shift_rule=shift_rule[:20])
    horizon = _int_field(raw.get("horizon_days"), "horizon_days", 1, 730)
    horizon = DEFAULT_HORIZON_DAYS if horizon is None else horizon

    spec = {"frequency": frequency, "weekday": weekday, "day_of_month": day_of_month,
            "start_date": start, "end_date": end, "holiday_dates": sorted(holidays),
            "avoid_weekends": avoid_weekends, "shift_rule": shift_rule}
    if not rdd.nominal_dates(spec, start, end):
        raise _err("recurring_delivery_no_deliveries", "The period and rule produce no delivery", 422)
    on_top = raw.get("on_top_of_base")
    return {
        "customer": customer,
        "reference": ((raw.get("reference") or "").strip() or None),
        "sku": sku,
        "warehouse_id": ((raw.get("warehouse_id") or "").strip() or None),
        "quantity": quantity,
        "spec": spec,
        "frequency": frequency,
        "horizon_days": horizon,
        "on_top_of_base": True if on_top is None else bool(on_top),
        "note": ((raw.get("note") or "").strip() or None),
    }


# ── Warehouse scope ──────────────────────────────────────────────────────────

def visible(allowed: Optional[frozenset], warehouse_id: Optional[str]) -> bool:
    if allowed is None:
        return True
    return bool(warehouse_id) and warehouse_id in allowed


def require_writable_warehouse(tenant_id: str, allowed: Optional[frozenset],
                               warehouse_id: Optional[str]) -> None:
    if allowed is None:
        return
    from backend.auth import warehouse_scope as wscope
    if not warehouse_id:
        raise _err("recurring_delivery_warehouse_required",
                   "A user limited to some warehouses must assign the schedule to one of them.", 422)
    if warehouse_id not in allowed:
        row = query_one("SELECT name FROM warehouses WHERE id = %s AND tenant_id = %s",
                        (warehouse_id, tenant_id))
        raise wscope.denied(row["name"] if row else warehouse_id)


def check_warehouse(tenant_id: str, warehouse_id: Optional[str]) -> None:
    if warehouse_id is None:
        return
    if query_one("SELECT id FROM warehouses WHERE id = %s AND tenant_id = %s",
                 (warehouse_id, tenant_id)) is None:
        raise _err("recurring_delivery_warehouse_unknown", "That warehouse does not exist", 404,
                   warehouse_id=warehouse_id)


# ── Stored schedules ─────────────────────────────────────────────────────────

def _holidays(raw: Any) -> list[date]:
    out = set()
    for v in raw or []:
        if isinstance(v, str):
            try:
                out.add(date.fromisoformat(v))
            except ValueError:
                continue
    return sorted(out)


def spec_of(row: dict) -> dict:
    return {"frequency": row["frequency"], "weekday": row["weekday"],
            "day_of_month": row["day_of_month"], "start_date": row["start_date"],
            "end_date": row["end_date"], "holiday_dates": _holidays(row["holiday_dates"]),
            "avoid_weekends": bool(row["avoid_weekends"]), "shift_rule": row["shift_rule"]}


def load(tenant_id: str, schedule_id: str, conn=None, lock: bool = False) -> Optional[dict]:
    return query_one(
        f"SELECT {COLUMNS} FROM recurring_delivery_schedules WHERE tenant_id = %s AND id = %s"
        f"{' FOR UPDATE' if lock else ''}", (tenant_id, schedule_id), conn=conn)


def get_schedule(tenant_id: str, allowed: Optional[frozenset], schedule_id: str) -> dict:
    s = load(tenant_id, schedule_id)
    if s is None or not visible(allowed, s["warehouse_id"]):
        raise not_found()
    return s


# ── Horizon and the dates wanted ─────────────────────────────────────────────

def horizon_for(own_days: int, longest_lead_days: float) -> int:
    """How far ahead rows are materialised: at least the schedule's own horizon,
    and always the longest lead time of its SKU plus a review margin. A delivery
    the protection interval can see but that was not materialised yet would be
    under-bought, silently. Capped so a typo'd lead time cannot dump years of
    deliveries into the ledger."""
    lead = max(0.0, float(longest_lead_days)) if math.isfinite(float(longest_lead_days)) else 0.0
    want = max(int(own_days), math.ceil(lead) + HORIZON_REVIEW_MARGIN_DAYS)
    return min(MAX_HORIZON_DAYS, want)


def longest_lead(tenant_id: str, sku: str) -> float:
    row = query_one(
        """SELECT GREATEST(
                COALESCE((SELECT MAX(lead_time_days) FROM inventory_stock
                           WHERE tenant_id = %s AND sku = %s), 0),
                COALESCE((SELECT MAX(lead_time_days) FROM sku_suppliers
                           WHERE tenant_id = %s AND sku = %s), 0))::float8 AS lead""",
        (tenant_id, sku, tenant_id, sku))
    return float(row["lead"] or 0.0) if row else 0.0


def effective_horizon(s: dict) -> int:
    return horizon_for(s["horizon_days"], longest_lead(s["tenant_id"], s["sku"]))


def wanted(s: dict, on: date, horizon: int) -> list[tuple[date, date]]:
    """`(nominal, delivery)` wanted: delivery dates in `[on, on + horizon]`."""
    return rdd.occurrences(spec_of(s), on, on + timedelta(days=horizon))


# ── Materialising ────────────────────────────────────────────────────────────

_INSERT_ROW = """
    INSERT INTO committed_demand
        (tenant_id, sku, warehouse_id, delivery_date, quantity, customer,
         probability, on_top_of_base, note, created_by, source, contract_id,
         contract_root_id, contract_release_date)
    VALUES (%s, %s, %s, %s, %s, %s, 1.0, %s, %s, %s, 'contract', %s, %s, %s)
    ON CONFLICT (tenant_id, contract_root_id, sku, contract_release_date)
        WHERE contract_root_id IS NOT NULL AND contract_withdrawn_at IS NULL
    DO NOTHING
    RETURNING id"""


def _row_note(s: dict) -> Optional[str]:
    return s["reference"] or None


def _insert_missing(conn, s: dict, want: list[tuple[date, date]], existing: set) -> int:
    created = 0
    for nominal, delivery in want:
        if nominal in existing:
            continue
        got = query_one(_INSERT_ROW, (s["tenant_id"], s["sku"], s["warehouse_id"], delivery,
                                      s["quantity"], s["customer"], s["on_top_of_base"],
                                      _row_note(s), s["created_by"], s["id"], s["id"], nominal),
                        conn=conn)
        if got is not None:
            created += 1
    return created


def _live_keys(conn, s: dict) -> set:
    rows = query(
        """SELECT contract_release_date FROM committed_demand
            WHERE tenant_id = %s AND contract_root_id = %s AND contract_withdrawn_at IS NULL
              AND contract_release_date IS NOT NULL""", (s["tenant_id"], s["id"]), conn=conn)
    return {r["contract_release_date"] for r in rows}


def fill(conn, s: dict, on: date, horizon: int) -> dict:
    """The periodic pass for one schedule: insert the commitments it is owed and
    does not have. Never updates or withdraws anything. A no-op unless active."""
    if s["status"] != "active":
        return {"created": 0, "updated": 0, "withdrawn": 0}
    existing = _live_keys(conn, s)
    created = _insert_missing(conn, s, wanted(s, on, horizon), existing)
    return {"created": created, "updated": 0, "withdrawn": 0}


def revise(conn, s: dict, on: date, horizon: int) -> dict:
    """After an edit, a pause or a cancel: bring the future, still-open rows in
    line with the schedule, then fill what is missing. Runs inside the
    transaction that saved the schedule, with its row locked."""
    rows = query(
        """SELECT id, contract_release_date, delivery_date, quantity, customer, warehouse_id,
                  on_top_of_base, note, status
             FROM committed_demand
            WHERE tenant_id = %s AND contract_root_id = %s AND contract_withdrawn_at IS NULL
            FOR UPDATE""", (s["tenant_id"], s["id"]), conn=conn)
    active = s["status"] == "active"
    want_list = wanted(s, on, horizon) if active else []
    want = {nominal: delivery for nominal, delivery in want_list}
    note = _row_note(s)
    out = {"created": 0, "updated": 0, "withdrawn": 0}
    keys: set = set()
    for r in rows:
        nominal = r["contract_release_date"]
        if nominal is not None:
            keys.add(nominal)
        # History is never touched: only an open row dated today or later.
        if r["status"] != "open" or r["delivery_date"] < on:
            continue
        new_delivery = want.get(nominal) if nominal is not None else None
        if new_delivery is not None:
            same = (new_delivery == r["delivery_date"]
                    and abs(float(r["quantity"]) - s["quantity"]) < sys.float_info.epsilon
                    and r["customer"] == s["customer"]
                    and r["warehouse_id"] == s["warehouse_id"]
                    and bool(r["on_top_of_base"]) == s["on_top_of_base"]
                    and r["note"] == note)
            if not same:
                done = query(
                    """UPDATE committed_demand
                          SET delivery_date = %s, quantity = %s, customer = %s, warehouse_id = %s,
                              on_top_of_base = %s, note = %s, updated_at = NOW()
                        WHERE id = %s AND tenant_id = %s AND status = 'open'
                          AND contract_withdrawn_at IS NULL RETURNING id""",
                    (new_delivery, s["quantity"], s["customer"], s["warehouse_id"],
                     s["on_top_of_base"], note, r["id"], s["tenant_id"]), conn=conn)
                out["updated"] += len(done)
        else:
            done = query(
                """UPDATE committed_demand
                      SET status = 'cancelled', contract_withdrawn_at = NOW(),
                          status_changed_by = %s, status_changed_at = NOW(), updated_at = NOW()
                    WHERE id = %s AND tenant_id = %s AND status = 'open'
                      AND contract_withdrawn_at IS NULL RETURNING id""",
                (s["created_by"], r["id"], s["tenant_id"]), conn=conn)
            if done:
                out["withdrawn"] += 1
                if nominal is not None:
                    keys.discard(nominal)           # its slot is free again
    if active:
        out["created"] = _insert_missing(conn, s, want_list, keys)
    return out


# ── The periodic pass ────────────────────────────────────────────────────────

def _one_schedule(tenant_id: str, schedule_id: str, on: date) -> int:
    with transaction() as conn:
        s = load(tenant_id, schedule_id, conn=conn, lock=True)
        if s is None:
            return 0
        horizon = horizon_for(s["horizon_days"], longest_lead(s["tenant_id"], s["sku"]))
        outcome = fill(conn, s, on, horizon)
        query("""UPDATE recurring_delivery_schedules
                    SET last_materialised_at = NOW(), last_materialise_error = NULL
                  WHERE tenant_id = %s AND id = %s""", (tenant_id, schedule_id), conn=conn)
    return outcome["created"]


def run_pass(tenant_id: Optional[str] = None, on: Optional[date] = None) -> dict:
    """Materialise every active schedule (of one tenant, or all). One transaction
    per schedule, so one failure never stops the others; each failure is logged,
    stored on the schedule row (`last_materialise_error`) and counted."""
    on = on or today()
    targets = query(
        """SELECT tenant_id, id FROM recurring_delivery_schedules
            WHERE status = 'active' AND end_date >= %s AND (%s::text IS NULL OR tenant_id = %s)
            ORDER BY tenant_id, id""", (on, tenant_id, tenant_id))
    summary = {"schedules": len(targets), "created": 0, "failed": 0}
    for t in targets:
        try:
            summary["created"] += _one_schedule(t["tenant_id"], t["id"], on)
        except Exception as e:  # noqa: BLE001 - one schedule must not stop the pass
            summary["failed"] += 1
            log.error("Recurring delivery materialisation failed tenant=%s schedule=%s: %s",
                      t["tenant_id"], t["id"], e, exc_info=True)
            try:
                query("""UPDATE recurring_delivery_schedules SET last_materialise_error = %s
                          WHERE tenant_id = %s AND id = %s""",
                      (str(e)[:300], t["tenant_id"], t["id"]))
            except Exception:  # noqa: BLE001
                log.exception("Could not record the materialisation failure")
    return summary


def run_daily_recurring_materialisation() -> dict:
    """The daily pass of the 08:00 UTC loop, recorded under the loop name
    `recurring_deliveries` so `/health` shows a pass that stopped."""
    boundary = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    try:
        summary = run_pass()
    except Exception as e:  # noqa: BLE001
        loop_state.mark_run(loop_state.RECURRING_DELIVERIES, boundary,
                            status=loop_state.STATUS_FAILED, error=str(e)[:300])
        raise
    if summary["failed"]:
        loop_state.mark_run(
            loop_state.RECURRING_DELIVERIES, boundary, status=loop_state.STATUS_FAILED,
            error=f"{summary['failed']} of {summary['schedules']} schedules failed to materialise")
    else:
        loop_state.mark_run(loop_state.RECURRING_DELIVERIES, boundary)
    log.info("Recurring delivery materialisation: %s", summary)
    return summary


# ── Presenting ───────────────────────────────────────────────────────────────

def _round4(x: float) -> float:
    return round(x * 10000.0) / 10000.0


def _live_rows(tenant_id: str, ids: list[str]) -> dict[str, list[dict]]:
    rows = query(
        """SELECT id, contract_root_id, contract_release_date, delivery_date, quantity, status
             FROM committed_demand
            WHERE tenant_id = %s AND contract_root_id = ANY(%s) AND contract_withdrawn_at IS NULL
            ORDER BY delivery_date, id""", (tenant_id, ids))
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(r["contract_root_id"], []).append(r)
    return out


def _present(s: dict, rows: list[dict], on: date, horizon: int, warehouse_name: Optional[str],
             with_rows: bool) -> dict:
    open_n = overdue = fulfilled = cancelled = 0
    open_units = delivered = 0.0
    nxt: Optional[tuple[date, float]] = None
    keys: set = set()
    for r in rows:
        if r["contract_release_date"] is not None:
            keys.add(r["contract_release_date"])
        q = float(r["quantity"])
        if r["status"] == "open":
            open_n += 1
            open_units += q
            if r["delivery_date"] < on:
                overdue += 1
            elif nxt is None or r["delivery_date"] < nxt[0]:
                nxt = (r["delivery_date"], q)
        elif r["status"] == "fulfilled":
            fulfilled += 1
            delivered += q
        else:
            cancelled += 1
    # Deliveries the schedule is owed inside its horizon and does not hold yet:
    # non-zero means the materialiser is behind (never hidden).
    missing = (len([1 for nominal, _ in wanted(s, on, horizon) if nominal not in keys])
               if s["status"] == "active" else 0)
    out = {
        "id": s["id"], "customer": s["customer"], "reference": s["reference"], "sku": s["sku"],
        "warehouse_id": s["warehouse_id"], "warehouse_name": warehouse_name,
        "quantity": float(s["quantity"]), "frequency": s["frequency"],
        "weekday": s["weekday"], "day_of_month": s["day_of_month"],
        "start_date": s["start_date"].isoformat(), "end_date": s["end_date"].isoformat(),
        "holiday_dates": [d.isoformat() for d in _holidays(s["holiday_dates"])],
        "avoid_weekends": bool(s["avoid_weekends"]), "shift_rule": s["shift_rule"],
        "horizon_days": s["horizon_days"], "effective_horizon_days": horizon,
        "on_top_of_base": bool(s["on_top_of_base"]), "note": s["note"], "status": s["status"],
        "revision": s["revision"], "created_by": s["created_by"],
        "created_at": s["created_at"], "updated_at": s["updated_at"],
        "last_materialised_at": s["last_materialised_at"],
        "last_materialise_error": s["last_materialise_error"],
        "period_ended": s["end_date"] < on,
        "progress": {
            "open": open_n, "open_units": _round4(open_units), "fulfilled": fulfilled,
            "delivered_units": _round4(delivered), "cancelled": cancelled, "overdue": overdue,
            "missing": missing,
            "next_delivery": (None if nxt is None
                              else {"date": nxt[0].isoformat(), "quantity": nxt[1]}),
        },
    }
    if with_rows:
        out["deliveries"] = [{
            "id": r["id"],
            "nominal_date": None if r["contract_release_date"] is None else r["contract_release_date"].isoformat(),
            "delivery_date": r["delivery_date"].isoformat(),
            "quantity": float(r["quantity"]), "status": r["status"],
        } for r in rows[:MAX_DELIVERY_ROWS]]
    return out


def present_many(tenant_id: str, schedules: list[dict], with_rows: bool) -> list[dict]:
    """Present schedules with their rows, timestamps and warehouse names."""
    if not schedules:
        return []
    ids = [s["id"] for s in schedules]
    rows = _live_rows(tenant_id, ids)
    names = {r["id"]: r["warehouse_name"] for r in query(
        """SELECT s.id, w.name AS warehouse_name
             FROM recurring_delivery_schedules s
             LEFT JOIN warehouses w ON w.id = s.warehouse_id AND w.tenant_id = s.tenant_id
            WHERE s.tenant_id = %s AND s.id = ANY(%s)""", (tenant_id, ids))}
    on = today()
    return [_present(s, rows.get(s["id"], []), on, effective_horizon(s), names.get(s["id"]),
                     with_rows) for s in schedules]


def list_schedules(tenant_id: str, allowed: Optional[frozenset], status: Optional[str]) -> dict:
    if status and status not in STATUSES:
        raise _err("recurring_delivery_status_invalid", "Unknown status", 422, status=status[:20])
    rows = query(
        f"""SELECT {COLUMNS} FROM recurring_delivery_schedules
             WHERE tenant_id = %s AND (%s::text IS NULL OR status = %s)
             ORDER BY start_date, created_at, id""", (tenant_id, status or None, status or None))
    schedules = [r for r in rows if visible(allowed, r["warehouse_id"])]
    return {"statuses": list(STATUSES), "items": present_many(tenant_id, schedules, False)}


def get_one(tenant_id: str, allowed: Optional[frozenset], schedule_id: str) -> dict:
    s = get_schedule(tenant_id, allowed, schedule_id)
    return present_many(tenant_id, [s], True)[0]


def preview(t: dict) -> dict:
    """The dates a set of terms produces. Writes nothing and reads no stored row."""
    spec = t["spec"]
    pad = timedelta(days=rdd.SHIFT_PAD_DAYS)
    allr = rdd.occurrences(spec, spec["start_date"] - pad, spec["end_date"] + pad)
    nominal = len(rdd.nominal_dates(spec, spec["start_date"], spec["end_date"]))
    t0 = today()
    items = [{"nominal_date": n.isoformat(), "delivery_date": d.isoformat(),
              "shifted": n != d, "past": d < t0} for n, d in allr[:MAX_PREVIEW_ROWS]]
    return {"deliveries": items, "total": len(allr), "truncated": len(allr) > MAX_PREVIEW_ROWS,
            "skipped": max(nominal - len(allr), 0), "quantity": t["quantity"],
            "total_units": _round4(t["quantity"] * len(allr))}


# ── Writes ───────────────────────────────────────────────────────────────────

def event_details(s: dict) -> dict:
    return {"customer": s["customer"], "sku": s["sku"], "quantity": s["quantity"],
            "frequency": s["frequency"], "revision": s["revision"], "status": s["status"]}


def _holiday_json(t: dict) -> psycopg2.extras.Json:
    return psycopg2.extras.Json([d.isoformat() for d in t["spec"]["holiday_dates"]])


def create(tenant_id: str, user_id: str, allowed: Optional[frozenset], t: dict) -> tuple[dict, dict]:
    """Returns (stored schedule, outcome)."""
    require_writable_warehouse(tenant_id, allowed, t["warehouse_id"])
    check_warehouse(tenant_id, t["warehouse_id"])
    schedule_id = "rds_" + uuid.uuid4().hex[:12]
    horizon = horizon_for(t["horizon_days"], longest_lead(tenant_id, t["sku"]))
    spec = t["spec"]
    with transaction() as conn:
        query("""INSERT INTO recurring_delivery_schedules
                    (id, tenant_id, customer, reference, sku, warehouse_id, quantity, frequency,
                     weekday, day_of_month, start_date, end_date, holiday_dates, avoid_weekends,
                     shift_rule, horizon_days, on_top_of_base, note, status, revision, created_by)
                 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                         'active', 1, %s)""",
              (schedule_id, tenant_id, t["customer"], t["reference"], t["sku"], t["warehouse_id"],
               t["quantity"], t["frequency"], spec["weekday"], spec["day_of_month"],
               spec["start_date"], spec["end_date"], _holiday_json(t), spec["avoid_weekends"],
               spec["shift_rule"], t["horizon_days"], t["on_top_of_base"], t["note"], user_id),
              conn=conn)
        s = load(tenant_id, schedule_id, conn=conn, lock=True)
        outcome = fill(conn, s, today(), horizon)
        query("UPDATE recurring_delivery_schedules SET last_materialised_at = NOW() "
              "WHERE tenant_id = %s AND id = %s", (tenant_id, schedule_id), conn=conn)
    return s, outcome


def stale(current: int) -> AppError:
    return _err("recurring_delivery_stale",
                "Somebody changed this schedule meanwhile; reload it and try again", 409,
                revision=current)


def update(tenant_id: str, allowed: Optional[frozenset], schedule_id: str, expected: int,
           t: dict) -> tuple[dict, dict]:
    # The schedule must be one the caller may see before anything else is said.
    current = get_schedule(tenant_id, allowed, schedule_id)
    require_writable_warehouse(tenant_id, allowed, t["warehouse_id"])
    check_warehouse(tenant_id, t["warehouse_id"])
    if t["sku"] != current["sku"]:
        raise _err("recurring_delivery_sku_locked",
                   "The product of a schedule cannot change; cancel it and create another", 409)
    horizon = horizon_for(t["horizon_days"], longest_lead(tenant_id, t["sku"]))
    spec = t["spec"]
    with transaction() as conn:
        locked = load(tenant_id, schedule_id, conn=conn, lock=True)
        if locked is None:
            raise not_found()
        if locked["revision"] != expected:
            raise stale(locked["revision"])
        if locked["status"] == "cancelled":
            raise _err("recurring_delivery_final", "A cancelled schedule can no longer be changed",
                       409, status=locked["status"])
        query("""UPDATE recurring_delivery_schedules
                    SET customer = %s, reference = %s, warehouse_id = %s, quantity = %s,
                        frequency = %s, weekday = %s, day_of_month = %s, start_date = %s,
                        end_date = %s, holiday_dates = %s, avoid_weekends = %s, shift_rule = %s,
                        horizon_days = %s, on_top_of_base = %s, note = %s,
                        revision = revision + 1, updated_at = NOW()
                  WHERE tenant_id = %s AND id = %s""",
              (t["customer"], t["reference"], t["warehouse_id"], t["quantity"], t["frequency"],
               spec["weekday"], spec["day_of_month"], spec["start_date"], spec["end_date"],
               _holiday_json(t), spec["avoid_weekends"], spec["shift_rule"], t["horizon_days"],
               t["on_top_of_base"], t["note"], tenant_id, schedule_id), conn=conn)
        s = load(tenant_id, schedule_id, conn=conn)
        outcome = revise(conn, s, today(), horizon)
        query("""UPDATE recurring_delivery_schedules
                    SET last_materialised_at = NOW(), last_materialise_error = NULL
                  WHERE tenant_id = %s AND id = %s""", (tenant_id, schedule_id), conn=conn)
    return s, outcome


def transition_allowed(src: str, dst: str) -> bool:
    """Which status a schedule may move to from each status. Cancelled is final."""
    return (src, dst) in (("active", "paused"), ("active", "cancelled"),
                          ("paused", "active"), ("paused", "cancelled"))


def set_status(tenant_id: str, allowed: Optional[frozenset], schedule_id: str, expected: int,
               status: str) -> tuple[dict, dict]:
    if status not in STATUSES:
        raise _err("recurring_delivery_status_invalid", "Unknown status", 422, status=status[:20])
    current = get_schedule(tenant_id, allowed, schedule_id)
    require_writable_warehouse(tenant_id, allowed, current["warehouse_id"])
    horizon = effective_horizon(current)
    with transaction() as conn:
        locked = load(tenant_id, schedule_id, conn=conn, lock=True)
        if locked is None:
            raise not_found()
        if locked["revision"] != expected:
            raise stale(locked["revision"])
        if not transition_allowed(locked["status"], status):
            raise _err("recurring_delivery_transition_invalid",
                       "A schedule cannot move to that status from its current one", 409,
                       **{"from": locked["status"], "to": status})
        query("UPDATE recurring_delivery_schedules SET status = %s, revision = revision + 1, "
              "updated_at = NOW() WHERE tenant_id = %s AND id = %s",
              (status, tenant_id, schedule_id), conn=conn)
        s = load(tenant_id, schedule_id, conn=conn)
        outcome = revise(conn, s, today(), horizon)
        if s["status"] == "active":
            query("""UPDATE recurring_delivery_schedules
                        SET last_materialised_at = NOW(), last_materialise_error = NULL
                      WHERE tenant_id = %s AND id = %s""", (tenant_id, schedule_id), conn=conn)
    return s, outcome


def outcome_json(o: dict) -> dict:
    return {"materialised": o["created"], "updated": o["updated"], "withdrawn": o["withdrawn"]}
