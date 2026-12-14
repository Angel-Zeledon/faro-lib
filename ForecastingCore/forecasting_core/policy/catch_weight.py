"""Catch-weight average and purchase-unit translation (pure, stdlib only). Wired later by C36 and C44."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class WeightEstimate:
    avg: float
    n: int
    source: str  # 'learned' | 'nominal'
    discarded: int


def _check_weight(avg_weight) -> None:
    if avg_weight is None or avg_weight <= 0:
        raise ValueError(f"avg_weight must be a positive number, got {avg_weight!r}")


def learned_average_weight(weights: Sequence[float], nominal: float, min_w: float, max_w: float, *,
                           last_n: int = 20, min_obs: int = 5) -> WeightEstimate:
    recent = list(weights)[-last_n:] if last_n > 0 else []
    usable = [w for w in recent if min_w <= w <= max_w]
    discarded = len(recent) - len(usable)
    if len(usable) < min_obs:
        return WeightEstimate(nominal, len(usable), "nominal", discarded)
    return WeightEstimate(sum(usable) / len(usable), len(usable), "learned", discarded)


def pieces_for_kg(kg: float, avg_weight: float, pack: float = 1.0) -> int:
    _check_weight(avg_weight)
    if pack is None or pack <= 0 or pack != int(pack):
        raise ValueError(f"pack must be a positive whole number, got {pack!r}")
    pack = int(pack)
    pieces = math.ceil(round(kg / avg_weight, 6))
    return math.ceil(pieces / pack) * pack


def kg_for_pieces(pieces: float, avg_weight: float) -> float:
    _check_weight(avg_weight)
    return pieces * avg_weight


def to_purchase_units(stock_qty: float, factor: float, *, pallet_factor: float | None = None) -> tuple[int, float]:
    """Return (purchase units, stock units actually bought).

    `pallet_factor` is purchase units (cajas) per pallet: the purchase units are rounded up to a whole
    number of pallets. None means no pallet rounding.
    """
    if factor is None or factor <= 0:
        raise ValueError(f"factor must be positive, got {factor!r}")
    if pallet_factor is not None and pallet_factor <= 0:
        raise ValueError(f"pallet_factor must be positive, got {pallet_factor!r}")
    units = math.ceil(round(stock_qty / factor, 6))
    if pallet_factor is not None:
        units = math.ceil(round(units / pallet_factor, 6)) * pallet_factor
    return units, units * factor
