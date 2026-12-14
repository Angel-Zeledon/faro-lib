"""Plant KPI formulas (pure maths, no I/O). ``None`` when the denominator is 0; never raises on empty input."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from forecasting_core.kpis.common import ratio


def capacity_utilisation(planned_hours: float, available_hours: float) -> float | None:
    return ratio(planned_hours, available_hours)


@dataclass(frozen=True)
class DueOrder:
    due_week: int
    completed_week: int | None
    planned_qty: float
    good_qty: float


def schedule_adherence(orders: Sequence[DueOrder], *, min_completion: float = 0.95) -> float | None:
    """Share of due orders completed IN their due week with ``good_qty >= min_completion * planned_qty``.

    An order finished a week late (or early) or below the completion threshold does not count.
    """
    ok = sum(
        1
        for o in orders
        if o.completed_week == o.due_week and o.good_qty >= min_completion * o.planned_qty
    )
    return ratio(ok, len(orders))


def rm_days_of_supply(on_hand: float, avg_daily_dependent_demand: float) -> float | None:
    return ratio(on_hand, avg_daily_dependent_demand)


def production_waste_pct(scrap: float, good: float) -> float | None:
    """``scrap / (good + scrap)``.

    Scrap (merma) = material or units lost or rejected during production (rejects, yield loss, start-up and
    cutting losses) that never become good output; it is not stock written off after the fact. Ruling: this
    differs from spec 7.3's retail-style "write-offs / sales at cost" because a plant measures loss against
    what it processed, not what it sold.
    """
    return ratio(scrap, good + scrap)


def inventory_by_stage(rm_value: float, wip_value: float, fg_value: float) -> dict[str, float]:
    """Values by stage and each stage's share of the total (shares are 0.0 when the total is 0)."""
    total = rm_value + wip_value + fg_value
    return {
        "rm_value": rm_value,
        "wip_value": wip_value,
        "fg_value": fg_value,
        "rm_share": ratio(rm_value, total) or 0.0,
        "wip_share": ratio(wip_value, total) or 0.0,
        "fg_share": ratio(fg_value, total) or 0.0,
    }
