"""Size-curve learning and largest-remainder split (C15). Standard library only."""
from __future__ import annotations

import math
from typing import Iterable, Mapping, Sequence

PRIOR_K = 50.0


def learn_curve(units_by_size: Mapping[str, float], prior: Mapping[str, float] | None = None,
                *, sizes: Sequence[str] | None = None, k: float = PRIOR_K) -> dict[str, float]:
    if k < 0:
        raise ValueError("k must be >= 0")
    if any(v < 0 for v in units_by_size.values()):
        raise ValueError("negative unit count")
    keys = sorted(set(units_by_size) | set(prior or {}) | set(sizes or ()))
    if not keys:
        return {}
    raw_prior = {s: float((prior or {}).get(s, 0.0)) for s in keys}
    if any(v < 0 for v in raw_prior.values()):
        raise ValueError("negative prior share")
    psum = sum(raw_prior.values())
    p = {s: v / psum for s, v in raw_prior.items()} if psum > 0 else {s: 1.0 / len(keys) for s in keys}
    total = sum(units_by_size.get(s, 0.0) for s in keys)
    denom = total + k
    if denom <= 0:
        return dict(p)
    return {s: (units_by_size.get(s, 0.0) + k * p[s]) / denom for s in keys}


def split_by_curve(total_units: float, curve: Mapping[str, float],
                   *, order: Sequence[str] | None = None) -> dict[str, int]:
    keys = sorted(curve)
    if any(v < 0 for v in curve.values()):
        raise ValueError("negative curve value")
    if not keys:
        return {}
    # round half up (banker's rounding would turn 2.5 into 2)
    total = int(math.floor(total_units + 0.5))
    if total_units <= 0 or total <= 0:
        return {s: 0 for s in keys}
    csum = sum(curve.values())
    shares = {s: curve[s] / csum for s in keys} if csum > 0 else {s: 1.0 / len(keys) for s in keys}
    raw = {s: total * shares[s] for s in keys}
    floors = {s: int(math.floor(raw[s] + 1e-9)) for s in keys}
    left = total - sum(floors.values())
    rank = {s: i for i, s in enumerate(order or ())}
    tiebreak = {s: rank.get(s, len(rank)) for s in keys}
    ranked = sorted(keys, key=lambda s: (-round(raw[s] - floors[s], 9), tiebreak[s], s))
    out = dict(floors)
    for s in ranked[:max(0, left)]:
        out[s] += 1
    return out


def category_curve(curves: Iterable[Mapping[str, float]],
                   weights: Iterable[float] | None = None) -> dict[str, float]:
    cl = list(curves)
    if not cl:
        return {}
    ws = [1.0] * len(cl) if weights is None else [float(w) for w in weights]
    if len(ws) != len(cl):
        raise ValueError("weights and curves differ in length")
    if any(w < 0 for w in ws):
        raise ValueError("negative weight")
    wsum = sum(ws)
    if wsum <= 0:
        ws, wsum = [1.0] * len(cl), float(len(cl))
    if any(v < 0 for c in cl for v in c.values()):
        raise ValueError("negative curve value")
    keys = sorted(set().union(*cl))
    return {s: sum(w * c.get(s, 0.0) for w, c in zip(ws, cl)) / wsum for s in keys}
