"""Price recommendations and what-if simulation inside guard-rails.

Demand response is the constant-elasticity curve the estimator fits:
`units(p) = units0 * (p / p0) ** e`. Everything here is arithmetic on that
curve plus the company's guard-rails; nothing is learned or invented.

Rules (all enforced in `recommend_price`, none optional):

* never below cost: the floor is `unit_cost / (1 - min_margin_pct/100)`, so the
  company's minimum margin is a margin on the PRICE and cost is the absolute
  floor when it is 0;
* at most `max_step_pct` away from the current price in one step;
* inside the competitor band when the company set one and has competitor
  prices on file;
* a SKU the stock signal says is about to run out (`PEDIR_YA`, `PEDIR_PRONTO`)
  is never discounted: its floor is the current price (a rise is allowed);
* a SKU in overstock or dead capital gets a markdown/promotion sized to reach
  the target coverage, not a margin maximum;
* a price is only recommended when the elasticity is significantly negative
  (CI upper bound < 0); otherwise the answer is a code, not a number.

The uncertainty of the outcome comes from running the SAME price through the
two ends of the elasticity confidence interval.
"""
from __future__ import annotations

import math
from typing import Optional

URGENT_SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO")
OVERSTOCK_SIGNAL = "SOBRESTOCK"
MIN_GAIN_RATIO = 0.01          # below a 1% margin gain the answer is "hold"
GRID_POINTS = 241
MAX_PROMOTION_DAYS = 90
HORIZON_DAYS = 30


def units_at(units0: float, p0: float, p: float, e: float) -> float:
    return units0 * (p / p0) ** e


def _outcome(units0: float, p0: float, p: float, cost: float, e: float, days: int) -> dict:
    q = units_at(units0, p0, p, e) * days
    return {"units": q, "revenue": q * p, "margin": q * (p - cost)}


def _delta(new: dict, cur: dict) -> dict:
    return {k: new[k] - cur[k] for k in ("units", "revenue", "margin")}


def _round_up(x: float) -> float:
    return math.ceil(x * 100 - 1e-9) / 100


def _round_down(x: float) -> float:
    return math.floor(x * 100 + 1e-9) / 100


def bounds(*, current_price: float, unit_cost: float, min_margin_pct: float,
           max_step_pct: float, signal: Optional[str],
           competitor_low: Optional[float] = None, competitor_high: Optional[float] = None,
           competitor_band_pct: Optional[float] = None) -> dict:
    """The allowed price interval and which rule makes each end."""
    floors = {"cost": unit_cost / max(1.0 - min_margin_pct / 100.0, 0.01),
              "step": current_price * (1 - max_step_pct / 100.0)}
    ceilings = {"step": current_price * (1 + max_step_pct / 100.0)}
    if signal in URGENT_SIGNALS:
        floors["stock_signal"] = current_price
    if competitor_band_pct is not None and competitor_low is not None and competitor_high is not None:
        floors["competitor_band"] = competitor_low * (1 - competitor_band_pct / 100.0)
        ceilings["competitor_band"] = competitor_high * (1 + competitor_band_pct / 100.0)
    lo_rule = max(floors, key=floors.get)
    hi_rule = min(ceilings, key=ceilings.get)
    return {"low": _round_up(floors[lo_rule]), "high": _round_down(ceilings[hi_rule]),
            "low_rule": lo_rule, "high_rule": hi_rule}


def _grid(lo: float, hi: float, current: float) -> list[float]:
    pts = {round(lo + (hi - lo) * i / (GRID_POINTS - 1), 2) for i in range(GRID_POINTS)}
    pts = {p for p in pts if lo - 1e-9 <= p <= hi + 1e-9}
    if lo - 1e-9 <= current <= hi + 1e-9:
        pts.add(round(current, 2))
    return sorted(pts)


def _hold(code: str, **extra) -> dict:
    return {"action": "hold", "code": code, "recommended_price": None, **extra}


def recommend_price(*, current_price: Optional[float], unit_cost: Optional[float],
                    units_per_day: Optional[float], elasticity: Optional[float],
                    ci_low: Optional[float], ci_high: Optional[float],
                    signal: Optional[str] = None, overstock: bool = False,
                    current_stock: Optional[float] = None,
                    min_margin_pct: float = 0.0, max_step_pct: float = 10.0,
                    competitor_low: Optional[float] = None,
                    competitor_high: Optional[float] = None,
                    competitor_band_pct: Optional[float] = None,
                    observed_min: Optional[float] = None, observed_max: Optional[float] = None,
                    target_coverage_days: float = 90.0,
                    horizon_days: int = HORIZON_DAYS) -> dict:
    """One SKU's suggestion. `action` is raise | lower | promotion | hold; a
    hold carries the `code` that says why (never a silent empty answer)."""
    if current_price is None or current_price <= 0:
        return _hold("no_current_price")
    if unit_cost is None or unit_cost <= 0:
        return _hold("no_unit_cost")
    if units_per_day is None or units_per_day <= 0:
        return _hold("no_demand_baseline")
    if elasticity is None or ci_high is None or ci_low is None:
        return _hold("no_elasticity")
    if not ci_high < 0:
        return _hold("elasticity_not_significant")

    b = bounds(current_price=current_price, unit_cost=unit_cost, min_margin_pct=min_margin_pct,
               max_step_pct=max_step_pct, signal=signal, competitor_low=competitor_low,
               competitor_high=competitor_high, competitor_band_pct=competitor_band_pct)
    base = {"bounds": b, "horizon_days": horizon_days}
    if b["low"] > b["high"] + 1e-9:
        return _hold("guardrails_conflict", **base)

    p0, q0, e = current_price, units_per_day, elasticity
    cur = _outcome(q0, p0, p0, unit_cost, e, horizon_days)
    sell_down = overstock or signal == OVERSTOCK_SIGNAL
    duration = None

    if sell_down and signal not in URGENT_SIGNALS:
        stock = current_stock or 0.0
        if stock <= 0 or stock / q0 <= target_coverage_days:
            return _hold("coverage_within_target", **base)
        if b["low"] >= p0 - 1e-9:
            return _hold("no_room_below_price", **base)
        cands = [p for p in _grid(b["low"], min(p0, b["high"]), p0) if p < p0 - 1e-9]
        if not cands:
            return _hold("no_room_below_price", **base)
        # Smallest markdown that reaches the target coverage; else the deepest allowed.
        reaching = [p for p in cands if stock / units_at(q0, p0, p, e) <= target_coverage_days]
        price = max(reaching) if reaching else min(cands)
        code = "markdown_reaches_target" if reaching else "target_not_reached"
        q_new = units_at(q0, p0, price, e)
        duration = int(min(MAX_PROMOTION_DAYS, max(1, math.ceil((stock - target_coverage_days * q0) / q_new))))
        action = "promotion"
    else:
        cands = _grid(b["low"], b["high"], p0)
        if not cands:
            return _hold("guardrails_conflict", **base)
        best = max(cands, key=lambda p: units_at(q0, p0, p, e) * (p - unit_cost))
        cur_margin_rate = q0 * (p0 - unit_cost)
        new_margin_rate = units_at(q0, p0, best, e) * (best - unit_cost)
        if abs(best - p0) < 0.005:
            return _hold("already_optimal", **base)
        if cur_margin_rate > 0 and (new_margin_rate - cur_margin_rate) / cur_margin_rate < MIN_GAIN_RATIO:
            return _hold("gain_too_small", **base)
        price = best
        action = "raise" if price > p0 else "lower"
        code = "margin_maximizing"

    new_pt = _outcome(q0, p0, price, unit_cost, e, horizon_days)
    new_lo = _outcome(q0, p0, price, unit_cost, ci_low, horizon_days)
    new_hi = _outcome(q0, p0, price, unit_cost, ci_high, horizon_days)
    out_of_range = (observed_min is not None and observed_max is not None
                    and not (observed_min * 0.999 <= price <= observed_max * 1.001))
    stock_days_new = None
    if current_stock is not None:
        stock_days_new = current_stock / units_at(q0, p0, price, e)
    return {
        "action": action, "code": code, "recommended_price": round(price, 2),
        "change_pct": round((price / p0 - 1.0) * 100.0, 2),
        "current": cur, "expected": new_pt, "delta": _delta(new_pt, cur),
        "delta_if_elasticity_low": _delta(new_lo, cur),
        "delta_if_elasticity_high": _delta(new_hi, cur),
        "extrapolated": bool(out_of_range),
        "promotion_days": duration,
        "coverage_days_now": (current_stock / q0) if current_stock is not None else None,
        "coverage_days_new": stock_days_new,
        **base,
    }


def floor_economics(*, units: float, unit_cost: Optional[float], min_margin_pct: float,
                    current_price: Optional[float]) -> dict:
    """What clearing `units` at the company's floor price would bring back.

    No demand curve is involved: this is the part of a clearance that holds
    even when nothing has sold and no elasticity exists. The floor is the SAME
    `cost` floor `bounds` applies (`unit_cost / (1 - min_margin_pct/100)`,
    rounded up to the cent), so a clearance view and a recommendation never
    disagree on how low a price may go. A missing or non-positive cost is a
    code, never a zero: a zero would read as "nothing at risk".
    """
    out = {"floor_price": None, "capital_at_cost": None, "recovery_at_floor": None,
           "recovery_vs_capital": None, "max_discount_pct": None, "price_below_floor": False,
           "code": None}
    if unit_cost is None or unit_cost <= 0:
        return {**out, "code": "no_unit_cost"}
    floor = _round_up(unit_cost / max(1.0 - min_margin_pct / 100.0, 0.01))
    capital = units * unit_cost
    recovery = units * floor
    out.update(floor_price=floor, capital_at_cost=capital, recovery_at_floor=recovery,
               recovery_vs_capital=recovery - capital)
    if current_price is None or current_price <= 0:
        out["code"] = "no_current_price"
        return out
    out["price_below_floor"] = current_price < floor - 1e-9
    out["max_discount_pct"] = round(max(0.0, (1.0 - floor / current_price) * 100.0), 2)
    return out


def simulate_price(*, current_price: float, new_price: float, unit_cost: Optional[float],
                   units_per_day: float, elasticity: float,
                   ci_low: Optional[float] = None, ci_high: Optional[float] = None,
                   current_stock: Optional[float] = None,
                   observed_min: Optional[float] = None, observed_max: Optional[float] = None,
                   horizon_days: int = HORIZON_DAYS) -> dict:
    """What a price would do, with no judgement attached (warnings, not vetoes)."""
    cost = unit_cost if unit_cost is not None else 0.0
    cur = _outcome(units_per_day, current_price, current_price, cost, elasticity, horizon_days)
    new = _outcome(units_per_day, current_price, new_price, cost, elasticity, horizon_days)
    out = {
        "horizon_days": horizon_days, "current": cur, "expected": new, "delta": _delta(new, cur),
        "change_pct": round((new_price / current_price - 1.0) * 100.0, 2),
        "warnings": [],
    }
    if ci_low is not None and ci_high is not None:
        out["delta_if_elasticity_low"] = _delta(
            _outcome(units_per_day, current_price, new_price, cost, ci_low, horizon_days), cur)
        out["delta_if_elasticity_high"] = _delta(
            _outcome(units_per_day, current_price, new_price, cost, ci_high, horizon_days), cur)
    if unit_cost is None:
        out["warnings"].append("no_unit_cost")
        for key in ("current", "expected", "delta"):
            out[key]["margin"] = None
        for key in ("delta_if_elasticity_low", "delta_if_elasticity_high"):
            if key in out:
                out[key]["margin"] = None
    elif new_price < unit_cost:
        out["warnings"].append("below_cost")
    if observed_min is not None and observed_max is not None and not (
            observed_min * 0.999 <= new_price <= observed_max * 1.001):
        out["warnings"].append("outside_observed_price_range")
    if ci_high is not None and not ci_high < 0:
        out["warnings"].append("elasticity_not_significant")
    q_now = units_per_day
    q_new = units_at(units_per_day, current_price, new_price, elasticity)
    out["coverage_days_now"] = current_stock / q_now if current_stock is not None and q_now > 0 else None
    out["coverage_days_new"] = current_stock / q_new if current_stock is not None and q_new > 0 else None
    return out
