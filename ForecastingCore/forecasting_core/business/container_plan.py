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


MAX_ALLOWED_TYPES = 4  # enumeration is (max_each+1)**types; 4 types x 21 = 194k combinations at most


def choose_containers(volume_m3, weight_kg, allowed: Sequence[ContainerType], *, max_each: int = 20) -> ContainerPlan | None:
    if len(allowed) > MAX_ALLOWED_TYPES:
        raise ValueError(f"at most {MAX_ALLOWED_TYPES} allowed container types are supported, got {len(allowed)}")
    use_cost = bool(allowed) and all(t.unit_cost is not None for t in allowed)
    # larger types first (by volume) for the final tie-break
    order = sorted(range(len(allowed)), key=lambda i: -allowed[i].volume_m3)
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
        primary = cost if use_cost else total
        key = (primary, round(cap_m3, 9), round(cap_kg, 9), tuple(-combo[i] for i in order))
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


def _round_up(x: float) -> int:
    return max(0, math.ceil(round(x, 9)))


def top_up(load_m3, load_kg, plan: ContainerPlan, candidates: Sequence[TopUpLine], *, target=0.90, hard_cap=1.0,
           skipped: list | None = None):
    """Add whole packs by ascending cover. Lines whose pack is <= 0 or that add neither volume nor weight
    can never move the fill; they are skipped (their keys are appended to `skipped` when given)."""
    cap_m3, cap_kg = plan.capacity_m3, plan.capacity_kg
    added: dict[str, float] = {}
    vol, kg = load_m3, load_kg
    blocked_capacity = False
    blocked_cover = False
    usable = 0
    for line in sorted(candidates, key=lambda c: c.days_of_cover):
        pack_v = line.unit_volume_m3 * line.pack
        pack_w = line.unit_weight_kg * line.pack
        if line.pack <= 0 or (pack_v <= 0 and pack_w <= 0):
            if skipped is not None:
                skipped.append(line.key)
            continue
        usable += 1
        if _make_fill(vol, kg, cap_m3, cap_kg).pct >= target:
            continue
        n_target = None  # packs needed to reach target on the cheapest axis
        n_cap = None     # packs allowed by the hard cap on both axes
        for pack_d, cur, cap in ((pack_v, vol, cap_m3), (pack_w, kg, cap_kg)):
            if pack_d <= 0:
                continue
            need = _round_up((target * cap - cur) / pack_d)
            n_target = need if n_target is None else min(n_target, need)
            room = max(0, math.floor(round((hard_cap * cap - cur) / pack_d, 9)))
            n_cap = room if n_cap is None else min(n_cap, room)
        n_cover = max(0, math.floor(round(line.max_extra_units / line.pack, 9)))
        n = min(n_target, n_cover, n_cap)
        if n < n_target:
            if n_cover <= n_cap:
                blocked_cover = True
            else:
                blocked_capacity = True
        if n:
            vol += n * pack_v
            kg += n * pack_w
            added[line.key] = n * line.pack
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
    for i, o in enumerate(orders):
        if key not in o or o[key] is None:
            raise ValueError(f"order {i} has no {key!r}")
        g = groups.setdefault(o[key], {"volume_m3": 0.0, "weight_kg": 0.0, "suppliers": [], "indexes": []})
        g["volume_m3"] += o["volume_m3"]
        g["weight_kg"] += o["weight_kg"]
        g["indexes"].append(i)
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
    if len(receipts_m3) != len(outflow_m3):
        raise ValueError("receipts_m3 and outflow_m3 must have the same length")
    out = []
    prev = opening_m3
    for i, (r, o) in enumerate(zip(receipts_m3, outflow_m3), start=1):
        closing = max(0.0, prev + r - o)
        out.append(SpaceWeek(i, closing, max(0.0, closing - capacity_m3)))
        prev = closing
    return out
