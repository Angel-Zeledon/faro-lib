"""Newsvendor ordering for fresh items (RET-13).

The standard-normal quantile comes from ``statistics.NormalDist().inv_cdf`` (stdlib).
Rounding to pack size is the caller's job, never done here.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from statistics import NormalDist
from typing import Sequence


def critical_ratio(*, margin: float, waste_cost: float) -> float:
    """cu / (cu + co): cu = margin lost per missed unit, co = net cost of an unsold unit."""
    if margin <= 0 or waste_cost <= 0:
        raise ValueError("margin and waste_cost must be positive")
    cr = margin / (margin + waste_cost)
    if not 0.0 < cr < 1.0:
        raise ValueError("critical ratio must lie strictly between 0 and 1")
    return cr


def weekday_factors(daily_sales: Sequence[tuple[date, float]]) -> list[float]:
    """Mon..Sun demand factors, mean 1.0. Flat 1.0 below 14 days of history."""
    if len(daily_sales) < 14:
        return [1.0] * 7
    sums = [0.0] * 7
    counts = [0] * 7
    for d, v in daily_sales:
        sums[d.weekday()] += v
        counts[d.weekday()] += 1
    overall = sum(v for _, v in daily_sales) / len(daily_sales)
    if overall <= 0:
        return [1.0] * 7
    raw = [(sums[i] / counts[i]) / overall if counts[i] else 1.0 for i in range(7)]
    m = sum(raw) / 7
    return [f / m for f in raw]


@dataclass(frozen=True)
class FreshOrder:
    quantity: float
    mean: float
    sd: float
    z: float
    critical_ratio: float
    days_covered: int


def fresh_order_quantity(*, base_mean: float, base_sd: float, factors: Sequence[float], start_weekday: int,
                         days_covered: int, critical_ratio: float, usable_on_hand: float = 0.0,
                         shelf_life_days: int | None = None) -> FreshOrder:
    if not 0.0 < critical_ratio < 1.0:
        raise ValueError(f"critical_ratio must be in (0, 1), got {critical_ratio}")
    if len(factors) != 7:
        raise ValueError(f"factors must have 7 entries (Mon..Sun), got {len(factors)}")
    if days_covered < 0:
        raise ValueError(f"days_covered must not be negative, got {days_covered}")
    if shelf_life_days is not None and shelf_life_days < 0:
        raise ValueError(f"shelf_life_days must not be negative, got {shelf_life_days}")
    days = days_covered if shelf_life_days is None else min(days_covered, shelf_life_days)
    mean = 0.0
    var = 0.0
    for d in range(days):
        f = factors[(start_weekday + d) % 7]
        mean += base_mean * f
        var += (base_sd * f) ** 2
    sd = math.sqrt(var)
    z = NormalDist().inv_cdf(critical_ratio)
    q = max(0.0, mean + z * sd)
    return FreshOrder(quantity=max(0.0, q - usable_on_hand), mean=mean, sd=sd, z=z,
                      critical_ratio=critical_ratio, days_covered=days)


def empirical_quantile_order(samples: Sequence[float], critical_ratio: float, *,
                             usable_on_hand: float = 0.0) -> float:
    """Linear-interpolation quantile of the samples at the critical ratio, minus usable stock."""
    if not 0.0 < critical_ratio < 1.0:
        raise ValueError(f"critical_ratio must be in (0, 1), got {critical_ratio}")
    xs = sorted(samples)
    if not xs:
        raise ValueError("samples must not be empty")
    pos = critical_ratio * (len(xs) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(xs) - 1)
    q = xs[lo] + (pos - lo) * (xs[hi] - xs[lo])
    return max(0.0, q - usable_on_hand)


def waste_and_availability(*, received: float, sold: float, days: int,
                           stockout_days: int) -> tuple[float | None, float | None]:
    """(waste share, availability); ``None`` where the denominator is zero."""
    waste = (received - sold) / received if received > 0 else None
    availability = 1 - stockout_days / days if days > 0 else None
    return waste, availability
