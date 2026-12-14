"""ABC x XYZ service-level matrix delta and capital-versus-service curve (pure stdlib, wired later by C32).

Safety stock is SS = z(level) * sigma_p (cycle formulation), capital = SS * unit_cost.
`z_fn` is injected so the wiring can pass the Wave B z-score and keep the curve consistent
with the traffic light.
"""
from __future__ import annotations

from dataclasses import dataclass
from statistics import NormalDist
from typing import Callable, Mapping, Sequence

Matrix = Mapping[tuple[str, str], float]   # (abc, xyz) -> service level
LEVELS = (0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995)


@dataclass(frozen=True)
class SkuLoad:
    sku: str
    abc: str
    xyz: str
    sigma_p: float            # demand sigma over the protection interval, including sigma_L
    unit_cost: float | None


@dataclass(frozen=True)
class SafetyCapital:
    units: float
    capital: float
    missing_cost: list[str]   # skus whose unit_cost is None: units counted, no capital


@dataclass(frozen=True)
class CurvePoint:
    service_level: float
    safety_units: float
    capital: float
    marginal_capital_per_pp: float | None
    lower_bound: bool


def default_z(service_level: float) -> float:
    return NormalDist().inv_cdf(service_level)


def safety_capital(skus: Sequence[SkuLoad], service_of: Callable[[SkuLoad], float], z_fn=default_z) -> SafetyCapital:
    units = 0.0
    capital = 0.0
    missing: list[str] = []
    for s in skus:
        ss = z_fn(service_of(s)) * s.sigma_p
        units += ss
        if s.unit_cost is None:
            missing.append(s.sku)
        else:
            capital += ss * s.unit_cost
    return SafetyCapital(units=units, capital=capital, missing_cost=missing)


def capital_service_curve(skus: Sequence[SkuLoad], levels=LEVELS, z_fn=default_z) -> list[CurvePoint]:
    """One class's SKUs at a uniform level per point; marginal capital per percentage point
    is relative to the previous point (None for the first)."""
    if any(b <= a for a, b in zip(levels, levels[1:])):
        raise ValueError("levels must be strictly ascending")
    points: list[CurvePoint] = []
    prev: tuple[float, float] | None = None
    for level in levels:
        r = safety_capital(skus, lambda _s, lv=level: lv, z_fn)
        marginal = None
        if prev is not None:
            marginal = (r.capital - prev[1]) / ((level - prev[0]) * 100.0)
        points.append(CurvePoint(level, r.units, r.capital, marginal, bool(r.missing_cost)))
        prev = (level, r.capital)
    return points


@dataclass(frozen=True)
class MatrixDelta:
    """by_cell is keyed by (abc, xyz) and holds only the cells whose service level changed:
    {"skus": int (SKUs in the cell), "capital_before": float, "capital_after": float}.
    capital_before/after are totals over all SKUs, unchanged cells included."""
    skus_changed: int
    capital_before: float
    capital_after: float
    delta: float
    by_cell: dict[tuple[str, str], dict]
    missing_cost: list[str]
    lower_bound: bool


def matrix_delta(skus: Sequence[SkuLoad], old: Matrix, new: Matrix, z_fn=default_z, fallback: float = 0.95) -> MatrixDelta:
    before = safety_capital(skus, lambda s: old.get((s.abc, s.xyz), fallback), z_fn)
    after = safety_capital(skus, lambda s: new.get((s.abc, s.xyz), fallback), z_fn)
    cells: dict[tuple[str, str], list[SkuLoad]] = {}
    for s in skus:
        if old.get((s.abc, s.xyz), fallback) != new.get((s.abc, s.xyz), fallback):
            cells.setdefault((s.abc, s.xyz), []).append(s)
    by_cell: dict[tuple[str, str], dict] = {}
    changed = 0
    for cell, members in cells.items():
        b = safety_capital(members, lambda s: old.get((s.abc, s.xyz), fallback), z_fn)
        a = safety_capital(members, lambda s: new.get((s.abc, s.xyz), fallback), z_fn)
        by_cell[cell] = {"skus": len(members), "capital_before": b.capital, "capital_after": a.capital}
        changed += len(members)
    return MatrixDelta(
        skus_changed=changed,
        capital_before=before.capital,
        capital_after=after.capital,
        delta=after.capital - before.capital,
        by_cell=by_cell,
        missing_cost=before.missing_cost,
        lower_bound=bool(before.missing_cost),
    )


def validate_matrix(matrix: Matrix) -> list[str]:
    """Codes: level_out_of_range (outside 50-99.9 %), not_monotone_in_abc (warning: within one
    XYZ column a higher class A < B < C has a lower level than a lower class)."""
    codes: list[str] = []
    if any(not 0.50 <= v <= 0.999 for v in matrix.values()):
        codes.append("level_out_of_range")
    by_xyz: dict[str, dict[str, float]] = {}
    for (abc, xyz), v in matrix.items():
        by_xyz.setdefault(xyz, {})[abc] = v
    for col in by_xyz.values():
        ordered = [col[c] for c in sorted(col)]
        if any(ordered[i] < ordered[j] for i in range(len(ordered)) for j in range(i + 1, len(ordered))):
            codes.append("not_monotone_in_abc")
            break
    return codes
