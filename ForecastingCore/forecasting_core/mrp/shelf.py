"""Shelf-life windows and raw-material expiry risk (pure maths, no I/O)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

_EPS = 1e-9


def produce_no_earlier_than(need_date: date, *, shelf_life_days: int, mrsl_days: int) -> date:
    """Earliest production date whose product still has ``mrsl_days`` (minimum remaining shelf life) left on ``need_date``.

    ``need_date - (shelf_life_days - mrsl_days)``.
    """
    if mrsl_days >= shelf_life_days:
        raise ValueError("mrsl_exceeds_shelf_life")
    return need_date - timedelta(days=shelf_life_days - mrsl_days)


@dataclass(frozen=True)
class RmLot:
    qty: float
    expiry: date  # the lot is usable THROUGH this date (day <= expiry), unusable from the next day


@dataclass(frozen=True)
class ExpiryRisk:
    lot_index: int
    expiry: date
    qty_at_risk: float  # quantity still on the lot when it expires
    pull_forward_qty: float  # min(at risk, consumption scheduled after the expiry date)


def rm_expiry_risk(
    lots: Sequence[RmLot], consumption: Mapping[date, float], *, horizon_end: date | None = None
) -> list[ExpiryRisk]:
    """Raw-material lots that will expire with stock left, given a dated consumption schedule.

    Each consumption date draws first-expired-first-out (ties by lot index) from the lots still usable that day
    (``day <= expiry``); consumption nobody can serve is ignored. A lot is reported only if it expires with
    quantity left and its expiry is on or before ``horizon_end`` (default: the last consumption date; with no
    consumption and no horizon nothing is reported). ``pull_forward_qty = min(at risk, consumption after expiry)``
    and may be 0 (visible waste). Lots expiring after ``horizon_end`` are not reported.
    """
    if horizon_end is None:
        if not consumption:
            return []
        horizon_end = max(consumption)
    remaining = [lot.qty for lot in lots]
    for day in sorted(consumption):
        need = consumption[day]
        for i in sorted(range(len(lots)), key=lambda k: (lots[k].expiry, k)):
            if need <= _EPS:
                break
            if day > lots[i].expiry or remaining[i] <= _EPS:
                continue
            take = min(remaining[i], need)
            remaining[i] -= take
            need -= take
    out: list[ExpiryRisk] = []
    for i, lot in enumerate(lots):
        if remaining[i] <= _EPS or lot.expiry > horizon_end:
            continue
        after = sum(q for d, q in consumption.items() if d > lot.expiry)
        out.append(ExpiryRisk(i, lot.expiry, remaining[i], min(remaining[i], after)))
    return out
