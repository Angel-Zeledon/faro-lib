"""Return rate, net/gross demand policy and resaleable return inflow (pure stdlib, wired later by C30)."""
from __future__ import annotations

import math
from typing import Sequence


def return_rate(sold: Sequence[float], returned: Sequence[float], *, window: int | None = None) -> float | None:
    """Sum(returned) / Sum(sold) over the last `window` periods (all when None); None when nothing sold."""
    if len(sold) != len(returned):
        raise ValueError("sold and returned must have the same length")
    if window is not None:
        sold = sold[-window:] if window > 0 else []
        returned = returned[-window:] if window > 0 else []
    total = float(sum(sold))
    if total == 0:
        return None
    return float(sum(returned)) / total


def resaleable_inflow(
    forecast_sales: Sequence[float],
    rate: float | None,
    resaleable_share: float,
    *,
    return_lag_days: int,
    inspection_days: int = 7,
    history: Sequence[float] = (),
) -> list[float]:
    """Resaleable stock coming back per day; list of length H + 1, inflow[0] = 0.0 (Projection indexing).

    inflow[t] = rate * resaleable_share * sales(t - lag - inspection), where sales(tau) is
    forecast_sales[tau-1] for tau >= 1, history[len(history)-1+tau] for tau <= 0 when that
    index exists, else 0. rate None or <= 0 gives all zeros.
    """
    if not 0.0 <= resaleable_share <= 1.0:
        raise ValueError("resaleable_share must be within [0, 1]")
    if return_lag_days < 0 or inspection_days < 0:
        raise ValueError("return_lag_days and inspection_days must be >= 0")
    if rate is not None and not math.isfinite(rate):
        raise ValueError("rate must be finite or None")
    horizon = len(forecast_sales)
    out = [0.0] * (horizon + 1)
    if rate is None or rate <= 0:
        return out
    offset = return_lag_days + inspection_days
    for t in range(1, horizon + 1):
        tau = t - offset
        if tau >= 1:
            sales = float(forecast_sales[tau - 1])
        else:
            idx = len(history) - 1 + tau
            sales = float(history[idx]) if 0 <= idx < len(history) else 0.0
        out[t] = rate * resaleable_share * sales
    return out


def demand_under_policy(gross: float, returned: float, policy: str) -> float:
    """'net' -> gross - returned ; 'gross' -> gross."""
    if policy == "net":
        return gross - returned
    if policy == "gross":
        return gross
    raise ValueError(f"unknown demand policy: {policy!r}")
