"""Campaign cycles for product families produced on a fixed rhythm (pure maths, no I/O)."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

_EPS = 1e-9


@dataclass(frozen=True)
class Run:
    slot_date: date
    qty: float
    late: bool = False  # serves a requirement dated before the anchor (cannot be met on time)


def merge_into_cycle(
    requirements: Mapping[date, float],
    *,
    anchor: date,
    cycle_days: int,
    min_run: float,
    horizon_end: date,
) -> list[Run]:
    """Serve dated requirements from a fixed production cycle.

    Slots are ``anchor + k*cycle_days <= horizon_end``. A requirement due in ``[slot, next_slot)`` is served by the
    run at ``slot``; requirements dated before ``anchor`` are served by the first slot (never dropped) and those
    after ``horizon_end`` are outside the horizon (ignored); a run serving a pre-anchor requirement has ``late=True``.
    ``horizon_end < anchor`` raises ValueError. A run is created only when the window's need exceeds the
    surplus carried from earlier runs; it is sized ``max(need - carry, min_run)`` and ``carry += run - need``.
    """
    if cycle_days <= 0:
        raise ValueError("cycle_days_must_be_positive")
    slots: list[date] = []
    d = anchor
    while d <= horizon_end:
        slots.append(d)
        d += timedelta(days=cycle_days)
    if not slots:
        raise ValueError("horizon_end_before_anchor")
    need = [0.0] * len(slots)
    late_first = False
    for day, qty in requirements.items():
        if qty <= 0 or day > horizon_end:
            continue
        if day < anchor:
            late_first = True
        idx = 0 if day < anchor else (day - anchor).days // cycle_days
        need[idx] += qty
    runs: list[Run] = []
    carry = 0.0
    for k, (slot, n) in enumerate(zip(slots, need)):
        if n > carry + _EPS:
            qty = max(n - carry, min_run)
            runs.append(Run(slot, qty, late=(k == 0 and late_first)))
            carry += qty
        carry -= n
    return runs


@dataclass(frozen=True)
class FamilyRun:
    item: str
    qty: float
    rank: int  # position in the family's preferred sequence (e.g. light to dark)


@dataclass
class Sequenced:
    order: list[FamilyRun]
    changeover_hours: float


def sequence_runs(runs: Sequence[FamilyRun], *, changeover_hours: float) -> Sequenced:
    """Order runs by family rank; total changeover is ``changeover_hours * (n - 1)``. Dates are not moved (display only)."""
    order = sorted(runs, key=lambda r: r.rank)
    return Sequenced(order=order, changeover_hours=changeover_hours * max(len(order) - 1, 0))
