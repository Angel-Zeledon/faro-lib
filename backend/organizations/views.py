"""The four consolidated, READ-ONLY views: committed demand, stock by signal,
purchase orders, budget vs spend.

Every statement here is a constant that takes the entitled tenant ids as its
first parameter (`tenant_id = ANY(%s)`) and nothing the request sent. The
functions below turn rows into the response, and carry the rules that keep a
consolidated number from lying:

* money is NEVER added across currencies: totals are a list, one entry per
  currency;
* a stock-status snapshot is counted only when it is fresh by the rule
  `status_snapshot.is_fresh` applies (inputs unchanged, computed today, under an
  hour old), and a snapshot whose row count disagrees with its meta is not
  trusted. A tenant that is not counted is LISTED with the reason, never folded
  in stale and never dropped silently;
* a figure that is missing a cost or a value says how many lines lack it;
* a budget in a currency other than its tenant's is shown but not totalled.

Units from different tenants are summed as "units", but SKU codes are not
matched across tenants: two tenants' `SKU-1` are two products.
"""
from __future__ import annotations

import math
from datetime import timezone
from typing import Any

from backend.db.connection import query
from backend.inventory.status_snapshot import is_fresh
from backend.organizations.scope import Member, OrgScope

MAX_WINDOW_DAYS = 730
DEFAULT_WINDOW_DAYS = 90


def round2(x: float) -> float:
    """`(x * 100).round() / 100` with halves away from zero (Python's own
    `round` is half-to-even, which would differ on an exact half)."""
    v = x * 100.0
    a = abs(v)
    base = math.floor(a)
    r = base + (1 if a - base >= 0.5 else 0)
    return math.copysign(r, v) / 100.0 if r else 0.0


def _header(m: Member) -> dict:
    return {"tenant_id": m.tenant_id, "name": m.display(), "is_own": m.is_own}


def add_money(totals: dict[str, float], currency: str, value: float) -> None:
    totals[currency] = totals.get(currency, 0.0) + value


def money_json(totals: dict[str, float]) -> list[dict]:
    return [{"currency": c, "amount": round2(v)} for c, v in sorted(totals.items())]


# -- Committed demand ---------------------------------------------------------

# Open commitments per tenant. A withdrawn contract release is history and is
# left out, as is anything not `open`.
COMMITTED_TOTALS_SQL = """
SELECT tenant_id,
       COUNT(*)::bigint AS n,
       COUNT(DISTINCT sku)::bigint AS skus,
       COALESCE(SUM(quantity), 0)::float8 AS quantity,
       COALESCE(SUM(quantity * probability), 0)::float8 AS weighted,
       COALESCE(SUM(quantity) FILTER (WHERE on_top_of_base), 0)::float8 AS added,
       COALESCE(SUM(quantity * probability) FILTER (WHERE on_top_of_base), 0)::float8 AS added_weighted,
       (COUNT(*) FILTER (WHERE delivery_date < CURRENT_DATE))::bigint AS overdue,
       MIN(delivery_date)::text AS earliest,
       MAX(delivery_date)::text AS latest
  FROM committed_demand
 WHERE tenant_id = ANY(%s)
   AND status = 'open'
   AND contract_withdrawn_at IS NULL
 GROUP BY tenant_id"""

COMMITTED_MONTHS_SQL = """
SELECT tenant_id,
       to_char(delivery_date, 'YYYY-MM') AS month,
       COUNT(*)::bigint AS n,
       COALESCE(SUM(quantity), 0)::float8 AS quantity,
       COALESCE(SUM(quantity * probability), 0)::float8 AS weighted
  FROM committed_demand
 WHERE tenant_id = ANY(%s)
   AND status = 'open'
   AND contract_withdrawn_at IS NULL
 GROUP BY tenant_id, to_char(delivery_date, 'YYYY-MM')
 ORDER BY 2, 1"""


def committed_demand(scope: OrgScope) -> dict:
    ids = scope.tenant_ids()
    totals = query(COMMITTED_TOTALS_SQL, (ids,))
    months = query(COMMITTED_MONTHS_SQL, (ids,))
    by_tenant = {r["tenant_id"]: r for r in totals}
    tenants: list[dict] = []
    n = overdue = 0
    qty = weighted = added = added_w = 0.0
    for m in scope.members:
        o = _header(m)
        r = by_tenant.get(m.tenant_id)
        if r is not None:
            n += r["n"]
            qty += r["quantity"]
            weighted += r["weighted"]
            added += r["added"]
            added_w += r["added_weighted"]
            overdue += r["overdue"]
            o.update({
                "commitments": r["n"], "skus": r["skus"],
                "quantity": round2(r["quantity"]), "weighted_quantity": round2(r["weighted"]),
                "added_to_forecast_quantity": round2(r["added"]),
                "added_to_forecast_weighted_quantity": round2(r["added_weighted"]),
                "overdue": r["overdue"], "earliest_delivery": r["earliest"], "latest_delivery": r["latest"],
            })
        else:
            o.update({
                "commitments": 0, "skus": 0, "overdue": 0,
                "quantity": 0.0, "weighted_quantity": 0.0,
                "added_to_forecast_quantity": 0.0, "added_to_forecast_weighted_quantity": 0.0,
                "earliest_delivery": None, "latest_delivery": None,
            })
        tenants.append(o)

    # Month roll-up across the covered tenants, each month with its split.
    by_month: dict[str, list] = {}
    for r in months:
        e = by_month.setdefault(r["month"], [0, 0.0, 0.0, []])
        e[0] += r["n"]
        e[1] += r["quantity"]
        e[2] += r["weighted"]
        e[3].append({"tenant_id": r["tenant_id"], "commitments": r["n"], "quantity": round2(r["quantity"])})
    months_json = [
        {"month": month, "commitments": c, "quantity": round2(q), "weighted_quantity": round2(w), "tenants": split}
        for month, (c, q, w, split) in sorted(by_month.items())
    ]
    return {
        "tenants": tenants,
        "totals": {
            "commitments": n, "quantity": round2(qty), "weighted_quantity": round2(weighted),
            "added_to_forecast_quantity": round2(added),
            "added_to_forecast_weighted_quantity": round2(added_w), "overdue": overdue,
        },
        "months": months_json,
        "unavailable": scope.unavailable_json(),
    }


# -- Stock by signal ----------------------------------------------------------

# The newest generation each tenant has, how fresh it is, and its rows grouped
# by signal. One row per (tenant, signal); `signal` is NULL for a generation
# with no rows.
STOCK_SIGNALS_SQL = """
WITH chosen AS (
  SELECT DISTINCT ON (m.tenant_id)
         m.tenant_id, m.session_id, m.period, m.service_level, m.generation,
         m.n_rows, m.computed_at,
         -- what `status_snapshot.is_fresh` needs; the rule itself lives there (Python)
         m.inputs_version, m.code_hash, m.computed_on, m.as_of,
         COALESCE((SELECT MAX(b.id) FROM status_input_bumps b
                    WHERE b.tenant_id = m.tenant_id), 0) AS current_version
    FROM inventory_status_snapshot_meta m
   WHERE m.tenant_id = ANY(%s)
   ORDER BY m.tenant_id, m.computed_at DESC
)
SELECT c.tenant_id, c.session_id, c.period, c.service_level, c.n_rows, c.computed_at,
       c.inputs_version, c.code_hash, c.computed_on, c.as_of, c.current_version,
       s.signal,
       COUNT(s.sku)::bigint AS n,
       COALESCE(SUM(s.inventory_value), 0)::float8 AS value,
       (COUNT(s.sku) FILTER (WHERE s.inventory_value IS NULL))::bigint AS without_value
  FROM chosen c
  LEFT JOIN inventory_status_snapshot s
         ON s.tenant_id = c.tenant_id
        AND s.tenant_id = ANY(%s)
        AND s.session_id = c.session_id
        AND s.period = c.period
        AND s.service_level = c.service_level
        AND s.generation = c.generation
 GROUP BY c.tenant_id, c.session_id, c.period, c.service_level, c.n_rows, c.computed_at,
          c.inputs_version, c.code_hash, c.computed_on, c.as_of, c.current_version, s.signal
 ORDER BY c.tenant_id, s.signal"""

# The persisted signal values (Spanish on purpose, see CLAUDE.md); any other
# value found in a snapshot is reported under its own name.
SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO", "OK", "SOBRESTOCK")


def stock_state(fresh: bool, rows_total: int, n_rows: int) -> str:
    """Fresh by the snapshot rule AND the signal rows add up to the meta's `n_rows`."""
    if rows_total != n_rows:
        return "inconsistent"
    if not fresh:
        return "stale"
    return "counted"


def _iso_utc(dt) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def stock_signals(scope: OrgScope) -> dict:
    ids = scope.tenant_ids()
    rows = query(STOCK_SIGNALS_SQL, (ids, ids))
    acc: dict[str, dict] = {}
    for r in rows:
        a = acc.get(r["tenant_id"])
        if a is None:
            a = acc[r["tenant_id"]] = {
                "session_id": r["session_id"], "period": r["period"], "service_level": r["service_level"],
                "n_rows": r["n_rows"], "computed_at": r["computed_at"],
                # ONE freshness rule, shared with the status screens: the tenant's day, the
                # planning clock's `as_of`, 0 <= age < MAX_AGE, this code, no input change.
                "fresh": is_fresh({"tenant_id": r["tenant_id"], "inputs_version": r["inputs_version"],
                                   "code_hash": r["code_hash"], "computed_on": r["computed_on"],
                                   "computed_at": r["computed_at"], "as_of": r["as_of"]},
                                  r["current_version"]),
                "signals": {s: 0 for s in SIGNALS}, "value": 0.0, "without_value": 0,
            }
        if r["signal"] is not None:
            a["signals"][r["signal"]] = a["signals"].get(r["signal"], 0) + r["n"]
            a["value"] += r["value"]
            a["without_value"] += r["without_value"]

    tenants: list[dict] = []
    excluded: list[dict] = []
    totals_signals = {s: 0 for s in SIGNALS}
    total_skus = total_without_value = 0
    value: dict[str, float] = {}
    for m in scope.members:
        o = _header(m)
        a = acc.get(m.tenant_id)
        if a is not None:
            rows_total = sum(a["signals"].values())
            state = stock_state(a["fresh"], rows_total, a["n_rows"])
            o.update({
                "state": state, "counted": state == "counted",
                "computed_at": _iso_utc(a["computed_at"]), "session_id": a["session_id"],
                "period": a["period"], "service_level": a["service_level"], "skus": rows_total,
                "signals": dict(sorted(a["signals"].items())),
                "inventory_value": money_json({m.currency: a["value"]}),
                "skus_without_value": a["without_value"],
            })
            if state == "counted":
                for k, v in a["signals"].items():
                    totals_signals[k] = totals_signals.get(k, 0) + v
                total_skus += rows_total
                total_without_value += a["without_value"]
                add_money(value, m.currency, a["value"])
            else:
                excluded.append({"tenant_id": m.tenant_id, "name": m.display(), "reason": state})
        else:
            o.update({"state": "missing", "counted": False})
            excluded.append({"tenant_id": m.tenant_id, "name": m.display(), "reason": "missing"})
        tenants.append(o)
    return {
        "tenants": tenants,
        "totals": {
            "skus": total_skus, "signals": dict(sorted(totals_signals.items())),
            "inventory_value": money_json(value), "skus_without_value": total_without_value,
            "tenants_counted": len(scope.members) - len(excluded), "tenants_excluded": len(excluded),
        },
        "excluded": excluded,
        "unavailable": scope.unavailable_json(),
    }


# -- Purchase orders ----------------------------------------------------------

# Orders generated in the last `days` days, per tenant. `value` skips cancelled
# orders; an order with no total is counted in `without_value`, never as zero.
PURCHASE_ORDERS_SQL = """
SELECT tenant_id,
       COUNT(*)::bigint AS orders,
       (COUNT(*) FILTER (WHERE cancelled_at IS NOT NULL))::bigint AS cancelled,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL))::bigint AS active,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND sent_at IS NOT NULL))::bigint AS sent,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND sent_at IS NULL))::bigint AS not_sent,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND paid_at IS NOT NULL))::bigint AS paid,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND sent_at IS NOT NULL AND paid_at IS NULL))::bigint
           AS awaiting_payment,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND sent_at IS NOT NULL
                          AND COALESCE(reception_status, 'pending') IN ('pending', 'partial', 'not_received')))::bigint
           AS awaiting_reception,
       COALESCE(SUM(total_value) FILTER (WHERE cancelled_at IS NULL), 0)::float8 AS value,
       (COUNT(*) FILTER (WHERE cancelled_at IS NULL AND total_value IS NULL))::bigint AS without_value
  FROM inventory_po_log
 WHERE tenant_id = ANY(%s)
   AND generated_at >= NOW() - (%s::bigint * INTERVAL '1 day')
 GROUP BY tenant_id"""

_PO_COUNTS = ("orders", "cancelled", "active", "sent", "not_sent", "paid", "awaiting_payment",
              "awaiting_reception")


def purchase_orders(scope: OrgScope, days: int) -> dict:
    rows = query(PURCHASE_ORDERS_SQL, (scope.tenant_ids(), days))
    by_tenant = {r["tenant_id"]: r for r in rows}
    tenants: list[dict] = []
    sums = [0] * len(_PO_COUNTS)
    value: dict[str, float] = {}
    without_value = 0
    for m in scope.members:
        o = _header(m)
        r = by_tenant.get(m.tenant_id)
        if r is not None:
            for i, name in enumerate(_PO_COUNTS):
                o[name] = r[name]
                sums[i] += r[name]
            add_money(value, m.currency, r["value"])
            without_value += r["without_value"]
            o["value"] = money_json({m.currency: r["value"]})
            o["orders_without_value"] = r["without_value"]
        else:
            for name in _PO_COUNTS:
                o[name] = 0
            o["value"] = money_json({m.currency: 0.0})
            o["orders_without_value"] = 0
        tenants.append(o)
    totals: dict[str, Any] = dict(zip(_PO_COUNTS, sums))
    totals["value"] = money_json(value)
    totals["orders_without_value"] = without_value
    return {"window_days": days, "tenants": tenants, "totals": totals,
            "unavailable": scope.unavailable_json()}


# -- Budget vs spend ----------------------------------------------------------

# The running company-wide budgets (current revision, active) and what has been
# ordered against each, by the rule `purchase_budget_service.usage` uses for a
# company budget: lines of non-cancelled orders generated inside the period,
# status approved or modified, `spent` = fully received orders, `committed` =
# orders still open. A line without a price counts at the cost on file for the
# product, and an open line at a token price too (`order_valuation.py`); with no
# cost anywhere it is counted apart, never valued at zero.
BUDGETS_SQL = """
SELECT b.tenant_id, b.root_id, b.period_type, b.period_start::text AS period_start,
       b.period_end::text AS period_end,
       b.amount::float8 AS amount, b.currency, b.hard_cap,
       COALESCE(SUM(i.final_qty * i.cost) FILTER (
         WHERE i.cost IS NOT NULL
           AND COALESCE(l.reception_status, 'pending') NOT IN ('pending', 'partial', 'not_received')), 0)::float8
           AS spent,
       COALESCE(SUM(i.final_qty * CASE WHEN i.cost < i.catalogue * 0.5 THEN i.catalogue ELSE i.cost END) FILTER (
         WHERE i.cost IS NOT NULL
           AND COALESCE(l.reception_status, 'pending') IN ('pending', 'partial', 'not_received')), 0)::float8
           AS committed,
       (COUNT(i.id) FILTER (WHERE i.cost IS NULL))::bigint AS unknown
  FROM purchase_budgets b
  LEFT JOIN inventory_po_log l
         ON l.tenant_id = b.tenant_id
        AND l.cancelled_at IS NULL
        AND l.generated_at >= b.period_start
        AND l.generated_at < (b.period_end + 1)
  LEFT JOIN LATERAL (
    SELECT i.id, i.final_qty, c.catalogue, COALESCE(NULLIF(i.unit_cost, 0), c.catalogue) AS cost
      FROM inventory_po_items i
      CROSS JOIN LATERAL (SELECT MAX(s.unit_cost) AS catalogue FROM inventory_stock s
         WHERE s.tenant_id = i.tenant_id AND s.sku = i.sku AND s.unit_cost > 0) c
     WHERE i.po_log_id = l.id
       AND i.tenant_id = b.tenant_id
       AND i.status IN ('approved', 'modified')) i ON TRUE
 WHERE b.tenant_id = ANY(%s)
   AND b.superseded_by IS NULL
   AND b.active
   AND b.scope_type = 'company'
   AND b.period_start <= CURRENT_DATE
   AND b.period_end >= CURRENT_DATE
 GROUP BY b.tenant_id, b.root_id, b.period_type, b.period_start, b.period_end, b.amount, b.currency, b.hard_cap
 ORDER BY b.tenant_id, b.period_start, b.root_id"""

# Running budgets scoped to a warehouse, supplier or category: not valued here
# (their matching rules are the per-tenant screen's), but counted so the
# consolidated view never claims to be the whole of a tenant's budgets.
OTHER_SCOPE_BUDGETS_SQL = """
SELECT tenant_id, COUNT(*)::bigint AS n
  FROM purchase_budgets
 WHERE tenant_id = ANY(%s)
   AND superseded_by IS NULL
   AND active
   AND scope_type <> 'company'
   AND period_start <= CURRENT_DATE
   AND period_end >= CURRENT_DATE
 GROUP BY tenant_id"""


def budgets(scope: OrgScope) -> dict:
    ids = scope.tenant_ids()
    rows = query(BUDGETS_SQL, (ids,))
    other_scopes = {r["tenant_id"]: r["n"] for r in query(OTHER_SCOPE_BUDGETS_SQL, (ids,))}
    totals: dict[str, dict] = {}
    not_totalled = 0
    unknown_cost_total = 0
    tenants: list[dict] = []
    for m in scope.members:
        o = _header(m)
        items = []
        for r in (x for x in rows if x["tenant_id"] == m.tenant_id):
            # The order totals are in the tenant's own currency; a budget in
            # another one cannot be compared with them, so it is shown and not
            # totalled.
            mismatch = r["currency"] != m.currency
            spent, committed = round2(r["spent"]), round2(r["committed"])
            remaining = round2(r["amount"] - spent - committed)
            if not mismatch:
                s = totals.setdefault(r["currency"], {"amount": 0.0, "spent": 0.0, "committed": 0.0})
                s["amount"] += r["amount"]
                s["spent"] += spent
                s["committed"] += committed
                unknown_cost_total += r["unknown"]
            else:
                not_totalled += 1
            items.append({
                "root_id": r["root_id"], "period_type": r["period_type"],
                "period_start": r["period_start"], "period_end": r["period_end"],
                "currency": r["currency"], "amount": round2(r["amount"]),
                "spent": spent, "committed": committed, "ordered": round2(spent + committed),
                "remaining": remaining, "over_budget": remaining < 0.0, "hard_cap": r["hard_cap"],
                "unknown_cost_lines": r["unknown"], "currency_mismatch": mismatch,
            })
        o["budgets"] = items
        o["other_scope_budgets_not_included"] = other_scopes.get(m.tenant_id, 0)
        tenants.append(o)
    totals_json = [
        {"currency": c, "amount": round2(s["amount"]), "spent": round2(s["spent"]),
         "committed": round2(s["committed"]),
         "remaining": round2(s["amount"] - s["spent"] - s["committed"])}
        for c, s in sorted(totals.items())
    ]
    return {
        "tenants": tenants,
        "totals": {"by_currency": totals_json, "unknown_cost_lines": unknown_cost_total,
                   "budgets_not_totalled": not_totalled},
        "unavailable": scope.unavailable_json(),
    }
