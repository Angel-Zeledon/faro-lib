"""New-store forecast: clone of reference stores, initial fill, ramp to own history (RET-04, RET-23)."""
from __future__ import annotations

from typing import Sequence


def clone_forecast(reference_weekly: Sequence[float], *, scale_factor: float) -> float:
    """Mean of the clone stores' weekly averages times the size scale factor."""
    if not reference_weekly:
        raise ValueError("at least one reference store is required")
    return sum(reference_weekly) / len(reference_weekly) * scale_factor


def initial_fill(display_min: float, weekly_forecast: float, *, weeks: float = 2.0) -> float:
    return display_min + weekly_forecast * weeks


def blended_forecast(clone: float, own_weekly_avg: float, own_weeks: int, *, ramp_weeks: int = 8) -> float:
    w = min(1.0, own_weeks / ramp_weeks)
    return (1 - w) * clone + w * own_weekly_avg
