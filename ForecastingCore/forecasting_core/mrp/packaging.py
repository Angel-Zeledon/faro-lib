"""Returnable packaging, artwork (printed packaging) run-out and MOQ obsolescence (pure maths, no I/O)."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass


def learn_return_rate(
    shipped: Sequence[float], returned: Sequence[float], *, lag_periods: int = 1
) -> float:
    """Share of shipped returnable units that come back: ``sum(returned[t]) / sum(shipped[t - lag])`` for ``t >= lag``.

    The raw ratio is returned (it can exceed 1 with timing noise); the wiring task clamps it to [0, 1].
    """
    if len(shipped) != len(returned):
        raise ValueError("series_length_mismatch")
    if lag_periods < 0:
        raise ValueError("lag_must_be_non_negative")
    n = len(shipped)
    if n <= lag_periods:
        raise ValueError("series_too_short")
    den = sum(shipped[: n - lag_periods])
    if den <= 0:
        raise ValueError("no_shipments")
    return sum(returned[lag_periods:]) / den


def returnable_buy_qty(usage: float, *, return_rate: float, loss_rate: float = 0.0) -> float:
    """Units to buy for ``usage``: new units for the share not returned, plus replacement of returned units lost/damaged.

    ``usage * (1 - r) + usage * r * loss_rate``.
    """
    if not 0 <= return_rate <= 1 or not 0 <= loss_rate <= 1:
        raise ValueError("rate_out_of_range")
    return usage * (1 - return_rate) + usage * return_rate * loss_rate


@dataclass
class RunOut:
    usable_before_change: float
    obsolete_qty: float
    obsolete_value: float
    excess_open_po_qty: float  # part of the obsolete quantity still cancellable/reducible on open POs


def artwork_runout(
    *, on_hand: float, open_po_qty: float, daily_usage: float, days_to_change: float, unit_cost: float
) -> RunOut:
    """What of the stock plus open POs can be used before a packaging artwork change; the rest turns obsolete."""
    if min(on_hand, open_po_qty, daily_usage, days_to_change, unit_cost) < 0:
        raise ValueError("negative_input")
    usage_until = daily_usage * days_to_change
    stock = on_hand + open_po_qty
    usable = min(stock, usage_until)
    obsolete = stock - usable
    return RunOut(
        usable_before_change=usable,
        obsolete_qty=obsolete,
        obsolete_value=obsolete * unit_cost,
        excess_open_po_qty=min(open_po_qty, obsolete),
    )


@dataclass
class MoqAssessment:
    excess_qty: float
    obsolescence_value: float


def moq_vs_obsolescence(*, moq: float, need_until_change: float, unit_cost: float) -> MoqAssessment:
    """Quantity (and value) the MOQ forces beyond what is needed before the artwork change."""
    excess = max(0.0, moq - need_until_change)
    return MoqAssessment(excess_qty=excess, obsolescence_value=excess * unit_cost)
