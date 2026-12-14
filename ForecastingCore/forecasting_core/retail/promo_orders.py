"""Promo build, post-promo dip and leftover projection (RET-10)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping


def promo_daily_demand(base_per_day: float, *, start: date, end: date, uplift_pct: float,
                       dip_days: int = 0, dip_pct: float = 0.0, horizon_end: date | None = None) -> dict[date, float]:
    """Daily demand from ``start``: promo days at base*(1+uplift), then ``dip_days`` at base*(1-dip).

    With ``horizon_end=None`` the map covers ``start .. end + dip_days``; otherwise it covers
    ``start .. horizon_end`` (clipped, or padded with base demand).
    """
    if end < start:
        raise ValueError(f"promo end {end} is before start {start}")
    if dip_pct > 100:
        raise ValueError(f"dip_pct must be at most 100, got {dip_pct}")
    last = horizon_end if horizon_end is not None else end + timedelta(days=dip_days)
    out: dict[date, float] = {}
    d = start
    while d <= last:
        if d <= end:
            out[d] = base_per_day * (1 + uplift_pct / 100)
        elif d <= end + timedelta(days=dip_days):
            out[d] = base_per_day * (1 - dip_pct / 100)
        else:
            out[d] = base_per_day
        d += timedelta(days=1)
    return out


def arrival_deadline(start: date, review_period_days: int) -> date:
    """Stock must arrive at least one review period before the promo starts."""
    return start - timedelta(days=review_period_days)


def promo_extra_cover(base_per_day: float, demand: Mapping[date, float], *, start: date, days: int) -> float:
    """Sum over ``days`` from ``start`` of (demand - base); a missing day counts as base."""
    return sum(demand.get(start + timedelta(days=i), base_per_day) - base_per_day for i in range(days))


@dataclass(frozen=True)
class Leftover:
    leftover: float
    shortfall: float
    on: date


def projected_leftover(stock_at_start: float, demand: Mapping[date, float]) -> Leftover:
    """Stock minus total demand through the last modelled day, floored at 0 with the shortfall reported."""
    if not demand:
        raise ValueError("demand is empty: the horizon has no days to project over")
    balance = stock_at_start - sum(demand.values())
    return Leftover(leftover=max(0.0, balance), shortfall=max(0.0, -balance), on=max(demand))
