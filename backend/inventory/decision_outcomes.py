"""
Decision quality: every purchase decision scored against what happened
(stability.md §17(b) — "the quantity the money rides on is never scored").

/precision grades the forecast period by period. The buyer is exposed to
something else: the ORDER. One ordered SKU on one purchase order is one
decision, and this module asks it the three questions the buyer actually lives
with once the order has arrived:

  1. Did the stock last until the order arrived? A lead-time stockout is any
     recorded tenant-wide stock level at or below zero strictly between the
     moment the order was placed and the moment it was completed, or a
     reception that found the shelf already at zero. The share of decisions
     WITHOUT one is the achieved cycle service level — the very quantity the
     safety stock's `z` promises — and it is set next to the service level the
     recommendation promised that day.
  2. Was the quantity right? The tenant-wide stock right after the order was
     completed, in weeks of the daily demand the plan was using when the order
     was placed. It counts as over-bought when that cover reaches the semáforo's
     own SOBRESTOCK boundary for the SKU (`signal_thresholds`).
  3. Did the supplier deliver on time? Completed within the lead time the plan
     assumed that day, plus the same grace day count the supplier fill rate
     uses (`reception_service.FILL_RATE_GRACE_DAYS`).

Everything is read, nothing is estimated:

  * the plan of the day — demand rate, lead time, reorder point, and (from the
    day `decision_outcome_migrations` shipped) the promised service level and
    the ABC class — is the `inventory_recommendation_log` row of the order day,
    or of the latest day up to `CONTEXT_LOOKBACK_DAYS` before it. A decision
    with no such row has no plan to judge it against, and says so;
  * stock levels are `inventory_snapshots` (through `tenant_wide_history`, the
    one carried-forward per-day reader) and `po_reception_stock_events`;
  * a decision whose order has not been completed is OPEN, never scored, so a
    late success cannot be counted as a failure nor an early read as a success.

A completed decision with no stock reading inside its lead time is UNMEASURED,
not a success: an empty shelf nobody counted is not a full one. The one
exception is a reception that itself found the stock at or below zero — that
IS a reading, and it is a stockout.

No counterfactual here ("what you would have gained by following the
recommendation"): that is a different question with its own owner.
"""
from __future__ import annotations

import statistics
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from backend.db.connection import query, query_one
from backend.inventory import signal_thresholds as sig_th
from backend.inventory.reception_service import FILL_RATE_GRACE_DAYS

# How far back from the order day the plan of the day may be looked up. The
# log is written on the first look of each day; a buyer who ordered on a day
# nobody opened the semáforo still decided on the last thing it said, but a
# reading older than a week is not the plan this order came from.
CONTEXT_LOOKBACK_DAYS = 7

# PO line statuses that are an order (rejected lines are not a decision to buy).
_ORDERED = ("approved", "modified")

# Rows returned per breakdown table. The summary always covers everything.
MAX_GROUP_ROWS = 200

_DAYS_PER_WEEK = 7.0


def _utc(moment: Optional[datetime]) -> Optional[datetime]:
    """In UTC — converted, not just labelled: the driver hands back timestamps
    in the session's zone, and the order DAY must be the UTC day the
    recommendation log files its rows under."""
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def _day_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=timezone.utc)


def _positive(x: Any) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


# ── One decision ─────────────────────────────────────────────────────────────

def overstock_boundary_days(
    context: Optional[dict], thresholds: Optional[dict],
) -> Optional[float]:
    """Days of cover at which the semáforo calls the SKU SOBRESTOCK, from the
    plan of the order day: max(overstock_factor x lead time, the reorder-point
    multiple x reorder point in days). None without a lead time."""
    if not context:
        return None
    lead = _positive(context.get("lead_time_days"))
    if lead is None:
        return None
    factor = float((thresholds or sig_th.DEFAULT_THRESHOLDS)["overstock_factor"])
    boundary = factor * lead
    demand = _positive(context.get("avg_daily_demand"))
    reorder_point = context.get("reorder_point")
    if demand is not None and reorder_point is not None:
        rop_days = float(reorder_point) / demand
        boundary = max(boundary, sig_th.OVERSTOCK_REORDER_POINT_MULTIPLE * rop_days)
    return boundary


def evaluate_decision(
    cycle: dict,
    context: Optional[dict],
    history: list[tuple[datetime, float]],
    events: list[dict],
    *,
    thresholds: Optional[dict] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Score one decision (one SKU on one purchase order).

    `cycle`: {ordered_at, received_at, reception_status, ...}.
    `context`: the recommendation-log row the order was placed under, or None.
    `history`: the SKU's tenant-wide (moment, level) points, any range.
    `events`: this order's `po_reception_stock_events` rows for this SKU.
    """
    now = _utc(now) or datetime.now(timezone.utc)
    ordered_at = _utc(cycle["ordered_at"])
    received_at = _utc(cycle.get("received_at"))
    complete = cycle.get("reception_status") == "received" and received_at is not None

    lead_assumed = _positive((context or {}).get("lead_time_days"))
    demand = _positive((context or {}).get("avg_daily_demand"))
    target = (context or {}).get("service_level")

    out: dict[str, Any] = {
        "state": "complete" if complete else "open",
        "lead_time_assumed_days": lead_assumed,
        "service_level_target": float(target) if target is not None else None,
        "abc_class": (context or {}).get("abc_class"),
        "has_context": context is not None,
        "stock_measured": None,
        "stockout": None,
        "min_stock_observed": None,
        "lead_time_actual_days": None,
        "on_time": None,
        "days_late": None,
        "overdue": False,
        "cover_days_on_arrival": None,
        "cover_weeks_on_arrival": None,
        "overstock_boundary_days": None,
        "overstocked_on_arrival": None,
    }

    if not complete:
        # Past the date the plan counted on, plus grace, and still not here.
        if lead_assumed is not None:
            due = ordered_at + timedelta(days=lead_assumed + FILL_RATE_GRACE_DAYS)
            out["overdue"] = now > due
        return out

    # 1. Did the stock last until the order arrived?
    inside = [level for at, level in history if ordered_at < _utc(at) < received_at]
    befores = [float(e["stock_before"]) for e in events if e.get("stock_before") is not None]
    readings = inside + [b for b in befores if b <= 0]
    if readings:
        out["stock_measured"] = True
        out["min_stock_observed"] = min(readings)
        out["stockout"] = min(readings) <= 0
    else:
        out["stock_measured"] = False

    # 3. Within the lead time the plan assumed?
    actual = (received_at - ordered_at).total_seconds() / 86400.0
    out["lead_time_actual_days"] = round(actual, 2)
    if lead_assumed is not None:
        out["on_time"] = actual <= lead_assumed + FILL_RATE_GRACE_DAYS
        out["days_late"] = round(max(0.0, actual - lead_assumed), 2)

    # 2. How much cover did it land on? The stock right after the SKU's LAST
    # delivery on this order — the order is complete, so that is when its
    # last unit landed (which may be an earlier, partial event: a reception
    # that completes the order records only the SKUs it brought).
    if events and demand is not None:
        last = max(events, key=lambda e: (_utc(e["received_at"]),
                                          _utc(e.get("created_at")) or received_at))
        cover_days = float(last["stock_after"]) / demand
        out["cover_days_on_arrival"] = round(cover_days, 2)
        out["cover_weeks_on_arrival"] = round(cover_days / _DAYS_PER_WEEK, 2)
        boundary = overstock_boundary_days(context, thresholds)
        if boundary is not None:
            out["overstock_boundary_days"] = round(boundary, 2)
            out["overstocked_on_arrival"] = cover_days >= boundary
    return out


# ── Aggregation ──────────────────────────────────────────────────────────────

def _rate(num: int, den: int) -> Optional[float]:
    return round(num / den, 4) if den else None


def summarize(decisions: list[dict]) -> dict:
    """The three readings over any set of scored decisions."""
    complete = [d for d in decisions if d["state"] == "complete"]
    measured = [d for d in complete if d["stock_measured"]]
    stockouts = sum(1 for d in measured if d["stockout"])
    with_target = [d for d in measured if d["service_level_target"] is not None]
    timed = [d for d in complete if d["on_time"] is not None]
    late = [d for d in timed if not d["on_time"]]
    covered = [d for d in complete if d["cover_weeks_on_arrival"] is not None]
    judged = [d for d in covered if d["overstocked_on_arrival"] is not None]
    overstocked = sum(1 for d in judged if d["overstocked_on_arrival"])
    return {
        "decisions": len(decisions),
        "open": len(decisions) - len(complete),
        "overdue": sum(1 for d in decisions if d["overdue"]),
        "complete": len(complete),
        "without_context": sum(1 for d in decisions if not d["has_context"]),
        "service": {
            "measured": len(measured),
            "unmeasured": len(complete) - len(measured),
            "stockouts": stockouts,
            "achieved_rate": _rate(len(measured) - stockouts, len(measured)),
            # The promise, averaged over the measured decisions that recorded
            # one — compared only where both sides exist.
            "promised_rate": (round(statistics.fmean(
                d["service_level_target"] for d in with_target), 4) if with_target else None),
            "promised_measured": len(with_target),
            "achieved_rate_where_promised": _rate(
                sum(1 for d in with_target if not d["stockout"]), len(with_target)),
        },
        "on_time": {
            "measured": len(timed),
            "on_time": len(timed) - len(late),
            "rate": _rate(len(timed) - len(late), len(timed)),
            "mean_days_late": (round(statistics.fmean(d["days_late"] for d in late), 2)
                               if late else None),
        },
        "cover": {
            "measured": len(covered),
            "median_weeks": (round(statistics.median(
                d["cover_weeks_on_arrival"] for d in covered), 2) if covered else None),
            "overstocked": overstocked,
            "overstocked_rate": _rate(overstocked, len(judged)),
        },
    }


def _grouped(decisions: list[dict], key: str, extra=None) -> list[dict]:
    groups: dict[Any, list[dict]] = {}
    for d in decisions:
        groups.setdefault(d[key], []).append(d)
    rows = []
    for value, members in groups.items():
        row = {key: value, **summarize(members)}
        if extra:
            row.update(extra(value, members))
        rows.append(row)
    # Worst first: the most stockouts, then the most over-bought, then name.
    rows.sort(key=lambda r: (-r["service"]["stockouts"], -r["cover"]["overstocked"],
                             str(r[key] or "")))
    return rows[:MAX_GROUP_ROWS]


# ── Loading ──────────────────────────────────────────────────────────────────

def _load_cycles(tenant_id: str, start: date, end: date) -> list[dict]:
    """Ordered lines of standing orders placed in [start, end], one entry per
    (order, SKU): a SKU on two warehouse lines is one decision about it."""
    rows = query(
        """SELECT l.id AS po_log_id, l.po_number, l.generated_at, l.received_at,
                  l.reception_status, i.sku, i.display_name, i.supplier,
                  i.final_qty, i.recommended_qty
           FROM inventory_po_items i
           JOIN inventory_po_log l ON l.id = i.po_log_id AND l.tenant_id = i.tenant_id
           WHERE i.tenant_id = %s AND i.status = ANY(%s)
             AND l.cancelled_at IS NULL
             AND l.generated_at >= %s AND l.generated_at < %s
           ORDER BY l.generated_at, i.sku""",
        (tenant_id, list(_ORDERED), _day_start(start), _day_start(end) + timedelta(days=1)),
    )
    cycles: dict[tuple[str, str], dict] = {}
    for r in rows:
        k = (r["po_log_id"], r["sku"])
        c = cycles.get(k)
        if c is None:
            c = cycles[k] = {
                "po_log_id": r["po_log_id"], "po_number": r["po_number"],
                "sku": r["sku"], "display_name": r["display_name"],
                "supplier": (r["supplier"] or "").strip() or None,
                "ordered_at": _utc(r["generated_at"]),
                "received_at": _utc(r["received_at"]),
                "reception_status": r["reception_status"],
                "ordered_qty": 0.0, "recommended_qty": 0.0,
            }
        c["ordered_qty"] += float(r["final_qty"] or 0)
        c["recommended_qty"] += float(r["recommended_qty"] or 0)
        if not c["supplier"] and (r["supplier"] or "").strip():
            c["supplier"] = r["supplier"].strip()
        if not c["display_name"] and r["display_name"]:
            c["display_name"] = r["display_name"]
    return list(cycles.values())


def _load_context(tenant_id: str, skus: list[str], start: date, end: date) -> dict[str, list[dict]]:
    if not skus:
        return {}
    rows = query(
        """SELECT sku, recorded_on, avg_daily_demand, lead_time_days,
                  reorder_point, safety_stock, service_level, abc_class, signal
           FROM inventory_recommendation_log
           WHERE tenant_id = %s AND sku = ANY(%s)
             AND recorded_on BETWEEN %s AND %s""",
        (tenant_id, skus, start - timedelta(days=CONTEXT_LOOKBACK_DAYS), end),
    )
    by_sku: dict[str, list[dict]] = {}
    for r in rows:
        by_sku.setdefault(r["sku"], []).append(dict(r))
    return by_sku


def context_for(rows: list[dict], order_day: date) -> Optional[dict]:
    """The plan the order was placed under: the latest recorded day at or
    before the order day, no older than CONTEXT_LOOKBACK_DAYS."""
    floor = order_day - timedelta(days=CONTEXT_LOOKBACK_DAYS)
    candidates = [r for r in rows if floor <= r["recorded_on"] <= order_day]
    return max(candidates, key=lambda r: r["recorded_on"]) if candidates else None


def _load_events(tenant_id: str, po_ids: list[str]) -> dict[tuple[str, str], list[dict]]:
    if not po_ids:
        return {}
    rows = query(
        """SELECT po_log_id, sku, received_qty, stock_before, stock_after,
                  received_at, completes_order, created_at
           FROM po_reception_stock_events
           WHERE tenant_id = %s AND po_log_id = ANY(%s)""",
        (tenant_id, po_ids),
    )
    out: dict[tuple[str, str], list[dict]] = {}
    for r in rows:
        out.setdefault((r["po_log_id"], r["sku"]), []).append(dict(r))
    return out


def _categories(tenant_id: str, skus: list[str]) -> dict[str, Optional[str]]:
    if not skus:
        return {}
    rows = query(
        """SELECT DISTINCT ON (sku) sku, category FROM inventory_stock
           WHERE tenant_id = %s AND sku = ANY(%s)
           ORDER BY sku, warehouse""",
        (tenant_id, skus),
    )
    return {r["sku"]: r["category"] for r in rows}


def measuring_since(tenant_id: str) -> dict:
    """The first day each input of the scorecard exists for this tenant. A
    reading can only start where its record starts; nothing is backfilled."""
    ctx = query_one(
        """SELECT MIN(recorded_on) AS first_day,
                  MIN(recorded_on) FILTER (WHERE service_level IS NOT NULL) AS first_promise
           FROM inventory_recommendation_log WHERE tenant_id = %s""",
        (tenant_id,),
    ) or {}
    arrivals = query_one(
        "SELECT MIN(created_at) AS first_at FROM po_reception_stock_events WHERE tenant_id = %s",
        (tenant_id,),
    ) or {}
    # The UTC day, like every other date here — the driver hands the timestamp
    # back in the session's zone, which put an evening first reception on the
    # previous day.
    first_arrival = _utc(arrivals.get("first_at"))
    return {
        "plan_of_the_day": ctx.get("first_day").isoformat() if ctx.get("first_day") else None,
        "promised_service_level": (ctx.get("first_promise").isoformat()
                                   if ctx.get("first_promise") else None),
        "stock_on_arrival": first_arrival.date().isoformat() if first_arrival else None,
    }


# ── The report ───────────────────────────────────────────────────────────────

def get_decision_quality(
    tenant_id: str, start: date, end: date, *, now: Optional[datetime] = None,
) -> dict:
    """Every decision placed in [start, end], scored, with the summary, the
    breakdowns by ABC class / supplier / SKU and the month-by-month trend."""
    from backend.inventory import stock_defaults_service
    from backend.inventory.roi_service import _tenant_tz, local_month_key
    from backend.inventory.service import tenant_wide_history

    cycles = _load_cycles(tenant_id, start, end)
    skus = sorted({c["sku"] for c in cycles})
    context_rows = _load_context(tenant_id, skus, start, end)
    events = _load_events(tenant_id, sorted({c["po_log_id"] for c in cycles}))
    categories = _categories(tenant_id, skus)
    rule_index = stock_defaults_service.build_rule_index(tenant_id) if cycles else {}

    history: dict[str, list[tuple[datetime, float]]] = {}
    for sku in skus:
        since = min(c["ordered_at"] for c in cycles if c["sku"] == sku)
        history[sku] = tenant_wide_history(tenant_id, sku, since)

    tz = _tenant_tz(tenant_id)
    decisions: list[dict] = []
    for c in cycles:
        ctx = context_for(context_rows.get(c["sku"], []), c["ordered_at"].date())
        thresholds = sig_th.resolve_signal_thresholds(
            rule_index, supplier=c["supplier"], category=categories.get(c["sku"]))
        scored = evaluate_decision(
            c, ctx, history.get(c["sku"], []), events.get((c["po_log_id"], c["sku"]), []),
            thresholds=thresholds, now=now)
        decisions.append({
            **{k: c[k] for k in ("po_log_id", "po_number", "sku", "display_name",
                                 "supplier", "ordered_qty", "recommended_qty",
                                 "reception_status")},
            "ordered_at": c["ordered_at"].isoformat(),
            "received_at": c["received_at"].isoformat() if c["received_at"] else None,
            "month": local_month_key(c["ordered_at"], tz),
            **scored,
        })

    names = {d["sku"]: d["display_name"] for d in decisions if d["display_name"]}
    trend = _grouped(decisions, "month")
    trend.sort(key=lambda r: r["month"])
    return {
        "window": {"from": start.isoformat(), "to": end.isoformat()},
        "measuring_since": measuring_since(tenant_id),
        "grace_days": FILL_RATE_GRACE_DAYS,
        "context_lookback_days": CONTEXT_LOOKBACK_DAYS,
        "summary": summarize(decisions),
        "by_abc": _grouped(decisions, "abc_class"),
        "by_supplier": _grouped(decisions, "supplier"),
        "by_sku": _grouped(decisions, "sku",
                           extra=lambda sku, _m: {"display_name": names.get(sku)}),
        "trend": trend,
    }
