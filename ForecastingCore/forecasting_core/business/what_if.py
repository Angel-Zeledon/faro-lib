"""
What-if: "had you bought what StockAI recommends over the last N months, what
would have happened?" — answered from the company's own sales history.

Three columns, never one number floating free of a reference:

  * StockAI's policy, REPLAYED walk-forward over the window. The reorder point
    on each simulated bucket is built only from what had happened before that
    bucket (a trailing average and spread of the recorded sales, or a back-test
    session's forecast whose training data ended before the window). Nothing
    from bucket t onward is visible to the decision taken at t.
  * A stated simple rule, replayed on the same demand from the same starting
    stock: "every month, order what sold the previous month". It is what a
    distributor without a planning tool commonly does, so beating it is a
    claim a buyer can check against their own memory. It is deliberately not a
    strawman: it replenishes everything that sold, it just does not look ahead.
  * What the company ACTUALLY did, when its own records allow it: the stock
    level it recorded each day and the order lines it placed in the app. Only
    observable figures are reported for it — lost sales are not, because a
    stock record cannot show demand that walked away.

Assumptions that are the same for both simulated columns, and that the caller
must state next to the numbers:

  * Demand is the RECORDED sales. On a day the company was out of stock the
    record understates true demand, which flatters whichever column ran out.
  * Unmet demand is lost, not backordered.
  * Lead time, service level, MOQ and unit cost are today's values, applied to
    the whole window.
  * Orders are reviewed every bucket for StockAI and every `rule_period`
    buckets for the simple rule.

Pure arithmetic over plain sequences: the backend reads the data and states
its provenance; every decision rule lives here.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence

import numpy as np

from forecasting_core.business.policy_backtest import PolicyOutcome, replay, simulate_policy

# The z-scores the product's own recommendation uses at its four common
# service levels (backend/inventory/service._Z), returned verbatim so the
# replayed policy is the one the buyer is shown, not a near relative.
_Z = {0.90: 1.282, 0.95: 1.645, 0.97: 1.881, 0.99: 2.326}


def z_for(service_level: float) -> float:
    """Normal quantile for a service level, clamped to [0.5, 0.999]."""
    level = float(service_level)
    if level in _Z:
        return _Z[level]
    from scipy.stats import norm
    return float(norm.ppf(min(max(level, 0.5), 0.999)))


def plan_walk_forward(
    history: Sequence[float],
    start: int,
    n: int,
    lookback: int,
    protection: int,
    service_level: float,
    forecast: Optional[Sequence[Optional[float]]] = None,
) -> tuple:
    """
    What the policy knew on each bucket of the window, from the past alone.

    For window bucket i (absolute index ``start + i`` in ``history``):

      mean, std   of history[start + i - lookback : start + i]   (ddof=1)
      expected[i] = demand over the next ``protection`` buckets:
                    the forecast value for each of them when ``forecast`` has
                    one (aligned to the window: forecast[i] is bucket i), and
                    ``mean`` for each that it does not
      safety[i]   = z(service_level) * std * sqrt(protection)

    ``forecast`` must have been produced from data that ended before the
    window — the caller's responsibility, and the reason this function never
    receives anything else from the window.

    Returns ``(expected, safety, model_buckets)``, the last being how many
    window buckets drew their own-bucket expectation from the forecast.
    """
    h = np.asarray(history, dtype=float)
    z = z_for(service_level)
    protection = max(1, int(protection))
    lookback = max(1, int(lookback))
    expected = np.zeros(n)
    safety = np.zeros(n)
    model_buckets = 0
    f = list(forecast) if forecast is not None else None

    for i in range(n):
        t = start + i
        past = h[max(0, t - lookback):t]
        mean = float(past.mean()) if past.size else 0.0
        std = float(past.std(ddof=1)) if past.size > 1 else 0.0
        if f is not None:
            total = 0.0
            for k in range(protection):
                j = i + k
                v = f[j] if j < len(f) else None
                total += mean if v is None else max(0.0, float(v))
            if i < len(f) and f[i] is not None:
                model_buckets += 1
            expected[i] = total
        else:
            expected[i] = mean * protection
        safety[i] = z * std * math.sqrt(protection)
    return expected, safety, model_buckets


def simulate_reorder_last_period(
    history: Sequence[float],
    start: int,
    n: int,
    lead_time: int,
    period: int,
    initial_stock: float,
    unit_cost: Optional[float] = None,
) -> PolicyOutcome:
    """
    The simple rule: every ``period`` buckets, order exactly what sold in the
    previous ``period`` buckets. The first review is the window's first
    bucket, and it orders what sold in the ``period`` buckets before it.
    """
    h = np.asarray(history, dtype=float)
    period = max(1, int(period))

    def decide(i: int, _on_hand: float, _on_order: float) -> float:
        if i % period:
            return 0.0
        t = start + i
        return float(h[max(0, t - period):t].sum())

    return replay(h[start:start + n], lead_time, initial_stock, decide, unit_cost=unit_cost)


@dataclass
class ObservedOutcome:
    """What the company's own records show for the window."""
    n_buckets: int
    total_demand: float
    empty_buckets: int
    avg_inventory: float
    peak_inventory: float
    orders_placed: int
    units_ordered: float
    unit_cost: Optional[float] = None

    @property
    def capital_tied_up(self) -> Optional[float]:
        if self.unit_cost is None:
            return None
        return self.avg_inventory * float(self.unit_cost)

    def to_dict(self) -> dict:
        # Same keys as PolicyOutcome.to_dict so a screen can lay the columns
        # side by side; what a stock record cannot show is None, never 0.
        return {
            "n_buckets": self.n_buckets,
            "total_demand": round(self.total_demand, 2),
            "units_short": None,
            "units_ordered": round(self.units_ordered, 2),
            "stockout_buckets": None,
            "fill_rate": None,
            "stockout_rate": None,
            "avg_inventory": round(self.avg_inventory, 2),
            "peak_inventory": round(self.peak_inventory, 2),
            "days_of_cover": None,
            "capital_tied_up": (round(self.capital_tied_up, 2)
                                if self.capital_tied_up is not None else None),
            "orders_placed": self.orders_placed,
            "empty_buckets": self.empty_buckets,
        }


def observe(
    demand: Sequence[float],
    levels: Sequence[float],
    orders_placed: int,
    units_ordered: float,
    unit_cost: Optional[float] = None,
) -> ObservedOutcome:
    """
    The company's own window: ``levels[i]`` is the stock it recorded at the
    close of bucket i. A bucket that closed at or below zero is an empty one —
    the same definition `PolicyOutcome.empty_buckets` uses for a simulation.
    """
    lv = np.asarray(levels, dtype=float)
    d = np.asarray(demand, dtype=float)
    if lv.size == 0:
        return ObservedOutcome(0, 0.0, 0, 0.0, 0.0, int(orders_placed),
                               float(units_ordered), unit_cost)
    return ObservedOutcome(
        n_buckets=int(lv.size),
        total_demand=float(d.sum()),
        empty_buckets=int(np.sum(lv <= 1e-9)),
        avg_inventory=float(np.mean(np.maximum(lv, 0.0))),
        peak_inventory=float(np.max(lv)),
        orders_placed=int(orders_placed),
        units_ordered=float(units_ordered),
        unit_cost=unit_cost,
    )


def _side(outcome, sale_price: Optional[float]) -> dict:
    payload = outcome.to_dict()
    short = payload.get("units_short")
    payload["lost_sales_value"] = (
        round(float(short) * float(sale_price), 2)
        if short is not None and sale_price is not None else None)
    return payload


def what_if_sku(
    history: Sequence[float],
    start: int,
    n: int,
    *,
    lead_time: int,
    service_level: float,
    lookback: int,
    rule_period: int,
    review_period: int = 1,
    unit_cost: Optional[float] = None,
    sale_price: Optional[float] = None,
    moq: float = 0.0,
    initial_stock: Optional[float] = None,
    forecast: Optional[Sequence[Optional[float]]] = None,
    observed: Optional[dict] = None,
) -> dict:
    """
    One SKU's three columns over window ``history[start : start + n]``.

    ``initial_stock`` None means the company's stock at the window's start is
    not on record; both simulations then start from StockAI's own order-up-to
    level at that moment (expected protection-interval demand plus safety
    stock, both from the past), and the payload says so.

    ``observed`` is ``{"levels": [...n], "orders_placed": int,
    "units_ordered": float}`` when the company's own record covers the window.
    """
    lead = max(0, int(lead_time))
    review = max(1, int(review_period))
    protection = lead + review
    expected, safety, model_buckets = plan_walk_forward(
        history, start, n, lookback, protection, service_level, forecast)

    if initial_stock is None:
        start_stock = float(expected[0] + safety[0]) if n else 0.0
        stock_source = "assumed_order_up_to"
    else:
        start_stock = max(0.0, float(initial_stock))
        stock_source = "stock_record"

    window = np.asarray(history, dtype=float)[start:start + n]
    stockai = simulate_policy(
        demand=window, forecast=[], lead_time=lead, safety_stock=safety,
        initial_stock=start_stock, unit_cost=unit_cost, moq=moq,
        review_period=review, expected_demand=expected, moq_is_minimum=True,
    )
    rule = simulate_reorder_last_period(
        history, start, n, lead, rule_period, start_stock, unit_cost)

    actual = None
    if observed is not None:
        actual = observe(window, observed["levels"], observed.get("orders_placed", 0),
                         observed.get("units_ordered", 0.0), unit_cost)

    return {
        "starting_stock": round(start_stock, 2),
        "starting_stock_source": stock_source,
        "lead_time_buckets": lead,
        "service_level": float(service_level),
        "forecast_buckets_from_model": int(model_buckets),
        "stockai": _side(stockai, sale_price),
        "simple_rule": _side(rule, sale_price),
        "actual": _side(actual, sale_price) if actual is not None else None,
    }


def summarize(rows: Sequence[dict], side: str) -> Optional[dict]:
    """
    Catalogue totals of one column over ``rows`` (``what_if_sku`` payloads).

    Average inventory is SUMMED across SKUs (units on hand on an average
    bucket, catalogue-wide); fill rate is weighted by demand. Money totals
    cover only SKUs that carry the price they need, and say how many those
    are — a partial sum shown as a whole would be the worst kind of wrong.
    """
    parts = [r[side] for r in rows if r.get(side) is not None]
    if not parts:
        return None

    def total(key: str) -> Optional[float]:
        vals = [p[key] for p in parts if p.get(key) is not None]
        return round(float(sum(vals)), 2) if vals else None

    def count(key: str) -> int:
        return sum(1 for p in parts if p.get(key) is not None)

    demand = sum(p["total_demand"] for p in parts)
    short = total("units_short")
    fill = (round(max(0.0, 1.0 - short / demand), 4)
            if short is not None and demand > 0 else (1.0 if short is not None else None))
    return {
        "skus": len(parts),
        "total_demand": round(demand, 2),
        "units_short": short,
        "fill_rate": fill,
        "lost_sales_value": total("lost_sales_value"),
        "lost_sales_value_skus": count("lost_sales_value"),
        "stockout_buckets": (int(total("stockout_buckets"))
                             if total("stockout_buckets") is not None else None),
        "empty_buckets": int(sum(p["empty_buckets"] for p in parts)),
        "avg_inventory": round(sum(p["avg_inventory"] for p in parts), 2),
        "capital_tied_up": total("capital_tied_up"),
        "capital_skus": count("capital_tied_up"),
        "orders_placed": int(sum(p["orders_placed"] for p in parts)),
        "units_ordered": round(sum(p["units_ordered"] for p in parts), 2),
    }


__all__: List[str] = [
    "z_for", "plan_walk_forward", "simulate_reorder_last_period",
    "ObservedOutcome", "observe", "what_if_sku", "summarize",
]
