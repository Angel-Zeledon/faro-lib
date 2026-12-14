"""How much an assumed input moves the suggested purchase (contract v2 §6.2).

Pure arithmetic: the caller evaluates the policy twice per assumed parameter
(at the low and high plausible bound) and passes the two quantities here.
    exposure = unit_cost * |QTY(p_hi) - QTY(p_lo)| / 2
"""
from __future__ import annotations

from typing import Optional

# param -> (low, high). Multipliers apply to the current value; "L" bounds
# (lo_L / hi_L) apply to the lead time; "abs" bounds are absolute.
BOUNDS: dict[str, dict] = {
    "lead_time_days": {"kind": "mult", "lo": 0.5, "hi": 2.0},
    "lead_time_std_days": {"kind": "of_lead_time", "lo": 0.0, "hi": 0.5},
    "review_period_days": {"kind": "mult", "lo": 0.5, "hi": 2.0},
    "moq": {"kind": "floor_mult", "lo": 1, "hi": 2.0},
    "pack_size": {"kind": "floor_mult", "lo": 1, "hi": 2.0},
    "service_level": {"kind": "abs", "lo": 0.90, "hi": 0.98},
    "expected_arrival_days": {"kind": "arrival", "lo": 0.0, "hi": 1.0},
    "production_lead_time_days": {"kind": "mult", "lo": 0.5, "hi": 3.0},
}


def param_bounds(param: str, value: float, *, lead_time: Optional[float] = None) -> tuple[float, float]:
    """Plausible (low, high) range of an assumed parameter. `lead_time` is
    required for sigma_L (0..0.5*L) and for an assumed arrival (now..now+L)."""
    b = BOUNDS[param]
    kind = b["kind"]
    if kind == "mult":
        return (b["lo"] * value, b["hi"] * value)
    if kind == "floor_mult":
        return (b["lo"], b["hi"] * value)
    if kind == "abs":
        return (b["lo"], b["hi"])
    if lead_time is None:
        raise ValueError(f"{param} bounds need lead_time")
    if kind == "of_lead_time":
        return (b["lo"] * lead_time, b["hi"] * lead_time)
    return (0.0, b["hi"] * lead_time)  # arrival: now .. now + L


def exposure(unit_cost: float, qty_lo: float, qty_hi: float) -> float:
    """Money the suggested purchase moves, half the swing across the range."""
    return unit_cost * abs(qty_hi - qty_lo) / 2.0
