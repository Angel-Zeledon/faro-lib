"""Container, pallet and space maths (pure, stdlib only). Wired later by C23 and C42."""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import Mapping, Sequence


@dataclass(frozen=True)
class ContainerType:
    code: str
    volume_m3: float
    payload_kg: float
    pallet_positions: int
    unit_cost: float | None = None


CONTAINER_TYPES = {
    "20GP": ContainerType("20GP", 33.2, 28200, 10),
    "40GP": ContainerType("40GP", 67.7, 26700, 20),
    "40HC": ContainerType("40HC", 76.3, 26500, 20),
}


@dataclass(frozen=True)
class Fill:
    volume_pct: float
    weight_pct: float
    binding: str  # 'volume' | 'weight'
    pct: float


def _ratio(num: float, den: float) -> float:
    return num / den if den > 0 else (0.0 if num <= 0 else math.inf)


def _make_fill(volume_m3: float, weight_kg: float, cap_m3: float, cap_kg: float) -> Fill:
    v = _ratio(volume_m3, cap_m3)
    w = _ratio(weight_kg, cap_kg)
    binding = "weight" if w > v else "volume"
    return Fill(v, w, binding, max(v, w))


def _capacity(counts: Mapping[str, int], types: Mapping[str, ContainerType]) -> tuple[float, float]:
    cap_m3 = sum(types[c].volume_m3 * n for c, n in counts.items())
    cap_kg = sum(types[c].payload_kg * n for c, n in counts.items())
    return cap_m3, cap_kg


def fill(volume_m3, weight_kg, counts: Mapping[str, int], types=CONTAINER_TYPES) -> Fill:
    cap_m3, cap_kg = _capacity(counts, types)
    return _make_fill(volume_m3, weight_kg, cap_m3, cap_kg)


@dataclass(frozen=True)
class ContainerPlan:
    counts: dict[str, int]
    capacity_m3: float
    capacity_kg: float
    cost: float | None
    fill: Fill


def choose_containers(volume_m3, weight_kg, allowed: Sequence[ContainerType], *, max_each: int = 20) -> ContainerPlan | None:
    use_cost = bool(allowed) and all(t.unit_cost is not None for t in allowed)
    best_key = None
    best = None
    for combo in itertools.product(range(max_each + 1), repeat=len(allowed)):
        total = sum(combo)
        if total == 0 and (volume_m3 > 0 or weight_kg > 0):
            continue
        cap_m3 = sum(t.volume_m3 * n for t, n in zip(allowed, combo))
        cap_kg = sum(t.payload_kg * n for t, n in zip(allowed, combo))
        if cap_m3 < volume_m3 or cap_kg < weight_kg:
            continue
        cost = sum(t.unit_cost * n for t, n in zip(allowed, combo)) if use_cost else None
        # more of the larger type: larger types first by volume
        order = sorted(range(len(allowed)), key=lambda i: -allowed[i].volume_m3)
        larger_pref = tuple(-combo[i] for i in order)
        key = ((cost if use_cost else total), total if use_cost else 0, round(cap_m3, 9), round(cap_kg, 9), larger_pref)
        if best_key is None or key < best_key:
            best_key = key
            best = (combo, cap_m3, cap_kg, cost)
    if best is None:
        return None
    combo, cap_m3, cap_kg, cost = best
    counts = {t.code: n for t, n in zip(allowed, combo) if n}
    return ContainerPlan(counts, cap_m3, cap_kg, cost, _make_fill(volume_m3, weight_kg, cap_m3, cap_kg))


@dataclass(frozen=True)
class TopUpLine:
    key: str
    unit_volume_m3: float
    unit_weight_kg: float
    pack: float
    days_of_cover: float
    max_extra_units: float


def top_up(load_m3, load_kg, plan: ContainerPlan, candidates: Sequence[TopUpLine], *, target=0.90, hard_cap=1.0):
    cap_m3, cap_kg = plan.capacity_m3, plan.capacity_kg
    added: dict[str, float] = {}
    vol, kg = load_m3, load_kg
    blocked_capacity = False
    blocked_cover = False
    for line in sorted(candidates, key=lambda c: c.days_of_cover):
        pack_v = line.unit_volume_m3 * line.pack
        pack_w = line.unit_weight_kg * line.pack
        units = 0.0
        while _make_fill(vol, kg, cap_m3, cap_kg).pct < target:
            if units + line.pack > line.max_extra_units + 1e-9:
                blocked_cover = True
                break
            if vol + pack_v > hard_cap * cap_m3 + 1e-9 or kg + pack_w > hard_cap * cap_kg + 1e-9:
                blocked_capacity = True
                break
            vol += pack_v
            kg += pack_w
            units += line.pack
        if units:
            added[line.key] = units
    f = _make_fill(vol, kg, cap_m3, cap_kg)
    if f.pct >= target:
        why = "target"
    elif blocked_capacity:
        why = "capacity"
    elif blocked_cover:
        why = "cover_cap"
    else:
        why = "no_candidates"
    return added, f, why


def consolidate(orders: Sequence[Mapping], key: str = "origin") -> dict[str, dict]:
    groups: dict[str, dict] = {}
    for o in orders:
        g = groups.setdefault(o[key], {"volume_m3": 0.0, "weight_kg": 0.0, "suppliers": []})
        g["volume_m3"] += o["volume_m3"]
        g["weight_kg"] += o["weight_kg"]
        s = o.get("supplier")
        if s is not None and s not in g["suppliers"]:
            g["suppliers"].append(s)
    return groups


def pallets_needed(units: float, units_per_pallet: float) -> int:
    return math.ceil(round(units / units_per_pallet, 6))


@dataclass(frozen=True)
class SpaceWeek:
    week: int
    closing_m3: float
    overflow_m3: float


def space_projection(opening_m3, receipts_m3: Sequence[float], outflow_m3: Sequence[float], capacity_m3: float) -> list[SpaceWeek]:
    out = []
    prev = opening_m3
    for i, (r, o) in enumerate(zip(receipts_m3, outflow_m3), start=1):
        closing = max(0.0, prev + r - o)
        out.append(SpaceWeek(i, closing, max(0.0, closing - capacity_m3)))
        prev = closing
    return out
