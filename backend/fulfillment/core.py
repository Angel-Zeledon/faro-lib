"""Commitment fulfillment outlook: the arithmetic, and nothing else.

No database, no clock, no HTTP: every function takes plain numbers (days are
integer day numbers, the caller turns dates into them) and returns plain values.

The question, per open commitment: will it be met on its delivery date, given
the stock, the open purchase orders with their expected arrival dates and the
other commitments competing for the same stock? The rules, in the order that
decides which reason a row gets:

* Units are `quantity * probability`, the expected units
  `committed_demand_service.allocate_risk` plans on, so this agrees with the
  at-risk flag the committed-demand list already shows. Commitments of one SKU
  are served earliest delivery first (ties: input order); commitment i competes
  with every earlier one through `cumulative_units`.
* Supply at delivery is stock plus the arrivals with a KNOWN date on or before
  `max(delivery, today)`. An arrival with no usable date (overdue, or no lead
  time to date it with) is never counted as certain.
* No stock figure is `insufficient_data`; stock is never assumed to be zero.
* Covered by known supply: `on_track`, unless the cover hangs on a purchase
  order landing fewer than `AT_RISK_SLACK_DAYS` days before delivery (`at_risk`,
  `covered_tight`).
* Short, but the undated units would close the gap: `insufficient_data`
  (`unknown_arrival`).
* Otherwise a real shortfall (undated units counted as arriving, so with any
  undated units it is the MINIMUM miss). The lead time then decides whether a
  new order placed today still arrives in time.
"""
from __future__ import annotations

import math
from typing import Optional

# Float dust tolerance, the same 1e-9 `allocate_risk` uses.
EPS = 1e-9
# A purchase order that lands fewer days than this before delivery is not slack:
# one slipped day and the commitment is late.
AT_RISK_SLACK_DAYS = 3
# Receptions needed before a supplier's observed average is trusted
# (`service.MIN_LEAD_TIME_OBSERVATIONS`).
MIN_LEAD_TIME_OBSERVATIONS = 3

ON_TRACK, AT_RISK, WILL_MISS, INSUFFICIENT = "on_track", "at_risk", "will_miss", "insufficient_data"
VERDICTS = (ON_TRACK, AT_RISK, WILL_MISS, INSUFFICIENT)


def _sum_known(arrivals: list[dict], as_of: int) -> float:
    total = 0.0
    for a in arrivals:
        if a["day"] is not None and a["day"] <= as_of:
            total += max(0.0, a["qty"])
    return total


def _undated(arrivals: list[dict]) -> float:
    total = 0.0
    for a in arrivals:
        if a["day"] is None:
            total += max(0.0, a["qty"])
    return total


def _cover(base: float, need: float, arrivals: list[dict], today: int):
    """Earliest day known supply reaches `need`: (day, source, arrival index) or
    None. Source: stock | incoming (a transfer) | purchase_order."""
    if base >= need - EPS:
        return today, "stock", None
    known = sorted(((a["day"], i) for i, a in enumerate(arrivals) if a["day"] is not None))
    acc = base
    for day, i in known:
        a = arrivals[i]
        acc += max(0.0, a["qty"])
        if acc >= need - EPS:
            return max(day, today), ("purchase_order" if a["kind"] == "po" else "incoming"), i
    return None


def evaluate_sku(commitments: list[dict], stock: Optional[float], lead_days: Optional[int],
                 arrivals: list[dict], today: int) -> list[dict]:
    """`commitments`: [{id, delivery_day, quantity, probability}]; `arrivals`:
    [{day|None, qty, kind: po|transfer}]. One outcome per commitment, in served
    order (earliest delivery first, ties by input order)."""
    ordered = sorted(range(len(commitments)), key=lambda i: (commitments[i]["delivery_day"], i))
    base = None if stock is None else max(0.0, stock)
    undated = _undated(arrivals)
    cumulative = 0.0
    out: list[dict] = []
    for idx in ordered:
        c = commitments[idx]
        units = c["quantity"] * c["probability"]
        cumulative += units
        delivery = c["delivery_day"]
        row = {
            "id": c["id"], "verdict": INSUFFICIENT, "reason": "no_stock_figure", "units": units,
            "cumulative_units": cumulative, "supply_units": None, "shortfall_units": None,
            "shortfall_is_minimum": False, "shortfall_worst_case": None, "undated_units": undated,
            "cover_day": None, "cover_source": None, "slack_days": None, "late_days": None,
            "latest_safe_order_day": None, "order_date_passed": None, "driver_index": None,
        }
        out.append(row)
        if base is None:
            continue
        as_of = max(delivery, today)
        supply_known = base + _sum_known(arrivals, as_of)
        row["supply_units"] = supply_known
        short_known = min(units, max(0.0, cumulative - supply_known))
        if short_known <= EPS:
            row["shortfall_units"] = 0.0
            cover = _cover(base, cumulative, arrivals, today)
            if cover is None:  # float dust only: covered at the as_of date
                cover = (as_of, "incoming", None)
            row["cover_day"], row["cover_source"], row["driver_index"] = cover
            if cover[1] == "purchase_order":
                row["slack_days"] = delivery - cover[0]
            if cover[1] == "purchase_order" and delivery - cover[0] < AT_RISK_SLACK_DAYS:
                row["verdict"], row["reason"] = AT_RISK, "covered_tight"
            else:
                row["verdict"] = ON_TRACK
                row["reason"] = "covered_by_stock" if cover[1] == "stock" else "covered_by_arrivals"
            continue
        supply_best = supply_known + undated
        short_best = min(units, max(0.0, cumulative - supply_best))
        if short_best <= EPS:
            row["verdict"], row["reason"] = INSUFFICIENT, "unknown_arrival"
            row["shortfall_worst_case"] = short_known
            continue
        row["shortfall_units"] = short_best
        row["shortfall_is_minimum"] = undated > 0.0
        row["shortfall_worst_case"] = short_known
        if lead_days is not None:
            row["latest_safe_order_day"] = delivery - lead_days
            row["order_date_passed"] = delivery - lead_days < today
        late = _cover(base, cumulative, arrivals, today)
        new_order = (today + lead_days, "new_order", None) if lead_days is not None else None
        if late is not None and new_order is not None:
            best = late if late[0] <= new_order[0] else new_order
        else:
            best = late if late is not None else new_order
        if best is not None:
            row["cover_day"], row["cover_source"], row["driver_index"] = best
            if best[0] > delivery:
                row["late_days"] = best[0] - delivery
        if delivery < today:
            row["verdict"], row["reason"] = WILL_MISS, "delivery_passed"
        elif lead_days is not None:
            if today + lead_days <= delivery:
                row["verdict"], row["reason"] = AT_RISK, "order_in_time"
            else:
                row["verdict"], row["reason"] = WILL_MISS, "order_too_late"
        else:
            row["verdict"], row["reason"] = INSUFFICIENT, "lead_time_unknown"
    return out


# -- Arrival of one purchase-order line ---------------------------------------

def po_lead_days(obs_avg: Optional[float], obs_n: int, card_days: Optional[int],
                 card_declared: bool) -> Optional[int]:
    """The supplier's lead time for dating an open order: learned from at least
    three real receptions (average above zero, rounded up), else the supplier
    card's figure when somebody declared it, else None. Never the 15-day system
    default: an assumed number is not a date."""
    if obs_n >= MIN_LEAD_TIME_OBSERVATIONS and obs_avg is not None and obs_avg > 0:
        return int(math.ceil(obs_avg))
    if card_days is not None and card_declared:
        return int(card_days)
    return None


def po_line_arrival(generated_day: int, lead_days: Optional[int], promise_day: Optional[int],
                    today: int) -> dict:
    """Where one order line stands: a date a person accepted from the supplier
    wins; else generated + lead time; no lead time, no date. A date already in
    the past while the goods have not arrived is not a date to plan on."""
    if promise_day is not None:
        expected, source = promise_day, "supplier_promise"
    elif lead_days is not None:
        expected, source = generated_day + lead_days, "lead_time"
    else:
        return {"day": None, "expected_day": None, "source": "no_lead_time"}
    if expected < today:
        return {"day": None, "expected_day": expected, "source": "overdue"}
    return {"day": expected, "expected_day": expected, "source": source}


# -- The lead time of a SKU (what a new order would take) ---------------------

def sku_lead_days(row_days: Optional[int], row_declared: bool, rule_days: Optional[int],
                  learned_avg: Optional[float]):
    """(days, source) or None. Same precedence as the semaforo's cascade
    (`resolve_planning_inputs`): the lead time learned from the supplier's real
    receptions, else a value somebody set on the SKU, else the narrowest
    supplier / category / global rule. The system default is None: nobody told
    us, and a guess is not a date."""
    if learned_avg is not None and learned_avg > 0:
        return max(1, int(round(learned_avg))), "learned"
    if row_declared and row_days is not None:
        return max(1, int(row_days)), "sku"
    if rule_days is not None:
        return max(1, int(rule_days)), "rule"
    return None


# -- Roll-up ------------------------------------------------------------------

def summarize(rows: list[dict]) -> dict:
    """`rows`: [{verdict, units, shortfall_units|None, shortfall_is_minimum, delivery_day}]."""
    out = {"total": len(rows), "on_track": 0, "at_risk": 0, "will_miss": 0, "insufficient_data": 0,
           "units": 0.0, "shortfall_units": 0.0, "shortfall_has_minimum": False, "first_problem_day": None}
    for r in rows:
        out[r["verdict"]] += 1
        out["units"] += r["units"]
        if r["shortfall_units"] is not None:
            out["shortfall_units"] += r["shortfall_units"]
            if r["shortfall_is_minimum"]:
                out["shortfall_has_minimum"] = True
        if r["verdict"] in (AT_RISK, WILL_MISS):
            d = r["delivery_day"]
            if out["first_problem_day"] is None or d < out["first_problem_day"]:
                out["first_problem_day"] = d
    return out
