"""Store KPI formulas (RET-25).

``kpis/common.py`` is written by another batch; the one helper needed here is defined locally.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


def _ratio(num: float, den: float) -> float | None:
    if den < 0:
        raise ValueError(f"denominator must not be negative, got {den}")
    return num / den if den else None


def on_shelf_availability(store_days_with_stock: int, ranged_store_days: int) -> float | None:
    return _ratio(store_days_with_stock, ranged_store_days)


def waste_pct(writeoffs_at_cost: float, sales_at_cost: float) -> float | None:
    return _ratio(writeoffs_at_cost, sales_at_cost)


def shrink_breakdown(writeoffs_by_reason: Mapping[str, float], sales_at_cost: float) -> dict[str, float | None]:
    """Write-offs at cost over sales at cost, per reason plus ``total``."""
    out: dict[str, float | None] = {r: _ratio(v, sales_at_cost) for r, v in writeoffs_by_reason.items()}
    out["total"] = _ratio(sum(writeoffs_by_reason.values()), sales_at_cost)
    return out


def cedis_fill_rate(shipped_units: float, requested_units: float) -> float | None:
    return _ratio(shipped_units, requested_units)


@dataclass(frozen=True)
class CategoryRow:
    category: str
    sales: float
    cogs: float
    opening_inventory: float
    closing_inventory: float


def gmroi_by_category(rows: Sequence[CategoryRow], *, periods_per_year: float = 1.0) -> dict[str, float | None]:
    """Gross margin over average inventory at cost, annualised by ``periods_per_year``."""
    # rows of the same category are summed, never overwritten
    tot: dict[str, list[float]] = {}
    for r in rows:
        t = tot.setdefault(r.category, [0.0, 0.0, 0.0])
        t[0] += r.sales - r.cogs
        t[1] += r.opening_inventory
        t[2] += r.closing_inventory
    out: dict[str, float | None] = {}
    for cat, (margin, opening, closing) in tot.items():
        g = _ratio(margin, (opening + closing) / 2)
        out[cat] = None if g is None else g * periods_per_year
    return out
