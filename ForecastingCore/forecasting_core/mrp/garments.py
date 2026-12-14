"""Garment cut plan: size-ratio layers, lots and fabric consumption (pure maths, no I/O)."""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass
class CutPlan:
    layers: int
    lots: int
    units_by_size: dict[str, int]
    surplus_units: int
    material_net: float
    material_gross: float  # net grossed up for cutting scrap: net / (1 - scrap_pct/100)


def cut_plan(
    units: int,
    size_ratio: Mapping[str, int],
    consumption_per_unit: Mapping[str, float],
    *,
    scrap_pct: float = 0.0,
    max_layers: int = 25,
) -> CutPlan:
    """Plan a cut for ``units`` garments.

    One layer yields ``sum(size_ratio)`` units (one per ratio slot), so the layer count is rounded up to whole
    layers and any excess is ``surplus_units``. ``max_layers`` is the spread-table limit: ``lots = ceil(layers / max_layers)``.
    ``scrap_pct`` is cutting scrap (marker end losses, off-cuts) as a percentage of gross material.
    """
    per_layer = sum(size_ratio.values())
    if per_layer <= 0 or any(v < 0 for v in size_ratio.values()):
        raise ValueError("size_ratio_must_be_positive")
    if not 0 <= scrap_pct < 100:
        raise ValueError("scrap_pct_out_of_range")
    if max_layers <= 0 or units < 0:
        raise ValueError("invalid_quantity")
    for size, r in size_ratio.items():
        if r > 0 and size not in consumption_per_unit:
            raise ValueError(f"missing_consumption:{size}")
    layers = math.ceil(units / per_layer)
    units_by_size = {s: layers * r for s, r in size_ratio.items()}
    net = sum(n * consumption_per_unit.get(s, 0.0) for s, n in units_by_size.items())
    return CutPlan(
        layers=layers,
        lots=math.ceil(layers / max_layers),
        units_by_size=units_by_size,
        surplus_units=layers * per_layer - units,
        material_net=net,
        material_gross=net / (1 - scrap_pct / 100),
    )
