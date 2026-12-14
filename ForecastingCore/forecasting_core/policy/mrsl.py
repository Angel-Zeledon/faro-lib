"""Minimum remaining shelf life: availability per customer and purchase cap (C16).

Pure functions; `today` is always an argument. Does not touch policy/shelf_life.py.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Mapping, Sequence


@dataclass(frozen=True)
class Lot:
    qty: float
    expiry: date | None
    status: str = "released"


def mrsl_days_for(days: float | None, pct: float | None, shelf_life_days: float | None) -> int | None:
    """Stricter (larger) of the absolute days and pct of the shelf life, rounded up."""
    cands: list[int] = []
    if days is not None:
        cands.append(int(math.ceil(round(days, 6))))
    if pct is not None and shelf_life_days is not None:
        cands.append(int(math.ceil(round(pct * shelf_life_days, 6))))
    return max(cands) if cands else None


def sellable_units(lots: Sequence[Lot], today: date, mrsl_days: int | None) -> float:
    if any(lot.qty < 0 for lot in lots):
        raise ValueError("negative lot quantity")
    total = 0.0
    for lot in lots:
        if lot.status != "released":
            continue
        if lot.expiry is None:
            total += lot.qty
            continue
        remaining = (lot.expiry - today).days
        if remaining < 0:
            continue
        if mrsl_days is None or remaining >= mrsl_days:
            total += lot.qty
    return total


def allocatable_by_customer(lots: Sequence[Lot], today: date,
                            customers: Mapping[str, int | None]) -> dict[str, float]:
    return {c: sellable_units(lots, today, m) for c, m in customers.items()}


def purchase_cap_mrsl(arrival_remaining_days: float, mrsl_days: float, daily_demand: float) -> float:
    if daily_demand < 0:
        raise ValueError("daily_demand must be >= 0")
    return max(0.0, daily_demand * max(0.0, arrival_remaining_days - mrsl_days))


def receipt_acceptable(remaining_days: float, receipt_mrsl_days: float | None) -> bool:
    return receipt_mrsl_days is None or remaining_days >= receipt_mrsl_days
