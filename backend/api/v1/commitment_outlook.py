"""Commitment fulfillment outlook: three read routes that answer, for each open
committed-demand row, "will it be met on its delivery date?" (ported from
`backend-rs/src/routes/commitment_outlook.rs`).

* `GET /committed-demand/outlook`                 the list, with filters
* `GET /committed-demand/outlook/summary`         the tenant roll-up
* `GET /committed-demand/{commitment_id}/outlook` one commitment in detail

The arithmetic is `backend/fulfillment/core.py`; the reads are
`backend/fulfillment/data.py`; money at risk is `money.py` (amounts are exact
decimal STRINGS, never floats).

Not a second authority on risk: `GET /committed-demand` keeps its at-risk flag,
which assumes an open purchase order lands within the lead time. This outlook
uses the order's real expected date (a supplier promise a person accepted, or
generated + the supplier's lead time) and says `insufficient_data` where that
date does not exist. The units and the earliest-first allocation are the same.

Warehouse scope: a caller limited to some warehouses sees only commitments
naming one of theirs, judged against THEIR warehouses' stock and arrivals
(`scope` says which), exactly like the committed-demand list.

The tag is `committed-demand`, internal: no API key.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query

from backend.api.v1.currency import currency_of
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, get_current_user
from backend.db.connection import query_one
from backend.errors import AppError
from backend.fulfillment import core, data, money
from backend.fulfillment.data import day_number, day_to_date
from backend.inventory.allocation_core import round_half_away
from backend.schemas.common import ok

router = APIRouter(tags=["committed-demand"])

MAX_LIMIT = 2000
DEFAULT_LIMIT = 500

_SEVERITY = {core.WILL_MISS: 0, core.AT_RISK: 1, core.INSUFFICIENT: 2, core.ON_TRACK: 3}


# -- JSON helpers -------------------------------------------------------------

def r2(x: float) -> Optional[float]:
    if not math.isfinite(x):
        return None
    return round_half_away(x * 100.0) / 100.0


def or2(x: Optional[float]) -> Optional[float]:
    return None if x is None else r2(x)


def day_json(d: Optional[int]) -> Optional[str]:
    dt = day_to_date(d)
    return dt.isoformat() if dt is not None else None


def _outcome(l: data.Loaded, i: int) -> Optional[tuple[data.SkuReport, dict, int]]:
    hit = l.outcome_of(i)
    if hit is None:
        return None
    report, pos = hit
    return report, report.outcomes[pos], pos


def summary_row(l: data.Loaded, i: int) -> Optional[dict]:
    hit = _outcome(l, i)
    if hit is None:
        return None
    _, o, _ = hit
    return {"verdict": o["verdict"], "units": o["units"], "shortfall_units": o["shortfall_units"],
            "shortfall_is_minimum": o["shortfall_is_minimum"], "delivery_day": day_number(l.rows[i].delivery_date)}


def row_money(l: data.Loaded, i: int) -> Optional[dict]:
    """Money at risk of one commitment: the figures the verdict row needs."""
    hit = _outcome(l, i)
    if hit is None:
        return None
    report, o, _ = hit
    price, source = money.resolve_price(l.rows[i].contract_price, report.sale_price)
    m = money.money(o["verdict"] in (core.AT_RISK, core.WILL_MISS), o["shortfall_units"],
                    o["shortfall_is_minimum"], price, report.unit_cost)
    return {"money": m, "price": price, "price_source": source, "cost": report.unit_cost}


def money_item_json(r: dict) -> dict:
    """The money figures of one commitment. Amounts are exact decimal STRINGS,
    never floats; an amount that cannot be stated is null with the reason in `status`."""
    m = r["money"]
    return {
        "status": m["status"],
        "amount_at_risk": money.fmt_cents(m["amount_cents"]),
        "margin_at_risk": money.fmt_cents(m["margin_cents"]),
        "margin_status": m["margin_status"],
        "is_minimum": m["is_minimum"],
        "unit_price": money.fmt_price(r["price"]),
        "price_source": r["price_source"] if money.positive_price(r["price"]) is not None else None,
        "unit_cost": money.fmt_price(r["cost"]),
    }


def money_totals_json(rows: list[dict]) -> dict:
    t = money.rollup(rows)
    return {
        "eligible": t["eligible"], "computed": t["computed"],
        "excluded_no_price": t["excluded_no_price"], "excluded_no_shortfall": t["excluded_no_shortfall"],
        "amount_at_risk": money.fmt_cents(t["amount_cents"]),
        # True when some counted shortfall is a lower bound: "at least".
        "has_minimum": t["has_minimum"], "margin_rows": t["margin_rows"],
        "margin_at_risk": money.fmt_cents(t["margin_cents"]), "margin_excluded": t["margin_excluded"],
    }


def summary_json(rows: list[dict], monies: list[dict]) -> dict:
    s = core.summarize(rows)
    return {
        "total": s["total"], "on_track": s["on_track"], "at_risk": s["at_risk"], "will_miss": s["will_miss"],
        "insufficient_data": s["insufficient_data"], "units": r2(s["units"]),
        "shortfall_units": r2(s["shortfall_units"]),
        # True when some shortfall in the sum is a lower bound (undated units
        # were counted as arriving), so the total is "at least".
        "shortfall_has_minimum": s["shortfall_has_minimum"],
        "first_problem_date": day_json(s["first_problem_day"]),
        "money": money_totals_json(monies),
    }


def reason_json(row: data.CommitmentRow, report: data.SkuReport, o: dict) -> dict:
    """The numbers behind a verdict, for the frontend to put in a sentence (the
    backend returns the code and the figures, never Spanish prose)."""
    di = o["driver_index"]
    driver = report.meta[di] if di is not None and di < len(report.meta) else None
    driver_arrival = report.arrivals[di] if di is not None and di < len(report.arrivals) else None
    undated = [{"reference": m["reference"], "supplier": m["supplier"], "qty": r2(a["qty"]), "why": m["source"]}
               for a, m in zip(report.arrivals, report.meta) if a["day"] is None][:5]
    p = {
        "delivery_date": row.delivery_date.isoformat(),
        "units": r2(o["units"]),
        "earlier_units": r2(o["cumulative_units"] - o["units"]),
        "cumulative_units": r2(o["cumulative_units"]),
        "stock": or2(report.stock),
        "supply_units": or2(o["supply_units"]),
        "shortfall_units": or2(o["shortfall_units"]),
        "shortfall_worst_case": or2(o["shortfall_worst_case"]),
        "undated_units": r2(o["undated_units"]),
        "lead_time_days": report.lead[0] if report.lead else None,
        "lead_time_source": report.lead[1] if report.lead else None,
        "latest_safe_order_date": day_json(o["latest_safe_order_day"]),
        "cover_date": day_json(o["cover_day"]),
        "cover_source": o["cover_source"],
        "late_days": o["late_days"],
        "slack_days": o["slack_days"],
        "driver_reference": driver["reference"] if driver else None,
        "driver_supplier": driver["supplier"] if driver else None,
        "driver_date": day_json(driver_arrival["day"]) if driver_arrival else None,
        "driver_source": driver["source"] if driver else None,
        "undated_orders": undated,
    }
    return {"code": o["reason"], "params": p}


def item_json(l: data.Loaded, i: int) -> Optional[dict]:
    row = l.rows[i]
    hit = _outcome(l, i)
    if hit is None:
        return None
    report, o, _ = hit
    rm = row_money(l, i)
    return {
        "id": row.id, "sku": row.sku, "warehouse_id": row.warehouse_id,
        "delivery_date": row.delivery_date.isoformat(), "overdue": row.delivery_date < l.today,
        "quantity": r2(row.quantity), "probability": r2(row.probability), "customer": row.customer,
        "note": row.note, "source": row.source, "on_top_of_base": row.on_top_of_base,
        "contract_root_id": row.contract_root_id, "contract_reference": row.contract_reference,
        "verdict": o["verdict"], "reason": reason_json(row, report, o),
        "expected_units": r2(o["units"]), "cumulative_units": r2(o["cumulative_units"]),
        "supply_units": or2(o["supply_units"]), "shortfall_units": or2(o["shortfall_units"]),
        "shortfall_is_minimum": o["shortfall_is_minimum"],
        "shortfall_worst_case": or2(o["shortfall_worst_case"]),
        "undated_units": r2(o["undated_units"]),
        "cover_date": day_json(o["cover_day"]), "cover_source": o["cover_source"],
        "slack_days": o["slack_days"], "late_days": o["late_days"],
        "latest_safe_order_date": day_json(o["latest_safe_order_day"]),
        "order_date_passed": o["order_date_passed"],
        "stock": or2(report.stock),
        "lead_time_days": report.lead[0] if report.lead else None,
        "lead_time_source": report.lead[1] if report.lead else None,
        "money": money_item_json(rm) if rm else None,
    }


def _load_for(user: CurrentUser) -> data.Loaded:
    return data.load(user, date.today())


# -- GET /committed-demand/outlook --------------------------------------------

@router.get("/committed-demand/outlook")
def list_outlook(
    sku: Optional[str] = Query(default=None, max_length=200),
    customer: Optional[str] = Query(default=None, max_length=200),
    verdict: Optional[str] = Query(default=None, pattern="^(on_track|at_risk|will_miss|insufficient_data)$"),
    contract_root_id: Optional[str] = Query(default=None, max_length=200),
    warehouse_id: Optional[str] = Query(default=None, max_length=64),
    delivery_from: Optional[date] = Query(default=None),
    delivery_to: Optional[date] = Query(default=None),
    limit: int = Query(default=DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    user: CurrentUser = Depends(get_current_user),
):
    l = _load_for(user)
    want_customer = customer.strip().casefold() if customer is not None else None
    picked: list[int] = []
    for i, row in enumerate(l.rows):
        if ((sku is not None and row.sku != sku)
                or (warehouse_id is not None and row.warehouse_id != warehouse_id)
                or (contract_root_id is not None and row.contract_root_id != contract_root_id)
                or (delivery_from is not None and row.delivery_date < delivery_from)
                or (delivery_to is not None and row.delivery_date > delivery_to)):
            continue
        if want_customer is not None:
            have = row.customer.strip().casefold() if row.customer is not None else None
            if have != want_customer:
                continue
        hit = _outcome(l, i)
        if hit is None:
            continue
        if verdict is not None and hit[1]["verdict"] != verdict:
            continue
        picked.append(i)
    picked.sort(key=lambda i: (_SEVERITY[_outcome(l, i)[1]["verdict"]], l.rows[i].delivery_date,
                               l.rows[i].sku, l.rows[i].id))
    rows = [r for r in (summary_row(l, i) for i in picked) if r is not None]
    monies = [rm["money"] for rm in (row_money(l, i) for i in picked) if rm is not None]
    items = [it for it in (item_json(l, i) for i in picked[:limit]) if it is not None]
    return ok({
        "as_of": l.today.isoformat(), "scope": l.scope_label, "total": len(picked), "limit": limit,
        "items": items, "currency": currency_of(user.tenant_id), "summary": summary_json(rows, monies),
    })


# -- GET /committed-demand/outlook/summary ------------------------------------

@router.get("/committed-demand/outlook/summary")
def outlook_summary(user: CurrentUser = Depends(get_current_user)):
    l = _load_for(user)
    all_pairs: list[tuple[dict, dict]] = []
    by_customer: dict[Optional[str], list[tuple[dict, dict]]] = {}
    by_contract: dict[str, list] = {}
    gaps: dict[str, list] = {}
    gap_skus: dict[str, list[str]] = {}
    for i, row in enumerate(l.rows):
        sr = summary_row(l, i)
        rm = row_money(l, i)
        if sr is None or rm is None:
            continue
        pair = (sr, rm["money"])
        _, o, _ = _outcome(l, i)
        if o["verdict"] == core.INSUFFICIENT:
            e = gaps.setdefault(o["reason"], [0, 0.0])
            e[0] += 1
            e[1] += o["units"]
            skus = gap_skus.setdefault(o["reason"], [])
            if row.sku not in skus and len(skus) < 10:
                skus.append(row.sku)
        by_customer.setdefault(row.customer, []).append(pair)
        if row.contract_root_id is not None:
            e2 = by_contract.setdefault(row.contract_root_id, [row.contract_reference, row.contract_customer, []])
            e2[2].append(pair)
        all_pairs.append(pair)

    def split(pairs):
        return [p[0] for p in pairs], [p[1] for p in pairs]

    def summary_of(pairs):
        rows, monies = split(pairs)
        return summary_json(rows, monies)

    def problems(pairs):
        return sum(1 for p in pairs if p[0]["verdict"] in (core.AT_RISK, core.WILL_MISS))

    def shortfall_of(pairs):
        return core.summarize(split(pairs)[0])["shortfall_units"]

    customers = sorted(by_customer.items(),
                       key=lambda kv: (-problems(kv[1]), -shortfall_of(kv[1]), kv[0] is not None, kv[0] or ""))
    return ok({
        "as_of": l.today.isoformat(), "scope": l.scope_label, "currency": currency_of(user.tenant_id),
        "summary": summary_of(all_pairs),
        "by_customer": [{"customer": c, "summary": summary_of(p)} for c, p in customers],
        "by_contract": [{"contract_root_id": root, "reference": ref, "customer": cust, "summary": summary_of(p)}
                        for root, (ref, cust, p) in sorted(by_contract.items())],
        # What to fill in so an "insufficient data" can become an answer.
        "data_gaps": [{"reason": code, "commitments": n, "units": r2(units), "skus": gap_skus.get(code)}
                      for code, (n, units) in sorted(gaps.items())],
    })


# -- GET /committed-demand/{commitment_id}/outlook ----------------------------

@router.get("/committed-demand/{commitment_id}/outlook")
def commitment_outlook(commitment_id: str, user: CurrentUser = Depends(get_current_user)):
    ids = wscope.scope_warehouse_ids(user)

    def not_found() -> AppError:
        return AppError("committed_demand_not_found", "Commitment not found", status_code=404)

    # The same 404 a missing commitment gets, also for one in a warehouse the
    # caller cannot see (they are not told it exists).
    found = query_one("SELECT status, warehouse_id FROM committed_demand WHERE id = %s AND tenant_id = %s",
                      (commitment_id, user.tenant_id))
    if found is None:
        raise not_found()
    if ids is not None and found["warehouse_id"] not in ids:
        raise not_found()
    if found["status"] != "open":
        raise AppError("commitment_outlook_not_open", "Only an open commitment has an outlook",
                       status_code=409, params={"status": found["status"]})

    l = _load_for(user)
    row_index = next((i for i, r in enumerate(l.rows) if r.id == commitment_id), None)
    if row_index is None:
        raise not_found()
    hit = _outcome(l, row_index)
    if hit is None:
        raise AppError("internal_error", "An unexpected error occurred.", status_code=500)
    report, this, pos = hit
    delivery = day_number(l.rows[row_index].delivery_date)
    as_of = max(delivery, day_number(l.today))

    # The commitments served up to and including this one compete for the stock.
    competing = []
    for ri, o in list(zip(report.served, report.outcomes))[:pos + 1]:
        r = l.rows[ri]
        competing.append({
            "id": r.id, "customer": r.customer, "delivery_date": r.delivery_date.isoformat(),
            "units": r2(o["units"]), "cumulative_units": r2(o["cumulative_units"]), "is_this": ri == row_index,
        })
    arrivals = [{
        "kind": m["kind"], "reference": m["reference"], "supplier": m["supplier"], "warehouse": m["warehouse"],
        "qty": r2(m["qty"]), "date": day_json(a["day"]), "expected_date": day_json(m["expected_day"]),
        "source": m["source"], "source_id": m["source_id"],
        # Whether the arrival counts toward THIS delivery date.
        "counted": a["day"] is not None and a["day"] <= as_of,
    } for a, m in zip(report.arrivals, report.meta)]
    item = item_json(l, row_index)
    return ok({
        "as_of": l.today.isoformat(), "scope": l.scope_label, "commitment": item,
        "currency": currency_of(user.tenant_id), "competing": competing,
        "later_commitments": len(report.served) - pos - 1,
        "supply": {
            "stock": or2(report.stock),
            "stock_by_warehouse": [{"warehouse": s["warehouse"], "current_stock": r2(s["current_stock"])}
                                   for s in report.stock_rows],
            "arrivals": arrivals, "supplier": report.supplier,
            "lead_time_days": report.lead[0] if report.lead else None,
            "lead_time_source": report.lead[1] if report.lead else None,
        },
        "supply_units_at_delivery": or2(this["supply_units"]),
    })
