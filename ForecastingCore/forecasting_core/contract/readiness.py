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

# Inputs whose assumption removal would raise each component. Names are qualified
# "entity.column" registry ids (or a bare entity id); the same keys are used for the
# exposure maps passed to `next_steps`. A test checks each resolves in the registry.
COMPONENT_INPUTS: dict[str, tuple[str, ...]] = {
    "C1": ("sales.quantity",),
    "C2": ("inventory.on_hand_qty",),
    "C3": ("inventory.as_of_date", "sales.on_hand_qty"),
    "C4": ("suppliers.lead_time_days", "item_suppliers.lead_time_days"),
    "C5": ("suppliers.lead_time_std_days", "item_suppliers.lead_time_std_days"),
    "C6": ("item_suppliers.unit_cost", "items.standard_cost"),
    "C7": ("item_suppliers.pack_size", "item_suppliers.moq", "suppliers.min_order_value",
           "suppliers.order_weekdays", "suppliers.review_period_days"),
    "C8": ("supply_orders.expected_date",),
    "C9": ("customer_orders.due_date",),
    "C10": ("locations.role", "locations.parent_code", "lanes.lead_time_days"),
    "C11": ("item_location_policy.service_level", "item_location_policy.review_period_days",
            "item_location_policy.moq", "item_location_policy.display_min_qty",
            "store_assortment.shelf_capacity_qty"),
    "C12": ("bom.qty_per",),
    "C13": ("resources.capacity_hours_week", "routings.hours_per_unit",
            "routings.production_lead_time_days"),
    "C14": ("promotions.promo_code", "sales.promo_flag"),
    "C15": ("item_uoms.uom", "item_uoms.factor", "supersessions.new_item_code"),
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
    if cadence_days <= 0:
        raise ValueError("cadence_days must be > 0")
    if age_days <= cadence_days:
        return 1.0
    return max(0.0, 1.0 - (age_days - cadence_days) / (6.0 * cadence_days))


def coverage(weighted: Iterable[tuple[float, float]], f: float = 1.0) -> float:
    """Value-weighted coverage from (v_i, q_i) pairs, times freshness f.

    v_i must use the money weighting of the status path (demand x unit cost, the
    same unit-cost fallback: category median, then units). v and q are clamped to >= 0."""
    total = 0.0
    acc = 0.0
    for v, q in weighted:
        v = max(0.0, v)
        q = min(1.0, max(0.0, q))
        total += v
        acc += v * q
    return 0.0 if total <= 0 else acc * f / total


def score(coverages: Mapping[str, float], profiles: Sequence[str]) -> int:
    w = combined_weights(profiles)
    s = sum(w[c] * min(1.0, max(0.0, coverages.get(c, 0.0))) for c in w)
    # round half up (not banker's); the epsilon absorbs float error such as 36.4999999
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
    """Missing inputs ranked by w_k*(1-c_k) x exposure (ties by the gap).

    `exposure_by_param` is keyed by the qualified input names of COMPONENT_INPUTS;
    the caller has already summed exposure per input over all rows."""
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
