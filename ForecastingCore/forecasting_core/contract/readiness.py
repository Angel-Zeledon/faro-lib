"""Implementation-readiness score (contract v2 §6.2, ruling R9). Pure maths.

Coverage per component k:  c_k = sum_i v_i * q_ik * f_k / sum_i v_i
Score:                     S = round(100 * sum_k w_k * c_k / 100)  (weights sum to 100)
"""
from __future__ import annotations

import math
from typing import Iterable, Literal, Mapping, Sequence

# Profile columns: D = distribute, R = retail, M = manufacture.
_PROFILE_KEY = {"distribute": "D", "retail": "R", "manufacture": "M", "D": "D", "R": "R", "M": "M"}

COMPONENT_WEIGHTS: dict[str, dict[str, int]] = {
    "C1": {"D": 18, "R": 16, "M": 12},
    "C2": {"D": 14, "R": 12, "M": 10},
    "C3": {"D": 8, "R": 10, "M": 4},
    "C4": {"D": 10, "R": 5, "M": 6},
    "C5": {"D": 6, "R": 3, "M": 4},
    "C6": {"D": 8, "R": 6, "M": 8},
    "C7": {"D": 8, "R": 6, "M": 5},
    "C8": {"D": 10, "R": 6, "M": 8},
    "C9": {"D": 6, "R": 2, "M": 6},
    "C10": {"D": 4, "R": 14, "M": 3},
    "C11": {"D": 4, "R": 12, "M": 4},
    "C12": {"D": 0, "R": 0, "M": 16},
    "C13": {"D": 0, "R": 0, "M": 8},
    "C14": {"D": 2, "R": 6, "M": 1},
    "C15": {"D": 2, "R": 2, "M": 5},
}

# Input columns whose assumption removal would raise each component (exposure keys).
COMPONENT_INPUTS: dict[str, tuple[str, ...]] = {
    "C1": ("sales_history",),
    "C2": ("on_hand",),
    "C3": ("inventory_history",),
    "C4": ("lead_time_days",),
    "C5": ("lead_time_std_days",),
    "C6": ("unit_cost",),
    "C7": ("pack_size", "moq", "min_order_value", "order_weekdays"),
    "C8": ("expected_date",),
    "C9": ("due_date",),
    "C10": ("location_role", "parent_location", "lane_lead_time_days"),
    "C11": ("service_class", "display_min", "shelf_capacity"),
    "C12": ("bom_items",),
    "C13": ("routings", "capacity"),
    "C14": ("promotions",),
    "C15": ("uom_conversions", "supersessions"),
}

Level = Literal["initial", "assumptions", "solid", "complete"]


def combined_weights(profiles: Sequence[str]) -> dict[str, float]:
    """w = normalise(max_p w_pk), rescaled to sum to 100."""
    keys = [_PROFILE_KEY[p] for p in profiles]
    if not keys:
        raise ValueError("at least one profile is required")
    raw = {c: max(w[k] for k in keys) for c, w in COMPONENT_WEIGHTS.items()}
    total = sum(raw.values())
    return {c: 100.0 * v / total for c, v in raw.items()}


def q_for(source: str | None, *, derived_from_assumed: bool = False, confirmed: bool = False) -> float:
    """Quality of one value by provenance (R9)."""
    if confirmed:
        return 1.0
    if source in ("file", "sync", "user", "learned"):
        return 1.0
    if source in ("supplier_rule", "rule"):
        return 0.5
    if source == "derived":
        return 0.0 if derived_from_assumed else 0.5
    return 0.0  # preset / default / missing


def freshness(age_days: float, cadence_days: float) -> float:
    """1 while younger than the cadence, linear to 0 at 7x the cadence."""
    if age_days <= cadence_days:
        return 1.0
    return max(0.0, 1.0 - (age_days - cadence_days) / (6.0 * cadence_days))


def coverage(weighted: Iterable[tuple[float, float]], f: float = 1.0) -> float:
    """Value-weighted coverage from (v_i, q_i) pairs, times freshness f."""
    total = 0.0
    acc = 0.0
    for v, q in weighted:
        total += v
        acc += v * q
    return 0.0 if total <= 0 else acc * f / total


def score(coverages: Mapping[str, float], profiles: Sequence[str]) -> int:
    w = combined_weights(profiles)
    s = sum(w[c] * min(1.0, max(0.0, coverages.get(c, 0.0))) for c in w)
    return int(math.floor(s + 0.5 + 1e-9))


def level(s: int) -> Level:
    if s < 40:
        return "initial"
    if s < 70:
        return "assumptions"
    if s < 90:
        return "solid"
    return "complete"


def next_steps(coverages: Mapping[str, float], exposure_by_param: Mapping[str, float],
               profiles: Sequence[str]) -> list[dict]:
    """Missing inputs ranked by w_k*(1-c_k) x exposure (ties by the gap)."""
    w = combined_weights(profiles)
    out = []
    for c, wk in w.items():
        gap = wk * (1.0 - min(1.0, max(0.0, coverages.get(c, 0.0))))
        if gap <= 0:
            continue
        inputs = COMPONENT_INPUTS[c]
        exp = sum(exposure_by_param.get(p, 0.0) for p in inputs)
        out.append({"component": c, "gap": gap, "exposure": exp, "priority": gap * exp, "inputs": list(inputs)})
    out.sort(key=lambda d: (d["priority"], d["gap"]), reverse=True)
    return out
