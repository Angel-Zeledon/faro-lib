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


def rm_expiry_risk(lots: Sequence[RmLot], consumption: Mapping[date, float]) -> list[ExpiryRisk]:
    """Raw-material lots that will expire with stock left, given a dated consumption schedule.

    Each consumption date draws first-expired-first-out (ties by lot index) from the lots still usable that day
    (``day <= expiry``); consumption nobody can serve is ignored. A lot is reported only if it expires with
    quantity left AND consumption is scheduled after its expiry (so the stock could have been pulled forward);
    lots expiring after the last consumption date lie outside the horizon and are not reported.
    """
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
        if remaining[i] <= _EPS:
            continue
        after = sum(q for d, q in consumption.items() if d > lot.expiry)
        pull = min(remaining[i], after)
        if pull > _EPS:
            out.append(ExpiryRisk(i, lot.expiry, remaining[i], pull))
    return out
