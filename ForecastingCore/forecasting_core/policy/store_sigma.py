"""Store-level sigma from a pooled series and network rollup of location signals (pure, stdlib only).

Wired later by C43 (status) and C27 (series).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Mapping, Sequence

N0 = 26
MIN_OWN_PERIODS = 8


@dataclass(frozen=True)
class SigmaResult:
    value: float
    method: str  # 'pooled_sqrt_share' | 'blended' | 'own' | 'pooled'
    weight_own: float


def store_sigma(pooled_sigma: float, share: float, *, own_sigma: float | None = None, n_obs: int = 0) -> SigmaResult:
    if share >= 1:
        return SigmaResult(pooled_sigma, "pooled", 0.0)
    if share <= 0:
        return SigmaResult(0.0, "pooled_sqrt_share", 0.0)
    base = pooled_sigma * math.sqrt(share)
    if own_sigma is not None and n_obs >= MIN_OWN_PERIODS:
        w = n_obs / (n_obs + N0)
        return SigmaResult(w * own_sigma + (1 - w) * base, "blended", w)
    return SigmaResult(base, "pooled_sqrt_share", 0.0)


SIGNAL_SEVERITY = {"PEDIR_YA": 0, "SIN_DATOS": 1, "PEDIR_PRONTO": 2, "OK": 3, "SOBRESTOCK": 4}


@dataclass(frozen=True)
class NetworkView:
    worst_signal: str
    stockout_locations: list[str]
    below_reorder_locations: list[str]
    network_position: float
    network_coverage_days: float | None
    hidden_by_aggregate: bool


def rollup_locations(rows: Sequence[Mapping], aggregate_signal: str | None = None) -> NetworkView:
    worst = min((r["signal"] for r in rows), key=lambda s: SIGNAL_SEVERITY.get(s, 1), default="SIN_DATOS")
    stockouts = [r["location"] for r in rows if r["current_stock"] <= 0 and r["avg_daily_eff"] > 0]
    below = [r["location"] for r in rows if r["signal"] in ("PEDIR_YA", "PEDIR_PRONTO")]
    position = sum(r["position_qty"] for r in rows)
    demand = sum(r["avg_daily_eff"] for r in rows)
    coverage = position / demand if demand > 0 else None
    hidden = aggregate_signal in ("OK", "SOBRESTOCK") and worst in ("PEDIR_YA", "PEDIR_PRONTO", "SIN_DATOS")
    return NetworkView(worst, stockouts, below, position, coverage, hidden)
