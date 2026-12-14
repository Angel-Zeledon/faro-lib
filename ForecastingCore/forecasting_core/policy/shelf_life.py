"""Shelf-life arithmetic: what expires before it sells, and how much may be
bought. Pure (no DB, no pandas): every input is passed in.

Moved here from `backend/inventory/shelf_life_math.py` (supply-chain program,
2026-12-13: inventory-policy maths lives in ForecastingCore; the backend
resolves the inputs and orchestrates). That module re-exports this one.

Demand is read as a constant daily rate (the forecast's own average over the
protection window), which is what makes every figure here something a buyer can
redo by hand:

  * FEFO (first-expired-first-out): units are sold from the lot that expires
    first. A lot sells from the moment the lots before it are gone (or expired)
    until its own expiry date; whatever is left on that date is lost.
        lot 50 units, expires in 10 days, demand 3/day  ->  sells 30, 20 at risk.
  * Purchase cap: a unit bought today must sell within the product's shelf
    life, so the order may not exceed what the forecast sells in that time,
    minus the stock that will still be good when it is sold.
        shelf life 30 days, demand 10/day, 100 usable  ->  cap 300 - 100 = 200.
"""
from __future__ import annotations

import math
from datetime import date
from typing import Any, Optional


def effective_lots(lots: list[dict], current_stock: float) -> list[dict]:
    """The lots as they physically are now: sorted by expiry (earliest first),
    each with a `remaining` quantity.

    Lots record what was put on the shelf; sales since then came out of the
    earliest-expiring lots first. So when the lots add up to more than the
    stock on hand, the excess is removed from the front of the queue. When
    they add up to less, the difference is stock with no known expiry and is
    never reported at risk."""
    ordered = sorted(
        (dict(lot) for lot in lots if float(lot.get("quantity") or 0) > 0),
        key=lambda lot: (lot["expiry_date"], str(lot.get("lot_code") or ""), str(lot.get("id") or "")),
    )
    excess = max(0.0, sum(float(lot["quantity"]) for lot in ordered) - max(0.0, float(current_stock or 0)))
    out = []
    for lot in ordered:
        qty = float(lot["quantity"])
        taken = min(qty, excess)
        excess -= taken
        lot["remaining"] = round(qty - taken, 6)
        if lot["remaining"] > 1e-9:
            out.append(lot)
    return out


def fefo_at_risk(lots: list[dict], daily_demand: float, today: date) -> list[dict]:
    """For each lot (as from `effective_lots`): how many of its units sell
    before it expires, and how many do not.

    Returns the lots, earliest expiry first, each with `days_left`,
    `sold_before_expiry`, `at_risk` and `expired` (already past its date).

    The cursor is the day the previous lot stopped being sold from: when it ran
    out, or when it expired with units left (demand then moves on to the next
    lot, which is why a lot's risk is not simply `quantity - demand until its
    date`)."""
    d = max(0.0, float(daily_demand or 0.0))
    cursor = 0.0
    out = []
    for lot in lots:
        remaining = float(lot["remaining"])
        days_left = (lot["expiry_date"] - today).days
        window = max(0.0, days_left - cursor)
        sellable = d * window
        sold = min(remaining, sellable)
        if days_left <= 0:
            sold = 0.0
        if d > 0 and sold >= remaining - 1e-9:
            cursor = cursor + remaining / d  # ran out before expiring
        else:
            cursor = max(cursor, float(max(days_left, 0)))
        out.append({
            **lot,
            "days_left": days_left,
            "sold_before_expiry": round(sold, 4),
            "at_risk": round(max(0.0, remaining - sold), 4),
            "expired": days_left <= 0,
        })
    return out


def usable_stock(current_stock: float, at_risk_units: float, incoming: float = 0.0) -> float:
    """Stock that will still be good when it is sold: what is on hand minus
    what will expire, plus what is already on its way."""
    return max(0.0, float(current_stock or 0) - max(0.0, float(at_risk_units or 0))) + max(0.0, float(incoming or 0))


def purchase_cap(shelf_life_days: Optional[float], daily_demand: Optional[float],
                 usable: float) -> Optional[dict]:
    """The most that can be bought and still sold within shelf life, or None
    when there is no shelf life or no demand figure to cap against (nothing is
    capped on a guess)."""
    if shelf_life_days is None or daily_demand is None:
        return None
    shelf = float(shelf_life_days)
    if not (shelf > 0) or not math.isfinite(shelf):
        return None
    d = max(0.0, float(daily_demand))
    demand_in_shelf_life = d * shelf
    cap = max(0, math.floor(demand_in_shelf_life - float(usable) + 1e-9))
    return {"shelf_life_days": int(shelf), "daily_demand": round(d, 4),
            "demand_in_shelf_life": round(demand_in_shelf_life, 2),
            "usable_stock": round(float(usable), 2), "cap": cap}


def apply_cap(recommended: Optional[float], cap: Optional[dict], moq: float,
              case_pack: Optional[float] = None) -> tuple[Optional[float], Optional[dict]]:
    """Cap a recommended quantity. Returns (quantity, explanation).

    The explanation is None when there was nothing to cap (no shelf life, no
    recommendation, or the recommendation already fits), so a line only
    carries the note when the cap actually changed its number. A cap below the
    supplier's minimum order means the minimum cannot be sold in time: the
    line is 0 and says so (`below_moq`) instead of quietly ordering the MOQ."""
    if cap is None or recommended is None or float(recommended) <= 0:
        return recommended, None
    if float(recommended) <= cap["cap"]:
        return recommended, None
    qty = float(cap["cap"])
    if case_pack and case_pack > 0:
        # The cap is what sells before it expires: whole boxes, rounded DOWN.
        qty = math.floor(qty / float(case_pack) + 1e-9) * float(case_pack)
    below_moq = qty < float(moq or 1) and float(cap["cap"]) > 0
    if below_moq:
        qty = 0.0
    return qty, {**cap, "uncapped_qty": float(recommended), "capped_qty": qty,
                 "below_moq": below_moq, "moq": float(moq or 1)}


def risk_summary(rows: list[dict]) -> dict[str, Any]:
    """Count and money over an at-risk list (rows with `at_risk` and `value_at_risk`)."""
    priced = [r["value_at_risk"] for r in rows if r.get("value_at_risk") is not None]
    return {
        "lot_count": len(rows),
        "sku_count": len({r["sku"] for r in rows}),
        "units_at_risk": round(sum(float(r["at_risk"]) for r in rows), 4),
        "value_at_risk": round(sum(priced), 2),
        "unpriced_lot_count": sum(1 for r in rows if r.get("value_at_risk") is None),
    }


def usable_on_hand(current_stock: float, at_risk_units: float) -> float:
    """On-hand stock that will still be good when it is sold: what is on the
    shelf minus what expires first (never below zero). This, not the shelf,
    is what the semáforo judges and what the order is sized against.
        300 on hand, 200 expire before they sell  ->  100 usable."""
    return max(0.0, float(current_stock or 0) - max(0.0, float(at_risk_units or 0)))


def expiry_assessment(lots: list[dict], current_stock: float,
                      daily_demand: Optional[float], unit_cost: Optional[float],
                      today: date) -> tuple[float, Optional[dict]]:
    """(units expiring before they sell, expiry summary) for one product.

    The summary is None for a product with no lots. Without a demand figure
    only lots already past their date count as at risk (that is certain);
    nothing is projected on a guess.

        lot 250 expiring in 5 days, 50 more without a lot, demand 10/day
          ->  50 of the lot sell, 200 at risk; the usable stock is 100."""
    if not lots:
        return 0.0, None
    effective = effective_lots(lots, current_stock)
    if not effective:
        return 0.0, None
    demand_known = daily_demand is not None
    if demand_known:
        judged = fefo_at_risk(effective, float(daily_demand), today)
    else:
        judged = [{**lot, "days_left": (lot["expiry_date"] - today).days,
                   "expired": lot["expiry_date"] <= today,
                   "at_risk": float(lot["remaining"]) if lot["expiry_date"] <= today else 0.0}
                  for lot in effective]
    at_risk_units = sum(float(lot["at_risk"]) for lot in judged)
    next_lot = judged[0]
    return at_risk_units, {
        "lots": len(judged),
        "next_expiry": next_lot["expiry_date"].isoformat(),
        "days_to_next_expiry": next_lot["days_left"],
        "at_risk_units": round(at_risk_units, 4),
        "value_at_risk": (round(at_risk_units * float(unit_cost), 2)
                          if unit_cost is not None else None),
        "demand_known": demand_known,
    }


def cap_to_shelf_life(shelf_life_days: Optional[float], daily_demand: Optional[float],
                      usable: float, recommended: Optional[float], moq: float,
                      case_pack: Optional[float] = None,
                      ) -> tuple[Optional[float], Optional[dict]]:
    """The recommended quantity capped at what sells within shelf life, given
    the stock that will still be good (`usable_stock`). Returns (quantity,
    cap explanation or None when the cap did not bite)."""
    cap = purchase_cap(shelf_life_days, daily_demand, usable)
    return apply_cap(recommended, cap, moq, case_pack)


def assess(shelf_life_days: Optional[float], lots: list[dict], current_stock: float,
           daily_demand: Optional[float], incoming: float, unit_cost: Optional[float],
           recommended: Optional[float], moq: float, today: date,
           case_pack: Optional[float] = None,
           ) -> tuple[Optional[float], Optional[dict], Optional[dict]]:
    """One product's shelf-life verdict, for the status row.

    Returns (recommended quantity, cap explanation, expiry summary). The
    quantity is the input unchanged unless the cap bit; the explanation is None
    unless it did; the summary is None for a product with no lots.

    Without a demand figure only lots already past their date count as at risk
    (that is certain); nothing is projected and nothing is capped on a guess."""
    at_risk_units, expiry = expiry_assessment(lots, current_stock, daily_demand,
                                              unit_cost, today)
    quantity, note = cap_to_shelf_life(
        shelf_life_days, daily_demand,
        usable_stock(current_stock, at_risk_units, incoming),
        recommended, moq, case_pack)
    return quantity, note, expiry
